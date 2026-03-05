from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from app.models.message import ArticleContent
from app.models.post import GeneratedPost, SocialPlatform

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "prompts"
_jinja_env = Environment(loader=FileSystemLoader(str(_TEMPLATES_DIR)), autoescape=False)


def render_prompt(platform: SocialPlatform, article: ArticleContent) -> str:
    """Render a Jinja2 prompt template for the given platform."""
    template_name = f"{platform.value}.j2"
    template = _jinja_env.get_template(template_name)
    return template.render(
        title=article.title,
        author=article.author or "Unknown",
        summary=article.summary,
        text=article.text[:3000],
        url=article.url,
        publish_date=article.publish_date or "Unknown",
    )


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str) -> str:
        """Send a prompt and return the raw LLM response text."""
        ...

    async def generate_post(
        self, platform: SocialPlatform, article: ArticleContent
    ) -> GeneratedPost:
        """Generate a social post for a given platform from article content."""
        prompt = render_prompt(platform, article)
        raw = await self.generate(prompt)
        return self._parse_response(platform, raw)

    def _parse_response(self, platform: SocialPlatform, raw: str) -> GeneratedPost:
        """Parse the LLM's raw text into a GeneratedPost."""
        lines = raw.strip().split("\n")
        hashtags: list[str] = []
        text_lines: list[str] = []
        thread_parts: list[str] = []
        in_thread = False

        for line in lines:
            stripped = line.strip()
            if stripped.lower().startswith("hashtags:"):
                tags = stripped.split(":", 1)[1].strip()
                hashtags = [t.strip() for t in tags.split() if t.startswith("#")]
                continue
            if stripped.lower().startswith("---thread"):
                in_thread = True
                continue
            if stripped.lower().startswith("---end"):
                in_thread = False
                continue
            if in_thread:
                if stripped:
                    thread_parts.append(stripped)
            else:
                text_lines.append(line)

        text = "\n".join(text_lines).strip()

        return GeneratedPost(
            platform=platform,
            text=text,
            hashtags=hashtags,
            is_thread=len(thread_parts) > 0,
            thread_parts=thread_parts,
        )
