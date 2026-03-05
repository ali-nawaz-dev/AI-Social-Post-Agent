"""Tests for the URL processor / scraper."""

from __future__ import annotations

import pytest

from app.processor.scraper import scrape_url, _extract_title, _extract_og_image, _extract_images
from bs4 import BeautifulSoup


SAMPLE_HTML = """
<html>
<head>
    <title>Test Article Title</title>
    <meta property="og:title" content="OG Test Title" />
    <meta property="og:image" content="https://example.com/og.jpg" />
    <meta name="author" content="Test Author" />
    <meta property="article:published_time" content="2025-01-15T10:00:00Z" />
</head>
<body>
    <article>
        <h1>Test Article</h1>
        <p>This is a test article with enough content to be meaningful.
        It covers important topics about technology and artificial intelligence.
        The article discusses how AI is transforming various industries.</p>
        <img src="https://example.com/img1.jpg" />
        <img src="https://example.com/img2.jpg" />
        <img src="/relative/img3.jpg" />
    </article>
</body>
</html>
"""


def test_extract_title():
    soup = BeautifulSoup(SAMPLE_HTML, "html.parser")
    title = _extract_title(soup, None)
    assert title == "OG Test Title"


def test_extract_title_fallback():
    html = "<html><head><title>Fallback Title</title></head></html>"
    soup = BeautifulSoup(html, "html.parser")
    assert _extract_title(soup, None) == "Fallback Title"


def test_extract_og_image():
    soup = BeautifulSoup(SAMPLE_HTML, "html.parser")
    assert _extract_og_image(soup) == "https://example.com/og.jpg"


def test_extract_images():
    soup = BeautifulSoup(SAMPLE_HTML, "html.parser")
    images = _extract_images(soup, "https://example.com")
    assert "https://example.com/img1.jpg" in images
    assert "https://example.com/img2.jpg" in images
    assert "https://example.com/relative/img3.jpg" in images


@pytest.mark.asyncio
async def test_scrape_url(httpx_mock):
    httpx_mock.add_response(url="https://example.com/article", html=SAMPLE_HTML)
    article = await scrape_url("https://example.com/article")
    assert article.title == "OG Test Title"
    assert article.og_image == "https://example.com/og.jpg"
    assert article.author == "Test Author"
    assert len(article.text) > 0
