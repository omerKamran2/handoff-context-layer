# Handoff Intelligence Layer

CRM-agnostic middleware API that sits between AI chatbots and human agent tools.
When a chatbot escalates a conversation to a human, this service intercepts the
handoff, runs Claude enrichment (summary, sentiment, intent, suggested action),
and delivers a structured brief to the agent's helpdesk — before they say hello.

**MVP integration loop:** Botpress HITL webhook → this API → Claude enrichment →
Freshdesk ticket + private internal note (agent brief).

## Requirements

- Python 3.11+
- An Anthropic API key
- A Freshdesk account + API key

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configure

Copy the example env file and fill in your keys:

```bash
cp .env.example .env
```

| Variable            | Description                                                        |
| ------------------- | ------------------------------------------------------------------ |
| `ANTHROPIC_API_KEY` | Anthropic API key used for enrichment.                             |
| `CLAUDE_MODEL`      | Optional. Defaults to `claude-sonnet-4-5`.                         |
| `FRESHDESK_API_KEY` | Freshdesk API key (used as HTTP Basic username).                   |
| `FRESHDESK_DOMAIN`  | e.g. `yourcompany.freshdesk.com`.                                  |
| `INBOUND_API_KEY`   | Shared secret callers send in `x-api-key`. Blank = check disabled. |
| `PORT`              | Port to serve on. Defaults to `3000`.                             |

## Run

```bash
python -m app.main
# or:
uvicorn app.main:app --reload --port 3000
```

- Interactive API docs (OpenAPI): http://localhost:3000/docs
- Health check: http://localhost:3000/health

## Endpoints

### `GET /health`

Returns `{"status": "ok"}` with a 200.

### `POST /v1/handoff`

Accepts a handoff payload, enriches it, creates a Freshdesk ticket, attaches the
brief as a private internal note, and returns the ticket id, the brief, and the
end-to-end latency.

> MVP supports `target_helpdesk: "freshdesk"` only. Other targets are validated
> by the schema but rejected with a 422 until their adapters are built.

## Test with curl

Health:

```bash
curl http://localhost:3000/health
```

Handoff:

```bash
curl -X POST http://localhost:3000/v1/handoff \
  -H "Content-Type: application/json" \
  -H "x-api-key: $INBOUND_API_KEY" \
  -d '{
    "session_id": "sess_123",
    "source_platform": "botpress",
    "target_helpdesk": "freshdesk",
    "user": { "id": "u_1", "name": "Jane Doe", "email": "jane@example.com" },
    "escalation_reason": "user_requested",
    "messages": [
      { "role": "user", "content": "I was charged twice for my subscription.", "timestamp": "2026-06-01T10:00:00Z" },
      { "role": "bot", "content": "I checked your invoices but could not resolve the duplicate charge.", "timestamp": "2026-06-01T10:00:05Z" },
      { "role": "user", "content": "This is really frustrating, I need a refund today.", "timestamp": "2026-06-01T10:00:20Z" }
    ],
    "metadata": { "plan": "pro" }
  }'
```

Example response:

```json
{
  "delivery": {
    "system": "freshdesk",
    "external_id": "1042",
    "url": "https://yourcompany.freshdesk.com/a/tickets/1042"
  },
  "ticket_id": "1042",
  "brief": {
    "summary": "...",
    "sentiment": "frustrated",
    "sentiment_score": -0.7,
    "intent_category": "billing",
    "bot_attempted": ["invoice_search"],
    "suggested_action": "Issue a refund for the duplicate charge and confirm with the customer.",
    "urgency": "high"
  },
  "latency_ms": 620
}
```

> `delivery` is the neutral output result (works for any destination, not just
> ticket-based ones). `ticket_id` is a backward-compatible alias of
> `delivery.external_id` kept for existing callers.

## Project structure

```
app/
  routes/
    handoff.py     # POST /v1/handoff
    health.py      # GET /health
  enrichment/
    claude.py      # Claude API call + prompt logic
  outputs/
    freshdesk.py   # Freshdesk ticket + private note
  models/
    schemas.py     # Pydantic request/response models
  config.py        # Env-var configuration
  main.py          # FastAPI app entry point
```

## Out of scope (not built yet)

Auth/OAuth flows, multi-tenant billing, WhatsApp source, HubSpot/Slack/Jira
outputs, frontend dashboard, database persistence, rate limiting, retry logic.
