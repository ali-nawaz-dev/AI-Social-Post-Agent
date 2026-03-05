from __future__ import annotations

from abc import ABC, abstractmethod

from fastapi import Request

from app.models.message import UnifiedMessage
from app.models.post import PostResult


class BaseMessenger(ABC):
    """Abstract interface for messaging platform integrations."""

    @abstractmethod
    async def verify_webhook(self, request: Request) -> bool:
        """Validate that the incoming webhook is authentic."""
        ...

    @abstractmethod
    async def parse_message(self, payload: dict) -> UnifiedMessage | None:
        """Parse a platform-specific payload into a UnifiedMessage."""
        ...

    @abstractmethod
    async def send_reply(self, chat_id: str, result: PostResult, post_ids: list[int] | None = None) -> None:
        """Send a generated post result back to the user with optional approve buttons."""
        ...

    async def send_text(self, chat_id: str, text: str) -> None:
        """Send a plain text message."""
        ...

    async def handle_callback(self, payload: dict) -> dict | None:
        """Handle an interactive callback (button press). Returns action info or None."""
        return None
