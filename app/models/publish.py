from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel

from app.models.post import SocialPlatform


class PublishAction(str, Enum):
    APPROVE = "approve"
    EDIT = "edit"
    CANCEL = "cancel"


class PublishRequest(BaseModel):
    """Sent from cloud service to local auth proxy."""

    request_id: str
    platform: SocialPlatform
    text: str
    hashtags: list[str] = []
    image_url: Optional[str] = None
    is_thread: bool = False
    thread_parts: list[str] = []
    content_format: str = "text_image"
    source_url: Optional[str] = None
    article_title: Optional[str] = None
    slide_images: list[str] = []
    video_url: Optional[str] = None


class PublishResponse(BaseModel):
    """Returned from local auth proxy to cloud service."""

    request_id: str
    success: bool
    platform: SocialPlatform
    post_url: Optional[str] = None
    error: Optional[str] = None
