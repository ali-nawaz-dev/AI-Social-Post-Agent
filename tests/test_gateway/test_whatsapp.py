"""Tests for the WhatsApp gateway."""

from __future__ import annotations

import pytest

from app.gateway.whatsapp import WhatsAppMessenger
from app.models.message import Platform

SAMPLE_PAYLOAD = {
    "entry": [
        {
            "changes": [
                {
                    "value": {
                        "messages": [
                            {
                                "from": "1234567890",
                                "type": "text",
                                "text": {"body": "https://example.com/post"},
                                "timestamp": "1700000000",
                            }
                        ]
                    }
                }
            ]
        }
    ]
}


@pytest.mark.asyncio
async def test_parse_whatsapp_message():
    messenger = WhatsAppMessenger()
    msg = await messenger.parse_message(SAMPLE_PAYLOAD)
    assert msg is not None
    assert msg.platform == Platform.WHATSAPP
    assert msg.chat_id == "1234567890"


@pytest.mark.asyncio
async def test_parse_whatsapp_non_text():
    payload = {
        "entry": [{"changes": [{"value": {"messages": [{"from": "123", "type": "image"}]}}]}]
    }
    messenger = WhatsAppMessenger()
    msg = await messenger.parse_message(payload)
    assert msg is None


@pytest.mark.asyncio
async def test_extract_url():
    messenger = WhatsAppMessenger()
    msg = await messenger.parse_message(SAMPLE_PAYLOAD)
    assert msg is not None
    assert msg.extract_url() == "https://example.com/post"
