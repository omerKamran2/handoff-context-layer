"""Output destination registry — the per-request dependency-injection seam.

The route asks for an output by the request's target_helpdesk; the registry returns
the matching adapter or raises UnsupportedOutput if none is built yet. This mirrors
app.enrichment.provider, but the selection is per-request (driven by the payload)
rather than a single process-wide choice (driven by env).

To add a destination: implement HelpdeskOutput and register it in _BUILDERS below.
"""

from __future__ import annotations

from collections.abc import Callable

from app.models.schemas import TargetHelpdesk
from app.outputs.base import HelpdeskOutput


class UnsupportedOutput(Exception):
    """Raised when no adapter is registered for the requested target_helpdesk."""


def _build_freshdesk() -> HelpdeskOutput:
    from app.outputs.freshdesk import FreshdeskOutput

    return FreshdeskOutput()


def _build_slack() -> HelpdeskOutput:
    from app.outputs.slack import SlackOutput

    return SlackOutput()


def _build_hubspot() -> HelpdeskOutput:
    from app.outputs.hubspot import HubSpotOutput

    return HubSpotOutput()


# Map each supported target to a builder. Adapters are imported lazily inside the
# builders so a missing SDK/config for one destination never blocks the others.
# Unlisted targets (zendesk, slack, …) are accepted by the schema but raise
# UnsupportedOutput here until their adapter is added — no route change needed.
_BUILDERS: dict[TargetHelpdesk, Callable[[], HelpdeskOutput]] = {
    TargetHelpdesk.freshdesk: _build_freshdesk,
    TargetHelpdesk.slack: _build_slack,
    TargetHelpdesk.hubspot: _build_hubspot,
}

# Cache built adapters so we don't reconstruct on every request.
_cache: dict[TargetHelpdesk, HelpdeskOutput] = {}


def get_output(target: TargetHelpdesk) -> HelpdeskOutput:
    """Return the output adapter for the given target, building it once.

    Raises UnsupportedOutput if no adapter is registered for the target.
    """
    if target not in _BUILDERS:
        supported = ", ".join(sorted(t.value for t in _BUILDERS))
        raise UnsupportedOutput(
            f"target_helpdesk '{target.value}' is not yet supported. "
            f"Supported: {supported}."
        )
    if target not in _cache:
        _cache[target] = _BUILDERS[target]()
    return _cache[target]
