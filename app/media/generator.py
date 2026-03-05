"""AI image generation using OpenAI DALL-E or Stability AI."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
from openai import AsyncOpenAI

from app.config import ImageProvider, settings

logger = logging.getLogger(__name__)

MEDIA_CACHE_DIR = Path("media_cache")
MEDIA_CACHE_DIR.mkdir(exist_ok=True)


async def generate_image(prompt: str, filename: str = "generated.png") -> str | None:
    """Generate an image from a text prompt. Returns the local file path or None."""
    provider = settings.image_provider
    if provider == ImageProvider.OPENAI:
        return await _generate_dalle(prompt, filename)
    elif provider == ImageProvider.STABILITY:
        return await _generate_stability(prompt, filename)
    logger.error("Unknown image provider: %s", provider)
    return None


async def generate_image_for_article(title: str, summary: str) -> str | None:
    """Generate a social-media-friendly image based on article content."""
    prompt = (
        f"Create a professional, modern social media banner image for an article titled "
        f'"{title}". The image should visually represent the following summary: {summary[:300]}. '
        f"Style: clean, minimal, suitable for LinkedIn and Twitter. No text in the image."
    )
    safe_title = "".join(c if c.isalnum() else "_" for c in title[:40])
    filename = f"generated_{safe_title}.png"
    return await generate_image(prompt, filename)


async def _generate_dalle(prompt: str, filename: str) -> str | None:
    try:
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        response = await client.images.generate(
            model="dall-e-3",
            prompt=prompt,
            size="1792x1024",
            quality="standard",
            n=1,
        )
        image_url = response.data[0].url
        if not image_url:
            return None

        filepath = MEDIA_CACHE_DIR / filename
        async with httpx.AsyncClient(timeout=30) as http:
            img_resp = await http.get(image_url)
            img_resp.raise_for_status()
            filepath.write_bytes(img_resp.content)

        logger.info("DALL-E image saved to %s", filepath)
        return str(filepath)
    except Exception:
        logger.exception("DALL-E image generation failed")
        return None


async def _generate_stability(prompt: str, filename: str) -> str | None:
    api_key = settings.stability_api_key
    if not api_key:
        logger.error("Stability API key not configured")
        return None
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={
                    "text_prompts": [{"text": prompt, "weight": 1}],
                    "cfg_scale": 7,
                    "height": 1024,
                    "width": 1792,
                    "steps": 30,
                    "samples": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        import base64

        image_b64 = data["artifacts"][0]["base64"]
        filepath = MEDIA_CACHE_DIR / filename
        filepath.write_bytes(base64.b64decode(image_b64))

        logger.info("Stability image saved to %s", filepath)
        return str(filepath)
    except Exception:
        logger.exception("Stability AI image generation failed")
        return None
