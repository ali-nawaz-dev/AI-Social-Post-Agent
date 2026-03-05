"""Client for sending publish requests to the local auth proxy."""

from __future__ import annotations

import logging
import uuid

import httpx

from app.config import settings
from app.models.post import GeneratedPost
from app.models.publish import PublishRequest, PublishResponse

logger = logging.getLogger(__name__)


async def send_publish_request(post: GeneratedPost) -> PublishResponse:
    """Send a publish request to the local auth proxy via the secure tunnel."""
    base_url = settings.proxy_base_url
    auth_token = settings.proxy_auth_token

    if not base_url:
        return PublishResponse(
            request_id="",
            success=False,
            platform=post.platform,
            error="Proxy base URL not configured",
        )

    request = PublishRequest(
        request_id=str(uuid.uuid4()),
        platform=post.platform,
        text=post.text,
        hashtags=post.hashtags,
        image_url=post.image_url or post.generated_image_url,
        is_thread=post.is_thread,
        thread_parts=post.thread_parts,
    )

    headers = {}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{base_url}/publish",
                json=request.model_dump(),
                headers=headers,
            )
            resp.raise_for_status()
            return PublishResponse(**resp.json())
    except Exception as e:
        logger.exception("Failed to send publish request")
        return PublishResponse(
            request_id=request.request_id,
            success=False,
            platform=post.platform,
            error=str(e),
        )
