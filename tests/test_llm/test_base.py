"""Tests for LLM base: prompt rendering and response parsing."""

from __future__ import annotations

from app.llm.base import BaseLLMProvider, render_prompt
from app.models.message import ArticleContent
from app.models.post import SocialPlatform


def _make_article() -> ArticleContent:
    return ArticleContent(
        url="https://example.com/article",
        title="AI Revolution",
        author="Jane Doe",
        text="AI is transforming every industry...",
        summary="A look at how AI transforms industries.",
        publish_date="2025-06-01",
    )


def test_render_linkedin_prompt():
    article = _make_article()
    prompt = render_prompt(SocialPlatform.LINKEDIN, article)
    assert "LinkedIn" in prompt
    assert "AI Revolution" in prompt
    assert article.url in prompt
    assert "1300 characters" in prompt


def test_render_x_prompt():
    article = _make_article()
    prompt = render_prompt(SocialPlatform.X, article)
    assert "280 characters" in prompt
    assert article.url in prompt


def test_parse_simple_response():
    provider = _DummyProvider()
    post = provider._parse_response(
        SocialPlatform.LINKEDIN,
        "Great post content here.\n\nHashtags: #AI #Tech #Future",
    )
    assert "Great post content here." in post.text
    assert "#AI" in post.hashtags
    assert "#Tech" in post.hashtags
    assert not post.is_thread


def test_parse_thread_response():
    provider = _DummyProvider()
    raw = (
        "Intro line\n"
        "---thread---\n"
        "1/ First tweet\n"
        "2/ Second tweet\n"
        "3/ Third tweet\n"
        "---end---\n"
        "Hashtags: #Thread #AI"
    )
    post = provider._parse_response(SocialPlatform.X, raw)
    assert post.is_thread
    assert len(post.thread_parts) == 3
    assert "#Thread" in post.hashtags


class _DummyProvider(BaseLLMProvider):
    async def generate(self, prompt: str) -> str:
        return "dummy"
