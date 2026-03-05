"""Tests for the publish proxy client."""

from __future__ import annotations

import pytest

from app.models.post import GeneratedPost, SocialPlatform
from app.publisher.proxy_client import send_publish_request


@pytest.mark.asyncio
async def test_publish_no_proxy_url(monkeypatch):
    monkeypatch.setattr("app.publisher.proxy_client.settings.proxy_base_url", None)
    post = GeneratedPost(
        platform=SocialPlatform.LINKEDIN,
        text="Test post",
    )
    result = await send_publish_request(post)
    assert result.success is False
    assert "not configured" in (result.error or "")
