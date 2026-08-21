"""Local auth proxy: receives publish requests and posts to social platforms."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from proxy.config import proxy_settings
from proxy.oauth import linkedin as linkedin_oauth
from proxy.oauth import twitter as twitter_oauth
from proxy.publisher.linkedin import post_to_linkedin
from proxy.publisher.twitter import post_thread, post_tweet
from proxy.store import TokenStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="AI Social Post Agent - Local Auth Proxy", version="0.1.0")

_audit_log: list[dict] = []


def verify_auth(request: Request) -> None:
    """Verify the shared auth token from the cloud service."""
    if not proxy_settings.auth_token:
        return
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {proxy_settings.auth_token}":
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
async def health() -> dict:
    store = TokenStore()
    platforms = store.list_platforms()
    return {"status": "ok", "authenticated_platforms": platforms}


# ── OAuth flows ──────────────────────────────────────────


@app.get("/oauth/linkedin")
async def linkedin_auth() -> HTMLResponse:
    url = linkedin_oauth.get_auth_url()
    return HTMLResponse(
        f'<html><body><h2>LinkedIn OAuth</h2>'
        f'<a href="{url}">Click to authenticate with LinkedIn</a>'
        f'</body></html>'
    )


@app.get("/oauth/linkedin/callback")
async def linkedin_callback(code: str, state: str) -> dict:
    tokens = await linkedin_oauth.exchange_code(code, state)
    return {"status": "success", "platform": "linkedin", "expires_in": tokens.get("expires_in")}


@app.get("/oauth/twitter")
async def twitter_auth() -> HTMLResponse:
    url = twitter_oauth.get_auth_url()
    return HTMLResponse(
        f'<html><body><h2>X / Twitter OAuth</h2>'
        f'<a href="{url}">Click to authenticate with X</a>'
        f'</body></html>'
    )


@app.get("/oauth/twitter/callback")
async def twitter_callback(code: str, state: str) -> dict:
    tokens = await twitter_oauth.exchange_code(code, state)
    return {"status": "success", "platform": "twitter", "expires_in": tokens.get("expires_in")}


# ── Publish endpoint ─────────────────────────────────────


@app.post("/publish", dependencies=[Depends(verify_auth)])
async def publish(request: Request) -> dict:
    """Receive a publish request from the cloud service and post to the target platform."""
    body = await request.json()
    platform = body.get("platform", "")
    text = body.get("text", "")
    hashtags = body.get("hashtags", [])
    image_url = body.get("image_url")
    is_thread = body.get("is_thread", False)
    thread_parts = body.get("thread_parts", [])
    request_id = body.get("request_id", "")
    content_format = body.get("content_format", "text_image")
    source_url = body.get("source_url")
    article_title = body.get("article_title")
    slide_images = body.get("slide_images", [])
    video_url = body.get("video_url")

    full_text = text
    if hashtags:
        full_text += "\n\n" + " ".join(hashtags)

    logger.info(
        "Publish request: platform=%s format=%s request_id=%s",
        platform, content_format, request_id,
    )

    try:
        if platform == "linkedin":
            result = await post_to_linkedin(
                full_text,
                image_url=image_url,
                content_format=content_format,
                source_url=source_url,
                article_title=article_title,
                slide_images=slide_images,
                video_url=video_url,
            )
            post_url = result.get("post_url")
        elif platform == "x":
            if is_thread and thread_parts:
                parts_with_tags = thread_parts.copy()
                if hashtags:
                    parts_with_tags[-1] += "\n\n" + " ".join(hashtags)
                results = await post_thread(parts_with_tags)
                post_url = results[0].get("tweet_url") if results else None
            else:
                result = await post_tweet(full_text)
                post_url = result.get("tweet_url")
        else:
            raise ValueError(f"Unsupported platform: {platform}")

        _log_audit(request_id, platform, success=True, post_url=post_url)

        return {
            "request_id": request_id,
            "success": True,
            "platform": platform,
            "post_url": post_url,
        }

    except Exception as e:
        logger.exception("Publish failed for %s", platform)
        _log_audit(request_id, platform, success=False, error=str(e))
        return {
            "request_id": request_id,
            "success": False,
            "platform": platform,
            "error": str(e),
        }


@app.get("/audit")
async def get_audit_log() -> list[dict]:
    """Return the local audit log of publish actions."""
    return _audit_log[-100:]


def _log_audit(
    request_id: str,
    platform: str,
    success: bool,
    post_url: str | None = None,
    error: str | None = None,
) -> None:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "platform": platform,
        "success": success,
        "post_url": post_url,
        "error": error,
    }
    _audit_log.append(entry)
    logger.info("Audit: %s", entry)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=proxy_settings.proxy_port)
