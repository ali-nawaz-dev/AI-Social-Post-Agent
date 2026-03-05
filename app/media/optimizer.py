"""Image optimization: resize and format images per social platform specs."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

from app.models.post import SocialPlatform

logger = logging.getLogger(__name__)

PLATFORM_SIZES: dict[SocialPlatform, tuple[int, int]] = {
    SocialPlatform.LINKEDIN: (1200, 627),
    SocialPlatform.X: (1600, 900),
}


def optimize_for_platform(
    image_path: str,
    platform: SocialPlatform,
    output_dir: str = "media_cache",
) -> str:
    """Resize an image to match the recommended dimensions for a social platform."""
    target_size = PLATFORM_SIZES.get(platform, (1200, 627))
    out_dir = Path(output_dir)
    out_dir.mkdir(exist_ok=True)

    src = Path(image_path)
    output_name = f"{src.stem}_{platform.value}{src.suffix}"
    output_path = out_dir / output_name

    try:
        with Image.open(src) as img:
            img = img.convert("RGB")
            img = _resize_cover(img, target_size)
            img.save(str(output_path), "JPEG", quality=90)
        logger.info("Optimized image for %s: %s", platform.value, output_path)
        return str(output_path)
    except Exception:
        logger.exception("Image optimization failed for %s", image_path)
        return image_path


def _resize_cover(img: Image.Image, target: tuple[int, int]) -> Image.Image:
    """Resize and center-crop to cover the target dimensions."""
    tw, th = target
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    new_size = (int(iw * scale), int(ih * scale))
    img = img.resize(new_size, Image.LANCZOS)

    left = (img.width - tw) // 2
    top = (img.height - th) // 2
    return img.crop((left, top, left + tw, top + th))
