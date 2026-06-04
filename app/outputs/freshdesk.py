"""Freshdesk output: create a ticket and attach the agent brief as a private note.

Freshdesk API reference: https://developers.freshdesk.com/api/
Auth is HTTP Basic with the API key as username and any non-empty password.
"""

from __future__ import annotations

import httpx

from app import config
from app.models.schemas import Brief, DeliveryResult, HandoffRequest
from app.outputs.endpoints import Freshdesk as Endpoints

# Freshdesk status/priority codes.
_STATUS_OPEN = 2
_SOURCE_API = 7  # ticket source = "Outbound email"/API; 7 is a safe generic source.

_URGENCY_TO_PRIORITY = {"low": 1, "medium": 2, "high": 3}


def _base_url() -> str:
    domain = config.FRESHDESK_DOMAIN
    if not domain:
        raise RuntimeError("FRESHDESK_DOMAIN is not configured")
    return f"https://{domain}{Endpoints.PATH_BASE}"


def _auth() -> tuple[str, str]:
    if not config.FRESHDESK_API_KEY:
        raise RuntimeError("FRESHDESK_API_KEY is not configured")
    # API key as username, password is ignored by Freshdesk.
    return (config.FRESHDESK_API_KEY, "X")


def _ticket_subject(req: HandoffRequest) -> str:
    return f"[Handoff] {req.escalation_reason.value} — session {req.session_id}"


def _ticket_description(req: HandoffRequest) -> str:
    """Public-facing ticket body: the raw transcript so the agent has full context."""
    lines = ["Escalated conversation transcript:<br><br>"]
    for m in req.messages:
        speaker = "Customer" if m.role.value == "user" else "Bot"
        lines.append(f"[{m.timestamp}] <b>{speaker}:</b> {m.content}<br>")
    return "\n".join(lines)


def _format_brief_note(brief: Brief) -> str:
    """Render the brief as HTML for the private internal note."""
    bot_attempted = ", ".join(brief.bot_attempted) if brief.bot_attempted else "none"
    return (
        "<b>🧠 AI Handoff Brief</b><br><br>"
        f"<b>Summary:</b> {brief.summary}<br>"
        f"<b>Sentiment:</b> {brief.sentiment.value} "
        f"({brief.sentiment_score:+.2f})<br>"
        f"<b>Intent:</b> {brief.intent_category.value}<br>"
        f"<b>Urgency:</b> {brief.urgency.value}<br>"
        f"<b>Bot attempted:</b> {bot_attempted}<br>"
        f"<b>Suggested action:</b> {brief.suggested_action}"
    )


class FreshdeskOutput:
    """HelpdeskOutput that creates a Freshdesk ticket + private brief note."""

    name = "freshdesk"

    async def deliver(self, req: HandoffRequest, brief: Brief) -> DeliveryResult:
        base = _base_url()
        auth = _auth()
        priority = _URGENCY_TO_PRIORITY.get(brief.urgency.value, 2)

        ticket_payload: dict = {
            "subject": _ticket_subject(req),
            "description": _ticket_description(req),
            "status": _STATUS_OPEN,
            "priority": priority,
            "source": _SOURCE_API,
        }
        # Freshdesk matches/creates a contact by email when provided, else by name.
        if req.user.email:
            ticket_payload["email"] = req.user.email
        else:
            ticket_payload["name"] = req.user.name or req.user.id

        async with httpx.AsyncClient(auth=auth, timeout=15.0) as client:
            ticket_resp = await client.post(
                f"{base}{Endpoints.TICKETS}", json=ticket_payload
            )
            ticket_resp.raise_for_status()
            ticket_id = ticket_resp.json()["id"]

            note_resp = await client.post(
                f"{base}{Endpoints.TICKET_NOTES.format(ticket_id=ticket_id)}",
                json={"body": _format_brief_note(brief), "private": True},
            )
            note_resp.raise_for_status()

        return DeliveryResult(
            system=self.name,
            external_id=str(ticket_id),
            url=Endpoints.AGENT_TICKET_URL.format(
                domain=config.FRESHDESK_DOMAIN, ticket_id=ticket_id
            ),
        )
