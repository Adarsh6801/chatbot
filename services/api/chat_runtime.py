"""Shared RAG + guardrail SSE chat execution used by workspace, widget, and sandbox chat."""
import asyncio
import json
import re
from fastapi.responses import StreamingResponse
from .database import Session, User, Message, Flag, TokenUsage
from .multilingual import localized_abstain_text, localized_identity_text
from .rag import generate_stream, words
from .guardrails import safe_stream_split, sanitize_output
from .providers import export_trace

AGENT_IDENTITY_QUESTION = re.compile(
    r"\b(?:who\s+are\s+you|what\s+is\s+your\s+name|what's\s+your\s+name|what\s+are\s+you|"
    r"introduce\s+yourself|tell\s+me\s+about\s+yourself|what\s+do\s+you\s+do|"
    r"what\s+can\s+you\s+(?:do|help\s+with))\b",
    re.I,
)


def agent_identity_answer(bot, message: str, runtime: dict | None = None, ml_ctx: dict | None = None) -> str | None:
    """Return a deterministic profile or conversational response when applicable."""
    if ml_ctx and ml_ctx.get('conversational_reply'):
        return ml_ctx['conversational_reply']
    is_identity = bool((ml_ctx and ml_ctx.get('intent') == 'identity_question') or AGENT_IDENTITY_QUESTION.search(message))
    if not is_identity:
        return None
    name = ((runtime or {}).get('name') if runtime and 'name' in runtime else bot.name) or 'this assistant'
    description = (runtime.get('description', bot.description) if runtime else bot.description) or ''
    return localized_identity_text(name, description, ml_ctx)


def create_chat_stream_response(
    *,
    bot_id: str,
    conv_id: str,
    user_message_text: str,
    system_prompt: str,
    hits: list,
    history: list,
    confidence: float,
    citations: list,
    abstain: bool,
    blocked: bool,
    block_reason: str | None,
    identity_answer: str | None,
    start_perf: float,
    record_bot_log,
    workflow_result: dict | None = None,
    billing_user_id: str | None = None,
    free_trial_expired_fn=None,
    record_flags: bool = True,
    export_langfuse: bool = True,
    extra_done_fields: dict | None = None,
    ml_ctx: dict | None = None,
) -> StreamingResponse:
    """Stream SSE chat events (`meta`, optional `workflow`, `token`, `done`, `error`) and persist assistant turn."""

    async def stream():
        import time

        def event(kind, data):
            return f'event: {kind}\ndata: {json.dumps(data)}\n\n'

        meta_payload = {'conversation_id': conv_id, 'confidence': round(confidence, 3), 'citations': citations}
        if ml_ctx and ml_ctx.get('enabled'):
            meta_payload.update({
                'detected_language': ml_ctx.get('language'),
                'reply_language': ml_ctx.get('reply_language'),
                'reply_script': ml_ctx.get('reply_script'),
                'is_rtl': bool(ml_ctx.get('is_rtl')),
            })
        yield event('meta', meta_payload)
        try:
            if identity_answer:
                answer, _ = sanitize_output(identity_answer)
                model = 'agent-profile'
                tokens = len(answer.split())
                cost = 0
                for piece in re.findall(r'\S+\s*|\s+', answer):
                    yield event('token', {'text': piece})
                    await asyncio.sleep(0.005)
            elif workflow_result:
                answer, _ = sanitize_output(workflow_result['answer'])
                model = workflow_result['model']
                tokens = workflow_result['tokens'] or len(answer.split())
                cost = workflow_result['cost']
                yield event('workflow', {'trace': workflow_result['trace']})
                for piece in re.findall(r'\S+\s*|\s+', answer):
                    yield event('token', {'text': piece})
                    await asyncio.sleep(0.005)
            elif abstain:
                kind_key = 'moderation' if (blocked and block_reason == 'content_moderation') else ('blocked' if blocked else 'no_answer')
                answer = localized_abstain_text(kind_key, ml_ctx)
                model, tokens, cost = 'guardrail', len(answer.split()), 0
                for piece in re.findall(r'\S+\s*|\s+', answer):
                    yield event('token', {'text': piece})
                    await asyncio.sleep(0.005)
            else:
                answer, model, tokens, cost = '', 'unknown', 0, 0
                stream_buffer = ''
                async for kind, data in generate_stream(
                    user_message_text,
                    hits,
                    system_prompt,
                    history,
                    language_instruction=(ml_ctx or {}).get('system_instruction', ''),
                    search_query=' '.join(ml_ctx.get('search_queries') or []) if ml_ctx and ml_ctx.get('enabled') else '',
                ):
                    if kind == 'token':
                        stream_buffer += data
                        emit_text, stream_buffer = safe_stream_split(stream_buffer, flush_all=False)
                        if emit_text:
                            answer += emit_text
                            yield event('token', {'text': emit_text})
                            await asyncio.sleep(0.005)
                    else:
                        model, tokens, cost = data['model'], data['tokens'], data['cost']
                tail_text, _ = safe_stream_split(stream_buffer, flush_all=True)
                if tail_text:
                    answer += tail_text
                    yield event('token', {'text': tail_text})
                    await asyncio.sleep(0.005)

            latency = int((time.perf_counter() - start_perf) * 1000)
            with Session() as store:
                stored = Message(
                    bot_id=bot_id,
                    conversation_id=conv_id,
                    role='assistant',
                    content=answer,
                    citations=citations,
                    confidence=confidence,
                    tokens=tokens,
                    cost_cents=cost,
                    latency_ms=latency,
                    trace={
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
                store.add(stored)
                store.flush()
                if billing_user_id:
                    store_user = store.get(User, billing_user_id)
                    remaining = max(0, int(tokens or 0))
                    is_expired = free_trial_expired_fn(store_user) if free_trial_expired_fn else False
                    available_subscription = 0 if is_expired else store_user.subscription_tokens
                    from_subscription = min(available_subscription, remaining)
                    store_user.subscription_tokens = max(0, store_user.subscription_tokens - from_subscription)
                    from_topup = remaining - from_subscription
                    store_user.topup_tokens = max(0, store_user.topup_tokens - from_topup)
                    if remaining:
                        store.add(
                            TokenUsage(
                                user_id=billing_user_id,
                                message_id=stored.id,
                                tokens=remaining,
                                subscription_tokens=from_subscription,
                                topup_tokens=from_topup,
                                source='subscription' if from_topup == 0 else 'topup' if from_subscription == 0 else 'subscription+topup',
                            )
                        )
                flag_reason = None
                if record_flags:
                    evidence_words = set(words(' '.join(h['chunk'].content for h in hits)))
                    answer_words = set(words(answer))
                    support = 1.0 if (ml_ctx and ml_ctx.get('cross_lingual')) else (len(answer_words & evidence_words) / max(len(answer_words), 1))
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
                        if re.search(r'\b(angry|useless|terrible|frustrated|hate)\b', user_message_text, re.I)
                        else None
                    )
                    if flag_reason:
                        store.add(Flag(bot_id=bot_id, question=user_message_text, reason=flag_reason))
                store.commit()
                record_bot_log(
                    store,
                    bot_id,
                    'chat',
                    conv_id,
                    {
                        'event_type': 'assistant_response',
                        'severity': 'warning' if abstain else 'info',
                        'title': 'Agent response sent',
                        'details': {
                            'model': model,
                            'latency_ms': latency,
                            'tokens': tokens,
                            'confidence': round(confidence, 4),
                            'citation_count': len(citations),
                            'abstained': abstain,
                        },
                    },
                )
                trace_id = stored.id
            try:
                from .channels import dispatch_channel_alerts
                wf_vars = (workflow_result or {}).get('state', {}).get('variables') or {}
                captured_lead = None
                if workflow_result and any(wf_vars.get(k) for k in ('email', 'phone', 'whatsapp')):
                    captured_lead = {
                        'name': str(wf_vars.get('visitor_name') or wf_vars.get('name') or 'Visitor').strip(),
                        'email': str(wf_vars.get('email') or '').strip(),
                        'phone': str(wf_vars.get('phone') or wf_vars.get('whatsapp') or '').strip(),
                        'need': str(wf_vars.get('need') or wf_vars.get('preference') or user_message_text).strip(),
                    }
                if captured_lead:
                    asyncio.create_task(dispatch_channel_alerts(bot_id, lead=captured_lead))
                elif flag_reason and abstain:
                    asyncio.create_task(dispatch_channel_alerts(bot_id, flag={'question': user_message_text, 'reason': flag_reason}))
            except Exception:
                pass
            if export_langfuse:
                await export_trace(
                    trace_id,
                    bot_id,
                    user_message_text,
                    answer,
                    {'model': model, 'tokens': tokens, 'cost_cents': cost, 'latency_ms': latency, 'confidence': confidence, 'abstained': abstain},
                )
            done_payload = {'tokens': tokens, 'cost_cents': cost, 'latency_ms': latency, 'model': model, 'abstained': abstain}
            if extra_done_fields:
                done_payload.update(extra_done_fields)
            yield event('done', done_payload)
        except Exception as error:
            with Session() as log_db:
                record_bot_log(
                    log_db,
                    bot_id,
                    'chat',
                    conv_id,
                    {'event_type': 'error', 'severity': 'error', 'title': 'Chat response failed', 'details': {'error_type': type(error).__name__}},
                )
            yield event('error', {'message': 'The response could not be completed. Please try again.'})

    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})
