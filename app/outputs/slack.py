"""Slack output: post the agent brief to a channel via an Incoming Webhook.

Slack Incoming Webhooks: https://api.slack.com/messaging/webhooks
The customer configures one webhook URL (SLACK_WEBHOOK_URL); we POST a Block Kit
message to it. Webhooks need no OAuth and return a plain "ok" body — there is no
message id or permalink to capture, so DeliveryResult.external_id/url stay None.
"""

from __future__ import annotations

import httpx

from app import config
from app.models.schemas import Brief, DeliveryResult, HandoffRequest

_SENTIMENT_EMOJI = {"frustrated": "😠", "neutral": "😐", "positive": "🙂"}
_URGENCY_EMOJI = {"low": "🟢", "medium": "🟡", "high": "🔴"}


def _webhook_url() -> str:
    if not config.SLACK_WEBHOOK_URL:
        raise RuntimeError("SLACK_WEBHOOK_URL is not configured")
    return config.SLACK_WEBHOOK_URL


def _customer_label(req: HandoffRequest) -> str:
    """Best available identifier for the customer, for the message header."""
    return req.user.name or req.user.email or req.user.id


def _build_blocks(req: HandoffRequest, brief: Brief) -> list[dict]:
    """Render the brief as Slack Block Kit blocks."""
    bot_attempted = ", ".join(brief.bot_attempted) if brief.bot_attempted else "none"
    sentiment = f"{_SENTIMENT_EMOJI.get(brief.sentiment.value, '')} {brief.sentiment.value}".strip()
    urgency = f"{_URGENCY_EMOJI.get(brief.urgency.value, '')} {brief.urgency.value}".strip()

    return [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "🔔 New Escalation"},
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Customer:* {_customer_label(req)}  ·  *Session:* `{req.session_id}`",
            },
        },
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Summary:*\n{brief.summary}"},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Sentiment:* {sentiment}"},
                {"type": "mrkdwn", "text": f"*Urgency:* {urgency}"},
                {"type": "mrkdwn", "text": f"*Intent:* {brief.intent_category.value}"},
                {"type": "mrkdwn", "text": f"*Bot attempted:* {bot_attempted}"},
            ],
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Suggested action:*\n{brief.suggested_action}",
            },
        },
    ]


class SlackOutput:
    """HelpdeskOutput that posts the brief to Slack via an Incoming Webhook."""

    name = "slack"

    async def deliver(self, req: HandoffRequest, brief: Brief) -> DeliveryResult:
        url = _webhook_url()
        payload = {
            "text": f"New escalation from {_customer_label(req)}",  # notification fallback
            "blocks": _build_blocks(req, brief),
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()

        # Incoming Webhooks return "ok" with no id/permalink.
        return DeliveryResult(system=self.name, external_id=None, url=None)
