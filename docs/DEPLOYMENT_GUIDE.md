# Production Deployment & Operations Guide

This guide covers everything required to deploy, configure, verify, and operate Phase 1 in production using [`docker-compose.prod.yml`](../docker-compose.prod.yml), [`infra/Caddyfile`](../infra/Caddyfile), and [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml).

---

## 1. Deployment Architecture & CI/CD Flow

Production deploys run automatically when code is pushed or merged into `master` / `main` (or triggered manually via `workflow_dispatch`):

```mermaid
flowchart TD
    Dev["dev branch (local changes + tests)"] -->|Merge / PR| Master["master / main branch"]
    Master -->|Trigger| Verify["GitHub Actions: verify job<br/>(pytest workflow+slack, web & admin tsc)"]
    Verify -->|Fail| FailAlert["Slack Deploy Channel Alert"]
    Verify -->|Pass| StartAlert["Slack Deploy Started"]
    StartAlert --> SSH["SSH to AWS EC2 (EC2_APP_DIR)"]
    SSH --> GitSync["git fetch + reset --hard origin/master"]
    GitSync --> Compose["docker compose -f docker-compose.prod.yml up -d --build --remove-orphans"]
    Compose --> CaddyReload["Reload Caddyfile"]
    CaddyReload --> Health["Poll API /health up to 25x (75s max)"]
    Health --> Prune["docker image prune -f + Slack Completed"]
```

### Important CI Note
Notice [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) runs `test_workflow.py` and `test_slack.py` plus `tsc` typechecking before SSHing, while [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs the full pytest suite (SQLite + `pgvector/pgvector:pg16`), Next.js production builds, and `npm audit`. **Always verify `ci.yml` passes on your PR / `dev` branch before merging to `master`.**

---

## 2. Server, DNS & TLS Prerequisites (Focus Areas)

### EC2 Host Requirements
- **OS & Software:** Linux host (Ubuntu/Debian) with Docker Engine + Docker Compose v2 plugin and Git installed.
- **App Directory (`EC2_APP_DIR`):** Default `/opt/chatbot`, containing the cloned repo and your **production `.env` file** (kept on the server only—never commit `.env` to Git).
- **Firewall / Security Group:**
  - Open inbound `80/tcp`, `443/tcp`, `443/udp` (HTTP + HTTPS + HTTP/3 for Caddy).
  - Open `22/tcp` for SSH (restrict to your IP / GitHub runner access as appropriate).
  - **Keep `5432` (Postgres), `6379` (Redis), `8000` (API), `3000` (Web), `3001` (Admin) CLOSED externally** — Caddy routes all public traffic internally over Docker's private network.

### DNS & Cloudflare / Proxy Settings
- Create DNS `A` records pointing to your EC2 public IP for:
  - `WEB_DOMAIN` (e.g. `app.yourdomain.com`)
  - `ADMIN_DOMAIN` (e.g. `admin.yourdomain.com`)
  - Optional `www.<WEB_DOMAIN>` if using Caddy's `www` redirect.
- **Cloudflare Proxy Gotcha (CRITICAL):**
  - If proxying through Cloudflare (orange cloud), set **SSL/TLS encryption mode to `Full (strict)`** (not `Flexible`, which causes redirect loops with Caddy).
  - Ensure **TLS/SSL certificates** in Caddy (`caddy_data` volume) persist across redeploys; never wipe `caddy_data` unless migrating hosts.
  - Keep **HTTP/HTTPS buffering disabled** or short-lived for `/api/v1/chat/*` SSE streams (`Caddyfile` already sets `flush_interval -1`).

---

## 3. GitHub Repository Secrets

Configure these under **GitHub Repo → Settings → Secrets and variables → Actions**:

| Secret | Required | Purpose |
| :--- | :--- | :--- |
| `EC2_HOST` | **Yes** | Public IP or hostname of the EC2 server |
| `EC2_USER` | **Yes** | SSH login user (e.g. `ubuntu`) with Docker permissions |
| `EC2_SSH_KEY` | **Yes** | Private SSH key matching `~/.ssh/authorized_keys` on EC2 |
| `EC2_APP_DIR` | Optional | Path to cloned repo on EC2 (defaults to `/opt/chatbot`) |
| `SLACK_DEPLOY_WEBHOOK_URL` | Optional | Webhook URL for CI/deploy status notifications |
| `SLACK_BOT_TOKEN` | Optional | Alternative Slack bot token for deploy channel |
| `SLACK_DEPLOY_CHANNEL` | Optional | Target channel if using bot token (default `#sloty-deploy`) |

---

## 4. Production `.env` Focus Checklist (On EC2 Server)

### A. Mandatory Core Configuration
Without these, Docker Compose fails to start or auth/admin features break:

| Variable | Notes & What to Focus On |
| :--- | :--- |
| `WEB_DOMAIN` | Bare domain without protocol, e.g. `sloty.ai` or `app.example.com` |
| `ADMIN_DOMAIN` | Bare admin domain, e.g. `admin.example.com` (never share cookies across untrusted hosts) |
| `ACME_EMAIL` | Valid email for Let's Encrypt certificate expiry notices |
| `POSTGRES_USER` | Defaults to `agentforge` |
| `POSTGRES_PASSWORD` | **Required.** Use a strong random password; matches `postgres` and `api`/`worker` `DATABASE_URL` |
| `POSTGRES_DB` | Defaults to `agentforge` |
| `COOKIE_DOMAIN` | Defaults to `.${WEB_DOMAIN}` so sessions work consistently on the main domain |
| `ADMIN_USER_ID` | UUID of the owner user who gets access to the Admin Portal (`ADMIN_DOMAIN`) |
| `WORKFLOW_ENCRYPTION_KEY` | Strong random Fernet/secret key used to encrypt API node `Authorization` headers in the DB. **Never rotate or lose it** without re-saving workflow credentials. |

> Note: `docker-compose.prod.yml` automatically sets `APP_ENV=production`, `REDIS_URL=redis://redis:6379/0`, `WEB_ORIGIN=https://${WEB_DOMAIN}`, `ADMIN_WEB_ORIGIN=https://${ADMIN_DOMAIN}`, `PUBLIC_WEB_URL=https://${WEB_DOMAIN}`, and `GOOGLE_REDIRECT_URI=https://${WEB_DOMAIN}/api/v1/auth/google/callback`.

### B. AI, RAG & Guardrail Configuration

| Variable | Recommended Value | Why It Matters |
| :--- | :--- | :--- |
| `OPENAI_API_KEY` | Server OpenAI key | Powers chat generation, OpenAI embeddings, moderation, and upload overview summaries |
| `OPENAI_MODEL` | `gpt-4o-mini` | Cost-effective primary chat model |
| `OPENAI_COMPLEX_MODEL` | Optional (e.g. `gpt-4o`) | Auto-selected for queries >35 words or comparative terms (`compare`, `analyze`, `multi-step`) |
| `EMBEDDING_PROVIDER` | **`openai`** | **Critical for multi-page / 100+ page docs:** switches `hybrid_search` from local keyword-heavy hashing (`0.75` lexical) to 256-dim semantic vectors (`0.65` semantic) + Postgres HNSW |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Compact 256-dimensional vectors (`DIMENSIONS = 256`) |
| `ANTHROPIC_API_KEY` | Optional | Automatic failover stream if OpenAI returns HTTP error before the first token |
| `COHERE_API_KEY` | Optional | Cross-encoder `rerank-v3.5` on top 24 chunks; safely skipped when unset |
| `ENABLE_OPENAI_MODERATION` | `1` (default) | Runs `omni-moderation-latest` on chat inputs alongside regex prompt-injection detection |
| `ENABLE_INGEST_SUMMARY` | `true` (default) | Generates one-time `[Document Overview & Index]` chunk for `>= 4`-chunk files; set `false` to use free Python-only outlines |
| `FULL_CONTEXT_CHUNK_LIMIT` | `8` (default) | Agents with `<= 8` content chunks receive all chunks in reading order |

### C. File & Cropped Logo Storage (S3 / Cloudflare R2)
Cropped agent logos, site logos, and raw uploaded documents rely on S3-compatible object storage:
- `S3_BUCKET` — Bucket name
- `S3_ENDPOINT_URL` — Leave **blank for AWS S3**; set to `https://<account_id>.r2.cloudflarestorage.com` for **Cloudflare R2**
- `AWS_ACCESS_KEY_ID` & `AWS_SECRET_ACCESS_KEY` — Scoped IAM / R2 API credentials
- `AWS_DEFAULT_REGION` — e.g. `us-east-1` (use `auto` for Cloudflare R2)
- `S3_KEY_PREFIX` — Defaults to `documents`

### D. Payments, Google OAuth, Slack & Observability
- **Billing (`PAYMENT_PROVIDER=stripe` or `razorpay`):**
  - Stripe: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRO_PRICE_ID`, `STRIPE_TEAM_PRICE_ID` → Webhook endpoint: `https://${WEB_DOMAIN}/api/v1/webhooks/stripe`
  - Razorpay: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `RAZORPAY_PRO_PLAN_ID`, `RAZORPAY_TEAM_PLAN_ID` → Webhook endpoint: `https://${WEB_DOMAIN}/api/v1/webhooks/razorpay`
- **Google OAuth:** Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, and whitelist `https://${WEB_DOMAIN}/api/v1/auth/google/callback` in Google Cloud Console.
- **Slack Alerts:** Set `SLACK_SUPPORT_WEBHOOK_URL`, `SLACK_EVENTS_WEBHOOK_URL`, `SLACK_DEPLOY_WEBHOOK_URL` (or `SLACK_BOT_TOKEN`).
- **Langfuse Tracing:** Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` (defaults to `https://cloud.langfuse.com`). Keep these server-side only (`never` prefix with `NEXT_PUBLIC_`).

---

## 5. Critical Deployment Watchouts & Gotchas

### 1. Build-Time vs Runtime Environment Variables
- `NEXT_PUBLIC_API_URL` is baked into Next.js static/standalone bundles **at image build time** (`infra/Dockerfile.web` and `infra/Dockerfile.admin`).
- If you ever change `WEB_DOMAIN` or `ADMIN_DOMAIN` in `.env`, you **must rebuild** `web` and `admin`:
  ```bash
  docker compose -f docker-compose.prod.yml up -d --build web admin
  ```

### 2. Switching `EMBEDDING_PROVIDER` or Upgrading RAG Chunking
- Every chunk records its `embedding_model` (`local:feature-hash-256` vs `openai:text-embedding-3-small`), and `hybrid_search` scopes queries by `embedding_model` so mixed models don't crash.
- **Action needed when switching from `local` → `openai`, or after upgrading PDF/layout chunking:**
  - Trigger **Retrain** (or re-upload existing PDFs like multi-page resumes) so old chunks are replaced with OpenAI 256-dim vectors, `[Page N]` layout markers, section headers, and `ordinal = -1` overview chunks.
  - Note: Existing small agents (`<= 8` chunks) immediately benefit from full-context retrieval even before re-uploading.

### 3. Reverse Proxy Limits & Embedding Headers (`infra/Caddyfile`)
- **Upload Size Cap:** Caddy caps HTTP bodies at `15MB` (`max_size 15MB`), matching FastAPI's `10 MB` file limit (`MAX_BYTES`) + multipart overhead.
- **IP Spoofing Protection:** Caddy passes `header_up X-Real-IP {remote_host}` and FastAPI's `client_ip()` trusts `X-Real-IP` only, preventing clients from spoofing `X-Forwarded-For` to bypass rate limits.
- **Iframe Embedding:** `X-Frame-Options: SAMEORIGIN` is skipped for `/chat/*`, `/widget-preview/*`, `/widget.js`, and `/api/*` so third-party websites can embed your widget (`ADMIN_DOMAIN` stays strictly `X-Frame-Options: DENY` and `frame-ancestors 'none'`).

### 4. Abuse & Cost Rate Limits (`services/api/guardrails.py`)
Default public chat budgets (tunable via `.env` without code edits):
- `CHAT_IP_MINUTE_LIMIT=30` (burst per IP / min)
- `CHAT_IP_HOURLY_LIMIT=180` (per IP / hour)
- `VISITOR_CHAT_HOURLY_LIMIT=60` (per `visitor_id` / hour)
- `VISITOR_CHAT_DAILY_LIMIT=250` (per `visitor_id` / day)

### 5. Database Migrations & Persistent Volumes
- `services.api.migrations` runs automatically on API startup using PostgreSQL advisory lock `48151623`, ensuring `CREATE EXTENSION IF NOT EXISTS vector`, additive column checks, HNSW vector index (`chunks_embedding_hnsw`), and English GIN index (`chunks_search_gin`).
- **Docker Named Volumes (`docker-compose.prod.yml`):**
  - `postgres_data` — Primary relational & vector database (**back up regularly**)
  - `caddy_data` & `caddy_config` — TLS certificates & ACME state
  - `redis_data` — Redis AOF queue state
  - `api_data` — Fallback local `/app/data` storage
  - **Never run `docker compose down -v` in production** (that destroys all volumes and database data).

---

## 6. Post-Deploy Verification & Operations Runbook

### Quick Health & Container Check (on EC2)
```bash
cd /opt/chatbot
docker compose -f docker-compose.prod.yml ps
curl -fsS https://$WEB_DOMAIN/health
```
Expected `/health` response: `{"status":"ok","generation":"openai"}` (when `OPENAI_API_KEY` is active).

### Tail Service Logs
```bash
docker compose -f docker-compose.prod.yml logs -f --tail=100 api worker caddy
```
- Confirm `worker` logs show Celery worker + Beat running (`agentforge.recover` and `agentforge.cleanup_api_logs` scheduled every 60s).

### End-to-End Smoke Checklist After Major Deploys
1. Sign in on `https://$WEB_DOMAIN` and verify `/agents` loads.
2. Upload a multi-page PDF and verify status transitions `PENDING` → `PROCESSING` → `READY`.
3. Ask both a specific detail question and a whole-document/counting question in **Playground** (`Thinking…` indicator → streamed answer + citations).
4. Test the public share link (`/chat/<slug>`), verify logo loads cleanly, and confirm `widget.js` loads on an external page or `/widget-preview/<public_key>`.
5. Verify Stripe/Razorpay webhook delivery (if billing is enabled) and admin login on `https://$ADMIN_DOMAIN`.

### Database Backup & Restore
```bash
# Create compressed Postgres backup
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U "${POSTGRES_USER:-agentforge}" -d "${POSTGRES_DB:-agentforge}" -Fc > backup_$(date +%F).dump

# Restore from backup
cat backup_YYYY-MM-DD.dump | docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_restore -U "${POSTGRES_USER:-agentforge}" -d "${POSTGRES_DB:-agentforge}" --clean --if-exists
```

### Emergency Rollback
```bash
cd /opt/chatbot
git log -n 5 --oneline
git checkout <previous-good-commit>
docker compose -f docker-compose.prod.yml up -d --build
```
*(Or revert the merge commit on `master` and push so GitHub Actions redeploys cleanly.)*
