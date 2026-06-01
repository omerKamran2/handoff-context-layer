"""Freshdesk output: create a ticket and attach the agent brief as a private note.

Freshdesk API reference: https://developers.freshdesk.com/api/
Auth is HTTP Basic with the API key as username and any non-empty password.
"""

from __future__ import annotations

import httpx

from app import config
from app.models.schemas import Brief, HandoffRequest

# Freshdesk status/priority codes.
_STATUS_OPEN = 2
_SOURCE_API = 7  # ticket source = "Outbound email"/API; 7 is a safe generic source.

_URGENCY_TO_PRIORITY = {"low": 1, "medium": 2, "high": 3}


def _base_url() -> str:
    domain = config.FRESHDESK_DOMAIN
    if not domain:
        raise RuntimeError("FRESHDESK_DOMAIN is not configured")
    return f"https://{domain}/api/v2"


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


async def create_ticket_from_transcript(req: HandoffRequest) -> str:
    """Create a Freshdesk ticket straight from the Botpress conversation transcript.

    No AI enrichment — the ticket body is just the raw conversation. Returns the
    created ticket id as a string.
    """
    base = _base_url()
    auth = _auth()

    ticket_payload: dict = {
        "subject": _ticket_subject(req),
        "description": _ticket_description(req),
        "status": _STATUS_OPEN,
        "priority": _URGENCY_TO_PRIORITY["medium"],
        "source": _SOURCE_API,
    }
    # Freshdesk matches/creates a contact by email when provided, else needs a name.
    if req.user.email:
        ticket_payload["email"] = req.user.email
    else:
        ticket_payload["name"] = req.user.name or req.user.id

    async with httpx.AsyncClient(auth=auth, timeout=15.0) as client:
        resp = await client.post(f"{base}/tickets", json=ticket_payload)
        resp.raise_for_status()
        return str(resp.json()["id"])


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


async def create_ticket_with_brief(req: HandoffRequest, brief: Brief) -> str:
    """Create a Freshdesk ticket and attach the brief as a private note.

    Returns the created ticket id as a string.
    """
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
    # Freshdesk matches/creates a contact by email when provided, else needs a name.
    if req.user.email:
        ticket_payload["email"] = req.user.email
    else:
        ticket_payload["name"] = req.user.name or req.user.id

    async with httpx.AsyncClient(auth=auth, timeout=15.0) as client:
        ticket_resp = await client.post(f"{base}/tickets", json=ticket_payload)
        ticket_resp.raise_for_status()
        ticket_id = ticket_resp.json()["id"]

        note_resp = await client.post(
            f"{base}/tickets/{ticket_id}/notes",
            json={"body": _format_brief_note(brief), "private": True},
        )
        note_resp.raise_for_status()

    return str(ticket_id)
