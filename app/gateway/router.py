"""Webhook route registration for all messaging platforms."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import log_audit, save_post
from app.models.post import PostResult

logger = logging.getLogger(__name__)


async def _persist_result(result: PostResult) -> None:
    """Save every generated post to the database."""
    for post in result.posts:
        await save_post(
            source_url=result.source_url,
            article_title=result.article_title,
            platform=post.platform.value,
            post_text=post.text,
            hashtags=post.hashtags,
            article_image=result.article_image,
        )
    await log_audit("generate_webhook", details=result.source_url, success=True)


def register_routes(app: FastAPI) -> None:
    """Register webhook endpoints for each configured messaging platform."""

    @app.post("/webhook/telegram")
    async def telegram_webhook(request: Request) -> JSONResponse:
        from app.gateway.telegram import TelegramMessenger

        messenger = TelegramMessenger()
        payload = await request.json()

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                await _persist_result(result)
                await messenger.send_reply(message.chat_id, result)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Please send me a public URL and I'll generate social posts for you.",
                )
        return JSONResponse({"ok": True})

    @app.post("/webhook/whatsapp")
    async def whatsapp_webhook(request: Request) -> JSONResponse:
        from app.gateway.whatsapp import WhatsAppMessenger

        messenger = WhatsAppMessenger()
        payload = await request.json()

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                await _persist_result(result)
                await messenger.send_reply(message.chat_id, result)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Please send me a public URL and I'll generate social posts for you.",
                )
        return JSONResponse({"ok": True})

    @app.get("/webhook/whatsapp")
    async def whatsapp_verify(request: Request) -> JSONResponse:
        """WhatsApp webhook verification challenge."""
        mode = request.query_params.get("hub.mode")
        token = request.query_params.get("hub.verify_token")
        challenge = request.query_params.get("hub.challenge")

        if mode == "subscribe" and token == settings.whatsapp_verify_token:
            return JSONResponse(int(challenge))
        return JSONResponse({"error": "forbidden"}, status_code=403)

    @app.post("/webhook/slack")
    async def slack_webhook(request: Request) -> JSONResponse:
        from app.gateway.slack import SlackMessenger

        messenger = SlackMessenger()
        payload = await request.json()

        if payload.get("type") == "url_verification":
            return JSONResponse({"challenge": payload["challenge"]})

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                await _persist_result(result)
                await messenger.send_reply(message.chat_id, result)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Please send me a public URL and I'll generate social posts for you.",
                )
        return JSONResponse({"ok": True})

    @app.post("/webhook/imessage")
    async def imessage_webhook(request: Request) -> JSONResponse:
        from app.gateway.imessage import IMessageMessenger

        messenger = IMessageMessenger()
        payload = await request.json()

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                await _persist_result(result)
                await messenger.send_reply(message.chat_id, result)
        return JSONResponse({"ok": True})
