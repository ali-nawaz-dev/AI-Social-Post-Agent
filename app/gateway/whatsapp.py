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

        if msg.get("type") == "interactive":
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

    async def send_reply(self, chat_id: str, result: PostResult, post_ids: list[int] | None = None) -> None:
        for i, post in enumerate(result.posts):
            header = f"*{post.platform.value.upper()} POST*\n\n"
            if post.is_thread and post.thread_parts:
                body = "\n\n".join(post.thread_parts)
            else:
                body = post.text
            tags = f"\n\n{' '.join(post.hashtags)}" if post.hashtags else ""
            text = header + body + tags

            if post_ids and i < len(post_ids):
                pid = post_ids[i]
                await self._send_interactive(chat_id, text, pid, post.platform.value)
            else:
                await self._send_text(chat_id, text)

            if post.image_url:
                await self._send_image(chat_id, post.image_url)

    async def handle_callback(self, payload: dict) -> dict | None:
        """Handle WhatsApp interactive button reply."""
        try:
            entry = payload["entry"][0]
            change = entry["changes"][0]["value"]
            msg = change["messages"][0]
        except (KeyError, IndexError):
            return None

        if msg.get("type") != "interactive":
            return None

        interactive = msg.get("interactive", {})
        button_reply = interactive.get("button_reply", {})
        button_id = button_reply.get("id", "")
        chat_id = msg["from"]

        parts = button_id.split(":")
        if len(parts) != 2:
            return None

        action, post_id_str = parts
        try:
            post_id = int(post_id_str)
        except ValueError:
            return None

        return {
            "action": action,
            "post_id": post_id,
            "chat_id": chat_id,
        }

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._send_text(chat_id, text)

    async def _send_interactive(self, chat_id: str, body_text: str, post_id: int, platform: str) -> None:
        """Send an interactive message with Publish and Cancel buttons."""
        url = f"{_API_BASE}/{self._phone_id}/messages"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        # WhatsApp body text max is 1024 chars
        truncated = body_text[:1024]
        payload = {
            "messaging_product": "whatsapp",
            "to": chat_id,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": truncated},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": f"publish:{post_id}", "title": f"Publish {platform.capitalize()}"}},
                        {"type": "reply", "reply": {"id": f"cancel:{post_id}", "title": "Cancel"}},
                    ]
                },
            },
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                logger.error("WhatsApp interactive send failed: %s", resp.text)
                await self._send_text(chat_id, body_text)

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
