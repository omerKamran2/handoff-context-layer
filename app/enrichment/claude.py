"""Claude enrichment provider — Anthropic backend (paused during testing phase)."""

from __future__ import annotations

from anthropic import AsyncAnthropic

from app import config
from app.enrichment import prompt
from app.models.schemas import Brief, HandoffRequest


class ClaudeProvider:
    """EnrichmentProvider backed by Anthropic's Messages API."""

    name = "claude"

    def __init__(self) -> None:
        # Client is built lazily so a missing key fails at call time with a clean
        # error rather than crashing at startup (mirrors the Groq provider).
        self._client: AsyncAnthropic | None = None
        self._model = config.CLAUDE_MODEL

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            if not config.ANTHROPIC_API_KEY:
                raise RuntimeError("ANTHROPIC_API_KEY is not configured")
            self._client = AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY)
        return self._client

    async def enrich(self, req: HandoffRequest) -> Brief:
        transcript = prompt.build_transcript(req)

        response = await self._get_client().messages.create(
            model=self._model,
            max_tokens=1024,
            # Cap the call so a hung provider can't pin a worker indefinitely.
            timeout=config.ENRICHMENT_TIMEOUT_SECONDS,
            system=[
                {
                    "type": "text",
                    "text": prompt.SYSTEM_PROMPT,
                    # Cache the static system prompt across requests.
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": transcript}],
        )

        raw = response.content[0].text
        return prompt.parse_brief(raw)
