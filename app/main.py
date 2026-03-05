from __future__ import annotations

import logging

from fastapi import FastAPI

from app.gateway.router import register_routes
from app.middleware import RateLimitMiddleware, RequestLoggingMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="AI Social Post Agent",
    version="0.1.0",
    description="Generate platform-specific social posts from public URLs",
)

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests=30, window=60)

register_routes(app)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
