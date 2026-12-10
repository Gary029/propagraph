"""The single-article check: page fields, same-story matching, and the SSRF guard."""
import pytest

from propagraph import article
from propagraph.live import _Links


def test_page_gives_headline_outlet_and_date():
    p = _Links()
    p.feed('<head><title>Fallback | Site</title><meta property="og:title" content="Real headline">'
           '<meta property="og:site_name" content="The Daily"><meta property="article:published_time" '
           'content="2026-11-24T10:00:00Z"></head><body><p>Body text.</p></body>')
    assert p.meta["og:title"] == "Real headline" and p.site_name == "The Daily"
    assert p.meta["article:published_time"].startswith("2026-11-24") and "".join(p.title) == "Fallback | Site"


def test_same_story_finds_copies_and_skips_itself_and_other_stories():
    arts = [
        {"title": "Trump To Award Rudy Giuliani Medal Of Freedom", "url": "https://a.com/x", "domain": "a.com", "seendate": "20261124T003000Z"},
        {"title": "Trump To Award Rudy Giuliani Medal Of Freedom | News Radio", "url": "https://b.com/x", "domain": "b.com", "seendate": "20261124T010000Z"},
        {"title": "Weather turns cold across the north this weekend", "url": "https://c.com/x", "domain": "c.com", "seendate": "20261124T020000Z"},
        {"title": "Trump To Award Rudy Giuliani Medal Of Freedom", "url": "https://me.com/story", "domain": "me.com", "seendate": "20261124T000000Z"},
    ]
    out = article.same_story("Trump To Award Rudy Giuliani Medal Of Freedom", "https://me.com/story", arts, use_ai=False)
    assert [x["outlet"] for x in out] == ["a.com", "b.com"]


@pytest.mark.parametrize("url", ["http://127.0.0.1:8077/", "file:///etc/passwd", "http://169.254.169.254/"])
def test_refuses_private_addresses(url):
    with pytest.raises(ValueError):
        article.check(url, coverage=False, use_llm=False)
