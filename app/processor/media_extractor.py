from __future__ import annotations

import logging
from typing import Optional

from app.models.message import ArticleContent

logger = logging.getLogger(__name__)


def pick_best_image(article: ArticleContent) -> Optional[str]:
    """Select the best available image from an article, preferring OG image."""
    if article.og_image:
        return article.og_image
    if article.images:
        return article.images[0]
    return None


def get_all_images(article: ArticleContent) -> list[str]:
    """Return all available images, OG image first."""
    images: list[str] = []
    if article.og_image:
        images.append(article.og_image)
    for img in article.images:
        if img not in images:
            images.append(img)
    return images
