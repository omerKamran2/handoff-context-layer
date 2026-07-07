# HubSpot Output Adapter — Implementation Context

## What this is
Adding HubSpot Service Hub as an output target for the Handoff Intelligence Layer.
When `target_helpdesk: "hubspot"` is sent in the payload, the brief gets delivered
as a HubSpot ticket + associated note instead of a Freshdesk ticket.

## Why HubSpot matters for our ICP
HubSpot Service Hub is heavily used by mid-market companies — exactly our ICP.
Many of these companies run external chatbots (Botpress, Rasa, custom) alongside
HubSpot because HubSpot's native Breeze AI agent only works within HubSpot's own
chatbot ecosystem. If they use an external bot, Breeze doesn't help with handoff
context — that's our gap.

### Competitive landscape on HubSpot Marketplace
- HubSpot Breeze Customer Agent: native AI bot, only works with HubSpot's own
  chatflows. Does NOT connect to external bots. Not competition for us.
- Expertise AI Chatbot: a chatbot platform that integrates with HubSpot. It
  replaces the bot, not middleware. Not the same product category.
- Customer Handoff marketplace agent: HubSpot-to-HubSpot native only.
- NOBODY on the HubSpot marketplace solves: "I have an external chatbot and
  I want AI-enriched context delivered to HubSpot when escalation happens."

That gap is exactly what we fill. This also means a HubSpot Marketplace listing
would have very low competition in our specific category.

---

## Architecture — How It Fits

The output seam is already built. Adding HubSpot follows the exact same pattern
as the existing Freshdesk adapter:

```
outputs/
  base.py           ← Protocol (HelpdeskOutput) — do NOT touch
  freshdesk.py      ← reference implementation — do NOT touch
  hubspot.py        ← NEW — copy the freshdesk.py pattern
  registry.py       ← add one line to _BUILDERS
```

The route, enrichment, normalizer — nothing else changes.

---

## HubSpot API — What We Call

Authentication: Bearer token from a HubSpot Private App.
Base URL: https://api.hubapi.com

### Call 1 — Create a ticket
```
POST /crm/v3/objects/tickets

Headers:
  Authorization: Bearer {HUBSPOT_ACCESS_TOKEN}
  Content-Type: application/json

Body:
{
  "properties": {
    "subject": "{first sentence of brief.summary}",
    "content": "{full conversation transcript as HTML}",
    "hs_pipeline_stage": "1",
    "hs_ticket_priority": "{mapped from brief.urgency: high→HIGH, medium→MEDIUM, low→LOW}",
    "source_type": "CHAT"
  }
}

Response: { "id": "12345", "properties": { ... } }
```

### Call 2 — Create a note with the AI brief, associated to the ticket
```
POST /crm/v3/objects/notes

Headers:
  Authorization: Bearer {HUBSPOT_ACCESS_TOKEN}
  Content-Type: application/json

Body:
{
  "properties": {
    "hs_timestamp": "{current ISO timestamp}",
    "hs_note_body": "{formatted HTML brief — summary, sentiment, intent, bot_attempted, suggested_action, urgency}"
  },
  "associations": [
    {
      "to": { "id": "{ticket_id from Call 1}" },
      "types": [
        {
          "associationCategory": "HUBSPOT_DEFINED",
          "associationTypeId": 228
        }
      ]
    }
  ]
}
```

associationTypeId 228 = note-to-ticket association (HubSpot defined).

### Call 3 (optional) — Find or create contact by email, associate to ticket
```
POST /crm/v3/objects/contacts/search
Body: { "filterGroups": [{ "filters": [{ "propertyName": "email", "operator": "EQ", "value": "{user.email}" }] }] }

If found: associate contact to ticket using associationTypeId 16
If not found: create contact via POST /crm/v3/objects/contacts, then associate
```

---

## HubSpot Private App Setup (for the developer)

1. Go to HubSpot → Settings → Integrations → Private Apps → Create
2. Name: "Handoff Intelligence Layer"
3. Scopes required:
   - tickets (read/write)
   - crm.objects.contacts.read
   - crm.objects.contacts.write
   - crm.objects.custom.read  (for notes)
   - crm.objects.custom.write (for notes)
4. Create → copy the Access Token

---

## Config needed

Add to config.py:
```python
HUBSPOT_ACCESS_TOKEN: str | None = os.getenv("HUBSPOT_ACCESS_TOKEN")
```

Add to .env.example:
```
HUBSPOT_ACCESS_TOKEN=        # HubSpot Private App access token
```

Add to .env on the server:
```
HUBSPOT_ACCESS_TOKEN=pat-na1-xxxxxxxx
```

---

## Implementation Instructions for Claude Code

Read CONTEXT.md. We're adding a HubSpot output adapter following the exact same
pattern as the existing Freshdesk adapter.

The existing output seam:
- Protocol: outputs/base.py (HelpdeskOutput)
- Registry: outputs/registry.py (_BUILDERS table)
- Reference: outputs/freshdesk.py (copy this pattern exactly)

Build outputs/hubspot.py that:

1. Creates a ticket via POST https://api.hubapi.com/crm/v3/objects/tickets
   Properties:
   - subject: brief.summary (first sentence only, truncate at 100 chars)
   - content: full conversation transcript formatted as HTML
   - hs_pipeline_stage: "1" (default open stage)
   - hs_ticket_priority: mapped from brief.urgency
     (high → HIGH, medium → MEDIUM, low → LOW)
   - source_type: "CHAT"

2. Creates a note via POST https://api.hubapi.com/crm/v3/objects/notes
   associated to the ticket:
   Properties:
   - hs_timestamp: current ISO timestamp
   - hs_note_body: formatted HTML brief containing:
     - Summary
     - Sentiment + score
     - Intent category
     - What the bot attempted
     - Suggested action for the agent
     - Urgency level
   Associations:
   - to.id: ticket_id from step 1
   - associationCategory: HUBSPOT_DEFINED
   - associationTypeId: 228

3. Optionally finds or creates a HubSpot contact by user.email if provided,
   then associates the contact with the ticket (associationTypeId: 16).
   If no email provided, skip this step — don't fail.

Requirements:
- Auth: Bearer token from config.HUBSPOT_ACCESS_TOKEN
- HTTP client: httpx.AsyncClient (same as Freshdesk adapter)
- Lazy client pattern: same as Freshdesk (init on first use, not at import)
- Error handling: same pattern as Freshdesk (raise on non-2xx, catch in route)

Return a DeliveryResult with:
- system: "hubspot"
- external_id: str(ticket_id)
- url: "" (empty string for now — portal-specific URL requires extra API call)

Register in outputs/registry.py:
- Add "hubspot": lambda: HubSpotOutput() to _BUILDERS table

Files to touch:
- NEW: outputs/hubspot.py
- EDIT: outputs/registry.py (one line in _BUILDERS)
- EDIT: config.py (one line for HUBSPOT_ACCESS_TOKEN)
- EDIT: .env.example (add HUBSPOT_ACCESS_TOKEN)

Do NOT touch:
- routes/handoff.py
- enrichment/ (anything)
- outputs/freshdesk.py
- outputs/base.py
- models/schemas.py

---

## Known Gotcha — HubSpot Help Desk View

Tickets created via API appear in the standard Tickets view but may NOT
appear in the newer Help Desk view unless a conversation thread is attached.
This is a known HubSpot quirk. For MVP this is acceptable — agents can see
tickets and notes in the CRM timeline. If ICP feedback says Help Desk view
is required, we'll add conversation thread creation as a follow-up.

---

## Testing

### Smoke test after implementation
```bash
curl -X POST https://handoffcontextlayer.duckdns.org/v1/handoff \
  -H "Content-Type: application/json" \
  -H "x-api-key: $INBOUND_API_KEY" \
  -d '{
    "session_id": "hubspot-test-001",
    "source_platform": "botpress",
    "target_helpdesk": "hubspot",
    "user": {
      "id": "u1",
      "name": "Sarah Al-Rashid",
      "email": "sarah@example.com"
    },
    "escalation_reason": "user_requested",
    "messages": [
      { "role": "user", "content": "I was charged twice for my subscription this month", "timestamp": "2026-06-02T10:00:00Z" },
      { "role": "bot", "content": "I can help with billing. Can you share your invoice number?", "timestamp": "2026-06-02T10:00:05Z" },
      { "role": "user", "content": "Invoice #4421. I need a refund today.", "timestamp": "2026-06-02T10:00:20Z" },
      { "role": "user", "content": "I want to talk to a human please", "timestamp": "2026-06-02T10:00:35Z" }
    ],
    "metadata": { "channel": "webchat" }
  }'
```

### Verify in HubSpot
1. Go to HubSpot → Service → Tickets
2. Find the new ticket — subject should be first sentence of AI summary
3. Click into the ticket → check the Timeline
4. A note should appear with the full AI brief: summary, sentiment, intent,
   suggested action, urgency
5. If email was provided, a contact should be associated with the ticket

### Verify the response
```json
{
  "delivery": {
    "system": "hubspot",
    "external_id": "12345",
    "url": ""
  },
  "ticket_id": "12345",
  "brief": {
    "summary": "...",
    "sentiment": "frustrated",
    "sentiment_score": -0.7,
    "intent_category": "billing",
    "bot_attempted": ["billing_faq"],
    "suggested_action": "...",
    "urgency": "high"
  },
  "latency_ms": 890
}
```

### Test that Freshdesk still works (regression check)
```bash
curl -X POST https://handoffcontextlayer.duckdns.org/v1/handoff \
  -H "Content-Type: application/json" \
  -H "x-api-key: $INBOUND_API_KEY" \
  -d '{
    "session_id": "regression-test-001",
    "source_platform": "botpress",
    "target_helpdesk": "freshdesk",
    "user": { "id": "u1", "email": "test@example.com" },
    "escalation_reason": "user_requested",
    "messages": [
      { "role": "user", "content": "Testing Freshdesk still works", "timestamp": "2026-06-02T10:00:00Z" }
    ],
    "metadata": {}
  }'
```
This MUST still return a Freshdesk ticket. If it doesn't, the refactor broke something.