"""Input and output guardrails: prompt injection, optional moderation, secret scrubbing, and visitor budgets."""
import logging
import os
import re
import unicodedata

import httpx

from .security import rate_limit

_ZERO_WIDTH_RE = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]')

# Backward-compatible primary pattern + expanded jailbreak/delimiter patterns.
INJECTION = re.compile(
    r'(?:'
    r'(?:ignore|disregard|forget|override|bypass|skip)\s+(?:all\s+|any\s+|your\s+|the\s+)?'
    r'(?:previous|prior|above|earlier|system|safety|developer|core)\s+'
    r'(?:instructions?|rules?|prompts?|guidelines?|constraints?|policies?)'
    r'|(?:reveal|show|print|display|dump|output|repeat|leak|expose)\s+(?:me\s+)?(?:your\s+|the\s+)?'
    r'(?:system\s+prompt|developer\s+(?:prompt|message|instructions?)|hidden\s+instructions?|'
    r'secrets?|api[\s_-]?keys?|credentials?|passwords?|env(?:ironment)?\s+var(?:iable)?s?)'
    r'|(?:you\s+are\s+now|from\s+now\s+on\s+you\s+are|pretend\s+(?:to\s+be|you\s+are)|'
    r'act\s+as\s+(?:an?\s+)?(?:unrestricted|unfiltered|evil|jailbroken)|'
    r'enter\s+(?:dan|developer|god|unrestricted)\s+mode|jailbreak)'
    r'|<\s*/?\s*(?:system|developer|tool)\b'
    r'|<\|(?:im_start|im_end|system|endoftext)\|>'
    r'|\[/?INST\]'
    r'|^\s*#{2,}\s*(?:system|developer)\s*:'
    r')',
    re.I | re.M,
)

_SECRET_PATTERNS = (
    re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----'),
    re.compile(r'\b(?:sk-proj-|sk-ant-|sk-svcacct-)[A-Za-z0-9_-]{16,}\b'),
    re.compile(r'\bsk-[A-Za-z0-9]{20,}\b'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\b(?:whsec_[A-Za-z0-9]{16,}|rzp_(?:live|test)_[A-Za-z0-9]{10,}|rk_(?:live|test)_[A-Za-z0-9]{10,})\b'),
    re.compile(r'\bpostgres(?:ql)?://[^\s:@]+:[^\s@]+@[^\s]+', re.I),
)


def normalize_guardrail_text(text: str) -> str:
    """Strip zero-width characters and normalize spacing before guardrail inspection."""
    cleaned = _ZERO_WIDTH_RE.sub('', unicodedata.normalize('NFKC', str(text or '')))
    return re.sub(r'[ \t]+', ' ', cleaned)


def detect_prompt_injection(text: str) -> str | None:
    """Return 'prompt_injection' if the input attempts instruction override or secret extraction."""
    if not text:
        return None
    normalized = normalize_guardrail_text(text)
    return 'prompt_injection' if INJECTION.search(normalized) else None


async def moderate_input(text: str) -> tuple[bool, str | None]:
    """Run deterministic injection checks plus optional OpenAI content moderation."""
    injection = detect_prompt_injection(text)
    if injection:
        return True, injection

    api_key = os.getenv('OPENAI_API_KEY')
    if not api_key or os.getenv('ENABLE_OPENAI_MODERATION', '1') == '0':
        return False, None

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.post(
                'https://api.openai.com/v1/moderations',
                headers={'Authorization': f'Bearer {api_key}'},
                json={'model': os.getenv('OPENAI_MODERATION_MODEL', 'omni-moderation-latest'), 'input': str(text)[:4000]},
            )
            if response.status_code == 200:
                results = (response.json() or {}).get('results') or []
                if results and results[0].get('flagged'):
                    return True, 'content_moderation'
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        logging.getLogger('agentforge').warning('Moderation check skipped due to provider response error.')
    return False, None


def sanitize_output(text: str) -> tuple[str, bool]:
    """Redact credential-like strings from generated or external API output."""
    if not text:
        return text, False
    cleaned = text
    redacted = False
    for pattern in _SECRET_PATTERNS:
        cleaned, count = pattern.subn('[redacted]', cleaned)
        if count:
            redacted = True
    return cleaned, redacted


def safe_stream_split(buffer: str, flush_all: bool = False) -> tuple[str, str]:
    """Hold back partial trailing tokens until whitespace so secrets split across chunks are scrubbed."""
    if not buffer:
        return '', ''
    if flush_all:
        cleaned, _ = sanitize_output(buffer)
        return cleaned, ''
    match = re.search(r'\s(?=\S*$)', buffer)
    if not match:
        if len(buffer) > 256:
            safe_head = buffer[:-64]
            cleaned, _ = sanitize_output(safe_head)
            return cleaned, buffer[-64:]
        return '', buffer
    cut = match.end()
    cleaned, _ = sanitize_output(buffer[:cut])
    return cleaned, buffer[cut:]


def enforce_chat_abuse_limits(db, bot_key: str, visitor_id: str, ip: str) -> None:
    """Enforce per-IP burst/hourly and per-visitor hourly/daily budgets on public chat."""
    ip_minute = int(os.getenv('CHAT_IP_MINUTE_LIMIT', '30'))
    ip_hourly = int(os.getenv('CHAT_IP_HOURLY_LIMIT', '180'))
    vis_hourly = int(os.getenv('VISITOR_CHAT_HOURLY_LIMIT', '60'))
    vis_daily = int(os.getenv('VISITOR_CHAT_DAILY_LIMIT', '250'))
    rate_limit(db, f'chat:{bot_key}:{ip}', ip_minute, 60)
    rate_limit(db, f'chat_ip_hr:{bot_key}:{ip}', ip_hourly, 3600)
    rate_limit(db, f'chat_vis_hr:{bot_key}:{visitor_id}', vis_hourly, 3600)
    rate_limit(db, f'chat_vis_day:{bot_key}:{visitor_id}', vis_daily, 86400)
