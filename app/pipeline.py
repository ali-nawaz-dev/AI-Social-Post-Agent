"""Core pipeline: URL -> Article -> Posts (with optional AI image generation)."""

from __future__ import annotations

import logging

from app.llm.factory import get_llm_provider
from app.llm.model_selector import get_model_for_format
from app.media.generator import generate_image_for_article
from app.media.slides import generate_slides
from app.models.post import ContentFormat, PostResult, SocialPlatform
from app.processor.media_extractor import pick_best_image
from app.processor.scraper import scrape_url

logger = logging.getLogger(__name__)


def _extract_video_url(article) -> str | None:
    """Try to find a video URL in the article's HTML metadata or embeds."""
    if not article.raw_html:
        return None
    import re
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(article.raw_html, "html.parser")

    for prop in ("og:video:url", "og:video:secure_url", "og:video"):
        tag = soup.find("meta", attrs={"property": prop})
        if tag and tag.get("content"):
            return tag["content"]

    for tag in soup.find_all("video"):
        src = tag.get("src") or ""
        source = tag.find("source")
        if source:
            src = source.get("src", "")
        if src:
            return src

    for iframe in soup.find_all("iframe", src=True):
        src = iframe["src"]
        if any(domain in src for domain in ("youtube.com", "youtu.be", "vimeo.com", "player.vimeo")):
            yt_match = re.search(r"(?:embed/|v=|youtu\.be/)([\w-]+)", src)
            if yt_match:
                return f"https://www.youtube.com/watch?v={yt_match.group(1)}"
            return src

    text = article.text or ""
    yt_match = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]+)", text)
    if yt_match:
        return yt_match.group(0)

    return None


async def generate_posts_from_url(
    url: str,
    platforms: list[SocialPlatform] | None = None,
    content_format: ContentFormat = ContentFormat.TEXT_IMAGE,
    generate_image: bool = False,
    model_override: str | None = None,
) -> PostResult:
    """End-to-end pipeline: scrape a URL, generate posts for each platform."""
    if platforms is None:
        platforms = [SocialPlatform.LINKEDIN, SocialPlatform.X]

    logger.info("Scraping URL: %s (format=%s)", url, content_format.value)
    article = await scrape_url(url)

    article_image: str | None = None
    generated_image: str | None = None
    video_url: str | None = None
    warnings: list[str] = []

    if content_format in (ContentFormat.TEXT_IMAGE, ContentFormat.SLIDES):
        article_image = pick_best_image(article)
        if generate_image:
            logger.info("Generating AI image for article...")
            generated_image = await generate_image_for_article(article.title, article.summary)

    if content_format == ContentFormat.TEXT_VIDEO:
        article_image = pick_best_image(article)
        video_url = _extract_video_url(article)
        if not video_url:
            logger.warning("No video found in article, generating text+image instead")
            warnings.append(
                "No video found in this article (checked og:video, <video> tags, and YouTube/Vimeo embeds). "
                "Generated as Text + Image instead. Try an article that contains an embedded video."
            )
            content_format = ContentFormat.TEXT_IMAGE

    if model_override:
        selected_model = model_override
        logger.info("User override model: %s (format=%s)", selected_model, content_format.value)
    else:
        selected_model = get_model_for_format(content_format)
        logger.info("Auto-selected model for %s: %s", content_format.value, selected_model)
    llm = get_llm_provider(model=selected_model)

    posts = []
    for platform in platforms:
        logger.info("Generating %s post (format=%s, model=%s)...", platform.value, content_format.value, selected_model)
        post = await llm.generate_post(platform, article, content_format)
        post.image_url = article_image
        post.generated_image_url = generated_image
        post.video_url = video_url

        if content_format == ContentFormat.SLIDES and post.thread_parts:
            safe_slug = "".join(c if c.isalnum() else "_" for c in article.title[:30])
            slide_paths = generate_slides(post.thread_parts, slug=f"{platform.value}_{safe_slug}")
            post.slide_images = slide_paths
            logger.info("Generated %d slide images for %s", len(slide_paths), platform.value)

        posts.append(post)

    return PostResult(
        source_url=url,
        article_title=article.title,
        content_format=content_format,
        posts=posts,
        article_image=article_image,
        generated_image=generated_image,
        warnings=warnings,
    )
