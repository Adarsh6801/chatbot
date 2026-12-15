"""Non-streaming multi-channel agent turn execution shared by Telegram, Slack, and future messaging adapters."""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from .chat_runtime import agent_identity_answer
from .database import Bot, Conversation, Document, Flag, Message, Session, TokenUsage, User, Workflow
from .guardrails import moderate_input, sanitize_output
from .multilingual import analyze_multilingual_turn, localized_abstain_text
from .plan_catalog import user_has_feature
from .providers import export_trace, retrieve_bot_context
from .rag import generate, words
from .workflow import knowledge_answer, record_api_log, record_bot_log, run_graph

logger = logging.getLogger('agentforge.chat_engine')


def _free_trial_expired(user: User) -> bool:
    if not user or user.plan != 'free' or not user.free_started_at:
        return False
    try:
        started = datetime.fromisoformat(user.free_started_at.replace('Z', '+00:00'))
        return (datetime.now(timezone.utc) - started).days >= 30
    except ValueError:
        return False


def _primary_bot_id(db, user_id: str) -> str | None:
    row = db.query(Bot.id).filter_by(user_id=user_id).order_by(Bot.created_at.asc(), Bot.id.asc()).first()
    return row[0] if row else None


def _runtime_snapshot(bot: Bot) -> dict:
    if bot.published and isinstance(bot.published_config, dict):
        cfg = bot.published_config
        return {
            'name': cfg.get('name', bot.name),
            'description': cfg.get('description', bot.description or ''),
            'system_prompt': cfg.get('system_prompt', bot.system_prompt or ''),
            'threshold': float(cfg.get('threshold', bot.threshold or 0.22)),
            'widget_config': cfg.get('widget_config') or bot.widget_config or {},
        }
    return {
        'name': bot.name,
        'description': bot.description or '',
        'system_prompt': bot.system_prompt or '',
        'threshold': float(bot.threshold or 0.22),
        'widget_config': bot.widget_config or {},
    }


def _deduct_tokens(store, user_id: str, message_id: str, tokens: int) -> None:
    store_user = store.get(User, user_id)
    if not store_user:
        return
    remaining = max(0, int(tokens or 0))
    is_expired = _free_trial_expired(store_user)
    available_subscription = 0 if is_expired else int(store_user.subscription_tokens or 0)
    from_subscription = min(available_subscription, remaining)
    store_user.subscription_tokens = max(0, int(store_user.subscription_tokens or 0) - from_subscription)
    from_topup = remaining - from_subscription
    store_user.topup_tokens = max(0, int(store_user.topup_tokens or 0) - from_topup)
    if remaining:
        source = 'subscription' if from_topup == 0 else 'topup' if from_subscription == 0 else 'subscription+topup'
        store.add(
            TokenUsage(
                user_id=user_id,
                message_id=message_id,
                tokens=remaining,
                subscription_tokens=from_subscription,
                topup_tokens=from_topup,
                source=source,
            )
        )


async def execute_channel_turn(
    bot_id: str,
    *,
    channel: str,
    external_thread_id: str,
    message_text: str,
    external_user_id: str | None = None,
    external_user_name: str | None = None,
) -> dict:
    """Execute one non-streaming conversational turn for an external channel (Telegram, Slack, WhatsApp)."""
    clean_text = (message_text or '').strip()[:4000]
    if not clean_text:
        return {'handled': False, 'reason': 'empty_message', 'answer': ''}

    start_perf = time.perf_counter()
    with Session() as db:
        bot = db.get(Bot, bot_id)
        if not bot:
            return {'handled': False, 'reason': 'bot_not_found', 'answer': ''}
        owner = db.get(User, bot.user_id)
        if not owner or not owner.is_active:
            return {'handled': False, 'reason': 'owner_inactive', 'answer': ''}

        if _free_trial_expired(owner):
            if int(owner.topup_tokens or 0) <= 0:
                return {'handled': False, 'reason': 'trial_expired', 'answer': ''}
            if bot.id != _primary_bot_id(db, owner.id):
                return {'handled': False, 'reason': 'single_bot_only', 'answer': ''}
        elif int(owner.subscription_tokens or 0) <= 0 and int(owner.topup_tokens or 0) <= 0:
            return {'handled': False, 'reason': 'no_credits', 'answer': ''}

        runtime = _runtime_snapshot(bot)
        visitor_id = f'{channel}:{external_thread_id}'[:120]
        conversation = (
            db.query(Conversation)
            .filter_by(bot_id=bot.id, channel=channel, external_thread_id=external_thread_id)
            .order_by(Conversation.created_at.desc())
            .first()
        )
        if not conversation:
            conversation = Conversation(
                bot_id=bot.id,
                visitor_id=visitor_id,
                user_id=(external_user_id or '')[:120] or None,
                user_name=(external_user_name or '')[:120] or None,
                channel=channel,
                external_thread_id=external_thread_id[:200],
                handoff_active=0,
            )
            db.add(conversation)
            db.flush()
        else:
            if external_user_id and not conversation.user_id:
                conversation.user_id = external_user_id[:120]
            if external_user_name and not conversation.user_name:
                conversation.user_name = external_user_name[:120]

        history = (
            db.query(Message)
            .filter_by(conversation_id=conversation.id)
            .order_by(Message.created_at.desc())
            .limit(40)
            .all()[::-1]
        )
        db.add(Message(conversation_id=conversation.id, bot_id=bot.id, role='user', content=clean_text))
        db.commit()

        conv_id = conversation.id
        if conversation.handoff_active:
            record_bot_log(
                db,
                bot.id,
                channel,
                conv_id,
                {
                    'event_type': 'message_received',
                    'severity': 'info',
                    'title': f'Inbound {channel} message (human takeover active)',
                    'details': {'channel': channel, 'handoff_active': True},
                },
            )
            return {'handled': True, 'handoff_active': True, 'conversation_id': conv_id, 'answer': ''}

        workflow = db.query(Workflow).filter_by(bot_id=bot.id, enabled=1).first()
        record_bot_log(
            db,
            bot.id,
            channel,
            conv_id,
            {
                'event_type': 'message_received',
                'severity': 'info',
                'title': f'{channel.title()} message received',
                'details': {'channel': channel, 'message_length': len(clean_text), 'workflow_enabled': bool(workflow)},
            },
        )

        multilingual_allowed = user_has_feature(db, owner, 'multilingual', free_expired=_free_trial_expired(owner))
        ml_ctx = await analyze_multilingual_turn(
            clean_text,
            (runtime.get('widget_config') or {}).get('language_config'),
            feature_allowed=multilingual_allowed,
            history=history,
            bot_name=runtime.get('name', bot.name),
        )
        blocked, block_reason = await moderate_input(clean_text)
        identity_answer = None if blocked else agent_identity_answer(bot, clean_text, runtime, ml_ctx=ml_ctx)

        prev_vars = dict((conversation.workflow_state or {}).get('variables') or {}) if isinstance(conversation.workflow_state, dict) else {}
        workflow_result = None
        if workflow and workflow.published_graph and not blocked and not identity_answer:
            state = conversation.workflow_state or {}
            if state.get('version') != workflow.version:
                state = {}
            workflow_input = ml_ctx['english_query'] if (ml_ctx.get('enabled') and ml_ctx.get('english_query')) else clean_text
            workflow_result = await run_graph(
                workflow.published_graph,
                workflow_input,
                state,
                lambda q: knowledge_answer(db, bot, q),
                api_log=lambda event: record_api_log(db, bot.id, channel, conv_id, event),
                activity_log=lambda event: record_bot_log(db, bot.id, channel, conv_id, event),
            )
            conversation.workflow_state = workflow_result['state'] | {'version': workflow.version}
            db.commit()

        retrieval_query = ml_ctx['search_queries'][0] if (ml_ctx.get('enabled') and ml_ctx.get('search_queries')) else clean_text
        extra_queries = ml_ctx['search_queries'][1:] if ml_ctx.get('enabled') else None
        hits = [] if (blocked or workflow_result or identity_answer) else await retrieve_bot_context(db, bot.id, retrieval_query, runtime['threshold'], extra_queries=extra_queries)
        confidence = 1.0 if identity_answer else max((h['confidence'] for h in hits), default=0)
        abstain = blocked or (not identity_answer and confidence < runtime['threshold'])
        citations = (
            [
                {
                    'id': h['chunk'].id,
                    'index': i + 1,
                    'document_id': h['chunk'].document_id,
                    'source': (db.get(Document, h['chunk'].document_id).name if db.get(Document, h['chunk'].document_id) else 'Source'),
                    'excerpt': h['chunk'].content[:500],
                }
                for i, h in enumerate(hits)
            ]
            if not abstain
            else []
        )
        if workflow_result:
            confidence = workflow_result['confidence']
            citations = workflow_result['citations']
            abstain = workflow_result['abstained']

        if identity_answer:
            answer, _ = sanitize_output(identity_answer)
            model = 'agent-profile'
            tokens = len(answer.split())
            cost = 0.0
        elif workflow_result:
            answer, _ = sanitize_output(workflow_result['answer'])
            model = workflow_result['model']
            tokens = workflow_result['tokens'] or len(answer.split())
            cost = workflow_result['cost']
        elif abstain:
            kind_key = 'moderation' if (blocked and block_reason == 'content_moderation') else ('blocked' if blocked else 'no_answer')
            answer = localized_abstain_text(kind_key, ml_ctx)
            model, tokens, cost = 'guardrail', len(answer.split()), 0.0
        else:
            raw_answer, model, tokens, cost = await generate(
                clean_text,
                hits,
                runtime['system_prompt'],
                history,
                language_instruction=ml_ctx.get('system_instruction', ''),
                search_query=' '.join(ml_ctx.get('search_queries') or []) if ml_ctx.get('enabled') else '',
            )
            answer, _ = sanitize_output(raw_answer)

        latency = int((time.perf_counter() - start_perf) * 1000)
        stored = Message(
            bot_id=bot.id,
            conversation_id=conv_id,
            role='assistant',
            content=answer,
            citations=citations,
            confidence=confidence,
            tokens=tokens,
            cost_cents=cost,
            latency_ms=latency,
            trace={
                'channel': channel,
                'model': model,
                'abstained': abstain,
                'blocked': blocked,
                'workflow': workflow_result['trace'] if workflow_result else [],
                'retrieval': [
                    {'chunk_id': h['chunk'].id, 'bm25': h['bm25'], 'cosine': h['cosine'], 'confidence': h['confidence']}
                    for h in hits
                ],
            },
        )
        db.add(stored)
        db.flush()
        _deduct_tokens(db, owner.id, stored.id, tokens)

        evidence_words = set(words(' '.join(h['chunk'].content for h in hits)))
        answer_words = set(words(answer))
        support = 1.0 if ml_ctx.get('cross_lingual') else (len(answer_words & evidence_words) / max(len(answer_words), 1))
        missing_citations = bool(hits) and not re.search(r'\[\d+\]', answer)
        flag_reason = (
            (block_reason or 'prompt_injection')
            if blocked
            else 'no_answer'
            if abstain or re.search(r"\b(I don't know|I do not know)\b", answer, re.I)
            else 'possible_hallucination'
            if not identity_answer and not workflow_result and model != 'local-extractive' and (support < 0.25 or missing_citations)
            else 'low_confidence'
            if confidence < 0.5
            else 'negative_sentiment'
            if re.search(r'\b(angry|useless|terrible|frustrated|hate)\b', clean_text, re.I)
            else None
        )
        if flag_reason:
            db.add(Flag(bot_id=bot.id, question=clean_text, reason=flag_reason))
        db.commit()

        record_bot_log(
            db,
            bot.id,
            channel,
            conv_id,
            {
                'event_type': 'assistant_response',
                'severity': 'warning' if abstain else 'info',
                'title': f'{channel.title()} agent response sent',
                'details': {
                    'channel': channel,
                    'model': model,
                    'latency_ms': latency,
                    'tokens': tokens,
                    'confidence': round(float(confidence), 4),
                    'citation_count': len(citations),
                    'abstained': abstain,
                },
            },
        )
        stored_id = stored.id

        new_vars = dict((workflow_result or {}).get('state', {}).get('variables') or {})
        captured_lead = None
        if workflow_result and any(k in new_vars and new_vars.get(k) != prev_vars.get(k) for k in ('email', 'phone', 'whatsapp', 'visitor_name', 'name')):
            captured_lead = {
                'name': str(new_vars.get('visitor_name') or new_vars.get('name') or external_user_name or 'Visitor').strip(),
                'email': str(new_vars.get('email') or '').strip(),
                'phone': str(new_vars.get('phone') or new_vars.get('whatsapp') or '').strip(),
                'need': str(new_vars.get('need') or new_vars.get('preference') or new_vars.get('original_message') or clean_text).strip(),
            }

    try:
        await export_trace(
            stored_id,
            bot_id,
            clean_text,
            answer,
            {'channel': channel, 'model': model, 'tokens': tokens, 'cost_cents': cost, 'latency_ms': latency, 'confidence': confidence, 'abstained': abstain},
        )
    except Exception:
        logger.debug('Langfuse export skipped/failed for %s message %s', channel, stored_id)

    return {
        'handled': True,
        'handoff_active': False,
        'conversation_id': conv_id,
        'bot_name': runtime['name'],
        'answer': answer,
        'citations': citations,
        'confidence': confidence,
        'abstained': abstain,
        'blocked': blocked,
        'flag_reason': flag_reason,
        'captured_lead': captured_lead,
        'user_question': clean_text,
    }
