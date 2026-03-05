from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel


class SocialPlatform(str, Enum):
    LINKEDIN = "linkedin"
    X = "x"


class GeneratedPost(BaseModel):
    """A single generated social-media post."""

    platform: SocialPlatform
    text: str
    hashtags: list[str] = []
    is_thread: bool = False
    thread_parts: list[str] = []
    image_url: Optional[str] = None
    generated_image_url: Optional[str] = None


class PostResult(BaseModel):
    """The full result returned to the user for a single URL."""

    source_url: str
    article_title: str
    posts: list[GeneratedPost] = []
    article_image: Optional[str] = None
    generated_image: Optional[str] = None
