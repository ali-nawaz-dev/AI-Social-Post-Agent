from __future__ import annotations

import logging
import ssl
from typing import Optional

import certifi
import httpx
import trafilatura
from bs4 import BeautifulSoup

from app.models.message import ArticleContent

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Sec-Ch-Ua": '"Not A(Brand";v="8", "Chromium";v="131", "Google Chrome";v="131"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"macOS"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())


async def scrape_url(url: str, max_retries: int = 3) -> ArticleContent:
    """Fetch a public URL and extract structured article content."""
    html = await _fetch_with_retry(url, max_retries)
    return _parse_html(url, html)


def _is_dns_error(exc: Exception) -> bool:
    """Check whether the root cause is a DNS resolution failure."""
    msg = str(exc).lower()
    return "nodename nor servname" in msg or "name or service not known" in msg or "getaddrinfo failed" in msg


async def _fetch_with_retry(url: str, max_retries: int) -> str:
    """Fetch URL with exponential backoff retry and trafilatura fallback."""
    import asyncio

    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(
                headers=_HEADERS,
                follow_redirects=True,
                timeout=20,
                verify=_SSL_CONTEXT,
                http2=True,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp.text
        except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException) as e:
            last_error = e
            if _is_dns_error(e):
                from urllib.parse import urlparse
                host = urlparse(url).hostname or url
                raise ConnectionError(
                    f"Cannot resolve hostname '{host}'. Check your internet connection or verify the URL is correct."
                ) from e
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (403, 406):
                logger.info("Got %s from httpx, falling back to trafilatura downloader", e.response.status_code)
                break
            if attempt == max_retries - 1:
                break
            wait = 2 ** attempt
            logger.warning("Scrape attempt %d failed (%s), retrying in %ds...", attempt + 1, e, wait)
            await asyncio.sleep(wait)

    # Fallback: trafilatura has its own fetcher with different fingerprinting
    logger.info("Trying trafilatura fetch for %s", url)
    downloaded = trafilatura.fetch_url(url)
    if downloaded:
        return downloaded

    if last_error:
        raise last_error
    raise RuntimeError(f"Could not fetch {url}")


def _parse_html(url: str, html: str) -> ArticleContent:
    """Parse fetched HTML into structured ArticleContent."""
    extracted = trafilatura.extract(
        html,
        include_comments=False,
        include_tables=False,
        favor_recall=True,
        output_format="txt",
    )

    metadata = trafilatura.extract(
        html,
        include_comments=False,
        output_format="xmltei",
        with_metadata=True,
    )

    soup = BeautifulSoup(html, "html.parser")
    title = _extract_title(soup, metadata)
    author = _extract_author(soup)
    og_image = _extract_og_image(soup)
    images = _extract_images(soup, url)
    publish_date = _extract_date(soup)

    text = extracted or soup.get_text(separator="\n", strip=True)[:5000]
    summary = text[:500]

    return ArticleContent(
        url=url,
        title=title,
        author=author,
        text=text,
        summary=summary,
        publish_date=publish_date,
        og_image=og_image,
        images=images,
        raw_html=html,
    )


def _extract_title(soup: BeautifulSoup, metadata: Optional[str]) -> str:
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        return og_title["content"].strip()
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return "Untitled"


def _extract_author(soup: BeautifulSoup) -> Optional[str]:
    meta = soup.find("meta", attrs={"name": "author"})
    if meta and meta.get("content"):
        return meta["content"].strip()
    return None


def _extract_og_image(soup: BeautifulSoup) -> Optional[str]:
    tag = soup.find("meta", property="og:image")
    if tag and tag.get("content"):
        return tag["content"].strip()
    return None


def _extract_images(soup: BeautifulSoup, base_url: str, limit: int = 5) -> list[str]:
    images: list[str] = []
    for img in soup.find_all("img", src=True):
        src = img["src"]
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            from urllib.parse import urljoin

            src = urljoin(base_url, src)
        if src.startswith("http") and src not in images:
            images.append(src)
        if len(images) >= limit:
            break
    return images


def _extract_date(soup: BeautifulSoup) -> Optional[str]:
    for attr in ("datePublished", "article:published_time"):
        tag = soup.find("meta", attrs={"property": attr}) or soup.find(
            "meta", attrs={"name": attr}
        )
        if tag and tag.get("content"):
            return tag["content"].strip()
    time_tag = soup.find("time", attrs={"datetime": True})
    if time_tag:
        return time_tag["datetime"].strip()
    return None
