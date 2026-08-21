from __future__ import annotations

import logging

import anthropic

from app.config import settings
from app.llm.base import BaseLLMProvider

logger = logging.getLogger(__name__)


class AnthropicProvider(BaseLLMProvider):
    def __init__(self, model: str | None = None) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._model = model or settings.anthropic_model

    async def generate(self, prompt: str) -> str:
        logger.info("Anthropic request using model=%s", self._model)
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=(
                "You are a professional social media copywriter. "
                "Follow the instructions precisely. "
                "Output ONLY the post content as specified."
            ),
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text
