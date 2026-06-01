"""Enrichment provider factory — the dependency-injection seam.

The active provider is selected by the ENRICHMENT_PROVIDER env var (see config).
Add a new backend by implementing EnrichmentProvider and registering it here.
"""

from __future__ import annotations

from app import config
from app.enrichment.base import EnrichmentProvider


def build_provider(name: str | None = None) -> EnrichmentProvider:
    """Construct the enrichment provider for the given name (defaults to config)."""
    name = (name or config.ENRICHMENT_PROVIDER).lower()

    if name == "groq":
        # Imported lazily so a missing SDK/key for an unused provider never blocks
        # startup of the one we actually selected.
        from app.enrichment.groq import GroqProvider

        return GroqProvider()

    if name == "claude":
        from app.enrichment.claude import ClaudeProvider

        return ClaudeProvider()

    raise ValueError(
        f"Unknown ENRICHMENT_PROVIDER '{name}'. Supported: 'groq', 'claude'."
    )


# Process-wide singleton so we don't rebuild the SDK client on every request.
_provider: EnrichmentProvider | None = None


def get_provider() -> EnrichmentProvider:
    """Return the active enrichment provider (built once, then cached)."""
    global _provider
    if _provider is None:
        _provider = build_provider()
    return _provider
