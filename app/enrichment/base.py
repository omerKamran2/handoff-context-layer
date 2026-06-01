"""The enrichment provider contract.

Any LLM backend (Claude, Groq, …) implements this interface so the rest of the
app depends on the abstraction, not a concrete vendor. The active provider is
chosen at startup via app.enrichment.provider.get_provider().
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models.schemas import Brief, HandoffRequest


@runtime_checkable
class EnrichmentProvider(Protocol):
    """A backend that turns a handoff conversation into a structured Brief."""

    #: Human-readable provider id, e.g. "claude" or "groq". Used in logs.
    name: str

    async def enrich(self, req: HandoffRequest) -> Brief:
        """Produce a validated Brief from the conversation transcript."""
        ...
