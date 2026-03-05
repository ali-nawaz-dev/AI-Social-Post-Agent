"""Core pipeline: URL -> Article -> Posts (with optional AI image generation)."""

from __future__ import annotations

import logging

from app.llm.factory import get_llm_provider
from app.media.generator import generate_image_for_article
from app.models.post import PostResult, SocialPlatform
from app.processor.media_extractor import pick_best_image
from app.processor.scraper import scrape_url

logger = logging.getLogger(__name__)


async def generate_posts_from_url(
    url: str,
    platforms: list[SocialPlatform] | None = None,
    generate_image: bool = False,
) -> PostResult:
    """End-to-end pipeline: scrape a URL, generate posts for each platform."""
    if platforms is None:
        platforms = [SocialPlatform.LINKEDIN, SocialPlatform.X]

    logger.info("Scraping URL: %s", url)
    article = await scrape_url(url)

    article_image = pick_best_image(article)
    generated_image: str | None = None
    if generate_image:
        logger.info("Generating AI image for article...")
        generated_image = await generate_image_for_article(article.title, article.summary)

    llm = get_llm_provider()
    posts = []
    for platform in platforms:
        logger.info("Generating %s post...", platform.value)
        post = await llm.generate_post(platform, article)
        post.image_url = article_image
        post.generated_image_url = generated_image
        posts.append(post)

    return PostResult(
        source_url=url,
        article_title=article.title,
        posts=posts,
        article_image=article_image,
        generated_image=generated_image,
    )
