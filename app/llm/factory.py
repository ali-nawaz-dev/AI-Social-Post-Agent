from __future__ import annotations

from app.config import LLMProvider, settings
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import BaseLLMProvider
from app.llm.openai_provider import OpenAIProvider


def get_llm_provider(
    override: LLMProvider | None = None,
    model: str | None = None,
) -> BaseLLMProvider:
    """Return the configured LLM provider instance, optionally with a specific model."""
    provider = override or settings.llm_provider
    if provider == LLMProvider.OPENAI:
        return OpenAIProvider(model=model)
    elif provider == LLMProvider.ANTHROPIC:
        return AnthropicProvider(model=model)
    raise ValueError(f"Unknown LLM provider: {provider}")
