# Teacher WhatsApp AI Agent

A FastAPI + Redis + PostgreSQL + LangGraph assistant for managing parent messages on WhatsApp via the Meta Cloud API (`v21.0`). Urgent messages trigger a deterministic emergency bypass, while routine questions (homework, FAQs, absences) are triaged and routed through a Human-in-the-Loop (HITL) approval workflow with the teacher on WhatsApp.

## Architecture

- **Webhook API (`FastAPI`):** Receives Meta WhatsApp Cloud API webhooks (`GET`/`POST /webhook/whatsapp`), deduplicates message IDs, and enqueues jobs into Redis.
- **Queue & Worker (`Redis` + `app/workers/consumer.py`):** Consumes `wa:queue:inbound`, schedules retries on `wa:queue:retry`, and processes outbound replies via `WhatsAppClient`.
- **Emergency Guardrail (`app/guardrails/emergency.py`):** Runs regex/keyword checks plus an LLM confirmation gate (`is_emergency AND valid_category AND confidence >= 0.85`) before standard triage.
- **Triage & RAG (`LangGraph` in `app/agent/graph.py`):** Classifies parent intent and drafts grounded replies using PostgreSQL + `pgvector`.
- **HITL Approval (`app/hitl/store.py`, `app/hitl/commands.py`):** Persists drafts in `pending_approvals` and sends approval prompts to the teacher's WhatsApp number (`TEACHER_WA_NUMBER`).
- **LLM Provider (`app/llm/gemini.py`):** Calls Gemini REST endpoints (`gemini-3.5-flash-lite` / `gemini-4-hydrogen`).

## Project Structure

```text
app/
├── api/            # FastAPI routes (webhook, teacher endpoints)
├── agent/          # LangGraph state graph (agent_graph)
├── guardrails/     # Emergency bypass (regex + LLM gate)
├── hitl/           # Approval command parser & PostgreSQL store
├── llm/            # Gemini provider & factory
├── rag/            # DB helper & schema.sql
├── whatsapp/       # Message parser & Meta Cloud API client
├── workers/        # Redis queue & async consumer
└── config.py       # Settings loaded from .env
```

## Setup

### 1. Environment Variables
Create a `.env` file (do not commit it):

```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
EMERGENCY_LLM_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=<your-gemini-api-key>

DATABASE_URL=postgresql://<user>:<password>@<host>:5432/<db>
REDIS_URL=redis://localhost:6379/0

TEACHER_WA_NUMBER=91XXXXXXXXXX
WHATSAPP_ACCESS_TOKEN=<meta-cloud-api-token>
WHATSAPP_PHONE_NUMBER_ID=<phone-number-id>
WHATSAPP_VERIFY_TOKEN=<webhook-verify-token>
WA_DRY_RUN=False
```

### 2. Install Dependencies
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Apply Database Schema
Run `app/rag/schema.sql` (works even without `psql` installed):

```bash
python -c '
from pathlib import Path
from app.rag.db import get_conn

sql = Path("app/rag/schema.sql").read_text()
with get_conn() as conn:
    conn.execute(sql)
    conn.commit()
print("Schema applied.")
'
```

## Running Locally

1. **Start Redis and PostgreSQL.**
2. **Start the webhook server:**
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
3. **Expose via ngrok** and set the webhook callback URL in Meta Developer Portal to `<ngrok-url>/webhook/whatsapp`:
   ```bash
   ngrok http 8000
   ```
4. **Start the consumer worker:**
   ```bash
   python -m app.workers.consumer
   ```

## Teacher Approval Commands (HITL)

Reply to any pending draft from `TEACHER_WA_NUMBER` using the approval ID (`apr_xxxxxx`):

- `APPROVE apr_xxxxxx` — send the drafted reply as-is to the parent.
- `EDIT apr_xxxxxx <revised text>` — send your revised text to the parent.
- `REJECT apr_xxxxxx` — discard the draft without replying to the parent.

## Queue Inspection & Maintenance

Stop `consumer.py` before running maintenance commands.

**Inspect `wa:*` keys:**
```bash
python -c '
import os, redis
r = redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)
for k in sorted(r.scan_iter(match="wa:*")):
    print(k, r.type(k))
'
```

**Purge retry/inbound queues (keeping dedup keys):**
```bash
python -c '
import os, redis
r = redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)
targets = list(r.scan_iter(match="wa:queue:*"))
if targets:
    r.delete(*targets)
print("Deleted:", targets)
'
```