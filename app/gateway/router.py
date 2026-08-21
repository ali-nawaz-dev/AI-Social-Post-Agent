"""Webhook route registration for all messaging platforms."""

from __future__ import annotations

import json
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import get_post, log_audit, save_post, update_post_status
from app.models.post import PostResult

logger = logging.getLogger(__name__)


async def _persist_result(result: PostResult) -> list[int]:
    """Save every generated post to the database. Returns list of post IDs."""
    post_ids: list[int] = []
    for post in result.posts:
        pid = await save_post(
            source_url=result.source_url,
            article_title=result.article_title,
            platform=post.platform.value,
            post_text=post.text,
            hashtags=post.hashtags,
            article_image=result.article_image,
            content_format=post.content_format.value,
            slide_images=post.slide_images,
            video_url=post.video_url,
        )
        post_ids.append(pid)
    await log_audit("generate_webhook", details=result.source_url, success=True)
    return post_ids


async def _handle_publish_action(action: str, post_id: int, chat_id: str, messenger) -> str:
    """Process a publish or cancel action from an in-chat button press."""
    post = await get_post(post_id)
    if not post:
        return "Post not found"

    if action == "cancel":
        await update_post_status(post_id, "cancelled")
        await log_audit("cancel_chat", details=f"post_id={post_id}", success=True)
        return "Post cancelled."

    if action == "publish":
        from app.models.post import ContentFormat, GeneratedPost, SocialPlatform
        from app.publisher.proxy_client import send_publish_request

        try:
            fmt = ContentFormat(post.get("content_format", "text_image"))
        except ValueError:
            fmt = ContentFormat.TEXT_IMAGE

        generated = GeneratedPost(
            platform=SocialPlatform(post["platform"]),
            content_format=fmt,
            text=post["post_text"],
            hashtags=post.get("hashtags", []),
            image_url=post.get("article_image"),
            slide_images=post.get("slide_images", []),
            video_url=post.get("video_url"),
        )

        pub_result = await send_publish_request(
            generated,
            source_url=post.get("source_url"),
            article_title=post.get("article_title"),
        )
        if pub_result.success:
            await update_post_status(post_id, "published", publish_url=pub_result.post_url)
            await log_audit("publish_chat", platform=post["platform"], success=True, details=pub_result.post_url)
            url_msg = f"\n{pub_result.post_url}" if pub_result.post_url else ""
            return f"Published to {post['platform'].capitalize()}!{url_msg}"
        else:
            await update_post_status(post_id, "failed", error=pub_result.error)
            await log_audit("publish_chat", platform=post["platform"], success=False, details=pub_result.error)
            return f"Publish failed: {pub_result.error}"

    return "Unknown action"


def register_routes(app: FastAPI) -> None:
    """Register webhook endpoints for each configured messaging platform."""

    # ── Telegram ─────────────────────────────────────────

    @app.post("/webhook/telegram")
    async def telegram_webhook(request: Request) -> JSONResponse:
        from app.gateway.telegram import TelegramMessenger

        messenger = TelegramMessenger()
        payload = await request.json()

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        # Handle button callbacks
        if "callback_query" in payload:
            cb = await messenger.handle_callback(payload)
            if cb:
                result_text = await _handle_publish_action(cb["action"], cb["post_id"], cb["chat_id"], messenger)
                await messenger.send_callback_result(cb["callback_id"], cb["chat_id"], cb["message_id"], result_text)
                await messenger.send_text(cb["chat_id"], result_text)
            return JSONResponse({"ok": True})

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                post_ids = await _persist_result(result)
                await messenger.send_reply(message.chat_id, result, post_ids=post_ids)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Send me a public URL and I'll generate social posts for LinkedIn and X.",
                )
        return JSONResponse({"ok": True})

    # ── WhatsApp ─────────────────────────────────────────

    @app.post("/webhook/whatsapp")
    async def whatsapp_webhook(request: Request) -> JSONResponse:
        from app.gateway.whatsapp import WhatsAppMessenger

        messenger = WhatsAppMessenger()
        payload = await request.json()

        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        # Check for interactive button reply
        cb = await messenger.handle_callback(payload)
        if cb:
            result_text = await _handle_publish_action(cb["action"], cb["post_id"], cb["chat_id"], messenger)
            await messenger.send_text(cb["chat_id"], result_text)
            return JSONResponse({"ok": True})

        message = await messenger.parse_message(payload)
        if message:
            url = message.extract_url()
            if url:
                from app.pipeline import generate_posts_from_url

                result = await generate_posts_from_url(url)
                post_ids = await _persist_result(result)
                await messenger.send_reply(message.chat_id, result, post_ids=post_ids)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Send me a public URL and I'll generate social posts for LinkedIn and X.",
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

    # ── Slack ────────────────────────────────────────────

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
                post_ids = await _persist_result(result)
                await messenger.send_reply(message.chat_id, result, post_ids=post_ids)
            else:
                await messenger.send_text(
                    message.chat_id,
                    "Send me a public URL and I'll generate social posts for LinkedIn and X.",
                )
        return JSONResponse({"ok": True})

    @app.post("/webhook/slack/actions")
    async def slack_actions(request: Request) -> JSONResponse:
        """Handle Slack interactive component callbacks (button presses)."""
        from app.gateway.slack import SlackMessenger

        form = await request.form()
        raw = form.get("payload", "")
        if not raw:
            return JSONResponse({"ok": False}, status_code=400)

        payload = json.loads(raw)
        messenger = SlackMessenger()
        cb = await messenger.handle_callback(payload)
        if cb:
            result_text = await _handle_publish_action(cb["action"], cb["post_id"], cb["chat_id"], messenger)
            if cb.get("message_ts"):
                await messenger.update_message(cb["chat_id"], cb["message_ts"], result_text)
            else:
                await messenger.send_text(cb["chat_id"], result_text)
        return JSONResponse({"ok": True})

    # ── iMessage ─────────────────────────────────────────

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
                post_ids = await _persist_result(result)

                posts_data = []
                for i, post in enumerate(result.posts):
                    posts_data.append({
                        "platform": post.platform.value,
                        "text": post.text,
                        "hashtags": post.hashtags,
                        "image_url": post.image_url,
                        "post_id": post_ids[i] if i < len(post_ids) else None,
                        "approve_url": f"/webhook/imessage/approve/{post_ids[i]}" if i < len(post_ids) else None,
                    })

                return JSONResponse({
                    "article_title": result.article_title,
                    "posts": posts_data,
                })
        return JSONResponse({"ok": True})

    @app.post("/webhook/imessage/approve/{post_id}")
    async def imessage_approve(request: Request, post_id: int) -> JSONResponse:
        """Approve and publish a post from iMessage shortcut."""
        from app.gateway.imessage import IMessageMessenger

        messenger = IMessageMessenger()
        if not await messenger.verify_webhook(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        result_text = await _handle_publish_action("publish", post_id, "imessage", messenger)
        return JSONResponse({"result": result_text})
