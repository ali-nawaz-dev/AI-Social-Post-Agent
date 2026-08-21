from __future__ import annotations

import logging

from openai import AsyncOpenAI

from app.config import settings
from app.llm.base import BaseLLMProvider

logger = logging.getLogger(__name__)


class OpenAIProvider(BaseLLMProvider):
    def __init__(self, model: str | None = None) -> None:
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = model or settings.openai_model

    async def generate(self, prompt: str) -> str:
        logger.info("OpenAI request using model=%s", self._model)
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a professional social media copywriter. "
                        "Follow the instructions precisely. "
                        "Output ONLY the post content as specified."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=1024,
        )
        return response.choices[0].message.content or ""
