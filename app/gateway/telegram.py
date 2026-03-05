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

    async def send_reply(self, chat_id: str, result: PostResult, post_ids: list[int] | None = None) -> None:
        for i, post in enumerate(result.posts):
            header = f"*{post.platform.value.upper()} POST*\n\n"
            if post.is_thread and post.thread_parts:
                body = "\n\n".join(post.thread_parts)
            else:
                body = post.text
            tags = f"\n\n{' '.join(post.hashtags)}" if post.hashtags else ""
            text = header + body + tags

            keyboard = None
            if post_ids and i < len(post_ids):
                pid = post_ids[i]
                keyboard = {
                    "inline_keyboard": [
                        [
                            {"text": f"Publish to {post.platform.value.capitalize()}", "callback_data": f"publish:{pid}"},
                            {"text": "Cancel", "callback_data": f"cancel:{pid}"},
                        ]
                    ]
                }

            await self._send_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)

            if post.image_url:
                await self._send_photo(chat_id, post.image_url)

    async def handle_callback(self, payload: dict) -> dict | None:
        """Handle Telegram callback_query from inline keyboard buttons."""
        cbq = payload.get("callback_query")
        if not cbq:
            return None

        data = cbq.get("data", "")
        chat_id = str(cbq["message"]["chat"]["id"])
        message_id = cbq["message"]["message_id"]
        callback_id = cbq["id"]

        parts = data.split(":")
        if len(parts) != 2:
            await self._answer_callback(callback_id, "Unknown action")
            return None

        action, post_id_str = parts
        try:
            post_id = int(post_id_str)
        except ValueError:
            await self._answer_callback(callback_id, "Invalid post")
            return None

        return {
            "action": action,
            "post_id": post_id,
            "chat_id": chat_id,
            "message_id": message_id,
            "callback_id": callback_id,
        }

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._send_message(chat_id, text)

    async def send_callback_result(self, callback_id: str, chat_id: str, message_id: int, text: str) -> None:
        await self._answer_callback(callback_id, text)
        await self._edit_reply_markup(chat_id, message_id)

    async def _send_message(
        self, chat_id: str, text: str, parse_mode: str | None = None, reply_markup: dict | None = None,
    ) -> None:
        payload: dict = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        if reply_markup:
            payload["reply_markup"] = reply_markup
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

    async def _answer_callback(self, callback_id: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{self._api}/answerCallbackQuery",
                json={"callback_query_id": callback_id, "text": text},
            )

    async def _edit_reply_markup(self, chat_id: str, message_id: int) -> None:
        """Remove inline keyboard after action is taken."""
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{self._api}/editMessageReplyMarkup",
                json={"chat_id": chat_id, "message_id": message_id, "reply_markup": {"inline_keyboard": []}},
            )
