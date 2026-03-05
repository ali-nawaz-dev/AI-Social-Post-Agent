from __future__ import annotations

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

_API_BASE = "https://api.telegram.org/bot{token}"


class TelegramMessenger(BaseMessenger):
    def __init__(self) -> None:
        self._token = settings.telegram_bot_token or ""
        self._secret = settings.telegram_webhook_secret or ""
        self._api = _API_BASE.format(token=self._token)

    async def verify_webhook(self, request: Request) -> bool:
        if not self._secret:
            return True
        secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        return hmac.compare_digest(secret_token, self._secret)

    async def parse_message(self, payload: dict) -> UnifiedMessage | None:
        msg = payload.get("message")
        if not msg or "text" not in msg:
            return None

        chat = msg["chat"]
        user = msg.get("from", {})

        return UnifiedMessage(
            platform=Platform.TELEGRAM,
            chat_id=str(chat["id"]),
            user_id=str(user.get("id", "")),
            text=msg["text"],
            timestamp=datetime.fromtimestamp(msg.get("date", 0), tz=timezone.utc),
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
            await self._send_message(chat_id, text, parse_mode="Markdown")

            if post.image_url:
                await self._send_photo(chat_id, post.image_url)

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._send_message(chat_id, text)

    async def _send_message(
        self, chat_id: str, text: str, parse_mode: str | None = None
    ) -> None:
        payload: dict = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{self._api}/sendMessage", json=payload)
            if resp.status_code != 200:
                logger.error("Telegram sendMessage failed: %s", resp.text)

    async def _send_photo(self, chat_id: str, photo_url: str) -> None:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self._api}/sendPhoto",
                json={"chat_id": chat_id, "photo": photo_url},
            )
            if resp.status_code != 200:
                logger.error("Telegram sendPhoto failed: %s", resp.text)
