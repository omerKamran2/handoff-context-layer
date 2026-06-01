"""Pydantic models for the /v1/handoff request and response contract.

Mirrors the API contract documented in CONTEXT.md.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, EmailStr, Field, computed_field


# --- Enums for the inbound payload ------------------------------------------


# Input streams accept the same payload shape; the source just labels its origin.
# Adding a source is an enum entry here — no new code path is required.
class SourcePlatform(str, Enum):
    botpress = "botpress"
    rasa = "rasa"
    dialogflow = "dialogflow"
    voiceflow = "voiceflow"
    whatsapp = "whatsapp"
    instagram = "instagram"
    telegram = "telegram"
    custom = "custom"
    webhook = "webhook"


# Output destinations recognized by the schema. Whether one is actually deliverable
# is decided by app.outputs.registry — unlisted-there targets return a clear 422.
class TargetHelpdesk(str, Enum):
    freshdesk = "freshdesk"
    zendesk = "zendesk"
    hubspot = "hubspot"
    jira = "jira"
    intercom = "intercom"
    slack = "slack"
    teams = "teams"
    linear = "linear"
    salesforce = "salesforce"
    webhook = "webhook"
    email = "email"


class EscalationReason(str, Enum):
    user_requested = "user_requested"
    low_confidence = "low_confidence"
    sentiment = "sentiment"
    keyword = "keyword"


class MessageRole(str, Enum):
    user = "user"
    bot = "bot"


# --- Enums for the enrichment brief -----------------------------------------


class Sentiment(str, Enum):
    frustrated = "frustrated"
    neutral = "neutral"
    positive = "positive"


class IntentCategory(str, Enum):
    billing = "billing"
    technical = "technical"
    refund = "refund"
    general = "general"


class Urgency(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


# --- Inbound request models -------------------------------------------------


class User(BaseModel):
    id: str
    name: str | None = None
    email: EmailStr | None = None


class Message(BaseModel):
    role: MessageRole
    content: str
    timestamp: str = Field(..., description="ISO8601 timestamp")


class HandoffRequest(BaseModel):
    session_id: str
    source_platform: SourcePlatform
    target_helpdesk: TargetHelpdesk
    user: User
    escalation_reason: EscalationReason
    messages: list[Message] = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


# --- Enrichment brief + outbound response -----------------------------------


class Brief(BaseModel):
    summary: str = Field(..., description="3-sentence plain english description")
    sentiment: Sentiment
    sentiment_score: float = Field(..., ge=-1.0, le=1.0)
    intent_category: IntentCategory
    bot_attempted: list[str] = Field(default_factory=list)
    suggested_action: str
    urgency: Urgency


class DeliveryResult(BaseModel):
    """Outcome of delivering a handoff to an output system.

    Output systems are not uniform — Freshdesk/Zendesk create tickets, Slack/Teams
    post messages, Jira/Linear create issues. This neutral shape captures what they
    all share: which system handled it, the id it assigned, and a link to it.
    """

    system: str = Field(..., description="Output system id, e.g. 'freshdesk'")
    external_id: str | None = Field(
        default=None, description="Id assigned by the output system (ticket/issue/message id)"
    )
    url: str | None = Field(default=None, description="Direct link to the created resource")


class HandoffResponse(BaseModel):
    delivery: DeliveryResult
    brief: Brief
    latency_ms: int

    # Backward-compatible alias: early callers (e.g. Botpress) read `ticket_id`.
    # Mirrors delivery.external_id in the response body so existing integrations
    # keep working as outputs generalize beyond ticket-based helpdesks.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def ticket_id(self) -> str | None:
        return self.delivery.external_id
