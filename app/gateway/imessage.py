"""iMessage bridge via Apple Shortcuts HTTP POST.

The expected flow:
1. An Apple Shortcut on the user's iPhone detects URLs and POSTs them here.
2. The payload is a simple JSON: {"chat_id": "...", "text": "https://...", "secret": "..."}
3. Replies are returned in the HTTP response body (Shortcut displays the result).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import Request

from app.config import settings
from app.gateway.base import BaseMessenger
from app.models.message import Platform, UnifiedMessage
from app.models.post import PostResult

logger = logging.getLogger(__name__)


class IMessageMessenger(BaseMessenger):
    async def verify_webhook(self, request: Request) -> bool:
        """Verify using a shared secret in the payload."""
        try:
            body = await request.json()
        except Exception:
            return False
        secret = body.get("secret", "")
        expected = settings.proxy_auth_token or ""
        if not expected:
            return True
        return secret == expected

    async def parse_message(self, payload: dict) -> UnifiedMessage | None:
        text = payload.get("text", "")
        if not text:
            return None

        return UnifiedMessage(
            platform=Platform.IMESSAGE,
            chat_id=payload.get("chat_id", "imessage-user"),
            user_id=payload.get("chat_id", "imessage-user"),
            text=text,
            timestamp=datetime.now(timezone.utc),
        )

    async def send_reply(self, chat_id: str, result: PostResult) -> None:
        # For iMessage, the reply goes back in the HTTP response.
        # The router handles this by returning the result directly.
        pass
