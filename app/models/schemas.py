"""Pydantic models for the /v1/handoff request and response contract.

Mirrors the API contract documented in CONTEXT.md.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, EmailStr, Field


# --- Enums for the inbound payload ------------------------------------------


class SourcePlatform(str, Enum):
    botpress = "botpress"
    rasa = "rasa"
    custom = "custom"


class TargetHelpdesk(str, Enum):
    freshdesk = "freshdesk"
    hubspot = "hubspot"
    slack = "slack"
    jira = "jira"
    webhook = "webhook"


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


class HandoffResponse(BaseModel):
    ticket_id: str
    brief: Brief
    latency_ms: int
