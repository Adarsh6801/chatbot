"""Unified 6-persona onboarding blueprints, provisioning API, lead inbox, and ROI digest."""
import re
import secrets
from urllib.parse import urlparse
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import update
from sqlalchemy.orm import Session as DBSession

from .database import Bot, Conversation, Document, Flag, Message, User, Workflow, get_db, now
from .ingestion import ingest
from .plan_catalog import get_plan_limits, get_user_plan_limits, user_has_feature
from .security import current_user, owned_bot
from .slack import notify_agent_created
from .workers import dispatch

router = APIRouter(tags=['personas'])

_SAFE_PHONE_RE = re.compile(r'[^0-9+\-() ]')


def _safe_http_url(value: str) -> str:
    text = str(value or '').strip()[:500]
    if not text:
        return ''
    parsed = urlparse(text)
    if parsed.scheme in ('http', 'https') and parsed.netloc:
        return text
    return ''


def normalize_persona_config(value: dict | None) -> dict:
    """Validate and sanitize optional persona-specific widget features inside widget_config."""
    if not isinstance(value, dict):
        return {}
    persona_id = str(value.get('persona_id') or '').strip().lower()
    if persona_id not in PERSONA_BLUEPRINTS:
        persona_id = ''
    starter_prompts = [
        str(item).strip()[:160]
        for item in (value.get('starter_prompts') or [])
        if str(item or '').strip()
    ][:3]

    raw_cards = value.get('showcase_cards') or []
    cards = []
    if isinstance(raw_cards, list):
        for card in raw_cards[:4]:
            if not isinstance(card, dict):
                continue
            title = str(card.get('title') or '').strip()[:80]
            if not title:
                continue
            cards.append({
                'title': title,
                'price': str(card.get('price') or '').strip()[:32],
                'badge': str(card.get('badge') or '').strip()[:24],
                'description': str(card.get('description') or '').strip()[:140],
                'image_url': _safe_http_url(card.get('image_url') or ''),
                'url': _safe_http_url(card.get('url') or ''),
            })

    raw_portfolio = value.get('portfolio_card') if isinstance(value.get('portfolio_card'), dict) else {}
    portfolio_card = {
        'enabled': bool(raw_portfolio.get('enabled', False)),
        'headline': str(raw_portfolio.get('headline') or '').strip()[:100],
        'skills': [str(s).strip()[:32] for s in (raw_portfolio.get('skills') or []) if str(s or '').strip()][:6],
        'availability': str(raw_portfolio.get('availability') or '').strip()[:60],
        'cta_label': str(raw_portfolio.get('cta_label') or '').strip()[:36],
        'cta_url': _safe_http_url(raw_portfolio.get('cta_url') or ''),
    }

    whatsapp = _SAFE_PHONE_RE.sub('', str(value.get('whatsapp_number') or ''))[:24].strip()
    call_phone = _SAFE_PHONE_RE.sub('', str(value.get('call_phone') or ''))[:24].strip()

    return {
        'persona_id': persona_id,
        'starter_prompts': starter_prompts,
        'whatsapp_number': whatsapp,
        'call_phone': call_phone,
        'poster_headline': str(value.get('poster_headline') or '').strip()[:120],
        'proactive_nudge': bool(value.get('proactive_nudge', False)),
        'proactive_message': str(value.get('proactive_message') or '').strip()[:160],
        'showcase_cards': cards,
        'portfolio_card': portfolio_card,
        'study_mode': bool(value.get('study_mode', False)),
    }


def build_persona_workflow_graph(kind: str) -> dict:
    """Return a validated starter Workflow Studio graph matching a persona or playbook."""
    def node(nid: str, ntype: str, name: str, x: int, y: int, config: dict | None = None) -> dict:
        return {'id': nid, 'type': ntype, 'name': name, 'x': x, 'y': y, 'config': config or {}}

    def edge(src: str, tgt: str, label: str = 'default') -> dict:
        return {'id': f'{src}_{label}_{tgt}', 'source': src, 'target': tgt, 'label': label}

    if kind == 'booking':
        return {
            'nodes': [
                node('start', 'start', 'Start', 50, 180),
                node('intent', 'intent', 'Detect intent', 310, 180, {
                    'intents': [
                        {'id': 'timings', 'name': 'Timings & Location', 'examples': ['hours', 'timing', 'open', 'close', 'location', 'address']},
                        {'id': 'pricing', 'name': 'Prices & Menu', 'examples': ['price', 'cost', 'menu', 'fee', 'rates', 'packages']},
                        {'id': 'book', 'name': 'Book / Appointment', 'examples': ['book', 'appointment', 'slot', 'reserve', 'schedule']},
                    ]
                }),
                node('ask_name', 'capture', 'Collect name', 620, 55, {'variable': 'visitor_name', 'prompt': 'Great! What is your name for the booking?', 'validation': 'text'}),
                node('ask_phone', 'capture', 'Collect phone', 910, 55, {'variable': 'phone', 'prompt': 'What phone or WhatsApp number should we confirm on?', 'validation': 'text'}),
                node('confirm', 'message', 'Booking confirmation', 1190, 55, {'text': 'Thanks {{visitor_name}}! We noted your booking inquiry on {{phone}} and will confirm shortly.'}),
                node('knowledge', 'knowledge', 'Search shop info', 620, 295, {'query': '{{message}}'}),
                node('end', 'end', 'End', 1470, 180),
            ],
            'edges': [
                edge('start', 'intent'),
                edge('intent', 'ask_name', 'book'),
                edge('intent', 'knowledge', 'timings'),
                edge('intent', 'knowledge', 'pricing'),
                edge('intent', 'knowledge', 'default'),
                edge('ask_name', 'ask_phone'),
                edge('ask_phone', 'confirm'),
                edge('confirm', 'end'),
                edge('knowledge', 'end'),
            ],
        }

    if kind == 'lead_capture':
        return {
            'nodes': [
                node('start', 'start', 'Start', 40, 180),
                node('intent', 'intent', 'Detect intent', 280, 180, {
                    'intents': [
                        {'id': 'quote', 'name': 'Quote / Demo / Contact', 'examples': ['quote', 'demo', 'call', 'hire', 'work with you', 'contact', 'proposal']},
                    ]
                }),
                node('intro', 'message', 'Welcome & intro', 540, 60, {'text': 'Happy to connect you with our team or schedule a quick demo.'}),
                node('ask_name', 'capture', 'Collect name', 800, 60, {'variable': 'visitor_name', 'prompt': 'What is your full name?', 'validation': 'text'}),
                node('ask_email', 'capture', 'Collect email', 1060, 60, {'variable': 'email', 'prompt': 'What is the best email address to reach you?', 'validation': 'email'}),
                node('ask_need', 'capture', 'Collect requirement', 1320, 60, {'variable': 'need', 'prompt': 'Briefly, what are you looking to achieve or need help with?', 'validation': 'text'}),
                node('webhook', 'api', 'Notify CRM / Slack webhook', 1580, 60, {
                    'url': 'https://hooks.example.com/leads',
                    'method': 'POST',
                    'headers': {},
                    'body': {'name': '{{visitor_name}}', 'email': '{{email}}', 'need': '{{need}}'},
                    'variable': 'webhook_result',
                    'error_message': 'Logged inquiry in Lead Inbox.',
                }),
                node('confirm', 'message', 'Lead confirmation', 1850, 60, {'text': 'Thank you, {{visitor_name}}! Your inquiry has been logged for {{email}}. Our team will follow up with you shortly.'}),
                node('knowledge', 'knowledge', 'Search company info', 540, 300, {'query': '{{message}}'}),
                node('end', 'end', 'End', 2110, 180),
            ],
            'edges': [
                edge('start', 'intent'),
                edge('intent', 'intro', 'quote'),
                edge('intent', 'knowledge', 'default'),
                edge('intro', 'ask_name'),
                edge('ask_name', 'ask_email'),
                edge('ask_email', 'ask_need'),
                edge('ask_need', 'webhook'),
                edge('webhook', 'confirm'),
                edge('webhook', 'confirm', 'error'),
                edge('confirm', 'end'),
                edge('knowledge', 'end'),
            ],
        }

    if kind == 'advisor':
        return {
            'nodes': [
                node('start', 'start', 'Start', 50, 175),
                node('intent', 'intent', 'Detect intent', 310, 175, {
                    'intents': [
                        {'id': 'recommend', 'name': 'Product / Service Finder', 'examples': ['recommend', 'suggest', 'which product', 'best for', 'gift', 'compare', 'budget']},
                    ]
                }),
                node('ask_pref', 'capture', 'Ask need & budget', 620, 65, {'variable': 'preference', 'prompt': 'Tell me what you are looking for (need, goal, or budget) so I can match the best option:', 'validation': 'text'}),
                node('recommend_kb', 'knowledge', 'Match from catalog', 920, 65, {'query': '{{preference}} {{original_message}}'}),
                node('cta', 'message', 'Next step & CTA link', 1210, 65, {'text': 'Want to see full details, pricing, or checkout? Ask for the direct page link or compare another option.'}),
                node('general_kb', 'knowledge', 'Search store info', 620, 295, {'query': '{{message}}'}),
                node('end', 'end', 'End', 1500, 175),
            ],
            'edges': [
                edge('start', 'intent'),
                edge('intent', 'ask_pref', 'recommend'),
                edge('intent', 'general_kb', 'default'),
                edge('ask_pref', 'recommend_kb'),
                edge('recommend_kb', 'cta'),
                edge('cta', 'end'),
                edge('general_kb', 'end'),
            ],
        }

    if kind == 'api':
        return {
            'nodes': [
                node('start', 'start', 'Start', 55, 170),
                node('capture', 'capture', 'Collect order ID', 330, 170, {'variable': 'order_id', 'prompt': 'What is your order number?', 'validation': 'text'}),
                node('api', 'api', 'Lookup order API', 620, 170, {'url': 'https://your-api.example.com/orders/{{order_id}}', 'method': 'GET', 'headers': {}, 'body': {}, 'variable': 'api_result', 'error_message': 'That service is temporarily unavailable. Please try again.'}),
                node('reply', 'message', 'Order status', 915, 65, {'text': 'Your order status is {{api_result.data.status}}.'}),
                node('fallback', 'knowledge', 'Search store FAQ', 915, 340, {'query': '{{original_message}}'}),
                node('end', 'end', 'End', 1220, 180),
            ],
            'edges': [
                edge('start', 'capture'),
                edge('capture', 'api'),
                edge('api', 'reply'),
                edge('api', 'fallback', 'error'),
                edge('reply', 'end'),
                edge('fallback', 'end'),
            ],
        }

    if kind == 'support':
        return {
            'nodes': [
                node('start', 'start', 'Start', 55, 185),
                node('intent', 'intent', 'Detect intent', 335, 185, {
                    'intents': [
                        {'id': 'pricing', 'name': 'Pricing & Plans', 'examples': ['pricing', 'price', 'plans', 'cost']},
                        {'id': 'support', 'name': 'Support', 'examples': ['help', 'support', 'problem', 'bug', 'error']},
                    ]
                }),
                node('pricing', 'knowledge', 'Search pricing', 665, 45, {'query': '{{message}}'}),
                node('support', 'capture', 'Collect email', 665, 300, {'variable': 'email', 'prompt': 'What email should our product team use to follow up?', 'validation': 'email'}),
                node('confirmation', 'message', 'Acknowledge', 975, 300, {'text': 'Thanks! We noted {{email}}. Here is what our docs say:'}),
                node('knowledge', 'knowledge', 'Search product docs', 975, 65, {'query': '{{original_message}}'}),
                node('end', 'end', 'End', 1280, 180),
            ],
            'edges': [
                edge('start', 'intent'),
                edge('intent', 'pricing', 'pricing'),
                edge('intent', 'support', 'support'),
                edge('intent', 'knowledge', 'default'),
                edge('pricing', 'end'),
                edge('support', 'confirmation'),
                edge('confirmation', 'knowledge'),
                edge('knowledge', 'end'),
            ],
        }

    if kind == 'study_coach':
        return {
            'nodes': [
                node('start', 'start', 'Start', 50, 175),
                node('intent', 'intent', 'Detect intent', 320, 175, {
                    'intents': [
                        {'id': 'quiz', 'name': 'Practice Quiz', 'examples': ['quiz', 'test me', 'practice question', 'check my understanding']},
                        {'id': 'roadmap', 'name': 'Study Roadmap', 'examples': ['roadmap', 'study plan', 'schedule', 'how to learn']},
                    ]
                }),
                node('quiz_kb', 'knowledge', 'Quiz from course notes', 640, 60, {'query': 'Create 3 short practice questions with answers based on: {{message}}'}),
                node('roadmap_kb', 'knowledge', 'Build study roadmap', 640, 185, {'query': 'Outline a step-by-step study plan based on: {{message}}'}),
                node('explain_kb', 'knowledge', 'Explain topic', 640, 315, {'query': '{{message}}'}),
                node('end', 'end', 'End', 960, 175),
            ],
            'edges': [
                edge('start', 'intent'),
                edge('intent', 'quiz_kb', 'quiz'),
                edge('intent', 'roadmap_kb', 'roadmap'),
                edge('intent', 'explain_kb', 'default'),
                edge('quiz_kb', 'end'),
                edge('roadmap_kb', 'end'),
                edge('explain_kb', 'end'),
            ],
        }

    return {
        'nodes': [
            node('start', 'start', 'Start', 70, 160),
            node('knowledge', 'knowledge', 'Search knowledge', 370, 160, {'query': '{{message}}'}),
            node('end', 'end', 'End', 680, 160),
        ],
        'edges': [edge('start', 'knowledge'), edge('knowledge', 'end')],
    }


PERSONA_BLUEPRINTS = {
    'shop': {
        'id': 'shop',
        'title': 'Shop Owners',
        'subtitle': 'Clinics, salons, cafes, gyms & local stores',
        'outcome': 'Printable QR poster + WhatsApp/Call handoff + booking flow',
        'default_name': 'My Shop Concierge',
        'description': 'Answers customer questions about services, pricing, timings, location, and handles booking inquiries.',
        'system_prompt': 'You are a warm, helpful assistant for this local business. Answer clearly using only the provided sources about timings, prices, services, location, and booking. Cite your evidence.',
        'greeting': 'Hi! Ask me about our services, prices, opening hours, or how to book.',
        'chat_template_id': 'boutique',
        'color': '#bd6e72',
        'workflow_template_id': 'booking',
        'starter_prompts': [
            'What services and prices do you offer?',
            'What are your opening hours and address?',
            'I would like to book an appointment',
        ],
        'knowledge_title': 'Shop services, hours & pricing (starter)',
        'knowledge_content': (
            'Business Hours & Location:\n'
            'Open Tuesday to Sunday from 10:00 AM to 8:00 PM. Closed Mondays.\n'
            'Address: Replace with your shop street address and parking details.\n\n'
            'Popular Services & Pricing:\n'
            '- Starter Service: $35 (30 minutes)\n'
            '- Signature Package: $65 (60 minutes)\n'
            '- Full Consultation / Premium Package: $120\n\n'
            'Bookings & Cancellations:\n'
            'Walk-ins are welcome based on availability. Rescheduling is free up to 6 hours before your slot.'
        ),
        'default_persona_config': {
            'persona_id': 'shop',
            'poster_headline': 'Scan to check prices, timings & book instantly',
            'whatsapp_number': '',
            'call_phone': '',
        },
    },
    'ecommerce': {
        'id': 'ecommerce',
        'title': 'E-commerce Owners',
        'subtitle': 'D2C brands, online storefronts & catalog sellers',
        'outcome': 'Proactive welcome bubble + product cards + order lookup flow',
        'default_name': 'Store Shopping Assistant',
        'description': 'Helps shoppers pick products, compares options, and answers shipping, return, and order questions.',
        'system_prompt': 'You are an expert shopping and support assistant for this online store. Use only the provided product and policy sources to recommend items and answer shipping or return questions. Cite your evidence.',
        'greeting': 'Welcome! Looking for product recommendations, sizing help, or delivery info?',
        'chat_template_id': 'shopping-assistant',
        'color': '#bf6572',
        'workflow_template_id': 'advisor',
        'starter_prompts': [
            'Help me choose the right product for my needs',
            'What is your shipping time and return policy?',
            'Do you have any bundle offers available?',
        ],
        'knowledge_title': 'Store catalog, shipping & returns (starter)',
        'knowledge_content': (
            'Featured Products:\n'
            '- Bestseller Essentials Kit ($54): Ideal for first-time buyers, includes our two highest-rated items.\n'
            '- Everyday Care Refill ($28): Designed for daily use with gentle, tested ingredients.\n\n'
            'Shipping & Delivery:\n'
            'Standard delivery takes 3–5 business days and is free on orders over $45. Express shipping arrives in 1–2 business days.\n\n'
            'Returns & Exchanges:\n'
            '30-day hassle-free returns and free size/variant exchanges. Share your order number to get started.'
        ),
        'default_persona_config': {
            'persona_id': 'ecommerce',
            'proactive_nudge': True,
            'proactive_message': 'Need help choosing a product or checking delivery times?',
            'showcase_cards': [
                {'title': 'Bestseller Essentials Kit', 'price': '$54', 'badge': 'Best Seller', 'description': 'Most popular bundle for new shoppers.', 'url': ''},
                {'title': 'Everyday Care Refill', 'price': '$28', 'badge': 'Save 15%', 'description': 'Daily staple with free returns.', 'url': ''},
            ],
        },
    },
    'product': {
        'id': 'product',
        'title': 'Product Owners',
        'subtitle': 'SaaS founders, PMs & developer tool teams',
        'outcome': 'Cited doc answers + OpenAPI importer + page-aware widget context',
        'default_name': 'Product Docs Specialist',
        'description': 'Guides users through setup, plans, troubleshooting, and API workflows with strict citations and safe abstention.',
        'system_prompt': 'You are a precise product specialist. Answer strictly from the provided documentation, cite numbered sources, respect page context when provided, and never guess undocumented behavior.',
        'greeting': 'Hi! Ask me about setup steps, features, plans, or troubleshooting.',
        'chat_template_id': 'product-support',
        'color': '#2875d8',
        'workflow_template_id': 'support',
        'starter_prompts': [
            'How do I get started in under 5 minutes?',
            'What is included in each plan?',
            'How do I troubleshoot setup issues?',
        ],
        'knowledge_title': 'Product quickstart, plans & troubleshooting (starter)',
        'knowledge_content': (
            'Quickstart Setup:\n'
            '1. Create a workspace and copy your public key from Deploy.\n'
            '2. Paste the embed script before </body>. Optionally pass data-page and data-plan attributes.\n\n'
            'Plans & Quotas:\n'
            'Free plan includes 1 agent and 10 sources. Pro and Team plans expand limits and unlock version history.\n\n'
            'Troubleshooting:\n'
            'If the widget does not appear, confirm the agent is published and your CSP allows the API origin.'
        ),
        'default_persona_config': {
            'persona_id': 'product',
        },
    },
    'company': {
        'id': 'company',
        'title': 'Company Owners',
        'subtitle': 'Agencies, consulting, real estate & B2B teams',
        'outcome': 'Lead Qualifier workflow + Lead Inbox + Weekly ROI Digest',
        'default_name': 'Company Concierge',
        'description': 'Explains services, qualifies inquiries, captures contact details, and measures hours saved.',
        'system_prompt': 'You are a polished company representative. Answer prospect questions accurately from the provided company materials, highlight value clearly, and guide interested visitors to share their details.',
        'greeting': 'Hello! Ask about our services, pricing models, or request a proposal.',
        'chat_template_id': 'sales-assistant',
        'color': '#07877d',
        'workflow_template_id': 'lead_capture',
        'starter_prompts': [
            'What services does your company offer?',
            'How do your pricing and engagement models work?',
            'I want to request a quote or book a call',
        ],
        'knowledge_title': 'Company services & engagement overview (starter)',
        'knowledge_content': (
            'Our Services:\n'
            'Replace this note with your core B2B services, industries served, and recent client outcomes.\n\n'
            'Engagement Process:\n'
            '1. 30-minute discovery call to scope goals and timeline.\n'
            '2. Fixed-scope sprint or monthly retainer proposal within 48 hours.\n'
            '3. Weekly milestone reviews via Slack and email.\n\n'
            'Contact:\n'
            'Visitors can share their name, email, and project requirement right inside this chat.'
        ),
        'default_persona_config': {
            'persona_id': 'company',
        },
    },
    'individual': {
        'id': 'individual',
        'title': 'Individuals',
        'subtitle': 'Job seekers, freelancers, creators & students',
        'outcome': '"Ask My Resume" portfolio card + clean shareable bio link',
        'default_name': 'My Portfolio Assistant',
        'description': 'Answers questions from your resume, portfolio, skills, or personal study notes via a shareable link.',
        'system_prompt': 'You represent this person based strictly on their uploaded resume, portfolio, or notes. Highlight verified projects and skills with citations, and do not invent experience.',
        'greeting': 'Hi! Ask anything about my experience, projects, availability, or notes.',
        'chat_template_id': 'personal-ai',
        'color': '#7967d8',
        'workflow_template_id': 'knowledge',
        'starter_prompts': [
            'Summarize my background and core strengths',
            'What key projects have I built recently?',
            'How can someone reach or hire me?',
        ],
        'knowledge_title': 'Resume & portfolio highlights (starter)',
        'knowledge_content': (
            'Profile Summary:\n'
            'Replace with your bio, current role, and target opportunities.\n\n'
            'Key Skills & Projects:\n'
            '- Project Alpha: Describe the problem solved, tech stack, and measurable impact.\n'
            '- Project Beta: Highlight collaboration, leadership, or customer outcomes.\n\n'
            'Availability & Contact:\n'
            'Available for full-time roles or freelance consulting. Replace with your LinkedIn and email.'
        ),
        'default_persona_config': {
            'persona_id': 'individual',
            'portfolio_card': {
                'enabled': True,
                'headline': 'Ask my interactive resume & project portfolio',
                'skills': ['Product Strategy', 'Full-Stack Dev', 'AI Workflows'],
                'availability': 'Open to opportunities',
                'cta_label': 'Connect on LinkedIn',
                'cta_url': '',
            },
        },
    },
    'educator': {
        'id': 'educator',
        'title': 'Educators & Coaches',
        'subtitle': 'Teachers, coaching centers, bootcamps & trainers',
        'outcome': 'Study Coach & Quiz workflow + step-by-step syllabus tutoring',
        'default_name': 'Course Study Tutor',
        'description': 'Explains course concepts step-by-step, builds study roadmaps, and quizzes students from your syllabus.',
        'system_prompt': 'You are a patient, encouraging learning tutor. Explain concepts clearly using only the provided syllabus and study notes, offer step-by-step breakdowns, and ask short check-in questions when helpful.',
        'greeting': 'Welcome! Ask me to explain a topic, build a study roadmap, or quiz you.',
        'chat_template_id': 'learning-tutor',
        'color': '#c26c3c',
        'workflow_template_id': 'study_coach',
        'starter_prompts': [
            'Explain the core concepts step by step',
            'Create a 7-day study roadmap from these notes',
            'Quiz me with 3 practice questions',
        ],
        'knowledge_title': 'Course syllabus & study notes (starter)',
        'knowledge_content': (
            'Course Overview:\n'
            'Replace this starter note with your syllabus, lecture transcripts, or textbook chapters.\n\n'
            'Module 1 — Foundations:\n'
            'Covers core vocabulary, first principles, and common misconceptions.\n\n'
            'Module 2 — Practice & Assessment:\n'
            'Students should review key definitions and complete 3 practice checks before moving to advanced topics.'
        ),
        'default_persona_config': {
            'persona_id': 'educator',
            'study_mode': True,
        },
    },
}


class CreateFromPersonaInput(BaseModel):
    persona_id: str = Field(min_length=2, max_length=32)
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    source_url: str | None = Field(default=None, max_length=2000)
    source_text: str | None = Field(default=None, max_length=200_000)
    enable_workflow: bool = True
    crawl_site: bool = True
    map_products: bool | None = None

    @field_validator('persona_id')
    @classmethod
    def check_persona(cls, value: str) -> str:
        key = (value or '').strip().lower()
        if key not in PERSONA_BLUEPRINTS:
            raise ValueError('Choose a supported onboarding persona.')
        return key


@router.get('/api/v1/personas')
def list_personas():
    """Return the role-based onboarding blueprints for /agents and Create Agent modal."""
    return {
        'personas': [
            {
                'id': bp['id'],
                'title': bp['title'],
                'subtitle': bp['subtitle'],
                'outcome': bp['outcome'],
                'default_name': bp['default_name'],
                'description': bp['description'],
                'chat_template_id': bp['chat_template_id'],
                'workflow_template_id': bp['workflow_template_id'],
                'starter_prompts': bp['starter_prompts'],
            }
            for bp in PERSONA_BLUEPRINTS.values()
        ]
    }


@router.post('/api/v1/bots/from-persona', status_code=201)
async def create_bot_from_persona(
    body: CreateFromPersonaInput,
    tasks: BackgroundTasks,
    db: DBSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Provision an agent pre-configured with a persona's knowledge template, chat theme, and starter workflow."""
    from .main import bot_data, bot_snapshot, check_document_quota, free_trial_expired
    from .workflow import record_bot_log, validate_graph

    db.execute(update(User).where(User.id == user.id).values(plan=User.plan))
    if free_trial_expired(user):
        if int(user.topup_tokens or 0) <= 0:
            raise HTTPException(403, 'Your Free plan has ended. Add top-up tokens or choose a paid plan.')
        bot_limit = 1
    else:
        bot_limit = get_user_plan_limits(db, user)['bots']
    if db.query(Bot).filter_by(user_id=user.id).count() >= bot_limit:
        raise HTTPException(403, 'Agent limit reached. Upgrade your plan to create more agents.')

    check_document_quota(db, user, extra=1)

    bp = PERSONA_BLUEPRINTS[body.persona_id]
    source_url = (body.source_url or '').strip()
    source_text = (body.source_text or '').strip()
    has_custom_source = bool(source_url or source_text)

    from .sandbox import derive_agent_name, extract_starter_questions

    agent_name = (body.name or '').strip() or (
        derive_agent_name(None, bp['id'], url=source_url) if source_url else bp['default_name']
    )
    description = (body.description or '').strip() or bp['description']
    slug = (re.sub(r'[^a-z0-9]+', '-', agent_name.lower()).strip('-') or 'agent') + '-' + secrets.token_hex(3)

    if has_custom_source:
        base_persona = {
            key: value
            for key, value in bp['default_persona_config'].items()
            if key not in ('showcase_cards', 'portfolio_card')
        }
        if bp['id'] == 'individual':
            base_persona['portfolio_card'] = {
                'enabled': True,
                'headline': f'{agent_name} — Interactive Profile',
                'skills': [],
                'availability': '',
                'cta_label': 'View profile',
                'cta_url': '',
            }
    else:
        base_persona = dict(bp['default_persona_config'])

    persona_cfg = normalize_persona_config({
        **base_persona,
        'persona_id': bp['id'],
        'starter_prompts': bp['starter_prompts'],
    })
    widget_config = {
        'color': bp['color'],
        'position': 'right',
        'greeting': bp['greeting'],
        'logo': '',
        'launcher_icon': 'sparkle',
        'chat_template_id': bp['chat_template_id'],
        'chat_customization': {
            'suggested_prompt': bp['starter_prompts'][0],
        },
        'persona': persona_cfg,
    }

    bot = Bot(
        user_id=user.id,
        name=agent_name,
        description=description,
        slug=slug,
        system_prompt=bp['system_prompt'],
        widget_config=widget_config,
        published=0,
    )
    db.add(bot)
    db.flush()
    bot.published_config = bot_snapshot(bot)

    if source_url:
        parsed_url = urlparse(source_url)
        url_label = f'{parsed_url.hostname or "Website"}{parsed_url.path if parsed_url.path not in ("", "/") else ""}'
        default_map_products = bp['id'] in ('ecommerce', 'product')
        should_map_products = body.map_products if body.map_products is not None else default_map_products
        doc = Document(
            bot_id=bot.id,
            name=url_label[:200],
            source_type='url',
            source_uri=source_url,
            content='',
            crawl_meta={'crawl_site': bool(body.crawl_site), 'map_products': bool(should_map_products)},
        )
    elif source_text:
        doc = Document(bot_id=bot.id, name=f'{agent_name} knowledge', source_type='text', source_uri='', content=source_text)
    else:
        doc = Document(bot_id=bot.id, name=bp['knowledge_title'], source_type='text', source_uri='', content=bp['knowledge_content'])
    db.add(doc)

    graph = build_persona_workflow_graph(bp['workflow_template_id'])
    clean_graph = validate_graph(graph)
    wf = Workflow(
        bot_id=bot.id,
        draft=clean_graph,
        published_graph=clean_graph if body.enable_workflow else None,
        enabled=1 if body.enable_workflow else 0,
        version=1 if body.enable_workflow else 0,
    )
    db.add(wf)
    db.commit()

    # Ingest immediately when possible so custom URL/text agents work in Playground right away.
    try:
        await ingest(doc.id)
    except Exception:
        dispatch(tasks, doc.id)

    db.refresh(doc)
    db.refresh(bot)
    if has_custom_source and doc.status == 'READY' and doc.content:
        derived_prompts = extract_starter_questions(doc.content, bp['id'])
        if derived_prompts:
            updated_widget = dict(bot.widget_config or {})
            updated_persona = dict(updated_widget.get('persona') or {})
            updated_persona['starter_prompts'] = derived_prompts
            updated_widget['persona'] = updated_persona
            updated_custom = dict(updated_widget.get('chat_customization') or {})
            updated_custom['suggested_prompt'] = derived_prompts[0]
            updated_widget['chat_customization'] = updated_custom
            bot.widget_config = updated_widget
            bot.published_config = bot_snapshot(bot)
            db.commit()

    record_bot_log(
        db,
        bot.id,
        'dashboard',
        None,
        {
            'event_type': 'persona_agent_created',
            'severity': 'info',
            'title': f'Agent created from {bp["title"]} blueprint',
            'details': {'persona_id': bp['id'], 'workflow_template': bp['workflow_template_id']},
        },
    )
    notify_agent_created(
        bot_id=bot.id,
        bot_name=bot.name,
        bot_slug=bot.slug,
        owner_name=user.name,
        owner_email=user.email,
        owner_plan=user.plan,
    )
    return bot_data(bot, db)


@router.get('/api/v1/bots/{bot_id}/leads')
def bot_leads(bot_id: str, db: DBSession = Depends(get_db), user: User = Depends(current_user)):
    """Extract captured visitor details & workflow variables (name, email, phone, need, order_id) as a Lead Inbox."""
    owned_bot(db, bot_id, user)
    if not user_has_feature(db, user, 'lead_inbox'):
        raise HTTPException(403, 'Lead Inbox is not enabled on your current custom plan.')
    convs = db.query(Conversation).filter_by(bot_id=bot_id).order_by(Conversation.created_at.desc()).limit(200).all()
    leads = []
    for conv in convs:
        state = conv.workflow_state or {}
        variables = state.get('variables') if isinstance(state, dict) else {}
        if not isinstance(variables, dict):
            variables = {}
        email = str(variables.get('email') or '').strip()
        phone = str(variables.get('phone') or variables.get('whatsapp') or '').strip()
        name = str(variables.get('visitor_name') or variables.get('name') or conv.user_name or '').strip()
        need = str(variables.get('need') or variables.get('preference') or variables.get('order_id') or variables.get('original_message') or '').strip()
        # Surface conversations that captured at least one contact/inquiry field or user identity.
        captured_fields = {k: v for k, v in variables.items() if k not in ('message', 'original_message') and str(v or '').strip()}
        if not (email or phone or name or captured_fields or conv.user_id):
            continue
        first_user_msg = db.query(Message).filter_by(conversation_id=conv.id, role='user').order_by(Message.created_at.asc()).first()
        leads.append({
            'conversation_id': conv.id,
            'visitor_id': conv.visitor_id,
            'name': name or 'Visitor',
            'email': email,
            'phone': phone,
            'need': need or (first_user_msg.content[:180] if first_user_msg else ''),
            'fields': captured_fields,
            'created_at': conv.created_at,
        })
    return {'total': len(leads), 'items': leads}


@router.get('/api/v1/bots/{bot_id}/roi-summary')
def bot_roi_summary(bot_id: str, minutes_per_chat: int = 4, db: DBSession = Depends(get_db), user: User = Depends(current_user)):
    """Calculate business productivity & weekly ROI digest metrics for owners."""
    bot = owned_bot(db, bot_id, user)
    if not user_has_feature(db, user, 'lead_inbox'):
        raise HTTPException(403, 'ROI Digest is not enabled on your current custom plan.')
    minutes_per_chat = max(1, min(30, int(minutes_per_chat)))
    assistant_msgs = db.query(Message).filter_by(bot_id=bot_id, role='assistant').all()
    total_replies = len(assistant_msgs)
    resolved_replies = sum(1 for m in assistant_msgs if not bool((m.trace or {}).get('abstained')))
    resolution_rate = (resolved_replies / total_replies) if total_replies else 0.0
    hours_saved = round((resolved_replies * minutes_per_chat) / 60.0, 1)

    leads_res = bot_leads(bot_id, db=db, user=user)
    leads_count = leads_res['total']
    open_flags = db.query(Flag).filter_by(bot_id=bot_id, status='open').order_by(Flag.created_at.desc()).limit(5).all()
    convs_count = db.query(Conversation).filter_by(bot_id=bot_id).count()

    return {
        'bot_name': bot.name,
        'conversations': convs_count,
        'resolved_replies': resolved_replies,
        'total_replies': total_replies,
        'resolution_rate': round(resolution_rate, 3),
        'estimated_hours_saved': hours_saved,
        'leads_captured': leads_count,
        'open_gaps_count': len(open_flags),
        'top_gaps': [{'id': f.id, 'question': f.question, 'reason': f.reason} for f in open_flags],
        'digest_headline': (
            f'{bot.name} handled {convs_count} conversations, resolved {resolved_replies} questions '
            f'({round(resolution_rate * 100)}% resolution), saved ~{hours_saved} hours, and captured {leads_count} leads.'
        ),
    }
