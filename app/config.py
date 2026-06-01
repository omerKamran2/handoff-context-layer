"""Centralized configuration loaded from environment variables.

Uses python-dotenv so a local .env is picked up automatically in development.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


# --- Anthropic / Claude ------------------------------------------------------
ANTHROPIC_API_KEY: str | None = os.getenv("ANTHROPIC_API_KEY")

# Model is pinned per CONTEXT.md. Kept as a constant so it is trivial to bump.
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5")

# --- Freshdesk ---------------------------------------------------------------
FRESHDESK_API_KEY: str | None = os.getenv("FRESHDESK_API_KEY")
FRESHDESK_DOMAIN: str | None = os.getenv("FRESHDESK_DOMAIN")

# --- Inbound auth ------------------------------------------------------------
# Key callers must send in the x-api-key header to hit our API.
INBOUND_API_KEY: str | None = os.getenv("INBOUND_API_KEY")

# --- Server ------------------------------------------------------------------
PORT: int = int(os.getenv("PORT", "3000"))
