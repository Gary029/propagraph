"""Live mode, offline: GDELT-shaped fixtures and fixture page links (no network)."""
import pytest

from propagraph import live

ARTICLES = [
    {"url": "https://a.example/news/1", "title": "Vaccine autism claim resurfaces in parents group",
     "seendate": "20261101T080000Z", "domain": "a.example", "language": "English", "sourcecountry": "United States"},
    {"url": "https://b.example/2", "title": "Vaccine autism claim resurfaces in parents group again",
     "seendate": "20261101T200000Z", "domain": "b.example", "language": "English", "sourcecountry": "United Kingdom"},
    {"url": "https://c.example/3", "title": "Senator repeats vaccines and autism claim",
     "seendate": "20261103T090000Z", "domain": "c.example", "language": "English", "sourcecountry": "Australia"},
    {"url": "https://www.politifact.com/x", "title": "Fact check: no link between vaccine and autism",
     "seendate": "20261104T090000Z", "domain": "politifact.com", "language": "English", "sourcecountry": "United States"},
    {"url": "https://e.example/5", "title": "Weather update for the weekend",
     "seendate": "20261104T100000Z", "domain": "e.example", "language": "English", "sourcecountry": "Canada"},
    {"url": "https://f.example/6", "title": "New vaccine plant opens downtown",
     "seendate": "20261104T110000Z", "domain": "f.example", "language": "English", "sourcecountry": "Canada"},
]
LINKS = {
    "https://a.example/news/1": ["https://apnews.com/article/abc", "https://apnews.com/article/def"],
    "https://b.example/2": ["https://www.a.example/news/1/", "https://apnews.com/article/abc"],
    "https://c.example/3": ["https://www.politifact.com/x"],
}


def test_shape_keeps_on_topic_headlines_and_finds_factchecks():
    d = live.shape(ARTICLES, "vaccine autism")
    assert [p["domain"] for p in d["posts"]] == ["a.example", "b.example", "c.example"]  # weather, plant dropped
    assert [f["domain"] for f in d["factchecks"]] == ["politifact.com"]


def test_article_text_decides_when_the_page_was_read():
    """A headline without the claim's words is kept if the article's own text is about the claim."""
    art = [{"url": "https://g.example/7", "title": "Health officials answer parents' questions",
            "seendate": "20261105T090000Z", "domain": "g.example", "language": "English", "sourcecountry": "Canada"}]
    assert live.shape(art, "vaccine autism")["posts"] == []
    pages = {"https://g.example/7": {"links": [], "text": "Officials said vaccines do not cause autism."}}
    assert len(live.shape(art, "vaccine autism", pages)["posts"]) == 1


def test_query_builder():
    assert live.gdelt_query("vaccine autism", "english") == 'repeat2:"vaccine" autism sourcelang:english'
    assert live.gdelt_query("vaccines cause autism", None) == "vaccines autism cause"   # global: plain words


def test_paragraph_links_only():
    p = live._Links()
    p.feed('<nav><a href="https://menu.example/x">menu</a></nav><p>Read <a href="https://src.example/r">the report</a>.</p>'
           '<footer><a href="https://owner.example">owner</a></footer>')
    assert p.hrefs == ["https://src.example/r"]


def test_link_rows_turn_links_into_cites_and_links_to():
    d = live.shape(ARTICLES, "vaccine autism")
    rows = live.link_rows(d, LINKS)
    pairs = {(c["from"], c["to"]) for c in rows["cites"]}
    assert ("art-002", "art-001") in pairs   # b cites a (www and trailing slash normalised)
    assert ("art-003", "art-004") in pairs   # c cites the fact-check
    ap = [r for r in rows["links_to"] if r["domain"] == "apnews.com"]
    assert {r["from"] for r in ap} == {"art-001", "art-002"} and ap[0]["links"] >= 1


@pytest.fixture()
def live_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "LIVE_DIR", tmp_path)
    return tmp_path


def test_build_and_report(live_dir):
    path = live.build_live("vaccine autism", articles=ARTICLES, links=LINKS)
    r = live.report(path)
    assert r["summary"]["articles"] == 3 and r["summary"]["fact_checks"] == 1
    assert r["link_coverage"] == {"articles": 3, "pages_read": 3, "with_outbound_links": 3}
    assert r["cited_sources"][0]["domain"] == "apnews.com"
    assert any(c["to_factcheck"] for c in r["citations"])
    # near-duplicate headlines a -> b get an inferred LIKELY_ECHOES link
    assert [c["post_id"] for c in r["chain"]] == ["art-001", "art-002"]
    no_fc = {g["country"] for g in r["gaps"] if not g["fact_check_published"]}
    assert no_fc == {"United Kingdom", "Australia"}


def test_no_on_topic_headlines_is_an_error(live_dir):
    with pytest.raises(ValueError):
        live.build_live("vaccine autism", articles=ARTICLES[4:5], links={})


def test_outlet_name_comes_from_the_page():
    from propagraph.live import _Links, site_name
    p = _Links()
    p.feed('<head><meta property="og:site_name" content="BBC News"></head><p>Text <a href="https://x.org/a">x</a></p>')
    assert site_name(p.site_name, "bbc.com") == "BBC News"
    assert site_name("Home", "x.com") is None and site_name("x" * 80, "x.com") is None


def test_headline_without_words_has_no_vector():
    from propagraph.live import shape
    data = shape([{"url": "https://a.com/1", "title": "!!!", "seendate": "20261201T000000Z", "domain": "a.com"}])
    assert data["posts"][0]["embedding"] is None


SEARCH_CASES = {
    "Photos of Jokowi and Gibran in Papua": ["jokowi", "gibran", "papua"],     # names kept, "photos" dropped
    "Foto Jokowi dan Gibran di Papua beredar": ["jokowi", "gibran", "papua"],  # Indonesian generic words too
    "election fraud": ["election", "fraud"],
    "The Great Moon Hoax": ["great", "moon", "hoax"],
}


def test_search_words_keep_names_and_drop_generic_words():
    from propagraph.live import search_words
    for claim, words in SEARCH_CASES.items():
        assert search_words(claim) == words, claim


def test_browser_search_matches_python():
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from propagraph.live import gdelt_query
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    mod = (Path(__file__).resolve().parent.parent / "web" / "query.js").as_uri()
    claims = list(SEARCH_CASES) + ["vaccines cause autism", "vaksin menyebabkan autisme pada anak"]
    script = (f"import {{ gdeltQuery }} from {json.dumps(mod)};"
              f"console.log(JSON.stringify({json.dumps(claims)}.flatMap((c) => [gdeltQuery(c), gdeltQuery(c, 'indonesian')])));")
    js = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert js == [q for c in claims for q in (gdelt_query(c), gdelt_query(c, "indonesian"))]
