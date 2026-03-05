from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, HttpUrl


class Platform(str, Enum):
    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    SLACK = "slack"
    IMESSAGE = "imessage"


class UnifiedMessage(BaseModel):
    """Platform-agnostic incoming message."""

    platform: Platform
    chat_id: str
    user_id: str
    text: str
    url: Optional[HttpUrl] = None
    timestamp: datetime = datetime.now()

    def extract_url(self) -> Optional[str]:
        """Pull the first http(s) URL out of the message text."""
        if self.url:
            return str(self.url)
        import re

        match = re.search(r"https?://[^\s<>\"]+", self.text)
        return match.group(0) if match else None


class ArticleContent(BaseModel):
    """Structured content extracted from a public URL."""

    url: str
    title: str
    author: Optional[str] = None
    text: str
    summary: str
    publish_date: Optional[str] = None
    og_image: Optional[str] = None
    images: list[str] = []
    raw_html: Optional[str] = None
