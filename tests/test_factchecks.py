"""The real fact-check library (factchecks.rl): hybrid search across languages, outlet history."""
import pytest
from conftest import needs_ai

from propagraph import factchecks as fc

pytestmark = pytest.mark.skipif(not fc.LIBRARY.exists(), reason="factchecks.rl not built")


def test_library_stats():
    s = fc.stats()
    assert s["claims"] > 10_000 and s["checkers"] > 100


@needs_ai
def test_english_claim_is_found():
    r = fc.search("vaccines cause autism", 5)
    assert r["fact_checked"]
    assert any("autism" in m["claim"].lower() for m in r["matches"])


@needs_ai
def test_indonesian_claim_finds_indonesian_factchecks():
    r = fc.search("Vaksin menyebabkan autisme pada anak", 5)
    assert r["fact_checked"]
    assert any("autisme" in m["claim"].lower() for m in r["matches"])


@needs_ai
def test_unrelated_text_is_not_fact_checked():
    assert not fc.search("The national team won the cup final in extra time", 5)["fact_checked"]


def test_outlet_history():
    rows = fc.outlet_history(["facebook.com", "no-such-outlet.example"])
    assert rows and rows[0]["outlet"] == "facebook.com" and rows[0]["claims"] > 100
