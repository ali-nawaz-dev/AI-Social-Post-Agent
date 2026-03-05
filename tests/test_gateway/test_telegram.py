"""Tests for the Telegram gateway."""

from __future__ import annotations

import pytest

from app.gateway.telegram import TelegramMessenger
from app.models.message import Platform


SAMPLE_PAYLOAD = {
    "update_id": 123456,
    "message": {
        "message_id": 1,
        "from": {"id": 111, "first_name": "Test"},
        "chat": {"id": 222, "type": "private"},
        "date": 1700000000,
        "text": "Check this out https://example.com/article",
    },
}


@pytest.mark.asyncio
async def test_parse_message():
    messenger = TelegramMessenger()
    msg = await messenger.parse_message(SAMPLE_PAYLOAD)
    assert msg is not None
    assert msg.platform == Platform.TELEGRAM
    assert msg.chat_id == "222"
    assert "https://example.com/article" in msg.text


@pytest.mark.asyncio
async def test_parse_message_no_text():
    payload = {"update_id": 1, "message": {"message_id": 1, "chat": {"id": 1}}}
    messenger = TelegramMessenger()
    msg = await messenger.parse_message(payload)
    assert msg is None


@pytest.mark.asyncio
async def test_extract_url_from_message():
    messenger = TelegramMessenger()
    msg = await messenger.parse_message(SAMPLE_PAYLOAD)
    assert msg is not None
    url = msg.extract_url()
    assert url == "https://example.com/article"
