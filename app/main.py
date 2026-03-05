from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.dashboard.routes import router as dashboard_router
from app.db import init_db
from app.gateway.router import register_routes
from app.middleware import RateLimitMiddleware, RequestLoggingMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="AI Social Post Agent",
    version="0.1.0",
    description="Generate platform-specific social posts from public URLs",
    lifespan=lifespan,
)

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests=30, window=60)

register_routes(app)
app.include_router(dashboard_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


class TestRequest(BaseModel):
    url: str
    platforms: Optional[list[str]] = None
    generate_image: bool = False


@app.post("/test")
async def test_generate(req: TestRequest):
    """Direct HTTP endpoint for testing -- no messaging platform needed.

    Send a JSON body like: {"url": "https://example.com/article"}
    Optionally: {"url": "...", "platforms": ["linkedin"], "generate_image": true}
    """
    from app.models.post import SocialPlatform
    from app.pipeline import generate_posts_from_url

    platforms = None
    if req.platforms:
        platforms = [SocialPlatform(p) for p in req.platforms]

    try:
        result = await generate_posts_from_url(
            req.url, platforms=platforms, generate_image=req.generate_image
        )
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.exception("Pipeline failed for %s", req.url)
        error_type = type(e).__name__
        hint = ""
        error_msg = str(e)
        if "AuthenticationError" in error_type or "api_key" in error_msg.lower():
            hint = "Check your OPENAI_API_KEY or ANTHROPIC_API_KEY in .env"
        elif "SSL" in error_msg or "certificate" in error_msg.lower():
            hint = "SSL certificate issue -- see docs/LOCAL_TESTING.md troubleshooting"
        elif "ConnectError" in error_type or "timeout" in error_msg.lower():
            hint = "Could not reach the URL -- check that it is publicly accessible"
        return JSONResponse(
            status_code=502,
            content={"error": error_type, "message": error_msg, "hint": hint},
        )

    return {
        "article_title": result.article_title,
        "source_url": result.source_url,
        "article_image": result.article_image,
        "generated_image": result.generated_image,
        "posts": [
            {
                "platform": post.platform.value,
                "text": post.text,
                "hashtags": post.hashtags,
                "is_thread": post.is_thread,
                "thread_parts": post.thread_parts,
                "image_url": post.image_url,
            }
            for post in result.posts
        ],
    }
