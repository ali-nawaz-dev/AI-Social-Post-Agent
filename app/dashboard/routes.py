"""Dashboard page routes (Jinja2 + HTMX)."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import httpx
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.dashboard.auth import (
    clear_session,
    create_session,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from app.db import (
    count_posts,
    create_user,
    get_post,
    get_user_by_email,
    list_audit,
    list_posts,
    log_audit,
    posts_by_platform,
    posts_by_status,
    posts_per_day,
    save_post,
    top_domains,
    update_post_status,
    update_post_text,
)

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))

router = APIRouter(prefix="/dashboard")

PER_PAGE = 20


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


# ── Auth ─────────────────────────────────────────────────


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    user = await get_current_user(request)
    if user:
        return _redirect("/dashboard/")
    return templates.TemplateResponse("login.html", {"request": request})


@router.post("/login")
async def login_submit(request: Request, email: str = Form(...), password: str = Form(...)):
    user = await get_user_by_email(email)
    if not user or not verify_password(password, user["password_hash"]):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid email or password", "email": email},
        )
    response = _redirect("/dashboard/")
    create_session(response, user["id"])
    await log_audit("login", user_id=user["id"], success=True)
    return response


@router.get("/logout")
async def logout(request: Request):
    user = await get_current_user(request)
    if user:
        await log_audit("logout", user_id=user["id"], success=True)
    response = _redirect("/dashboard/login")
    clear_session(response)
    return response


# ── Middleware-style auth guard ───────────────────────────


async def _guard(request: Request) -> dict | None:
    """Return user dict or None. If None, caller should redirect to login."""
    return await get_current_user(request)


def _ctx(request: Request, user: dict, active: str, **extra) -> dict:
    """Build template context with common fields."""
    return {"request": request, "user": user, "active": active, **extra}


# ── Home ─────────────────────────────────────────────────


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    uid = user["id"] if user["role"] != "admin" else None

    today = await count_posts(user_id=uid, status=None)
    week = today
    published = await count_posts(user_id=uid, status="published")
    total = await count_posts(user_id=uid)
    success_rate = round((published / total * 100) if total else 0)

    recent = await list_posts(user_id=uid, limit=5)

    stats = {"today": today, "week": week, "published": published, "success_rate": success_rate}

    from app.llm.model_selector import get_all_recommendations, get_available_models

    return templates.TemplateResponse(
        "home.html",
        _ctx(
            request, user, "home",
            stats=stats,
            recent_posts=recent,
            model_recommendations=get_all_recommendations(),
            model_catalog=get_available_models(),
            active_provider=settings.llm_provider.value,
        ),
    )


@router.post("/generate", response_class=HTMLResponse)
async def generate(
    request: Request,
    url: str = Form(...),
    linkedin: str = Form(None),
    x: str = Form(None),
    content_format: str = Form("text_image"),
    model_override: str = Form(""),
):
    user = await _guard(request)
    if not user:
        return HTMLResponse("<p class='text-red-500 text-sm'>Not authenticated</p>", status_code=401)

    from app.models.post import ContentFormat, SocialPlatform
    from app.pipeline import generate_posts_from_url

    platforms = []
    if linkedin:
        platforms.append(SocialPlatform.LINKEDIN)
    if x:
        platforms.append(SocialPlatform.X)
    if not platforms:
        platforms = [SocialPlatform.LINKEDIN, SocialPlatform.X]

    try:
        fmt = ContentFormat(content_format)
    except ValueError:
        fmt = ContentFormat.TEXT_IMAGE

    model = model_override.strip() if model_override else None

    try:
        result = await generate_posts_from_url(url, platforms=platforms, content_format=fmt, model_override=model)
    except Exception as e:
        logger.exception("Generate failed for %s", url)
        return templates.TemplateResponse("_generate_result.html", {"request": request, "error": str(e)})

    saved_posts = []
    for post in result.posts:
        post_id = await save_post(
            source_url=result.source_url,
            article_title=result.article_title,
            platform=post.platform.value,
            post_text=post.text,
            hashtags=post.hashtags,
            article_image=result.article_image,
            user_id=user["id"],
            content_format=post.content_format.value,
            slide_images=post.slide_images,
            video_url=post.video_url,
        )
        saved = await get_post(post_id)
        saved_posts.append(saved)
        await log_audit("generate", platform=post.platform.value, user_id=user["id"], success=True, details=f"{url} format={content_format}")

    return templates.TemplateResponse("_generate_result.html", {"request": request, "posts": saved_posts, "warnings": result.warnings})


@router.post("/simulate-channel", response_class=HTMLResponse)
async def simulate_channel(request: Request, channel: str = Form(...), url: str = Form(...)):
    """Simulate a message arriving from a specific input channel."""
    user = await _guard(request)
    if not user:
        return HTMLResponse("<p class='text-red-500 text-sm'>Not authenticated</p>", status_code=401)

    from app.models.post import SocialPlatform
    from app.pipeline import generate_posts_from_url

    try:
        result = await generate_posts_from_url(url, platforms=[SocialPlatform.LINKEDIN, SocialPlatform.X])
    except Exception as e:
        logger.exception("Simulate %s failed for %s", channel, url)
        return templates.TemplateResponse("_simulate_result.html", {"request": request, "error": str(e), "channel": channel})

    saved_posts = []
    for post in result.posts:
        post_id = await save_post(
            source_url=result.source_url,
            article_title=result.article_title,
            platform=post.platform.value,
            post_text=post.text,
            hashtags=post.hashtags,
            article_image=result.article_image,
            user_id=user["id"],
        )
        saved = await get_post(post_id)
        saved_posts.append(saved)
    await log_audit(f"simulate_{channel}", user_id=user["id"], success=True, details=url)

    return templates.TemplateResponse("_simulate_result.html", {"request": request, "posts": saved_posts, "channel": channel})


# ── History ──────────────────────────────────────────────


@router.get("/history", response_class=HTMLResponse)
async def history(request: Request):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    uid = user["id"] if user["role"] != "admin" else None
    params = request.query_params
    platform = params.get("platform") or None
    status = params.get("status") or None
    search = params.get("search") or None
    page = int(params.get("page", 1))

    total = await count_posts(user_id=uid, platform=platform, status=status)
    total_pages = max(1, math.ceil(total / PER_PAGE))
    posts = await list_posts(user_id=uid, platform=platform, status=status, search=search, limit=PER_PAGE, offset=(page - 1) * PER_PAGE)

    return templates.TemplateResponse(
        "history.html",
        _ctx(request, user, "history", posts=posts, page=page, total_pages=total_pages, platform=platform, status=status, search=search),
    )


# ── Preview ──────────────────────────────────────────────


@router.get("/preview/{post_id}", response_class=HTMLResponse)
async def preview(request: Request, post_id: int):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    post = await get_post(post_id)
    if not post:
        return _redirect("/dashboard/history")

    if user["role"] != "admin" and post.get("user_id") != user["id"]:
        return _redirect("/dashboard/history")

    return templates.TemplateResponse("preview.html", _ctx(request, user, "history", post=post))


@router.post("/preview/{post_id}/edit")
async def preview_edit(request: Request, post_id: int, post_text: str = Form(...)):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    await update_post_text(post_id, post_text)
    await log_audit("edit_post", user_id=user["id"], success=True, details=f"post_id={post_id}")
    return _redirect(f"/dashboard/preview/{post_id}")


@router.post("/preview/{post_id}/approve")
async def preview_approve(request: Request, post_id: int):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    post = await get_post(post_id)
    if not post:
        return _redirect("/dashboard/history")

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

    result = await send_publish_request(
        generated,
        source_url=post.get("source_url"),
        article_title=post.get("article_title"),
    )
    if result.success:
        await update_post_status(post_id, "published", publish_url=result.post_url)
        await log_audit("publish", platform=post["platform"], user_id=user["id"], success=True, details=result.post_url)
    else:
        await update_post_status(post_id, "failed", error=result.error)
        await log_audit("publish", platform=post["platform"], user_id=user["id"], success=False, details=result.error)

    return _redirect(f"/dashboard/preview/{post_id}")


@router.post("/preview/{post_id}/cancel")
async def preview_cancel(request: Request, post_id: int):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    await update_post_status(post_id, "cancelled")
    await log_audit("cancel_post", user_id=user["id"], success=True, details=f"post_id={post_id}")
    return _redirect("/dashboard/history")


# ── Analytics ────────────────────────────────────────────


@router.get("/analytics", response_class=HTMLResponse)
async def analytics(request: Request):
    user = await _guard(request)
    if not user:
        return _redirect("/dashboard/login")

    uid = user["id"] if user["role"] != "admin" else None

    daily = await posts_per_day(user_id=uid)
    by_platform = await posts_by_platform(user_id=uid)
    by_status = await posts_by_status(user_id=uid)
    domains = await top_domains(user_id=uid)

    return templates.TemplateResponse(
        "analytics.html",
        _ctx(
            request, user, "analytics",
            daily_json=json.dumps(daily),
            platform_json=json.dumps(by_platform),
            status_json=json.dumps(by_status),
            domains_json=json.dumps(domains),
        ),
    )


# ── Settings (admin only) ───────────────────────────────


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    user = await _guard(request)
    if not user or not require_admin(user):
        return _redirect("/dashboard/")

    cfg = settings

    base_url = str(request.base_url).rstrip("/")

    channels = [
        {
            "name": "Telegram",
            "configured": bool(cfg.telegram_bot_token),
            "webhook_url": f"{base_url}/webhook/telegram",
            "env_vars": ["TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"],
            "setup_hint": "Create a bot via @BotFather, then register the webhook URL with Telegram.",
        },
        {
            "name": "WhatsApp",
            "configured": bool(cfg.whatsapp_access_token),
            "webhook_url": f"{base_url}/webhook/whatsapp",
            "env_vars": ["WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET"],
            "setup_hint": "Create a Meta App, enable WhatsApp product, set this webhook URL in the dashboard.",
        },
        {
            "name": "Slack",
            "configured": bool(cfg.slack_bot_token),
            "webhook_url": f"{base_url}/webhook/slack",
            "env_vars": ["SLACK_BOT_TOKEN", "SLACK_SIGNING_SECRET"],
            "setup_hint": "Create a Slack App, enable Event Subscriptions, set this as the Request URL.",
        },
        {
            "name": "iMessage",
            "configured": True,
            "webhook_url": f"{base_url}/webhook/imessage",
            "env_vars": ["PROXY_AUTH_TOKEN"],
            "setup_hint": "Create an Apple Shortcut that POSTs URLs to this endpoint with a shared secret.",
        },
    ]

    proxy_reachable = False
    if cfg.proxy_base_url:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{cfg.proxy_base_url}/health")
                proxy_reachable = resp.status_code == 200
        except Exception:
            pass

    return templates.TemplateResponse(
        "settings.html",
        _ctx(request, user, "settings", cfg=cfg, channels=channels, proxy_reachable=proxy_reachable),
    )


# ── Audit (admin only) ──────────────────────────────────


@router.get("/audit", response_class=HTMLResponse)
async def audit_page(request: Request):
    user = await _guard(request)
    if not user or not require_admin(user):
        return _redirect("/dashboard/")

    page = int(request.query_params.get("page", 1))
    entries = await list_audit(limit=PER_PAGE, offset=(page - 1) * PER_PAGE)

    from app.db import get_db
    db = await get_db()
    try:
        cursor = await db.execute("SELECT COUNT(*) as cnt FROM audit_log")
        row = await cursor.fetchone()
        total = row["cnt"]
    finally:
        await db.close()
    total_pages = max(1, math.ceil(total / PER_PAGE))

    return templates.TemplateResponse(
        "audit.html",
        _ctx(request, user, "audit", entries=entries, page=page, total_pages=total_pages),
    )
