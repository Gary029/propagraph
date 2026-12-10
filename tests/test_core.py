"""The demo graph: generator, store, trace, gaps and the committed store."""
import json

import pytest

from propagraph import queries as q
from propagraph.generate import build_dataset
from propagraph.store import DEFAULT_STORE, connect


def test_generator_is_deterministic():
    assert json.dumps(build_dataset(), sort_keys=True) == json.dumps(build_dataset(), sort_keys=True)


def test_store_counts(db):
    s = q.stats(db)
    assert s["nodes"]["Post"] == 200
    assert s["nodes"]["Source"] == 40
    assert s["nodes"]["Account"] == 300
    assert s["relationships"]["CITES"] == 114
    assert s["nodes"]["Cluster"] == 2


def test_trace_finds_the_planted_chain(db):
    t = q.trace(db, "post-001")
    assert t["found"] and t["hops"] == 5
    assert t["origin"]["source"] == "TruthDrop (anonymous blog)"
    assert [r["source_type"] for r in t["chain"]] == ["anonymous", "fringe", "fringe", "fringe", "influencer", "mainstream"]
    # technique drift: what each hop added
    added = {r["hop"]: r["added_techniques"] for r in t["chain"]}
    assert added[2] == ["Appeal to Fear"] and added[4] == ["Flag-Waving"]


def test_constraints_refuse_duplicate_ids(store_path, tmp_path):
    import shutil
    import relate
    copy = tmp_path / "copy.rl"
    shutil.copy(store_path, copy)
    conn = relate.connect(str(copy))
    try:
        with pytest.raises(relate.IntegrityError):
            conn.execute("CREATE (:Post {id: 'post-001'})").consume()
    finally:
        conn.close()


def test_trace_of_unknown_post(db):
    assert q.trace(db, "post-999") == {"post_id": "post-999", "found": False, "chain": []}


def test_debunk_gaps(db):
    g = q.gaps(db, "fluoride-plot")
    missed = sorted(c["community"] for c in g["communities"] if not c["fact_check_arrived"])
    assert missed == ["Northern Farmers", "Retirees Coast", "Riverside Parents"]
    assert g["exposed_communities"] == 8


def test_committed_store_is_valid():
    """The store shipped in the repo opens read-only and answers the README's first command."""
    conn = connect(DEFAULT_STORE, read_only=True)
    try:
        assert q.trace(conn, "post-001")["hops"] == 5
        assert conn.execute("MATCH (p:Post) WHERE p.semantic IS NOT NULL RETURN count(p) AS n").single()["n"] == 200
    finally:
        conn.close()


def test_no_post_cites_a_later_post(db):
    """A copy cannot come before its source: every CITES points back in time."""
    bad = db.execute("MATCH (a:Post)-[:CITES]->(b:Post) WHERE a.published <= b.published RETURN count(*) AS n").data()[0]["n"]
    assert bad == 0
