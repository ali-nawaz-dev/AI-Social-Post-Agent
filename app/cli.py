"""CLI entrypoint: generate social posts from a URL."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.pipeline import generate_posts_from_url


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate social posts from a public URL")
    parser.add_argument("url", help="Public URL to generate posts from")
    parser.add_argument(
        "--platforms",
        nargs="+",
        choices=["linkedin", "x"],
        default=["linkedin", "x"],
        help="Target platforms (default: both)",
    )
    parser.add_argument(
        "--format",
        choices=["text_only", "text_image", "text_video", "slides"],
        default="text_image",
        help="Content format/style (default: text_image)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override the auto-selected LLM model (e.g. gpt-4o-mini, claude-3-opus-20240229)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    from app.models.post import ContentFormat, SocialPlatform

    platforms = [SocialPlatform(p) for p in args.platforms]
    content_format = ContentFormat(args.format)

    try:
        result = asyncio.run(generate_posts_from_url(
            args.url, platforms, content_format=content_format, model_override=args.model,
        ))
    except Exception as e:
        logging.error("Pipeline failed: %s", e)
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"Article: {result.article_title}")
    print(f"Source:  {result.source_url}")
    print(f"Format:  {result.content_format.value}")
    if result.article_image:
        print(f"Image:   {result.article_image}")
    print(f"{'='*60}\n")

    for post in result.posts:
        header = f"--- {post.platform.value.upper()} POST ({post.content_format.value}) ---"
        print(header)
        if post.content_format.value == "slides" and post.thread_parts:
            for i, slide_text in enumerate(post.thread_parts, 1):
                print(f"\n  [Slide {i}]")
                for line in slide_text.split("\n"):
                    print(f"    {line}")
            if post.slide_images:
                print(f"\n  Slide images saved to: {', '.join(post.slide_images)}")
        elif post.is_thread and post.thread_parts:
            for part in post.thread_parts:
                print(f"  {part}")
        else:
            print(post.text)
        if post.video_url:
            print(f"\nVideo: {post.video_url}")
        if post.hashtags:
            print(f"\nHashtags: {' '.join(post.hashtags)}")
        print()


if __name__ == "__main__":
    main()
