"""Centralized configuration loaded from environment variables.

Uses python-dotenv so a local .env is picked up automatically in development.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


# --- Enrichment provider selection -------------------------------------------
# Which LLM backend powers /v1/handoff enrichment: "groq" or "claude".
# Defaults to groq for the testing phase (Claude is paused, not removed).
ENRICHMENT_PROVIDER: str = os.getenv("ENRICHMENT_PROVIDER", "groq")

# --- Anthropic / Claude ------------------------------------------------------
ANTHROPIC_API_KEY: str | None = os.getenv("ANTHROPIC_API_KEY")

# Model is pinned per CONTEXT.md. Kept as a constant so it is trivial to bump.
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5")

# --- Groq --------------------------------------------------------------------
GROQ_API_KEY: str | None = os.getenv("GROQ_API_KEY")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- Freshdesk ---------------------------------------------------------------
FRESHDESK_API_KEY: str | None = os.getenv("FRESHDESK_API_KEY")
FRESHDESK_DOMAIN: str | None = os.getenv("FRESHDESK_DOMAIN")

# --- Slack -------------------------------------------------------------------
# Incoming Webhook URL the customer configures once; we POST a Block Kit message.
SLACK_WEBHOOK_URL: str | None = os.getenv("SLACK_WEBHOOK_URL")

# --- Inbound auth ------------------------------------------------------------
# Key callers must send in the x-api-key header to hit our API.
INBOUND_API_KEY: str | None = os.getenv("INBOUND_API_KEY")

# --- Server ------------------------------------------------------------------
PORT: int = int(os.getenv("PORT", "3000"))
