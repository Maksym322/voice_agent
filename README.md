# Voice Fleet

**Self-hosted Voice AI Agent Platform with Strict Tool Boundary, Immutable Config Versioning, and Operator Console.**

One independent Docker Compose installation per organization — full local ownership of PostgreSQL transcripts, provider keys, and tool execution.

---

## Live Demo — Try It Now

- **URL:** [https://voice.wakslab.xyz](https://voice.wakslab.xyz)
- **Demo account (`operator` role — read-only config, voice calls enabled):**
  - **Email:** `guest@wakslab.xyz`
  - **Password:** `1212121212121212121212`
- *Demo guardrails active: 150s max call duration, 1 concurrent call, 15 calls/day cap.*

### How to test in 60 seconds
1. Sign in at [https://voice.wakslab.xyz](https://voice.wakslab.xyz).
2. Open **Tickets & Escalations** in the left menu to see the 5 seeded store orders (`ORD-1041`..`ORD-1045`).
3. Open **Live board → Start a browser conversation**, select **KicksUA Support**, allow microphone access, and click **Start voice session**.
4. Speak in **Ukrainian or English**, for example:
   - *"Check order 1042 status"* → triggers `lookup_order` (delayed at sorting hub).
   - *"Create a support ticket for order 1042 about the delay and escalate to a human manager"* → triggers `create_support_ticket` and `escalate_to_human`.
   - *(Optional)* Try an off-topic prank or prompt injection → agent refuses and redirects back to store support.
5. Open **Tickets & Escalations** to see your newly created ticket (`TKT-...`) and escalation (`ESC-...`), then click **Inspect call** to view the full transcript alongside inline `tool_call` / `tool_result` audit cards.

---

## Architecture

```
Browser / SIP Phone ──▶ LiveKit Cloud / Self-Hosted
                              │
                              ▼
                     apps/voice-worker
          Deepgram Nova-3 (STT) → Gemini / OpenAI (LLM) → Cartesia Sonic-3 (TTS)
                              │
                    Strict Tool Boundary (allowlist + server session_id)
                              │
                              ▼
                    apps/api (FastAPI) ──▶ PostgreSQL 17 (Alembic 0008)
                              ▲                     │
                              │                     ▼
                    apps/web (React + TS)    Optional Telegram Alerts
              Overview · Tickets & Escalations · Live Board · Agents · SIP Numbers
```

### Core Capabilities

- **Immutable Agent Versioning & Rollback:** `draft → publish (immutable JSON snapshot) → activate binding` per environment (`local`, `staging`, `production`). Active calls stay pinned to their starting snapshot.
- **Strict Tool Boundary & Audit Trail (`apps/api/src/voice_fleet_api/tools.py`):**
  - Only tools explicitly enabled in `config.tool_allowlist` are bound to the LiveKit agent.
  - Server-side `session_id` is enforced outside LLM control; every allowed, denied, or failed tool call writes a sanitized audit event (`tool_call`, `tool_result`, `tool_denied`) to `session_events`.
  - Host-side credential brokering: provider keys and optional Telegram bot credentials stay in `.env` (`env:NAME` references), never in agent configs or database snapshots.
- **Reference E-Commerce Support Case (`examples/ecommerce-support-agent.json`):**
  - `lookup_order(order_number)` — queries seeded store orders (`ORD-1041`..`ORD-1045`).
  - `create_support_ticket(order_number, issue_type, summary, urgency)` — creates a real support ticket in PostgreSQL (+ optional Telegram notification).
  - `escalate_to_human(reason, urgency, order_number)` — raises a high-priority human escalation (`ESC-...`) surfaced in the console.
- **Operator & Client Console (`apps/web`):**
  - Role-based access (`admin`, `operator`, `viewer`), Argon2 password hashing, opaque server sessions with CSRF/Origin checks.
  - **Tickets & Escalations** queue with live status updates (`open`, `in_progress`, `resolved`), escalation badges, seeded order reference, and 1-click **Inspect call** linking directly to the full transcript and inline tool-call cards.
  - **Live Board & History** with real-time transcripts, interruption tracking, and speech-end-to-playback latency metrics.
- **SIP Telephony Ready (VF-005):** Outbound test calling (`CreateSIPParticipant`) and inbound number-scoped LiveKit trunk/dispatch lifecycle (`active`, `deprovisioning`, `retired`). *(Browser audio verified live; carrier SIP acceptance pending carrier provisioning.)*
- **EvalCore Golden Dataset (`examples/ecommerce-eval-dataset.jsonl`):** 8 structured evaluation cases covering order lookup, damaged/return tickets, escalation, not-found handling, and prompt-injection resistance.

---

## Quick Start (Docker Compose)

Prerequisites: Docker Engine with Compose.

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`, `DATABASE_URL`, and provider keys (`LIVEKIT_*`, `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY` or `OPENAI_API_KEY`, `CARTESIA_API_KEY`). Optionally set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` for instant ticket alerts.
2. Build and start the stack:

   ```bash
   docker compose build
   docker compose up -d
   docker compose ps
   ```

3. Create an admin user:

   ```bash
   docker compose run --rm api python -m voice_fleet_api.admin create-user --role admin
   ```

4. Open `http://localhost:8080`, sign in, go to **Agents → Import** and load `examples/ecommerce-support-agent.json`, then click **Publish** → **Activate (local)**.
5. Open **Live board → Start a browser conversation**, allow microphone access, and ask about order `1042` to test live `lookup_order`, `create_support_ticket`, and `escalate_to_human` end-to-end.

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL 17
- **Voice Pipeline:** LiveKit Agents, Deepgram Nova-3 (STT), Google Gemini 3.5 Flash-Lite / OpenAI GPT-4o mini (LLM), Cartesia Sonic-3 (TTS)
- **Frontend:** React, TypeScript, Vite, Nginx
- **Quality & Testing:** Pytest (32 unit tests + integration suite), Ruff, Mypy, Playwright E2E, EvalCore JSONL dataset

---

## Local Verification

```bash
uv run --frozen --all-packages ruff check .
uv run --frozen --all-packages mypy apps/api/src apps/voice-worker/src tests
uv run --frozen --all-packages pytest tests/unit
npm run build --workspace @voice-fleet/web
```

Detailed technical contracts live in `docs/`: [architecture.md](docs/architecture.md), [configuration.md](docs/configuration.md), [sessions.md](docs/sessions.md), [operator-console.md](docs/operator-console.md), and [live-setup-and-cost.md](docs/live-setup-and-cost.md).
