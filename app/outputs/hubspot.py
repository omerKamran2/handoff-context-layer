"""HubSpot output: create a ticket, attach the AI brief as an associated note,
and (optionally) associate a contact matched/created by email.

HubSpot CRM API v3/v4: https://developers.hubspot.com/docs/api/crm/tickets
Auth is a Bearer token (private-app access token) from config.HUBSPOT_ACCESS_TOKEN.
Mirrors the Freshdesk adapter: module-level helpers + a class implementing
HelpdeskOutput, httpx for HTTP, raise on non-2xx (caught in the route).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app import config
from app.models.schemas import Brief, DeliveryResult, HandoffRequest
from app.outputs.endpoints import HubSpot as Endpoints

logger = logging.getLogger("outputs.hubspot")

# Default "open" pipeline stage for tickets created via API.
_PIPELINE_STAGE = "1"
# HUBSPOT_DEFINED association type ids.
_NOTE_TO_TICKET_TYPE_ID = 228
_CONTACT_TO_TICKET_TYPE_ID = 16

_URGENCY_TO_PRIORITY = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}


def _auth_headers() -> dict[str, str]:
    if not config.HUBSPOT_ACCESS_TOKEN:
        raise RuntimeError("HUBSPOT_ACCESS_TOKEN is not configured")
    return {"Authorization": f"Bearer {config.HUBSPOT_ACCESS_TOKEN}"}


def _subject(brief: Brief) -> str:
    """Ticket subject: first sentence of the summary, truncated to 100 chars."""
    first_sentence = brief.summary.split(". ")[0].strip()
    return first_sentence[:100]


def _ticket_content(req: HandoffRequest) -> str:
    """Public ticket body: the conversation transcript as HTML."""
    lines = ["Escalated conversation transcript:<br><br>"]
    for m in req.messages:
        speaker = "Customer" if m.role.value == "user" else "Bot"
        lines.append(f"[{m.timestamp}] <b>{speaker}:</b> {m.content}<br>")
    return "\n".join(lines)


def _format_brief_note(brief: Brief) -> str:
    """Render the brief as HTML for the associated note."""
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


class HubSpotOutput:
    """HelpdeskOutput that creates a HubSpot ticket + associated brief note."""

    name = "hubspot"

    async def deliver(self, req: HandoffRequest, brief: Brief) -> DeliveryResult:
        headers = _auth_headers()

        async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
            ticket_id = await self._create_ticket(client, req, brief)
            await self._create_note(client, ticket_id, brief)

            # Contact association is optional: skip if no email, and never let a
            # contact failure undo the ticket + note that already succeeded.
            if req.user.email:
                try:
                    await self._associate_contact(client, ticket_id, req)
                except Exception:  # noqa: BLE001 - best-effort, non-fatal
                    logger.warning(
                        "[hubspot] contact association failed for ticket %s",
                        ticket_id,
                        exc_info=True,
                    )

        return DeliveryResult(system=self.name, external_id=str(ticket_id), url="")

    async def _create_ticket(
        self, client: httpx.AsyncClient, req: HandoffRequest, brief: Brief
    ) -> str:
        payload = {
            "properties": {
                "subject": _subject(brief),
                "content": _ticket_content(req),
                "hs_pipeline_stage": _PIPELINE_STAGE,
                "hs_ticket_priority": _URGENCY_TO_PRIORITY.get(
                    brief.urgency.value, "MEDIUM"
                ),
                "source_type": "CHAT",
            }
        }
        resp = await client.post(Endpoints.TICKETS, json=payload)
        resp.raise_for_status()
        return str(resp.json()["id"])

    async def _create_note(
        self, client: httpx.AsyncClient, ticket_id: str, brief: Brief
    ) -> None:
        payload = {
            "properties": {
                "hs_timestamp": datetime.now(timezone.utc).isoformat(),
                "hs_note_body": _format_brief_note(brief),
            },
            "associations": [
                {
                    "to": {"id": ticket_id},
                    "types": [
                        {
                            "associationCategory": "HUBSPOT_DEFINED",
                            "associationTypeId": _NOTE_TO_TICKET_TYPE_ID,
                        }
                    ],
                }
            ],
        }
        resp = await client.post(Endpoints.NOTES, json=payload)
        resp.raise_for_status()

    async def _associate_contact(
        self, client: httpx.AsyncClient, ticket_id: str, req: HandoffRequest
    ) -> None:
        contact_id = await self._find_or_create_contact(client, req)
        # Associate contact → ticket (HUBSPOT_DEFINED type id 16).
        url = Endpoints.CONTACT_TO_TICKET.format(
            contact_id=contact_id, ticket_id=ticket_id
        )
        resp = await client.put(
            url,
            json=[
                {
                    "associationCategory": "HUBSPOT_DEFINED",
                    "associationTypeId": _CONTACT_TO_TICKET_TYPE_ID,
                }
            ],
        )
        resp.raise_for_status()

    async def _find_or_create_contact(
        self, client: httpx.AsyncClient, req: HandoffRequest
    ) -> str:
        email = req.user.email
        # Try to find an existing contact by email.
        search = await client.post(
            Endpoints.CONTACTS_SEARCH,
            json={
                "filterGroups": [
                    {
                        "filters": [
                            {"propertyName": "email", "operator": "EQ", "value": email}
                        ]
                    }
                ],
                "properties": ["email"],
                "limit": 1,
            },
        )
        search.raise_for_status()
        results = search.json().get("results", [])
        if results:
            return str(results[0]["id"])

        # Not found — create it.
        properties: dict[str, str] = {"email": email}
        if req.user.name:
            properties["firstname"] = req.user.name
        created = await client.post(Endpoints.CONTACTS, json={"properties": properties})
        created.raise_for_status()
        return str(created.json()["id"])
