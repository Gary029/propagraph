"""Claim matching with both matchers. Thresholds are on Relate's 0-1 cosine scale (0.5 = unrelated)."""
from conftest import needs_ai

from propagraph import queries as q

REWORDED = "Foreign governments secretly designed the fluoride rules to make our kids weaker"
INDONESIAN = "Undang-undang fluorida adalah rencana asing untuk melemahkan anak-anak kita"
TRUE_SAME_TOPIC = "The health committee published the fluoride law after a public consultation"
OFF_TOPIC = "The stock market rallied after the central bank cut interest rates"


def test_hash_matches_a_rewording(db):
    assert q.match(db, REWORDED, mode="hash")["verdict"]["narrative_id"] == "fluoride-plot"


def test_hash_rejects_off_topic(db):
    r = q.match(db, OFF_TOPIC, mode="hash")
    assert r["verdict"] is None


def test_hash_cannot_read_indonesian(db):
    """Documented limitation: word hashing has no shared words with another language."""
    assert q.match(db, INDONESIAN, mode="hash")["verdict"] is None


@needs_ai
def test_ai_matches_indonesian(db):
    r = q.match(db, INDONESIAN, mode="ai")
    assert r["verdict"]["narrative_id"] == "fluoride-plot"
    assert r["verdict"]["best_score"] >= 0.82


@needs_ai
def test_ai_separates_same_topic_from_same_claim(db):
    r = q.match(db, TRUE_SAME_TOPIC, mode="ai")
    assert r["verdict"] is None
    assert r["related_topic"]["narrative_id"] == "fluoride-plot"


@needs_ai
def test_ai_rejects_off_topic(db):
    r = q.match(db, OFF_TOPIC, mode="ai")
    assert r["verdict"] is None and r["related_topic"] is None
