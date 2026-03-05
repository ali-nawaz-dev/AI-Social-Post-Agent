"""Tests for the Slack gateway."""

from __future__ import annotations

import pytest

from app.gateway.slack import SlackMessenger
from app.models.message import Platform


SAMPLE_PAYLOAD = {
    "event": {
        "type": "message",
        "user": "U123",
        "text": "Look at this https://example.com/blog",
        "channel": "C456",
        "ts": "1700000000.000000",
    }
}


@pytest.mark.asyncio
async def test_parse_slack_message():
    messenger = SlackMessenger()
    msg = await messenger.parse_message(SAMPLE_PAYLOAD)
    assert msg is not None
    assert msg.platform == Platform.SLACK
    assert msg.chat_id == "C456"
    assert msg.user_id == "U123"


@pytest.mark.asyncio
async def test_ignore_bot_messages():
    payload = {
        "event": {
            "type": "message",
            "bot_id": "B123",
            "text": "Bot response",
            "channel": "C456",
            "ts": "1700000000.000000",
        }
    }
    messenger = SlackMessenger()
    msg = await messenger.parse_message(payload)
    assert msg is None


@pytest.mark.asyncio
async def test_ignore_subtypes():
    payload = {
        "event": {
            "type": "message",
            "subtype": "channel_join",
            "user": "U123",
            "text": "joined",
            "channel": "C456",
            "ts": "1700000000.000000",
        }
    }
    messenger = SlackMessenger()
    msg = await messenger.parse_message(payload)
    assert msg is None
