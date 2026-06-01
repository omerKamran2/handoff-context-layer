# Project: Handoff Intelligence Layer
# Status Snapshot — Phase 2 in progress (output seam built, input seam pending)

> **Read this first.** This file is the source of truth for *where the product
> stands right now*, written to bring a fresh session (and the product-planner
> agent) up to speed. It reconciles the Phase 2 roadmap with what is actually in
> the codebase today. Where the two differ, the **code is authoritative** and is
> noted below.
>
> Companion docs: `CLAUDE.md` (engineering rules), `CODE_WALKTHROUGH.md`
> (newcomer's tour), `README.md` (run/test). Last updated: 2026-06-02.

---

## 1. What the product is

CRM-agnostic middleware between AI chatbots and human-agent tools. On escalation, a
bot POSTs a conversation to `POST /v1/handoff`; we enrich it with an LLM into a
structured **brief** and deliver it to a helpdesk. Goal: the agent has full context
before they say hello.

The north star is a **two-sided agnostic pipeline** — accept handoffs from any chat
platform (input streams) and deliver to any helpdesk/tool (output streams), with the
enrichment core unchanged in the middle.

---

## 2. Where we stand (TL;DR)

| Capability | State |
| --- | --- |
| Core route `POST /v1/handoff` (auth, enrich, deliver, timing) | ✅ Done |
| `GET /health` | ✅ Done |
| LLM enrichment behind a swappable provider seam | ✅ Done |
| **Active LLM: Groq** (`llama-3.3-70b-versatile`) | ✅ Active |
| Claude provider | ⏸️ Paused (code intact; account out of credits) |
| Output delivery behind a swappable adapter seam | ✅ Done (the seam) |
| **Freshdesk output adapter** | ✅ Done |
| All other output adapters (Slack, Zendesk, …) | ❌ Not built |
| **Input normalizer layer** (per-source payload mapping) | ❌ Not built |
| End-to-end tested via Botpress webchat + tunnel | ✅ Done |
| **Deployed to live server** | ❌ Not deployed — local only |
| **Landing page** | ❌ Not built |
| **Demo script / Loom video** | ❌ Not prepared |

**One-line status:** MVP works end-to-end on Groq + Freshdesk. The *output* side is
architecturally ready to fan out (add an adapter file + 1 line). The *input* side is
**not** yet agnostic — callers must currently send our exact JSON shape. Product is
**not yet deployed or pitch-ready**.

---

## 3. Architecture as actually built

Layered, dependencies point inward. Outer may import inner, never the reverse.

```
routes/      HTTP boundary — auth, orchestrate, map errors to status codes
   │
   ▼
enrichment/  LLM providers behind a Protocol (Groq active, Claude paused)
outputs/     Helpdesk adapters behind a Protocol (Freshdesk only, so far)
   │
   ▼
models/      Pydantic schemas — the shared contract
config.py    the only reader of os.environ
```

### Actual file tree (authoritative)
```
app/
  routes/
    handoff.py        POST /v1/handoff — orchestrator (auth → enrich → deliver)
    health.py         GET /health
  enrichment/
    base.py           EnrichmentProvider Protocol
    prompt.py         shared system prompt + transcript builder + JSON parsing
    groq.py           GroqProvider      ← active
    claude.py         ClaudeProvider    ← paused, intact
    provider.py       get_provider() factory (env-selected, singleton)
  outputs/
    base.py           HelpdeskOutput Protocol  (async deliver(req, brief) -> DeliveryResult)
    freshdesk.py      FreshdeskOutput          ← only adapter built
    registry.py       get_output(target) factory (per-request, _BUILDERS table)
  models/
    schemas.py        HandoffRequest, Brief, DeliveryResult, HandoffResponse, enums
  config.py           env-var config (only place that reads os.environ)
  main.py             FastAPI app entry point
.env.example  requirements.txt  README.md  CLAUDE.md  CODE_WALKTHROUGH.md
```

### The two pluggable seams (the core design)
Both follow one pattern: a `base.py` Protocol, symmetric adapters with **lazy
clients**, a factory that selects + caches, and the route depending only on the
factory. Full rules live in `CLAUDE.md`.

- **Enrichment seam — which LLM.** Selected **once per process** by the
  `ENRICHMENT_PROVIDER` env var. Add an LLM = implement the Protocol + register in
  `provider.py`.
- **Output seam — which helpdesk.** Selected **per request** from
  `payload.target_helpdesk` via `registry.py`. Unbuilt targets raise
  `UnsupportedOutput` → clean `422`. Add a helpdesk = new `outputs/<name>.py` + one
  line in `_BUILDERS`. **No route change.**

---

## 4. API contract (current)

### Inbound — `POST /v1/handoff`  (header `x-api-key: <INBOUND_API_KEY>`)
```json
{
  "session_id": "string",
  "source_platform": "botpress | rasa | dialogflow | voiceflow | whatsapp | instagram | telegram | custom | webhook",
  "target_helpdesk": "freshdesk | zendesk | hubspot | jira | intercom | slack | teams | linear | salesforce | webhook | email",
  "user": { "id": "string", "name": "string?", "email": "string?" },
  "escalation_reason": "user_requested | low_confidence | sentiment | keyword",
  "messages": [ { "role": "user | bot", "content": "string", "timestamp": "ISO8601" } ],
  "metadata": {}
}
```
> The enums above accept all the values in the fan-out diagram, **but accepting the
> enum value is not the same as supporting it.** `source_platform` only labels the
> origin — there is no per-source normalization yet, so a caller must already send
> *this* shape. `target_helpdesk` is gated by the registry; only `freshdesk` is
> deliverable today (others → 422).

### Outbound brief (the enrichment result)
```json
{
  "summary": "3-sentence plain-english description",
  "sentiment": "frustrated | neutral | positive",
  "sentiment_score": -1.0,
  "intent_category": "billing | technical | refund | general",
  "bot_attempted": ["faq_lookup", "invoice_search"],
  "suggested_action": "string",
  "urgency": "low | medium | high"
}
```

### Response
```json
{
  "delivery": { "system": "freshdesk", "external_id": "1042", "url": "https://.../a/tickets/1042" },
  "ticket_id": "1042",
  "brief": { ... },
  "latency_ms": 620
}
```
> `delivery` is a **neutral result shape** (works for any destination — ticket,
> message, issue). `ticket_id` is a computed alias kept so the existing Botpress
> integration keeps working; retire it once callers read `delivery.external_id`.

---

## 5. How the Phase 2 plan differs from reality (read before planning)

The previous version of this file described a Phase 2 "Normalizer Pattern" blueprint.
Much of the **output** half was implemented, but with different names, and the
**input** half was not started. Plan the next steps against *these* facts:

| Earlier Phase 2 plan | What actually exists | Implication |
| --- | --- | --- |
| `/normalizers/` layer + `CanonicalHandoff` schema | **Does not exist.** Single `HandoffRequest` schema + `source_platform` enum | Input-agnosticism is **unstarted**. Voiceflow/WhatsApp-Twilio shapes would 422 today. |
| `outputs/__init__.py` `route_output()` dict | `outputs/registry.py` `get_output()` + `outputs/base.py` Protocol | Same idea, cleaner. Output seam **done**. |
| `models/canonical.py` + `brief.py` + `config.py` split | One `models/schemas.py` | Fine; revisit only if it grows unwieldy. |
| `enrichment/engine.py`, `prompts.py`; Claude | `enrichment/provider.py`, `prompt.py`; **Groq active** | LLM is now swappable; Claude paused for billing. |
| Route returns `result_id` | Returns `delivery` + `ticket_id` alias | Response shape settled; see §4. |
| Output target read "from config" | Read **per-request** from payload | Simpler; per-customer config store still future work. |

---

## 6. What's NOT built yet / known gaps

- **Input normalizer layer (biggest gap).** No per-source mapping. Sources that
  don't send our schema (Voiceflow `transcript[]`, WhatsApp/Twilio form-encoded,
  Rasa custom payloads) are not handled. `metadata: dict` absorbs extras loosely.
- **All non-Freshdesk output adapters.** Slack, Zendesk, HubSpot, Jira, Teams,
  Linear, Salesforce, generic webhook, email — none built. The seam is ready for
  them.
- **Per-destination config.** Each real adapter needs its own knobs (Slack channel,
  Jira project key, SMTP creds). Today only Freshdesk config exists in `config.py`.
- **Per-customer config store.** Still env-vars only; no multi-tenant config.
- **Automated test suite.** Verification has been manual/in-process (mocked
  externals) so far — no committed `tests/`.
- **Claude billing.** Account out of credits; flip `ENRICHMENT_PROVIDER=claude`
  once topped up.
- **Deployment.** Not live anywhere. All testing via local + tunnel.
- **Landing page / demo assets.** No public presence. No Loom video.

Out of scope still (from MVP): auth/OAuth flows, multi-tenant billing, frontend
dashboard, database persistence, rate limiting, retry logic.

---

## 7. Roadmap — Reality-Checked Timelines

### Decision: Pitch Before or After Phase 2?

**We pitch BEFORE Phase 2 is fully complete.** The MVP works end-to-end. ICP
conversations now give us signal on which output adapters to prioritize — building
all 9 blind is waste. The milestone before outreach is: deployed, stable, demonstrable.

### Track A — Pitch-Ready (in parallel with Track B engineering)

**Target: Pitch-ready in 2 weeks from today (June 16, 2026)**

#### Week 1 (June 2–6) — Deploy + Stabilize

| Day | Task | Owner |
|---|---|---|
| Mon | Error handling audit: bad payloads, LLM timeout, Freshdesk down — clean error responses, no crashes | Eng |
| Tue | Deploy to AWS EC2 free tier (t2.micro, systemd, nginx, certbot). See §10 for full guide. | Eng |
| Wed | Smoke test on live server: health check, full handoff curl, Botpress pointing at real URL | Eng |
| Thu | Update Botpress Execute Code card from Cloudflare tunnel URL → live EC2 URL. Full end-to-end retest. | Eng |
| Fri | Buffer day — fix anything that broke during deployment | Eng |

#### Week 2 (June 9–13) — Presence + Outreach

| Day | Task | Owner |
|---|---|---|
| Mon | Build one-page landing page: problem statement, 3-line solution, "book a demo" CTA | Product |
| Tue | Record 3-minute Loom demo: Botpress chat → escalation → Freshdesk ticket with AI brief | Product |
| Wed | Write outreach messages for 10 ICP targets (see §8 for targeting criteria) | Product |
| Thu | Start sending outreach — LinkedIn DMs, Botpress Discord, Support Driven community | Product |
| Fri | Goal: 3–5 discovery calls booked for the following week | Product |

#### Week 3 (June 16–20) — ICP Conversations

| Task | Goal |
|---|---|
| Run 3–5 discovery + demo calls | Show the live Freshdesk ticket with AI brief |
| Exit each call knowing: | 1. Does this solve a real problem for them? |
| | 2. What helpdesk/tool do they actually use? |
| | 3. What chatbot platform are they on? |
| | 4. Would they pay for this? What would make them? |
| | 5. What's missing from the current demo? |

**Outcome:** We now know which 2–3 output adapters to build first (likely Slack +
Zendesk or Jira based on ICP research) and whether the input normalizer is blocking
any real prospect. This drives the Phase 2 engineering priority.

---

### Track B — Phase 2 Engineering (parallel with Track A)

**Target: Full Phase 2 done by July 4, 2026 (5 weeks from today)**

The output seam is already built. Adding adapters is mechanical — Protocol is
defined, registry pattern is proven. Each adapter is a self-contained file + one
line in the registry. Input normalizer is more design work but scoped.

#### Sprint 1 — Weeks 1–2 (June 2–13): Output Fan-Out

| Task | Effort | Priority |
|---|---|---|
| Build `outputs/slack.py` (Incoming Webhook, Block Kit message) | 0.5 day | P0 — simplest adapter, proves the seam fans out |
| Build `outputs/webhook.py` (generic POST to any URL) | 0.5 day | P0 — catch-all for any unsupported target |
| Wire Slack + webhook config into `config.py` + `.env.example` | 0.5 day | P0 |
| Test: same payload, change `target_helpdesk` → Freshdesk, Slack, webhook all work | 0.5 day | P0 |
| Build `outputs/zendesk.py` (Tickets API + internal comment) | 1 day | P1 |
| Build `outputs/jira.py` (Issues API + description) | 1 day | P1 |
| Build `outputs/hubspot.py` (Conversations API + thread note) | 1 day | P1 |
| Build `outputs/teams.py` (Incoming Webhook + Adaptive Card) | 0.5 day | P2 |
| Build `outputs/email.py` (SMTP with HTML brief) | 0.5 day | P2 |

**Sprint 1 exit criteria:** 8 output adapters working. Any helpdesk reachable by
changing one field in the payload. Route code unchanged.

#### Sprint 2 — Weeks 3–4 (June 16–27): Input Normalizer Layer

| Task | Effort | Priority |
|---|---|---|
| Define normalizer interface: `normalize(raw_payload, source) → HandoffRequest` | 0.5 day | P0 |
| Build `normalizers/generic.py` — flexible schema (accepts `conversation[]`, `text`, `assistant` role, missing fields) | 1 day | P0 — unlocks every custom bot |
| Refactor `normalizers/botpress.py` — extract Botpress-specific mapping (currently pass-through) | 0.5 day | P0 |
| Build `normalizers/__init__.py` — source detection router + fallback to generic | 0.5 day | P0 |
| Wire normalizer into `routes/handoff.py` before Pydantic validation | 0.5 day | P0 |
| Test: existing Botpress curl still works. New generic-shaped curl also works. | 0.5 day | P0 |
| Build `normalizers/voiceflow.py` — map `transcript[].payload.message` → messages | 0.5 day | P1 |
| Build `normalizers/rasa.py` — map Rasa custom action payload | 0.5 day | P1 |
| Build `normalizers/whatsapp_twilio.py` — parse form-encoded Twilio body | 1 day | P1 |

**Sprint 2 exit criteria:** Any chatbot can call `/v1/handoff` with its own native
payload shape. Normalizer maps it to `HandoffRequest`. Enrichment and delivery
unchanged.

#### Sprint 3 — Week 5 (June 30–July 4): Hardening

| Task | Effort | Priority |
|---|---|---|
| Automated test suite: unit tests for each normalizer + each adapter (mocked externals) | 2 days | P0 |
| Integration test: curl-based end-to-end for each source × output combination | 1 day | P0 |
| Update README with payload examples for every source + output | 0.5 day | P0 |
| Update `.env.example` with all config keys | 0.5 day | P0 |
| Create `/docs/` folder with drop-in snippets: `botpress_snippet.js`, `rasa_action.py`, `voiceflow_api_block.json` | 1 day | P1 |

---

### Combined Timeline View

```
June 2026
──────────────────────────────────────────────────────────────────
Week 1       Week 2       Week 3       Week 4       Week 5
Jun 2-6      Jun 9-13     Jun 16-20    Jun 23-27    Jun 30-Jul 4
──────────────────────────────────────────────────────────────────

TRACK A (pitch):
[deploy+stab] [presence]   [ICP calls]
    ██████       ██████       ██████
                               │
                               └──→ ICP feedback drives priority
                                    for remaining adapters

TRACK B (engineering):
[Sprint 1: output adapters ███████████████]
                           [Sprint 2: input normalizers ██████████████]
                                                        [Sprint 3: tests]
                                                          ████████████

MILESTONES:
  Jun 6  ── Server live on AWS, Botpress pointing at real URL
  Jun 13 ── Landing page live, Loom recorded, outreach started
  Jun 13 ── Slack + webhook + 3 more output adapters working
  Jun 20 ── First 3-5 ICP conversations completed
  Jun 27 ── Input normalizer layer done, any bot can call us
  Jul 4  ── Phase 2 complete, test suite committed, docs updated
──────────────────────────────────────────────────────────────────
```

---

### Key Decision Points

| Date | Decision | Input needed |
|---|---|---|
| June 6 | **LLM provider for pitch demos** — stay on Groq or restore Claude? Groq is free; Claude gives better briefs but costs money. | Test brief quality side-by-side on 5 sample conversations. If Groq briefs are good enough for demos, stay. If not, load $5 on Claude. |
| June 20 | **Which adapters to prioritize after ICP calls?** If every prospect uses Jira, deprioritize Teams. If nobody uses Zendesk, skip it. | Tally helpdesk usage from ICP calls. Build the top 2 first. |
| June 20 | **Is the input normalizer blocking anyone?** If every prospect uses Botpress or sends our JSON shape, deprioritize normalizers. If someone uses Voiceflow and can't connect, escalate it. | Ask in ICP calls: "What chatbot platform do you use?" |
| July 4 | **Phase 2 complete — what's Phase 3?** Options: per-customer config store, multi-tenant, marketplace listings, pricing page. Depends entirely on ICP feedback. | Review ICP call notes + first usage patterns. |

---

## 8. ICP Targeting for Outreach

Primary targets — how to find them:

| Signal | Where to look | Strength |
|---|---|---|
| Botpress/Rasa/Voiceflow in job listings | LinkedIn job search | High |
| Uses Freshdesk or HubSpot Service Hub (not Zendesk/Intercom native) | Company tech stack databases (BuiltWith, Wappalyzer) | High |
| WhatsApp Business API user in e-commerce/fintech | Twilio/360dialog partner directories | High |
| "Chatbot" + "customer support" in open roles | LinkedIn | Medium |
| Active in Botpress Discord asking about HITL | Botpress community | High — they have the problem right now |
| Series A–C funded, 50–500 employees, dedicated support team | Crunchbase + LinkedIn | Medium |

Outreach message frame:
> "I noticed you're using [Botpress/custom bot] for support. We built a
> layer that generates an AI brief for your agents at the moment of
> escalation — summary, sentiment, suggested action — delivered to
> [Freshdesk/Slack] before they say hello. Working demo live.
> Worth a 15-minute call?"

---

## 9. Definition of Done — Phase 2 (reality-checked)

- [x] Output delivery behind a Protocol + registry (per-request selection)
- [x] Freshdesk refactored into an adapter class; existing behavior preserved
- [x] Neutral `DeliveryResult` shape; `ticket_id` backward-compat alias
- [x] Enrichment behind a swappable provider seam (Groq active, Claude intact)
- [x] Enums expanded to the full input/output fan-out set
- [ ] **Deploy to AWS EC2 — live URL, systemd, nginx, SSL** (Track A, Week 1)
- [ ] **Landing page + Loom demo** (Track A, Week 2)
- [ ] **3–5 ICP conversations completed** (Track A, Week 3)
- [ ] Slack + generic-webhook output adapters (Sprint 1)
- [ ] Zendesk, HubSpot, Jira, Teams, Email output adapters (Sprint 1)
- [ ] Input normalizer layer: generic + botpress + voiceflow + rasa + whatsapp (Sprint 2)
- [ ] Per-destination config wired into `config.py` + `.env.example`
- [ ] Automated test suite committed (Sprint 3)
- [ ] README + /docs updated with payload examples + drop-in snippets

---

## 10. Deployment Guide — AWS EC2 Free Tier

### Step 1 — Launch EC2 Instance
- AWS Console → EC2 → Launch Instance
- AMI: Amazon Linux 2023
- Instance type: t2.micro (free tier eligible)
- Create key pair — download .pem file
- Security group: open ports 22 (SSH), 80 (HTTP), 443 (HTTPS)

### Step 2 — SSH and Install
```bash
ssh -i your-key.pem ec2-user@your-ec2-public-ip

sudo dnf install python3-pip nginx -y
git clone https://github.com/your-repo/handoff-intelligence.git
cd handoff-intelligence
pip3 install -r requirements.txt
```

### Step 3 — Environment Variables
```bash
nano .env
# Paste: ENRICHMENT_PROVIDER, GROQ_API_KEY, FRESHDESK_*, INBOUND_API_KEY, PORT
```

### Step 4 — systemd Service (auto-restart)
```bash
sudo nano /etc/systemd/system/handoff.service
```
```ini
[Unit]
Description=Handoff Intelligence Layer
After=network.target

[Service]
User=ec2-user
WorkingDirectory=/home/ec2-user/handoff-intelligence
EnvironmentFile=/home/ec2-user/handoff-intelligence/.env
ExecStart=/usr/local/bin/gunicorn app.main:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:3000
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable handoff
sudo systemctl start handoff
```

### Step 5 — nginx Reverse Proxy
```bash
sudo nano /etc/nginx/conf.d/handoff.conf
```
```nginx
server {
    listen 80;
    server_name your-domain.com;
    location / {
        proxy_pass http://localhost:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```
```bash
sudo systemctl restart nginx
```

### Step 6 — SSL (if domain available)
```bash
sudo dnf install certbot python3-certbot-nginx -y
sudo certbot --nginx -d your-domain.com
```

### Step 7 — Smoke Test
```bash
curl https://your-domain.com/health
curl -X POST https://your-domain.com/v1/handoff \
  -H "Content-Type: application/json" \
  -H "x-api-key: your_key" \
  -d '{ "session_id":"deploy-test", "source_platform":"botpress",
        "target_helpdesk":"freshdesk",
        "user":{"id":"u1","email":"test@example.com"},
        "escalation_reason":"user_requested",
        "messages":[{"role":"user","content":"Test deploy","timestamp":"2026-06-02T10:00:00Z"}],
        "metadata":{} }'
```

---