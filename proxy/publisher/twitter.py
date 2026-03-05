"""X/Twitter posting via API v2."""

from __future__ import annotations

import logging

import httpx

from proxy.oauth.twitter import get_access_token, refresh_access_token

logger = logging.getLogger(__name__)

TWEETS_URL = "https://api.twitter.com/2/tweets"


async def post_tweet(
    text: str,
    reply_to: str | None = None,
) -> dict:
    """Post a single tweet. Returns tweet id and URL."""
    token = get_access_token()
    if not token:
        refreshed = await refresh_access_token()
        if not refreshed:
            raise RuntimeError("No valid Twitter access token. Please re-authenticate.")
        token = refreshed["access_token"]

    payload: dict = {"text": text}
    if reply_to:
        payload["reply"] = {"in_reply_to_tweet_id": reply_to}

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            TWEETS_URL,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data = resp.json()

    tweet_id = data["data"]["id"]
    tweet_url = f"https://twitter.com/i/web/status/{tweet_id}"
    logger.info("Posted tweet: %s", tweet_url)
    return {"tweet_id": tweet_id, "tweet_url": tweet_url}


async def post_thread(parts: list[str]) -> list[dict]:
    """Post a thread of tweets. Returns list of tweet ids and URLs."""
    results = []
    previous_id: str | None = None
    for part in parts:
        result = await post_tweet(part, reply_to=previous_id)
        results.append(result)
        previous_id = result["tweet_id"]
    return results
