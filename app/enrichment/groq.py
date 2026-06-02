"""Groq enrichment provider — fast, low-cost backend used during the testing phase."""

from __future__ import annotations

from groq import AsyncGroq

from app import config
from app.enrichment import prompt
from app.models.schemas import Brief, HandoffRequest


class GroqProvider:
    """EnrichmentProvider backed by Groq's OpenAI-compatible chat API."""

    name = "groq"

    def __init__(self) -> None:
        # Client is built lazily so a missing key fails at call time with a clean
        # error (mirrors the Claude provider) rather than crashing at startup.
        self._client: AsyncGroq | None = None
        self._model = config.GROQ_MODEL

    def _get_client(self) -> AsyncGroq:
        if self._client is None:
            if not config.GROQ_API_KEY:
                raise RuntimeError("GROQ_API_KEY is not configured")
            self._client = AsyncGroq(api_key=config.GROQ_API_KEY)
        return self._client

    async def enrich(self, req: HandoffRequest) -> Brief:
        transcript = prompt.build_transcript(req)

        response = await self._get_client().chat.completions.create(
            model=self._model,
            max_tokens=1024,
            # Cap the call so a hung provider can't pin a worker indefinitely.
            timeout=config.ENRICHMENT_TIMEOUT_SECONDS,
            # Groq supports JSON mode, which makes parsing reliable.
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": prompt.SYSTEM_PROMPT},
                {"role": "user", "content": transcript},
            ],
        )

        raw = response.choices[0].message.content or ""
        return prompt.parse_brief(raw)
