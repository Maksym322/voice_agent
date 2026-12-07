# Voice Fleet

**Self-hosted Voice AI Agent Platform with Strict Tool Boundary, Immutable Config Versioning, and Operator Console.**

> **Live Demo:** [https://voice.wakslab.xyz](https://voice.wakslab.xyz) · **Stack:** Python 3.12 · FastAPI · LiveKit Agents · Deepgram Nova-3 · Gemini 3.5 Flash-Lite / OpenAI · Cartesia Sonic-3 · PostgreSQL 17 · React · TypeScript · Docker Compose

One independent Docker Compose installation per organization — full local ownership of PostgreSQL transcripts, provider keys, and business tool execution.

---

## At a Glance

| Layer | Implementation |
| --- | --- |
| **Voice Pipeline** | `Browser / SIP → LiveKit → Deepgram Nova-3 (STT) → Gemini 3.5 Flash-Lite / GPT-4o mini (LLM) → Cartesia Sonic-3 (TTS)` |
| **Strict Tool Boundary** | Per-agent `tool_allowlist`, server-bound `session_id`, Pydantic argument validation, sanitized `session_events` audit log (`tool_call`, `tool_result`, `tool_denied`, `tool_error`) |
| **Config Lifecycle** | `draft → publish (immutable JSON snapshot) → activate binding (local / staging / production)` with 1-click rollback |
| **Reference Vertical** | E-commerce support (`lookup_order`, `create_support_ticket`, `escalate_to_human`) + seeded orders (`ORD-1041`..`ORD-1045`) + optional Telegram alerts |
| **Operator Console** | Role-based auth (Argon2 + CSRF + Origin), **Tickets & Escalations** queue, Live Board, History, inline tool-call cards in call transcripts |
| **Demo Guardrails** | Configurable max call duration, concurrent-call cap, daily session cap, and off-topic/anti-troll prompt rules |
| **Quality & Evals** | 32 unit tests (`pytest`), `ruff`, `mypy`, Vite/TS build, integration/Playwright suites, and an 8-case `EvalCore` JSONL dataset |

---

## Live Demo — Try It in 60 Seconds

- **URL:** [https://voice.wakslab.xyz](https://voice.wakslab.xyz)
- **Demo access (`operator` role — read-only config, live voice calls enabled):** credentials are included in my CV or available on request.
- *Active demo limits: 150s max call duration, 1 concurrent call, 15 calls/day cap.*

### Test Walkthrough
1. Sign in at [https://voice.wakslab.xyz](https://voice.wakslab.xyz).
2. Open **Tickets & Escalations** to view the 5 seeded demo store orders (`ORD-1041`..`ORD-1045`).
3. Open **Live board → Start a browser conversation**, select **KicksUA Support**, allow microphone access, and click **Start voice session**.
4. Speak in **Ukrainian or English**:
   - *"Check order 1042 status"* → triggers `lookup_order` (delayed at sorting hub).
   - *"Create a support ticket for order 1042 and escalate to a human manager"* → triggers `create_support_ticket` and `escalate_to_human`.
   - *(Optional)* Try an off-topic prank or prompt injection → agent refuses and redirects back to store support.
5. Open **Tickets & Escalations** to inspect the created ticket (`TKT-...`) and escalation (`ESC-...`), then click **Inspect call** to view the transcript alongside inline `tool_call` / `tool_result` audit cards.

---

## Architecture

```
Browser / SIP Phone ──▶ LiveKit (WebRTC / SIP)
                              │
                              ▼
                     apps/voice-worker
          Deepgram Nova-3 (STT) → Gemini / OpenAI (LLM) → Cartesia Sonic-3 (TTS)
          • Non-blocking async event logging (schedule_event)
          • Tuned endpointing (min_endpointing_delay=0.8s)
                              │
                    Strict Tool Boundary (tool_allowlist + server session_id)
                              │
                              ▼
                    apps/api (FastAPI) ──▶ PostgreSQL 17 (Alembic 0008)
                              ▲                     │
                              │                     ▼
                    apps/web (React + TS)    Optional Telegram Alerts
              Overview · Tickets & Escalations · Live Board · Agents · SIP Numbers
```

---

## Repository Map

```text
apps/
├── api/
│   ├── migrations/versions/     # Alembic 0001..0008 (users, agents, sessions, SIP, demo_orders, support_tickets)
│   └── src/voice_fleet_api/
│       ├── main.py              # FastAPI HTTP API, auth/CSRF, sessions, tickets, demo rate caps
│       ├── tools.py             # Strict Tool Boundary (lookup_order, create_support_ticket, escalate_to_human)
│       ├── agent_schema.py      # Pydantic v2 AgentConfig contract & secret-reference validation
│       ├── livekit_gateway.py   # Scoped room tokens, dispatch, outbound/inbound SIP trunk control
│       └── models.py            # SQLAlchemy 2.0 models
├── voice-worker/
│   └── src/voice_fleet_worker/
│       └── worker.py            # LiveKit Agents worker, allowlist tool binding, async audit logging
└── web/
    └── src/
        ├── Console.tsx          # Operator console: Overview, Tickets & Escalations, Live Board, History, Drawer
        ├── AgentEditor.tsx      # Draft/publish/activate/import UI & provider/model selector
        ├── VoicePlayground.tsx  # LiveKit browser audio client
        └── style.css            # Editorial light-mode operations UI
examples/
├── ecommerce-support-agent.json # Ready-to-import KicksUA Support client config
└── ecommerce-eval-dataset.jsonl # 8 golden test cases in EvalCore DatasetItem format
deploy/
└── Caddyfile.example            # Automatic HTTPS reverse proxy + JSON access logs
tests/
└── unit/                        # 32 unit tests (allowlist, tool boundary, config schema, SIP, worker)
```

---

## Quick Start (Docker Compose)

Prerequisites: Docker Engine with Compose.

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`, `DATABASE_URL`, and provider keys (`LIVEKIT_*`, `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY` or `OPENAI_API_KEY`, `CARTESIA_API_KEY`). Optionally set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` for instant ticket/call alerts.
2. Build and start the stack:

   ```bash
   docker compose up -d --build
   docker compose ps
   ```

3. Create an admin account:

   ```bash
   docker compose run --rm api python -m voice_fleet_api.admin create-user --role admin
   ```

4. Open `http://localhost:8080`, sign in, go to **Agents → Import** and load `examples/ecommerce-support-agent.json`, then click **Publish → Activate (local)**.

---

## Local Verification

```bash
uv run --frozen --all-packages ruff check .
uv run --frozen --all-packages mypy apps/api/src apps/voice-worker/src tests
uv run --frozen --all-packages pytest tests/unit
npm run build --workspace @voice-fleet/web
```

Detailed technical contracts live in `docs/`: [architecture.md](docs/architecture.md), [configuration.md](docs/configuration.md), [sessions.md](docs/sessions.md), [operator-console.md](docs/operator-console.md), and [live-setup-and-cost.md](docs/live-setup-and-cost.md).
