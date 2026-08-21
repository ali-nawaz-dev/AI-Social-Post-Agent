"""Client for sending publish requests to the local auth proxy."""

from __future__ import annotations

import logging
import uuid

import httpx

from app.config import settings
from app.models.post import GeneratedPost
from app.models.publish import PublishRequest, PublishResponse

logger = logging.getLogger(__name__)


async def send_publish_request(
    post: GeneratedPost,
    source_url: str | None = None,
    article_title: str | None = None,
) -> PublishResponse:
    """Send a publish request to the local auth proxy via the secure tunnel."""
    base_url = settings.proxy_base_url
    auth_token = settings.proxy_auth_token

    if not base_url:
        return PublishResponse(
            request_id="",
            success=False,
            platform=post.platform,
            error="Proxy not configured. Set PROXY_BASE_URL in .env to your Cloudflare Tunnel URL.",
        )

    request = PublishRequest(
        request_id=str(uuid.uuid4()),
        platform=post.platform,
        text=post.text,
        hashtags=post.hashtags,
        image_url=post.image_url or post.generated_image_url,
        is_thread=post.is_thread,
        thread_parts=post.thread_parts,
        content_format=post.content_format.value,
        source_url=source_url,
        article_title=article_title,
        slide_images=post.slide_images,
        video_url=post.video_url,
    )

    headers = {"Content-Type": "application/json"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    logger.info(
        "Publishing to %s via proxy (format=%s, request_id=%s)",
        post.platform.value, post.content_format.value, request.request_id,
    )

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{base_url}/publish",
                json=request.model_dump(),
                headers=headers,
            )
            resp.raise_for_status()
            return PublishResponse(**resp.json())
    except httpx.ConnectError:
        msg = f"Cannot reach the local auth proxy at {base_url}. Is it running?"
        logger.error(msg)
        return PublishResponse(
            request_id=request.request_id,
            success=False,
            platform=post.platform,
            error=msg,
        )
    except httpx.HTTPStatusError as e:
        msg = f"Proxy returned {e.response.status_code}: {e.response.text[:200]}"
        logger.error(msg)
        return PublishResponse(
            request_id=request.request_id,
            success=False,
            platform=post.platform,
            error=msg,
        )
    except Exception as e:
        logger.exception("Failed to send publish request")
        return PublishResponse(
            request_id=request.request_id,
            success=False,
            platform=post.platform,
            error=str(e),
        )
