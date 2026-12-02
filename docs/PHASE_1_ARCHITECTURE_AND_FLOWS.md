# Phase 1 Architecture, Technologies & Detailed Flows

This document captures the complete Phase 1 implementation of **Sloty / AgentForge** — a multi-tenant AI knowledge-agent builder, visual workflow platform, and embeddable chat widget.

---

## 1. System Overview & Architecture

Phase 1 runs as a containerized multi-service web application behind a single TLS reverse proxy (`Caddy`), serving two Next.js frontends (`web` and `admin`), a FastAPI backend (`api`), a Celery async worker + scheduler (`worker`), PostgreSQL with `pgvector`, and Redis.

```mermaid
flowchart LR
    Visitor["Website Visitor / Share Link User"] -->|HTTPS| Caddy["Caddy 2 (TLS + Headers + 15MB cap)"]
    Owner["Workspace Owner"] -->|HTTPS| Caddy
    Admin["Platform Admin"] -->|HTTPS| Caddy

    Caddy -->|/api/* /widget.js /widget-preview/* /health| API["FastAPI API (:8000)"]
    Caddy -->|WEB_DOMAIN| Web["Next.js Web (:3000)"]
    Caddy -->|ADMIN_DOMAIN| AdminApp["Next.js Admin (:3001)"]

    API -->|SQL + pgvector HNSW + GIN| Postgres[("PostgreSQL 16 + pgvector")]
    API -->|Rate limits + Celery broker| Redis[("Redis 7")]
    Redis --> Worker["Celery Worker + Beat"]
    Worker --> Postgres

    API -->|Upload raw files & logos| S3["AWS S3 / Cloudflare R2"]
    API -->|Chat, Embeddings, Moderation, Summary| OpenAI["OpenAI API"]
    API -.->|Optional fallback stream| Anthropic["Anthropic Claude"]
    API -.->|Optional cross-encoder rerank| Cohere["Cohere Rerank"]
    API -.->|Billing| Billing["Stripe / Razorpay"]
    API -.->|Alerts| Slack["Slack Webhooks / Bot"]
    API -.->|OTLP Traces| Langfuse["Langfuse"]
```

---

## 2. Technology Stack

| Layer | Technology / Library | Purpose |
| :--- | :--- | :--- |
| **User Frontend (`apps/web`)** | Next.js `^16.4.0`, React `^19.1.0`, TypeScript `^5.7.0`, `lucide-react` | Marketing site, auth UI, workspace dashboard, Knowledge manager, Playground, Chat themes, Workflow Studio, Billing, Hosted shareable chat (`/chat/[slug]`) |
| **Admin Portal (`apps/admin`)** | Next.js `^16.4.0`, React `^19.1.0`, TypeScript `^5.7.0`, `lucide-react` | Platform administration, user/plan/token overrides, audits, support tickets, site-bot management |
| **Embeddable Widget (`apps/widget`)** | Vanilla JS Web Component (`<agentforge-widget>`) + Shadow DOM + `<iframe>` | Zero-dependency `<script src=".../widget.js" data-agent-key="...">` launcher embedding `/chat/[slug]` on third-party sites |
| **Backend API (`services/api`)** | Python `3.12`, FastAPI `>=0.115,<1`, Uvicorn, Pydantic v2, `httpx` | REST endpoints, SSE token streaming, RAG retrieval, guardrails, OAuth, webhooks, public widget endpoints |
| **Database & Vector Search** | SQLAlchemy `>=2.0,<3`, `psycopg[binary]`, PostgreSQL 16 + `pgvector` (`vector(256)`) | Multi-tenant relational data, HNSW cosine vector index (`chunks_embedding_hnsw`), English GIN full-text index (`chunks_search_gin`), SQLite fallback for local dev/tests |
| **Async Jobs & Scheduler** | Celery `>=5.4,<6` + Redis 7 (`--appendonly yes`) | Document ingestion (`agentforge.ingest`), stale job recovery (`agentforge.recover` every 60s), 24h log pruning (`agentforge.cleanup_api_logs`), FastAPI `BackgroundTasks` fallback locally |
| **Document Parsing** | `pypdf` (`>=5,<7`, layout mode), Python `zipfile` + `ElementTree`, `HTMLParser` | PDF (up to 300 pages), DOCX, TXT, Markdown parsing, and SSRF-safe HTML/text URL fetching |
| **Security & Crypto** | `cryptography` (Fernet), `hashlib.scrypt`, HMAC-SHA256 | Password hashing (`scrypt`), session token digests, encrypted workflow API headers/auth, webhook signature verification, injection/secret guardrails |
| **Object Storage** | `boto3` (`>=1.35,<2`) | Raw document archival, cropped agent widget logos, and site branding logos on AWS S3 or Cloudflare R2 |
| **Payments** | `stripe` (`>=16,<17`), Razorpay REST API (`httpx`) | Subscriptions (`free`, `pro`, `team`), one-time token top-ups, idempotent webhook processing |
| **Reverse Proxy** | Caddy 2 (`caddy:2-alpine`) | Automatic Let's Encrypt HTTPS, HSTS/CSP/X-Frame-Options, `X-Real-IP` forwarding, `flush_interval -1` for SSE streaming, 15 MB body cap |
| **Testing & CI/CD** | `pytest` (`>=8,<10`), Next.js `tsc` + `npm run build`, GitHub Actions | Unit/integration tests (SQLite + pgvector CI), 50-question golden retrieval gate, automated EC2 SSH deploy |

---

## 3. Repository & Module Map

### Frontend (`apps/web/app` & `apps/web/components`)
- **Public & Marketing Routes:** `/` (landing), `/features`, `/about`, `/plans`, `/docs`, `/faqs`, `/api-docs`, `/privacy`, `/terms`, `/support`
- **Auth & Setup Routes:** `/setup`
- **Workspace Routes:** `/agents`, `/analytics`, `/conversations`, `/api-keys`, `/profile`
- **Hosted Agent Chat Route:** `/chat/[slug]` (also loaded inside `widget.js` iframe)
- **Core Components:**
  - `Dashboard.tsx` — Agent builder, Knowledge uploads/URLs, Playground, Improve (Flags), Settings, Embed & Share themes, Billing
  - `Chat.tsx` & `chat-templates.css` — Shared chat UI for Playground, `/chat/[slug]`, and `widget.js` iframe (themes, citations, `Thinking…` animated indicator)
  - `LogoCropModal.tsx` — Client-side avatar/logo cropper uploading cropped PNGs to S3/R2
  - `WorkflowStudio.tsx` — Drag-and-drop visual workflow editor + live draft emulator
  - `WebsiteAssistant.tsx` — Platform helper widget ("Sloty") with guided walkthroughs

### Backend (`services/api`)
- `main.py` — FastAPI app, lifespan migrations, CORS/CSRF middleware, auth, bots, versioning, documents, logo proxy, chat SSE streaming, billing/usage endpoints
- `config.py` — `.env` loader (`setdefault`), origin settings, plan limits (`free`, `pro`, `team`)
- `database.py` — SQLAlchemy models (`User`, `LoginSession`, `Bot`, `AgentVersion`, `Document`, `Chunk`, `Conversation`, `Message`, `Flag`, `EvalRun`, `ApiKey`, `Workflow`, `WorkflowApiLog`, `BotActivityLog`, `RateBucket`, `TokenUsage`, `Payment`, `SupportTicket`, etc.) + custom `vector(256)` SQLAlchemy type
- `migrations.py` — Idempotent startup/release schema & index creation (uses Postgres advisory lock `48151623`)
- `security.py` — `client_ip` (`X-Real-IP` validation), `scrypt` password hashing, `current_user` (cookie/Bearer), `owned_bot`, atomic Redis Lua / SQL `RateBucket` rate limiting
- `guardrails.py` — Unicode NFKC + zero-width normalization, regex prompt-injection blocker, optional OpenAI Moderation API check, secret redaction (`sanitize_output`, `safe_stream_split`), per-IP and per-visitor chat budgets (`enforce_chat_abuse_limits`)
- `ingestion.py` — `parse_file`, SSRF-pinned `fetch_url`, `ingest` (3 retries + atomic DB claim), `eval_bot`
- `rag.py` — Tokenization/stemming (`words`), `chunk_text`, `embed` (local feature-hashing), `rrf`, `retrieve`, `rerank` (optional Cohere), `extractive_answer`, `build_document_summary`, `summarize_document_outline`, `generate`, `generate_stream`, `evaluate`
- `providers.py` — `embeddings` (local or OpenAI 256-dim batches), `hybrid_search` (pgvector cosine + Postgres `tsvector` BM25 or SQLite fallback), `_expand_with_neighbors`, `retrieve_bot_context`, S3/R2 helpers, Langfuse OTLP trace exporter
- `workflow.py` — Graph validation, Fernet encryption for workflow API secrets, `run_graph` execution engine, `knowledge_answer`, activity/API log endpoints
- `workers.py` — Celery app, `agentforge.ingest`, `agentforge.recover`, `agentforge.cleanup_api_logs`, local `BackgroundTasks` fallback
- `billing.py`, `oauth.py`, `admin.py`, `slack.py`, `evals.py`, `site_bot.py`, `support.py`, `chat_templates.py`

---

## 4. Detailed End-to-End Flows

### 4.1 Authentication, Sessions & Request Security
1. **Sign Up / Login (`POST /api/v1/auth/register`, `/login`):**
   - Passwords hashed with `scrypt` (`n=16384, r=8, p=1`) + 16-byte random salt; verified via `hmac.compare_digest`.
   - New free users receive `free_started_at = now()`, `free_trial_used = 1`, and plan token allowance (`100,000` tokens on Free).
   - Creates a random session token, stores its SHA-256 `digest` in `sessions`, and sets an `HttpOnly` cookie (`agentforge_session`).
2. **Google OAuth (`/api/v1/auth/google/start`, `/callback`):**
   - Uses PKCE + signed state cookie matching `GOOGLE_REDIRECT_URI`.
3. **API Keys & Middleware Protection:**
   - Machine clients authenticate with `Authorization: Bearer <key>` checked against SHA-256 hashes in `api_keys`.
   - Mutating dashboard requests require matching `Origin` (`WEB_ORIGIN` / `ADMIN_WEB_ORIGIN`) and `X-AgentForge-Client` header to prevent CSRF.
   - Public routes (`/api/v1/public/*`, `/api/v1/chat/*`, `/widget.js`) intentionally allow cross-origin embedding without owner cookies.

---

### 4.2 Agent Configuration, Cropped Logos & Versioning
1. **Creation & Draft Edits:** Owners configure agent `name`, `description`, `system_prompt`, `threshold` (default `0.22`), `widget_config` (color, position, greeting, launcher icon, logo, `chat_theme`).
2. **Logo Upload (`POST /api/v1/bots/{bot_id}/widget/logo`):**
   - User crops an image in `LogoCropModal.tsx` and uploads PNG/JPEG/WEBP/GIF bytes.
   - API validates magic bytes (`LOGO_TYPES`), stores the asset in S3/R2 (`agent-assets/{bot_id}/logos/{uuid}.{ext}`), saves the `s3://...` reference in `widget_config.logo`, and syncs `published_config` if already published.
   - Public widget and `/chat/[slug]` resolve logos through `/api/v1/public/bots/{public_key}/logo?v=<hash>` with `X-Content-Type-Options: nosniff` and `Cache-Control: public, max-age=3600` (when `?v=` is present).
3. **Publishing & Rollback (`AgentVersion`):**
   - Publishing freezes a `published_config` snapshot on `bots` and appends an immutable `AgentVersion` row (`major.minor`), allowing rollback at any time.

---

### 4.3 Knowledge Upload, Parsing & Indexing Flow
1. **Upload Validation (`POST /api/v1/bots/{bot_id}/documents/upload` or `/documents`):**
   - Enforces `check_document_quota` (plan document limits: 10 Free / 100 Pro / 500 Team) and per-user upload rate limits.
   - `parse_file` enforces **10 MB** (`MAX_BYTES`) max upload size:
     - **PDF:** Checks `%PDF-` signature, max **300 pages**, extracts each page using `pypdf` `extraction_mode='layout'` (with plain fallback), normalizes excess spacing, and prefixes each non-empty page with `[Page N]`.
     - **DOCX:** Checks `PK` signature, enforces `40 * MAX_BYTES` decompressed XML limit (zip-bomb protection), extracts `<w:p>` / `<w:t>` text.
     - **TXT / MD:** Rejects null bytes and decodes UTF-8.
   - **URL Import (`fetch_url`):** Validates public HTTP/HTTPS on ports 80/443, resolves DNS manually and rejects private/loopback/reserved IPs (SSRF prevention), disables redirects, caps body at 10 MB, and strips scripts/styles via `TextHTML`.
   - Optionally archives raw bytes to S3/R2 (`store_raw`) and dispatches indexing to Celery (`REDIS_URL`) or FastAPI `BackgroundTasks`.
2. **Worker Ingestion (`ingest(document_id)` in `ingestion.py`):**
   - Atomically transitions `Document.status` to `PROCESSING` (`rowcount == 1`) with up to **3 attempts** (exponential backoff) and stale-lock recovery (>600s) via Celery Beat.
   - **Structure-Aware Chunking (`chunk_text`):**
     - Flat single-line text or short docs (`<= 512` words) keep contiguous `512`-word / `77`-word overlap slicing.
     - Multi-page / structured text splits at `[Page N]`, headings (`_is_heading_line`), and paragraph boundaries while prepending `[Page X | Section: Y]` context headers. Enforces max **1,000 chunks**.
   - **One-Time Document Overview (`ordinal = -1`):**
     - For documents with `>= 4` chunks, `summarize_document_outline` builds a `$0` structural outline (`build_document_summary`) and—if `OPENAI_API_KEY` is set and `ENABLE_INGEST_SUMMARY` is enabled—makes one cheap `gpt-4o-mini` call over up to 40 evenly spaced 360-char chunk previews (`<= 14,000` chars) to produce a concise `<350`-word `[Document Overview & Index]` chunk (with silent fallback to the structural outline on error).
   - **Embedding & Persistence:**
     - Embeds all chunks (`ordinal >= 0` + optional `-1` overview) in batches of 64 as `256`-dimensional vectors (`local:feature-hash-256` or `openai:text-embedding-3-small`).
     - Replaces prior chunks for the document, sets `status = 'READY'`, runs smoke evaluation (`eval_bot`), and optionally runs LLM synthetic QA (`EVAL_PROVIDER=openai`).

---

### 4.4 Chat, Guardrails, Tiered RAG & Streaming Flow (`POST /api/v1/chat/{key}`)
1. **Access & Quotas:**
   - Checks agent existence/publication (unpublished agents only allow authenticated owners).
   - Runs `enforce_chat_abuse_limits` using verified `client_ip` (`X-Real-IP`): per-IP burst (`30/min`), per-IP hourly (`180/hr`), per-visitor hourly (`60/hr`), and per-visitor daily (`250/day`), backed by atomic Redis Lua scripts or SQL `RateBucket`.
   - Checks account balance (`subscription_tokens` / `topup_tokens` > 0 and 30-day free trial status).
2. **Input Safety (`moderate_input`):**
   - Normalizes Unicode (`NFKC`) and strips zero-width obfuscation characters before running `INJECTION` regex checks.
   - If `OPENAI_API_KEY` is set and `ENABLE_OPENAI_MODERATION != '0'`, calls OpenAI `omni-moderation-latest` (fails open with a warning log on transient API errors).
3. **Identity Shortcut & Optional Visual Workflow:**
   - Questions matching `AGENT_IDENTITY_QUESTION` (*"who are you"*, *"what can you do"*) reply directly from the agent's name and description.
   - If an agent has a published, enabled `Workflow`, `run_graph` executes nodes (`start` → `intent` / `capture` / `condition` / `api` / `knowledge` / `message` → `end`) persisting `conversation.workflow_state` across turns.
4. **Tiered Retrieval (`retrieve_bot_context` in `providers.py`):**
   - **Tier 1 — Small Knowledge Base (`<= 8` content chunks, `FULL_CONTEXT_CHUNK_LIMIT`):**
     - Scores all chunks against the question.
     - If off-topic (below `threshold` and not a `WHOLE_DOC_QUERY`), abstains cleanly.
     - Otherwise returns **all chunks in `(document_id, ordinal)` order** so counting, listing, and multi-page summaries see the complete document.
   - **Tier 2 — Large Knowledge Base (`> 8` content chunks):**
     - Runs `hybrid_search` (PostgreSQL `pgvector` HNSW cosine `<=>` top 50 + Postgres `tsvector` BM25 top 50, fused with Reciprocal Rank Fusion `rrf`, weighting semantic similarity `0.65` for OpenAI vectors vs `0.75` lexical coverage for local vectors).
     - Applies optional Cohere `rerank-v3.5` if `COHERE_API_KEY` is configured (or passes ranked hits directly).
     - On `WHOLE_DOC_QUERY` (*"summarize"*, *"list all chapters"*, *"how many..."*), injects stored `[Document Overview & Index]` chunks (`ordinal = -1`).
     - If confidence passes `threshold`, `_expand_with_neighbors` fetches adjacent chunks (`ordinal ± 1`) for the top 4 hits from DB at `$0` external cost, deduplicates up to **10 chunks**, and sorts in document reading order.
5. **SSE Streaming, Output Scrubbing & Accounting:**
   - Streams SSE frames (`meta` → `token` chunks → `done`):
     - Primary model: OpenAI `gpt-4o-mini` (or `OPENAI_COMPLEX_MODEL` for long/comparative queries), `temperature=0.1`, `max_tokens=800`, keeping the last 6 messages + bounded summary of older history.
     - Optional Anthropic fallback only if **zero OpenAI tokens** have been emitted yet.
     - No-key fallback: deterministic `extractive_answer`.
   - `safe_stream_split` buffers trailing partial tokens until whitespace so secrets split across chunk boundaries (OpenAI/Anthropic/AWS/Stripe/Razorpay/Postgres URIs/private keys) are redacted with `[redacted]` before streaming to the browser.
   - Persists assistant `Message`, deducts tokens (`subscription_tokens` first, then `topup_tokens`, clamped at `0`), logs `TokenUsage`, records quality `Flag`s (`no_answer`, `possible_hallucination`, `low_confidence`, `negative_sentiment`, `prompt_injection`, `content_moderation`), and optionally exports an OTLP trace to Langfuse.

---

### 4.5 Frontend Chat Experience (`Chat.tsx` & `widget.js`)
- **3 Surfaces, 1 Component:** Playground (`Dashboard.tsx`), hosted share link (`/chat/[slug]`), and third-party site embeds (`apps/widget/widget.js` Web Component rendering an `<iframe>` to `/chat/[slug]`) all use `Chat.tsx`.
- **Typing Indicator:** While awaiting the first token on the active assistant turn, displays an animated 3-dot `Thinking…` indicator styled via `--chat-muted` across all light and dark chat templates.
- **Session Persistence:** Anonymous visitors receive a `sessionStorage` `af_visitor` UUID and restore history via `/api/v1/public/chat/{key}/history`.

---

## 5. Verification & Quality Gates

- **Backend (`services/api/tests/`):**
  - `test_rag.py` — Chunk overlap, RRF fusion, PDF `[Page N]` extraction, section-aware chunking, outline generation, Tier 1 & Tier 2 retrieval, ingestion summary chunk rules.
  - `test_golden.py` — 50-question retrieval regression gate (>= 90% accuracy).
  - `test_guardrails.py` — Injection/obfuscation blocking, OpenAI moderation mock, split-stream secret scrubbing, `client_ip` spoofing resistance, visitor/IP chat rate limits.
  - `test_api.py`, `test_providers.py`, `test_workflow.py`, `test_slack.py` — Auth, tenant isolation, uploads, SSE streaming, S3 logo versioning, billing webhooks, workflows, Slack alerts.
- **CI (`.github/workflows/ci.yml`):** Runs Python tests against both **SQLite** and **`pgvector/pgvector:pg16`**, plus `npm run typecheck`, `npm run build`, and `npm audit --omit=dev --audit-level=high` for `apps/web` and `apps/admin`.
