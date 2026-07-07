"""Unified API endpoint definitions for all output adapters.

One place to see and change every external URL an adapter talks to. Two kinds:

- Static URLs (e.g. HubSpot's api.hubapi.com) are full constants.
- Config-derived URLs (e.g. Freshdesk's customer domain) are split into a path
  base + relative path templates; the adapter prepends the runtime host. Format
  placeholders like {ticket_id} are filled by the adapter with .format(...).

Slack is intentionally absent: its endpoint is a per-customer secret webhook URL
held in config (SLACK_WEBHOOK_URL), not a fixed API path, so it stays in config.
"""

from __future__ import annotations


class HubSpot:
    """Static HubSpot CRM API endpoints. Docs: https://developers.hubspot.com/docs/api/crm/tickets"""

    BASE = "https://api.hubapi.com"

    TICKETS = f"{BASE}/crm/v3/objects/tickets"
    NOTES = f"{BASE}/crm/v3/objects/notes"
    CONTACTS = f"{BASE}/crm/v3/objects/contacts"
    CONTACTS_SEARCH = f"{BASE}/crm/v3/objects/contacts/search"

    # v4 default association; fill with .format(contact_id=..., ticket_id=...).
    # The /default/ form creates HubSpot's standard contact<->ticket link without
    # needing a directional associationTypeId (avoids 400s from wrong type ids).
    CONTACT_TO_TICKET_DEFAULT = (
        f"{BASE}/crm/v4/objects/contact/{{contact_id}}/associations/default/ticket/{{ticket_id}}"
    )


class Freshdesk:
    """Freshdesk API paths. Host is the per-customer {domain} from config.
    Docs: https://developers.freshdesk.com/api/"""

    PATH_BASE = "/api/v2"

    TICKETS = "/tickets"
    # fill with .format(ticket_id=...)
    TICKET_NOTES = "/tickets/{ticket_id}/notes"

    # Agent-facing ticket link (full URL built from {domain}); fill ticket_id.
    AGENT_TICKET_URL = "https://{domain}/a/tickets/{ticket_id}"
