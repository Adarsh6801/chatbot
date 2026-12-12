"""Persisted subscription plan definitions shared by checkout, quota checks, and app integrations."""
import json
import os
from .config import PLANS
from .database import AppSetting

INTEGRATION_CATALOG = [
    {
        'id': 'telegram',
        'name': 'Telegram',
        'tagline': 'Connect a @BotFather bot for 2-way customer chats and owner alerts.',
        'doc_slug': 'connect-telegram-bot',
        'available': True,
    },
    {
        'id': 'slack',
        'name': 'Slack',
        'tagline': 'Reply to @mentions and DMs inside Slack and route lead/gap alerts.',
        'doc_slug': 'connect-slack-workspace',
        'available': True,
    },
    {
        'id': 'whatsapp',
        'name': 'WhatsApp Business',
        'tagline': 'Official Meta Cloud API replies, quick buttons, and QR-to-WhatsApp.',
        'doc_slug': 'connect-whatsapp-business',
        'available': False,
        'phase': 'next',
    },
]
INTEGRATION_ORDER = [item['id'] for item in INTEGRATION_CATALOG]
VALID_INTEGRATIONS = set(INTEGRATION_ORDER)


def default_plan_integrations(slug: str) -> list[str]:
    normalized = str(slug or '').strip().lower()
    if normalized == 'free':
        return []
    if normalized == 'team':
        return ['telegram', 'slack', 'whatsapp']
    return ['telegram', 'slack']


def normalize_plan_integrations(raw, slug: str = '') -> list[str]:
    if raw is None:
        return default_plan_integrations(slug)
    if not isinstance(raw, list):
        return default_plan_integrations(slug)
    selected = {str(item).strip().lower() for item in raw if str(item).strip().lower() in VALID_INTEGRATIONS}
    return [item for item in INTEGRATION_ORDER if item in selected]


def get_plan_catalog(db):
    setting = db.get(AppSetting, 'plan_catalog')
    if setting:
        try:
            rows = json.loads(setting.value)
            if isinstance(rows, list):
                normalized = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    item = dict(row)
                    item['integrations'] = normalize_plan_integrations(item.get('integrations'), item.get('slug', ''))
                    normalized.append(item)
                return normalized
        except (ValueError, TypeError):
            pass
    rows = []
    for slug, limits in PLANS.items():
        rows.append({
            'slug': slug, 'name': slug.title(), 'active': True, **limits,
            'integrations': default_plan_integrations(slug),
            'stripe_price_id': os.getenv(f'STRIPE_{slug.upper()}_PRICE_ID', ''),
            'stripe_product_id': '', 'stripe_interval': 'month', 'stripe_interval_count': 1,
            'stripe_amount': None, 'stripe_currency': 'USD',
            'razorpay_plan_id': os.getenv(f'RAZORPAY_{slug.upper()}_PLAN_ID', ''),
            'razorpay_interval': 'month', 'razorpay_interval_count': 1,
            'razorpay_amount': None, 'razorpay_currency': 'INR',
        })
    return rows


def get_plan(db, slug):
    return next((p for p in get_plan_catalog(db) if p.get('slug') == slug and p.get('active', True)), None)


def get_plan_limits(db, slug):
    plan = next((p for p in get_plan_catalog(db) if p.get('slug') == slug), None)
    if plan:
        return {key: int(plan.get(key, 0) or 0) for key in ('bots', 'documents', 'tokens')}
    return PLANS.get(slug, PLANS['free'])


def get_plan_integrations(db, slug: str) -> list[str]:
    plan = next((p for p in get_plan_catalog(db) if p.get('slug') == slug), None)
    if plan:
        return normalize_plan_integrations(plan.get('integrations'), slug)
    return default_plan_integrations(slug)


def user_allowed_integrations(db, user, free_expired: bool = False) -> list[str]:
    if not user or not getattr(user, 'is_active', 1):
        return []
    if getattr(user, 'plan', 'free') == 'free' and free_expired:
        return []
    return get_plan_integrations(db, getattr(user, 'plan', 'free'))


def provider_plan_slug(db, provider, provider_id):
    key = 'stripe_price_id' if provider == 'stripe' else 'razorpay_plan_id'
    return next((p['slug'] for p in get_plan_catalog(db) if p.get(key) == provider_id and p.get('active', True)), None)
