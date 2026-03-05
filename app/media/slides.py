"""Generate carousel slide images from structured text using Pillow."""

from __future__ import annotations

import logging
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

MEDIA_CACHE_DIR = Path("media_cache")
MEDIA_CACHE_DIR.mkdir(exist_ok=True)

SLIDE_WIDTH = 1080
SLIDE_HEIGHT = 1080

BG_COLOR = (15, 23, 42)        # slate-900
ACCENT_COLOR = (99, 102, 241)  # indigo-500
TEXT_COLOR = (248, 250, 252)    # slate-50
MUTED_COLOR = (148, 163, 184)  # slate-400
BULLET_COLOR = (129, 140, 248) # indigo-400

PADDING = 80
LINE_SPACING = 12


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Load a system font, falling back to Pillow default."""
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSText.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    if bold:
        bold_candidates = [
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        candidates = bold_candidates + candidates

    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default(size=size)


def _draw_accent_bar(draw: ImageDraw.ImageDraw) -> None:
    """Draw a thin accent bar across the top."""
    draw.rectangle([(0, 0), (SLIDE_WIDTH, 6)], fill=ACCENT_COLOR)


def _parse_slide(raw: str) -> tuple[str, list[str]]:
    """Extract title and bullet points from raw slide text."""
    lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
    title = ""
    bullets: list[str] = []

    for line in lines:
        lower = line.lower()
        if lower.startswith("title:"):
            title = line.split(":", 1)[1].strip()
        elif line.startswith("•") or line.startswith("-") or line.startswith("*"):
            bullets.append(line.lstrip("•-* ").strip())
        elif not title:
            title = line
        else:
            bullets.append(line)

    return title, bullets


def _render_slide(
    index: int,
    total: int,
    title: str,
    bullets: list[str],
    is_cover: bool = False,
) -> Image.Image:
    """Render a single slide as a PIL Image."""
    img = Image.new("RGB", (SLIDE_WIDTH, SLIDE_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(img)
    _draw_accent_bar(draw)

    if is_cover:
        title_font = _get_font(52, bold=True)
        wrapped = textwrap.fill(title, width=22)
        bbox = draw.textbbox((0, 0), wrapped, font=title_font)
        text_h = bbox[3] - bbox[1]
        y = (SLIDE_HEIGHT - text_h) // 2 - 40
        draw.text((PADDING, y), wrapped, fill=TEXT_COLOR, font=title_font)

        subtitle_font = _get_font(24)
        draw.text(
            (PADDING, y + text_h + 30),
            "Swipe to learn more →",
            fill=MUTED_COLOR,
            font=subtitle_font,
        )
    else:
        title_font = _get_font(40, bold=True)
        wrapped_title = textwrap.fill(title, width=28)
        draw.text((PADDING, PADDING + 20), wrapped_title, fill=TEXT_COLOR, font=title_font)

        bbox = draw.textbbox((0, 0), wrapped_title, font=title_font)
        y = PADDING + 20 + (bbox[3] - bbox[1]) + 50

        bullet_font = _get_font(28)
        for bullet in bullets:
            wrapped = textwrap.fill(bullet, width=35)
            draw.text((PADDING, y), "→", fill=BULLET_COLOR, font=bullet_font)
            draw.text((PADDING + 40, y), wrapped, fill=TEXT_COLOR, font=bullet_font)
            line_bbox = draw.textbbox((0, 0), wrapped, font=bullet_font)
            y += (line_bbox[3] - line_bbox[1]) + LINE_SPACING + 18

    counter_font = _get_font(20)
    counter = f"{index}/{total}"
    counter_bbox = draw.textbbox((0, 0), counter, font=counter_font)
    draw.text(
        (SLIDE_WIDTH - PADDING - (counter_bbox[2] - counter_bbox[0]), SLIDE_HEIGHT - PADDING),
        counter,
        fill=MUTED_COLOR,
        font=counter_font,
    )

    return img


def generate_slides(slide_texts: list[str], slug: str = "post") -> list[str]:
    """Generate slide images from parsed slide texts. Returns list of file paths."""
    if not slide_texts:
        return []

    paths: list[str] = []
    total = len(slide_texts)

    for i, raw in enumerate(slide_texts):
        title, bullets = _parse_slide(raw)
        if not title:
            title = f"Slide {i + 1}"
        is_cover = (i == 0)

        img = _render_slide(i + 1, total, title, bullets, is_cover=is_cover)
        filename = f"slide_{slug}_{i + 1}.png"
        filepath = MEDIA_CACHE_DIR / filename
        img.save(str(filepath), "PNG", optimize=True)
        paths.append(str(filepath))
        logger.info("Slide %d/%d saved to %s", i + 1, total, filepath)

    return paths
