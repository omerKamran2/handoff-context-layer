"""POST /v1/handoff — intercept a chatbot handoff, enrich it, deliver to a helpdesk."""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, Header, HTTPException, status

from app import config
from app.enrichment.provider import get_provider
from app.models.schemas import HandoffRequest, HandoffResponse
from app.outputs.registry import UnsupportedOutput, get_output

router = APIRouter(prefix="/v1", tags=["handoff"])

logger = logging.getLogger("handoff")


def _safe_detail(message: str, exc: Exception) -> str:
    """Build an error detail for the caller.

    In production we return a generic message (DEBUG_ERRORS=false) so internal/SDK
    error text never leaks to third-party callers. The full exception is always
    logged server-side regardless.
    """
    if config.DEBUG_ERRORS:
        return f"{message}: {exc}"
    return message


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

    # Resolve the output destination from the payload. Targets without an adapter
    # yet are accepted by the schema but rejected here with a clear 422.
    try:
        output = get_output(payload.target_helpdesk)
    except UnsupportedOutput as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    start = time.perf_counter()

    # 1. Enrich the conversation via the injected provider (groq by default).
    #    Bounded by a timeout so a hung provider returns 504 instead of hanging.
    provider = get_provider()
    try:
        brief = await asyncio.wait_for(
            provider.enrich(payload),
            timeout=config.ENRICHMENT_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        logger.error(
            "[handoff] enrichment timed out after %ss (provider=%s)",
            config.ENRICHMENT_TIMEOUT_SECONDS,
            provider.name,
        )
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"Enrichment timed out ({provider.name}).",
        ) from exc
    except Exception as exc:  # noqa: BLE001 - surface a clean 502 to the caller
        logger.exception("[handoff] enrichment failed (provider=%s)", provider.name)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=_safe_detail(f"Enrichment failed ({provider.name})", exc),
        ) from exc

    # 2. Deliver the enriched handoff to the selected output destination.
    try:
        delivery = await output.deliver(payload, brief)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[handoff] delivery failed (output=%s)", output.name)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=_safe_detail(f"Delivery failed ({output.name})", exc),
        ) from exc

    latency_ms = int((time.perf_counter() - start) * 1000)

    return HandoffResponse(delivery=delivery, brief=brief, latency_ms=latency_ms)
