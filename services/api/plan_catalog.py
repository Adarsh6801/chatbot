"""Persisted subscription plan definitions shared by checkout, quota checks, and app integrations."""
import json
import os
from .config import PLANS
from .database import AppSetting, CustomPlan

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
        'available': True,
    },
]
INTEGRATION_ORDER = [item['id'] for item in INTEGRATION_CATALOG]
VALID_INTEGRATIONS = set(INTEGRATION_ORDER)

FEATURE_CATALOG = [
    {
        'id': 'workflows',
        'name': 'Visual Workflow Studio',
        'description': 'Design, test, and publish custom workflow graphs and API nodes.',
    },
    {
        'id': 'api_keys',
        'name': 'Developer API Keys',
        'description': 'Create and use owner-scoped REST API keys for external integrations.',
    },
    {
        'id': 'version_history',
        'name': 'Agent Version History',
        'description': 'Save draft checkpoints and restore published major versions.',
    },
    {
        'id': 'analytics',
        'name': 'Analytics & Evals',
        'description': 'Access detailed agent analytics, confidence trends, and evaluation runs.',
    },
    {
        'id': 'lead_inbox',
        'name': 'Lead Inbox & QR Toolkit',
        'description': 'View captured leads, ROI digest summaries, and QR counter toolkit.',
    },
    {
        'id': 'custom_branding',
        'name': 'Custom Widget & Templates',
        'description': 'Apply custom chat templates, logos, and widget styling.',
    },
    {
        'id': 'multilingual',
        'name': 'Multi-Language & Romanized AI',
        'description': 'Hindi, Bengali, Telugu, Tamil, Urdu, Malayalam, Kannada + English-script forms (Hinglish, Manglish, etc.).',
    },
]
FEATURE_ORDER = [item['id'] for item in FEATURE_CATALOG]
VALID_FEATURES = set(FEATURE_ORDER)


def default_plan_crawl_limits(slug: str) -> dict[str, int]:
    normalized = str(slug or '').strip().lower()
    if normalized == 'free':
        return {'crawl_pages': 5, 'catalog_products': 10}
    if normalized == 'starter':
        return {'crawl_pages': 25, 'catalog_products': 100}
    if normalized == 'pro':
        return {'crawl_pages': 100, 'catalog_products': 500}
    if normalized == 'team':
        return {'crawl_pages': 300, 'catalog_products': 2000}
    return {'crawl_pages': 50, 'catalog_products': 250}


def default_plan_features(slug: str) -> list[str]:
    normalized = str(slug or '').strip().lower()
    if normalized in ('free', 'starter'):
        return ['workflows', 'api_keys', 'analytics', 'lead_inbox', 'custom_branding']
    return list(FEATURE_ORDER)


def normalize_plan_features(raw, slug: str = '') -> list[str]:
    if raw is None or not isinstance(raw, list):
        return default_plan_features(slug)
    selected = {str(item).strip().lower() for item in raw if str(item).strip().lower() in VALID_FEATURES}
    return [item for item in FEATURE_ORDER if item in selected]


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
                    defaults = default_plan_crawl_limits(item.get('slug', ''))
                    item['integrations'] = normalize_plan_integrations(item.get('integrations'), item.get('slug', ''))
                    item['features'] = normalize_plan_features(item.get('features'), item.get('slug', ''))
                    if item.get('crawl_pages') is None:
                        item['crawl_pages'] = defaults['crawl_pages']
                    else:
                        item['crawl_pages'] = max(1, int(item['crawl_pages']))
                    if item.get('catalog_products') is None:
                        item['catalog_products'] = defaults['catalog_products']
                    else:
                        item['catalog_products'] = max(0, int(item['catalog_products']))
                    normalized.append(item)
                return normalized
        except (ValueError, TypeError):
            pass
    rows = []
    for slug, limits in PLANS.items():
        crawl_defaults = default_plan_crawl_limits(slug)
        rows.append({
            'slug': slug, 'name': slug.title(), 'active': True, **limits,
            **crawl_defaults,
            'integrations': default_plan_integrations(slug),
            'features': default_plan_features(slug),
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
    crawl_defaults = default_plan_crawl_limits(slug)
    if plan:
        return {
            'bots': int(plan.get('bots', 0) or 0),
            'documents': int(plan.get('documents', 0) or 0),
            'tokens': int(plan.get('tokens', 0) or 0),
            'crawl_pages': int(plan.get('crawl_pages') if plan.get('crawl_pages') is not None else crawl_defaults['crawl_pages']),
            'catalog_products': int(plan.get('catalog_products') if plan.get('catalog_products') is not None else crawl_defaults['catalog_products']),
        }
    return {**PLANS.get(slug, PLANS['free']), **crawl_defaults}


def get_custom_plan_for_user(db, user_id: str) -> CustomPlan | None:
    if not user_id:
        return None
    return db.query(CustomPlan).filter_by(user_id=user_id).first()


def serialize_custom_plan(cp: CustomPlan | None) -> dict | None:
    if not cp:
        return None
    return {
        'id': cp.id,
        'user_id': cp.user_id,
        'name': cp.name,
        'amount': cp.amount,
        'currency': cp.currency,
        'interval': cp.interval,
        'interval_count': cp.interval_count,
        'bots': int(cp.bots or 0),
        'documents': int(cp.documents or 0),
        'tokens': int(cp.tokens or 0),
        'crawl_pages': int(getattr(cp, 'crawl_pages', 100) or 100),
        'catalog_products': int(getattr(cp, 'catalog_products', 500) if getattr(cp, 'catalog_products', None) is not None else 500),
        'integrations': normalize_plan_integrations(cp.integrations, 'custom'),
        'features': normalize_plan_features(cp.features, 'custom'),
        'razorpay_plan_id': cp.razorpay_plan_id or '',
        'status': cp.status,
        'notes': cp.notes or '',
        'checkout_available': bool(cp.razorpay_plan_id and cp.status in ('ready', 'active')),
        'created_at': cp.created_at,
        'updated_at': cp.updated_at,
    }


def get_user_plan_limits(db, user) -> dict[str, int]:
    if user and getattr(user, 'plan', 'free') == 'custom':
        cp = get_custom_plan_for_user(db, getattr(user, 'id', ''))
        if cp and cp.status != 'disabled':
            return {
                'bots': int(cp.bots or 0),
                'documents': int(cp.documents or 0),
                'tokens': int(cp.tokens or 0),
                'crawl_pages': int(getattr(cp, 'crawl_pages', 100) or 100),
                'catalog_products': int(getattr(cp, 'catalog_products', 500) if getattr(cp, 'catalog_products', None) is not None else 500),
            }
        return get_plan_limits(db, 'free')
    return get_plan_limits(db, getattr(user, 'plan', 'free') if user else 'free')


def get_plan_integrations(db, slug: str) -> list[str]:
    plan = next((p for p in get_plan_catalog(db) if p.get('slug') == slug), None)
    if plan:
        return normalize_plan_integrations(plan.get('integrations'), slug)
    return default_plan_integrations(slug)


def user_allowed_integrations(db, user, free_expired: bool = False) -> list[str]:
    if not user or not getattr(user, 'is_active', 1):
        return []
    plan_slug = getattr(user, 'plan', 'free')
    if plan_slug == 'free' and free_expired:
        return []
    if plan_slug == 'custom':
        cp = get_custom_plan_for_user(db, getattr(user, 'id', ''))
        if not cp or cp.status == 'disabled':
            return []
        return normalize_plan_integrations(cp.integrations, 'custom')
    return get_plan_integrations(db, plan_slug)


def get_plan_features(db, slug: str) -> list[str]:
    plan = next((p for p in get_plan_catalog(db) if p.get('slug') == slug), None)
    if plan:
        return normalize_plan_features(plan.get('features'), slug)
    return default_plan_features(slug)


def user_allowed_features(db, user, free_expired: bool = False) -> list[str]:
    if not user or not getattr(user, 'is_active', 1):
        return []
    plan_slug = getattr(user, 'plan', 'free')
    if plan_slug == 'free' and free_expired:
        return []
    if plan_slug == 'custom':
        cp = get_custom_plan_for_user(db, getattr(user, 'id', ''))
        if not cp or cp.status == 'disabled':
            return []
        return normalize_plan_features(cp.features, 'custom')
    return get_plan_features(db, plan_slug)


def user_has_feature(db, user, feature_id: str, free_expired: bool = False) -> bool:
    return feature_id in user_allowed_features(db, user, free_expired=free_expired)


def provider_plan_slug(db, provider, provider_id):
    key = 'stripe_price_id' if provider == 'stripe' else 'razorpay_plan_id'
    return next((p['slug'] for p in get_plan_catalog(db) if p.get(key) == provider_id and p.get('active', True)), None)
