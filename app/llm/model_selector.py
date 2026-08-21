"""Intelligent model selection based on content format.

Each format has different requirements:
- text_only:  Fast, concise writing. A lighter model saves cost and latency.
- text_image: Standard copywriting with image awareness. Default model.
- text_video: Similar to text_image, but benefits from understanding multimedia context.
- slides:     Needs strong structured output (titles, bullets, slide markers). Best model.
"""

from __future__ import annotations

import logging

from app.config import LLMProvider, settings
from app.models.post import ContentFormat

logger = logging.getLogger(__name__)

_OPENAI_MODELS: dict[ContentFormat, tuple[str, str]] = {
    ContentFormat.TEXT_ONLY: ("gpt-4o-mini", "Fast, low cost — plain text needs no heavy reasoning"),
    ContentFormat.TEXT_IMAGE: ("gpt-4o", "Balanced quality for text + image-aware posts"),
    ContentFormat.TEXT_VIDEO: ("gpt-4o", "Good comprehension for video context descriptions"),
    ContentFormat.SLIDES: ("gpt-4o", "Strong structured output for slide formatting"),
}

_ANTHROPIC_MODELS: dict[ContentFormat, tuple[str, str]] = {
    ContentFormat.TEXT_ONLY: ("claude-haiku-3-20250331", "Fast, low cost — plain text needs no heavy reasoning"),
    ContentFormat.TEXT_IMAGE: ("claude-sonnet-4-20250514", "Balanced quality for text + image-aware posts"),
    ContentFormat.TEXT_VIDEO: ("claude-sonnet-4-20250514", "Good comprehension for video context descriptions"),
    ContentFormat.SLIDES: ("claude-sonnet-4-20250514", "Strong structured output for slide formatting"),
}


def get_model_for_format(
    content_format: ContentFormat,
    provider: LLMProvider | None = None,
) -> str:
    """Return the best model name for the given content format."""
    provider = provider or settings.llm_provider

    format_key = content_format.value
    override_attr = f"{provider.value}_model_{format_key}"
    override = getattr(settings, override_attr, None)
    if override:
        return override

    if provider == LLMProvider.OPENAI:
        model, _ = _OPENAI_MODELS.get(content_format, ("gpt-4o", "default"))
    else:
        model, _ = _ANTHROPIC_MODELS.get(content_format, ("claude-sonnet-4-20250514", "default"))

    return model


def get_recommendation(content_format: ContentFormat) -> dict:
    """Return a recommendation dict with model name and reason for both providers."""
    result = {}
    for provider_enum, table in [
        (LLMProvider.OPENAI, _OPENAI_MODELS),
        (LLMProvider.ANTHROPIC, _ANTHROPIC_MODELS),
    ]:
        model, reason = table.get(content_format, ("unknown", ""))
        result[provider_enum.value] = {"model": model, "reason": reason}
    return result


def get_all_recommendations() -> dict[str, dict]:
    """Return recommendations for all formats, used by the dashboard."""
    return {fmt.value: get_recommendation(fmt) for fmt in ContentFormat}


_OPENAI_CATALOG: list[dict] = [
    {"id": "gpt-4o", "label": "GPT-4o", "tier": "standard", "note": "Best all-round quality"},
    {"id": "gpt-4o-mini", "label": "GPT-4o Mini", "tier": "fast", "note": "Faster, lower cost"},
    {"id": "gpt-4-turbo", "label": "GPT-4 Turbo", "tier": "premium", "note": "Legacy high-quality"},
    {"id": "gpt-3.5-turbo", "label": "GPT-3.5 Turbo", "tier": "economy", "note": "Cheapest, basic quality"},
    {"id": "o1", "label": "o1", "tier": "premium", "note": "Deep reasoning, slow"},
    {"id": "o1-mini", "label": "o1 Mini", "tier": "standard", "note": "Reasoning, faster"},
    {"id": "o3-mini", "label": "o3 Mini", "tier": "standard", "note": "Latest reasoning, efficient"},
]

_ANTHROPIC_CATALOG: list[dict] = [
    {"id": "claude-sonnet-4-20250514", "label": "Claude Sonnet 4", "tier": "standard", "note": "Best all-round quality"},
    {"id": "claude-haiku-3-20250331", "label": "Claude Haiku 3", "tier": "fast", "note": "Fastest, low cost"},
    {"id": "claude-3-5-sonnet-20241022", "label": "Claude 3.5 Sonnet", "tier": "standard", "note": "Strong previous gen"},
    {"id": "claude-3-opus-20240229", "label": "Claude 3 Opus", "tier": "premium", "note": "Premium quality, slow"},
]


def get_available_models() -> dict:
    """Return model catalogs for both providers, used by the dashboard dropdown."""
    return {
        "openai": _OPENAI_CATALOG,
        "anthropic": _ANTHROPIC_CATALOG,
    }
