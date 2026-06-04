# CLAUDE.md — Engineering Guide for the Handoff Intelligence Layer

Instructions for any future work on this codebase. Read this before making changes.
The product spec lives in `CONTEXT.md`; this file is about *how* we build, not *what*.

## What this service is

CRM-agnostic middleware that sits between AI chatbots and human-agent tools. On
escalation, Botpress POSTs a conversation to `/v1/handoff`; we enrich it with an
LLM into a structured brief and deliver it to a helpdesk (Freshdesk for MVP).

Single entry point: `POST /v1/handoff`. Plus `GET /health`.

## Architecture: respect the layers

Dependencies point inward. An outer layer may import an inner one; never the reverse.

```
routes/      HTTP boundary — validate, auth, orchestrate, map errors to status codes
   │            (no vendor SDKs, no business rules beyond orchestration)
   ▼
enrichment/  LLM providers behind a Protocol (Claude, Groq) — the "intelligence"
outputs/     Helpdesk delivery adapters behind a Protocol (Freshdesk, …) — "delivery"
   │
   ▼
models/      Pydantic schemas — the shared contract, depends on nothing internal
config.py    Env-var loading — imported by anyone, imports nothing internal
```

Rules:
- **Routes orchestrate; they don't implement.** A route calls a provider and an
  output adapter, times the work, and maps exceptions to HTTP. Business/vendor
  logic does not live in `routes/`.
- **`models/schemas.py` is the contract.** It imports nothing from `app/` except
  stdlib/pydantic. Everything else may import it.
- **`config.py` is the only place that reads `os.environ`.** Never call
  `os.getenv` elsewhere — add a typed constant to `config.py` and import it.
- **No cross-imports between siblings** (`enrichment/` ↔ `outputs/`). They don't
  know about each other; the route wires them together.

## The pluggable-adapter pattern (dependency injection)

This codebase fans in from many input streams and out to many destinations. Both
the LLM backend and the output destination are **pluggable behind a Protocol**, so
the route programs against an abstraction and never names a vendor. This is THE
reference pattern — follow it for every new provider or destination.

Shape of the pattern (both seams share it):
- a `base.py` defining a `Protocol` (the contract: a `name` + one async method),
- concrete adapters, each a small symmetric class with a **lazy client**,
- a factory/registry that selects the adapter and caches it,
- callers depend only on the factory function — never import a concrete adapter.

### Enrichment seam (which LLM) — selected by env, one per process
- `enrichment/base.py` — `EnrichmentProvider` Protocol (`name`, `async enrich(req) -> Brief`).
- `enrichment/claude.py`, `enrichment/groq.py` — concrete providers; each a class
  with a `name`, a lazy `_get_client()`, and `enrich()`.
- `enrichment/prompt.py` — shared prompt + transcript builder + JSON parsing.
- `enrichment/provider.py` — `get_provider()` factory; reads `ENRICHMENT_PROVIDER`
  from config and caches a process-wide singleton.

**Add an LLM:** implement the Protocol, reuse `prompt.py`, register it in
`build_provider()`, add keys to `config.py` + `.env.example`.

### Output seam (which helpdesk) — selected per-request from the payload
- `outputs/base.py` — `HelpdeskOutput` Protocol (`name`, `async deliver(req, brief)
  -> DeliveryResult`).
- `outputs/freshdesk.py` — concrete adapter (`FreshdeskOutput`); module-level
  helpers + a class with `name` and `deliver()`.
- `outputs/registry.py` — `get_output(target_helpdesk)` factory; maps the request's
  `TargetHelpdesk` to an adapter via the `_BUILDERS` table, caches built adapters,
  and raises `UnsupportedOutput` for targets without an adapter yet.
- `outputs/endpoints.py` — **the single source of truth for external API URLs.**
  One class per provider (`HubSpot`, `Freshdesk`, …). Static URLs are full
  constants; config-derived URLs are split into a path base + relative templates
  the adapter fills with `.format(...)`. Adapters must **not** hardcode URLs inline.
  Exception: a per-customer secret endpoint (e.g. Slack's `SLACK_WEBHOOK_URL`) lives
  in `config.py`, not here.

**Add a helpdesk:** implement `HelpdeskOutput` in a new `outputs/<name>.py`, return
a `DeliveryResult`, and add one line to `_BUILDERS` in `registry.py`. Put its API
URLs in `outputs/endpoints.py` (not inline). **No route change.** Add the value to
the `TargetHelpdesk` enum if it isn't there, plus any keys to `config.py` +
`.env.example`.

> **Key difference between the two seams:** enrichment is one global choice (env
> var, singleton); output is chosen **per request** from `payload.target_helpdesk`,
> so the registry maps-and-caches rather than holding a single instance.

> **Outputs are not uniform.** Freshdesk/Zendesk create tickets, Slack/Teams post
> messages, Jira/Linear create issues. They don't share a return shape, so
> `deliver()` returns a neutral `DeliveryResult` (`system`, `external_id`, `url`) —
> never leak a vendor-specific shape up to the route. `HandoffResponse` also exposes
> a computed `ticket_id` mirroring `delivery.external_id` for backward compatibility
> with early callers; keep that alias until those callers migrate.

## Conventions (match the existing code)

- **Type hints everywhere.** `from __future__ import annotations` at the top of
  every module. Use `X | None`, `list[...]`, `dict[...]` (3.11+ syntax).
- **Async all the way down.** Every external call (LLM, httpx) is `await`ed. Never
  block the event loop with sync I/O in a request path.
- **Lazy external clients.** Construct SDK clients on first use behind a guard that
  raises a clear `RuntimeError` if the key is missing — never crash at import/startup.
  (See `_get_client()` in the providers, `_auth()`/`_base_url()` in freshdesk.)
- **Module-private helpers are underscore-prefixed** (`_build_url`, `_format_note`)
  and grouped above the public function that uses them.
- **Docstrings:** one-line module docstring stating the file's job; short docstrings
  on public functions. Comments explain *why* (e.g. a magic API constant), not *what*.
- **Naming:** `snake_case` functions/vars, `PascalCase` classes, `UPPER_SNAKE` for
  module constants and config values.
- **Keep functions small and single-purpose.** If a function both builds a payload
  and makes two HTTP calls and formats output, split it.

## Error handling

- **Validation is Pydantic's job.** Let bad payloads raise `422` automatically via
  the request model. Don't hand-roll field checks in the route.
- **External failures become `502` at the route boundary**, with the cause in
  `detail` and a `logger.exception(...)` line. Adapters/providers raise natural
  exceptions; the *route* is the only place that maps them to HTTP status codes.
- **Fail loud on misconfiguration:** missing env keys raise `RuntimeError` with the
  variable name, surfaced as a 502 — never a silent empty-string call.

## Configuration & secrets

- All config flows through `config.py`. New setting → typed constant there + a
  documented line in `.env.example` (blank placeholder, **never a real value**).
- `.env` is gitignored and holds real keys. `.env.example` is the committed template.
- Never log secrets or put them in error responses.

## Scope discipline

This is an MVP. `CONTEXT.md` has an explicit "What NOT to build yet" list (no DB,
no rate limiting, no other helpdesks, no auth flows). Honor it. If a change needs
something on that list, flag it and ask before expanding scope.

## Before you finish a change

1. It compiles and the app imports: `python -m py_compile` the touched files, then
   `from app.main import app`.
2. New external behavior is reachable through the layers (route → provider/adapter),
   not bolted onto the route directly.
3. No new `os.getenv` outside `config.py`; no new cross-layer imports.
4. No dead code left behind — if you replace a function, remove the old one.
5. `.env.example` updated if you added config.

## Known cleanup / tech debt

_None outstanding._ The earlier testing scaffolds (`ECHO_ONLY` switch,
`create_ticket_from_transcript()`) have been removed, and `/v1/handoff` returns a
typed `HandoffResponse` (validated + shown in OpenAPI `/docs`). Add new debt here
as it arises rather than letting it live silently in the code.
