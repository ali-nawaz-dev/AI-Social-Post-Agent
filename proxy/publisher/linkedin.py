"""LinkedIn posting via REST API v2."""

from __future__ import annotations

import logging

import httpx

from proxy.oauth.linkedin import get_access_token, refresh_access_token

logger = logging.getLogger(__name__)

API_BASE = "https://api.linkedin.com/v2"


async def post_to_linkedin(
    text: str,
    image_url: str | None = None,
) -> dict:
    """Create a share post on LinkedIn."""
    token = get_access_token()
    if not token:
        refreshed = await refresh_access_token()
        if not refreshed:
            raise RuntimeError("No valid LinkedIn access token. Please re-authenticate.")
        token = refreshed["access_token"]

    person_urn = await _get_person_urn(token)

    payload: dict = {
        "author": person_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }

    if image_url:
        payload["specificContent"]["com.linkedin.ugc.ShareContent"][
            "shareMediaCategory"
        ] = "ARTICLE"
        payload["specificContent"]["com.linkedin.ugc.ShareContent"]["media"] = [
            {
                "status": "READY",
                "originalUrl": image_url,
            }
        ]

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API_BASE}/ugcPosts",
            json=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "X-Restli-Protocol-Version": "2.0.0",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    post_id = data.get("id", "")
    post_url = f"https://www.linkedin.com/feed/update/{post_id}" if post_id else None
    logger.info("Posted to LinkedIn: %s", post_url)
    return {"post_id": post_id, "post_url": post_url}


async def _get_person_urn(token: str) -> str:
    """Fetch the authenticated user's URN."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{API_BASE}/userinfo",
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data = resp.json()
    return f"urn:li:person:{data['sub']}"
