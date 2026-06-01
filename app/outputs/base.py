"""The output (helpdesk delivery) contract.

Any destination — Freshdesk, Zendesk, Slack, Jira, … — implements this interface
so the route depends on the abstraction, not a concrete vendor. The destination is
chosen per-request from the payload's target_helpdesk via app.outputs.registry.

This mirrors app.enrichment.base: a Protocol the route programs against, with
concrete adapters selected by a factory/registry.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models.schemas import Brief, DeliveryResult, HandoffRequest


@runtime_checkable
class HelpdeskOutput(Protocol):
    """A destination that delivers an enriched handoff somewhere a human will see it."""

    #: Output system id, e.g. "freshdesk" or "slack". Used in logs and the result.
    name: str

    async def deliver(self, req: HandoffRequest, brief: Brief) -> DeliveryResult:
        """Deliver the handoff + brief and return a neutral DeliveryResult.

        Implementations create a ticket / issue / message as appropriate and report
        back the system id, the external id it assigned, and a link if available.
        """
        ...
