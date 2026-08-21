"""LinkedIn posting via the Posts API (Community Management).

Supports text-only, single image, article share, and multi-image (slides) posts.
Uses the Images API for uploading media before creating posts.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import httpx

from proxy.oauth.linkedin import get_access_token, refresh_access_token

logger = logging.getLogger(__name__)

API_BASE = "https://api.linkedin.com"
API_VERSION = "202501"

_COMMON_HEADERS = {
    "LinkedIn-Version": API_VERSION,
    "X-Restli-Protocol-Version": "2.0.0",
}


def _auth_headers(token: str) -> dict:
    return {**_COMMON_HEADERS, "Authorization": f"Bearer {token}"}


async def _get_token() -> str:
    """Return a valid access token, refreshing if needed."""
    token = get_access_token()
    if token:
        return token
    refreshed = await refresh_access_token()
    if not refreshed:
        raise RuntimeError("No valid LinkedIn access token. Please re-authenticate at /oauth/linkedin")
    return refreshed["access_token"]


async def _get_person_urn(token: str) -> str:
    """Fetch the authenticated user's person URN."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{API_BASE}/v2/userinfo",
            headers=_auth_headers(token),
        )
        resp.raise_for_status()
        data = resp.json()
    return f"urn:li:person:{data['sub']}"


async def _upload_image(token: str, person_urn: str, image_bytes: bytes) -> str:
    """Upload an image via the Images API and return the image URN."""
    headers = {**_auth_headers(token), "Content-Type": "application/json"}

    init_body = {
        "initializeUploadRequest": {
            "owner": person_urn,
        }
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API_BASE}/rest/images?action=initializeUpload",
            json=init_body,
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()

    upload_url = data["value"]["uploadUrl"]
    image_urn = data["value"]["image"]

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.put(
            upload_url,
            content=image_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/octet-stream",
            },
        )
        resp.raise_for_status()

    logger.info("Uploaded image to LinkedIn: %s", image_urn)
    return image_urn


async def _download_image(url: str) -> bytes:
    """Download an image from a URL and return raw bytes."""
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.content


def _read_local_image(path: str) -> bytes:
    """Read an image from a local file path."""
    return Path(path).read_bytes()


def _build_post_payload(person_urn: str, text: str, content: dict | None = None) -> dict:
    """Build the standard post creation payload."""
    payload: dict = {
        "author": person_urn,
        "commentary": text,
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if content:
        payload["content"] = content
    return payload


async def _create_post(token: str, payload: dict) -> dict:
    """Send the POST request to create a LinkedIn post. Returns post_id and post_url."""
    headers = {**_auth_headers(token), "Content-Type": "application/json"}

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API_BASE}/rest/posts",
            json=payload,
            headers=headers,
        )
        resp.raise_for_status()

    post_id = resp.headers.get("x-restli-id", "")
    post_url = f"https://www.linkedin.com/feed/update/{post_id}" if post_id else None
    logger.info("Created LinkedIn post: %s", post_url)
    return {"post_id": post_id, "post_url": post_url}


async def post_text_only(text: str) -> dict:
    """Create a text-only LinkedIn post."""
    token = await _get_token()
    person_urn = await _get_person_urn(token)
    payload = _build_post_payload(person_urn, text)
    return await _create_post(token, payload)


async def post_with_image(
    text: str,
    image_url: str | None = None,
    image_path: str | None = None,
) -> dict:
    """Create a LinkedIn post with a single image (uploaded natively)."""
    token = await _get_token()
    person_urn = await _get_person_urn(token)

    if image_path:
        image_bytes = _read_local_image(image_path)
    elif image_url:
        image_bytes = await _download_image(image_url)
    else:
        return await post_text_only(text)

    image_urn = await _upload_image(token, person_urn, image_bytes)

    content = {"media": {"id": image_urn}}
    payload = _build_post_payload(person_urn, text, content=content)
    return await _create_post(token, payload)


async def post_article(
    text: str,
    source_url: str,
    article_title: str | None = None,
    article_description: str | None = None,
    thumbnail_url: str | None = None,
) -> dict:
    """Create a LinkedIn article-share post (link preview card)."""
    token = await _get_token()
    person_urn = await _get_person_urn(token)

    article: dict = {"source": source_url}
    if article_title:
        article["title"] = article_title[:200]
    if article_description:
        article["description"] = article_description[:256]

    if thumbnail_url:
        try:
            thumb_bytes = await _download_image(thumbnail_url)
            thumb_urn = await _upload_image(token, person_urn, thumb_bytes)
            article["thumbnail"] = thumb_urn
        except Exception:
            logger.warning("Failed to upload article thumbnail, posting without it")

    content = {"article": article}
    payload = _build_post_payload(person_urn, text, content=content)
    return await _create_post(token, payload)


async def post_multi_image(
    text: str,
    image_sources: list[str],
) -> dict:
    """Create a LinkedIn multi-image post (for slides/carousel).

    image_sources can be URLs (http/https) or local file paths.
    Minimum 2 images, maximum 20.
    """
    token = await _get_token()
    person_urn = await _get_person_urn(token)

    image_urns: list[str] = []
    for i, src in enumerate(image_sources[:20]):
        try:
            if src.startswith(("http://", "https://")):
                img_bytes = await _download_image(src)
            else:
                img_bytes = _read_local_image(src)
            urn = await _upload_image(token, person_urn, img_bytes)
            image_urns.append(urn)
        except Exception:
            logger.warning("Failed to upload slide image %d (%s), skipping", i + 1, src)

    if len(image_urns) < 2:
        logger.warning("Need at least 2 images for multi-image post, falling back to single image")
        if image_urns:
            content = {"media": {"id": image_urns[0]}}
            payload = _build_post_payload(person_urn, text, content=content)
            return await _create_post(token, payload)
        return await post_text_only(text)

    images = [{"id": urn, "altText": f"Slide {i + 1}"} for i, urn in enumerate(image_urns)]
    content = {"multiImage": {"images": images}}
    payload = _build_post_payload(person_urn, text, content=content)
    return await _create_post(token, payload)


# Legacy compat — kept for the proxy /publish endpoint
async def post_to_linkedin(
    text: str,
    image_url: str | None = None,
    content_format: str = "text_image",
    source_url: str | None = None,
    article_title: str | None = None,
    slide_images: list[str] | None = None,
    video_url: str | None = None,
) -> dict:
    """High-level entry point that routes to the right posting method."""

    if content_format == "text_only":
        return await post_text_only(text)

    if content_format == "slides" and slide_images and len(slide_images) >= 2:
        return await post_multi_image(text, slide_images)

    if content_format == "text_video" and (video_url or source_url):
        return await post_article(
            text,
            source_url=video_url or source_url,
            article_title=article_title,
            thumbnail_url=image_url,
        )

    if image_url:
        return await post_with_image(text, image_url=image_url)

    if source_url:
        return await post_article(text, source_url=source_url, article_title=article_title)

    return await post_text_only(text)
