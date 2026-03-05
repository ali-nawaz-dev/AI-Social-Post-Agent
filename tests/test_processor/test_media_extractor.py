from app.models.message import ArticleContent
from app.processor.media_extractor import pick_best_image, get_all_images


def _make_article(**kwargs) -> ArticleContent:
    defaults = {
        "url": "https://example.com",
        "title": "Test",
        "text": "Test text",
        "summary": "Test summary",
    }
    defaults.update(kwargs)
    return ArticleContent(**defaults)


def test_pick_best_image_prefers_og():
    article = _make_article(og_image="https://og.jpg", images=["https://other.jpg"])
    assert pick_best_image(article) == "https://og.jpg"


def test_pick_best_image_falls_back_to_first():
    article = _make_article(images=["https://first.jpg", "https://second.jpg"])
    assert pick_best_image(article) == "https://first.jpg"


def test_pick_best_image_returns_none():
    article = _make_article()
    assert pick_best_image(article) is None


def test_get_all_images_deduplicates():
    article = _make_article(og_image="https://og.jpg", images=["https://og.jpg", "https://x.jpg"])
    result = get_all_images(article)
    assert result == ["https://og.jpg", "https://x.jpg"]
