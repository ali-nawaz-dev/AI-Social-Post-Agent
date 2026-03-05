from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import datetime, timezone

import httpx
from fastapi import Request

from app.config import settings
from app.gateway.base import BaseMessenger
from app.models.message import Platform, UnifiedMessage
from app.models.post import PostResult

logger = logging.getLogger(__name__)

_API_BASE = "https://graph.facebook.com/v21.0"


class WhatsAppMessenger(BaseMessenger):
    def __init__(self) -> None:
        self._phone_id = settings.whatsapp_phone_number_id or ""
        self._access_token = settings.whatsapp_access_token or ""
        self._app_secret = settings.whatsapp_app_secret or ""

    async def verify_webhook(self, request: Request) -> bool:
        """Verify the X-Hub-Signature-256 header from Meta."""
        if not self._app_secret:
            return True
        signature = request.headers.get("X-Hub-Signature-256", "")
        if not signature.startswith("sha256="):
            return False
        body = await request.body()
        expected = hmac.HMAC(
            self._app_secret.encode(), body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(signature[7:], expected)

    async def parse_message(self, payload: dict) -> UnifiedMessage | None:
        try:
            entry = payload["entry"][0]
            change = entry["changes"][0]["value"]
            msg = change["messages"][0]
        except (KeyError, IndexError):
            return None

        if msg.get("type") != "text":
            return None

        return UnifiedMessage(
            platform=Platform.WHATSAPP,
            chat_id=msg["from"],
            user_id=msg["from"],
            text=msg["text"]["body"],
            timestamp=datetime.fromtimestamp(int(msg.get("timestamp", 0)), tz=timezone.utc),
        )

    async def send_reply(self, chat_id: str, result: PostResult) -> None:
        for post in result.posts:
            header = f"*{post.platform.value.upper()} POST*\n\n"
            if post.is_thread and post.thread_parts:
                body = "\n\n".join(post.thread_parts)
            else:
                body = post.text
            tags = f"\n\n{' '.join(post.hashtags)}" if post.hashtags else ""
            text = header + body + tags
            await self._send_text(chat_id, text)

            if post.image_url:
                await self._send_image(chat_id, post.image_url)

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._send_text(chat_id, text)

    async def _send_text(self, chat_id: str, text: str) -> None:
        url = f"{_API_BASE}/{self._phone_id}/messages"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        payload = {
            "messaging_product": "whatsapp",
            "to": chat_id,
            "type": "text",
            "text": {"body": text},
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                logger.error("WhatsApp send failed: %s", resp.text)

    async def _send_image(self, chat_id: str, image_url: str) -> None:
        url = f"{_API_BASE}/{self._phone_id}/messages"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        payload = {
            "messaging_product": "whatsapp",
            "to": chat_id,
            "type": "image",
            "image": {"link": image_url},
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                logger.error("WhatsApp image send failed: %s", resp.text)
