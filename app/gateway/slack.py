from __future__ import annotations

import hashlib
import hmac
import json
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

    async def send_reply(self, chat_id: str, result: PostResult, post_ids: list[int] | None = None) -> None:
        for i, post in enumerate(result.posts):
            pid = post_ids[i] if post_ids and i < len(post_ids) else None
            blocks = self._format_blocks(post, pid)
            await self._post_message(chat_id, blocks=blocks)

    async def handle_callback(self, payload: dict) -> dict | None:
        """Handle Slack block_actions interaction."""
        actions = payload.get("actions", [])
        if not actions:
            return None

        action = actions[0]
        action_id = action.get("action_id", "")
        channel = payload.get("channel", {}).get("id", "")
        message_ts = payload.get("message", {}).get("ts", "")

        parts = action_id.split(":")
        if len(parts) != 2:
            return None

        act, post_id_str = parts
        try:
            post_id = int(post_id_str)
        except ValueError:
            return None

        return {
            "action": act,
            "post_id": post_id,
            "chat_id": channel,
            "message_ts": message_ts,
            "response_url": payload.get("response_url"),
        }

    async def send_text(self, chat_id: str, text: str) -> None:
        await self._post_message(chat_id, text=text)

    async def update_message(self, channel: str, ts: str, text: str) -> None:
        """Update an existing Slack message (e.g. to remove buttons)."""
        headers = {"Authorization": f"Bearer {self._bot_token}"}
        payload = {"channel": channel, "ts": ts, "text": text, "blocks": []}
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"{_API_BASE}/chat.update", json=payload, headers=headers)

    def _format_blocks(self, post, post_id: int | None = None) -> list[dict]:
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

        if post_id is not None:
            blocks.append({
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": f"Publish to {post.platform.value.capitalize()}"},
                        "style": "primary",
                        "action_id": f"publish:{post_id}",
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Cancel"},
                        "style": "danger",
                        "action_id": f"cancel:{post_id}",
                    },
                ],
            })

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
