"""Anonymous 15-second sandbox builder: instant ingestion, role presets, live chat, and claim flow."""
import asyncio
import hmac
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import update
from sqlalchemy.orm import Session as DBSession

from .chat_runtime import agent_identity_answer, create_chat_stream_response
from .chat_templates import resolve_agent_theme
from .config import PRODUCTION
from .database import (
    Bot,
    BotActivityLog,
    Chunk,
    Conversation,
    Document,
    EvalRun,
    Flag,
    Message,
    SandboxAgent,
    User,
    get_db,
    now,
)
from .guardrails import moderate_input
from .ingestion import eval_bot, fetch_url, fetch_url_with_products, parse_file

_DEFAULT_SANDBOX_FETCH_URL = fetch_url
from .plan_catalog import get_plan_limits, get_user_plan_limits
from .providers import embedding_model, embeddings, retrieve_bot_context
from .rag import chunk_text
from .security import client_ip, current_user, digest, password_hash, rate_limit
from .slack import notify_agent_created

router = APIRouter(prefix='/api/v1/sandbox', tags=['sandbox'])

SANDBOX_OWNER_ID = 'sandbox-system-owner'
SANDBOX_COOKIE = 'af_sandbox_token'
SANDBOX_TTL_SECONDS = 2 * 3600
SANDBOX_MAX_MESSAGES = 5
SANDBOX_MAX_CHUNKS = 120
SANDBOX_MAX_TEXT_CHARS = 120_000
SANDBOX_MAX_UPLOAD_BYTES = 2 * 1024 * 1024


def _sandbox_cookie_domain() -> str | None:
    return os.getenv('COOKIE_DOMAIN') or None


def _enforce_sandbox_create_limits(db: DBSession, request: Request) -> None:
    """Cap anonymous sandbox creation per IP hourly and daily to prevent reset-based abuse."""
    ip = client_ip(request)
    rate_limit(db, f'sandbox_create_hr:{ip}', 3, 3600)
    rate_limit(db, f'sandbox_create_day:{ip}', 5, 86400)


def _enforce_sandbox_chat_limits(db: DBSession, request: Request, visitor_id: str) -> None:
    """Cap total anonymous sandbox chats across all sandboxes by IP and visitor."""
    ip = client_ip(request)
    rate_limit(db, f'sandbox_chat_day_ip:{ip}', 10, 86400)
    rate_limit(db, f'sandbox_chat_day_vis:{visitor_id}', 10, 86400)

ROLE_PRESETS = {
    'shop': {
        'label': 'Shop / Local Business',
        'default_name': 'Shop Concierge',
        'description': 'Answers customer questions about services, pricing, hours, location, and bookings.',
        'system_prompt': 'You are a warm, helpful customer assistant for this business. Answer clearly using only the provided sources about pricing, hours, services, and booking steps. Cite your evidence and say honestly if something is not listed.',
        'greeting': 'Hi! Ask me about our services, pricing, timings, or how to book.',
        'template_id': 'booking-assistant',
        'color': '#b17b45',
        'fallback_questions': [
            'What services and pricing do you offer?',
            'What are your opening hours and location?',
            'How can I book an appointment or reach you?',
        ],
    },
    'ecommerce': {
        'label': 'E-commerce Store',
        'default_name': 'Store Assistant',
        'description': 'Helps shoppers pick products and answers shipping, return, and policy questions.',
        'system_prompt': 'You are a helpful shopping and support assistant for this online store. Use only the provided catalog and policy sources to answer product, sizing, shipping, and return questions. Cite your evidence.',
        'greeting': 'Welcome! Ask me about products, sizing, delivery, or returns.',
        'template_id': 'shopping-assistant',
        'color': '#bf6572',
        'fallback_questions': [
            'What products or collections do you sell?',
            'What is your shipping time and return policy?',
            'How do I choose the right item or size?',
        ],
    },
    'product': {
        'label': 'Product / SaaS',
        'default_name': 'Product Specialist',
        'description': 'Guides users through features, setup steps, troubleshooting, and plans.',
        'system_prompt': 'You are a precise product specialist. Answer user questions using only the provided documentation and product guides, cite your sources, and state clearly if a detail is not covered.',
        'greeting': 'Hi! Ask me how features work, how to get started, or about plans.',
        'template_id': 'product-support',
        'color': '#2875d8',
        'fallback_questions': [
            'How do I get started with this product?',
            'What key features and plans are included?',
            'How do I troubleshoot common setup issues?',
        ],
    },
    'company': {
        'label': 'Company / Agency',
        'default_name': 'Company Assistant',
        'description': 'Explains company services, capabilities, pricing, and helps qualify inquiries.',
        'system_prompt': 'You are a professional company representative. Answer client questions accurately using only the provided company materials, cite your evidence, and explain next steps clearly.',
        'greeting': 'Hello! Ask me about our services, process, or how to work with us.',
        'template_id': 'sales-assistant',
        'color': '#07877d',
        'fallback_questions': [
            'What services does your company provide?',
            'Who do you work with and what is your process?',
            'How can I request a quote or book a call?',
        ],
    },
    'individual': {
        'label': 'Individual / Creator',
        'default_name': 'Personal Assistant',
        'description': 'Answers questions from your portfolio, resume, course notes, or personal knowledge.',
        'system_prompt': 'You are a helpful personal assistant representing these notes or portfolio. Answer clearly using only the provided sources, cite your evidence, and do not invent facts.',
        'greeting': 'Hi! Ask me anything about my background, projects, or notes.',
        'template_id': 'personal-ai',
        'color': '#7967d8',
        'fallback_questions': [
            'Can you give me a quick summary of this profile or notes?',
            'What are the key projects, skills, or topics covered?',
            'What are the most important takeaways here?',
        ],
    },
    'educator': {
        'label': 'Educators & Coaches',
        'default_name': 'Course Study Tutor',
        'description': 'Explains syllabus topics step-by-step, builds study roadmaps, and quizzes learners.',
        'system_prompt': 'You are a patient, encouraging learning tutor. Answer clearly using only the provided syllabus and study notes, cite your evidence, and explain concepts step by step.',
        'greeting': 'Welcome! Ask me to explain a topic, build a study roadmap, or quiz you.',
        'template_id': 'learning-tutor',
        'color': '#c26c3c',
        'fallback_questions': [
            'Explain the core concepts step by step',
            'Create a 7-day study roadmap from these notes',
            'Quiz me with 3 practice questions',
        ],
    },
}

_ROLE_TOPIC_RULES: dict[str, list[tuple[re.Pattern[str], str]]] = {
    'shop': [
        (re.compile(r'\b(opening hours|business hours|timings|open daily|closed on)\b', re.I), 'What are your opening hours and location?'),
        (re.compile(r'\b(book(?:ing)?|appointment|reserve|slot)\b', re.I), 'How can I book an appointment or slot?'),
        (re.compile(r'\b(price|pricing|menu|package|rate card|fee|cost)\b', re.I), 'What services and pricing do you offer?'),
        (re.compile(r'\b(whatsapp|phone|contact|address|parking)\b', re.I), 'How can I contact or visit you?'),
    ],
    'ecommerce': [
        (re.compile(r'\b(product|collection|kit|bundle|bestseller|catalog)\b', re.I), 'Which products or bundles do you recommend?'),
        (re.compile(r'\b(ship|delivery|dispatch|track|courier|free shipping)\b', re.I), 'How do shipping and delivery timelines work?'),
        (re.compile(r'\b(return|refund|exchange|warranty|money[- ]back)\b', re.I), 'What is your refund or return policy?'),
        (re.compile(r'\b(size|sizing|fit|variant|skin|ingredient)\b', re.I), 'How do I choose the right item or variant?'),
    ],
    'product': [
        (re.compile(r'\b(api|install|setup|integrate|quickstart|snippet|sdk)\b', re.I), 'How do I set up and get started?'),
        (re.compile(r'\b(price|pricing|plan|tier|quota|limit)\b', re.I), 'What plans and limits are included?'),
        (re.compile(r'\b(troubleshoot|error|debug|webhook|allowed origins)\b', re.I), 'How do I troubleshoot or integrate this product?'),
    ],
    'company': [
        (re.compile(r'\b(service|capability|consulting|solution|agency|sprint)\b', re.I), 'What services does your company offer?'),
        (re.compile(r'\b(price|pricing|engagement|retainer|budget|proposal)\b', re.I), 'How do your engagement models and pricing work?'),
        (re.compile(r'\b(discovery call|request a quote|book a call|contact|hire)\b', re.I), 'How can I request a quote or book a call?'),
    ],
    'individual': [
        (re.compile(r'\b(experience|worked|engineer|career|resume|background)\b', re.I), 'What is your background and work experience?'),
        (re.compile(r'\b(project|portfolio|case study|github|open source|built)\b', re.I), 'What key projects have you built?'),
        (re.compile(r'\b(consulting|freelance|available|hire|email|linkedin|contact)\b', re.I), 'How can someone reach or work with you?'),
    ],
    'educator': [
        (re.compile(r'\b(module|syllabus|chapter|lesson|curriculum|concept)\b', re.I), 'Explain the core topics step by step'),
        (re.compile(r'\b(quiz|practice|assessment|exam|test)\b', re.I), 'Quiz me with 3 practice questions'),
        (re.compile(r'\b(roadmap|study plan|schedule|office hours|cohort)\b', re.I), 'Create a study roadmap and share office hours'),
    ],
}

_LONG_GLUED_TOKEN_RE = re.compile(r'\b[A-Za-z]{22,}\b')
_NOISY_PROMPT_RE = re.compile(
    r'\b(cookie|gdpr|privacy policy|terms of service|all rights reserved|subscribe|newsletter|sign in|log in|click here)\b',
    re.I,
)


class SandboxCreateInput(BaseModel):
    role: str = Field(default='company', max_length=32)
    url: str | None = Field(default=None, max_length=2000)
    text: str | None = Field(default=None, max_length=SANDBOX_MAX_TEXT_CHARS)
    name: str | None = Field(default=None, max_length=80)

    @field_validator('role')
    @classmethod
    def valid_role(cls, value: str) -> str:
        role = (value or 'company').strip().lower()
        if role not in ROLE_PRESETS:
            raise ValueError('Choose a supported business or personal role.')
        return role


class SandboxChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    visitor_id: str = Field(min_length=8, max_length=100)
    conversation_id: str | None = Field(default=None, max_length=50)
    sandbox_token: str | None = Field(default=None, max_length=200)

    @field_validator('message')
    @classmethod
    def clean_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('Message cannot be blank.')
        return value.strip()


class SandboxClaimInput(BaseModel):
    sandbox_id: str | None = Field(default=None, max_length=64)
    sandbox_token: str | None = Field(default=None, max_length=200)


def ensure_sandbox_owner(db: DBSession) -> User:
    """Return the dedicated inactive internal owner used to isolate unclaimed sandbox bots."""
    owner = db.get(User, SANDBOX_OWNER_ID)
    if owner:
        return owner
    owner = User(
        id=SANDBOX_OWNER_ID,
        email='sandbox@internal.local',
        name='Sandbox System',
        password=password_hash(secrets.token_urlsafe(32)),
        plan='free',
        is_active=0,
        free_trial_used=1,
        subscription_tokens=0,
    )
    db.add(owner)
    db.flush()
    return owner


def prune_expired_sandboxes(db: DBSession, limit: int = 10) -> None:
    """Lazily remove expired unclaimed sandbox agents and their dependent rows."""
    now_ts = time.time()
    expired = (
        db.query(SandboxAgent)
        .filter(SandboxAgent.claimed_by_user_id.is_(None), SandboxAgent.expires_at < now_ts)
        .limit(limit)
        .all()
    )
    if not expired:
        return
    bot_ids = [item.bot_id for item in expired]
    sandbox_ids = [item.id for item in expired]
    db.query(SandboxAgent).filter(SandboxAgent.id.in_(sandbox_ids)).delete(synchronize_session=False)
    for model in (Message, BotActivityLog, Flag, EvalRun, Chunk, Document, Conversation):
        db.query(model).filter(model.bot_id.in_(bot_ids)).delete(synchronize_session=False)
    db.query(Bot).filter(Bot.id.in_(bot_ids)).delete(synchronize_session=False)
    db.commit()


def derive_agent_name(explicit_name: str | None, role: str, url: str | None = None, filename: str | None = None) -> str:
    """Pick a clean human-friendly agent name from explicit input, URL host, filename, or role preset."""
    cleaned = (explicit_name or '').strip()
    if cleaned:
        return cleaned[:80]
    if url:
        host = (urlparse(url).hostname or '').lower().removeprefix('www.')
        brand = host.split('.')[0].replace('-', ' ').replace('_', ' ').strip()
        if brand:
            return f"{brand.title()[:55]} Assistant"
    if filename:
        stem = re.sub(r'\.(pdf|docx|txt|md)$', '', Path(filename).name, flags=re.I)
        stem = re.sub(r'[-_]+', ' ', stem).strip()
        if stem:
            return f"{stem[:55]} Assistant"
    return ROLE_PRESETS[role]['default_name']


def _is_readable_question(text: str) -> bool:
    if len(text) < 14 or len(text) > 88:
        return False
    if 'http' in text.lower() or any(ch in text for ch in ('{', '}', '|', '©')):
        return False
    if _LONG_GLUED_TOKEN_RE.search(text) or _NOISY_PROMPT_RE.search(text):
        return False
    words_list = re.findall(r"[A-Za-z0-9']+", text)
    return 3 <= len(words_list) <= 15


def extract_starter_questions(content: str, role: str) -> list[str]:
    """Generate up to 3 readable, role-aware starter questions from scraped headings and content."""
    questions: list[str] = []
    safe_role = role if role in ROLE_PRESETS else 'company'

    def add_question(candidate: str, *, strict: bool = True) -> None:
        text = re.sub(r'\s+', ' ', candidate).strip(' -•*#:\t')
        if not text:
            return
        if strict and not text.endswith('?'):
            text = text[:82].rstrip('.,;:') + '?'
        if strict and not _is_readable_question(text):
            return
        if len(text) > 90:
            text = text[:87].rstrip() + '...'
        if text.lower() not in {q.lower() for q in questions}:
            questions.append(text)

    for raw_line in content.splitlines():
        stripped = re.sub(r'\s+', ' ', raw_line).strip()
        if not stripped:
            continue
        if stripped.endswith('?') and not stripped.startswith('#'):
            add_question(stripped)
        elif stripped.startswith('#'):
            heading = re.sub(r'^\d+[\.)/-]?\s*', '', stripped.lstrip('#').rstrip(':').strip())
            heading_words = heading.split()
            if (
                2 <= len(heading_words) <= 5
                and 5 <= len(heading) <= 36
                and not heading.lower().startswith(('http', 'page ', 'menu', 'home', 'skip'))
                and not _LONG_GLUED_TOKEN_RE.search(heading)
            ):
                add_question(f'Tell me about {heading}')
        if len(questions) >= 2:
            break

    sample_window = content[:10000]
    for pattern, prompt in _ROLE_TOPIC_RULES.get(safe_role, []):
        if len(questions) >= 3:
            break
        if pattern.search(sample_window):
            add_question(prompt, strict=False)

    for fallback in ROLE_PRESETS[safe_role]['fallback_questions']:
        if len(questions) >= 3:
            break
        add_question(fallback, strict=False)

    return questions[:3]


def _extract_sandbox_token(request: Request, explicit: str | None = None) -> str:
    return (explicit or request.headers.get('x-sandbox-token') or request.cookies.get(SANDBOX_COOKIE) or '').strip()


def _serialize_sandbox(sandbox: SandboxAgent, bot: Bot, db: DBSession, chunk_count: int, word_count: int) -> dict:
    widget = dict(bot.widget_config or {})
    theme, _ = resolve_agent_theme(db, widget)
    return {
        'sandbox_id': sandbox.id,
        'bot_id': bot.id,
        'bot_name': bot.name,
        'role': sandbox.role,
        'role_label': ROLE_PRESETS.get(sandbox.role, ROLE_PRESETS['company'])['label'],
        'source_label': sandbox.source_label,
        'chunk_count': chunk_count,
        'word_count': word_count,
        'starter_questions': list(sandbox.starter_questions or []),
        'messages_used': sandbox.message_count,
        'messages_limit': SANDBOX_MAX_MESSAGES,
        'messages_remaining': max(0, SANDBOX_MAX_MESSAGES - sandbox.message_count),
        'expires_at': sandbox.expires_at,
        'claimed': bool(sandbox.claimed_by_user_id),
        'widget_config': widget,
        'chat_theme': theme,
    }


async def _create_sandbox_from_content(
    *,
    db: DBSession,
    response: Response,
    role: str,
    agent_name: str,
    source_label: str,
    source_type: str,
    source_uri: str,
    content: str,
    showcase_cards: list[dict] | None = None,
) -> dict:
    cleaned = re.sub(r'\n{3,}', '\n\n', (content or '').strip())
    if len(cleaned) < 40:
        raise HTTPException(422, 'Add at least 40 characters of readable content so the agent can answer questions.')
    if len(cleaned) > SANDBOX_MAX_TEXT_CHARS:
        cleaned = cleaned[:SANDBOX_MAX_TEXT_CHARS]

    chunks = chunk_text(cleaned)[:SANDBOX_MAX_CHUNKS]
    if not chunks:
        raise HTTPException(422, 'No readable text chunks could be extracted from this source.')

    model = embedding_model()
    vectors = await embeddings(chunks, model)

    prune_expired_sandboxes(db)
    ensure_sandbox_owner(db)

    preset = ROLE_PRESETS[role]
    slug = (re.sub(r'[^a-z0-9]+', '-', agent_name.lower()).strip('-') or 'sandbox') + '-' + secrets.token_hex(4)
    starter_questions = extract_starter_questions(cleaned, role)
    widget_config = {
        'color': preset['color'],
        'position': 'right',
        'greeting': preset['greeting'],
        'logo': '',
        'launcher_icon': 'sparkle',
        'chat_template_id': preset['template_id'],
        'chat_customization': {
            'suggested_prompt': starter_questions[0] if starter_questions else 'What can you help me with?',
        },
        'persona': {
            'persona_id': role,
            'starter_prompts': starter_questions,
            **({'showcase_cards': showcase_cards[:4]} if showcase_cards else {}),
        },
    }

    bot = Bot(
        user_id=SANDBOX_OWNER_ID,
        name=agent_name,
        description=preset['description'],
        slug=slug,
        system_prompt=preset['system_prompt'],
        widget_config=widget_config,
        published=0,
    )
    db.add(bot)
    db.flush()
    bot.published_config = {
        'name': bot.name,
        'description': bot.description,
        'system_prompt': bot.system_prompt,
        'threshold': bot.threshold,
        'widget_config': dict(widget_config),
    }

    doc = Document(
        bot_id=bot.id,
        name=source_label[:200],
        source_type=source_type,
        source_uri=source_uri[:2000],
        content=cleaned,
        status='READY',
        chunk_count=len(chunks),
    )
    db.add(doc)
    db.flush()

    db.add_all(
        [
            Chunk(
                bot_id=bot.id,
                document_id=doc.id,
                content=text,
                embedding=vector,
                embedding_model=model,
                ordinal=ordinal,
            )
            for ordinal, (text, vector) in enumerate(zip(chunks, vectors))
        ]
    )
    db.flush()
    eval_bot(db, bot.id)

    raw_token = secrets.token_urlsafe(32)
    sandbox = SandboxAgent(
        bot_id=bot.id,
        token_hash=digest(raw_token),
        role=role,
        source_label=source_label[:200],
        starter_questions=starter_questions,
        message_count=0,
        expires_at=time.time() + SANDBOX_TTL_SECONDS,
    )
    db.add(sandbox)
    db.commit()

    response.set_cookie(
        SANDBOX_COOKIE,
        raw_token,
        max_age=SANDBOX_TTL_SECONDS,
        httponly=True,
        secure=PRODUCTION,
        samesite='lax',
        path='/',
        domain=_sandbox_cookie_domain(),
    )
    payload = _serialize_sandbox(sandbox, bot, db, len(chunks), len(cleaned.split()))
    payload['sandbox_token'] = raw_token
    return payload


@router.post('', status_code=201)
async def create_sandbox(body: SandboxCreateInput, request: Request, response: Response, db: DBSession = Depends(get_db)):
    """Create a temporary sandbox agent from a public URL or pasted text for instant homepage testing."""
    _enforce_sandbox_create_limits(db, request)
    url = (body.url or '').strip()
    text = (body.text or '').strip()
    if not url and not text:
        raise HTTPException(422, 'Enter a website URL or paste some business/document text.')

    extracted_products: list[dict] = []
    if url:
        try:
            if fetch_url is not _DEFAULT_SANDBOX_FETCH_URL:
                content = await fetch_url(url)
            else:
                content, extracted_products = await fetch_url_with_products(
                    url,
                    include_products=(body.role == 'ecommerce'),
                )
        except ValueError as error:
            raise HTTPException(422, str(error))
        except Exception:
            raise HTTPException(422, 'Could not fetch that website URL. Try another page or paste your text directly.')
        parsed = urlparse(url)
        source_label = f'{parsed.hostname or "Website"}{parsed.path if parsed.path not in ("", "/") else ""}'
        source_type, source_uri = 'url', url
    else:
        content = text
        source_label = 'Pasted knowledge'
        source_type, source_uri = 'text', ''

    agent_name = derive_agent_name(body.name, body.role, url=url or None)
    return await _create_sandbox_from_content(
        db=db,
        response=response,
        role=body.role,
        agent_name=agent_name,
        source_label=source_label,
        source_type=source_type,
        source_uri=source_uri,
        content=content,
        showcase_cards=extracted_products,
    )


@router.post('/upload', status_code=201)
async def upload_sandbox(
    request: Request,
    response: Response,
    role: str = Form('company'),
    name: str = Form(''),
    file: UploadFile = File(...),
    db: DBSession = Depends(get_db),
):
    """Create a temporary sandbox agent from an uploaded PDF, DOCX, TXT, or Markdown file."""
    _enforce_sandbox_create_limits(db, request)
    clean_role = (role or 'company').strip().lower()
    if clean_role not in ROLE_PRESETS:
        raise HTTPException(422, 'Choose a supported business or personal role.')

    raw = await file.read(SANDBOX_MAX_UPLOAD_BYTES + 1)
    if len(raw) > SANDBOX_MAX_UPLOAD_BYTES:
        raise HTTPException(422, 'Sandbox uploads are limited to 2 MB.')
    filename = Path(file.filename or 'document.txt').name[:200]
    try:
        content = await asyncio.to_thread(parse_file, filename, raw)
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception:
        raise HTTPException(422, 'Could not read that file. Use a readable PDF, DOCX, TXT, or Markdown file.')

    agent_name = derive_agent_name(name, clean_role, filename=filename)
    source_type = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'txt'
    return await _create_sandbox_from_content(
        db=db,
        response=response,
        role=clean_role,
        agent_name=agent_name,
        source_label=filename,
        source_type=source_type,
        source_uri='',
        content=content,
    )


@router.get('/current')
def current_sandbox(request: Request, db: DBSession = Depends(get_db)):
    """Restore an active unclaimed sandbox session from the browser cookie or X-Sandbox-Token header."""
    raw_token = _extract_sandbox_token(request)
    if not raw_token:
        return {'sandbox': None}
    sandbox = (
        db.query(SandboxAgent)
        .filter_by(token_hash=digest(raw_token))
        .filter(SandboxAgent.claimed_by_user_id.is_(None), SandboxAgent.expires_at > time.time())
        .first()
    )
    if not sandbox:
        return {'sandbox': None}
    bot = db.get(Bot, sandbox.bot_id)
    if not bot:
        return {'sandbox': None}
    chunk_count = db.query(Chunk).filter_by(bot_id=bot.id).count()
    doc = db.query(Document).filter_by(bot_id=bot.id).first()
    word_count = len((doc.content if doc else '').split())
    return {'sandbox': _serialize_sandbox(sandbox, bot, db, chunk_count, word_count)}


@router.post('/{sandbox_id}/chat')
async def chat_sandbox(sandbox_id: str, body: SandboxChatInput, request: Request, db: DBSession = Depends(get_db)):
    """Stream cited RAG replies for an active guest sandbox agent."""
    rate_limit(db, f'sandbox_chat_min:{client_ip(request)}', 15, 60)
    raw_token = _extract_sandbox_token(request, body.sandbox_token)
    sandbox = db.get(SandboxAgent, sandbox_id)
    if not sandbox or sandbox.claimed_by_user_id or sandbox.expires_at <= time.time():
        raise HTTPException(404, 'This sandbox preview has expired. Create a new preview to continue.')
    if not raw_token or not hmac.compare_digest(digest(raw_token), sandbox.token_hash):
        raise HTTPException(403, 'Invalid sandbox session. Create a fresh preview to chat.')
    if sandbox.message_count >= SANDBOX_MAX_MESSAGES:
        raise HTTPException(429, f'Sandbox preview limit ({SANDBOX_MAX_MESSAGES} messages) reached. Sign in free to save and continue.')
    _enforce_sandbox_chat_limits(db, request, body.visitor_id)

    claimed = db.execute(
        update(SandboxAgent)
        .where(SandboxAgent.id == sandbox.id, SandboxAgent.message_count < SANDBOX_MAX_MESSAGES)
        .values(message_count=SandboxAgent.message_count + 1)
    )
    db.commit()
    if claimed.rowcount != 1:
        raise HTTPException(429, f'Sandbox preview limit ({SANDBOX_MAX_MESSAGES} messages) reached. Sign in free to save and continue.')
    db.refresh(sandbox)

    bot = db.get(Bot, sandbox.bot_id)
    if not bot:
        raise HTTPException(404, 'Sandbox agent not found.')

    conversation = None
    if body.conversation_id:
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == body.conversation_id,
                Conversation.bot_id == bot.id,
                Conversation.visitor_id == body.visitor_id,
            )
            .first()
        )
        if not conversation:
            raise HTTPException(404, 'Conversation not found.')
    if not conversation:
        conversation = Conversation(bot_id=bot.id, visitor_id=body.visitor_id)
        db.add(conversation)
        db.flush()

    history = (
        db.query(Message)
        .filter_by(conversation_id=conversation.id)
        .order_by(Message.created_at.desc())
        .limit(20)
        .all()[::-1]
    )
    db.add(Message(conversation_id=conversation.id, bot_id=bot.id, role='user', content=body.message))
    db.commit()

    start = time.perf_counter()
    blocked, block_reason = await moderate_input(body.message)
    runtime = {'name': bot.name, 'description': bot.description, 'system_prompt': bot.system_prompt, 'threshold': bot.threshold}
    identity_answer = None if blocked else agent_identity_answer(bot, body.message, runtime)
    hits = [] if blocked or identity_answer else await retrieve_bot_context(db, bot.id, body.message, bot.threshold)
    confidence = 1.0 if identity_answer else max((h['confidence'] for h in hits), default=0)
    abstain = blocked or (not identity_answer and confidence < bot.threshold)
    citations = (
        [
            {
                'id': h['chunk'].id,
                'index': i + 1,
                'document_id': h['chunk'].document_id,
                'source': db.get(Document, h['chunk'].document_id).name,
                'excerpt': h['chunk'].content[:500],
            }
            for i, h in enumerate(hits)
        ]
        if not abstain
        else []
    )
    conv_id, bot_id, system_prompt = conversation.id, bot.id, bot.system_prompt
    messages_remaining = max(0, SANDBOX_MAX_MESSAGES - sandbox.message_count)

    from .workflow import record_bot_log

    return create_chat_stream_response(
        bot_id=bot_id,
        conv_id=conv_id,
        user_message_text=body.message,
        system_prompt=system_prompt,
        hits=hits,
        history=history,
        confidence=confidence,
        citations=citations,
        abstain=abstain,
        blocked=blocked,
        block_reason=block_reason,
        identity_answer=identity_answer,
        start_perf=start,
        record_bot_log=record_bot_log,
        billing_user_id=None,
        record_flags=True,
        export_langfuse=False,
        extra_done_fields={'messages_remaining': messages_remaining},
    )


@router.post('/claim')
def claim_sandbox(body: SandboxClaimInput, request: Request, response: Response, db: DBSession = Depends(get_db), user: User = Depends(current_user)):
    """Transfer ownership of an active sandbox agent to the signed-in user's workspace."""
    from .main import bot_data, bot_snapshot, check_document_quota, free_trial_expired
    from .workflow import record_bot_log

    raw_token = _extract_sandbox_token(request, body.sandbox_token)
    if not raw_token:
        raise HTTPException(404, 'No active sandbox agent was found to save.')

    query = db.query(SandboxAgent).filter_by(token_hash=digest(raw_token))
    if body.sandbox_id:
        query = query.filter_by(id=body.sandbox_id)
    sandbox = query.first()
    if not sandbox:
        raise HTTPException(404, 'Sandbox agent not found or already expired.')

    if sandbox.claimed_by_user_id:
        if sandbox.claimed_by_user_id == user.id:
            bot = db.get(Bot, sandbox.bot_id)
            if bot:
                response.delete_cookie(SANDBOX_COOKIE, path='/', domain=_sandbox_cookie_domain())
                return bot_data(bot, db)
        raise HTTPException(409, 'This sandbox agent has already been claimed.')

    if sandbox.expires_at <= time.time():
        raise HTTPException(410, 'This sandbox preview expired before it was saved.')

    if free_trial_expired(user):
        if int(user.topup_tokens or 0) <= 0:
            raise HTTPException(403, 'Your Free plan has ended. Add top-up tokens or choose a paid plan.')
        bot_limit = 1
    else:
        bot_limit = get_user_plan_limits(db, user)['bots']

    if db.query(Bot).filter_by(user_id=user.id).count() >= bot_limit:
        raise HTTPException(403, 'Agent limit reached on your current plan. Upgrade or remove an existing agent to save this sandbox.')

    bot = db.get(Bot, sandbox.bot_id)
    if not bot:
        raise HTTPException(404, 'Sandbox agent not found.')

    doc_count = db.query(Document).filter_by(bot_id=bot.id).count()
    check_document_quota(db, user, extra=max(1, doc_count), bot_id=bot.id)

    bot.user_id = user.id
    bot.published_config = bot_snapshot(bot)
    sandbox.claimed_by_user_id = user.id
    sandbox.claimed_at = now()
    db.commit()

    record_bot_log(
        db,
        bot.id,
        'dashboard',
        None,
        {'event_type': 'sandbox_claimed', 'severity': 'info', 'title': 'Sandbox agent saved to workspace', 'details': {'role': sandbox.role, 'source_label': sandbox.source_label}},
    )
    notify_agent_created(
        bot_id=bot.id,
        bot_name=bot.name,
        bot_slug=bot.slug,
        owner_name=user.name,
        owner_email=user.email,
        owner_plan=user.plan,
    )
    response.delete_cookie(SANDBOX_COOKIE, path='/', domain=_sandbox_cookie_domain())
    return bot_data(bot, db)
