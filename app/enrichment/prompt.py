"""Shared enrichment prompt + parsing logic, provider-agnostic.

Both the Claude and Groq providers build the same transcript and expect the same
JSON shape back, so that logic lives here rather than being duplicated per vendor.
"""

from __future__ import annotations

import json

from app.models.schemas import Brief, HandoffRequest

SYSTEM_PROMPT = """You are an enrichment engine for a customer-support handoff system.

A chatbot has escalated a conversation to a human agent. Your job is to read the
conversation transcript and produce a structured brief that lets the agent help
the customer immediately, without making them repeat themselves.

Return ONLY a single JSON object (no markdown, no prose) with exactly these keys:

- "summary": a 3-sentence plain-english description of the issue.
- "sentiment": one of "frustrated", "neutral", "positive".
- "sentiment_score": a float from -1.0 (very negative) to 1.0 (very positive).
- "intent_category": one of "billing", "technical", "refund", "general".
- "bot_attempted": an array of short snake_case labels for actions the bot tried
  (e.g. ["faq_lookup", "invoice_search"]). Empty array if none are evident.
- "suggested_action": one concise next step the human agent should take.
- "urgency": one of "low", "medium", "high".

Base every field strictly on the transcript and provided metadata."""


def build_transcript(req: HandoffRequest) -> str:
    """Render the request into a compact, model-friendly transcript."""
    lines = [
        f"Session ID: {req.session_id}",
        f"Source platform: {req.source_platform.value}",
        f"Escalation reason: {req.escalation_reason.value}",
    ]
    if req.user.name:
        lines.append(f"Customer name: {req.user.name}")
    if req.metadata:
        lines.append(f"Metadata: {json.dumps(req.metadata)}")

    lines.append("\nConversation:")
    for m in req.messages:
        speaker = "Customer" if m.role.value == "user" else "Bot"
        lines.append(f"[{m.timestamp}] {speaker}: {m.content}")

    return "\n".join(lines)


def parse_brief(text: str) -> Brief:
    """Parse a model's raw reply into a validated Brief."""
    data = _extract_json(text.strip())
    # Pydantic validates enums/ranges and raises clearly on a malformed brief.
    return Brief.model_validate(data)


def _extract_json(text: str) -> dict:
    """Best-effort extraction of the JSON object from the model's reply."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
