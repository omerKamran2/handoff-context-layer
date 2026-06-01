"""POST /v1/handoff — intercept a chatbot handoff, enrich it, deliver to Freshdesk."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Header, HTTPException, status

from app import config
from app.enrichment.provider import get_provider
from app.models.schemas import HandoffRequest, HandoffResponse, TargetHelpdesk
from app.outputs import freshdesk

router = APIRouter(prefix="/v1", tags=["handoff"])

logger = logging.getLogger("handoff")


def _require_api_key(x_api_key: str | None) -> None:
    """Simple shared-secret gate. Callers send the key in the x-api-key header."""
    # If no key is configured, the gate is open (useful for local dev).
    if config.INBOUND_API_KEY is None:
        return
    if x_api_key != config.INBOUND_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing x-api-key header",
        )


@router.post("/handoff", response_model=HandoffResponse)
async def handoff(
    payload: HandoffRequest,
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
) -> HandoffResponse:
    _require_api_key(x_api_key)

    # MVP supports Freshdesk only. Other targets are accepted by the schema but
    # explicitly out of scope until their output adapters exist.
    if payload.target_helpdesk != TargetHelpdesk.freshdesk:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"target_helpdesk '{payload.target_helpdesk.value}' is not yet "
                "supported. MVP supports 'freshdesk' only."
            ),
        )

    start = time.perf_counter()

    # 1. Enrich the conversation via the injected provider (groq by default).
    provider = get_provider()
    try:
        brief = await provider.enrich(payload)
    except Exception as exc:  # noqa: BLE001 - surface a clean 502 to the caller
        logger.exception("[handoff] enrichment failed (provider=%s)", provider.name)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Enrichment failed ({provider.name}): {exc}",
        ) from exc

    # 2. Create the ticket and attach the brief as a private internal note.
    try:
        ticket_id = await freshdesk.create_ticket_with_brief(payload, brief)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[handoff] Freshdesk delivery failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Freshdesk delivery failed: {exc}",
        ) from exc

    latency_ms = int((time.perf_counter() - start) * 1000)

    return HandoffResponse(ticket_id=ticket_id, brief=brief, latency_ms=latency_ms)
