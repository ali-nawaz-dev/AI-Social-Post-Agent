from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import datetime, timezone

import httpx
from fastapi import Request

from app.config import settings
from app.gateway.base import BaseMessenger
from app.models.message import Platform, UnifiedMessage
from app.models.post import PostResult

logger = logging.getLogger(__name__)

_API_BASE = "https://slack.com/api"


class SlackMessenger(BaseMessenger):
    def __init__(self) -> None:
        self._bot_token = settings.slack_bot_token or ""
        self._signing_secret = settings.slack_signing_secret or ""

    async def verify_webhook(self, request: Request) -> bool:
        """Verify Slack request signature (v0 scheme)."""
        if not self._signing_secret:
            return True

        timestamp = request.headers.get("X-Slack-Request-Timestamp", "")
        if abs(time.time() - int(timestamp)) > 300:
            return False

        body = (await request.body()).decode()
        sig_basestring = f"v0:{timestamp}:{body}"
        expected = (
            "v0="
            + hmac.HMAC(
                self._signing_secret.encode(),
                sig_basestring.encode(),
                hashlib.sha256,
            ).hexdigest()
        )
        actual = request.headers.get("X-Slack-Signature", "")
        return hmac.compare_digest(expected, actual)

    async def parse_message(self, payload: dict) -> UnifiedMessage | None:
        event = payload.get("event", {})
        if event.get("type") != "message" or event.get("subtype"):
            return None
        if event.get("bot_id"):
            return None

        return UnifiedMessage(
            platform=Platform.SLACK,
            chat_id=event["channel"],
            user_id=event.get("user", ""),
            text=event.get("text", ""),
            timestamp=datetime.fromtimestamp(
                float(event.get("ts", 0)), tz=timezone.utc
            ),
        )

    async def send_reply(self, chat_id: str, result: PostResult) -> None:
        for post in result.posts:
            blocks = self._format_blocks(post)
            await self._post_message(chat_id, blocks=blocks)

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._post_message(chat_id, text=text)

    def _format_blocks(self, post) -> list[dict]:
        header_text = f"*{post.platform.value.upper()} POST*"
        if post.is_thread and post.thread_parts:
            body = "\n\n".join(post.thread_parts)
        else:
            body = post.text
        tags = f"\n\n{' '.join(post.hashtags)}" if post.hashtags else ""

        blocks: list[dict] = [
            {"type": "header", "text": {"type": "plain_text", "text": header_text}},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": body + tags},
            },
        ]
        if post.image_url:
            blocks.append(
                {
                    "type": "image",
                    "image_url": post.image_url,
                    "alt_text": "Article image",
                }
            )
        return blocks

    async def _post_message(
        self,
        channel: str,
        text: str | None = None,
        blocks: list[dict] | None = None,
    ) -> None:
        headers = {"Authorization": f"Bearer {self._bot_token}"}
        payload: dict = {"channel": channel}
        if text:
            payload["text"] = text
        if blocks:
            payload["blocks"] = blocks
            if not text:
                payload["text"] = "Generated social post"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{_API_BASE}/chat.postMessage", json=payload, headers=headers
            )
            if resp.status_code != 200:
                logger.error("Slack postMessage failed: %s", resp.text)
