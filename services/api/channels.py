"""Multi-tenant messaging channel integrations (Telegram, Slack & WhatsApp Business)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from .chat_engine import execute_channel_turn
from .config import PUBLIC_WEB_URL
from .database import Bot, ChannelConnection, Conversation, Message, Session, User, WebhookEvent, get_db, now
from .plan_catalog import INTEGRATION_CATALOG, user_allowed_integrations
from .security import current_user, owned_bot, rate_limit
from .workflow import cipher, record_bot_log

logger = logging.getLogger('agentforge.channels')
router = APIRouter(tags=['channels'])
WHATSAPP_GRAPH_VERSION = os.getenv('WHATSAPP_GRAPH_VERSION', 'v21.0').strip() or 'v21.0'


def _free_trial_expired(user: User) -> bool:
    if not user or user.plan != 'free' or not user.free_started_at:
        return False
    try:
        started = datetime.fromisoformat(user.free_started_at.replace('Z', '+00:00'))
        return (datetime.now(timezone.utc) - started).days >= 30
    except ValueError:
        return False


def _allowed_for_user(db: DBSession, user: User) -> list[str]:
    return user_allowed_integrations(db, user, free_expired=_free_trial_expired(user))


def _require_integration(db: DBSession, user: User, channel: str) -> None:
    allowed = _allowed_for_user(db, user)
    if channel not in allowed:
        if user.plan == 'free':
            raise HTTPException(
                403,
                f'{channel.title()} integration is only available on subscribed plans that include {channel.title()}. Upgrade in Plans to connect apps.',
            )
        raise HTTPException(
            403,
            f'Your current {user.plan.title()} plan does not include {channel.title()}. Upgrade or ask an administrator to enable it.',
        )


def _encrypt_json(data: dict) -> str:
    raw = json.dumps(data, separators=(',', ':')).encode('utf-8')
    return cipher().encrypt(raw).decode('utf-8')


def _decrypt_json(token: str) -> dict:
    if not token:
        return {}
    try:
        raw = cipher().decrypt(token.encode('utf-8')).decode('utf-8')
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _public_api_origin(request: Request | None = None, override: str = '') -> str:
    candidate = (override or os.getenv('PUBLIC_API_URL') or os.getenv('API_PUBLIC_URL') or '').strip().rstrip('/')
    if candidate:
        return candidate
    if request is not None:
        return str(request.base_url).rstrip('/')
    return 'http://localhost:8000'


def _is_https_public(url: str) -> bool:
    lower = (url or '').lower()
    if not lower.startswith('https://'):
        return False
    host = lower.removeprefix('https://').split('/', 1)[0].split(':', 1)[0]
    return host not in ('localhost', '127.0.0.1', '0.0.0.0')


def _connection_data(conn: ChannelConnection, request: Request | None = None) -> dict:
    origin = _public_api_origin(request, str((conn.config or {}).get('public_base_url') or ''))
    webhook_url = ''
    if conn.channel == 'telegram':
        webhook_url = f'{origin}/api/v1/channels/telegram/{conn.id}/webhook'
    elif conn.channel == 'slack':
        webhook_url = f'{origin}/api/v1/channels/slack/{conn.id}/events'
    elif conn.channel == 'whatsapp':
        webhook_url = f'{origin}/api/v1/channels/whatsapp/{conn.id}/webhook'
    data = {
        'id': conn.id,
        'bot_id': conn.bot_id,
        'channel': conn.channel,
        'status': conn.status,
        'external_account_id': conn.external_account_id,
        'display_name': conn.display_name,
        'webhook_url': webhook_url,
        'config': conn.config or {},
        'last_error': conn.last_error,
        'last_event_at': conn.last_event_at,
        'created_at': conn.created_at,
        'updated_at': conn.updated_at,
    }
    if conn.channel == 'whatsapp':
        data['verify_token'] = conn.webhook_secret
    return data


def _claim_webhook_event(db: DBSession, event_id: str) -> bool:
    if db.get(WebhookEvent, event_id):
        return False
    try:
        db.add(WebhookEvent(id=event_id))
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _split_chunks(text: str, limit: int = 3800) -> list[str]:
    clean = (text or '').strip()
    if len(clean) <= limit:
        return [clean] if clean else []
    parts = []
    while clean:
        if len(clean) <= limit:
            parts.append(clean)
            break
        cut = clean.rfind('\n', 0, limit)
        if cut < limit // 2:
            cut = clean.rfind(' ', 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(clean[:cut].strip())
        clean = clean[cut:].strip()
    return [p for p in parts if p]


def _format_channel_answer(result: dict) -> str:
    answer = (result.get('answer') or '').strip()
    citations = result.get('citations') or []
    if citations and not result.get('abstained'):
        sources = list(dict.fromkeys(str(c.get('source') or '').strip() for c in citations if c.get('source')))[:3]
        if sources:
            answer = f"{answer}\n\nSources: {', '.join(sources)}"
    return answer


async def _send_telegram_message(bot_token: str, chat_id: str, text: str) -> tuple[bool, str | None]:
    chunks = _split_chunks(text, 3900)
    if not chunks:
        return True, None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chunk in chunks:
                resp = await client.post(
                    f'https://api.telegram.org/bot{bot_token}/sendMessage',
                    json={'chat_id': chat_id, 'text': chunk, 'disable_web_page_preview': True},
                )
                data = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
                if resp.status_code >= 400 or not data.get('ok'):
                    return False, str(data.get('description') or f'HTTP {resp.status_code}')
        return True, None
    except Exception as exc:
        return False, str(exc)


async def _send_slack_message(bot_token: str, channel_id: str, text: str, thread_ts: str | None = None) -> tuple[bool, str | None]:
    chunks = _split_chunks(text, 3500)
    if not chunks:
        return True, None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chunk in chunks:
                payload: dict = {'channel': channel_id, 'text': chunk}
                if thread_ts:
                    payload['thread_ts'] = thread_ts
                resp = await client.post(
                    'https://slack.com/api/chat.postMessage',
                    headers={'Authorization': f'Bearer {bot_token}'},
                    json=payload,
                )
                data = resp.json()
                if resp.status_code >= 400 or not data.get('ok'):
                    return False, str(data.get('error') or f'HTTP {resp.status_code}')
        return True, None
    except Exception as exc:
        return False, str(exc)


def _normalize_phone_digits(raw: str) -> str:
    return re.sub(r'[^0-9]', '', (raw or '').strip())


async def _send_whatsapp_message(
    access_token: str,
    phone_number_id: str,
    to_phone: str,
    text: str,
    reply_to_message_id: str | None = None,
) -> tuple[bool, str | None]:
    clean_to = _normalize_phone_digits(to_phone)
    clean_phone_id = (phone_number_id or '').strip()
    if not clean_to or not clean_phone_id:
        return False, 'Missing WhatsApp phone number ID or recipient number.'
    chunks = _split_chunks(text, 3800)
    if not chunks:
        return True, None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for idx, chunk in enumerate(chunks):
                payload: dict = {
                    'messaging_product': 'whatsapp',
                    'recipient_type': 'individual',
                    'to': clean_to,
                    'type': 'text',
                    'text': {'preview_url': False, 'body': chunk},
                }
                if reply_to_message_id and idx == 0:
                    payload['context'] = {'message_id': reply_to_message_id}
                resp = await client.post(
                    f'https://graph.facebook.com/{WHATSAPP_GRAPH_VERSION}/{clean_phone_id}/messages',
                    headers={'Authorization': f'Bearer {access_token}'},
                    json=payload,
                )
                data = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
                if resp.status_code >= 400 or data.get('error'):
                    err_obj = data.get('error') if isinstance(data.get('error'), dict) else {}
                    return False, str(err_obj.get('message') or f'HTTP {resp.status_code}')
        return True, None
    except Exception as exc:
        return False, str(exc)


async def dispatch_channel_alerts(bot_id: str, *, lead: dict | None = None, flag: dict | None = None) -> None:
    """Push lead capture or knowledge-gap alerts to connected Slack/Telegram/WhatsApp owner channels."""
    if not lead and not flag:
        return
    with Session() as db:
        bot = db.get(Bot, bot_id)
        if not bot:
            return
        conns = db.query(ChannelConnection).filter_by(bot_id=bot_id, status='connected').all()
        targets = []
        for conn in conns:
            cfg = conn.config or {}
            creds = _decrypt_json(conn.encrypted_credentials)
            if lead and cfg.get('notify_leads'):
                targets.append((conn.channel, conn.external_account_id, cfg, creds))
            elif flag and cfg.get('notify_flags'):
                targets.append((conn.channel, conn.external_account_id, cfg, creds))
        bot_name = bot.name

    if not targets:
        return

    if lead:
        lines = [f'New lead captured by {bot_name}:']
        if lead.get('name'):
            lines.append(f"Name: {lead['name']}")
        if lead.get('email'):
            lines.append(f"Email: {lead['email']}")
        if lead.get('phone'):
            lines.append(f"Phone: {lead['phone']}")
        if lead.get('need'):
            lines.append(f"Need: {str(lead['need'])[:240]}")
        alert_text = '\n'.join(lines)
    else:
        alert_text = (
            f"Unanswered question flagged on {bot_name} ({flag.get('reason', 'gap')}):\n"
            f"\"{str(flag.get('question') or '')[:300]}\""
        )

    for channel, ext_id, cfg, creds in targets:
        if channel == 'telegram':
            chat_id = str(cfg.get('alert_chat_id') or '').strip()
            token = str(creds.get('bot_token') or '').strip()
            if chat_id and token:
                await _send_telegram_message(token, chat_id, alert_text)
        elif channel == 'slack':
            channel_id = str(cfg.get('alert_channel') or '').strip()
            token = str(creds.get('bot_token') or '').strip()
            if channel_id and token:
                await _send_slack_message(token, channel_id, alert_text)
        elif channel == 'whatsapp':
            alert_phone = str(cfg.get('alert_phone') or '').strip()
            phone_number_id = str(cfg.get('phone_number_id') or ext_id or '').strip()
            token = str(creds.get('access_token') or '').strip()
            if alert_phone and phone_number_id and token:
                await _send_whatsapp_message(token, phone_number_id, alert_phone, alert_text)


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class TelegramConnectInput(BaseModel):
    bot_token: str = Field(min_length=20, max_length=240)
    public_base_url: str = Field(default='', max_length=400)
    alert_chat_id: str = Field(default='', max_length=80)
    notify_leads: bool = True
    notify_flags: bool = True


class TelegramSyncInput(BaseModel):
    public_base_url: str = Field(default='', max_length=400)


class SlackConnectInput(BaseModel):
    bot_token: str = Field(min_length=15, max_length=300)
    signing_secret: str = Field(min_length=10, max_length=200)
    alert_channel: str = Field(default='', max_length=120)
    notify_leads: bool = True
    notify_flags: bool = True
    reply_in_channels: bool = True


class WhatsAppConnectInput(BaseModel):
    phone_number_id: str = Field(min_length=5, max_length=64)
    waba_id: str = Field(default='', max_length=64)
    access_token: str = Field(min_length=15, max_length=600)
    app_secret: str = Field(min_length=8, max_length=200)
    verify_token: str = Field(default='', max_length=120)
    public_base_url: str = Field(default='', max_length=400)
    alert_phone: str = Field(default='', max_length=40)
    notify_leads: bool = True
    notify_flags: bool = True


class ChannelUpdateInput(BaseModel):
    enabled: bool | None = None
    public_base_url: str | None = Field(default=None, max_length=400)
    alert_chat_id: str | None = Field(default=None, max_length=80)
    alert_channel: str | None = Field(default=None, max_length=120)
    alert_phone: str | None = Field(default=None, max_length=40)
    notify_leads: bool | None = None
    notify_flags: bool | None = None
    reply_in_channels: bool | None = None


class ChannelTestInput(BaseModel):
    message: str = Field(default='What can you help me with?', min_length=1, max_length=1000)


class HandoffInput(BaseModel):
    active: bool


class HumanReplyInput(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


# ---------------------------------------------------------------------------
# Owner management endpoints
# ---------------------------------------------------------------------------

@router.get('/api/v1/bots/{bot_id}/channels')
def list_bot_channels(bot_id: str, request: Request, db: DBSession = Depends(get_db), user: User = Depends(current_user)):
    owned_bot(db, bot_id, user)
    allowed = _allowed_for_user(db, user)
    connections = (
        db.query(ChannelConnection)
        .filter_by(bot_id=bot_id)
        .order_by(ChannelConnection.created_at.desc())
        .all()
    )
    slack_oauth_enabled = bool(os.getenv('SLACK_CLIENT_ID', '').strip() and os.getenv('SLACK_CLIENT_SECRET', '').strip())
    return {
        'plan': user.plan,
        'allowed_integrations': allowed,
        'slack_oauth_enabled': slack_oauth_enabled,
        'integration_catalog': [
            {**item, 'allowed_by_plan': item['id'] in allowed}
            for item in INTEGRATION_CATALOG
        ],
        'connections': [_connection_data(conn, request) for conn in connections],
    }


@router.post('/api/v1/bots/{bot_id}/channels/telegram', status_code=201)
async def connect_telegram(
    bot_id: str,
    body: TelegramConnectInput,
    request: Request,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    bot = owned_bot(db, bot_id, user)
    _require_integration(db, user, 'telegram')
    rate_limit(db, f'channel_connect:{user.id}', 20, 300)

    token = body.bot_token.strip()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f'https://api.telegram.org/bot{token}/getMe')
            info = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
    except Exception as exc:
        raise HTTPException(502, 'Could not reach Telegram API to verify the bot token.') from exc

    if resp.status_code >= 400 or not info.get('ok'):
        raise HTTPException(422, str(info.get('description') or 'Invalid Telegram bot token. Check the token from @BotFather.'))

    tg_bot = info.get('result') or {}
    tg_id = str(tg_bot.get('id') or '')
    tg_username = str(tg_bot.get('username') or '').strip()
    display_name = f'@{tg_username}' if tg_username else str(tg_bot.get('first_name') or 'Telegram Bot')

    existing = (
        db.query(ChannelConnection)
        .filter_by(bot_id=bot.id, channel='telegram')
        .first()
    )
    webhook_secret = existing.webhook_secret if (existing and existing.webhook_secret) else secrets.token_urlsafe(24)
    public_base = body.public_base_url.strip().rstrip('/')
    if public_base and not public_base.startswith(('http://', 'https://')):
        raise HTTPException(422, 'Public webhook base URL must start with https:// or http://.')

    cfg = {
        'username': tg_username,
        'public_base_url': public_base,
        'alert_chat_id': body.alert_chat_id.strip(),
        'notify_leads': body.notify_leads,
        'notify_flags': body.notify_flags,
        'webhook_registered': False,
    }
    encrypted = _encrypt_json({'bot_token': token})

    if existing:
        existing.external_account_id = tg_id
        existing.display_name = display_name
        existing.encrypted_credentials = encrypted
        existing.webhook_secret = webhook_secret
        existing.status = 'connected'
        existing.last_error = None
        existing.updated_at = now()
        conn = existing
    else:
        conn = ChannelConnection(
            bot_id=bot.id,
            user_id=user.id,
            channel='telegram',
            status='connected',
            external_account_id=tg_id,
            display_name=display_name,
            encrypted_credentials=encrypted,
            webhook_secret=webhook_secret,
            config=cfg,
        )
        db.add(conn)
        db.flush()

    origin = _public_api_origin(request, public_base)
    webhook_url = f'{origin}/api/v1/channels/telegram/{conn.id}/webhook'
    webhook_error = None
    if _is_https_public(webhook_url):
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                wh = await client.post(
                    f'https://api.telegram.org/bot{token}/setWebhook',
                    json={'url': webhook_url, 'secret_token': webhook_secret, 'allowed_updates': ['message']},
                )
                wh_data = wh.json()
                if wh.status_code < 400 and wh_data.get('ok'):
                    cfg['webhook_registered'] = True
                else:
                    webhook_error = str(wh_data.get('description') or 'Could not register Telegram webhook.')
        except Exception as exc:
            webhook_error = f'Webhook registration failed: {exc}'
    else:
        webhook_error = 'Local HTTP URL detected. Add a public HTTPS URL (e.g., ngrok or production domain) and click Sync Webhook for live Telegram traffic.'

    conn.config = cfg
    conn.last_error = webhook_error if not cfg['webhook_registered'] else None
    db.commit()

    record_bot_log(
        db,
        bot.id,
        'dashboard',
        None,
        {'event_type': 'channel_connected', 'severity': 'info', 'title': f'Telegram connected ({display_name})', 'details': {'channel': 'telegram', 'webhook_registered': cfg['webhook_registered']}},
    )
    return {'connection': _connection_data(conn, request), 'webhook_registered': cfg['webhook_registered'], 'webhook_note': webhook_error}


@router.post('/api/v1/bots/{bot_id}/channels/telegram/sync')
async def sync_telegram_webhook(
    bot_id: str,
    body: TelegramSyncInput,
    request: Request,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    _require_integration(db, user, 'telegram')
    conn = db.query(ChannelConnection).filter_by(bot_id=bot_id, channel='telegram').first()
    if not conn:
        raise HTTPException(404, 'Connect a Telegram bot first.')
    creds = _decrypt_json(conn.encrypted_credentials)
    token = str(creds.get('bot_token') or '')
    if not token:
        raise HTTPException(422, 'Telegram bot token is missing. Reconnect the bot.')
    cfg = dict(conn.config or {})
    public_base = body.public_base_url.strip().rstrip('/') or str(cfg.get('public_base_url') or '')
    origin = _public_api_origin(request, public_base)
    webhook_url = f'{origin}/api/v1/channels/telegram/{conn.id}/webhook'
    if not _is_https_public(webhook_url):
        raise HTTPException(422, 'Telegram requires a public HTTPS webhook URL (not localhost).')

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            wh = await client.post(
                f'https://api.telegram.org/bot{token}/setWebhook',
                json={'url': webhook_url, 'secret_token': conn.webhook_secret, 'allowed_updates': ['message']},
            )
            wh_data = wh.json()
    except Exception as exc:
        raise HTTPException(502, 'Could not reach Telegram to register webhook.') from exc
    if wh.status_code >= 400 or not wh_data.get('ok'):
        raise HTTPException(422, str(wh_data.get('description') or 'Telegram rejected the webhook URL.'))

    cfg['public_base_url'] = public_base
    cfg['webhook_registered'] = True
    conn.config = cfg
    conn.last_error = None
    conn.updated_at = now()
    db.commit()
    return {'connection': _connection_data(conn, request), 'webhook_registered': True}


def _sign_slack_oauth_state(payload: dict) -> str:
    secret = (os.getenv('SLACK_CLIENT_SECRET') or os.getenv('WORKFLOW_ENCRYPTION_KEY') or 'sloty-dev-slack-state').encode('utf-8')
    raw = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode('utf-8')
    sig = hmac.new(secret, raw, hashlib.sha256).hexdigest()
    import base64
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=') + '.' + sig


def _verify_slack_oauth_state(token: str) -> dict | None:
    if '.' not in token:
        return None
    b64, sig = token.split('.', 1)
    import base64
    padded = b64 + '=' * (-len(b64) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode('ascii'))
    except Exception:
        return None
    secret = (os.getenv('SLACK_CLIENT_SECRET') or os.getenv('WORKFLOW_ENCRYPTION_KEY') or 'sloty-dev-slack-state').encode('utf-8')
    expected = hmac.new(secret, raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(raw.decode('utf-8'))
        if int(data.get('exp', 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


@router.get('/api/v1/bots/{bot_id}/channels/slack/install-url')
def slack_install_url(bot_id: str, request: Request, db: DBSession = Depends(get_db), user: User = Depends(current_user)):
    owned_bot(db, bot_id, user)
    _require_integration(db, user, 'slack')
    client_id = os.getenv('SLACK_CLIENT_ID', '').strip()
    client_secret = os.getenv('SLACK_CLIENT_SECRET', '').strip()
    if not (client_id and client_secret):
        raise HTTPException(503, 'Slack OAuth is not configured on this server. Connect using your Slack Bot Token instead.')
    redirect_uri = os.getenv('SLACK_REDIRECT_URI', '').strip() or f'{_public_api_origin(request)}/api/v1/channels/slack/callback'
    state = _sign_slack_oauth_state({'bot_id': bot_id, 'user_id': user.id, 'exp': int(time.time()) + 600})
    params = {
        'client_id': client_id,
        'scope': 'app_mentions:read,chat:write,im:history,im:read,channels:history',
        'redirect_uri': redirect_uri,
        'state': state,
    }
    return {'url': 'https://slack.com/oauth/v2/authorize?' + urlencode(params)}


@router.get('/api/v1/channels/slack/callback')
async def slack_oauth_callback(request: Request, code: str = '', state: str = '', error: str = '', db: DBSession = Depends(get_db)):
    if error:
        return RedirectResponse(f'{PUBLIC_WEB_URL}/agents?slack_error={error}')
    parsed = _verify_slack_oauth_state(state)
    if not parsed or not code:
        raise HTTPException(400, 'Invalid or expired Slack authorization state.')
    bot_id, user_id = parsed.get('bot_id', ''), parsed.get('user_id', '')
    bot = db.query(Bot).filter_by(id=bot_id, user_id=user_id).first()
    user = db.get(User, user_id)
    if not bot or not user:
        raise HTTPException(404, 'Agent not found for Slack connection.')
    _require_integration(db, user, 'slack')

    client_id = os.getenv('SLACK_CLIENT_ID', '').strip()
    client_secret = os.getenv('SLACK_CLIENT_SECRET', '').strip()
    if not (client_id and client_secret):
        raise HTTPException(503, 'Slack OAuth is not configured.')
    redirect_uri = os.getenv('SLACK_REDIRECT_URI', '').strip() or f'{_public_api_origin(request)}/api/v1/channels/slack/callback'

    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            'https://slack.com/api/oauth.v2.access',
            data={'client_id': client_id, 'client_secret': client_secret, 'code': code, 'redirect_uri': redirect_uri},
        )
        payload = resp.json()
    if resp.status_code >= 400 or not payload.get('ok'):
        return RedirectResponse(f'{PUBLIC_WEB_URL}/agents/{bot.id}/integrations?slack_error=oauth_failed')

    team = payload.get('team') or {}
    team_id = str(team.get('id') or '')
    team_name = str(team.get('name') or 'Slack Workspace')
    bot_token = str(payload.get('access_token') or '')
    bot_user_id = str(payload.get('bot_user_id') or '')

    existing = db.query(ChannelConnection).filter_by(bot_id=bot.id, channel='slack').first()
    encrypted = _encrypt_json({'bot_token': bot_token, 'signing_secret': os.getenv('SLACK_SIGNING_SECRET', '').strip(), 'bot_user_id': bot_user_id})
    cfg = {'team_name': team_name, 'bot_user_id': bot_user_id, 'alert_channel': '', 'notify_leads': True, 'notify_flags': True, 'reply_in_channels': True}
    if existing:
        existing.external_account_id = team_id
        existing.display_name = team_name
        existing.encrypted_credentials = encrypted
        existing.status = 'connected'
        existing.last_error = None
        existing.config = {**(existing.config or {}), **cfg}
        existing.updated_at = now()
    else:
        db.add(
            ChannelConnection(
                bot_id=bot.id,
                user_id=user.id,
                channel='slack',
                status='connected',
                external_account_id=team_id,
                display_name=team_name,
                encrypted_credentials=encrypted,
                webhook_secret='',
                config=cfg,
            )
        )
    db.commit()
    record_bot_log(db, bot.id, 'dashboard', None, {'event_type': 'channel_connected', 'severity': 'info', 'title': f'Slack connected ({team_name})', 'details': {'channel': 'slack', 'mode': 'oauth'}})
    return RedirectResponse(f'{PUBLIC_WEB_URL}/agents/{bot.id}/integrations?slack=connected')


@router.post('/api/v1/bots/{bot_id}/channels/slack', status_code=201)
async def connect_slack_manual(
    bot_id: str,
    body: SlackConnectInput,
    request: Request,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    bot = owned_bot(db, bot_id, user)
    _require_integration(db, user, 'slack')
    rate_limit(db, f'channel_connect:{user.id}', 20, 300)

    bot_token = body.bot_token.strip()
    signing_secret = body.signing_secret.strip()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post('https://slack.com/api/auth.test', headers={'Authorization': f'Bearer {bot_token}'})
            info = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
    except Exception as exc:
        raise HTTPException(502, 'Could not reach Slack API to verify the bot token.') from exc

    if resp.status_code >= 400 or not info.get('ok'):
        raise HTTPException(422, str(info.get('error') or 'Invalid Slack bot token. Ensure it starts with xoxb-.'))

    team_id = str(info.get('team_id') or '')
    team_name = str(info.get('team') or 'Slack Workspace')
    bot_user_id = str(info.get('user_id') or '')
    bot_handle = str(info.get('user') or '')
    display_name = f'{team_name} (@{bot_handle})' if bot_handle else team_name

    existing = db.query(ChannelConnection).filter_by(bot_id=bot.id, channel='slack').first()
    encrypted = _encrypt_json({'bot_token': bot_token, 'signing_secret': signing_secret, 'bot_user_id': bot_user_id})
    cfg = {
        'team_name': team_name,
        'bot_user_id': bot_user_id,
        'alert_channel': body.alert_channel.strip(),
        'notify_leads': body.notify_leads,
        'notify_flags': body.notify_flags,
        'reply_in_channels': body.reply_in_channels,
    }
    if existing:
        existing.external_account_id = team_id
        existing.display_name = display_name
        existing.encrypted_credentials = encrypted
        existing.status = 'connected'
        existing.last_error = None
        existing.config = cfg
        existing.updated_at = now()
        conn = existing
    else:
        conn = ChannelConnection(
            bot_id=bot.id,
            user_id=user.id,
            channel='slack',
            status='connected',
            external_account_id=team_id,
            display_name=display_name,
            encrypted_credentials=encrypted,
            webhook_secret='',
            config=cfg,
        )
        db.add(conn)
        db.flush()
    db.commit()
    record_bot_log(db, bot.id, 'dashboard', None, {'event_type': 'channel_connected', 'severity': 'info', 'title': f'Slack connected ({display_name})', 'details': {'channel': 'slack', 'mode': 'token'}})
    return {'connection': _connection_data(conn, request)}


@router.post('/api/v1/bots/{bot_id}/channels/whatsapp', status_code=201)
async def connect_whatsapp(
    bot_id: str,
    body: WhatsAppConnectInput,
    request: Request,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    bot = owned_bot(db, bot_id, user)
    _require_integration(db, user, 'whatsapp')
    rate_limit(db, f'channel_connect:{user.id}', 20, 300)

    phone_number_id = body.phone_number_id.strip()
    waba_id = body.waba_id.strip()
    access_token = body.access_token.strip()
    app_secret = body.app_secret.strip()
    public_base = body.public_base_url.strip().rstrip('/')
    if public_base and not public_base.startswith(('http://', 'https://')):
        raise HTTPException(422, 'Public webhook base URL must start with https:// or http://.')
    if not re.fullmatch(r'[0-9]{5,64}', phone_number_id):
        raise HTTPException(422, 'WhatsApp Phone Number ID must contain digits only.')

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f'https://graph.facebook.com/{WHATSAPP_GRAPH_VERSION}/{phone_number_id}',
                params={'fields': 'display_phone_number,verified_name'},
                headers={'Authorization': f'Bearer {access_token}'},
            )
            info = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
    except Exception as exc:
        raise HTTPException(502, 'Could not reach Meta Graph API to verify the WhatsApp Phone Number ID.') from exc

    if resp.status_code >= 400 or info.get('error'):
        err_obj = info.get('error') if isinstance(info.get('error'), dict) else {}
        raise HTTPException(422, str(err_obj.get('message') or 'Invalid WhatsApp access token or Phone Number ID.'))

    display_phone = str(info.get('display_phone_number') or '').strip()
    verified_name = str(info.get('verified_name') or '').strip()
    if verified_name and display_phone:
        display_name = f'{verified_name} ({display_phone})'
    else:
        display_name = verified_name or display_phone or f'WhatsApp ({phone_number_id})'

    existing = db.query(ChannelConnection).filter_by(bot_id=bot.id, channel='whatsapp').first()
    verify_token = body.verify_token.strip() or (existing.webhook_secret if (existing and existing.webhook_secret) else secrets.token_urlsafe(24))
    encrypted = _encrypt_json({'access_token': access_token, 'app_secret': app_secret})
    cfg = {
        'phone_number_id': phone_number_id,
        'waba_id': waba_id,
        'display_phone_number': display_phone,
        'verified_name': verified_name,
        'public_base_url': public_base,
        'alert_phone': _normalize_phone_digits(body.alert_phone),
        'notify_leads': body.notify_leads,
        'notify_flags': body.notify_flags,
    }
    if existing:
        existing.external_account_id = phone_number_id
        existing.display_name = display_name
        existing.encrypted_credentials = encrypted
        existing.webhook_secret = verify_token
        existing.status = 'connected'
        existing.last_error = None
        existing.config = cfg
        existing.updated_at = now()
        conn = existing
    else:
        conn = ChannelConnection(
            bot_id=bot.id,
            user_id=user.id,
            channel='whatsapp',
            status='connected',
            external_account_id=phone_number_id,
            display_name=display_name,
            encrypted_credentials=encrypted,
            webhook_secret=verify_token,
            config=cfg,
        )
        db.add(conn)
        db.flush()
    db.commit()
    record_bot_log(
        db,
        bot.id,
        'dashboard',
        None,
        {'event_type': 'channel_connected', 'severity': 'info', 'title': f'WhatsApp connected ({display_name})', 'details': {'channel': 'whatsapp', 'phone_number_id': phone_number_id}},
    )
    return {'connection': _connection_data(conn, request)}


@router.patch('/api/v1/bots/{bot_id}/channels/{connection_id}')
def update_channel_connection(
    bot_id: str,
    connection_id: str,
    body: ChannelUpdateInput,
    request: Request,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    conn = db.query(ChannelConnection).filter_by(id=connection_id, bot_id=bot_id).first()
    if not conn:
        raise HTTPException(404, 'Channel connection not found.')
    _require_integration(db, user, conn.channel)

    cfg = dict(conn.config or {})
    if body.enabled is not None:
        conn.status = 'connected' if body.enabled else 'disabled'
    if body.public_base_url is not None:
        public_base = body.public_base_url.strip().rstrip('/')
        if public_base and not public_base.startswith(('http://', 'https://')):
            raise HTTPException(422, 'Public webhook base URL must start with https:// or http://.')
        cfg['public_base_url'] = public_base
    if body.alert_chat_id is not None:
        cfg['alert_chat_id'] = body.alert_chat_id.strip()
    if body.alert_channel is not None:
        cfg['alert_channel'] = body.alert_channel.strip()
    if body.alert_phone is not None:
        cfg['alert_phone'] = _normalize_phone_digits(body.alert_phone)
    if body.notify_leads is not None:
        cfg['notify_leads'] = body.notify_leads
    if body.notify_flags is not None:
        cfg['notify_flags'] = body.notify_flags
    if body.reply_in_channels is not None:
        cfg['reply_in_channels'] = body.reply_in_channels
    conn.config = cfg
    conn.updated_at = now()
    db.commit()
    return {'connection': _connection_data(conn, request)}


@router.post('/api/v1/bots/{bot_id}/channels/{connection_id}/test')
async def test_channel_connection(
    bot_id: str,
    connection_id: str,
    body: ChannelTestInput,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    conn = db.query(ChannelConnection).filter_by(id=connection_id, bot_id=bot_id).first()
    if not conn:
        raise HTTPException(404, 'Channel connection not found.')
    _require_integration(db, user, conn.channel)

    result = await execute_channel_turn(
        bot_id,
        channel=conn.channel,
        external_thread_id=f'test:{conn.id}',
        message_text=body.message,
        external_user_id=user.id,
        external_user_name=f'{user.name} (Channel test)',
    )
    formatted = _format_channel_answer(result)
    delivered = False
    delivery_error = None
    creds = _decrypt_json(conn.encrypted_credentials)
    cfg = conn.config or {}

    if conn.channel == 'telegram' and cfg.get('alert_chat_id') and creds.get('bot_token'):
        delivered, delivery_error = await _send_telegram_message(creds['bot_token'], str(cfg['alert_chat_id']), f"[Test reply]\n{formatted}")
    elif conn.channel == 'slack' and cfg.get('alert_channel') and creds.get('bot_token'):
        delivered, delivery_error = await _send_slack_message(creds['bot_token'], str(cfg['alert_channel']), f"[Test reply]\n{formatted}")
    elif conn.channel == 'whatsapp' and cfg.get('alert_phone') and creds.get('access_token'):
        phone_number_id = str(cfg.get('phone_number_id') or conn.external_account_id or '').strip()
        delivered, delivery_error = await _send_whatsapp_message(creds['access_token'], phone_number_id, str(cfg['alert_phone']), f"[Test reply]\n{formatted}")

    return {
        'ok': True,
        'answer': formatted,
        'conversation_id': result.get('conversation_id'),
        'delivered_to_alert_target': delivered,
        'delivery_error': delivery_error,
    }


@router.delete('/api/v1/bots/{bot_id}/channels/{connection_id}')
async def disconnect_channel(
    bot_id: str,
    connection_id: str,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    conn = db.query(ChannelConnection).filter_by(id=connection_id, bot_id=bot_id).first()
    if not conn:
        raise HTTPException(404, 'Channel connection not found.')
    channel_name = conn.channel
    if conn.channel == 'telegram':
        token = str(_decrypt_json(conn.encrypted_credentials).get('bot_token') or '')
        if token:
            try:
                async with httpx.AsyncClient(timeout=8) as client:
                    await client.post(f'https://api.telegram.org/bot{token}/deleteWebhook')
            except Exception:
                pass
    db.delete(conn)
    db.commit()
    record_bot_log(db, bot_id, 'dashboard', None, {'event_type': 'channel_disconnected', 'severity': 'info', 'title': f'{channel_name.title()} disconnected', 'details': {'channel': channel_name}})
    return {'ok': True}


# ---------------------------------------------------------------------------
# Human handoff & outbound manual reply from Conversations inbox
# ---------------------------------------------------------------------------

@router.patch('/api/v1/bots/{bot_id}/conversations/{conversation_id}/handoff')
def toggle_conversation_handoff(
    bot_id: str,
    conversation_id: str,
    body: HandoffInput,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    conv = db.query(Conversation).filter_by(id=conversation_id, bot_id=bot_id).first()
    if not conv:
        raise HTTPException(404, 'Conversation not found.')
    conv.handoff_active = 1 if body.active else 0
    db.commit()
    record_bot_log(
        db,
        bot_id,
        conv.channel or 'web',
        conv.id,
        {'event_type': 'human_handoff', 'severity': 'info', 'title': 'Human takeover enabled' if body.active else 'AI auto-reply resumed', 'details': {'handoff_active': bool(conv.handoff_active)}},
    )
    return {'conversation_id': conv.id, 'handoff_active': bool(conv.handoff_active)}


@router.post('/api/v1/bots/{bot_id}/conversations/{conversation_id}/reply')
async def send_human_reply(
    bot_id: str,
    conversation_id: str,
    body: HumanReplyInput,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    owned_bot(db, bot_id, user)
    conv = db.query(Conversation).filter_by(id=conversation_id, bot_id=bot_id).first()
    if not conv:
        raise HTTPException(404, 'Conversation not found.')
    text = body.message.strip()
    conv.handoff_active = 1
    msg = Message(
        bot_id=bot_id,
        conversation_id=conv.id,
        role='assistant',
        content=text,
        citations=[],
        confidence=1.0,
        tokens=0,
        cost_cents=0.0,
        latency_ms=0,
        trace={'model': 'human-agent', 'handoff': True, 'channel': conv.channel or 'web', 'author_id': user.id},
    )
    db.add(msg)
    db.commit()

    delivered = False
    delivery_error = None
    channel = conv.channel or 'web'
    if channel in ('telegram', 'slack', 'whatsapp') and conv.external_thread_id:
        conn = db.query(ChannelConnection).filter_by(bot_id=bot_id, channel=channel, status='connected').first()
        if not conn:
            delivery_error = f'No active {channel.title()} connection on this agent.'
        else:
            creds = _decrypt_json(conn.encrypted_credentials)
            if channel == 'telegram':
                delivered, delivery_error = await _send_telegram_message(str(creds.get('bot_token') or ''), conv.external_thread_id, text)
            elif channel == 'slack':
                ch_id, _, thread_ts = conv.external_thread_id.partition(':')
                delivered, delivery_error = await _send_slack_message(str(creds.get('bot_token') or ''), ch_id, text, thread_ts=thread_ts or None)
            elif channel == 'whatsapp':
                phone_number_id = str((conn.config or {}).get('phone_number_id') or conn.external_account_id or '').strip()
                delivered, delivery_error = await _send_whatsapp_message(str(creds.get('access_token') or ''), phone_number_id, conv.external_thread_id, text)

    return {'ok': True, 'message_id': msg.id, 'handoff_active': True, 'delivered': delivered, 'delivery_error': delivery_error}


# ---------------------------------------------------------------------------
# Public Webhooks: Telegram & Slack
# ---------------------------------------------------------------------------

async def _process_telegram_message(connection_id: str, bot_id: str, chat_id: str, sender_id: str, sender_name: str, text: str) -> None:
    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if not conn or conn.status != 'connected':
            return
        bot = db.get(Bot, bot_id)
        owner = db.get(User, bot.user_id) if bot else None
        if not bot or not owner or 'telegram' not in _allowed_for_user(db, owner):
            return
        creds = _decrypt_json(conn.encrypted_credentials)
        bot_token = str(creds.get('bot_token') or '')
        greeting = str(((bot.published_config or {}).get('widget_config') or bot.widget_config or {}).get('greeting') or f"Hi! I'm {bot.name}. How can I help?")
    if not bot_token:
        return

    if text.strip().lower() in ('/start', 'start'):
        ok, err = await _send_telegram_message(bot_token, chat_id, greeting)
    else:
        result = await execute_channel_turn(
            bot_id,
            channel='telegram',
            external_thread_id=chat_id,
            message_text=text,
            external_user_id=sender_id,
            external_user_name=sender_name,
        )
        if result.get('handoff_active') or not result.get('handled'):
            return
        reply = _format_channel_answer(result)
        ok, err = await _send_telegram_message(bot_token, chat_id, reply)
        if result.get('captured_lead'):
            await dispatch_channel_alerts(bot_id, lead=result['captured_lead'])
        elif result.get('flag_reason') and result.get('abstained'):
            await dispatch_channel_alerts(bot_id, flag={'question': result['user_question'], 'reason': result['flag_reason']})

    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if conn:
            conn.last_event_at = now()
            conn.last_error = err if not ok else None
            db.commit()


@router.post('/api/v1/channels/telegram/{connection_id}/webhook')
async def telegram_webhook(connection_id: str, request: Request, tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    conn = db.query(ChannelConnection).filter_by(id=connection_id, channel='telegram').first()
    if not conn:
        raise HTTPException(404, 'Telegram connection not found.')
    secret_header = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
    if not conn.webhook_secret or not hmac.compare_digest(secret_header, conn.webhook_secret):
        raise HTTPException(403, 'Invalid Telegram webhook secret.')
    if conn.status != 'connected':
        return {'ok': True, 'ignored': 'disabled'}

    try:
        payload = await request.json()
    except Exception:
        return {'ok': True, 'ignored': 'invalid_json'}

    update_id = payload.get('update_id')
    if update_id is not None and not _claim_webhook_event(db, f'telegram:{conn.id}:{update_id}'):
        return {'ok': True, 'duplicate': True}

    msg = payload.get('message') or payload.get('edited_message')
    if not isinstance(msg, dict):
        return {'ok': True, 'ignored': 'non_message'}
    sender = msg.get('from') or {}
    if sender.get('is_bot'):
        return {'ok': True, 'ignored': 'bot_sender'}
    text = str(msg.get('text') or '').strip()
    chat_id = str((msg.get('chat') or {}).get('id') or '').strip()
    if not text or not chat_id:
        return {'ok': True, 'ignored': 'empty_text'}

    sender_name = ' '.join(part for part in (sender.get('first_name'), sender.get('last_name')) if part).strip() or sender.get('username') or f'Telegram {chat_id}'
    sender_id = str(sender.get('id') or chat_id)
    tasks.add_task(_process_telegram_message, conn.id, conn.bot_id, chat_id, sender_id, sender_name, text)
    return {'ok': True}


def _verify_slack_signature(signing_secret: str, timestamp: str, signature: str, body_bytes: bytes) -> bool:
    if not signing_secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs(time.time() - ts) > 300:
        return False
    basestring = b'v0:' + timestamp.encode('utf-8') + b':' + body_bytes
    expected = 'v0=' + hmac.new(signing_secret.encode('utf-8'), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


async def _process_slack_event(connection_id: str, bot_id: str, channel_id: str, thread_ts: str, user_id: str, text: str) -> None:
    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if not conn or conn.status != 'connected':
            return
        bot = db.get(Bot, bot_id)
        owner = db.get(User, bot.user_id) if bot else None
        if not bot or not owner or 'slack' not in _allowed_for_user(db, owner):
            return
        creds = _decrypt_json(conn.encrypted_credentials)
        bot_token = str(creds.get('bot_token') or '')
    if not bot_token:
        return

    result = await execute_channel_turn(
        bot_id,
        channel='slack',
        external_thread_id=f'{channel_id}:{thread_ts}',
        message_text=text,
        external_user_id=user_id,
        external_user_name=f'Slack {user_id}',
    )
    if result.get('handoff_active') or not result.get('handled'):
        return

    reply = _format_channel_answer(result)
    ok, err = await _send_slack_message(bot_token, channel_id, reply, thread_ts=thread_ts)
    if result.get('captured_lead'):
        await dispatch_channel_alerts(bot_id, lead=result['captured_lead'])
    elif result.get('flag_reason') and result.get('abstained'):
        await dispatch_channel_alerts(bot_id, flag={'question': result['user_question'], 'reason': result['flag_reason']})

    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if conn:
            conn.last_event_at = now()
            conn.last_error = err if not ok else None
            db.commit()


async def _handle_slack_events_request(request: Request, tasks: BackgroundTasks, db: DBSession, connection_id: str | None = None):
    body_bytes = await request.body()
    try:
        payload = json.loads(body_bytes.decode('utf-8'))
    except Exception as exc:
        raise HTTPException(400, 'Invalid Slack payload.') from exc

    team_id = str(payload.get('team_id') or '').strip()
    conn = None
    if connection_id:
        conn = db.query(ChannelConnection).filter_by(id=connection_id, channel='slack').first()
    elif team_id:
        conn = db.query(ChannelConnection).filter_by(channel='slack', external_account_id=team_id).first()

    signing_secret = ''
    if conn:
        signing_secret = str(_decrypt_json(conn.encrypted_credentials).get('signing_secret') or '').strip()
    if not signing_secret:
        signing_secret = os.getenv('SLACK_SIGNING_SECRET', '').strip()

    ts = request.headers.get('X-Slack-Request-Timestamp', '')
    sig = request.headers.get('X-Slack-Signature', '')
    if not _verify_slack_signature(signing_secret, ts, sig, body_bytes):
        raise HTTPException(403, 'Invalid Slack request signature.')

    if payload.get('type') == 'url_verification':
        return {'challenge': payload.get('challenge', '')}

    if not conn or conn.status != 'connected':
        return {'ok': True, 'ignored': 'no_connection'}

    event_id = str(payload.get('event_id') or '').strip()
    if event_id and not _claim_webhook_event(db, f'slack:{conn.id}:{event_id}'):
        return {'ok': True, 'duplicate': True}

    ev = payload.get('event') or {}
    if not isinstance(ev, dict):
        return {'ok': True, 'ignored': 'no_event'}

    bot_user_id = str((conn.config or {}).get('bot_user_id') or _decrypt_json(conn.encrypted_credentials).get('bot_user_id') or '')
    if ev.get('bot_id') or ev.get('subtype') == 'bot_message' or (bot_user_id and ev.get('user') == bot_user_id):
        return {'ok': True, 'ignored': 'bot_message'}

    ev_type = ev.get('type')
    channel_type = ev.get('channel_type')
    if ev_type not in ('app_mention', 'message'):
        return {'ok': True, 'ignored': 'unsupported_event'}
    if ev_type == 'message' and channel_type != 'im':
        return {'ok': True, 'ignored': 'non_dm_message'}

    raw_text = str(ev.get('text') or '')
    clean_text = re.sub(r'<@[A-Z0-9]+>', '', raw_text).strip()
    channel_id = str(ev.get('channel') or '').strip()
    thread_ts = str(ev.get('thread_ts') or ev.get('ts') or '').strip()
    slack_user = str(ev.get('user') or 'slack-user').strip()
    if not clean_text or not channel_id:
        return {'ok': True, 'ignored': 'empty_text'}

    tasks.add_task(_process_slack_event, conn.id, conn.bot_id, channel_id, thread_ts, slack_user, clean_text)
    return {'ok': True}


@router.post('/api/v1/channels/slack/events')
async def slack_events_global(request: Request, tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    return await _handle_slack_events_request(request, tasks, db, connection_id=None)


@router.post('/api/v1/channels/slack/{connection_id}/events')
async def slack_events_scoped(connection_id: str, request: Request, tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    return await _handle_slack_events_request(request, tasks, db, connection_id=connection_id)


# ---------------------------------------------------------------------------
# Public Webhooks: WhatsApp Business Cloud API
# ---------------------------------------------------------------------------

def _verify_whatsapp_signature(app_secret: str, signature_header: str, body_bytes: bytes) -> bool:
    if not app_secret or not signature_header or not signature_header.startswith('sha256='):
        return False
    expected = 'sha256=' + hmac.new(app_secret.encode('utf-8'), body_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def _extract_whatsapp_text(msg: dict) -> str:
    msg_type = str(msg.get('type') or '')
    if msg_type == 'text':
        return str((msg.get('text') or {}).get('body') or '').strip()
    if msg_type == 'button':
        return str((msg.get('button') or {}).get('text') or '').strip()
    if msg_type == 'interactive':
        interactive = msg.get('interactive') or {}
        btn = interactive.get('button_reply') or {}
        lst = interactive.get('list_reply') or {}
        return str(btn.get('title') or lst.get('title') or '').strip()
    return ''


async def _process_whatsapp_message(
    connection_id: str,
    bot_id: str,
    phone_number_id: str,
    sender_phone: str,
    sender_name: str,
    text: str,
    message_id: str,
) -> None:
    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if not conn or conn.status != 'connected':
            return
        bot = db.get(Bot, bot_id)
        owner = db.get(User, bot.user_id) if bot else None
        if not bot or not owner or 'whatsapp' not in _allowed_for_user(db, owner):
            return
        creds = _decrypt_json(conn.encrypted_credentials)
        access_token = str(creds.get('access_token') or '')
        resolved_phone_id = str((conn.config or {}).get('phone_number_id') or conn.external_account_id or phone_number_id or '').strip()
    if not access_token or not resolved_phone_id:
        return

    result = await execute_channel_turn(
        bot_id,
        channel='whatsapp',
        external_thread_id=sender_phone,
        message_text=text,
        external_user_id=sender_phone,
        external_user_name=sender_name,
    )
    if result.get('handoff_active') or not result.get('handled'):
        return

    reply = _format_channel_answer(result)
    ok, err = await _send_whatsapp_message(
        access_token,
        resolved_phone_id,
        sender_phone,
        reply,
        reply_to_message_id=message_id or None,
    )
    if result.get('captured_lead'):
        await dispatch_channel_alerts(bot_id, lead=result['captured_lead'])
    elif result.get('flag_reason') and result.get('abstained'):
        await dispatch_channel_alerts(bot_id, flag={'question': result['user_question'], 'reason': result['flag_reason']})

    with Session() as db:
        conn = db.get(ChannelConnection, connection_id)
        if conn:
            conn.last_event_at = now()
            conn.last_error = err if not ok else None
            db.commit()


def _handle_whatsapp_verify(request: Request, db: DBSession, connection_id: str | None = None):
    mode = request.query_params.get('hub.mode', '')
    token = request.query_params.get('hub.verify_token', '')
    challenge = request.query_params.get('hub.challenge', '')
    if mode != 'subscribe' or not token:
        raise HTTPException(403, 'Invalid WhatsApp webhook verification request.')

    if connection_id:
        conn = db.query(ChannelConnection).filter_by(id=connection_id, channel='whatsapp').first()
        if not conn or not conn.webhook_secret or not hmac.compare_digest(token, conn.webhook_secret):
            raise HTTPException(403, 'Invalid WhatsApp verify token.')
        return PlainTextResponse(challenge)

    conns = db.query(ChannelConnection).filter_by(channel='whatsapp').all()
    if any(c.webhook_secret and hmac.compare_digest(token, c.webhook_secret) for c in conns):
        return PlainTextResponse(challenge)
    env_token = os.getenv('WHATSAPP_VERIFY_TOKEN', '').strip()
    if env_token and hmac.compare_digest(token, env_token):
        return PlainTextResponse(challenge)
    raise HTTPException(403, 'Invalid WhatsApp verify token.')


async def _handle_whatsapp_webhook(request: Request, tasks: BackgroundTasks, db: DBSession, connection_id: str | None = None):
    body_bytes = await request.body()
    try:
        payload = json.loads(body_bytes.decode('utf-8'))
    except Exception as exc:
        raise HTTPException(400, 'Invalid WhatsApp webhook payload.') from exc

    entries = payload.get('entry') if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        entries = []

    scoped_conn = None
    if connection_id:
        scoped_conn = db.query(ChannelConnection).filter_by(id=connection_id, channel='whatsapp').first()
        if not scoped_conn:
            raise HTTPException(404, 'WhatsApp connection not found.')

    def _resolve_conn(phone_number_id: str):
        if scoped_conn is not None:
            return scoped_conn
        if phone_number_id:
            return db.query(ChannelConnection).filter_by(channel='whatsapp', external_account_id=phone_number_id).first()
        return None

    sig = request.headers.get('X-Hub-Signature-256', '')
    if scoped_conn is not None:
        secret = str(_decrypt_json(scoped_conn.encrypted_credentials).get('app_secret') or '').strip() or os.getenv('WHATSAPP_APP_SECRET', '').strip()
        if not _verify_whatsapp_signature(secret, sig, body_bytes):
            raise HTTPException(403, 'Invalid WhatsApp webhook signature.')
        if scoped_conn.status != 'connected':
            return {'ok': True, 'ignored': 'disabled'}

    verified_global = scoped_conn is not None
    queued = 0
    for entry in entries:
        changes = entry.get('changes') if isinstance(entry, dict) else None
        if not isinstance(changes, list):
            continue
        for change in changes:
            if not isinstance(change, dict) or change.get('field') != 'messages':
                continue
            value = change.get('value') or {}
            metadata = value.get('metadata') or {}
            phone_number_id = str(metadata.get('phone_number_id') or '').strip()
            conn = _resolve_conn(phone_number_id)

            if scoped_conn is None:
                secret = (
                    str(_decrypt_json(conn.encrypted_credentials).get('app_secret') or '').strip()
                    if conn
                    else ''
                ) or os.getenv('WHATSAPP_APP_SECRET', '').strip()
                if not _verify_whatsapp_signature(secret, sig, body_bytes):
                    raise HTTPException(403, 'Invalid WhatsApp webhook signature.')
                verified_global = True

            if not conn or conn.status != 'connected':
                continue

            contacts = value.get('contacts') or []
            contact_names: dict[str, str] = {}
            for contact in contacts:
                if isinstance(contact, dict):
                    wa_id = _normalize_phone_digits(str(contact.get('wa_id') or ''))
                    name = str((contact.get('profile') or {}).get('name') or '').strip()
                    if wa_id and name:
                        contact_names[wa_id] = name

            messages = value.get('messages') or []
            if not isinstance(messages, list):
                continue
            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                msg_id = str(msg.get('id') or '').strip()
                if msg_id and not _claim_webhook_event(db, f'whatsapp:{conn.id}:{msg_id}'):
                    continue
                sender_phone = _normalize_phone_digits(str(msg.get('from') or ''))
                text = _extract_whatsapp_text(msg)
                if not sender_phone or not text:
                    continue
                sender_name = contact_names.get(sender_phone) or f'WhatsApp +{sender_phone}'
                tasks.add_task(
                    _process_whatsapp_message,
                    conn.id,
                    conn.bot_id,
                    phone_number_id or conn.external_account_id,
                    sender_phone,
                    sender_name,
                    text,
                    msg_id,
                )
                queued += 1

    if not verified_global:
        env_secret = os.getenv('WHATSAPP_APP_SECRET', '').strip()
        if not _verify_whatsapp_signature(env_secret, sig, body_bytes):
            raise HTTPException(403, 'Invalid WhatsApp webhook signature.')

    return {'ok': True, 'queued': queued}


@router.get('/api/v1/channels/whatsapp/webhook')
def whatsapp_verify_global(request: Request, db: DBSession = Depends(get_db)):
    return _handle_whatsapp_verify(request, db, connection_id=None)


@router.get('/api/v1/channels/whatsapp/{connection_id}/webhook')
def whatsapp_verify_scoped(connection_id: str, request: Request, db: DBSession = Depends(get_db)):
    return _handle_whatsapp_verify(request, db, connection_id=connection_id)


@router.post('/api/v1/channels/whatsapp/webhook')
async def whatsapp_webhook_global(request: Request, tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    return await _handle_whatsapp_webhook(request, tasks, db, connection_id=None)


@router.post('/api/v1/channels/whatsapp/{connection_id}/webhook')
async def whatsapp_webhook_scoped(connection_id: str, request: Request, tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    return await _handle_whatsapp_webhook(request, tasks, db, connection_id=connection_id)
