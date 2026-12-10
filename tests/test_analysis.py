"""Network analysis: Louvain coordination clusters and PageRank influence."""
import networkx as nx

from propagraph import queries as q
from propagraph.analysis import pagerank

RING = {f"acct-{i:03d}" for i in range(276, 301)}


def test_coordinated_cluster_is_exactly_the_ring(db):
    rows = db.execute("MATCH (a:Account)-[:IN_CLUSTER]->(:Cluster {coordinated: true}) RETURN a.id AS id").data()
    assert {r["id"] for r in rows} == RING


def test_fast_fans_are_found_but_not_flagged(db):
    r = q.rings(db)
    organic = [c for c in r["clusters"] if not c["coordinated"]]
    assert len(organic) == 1 and organic[0]["size"] == 10
    assert organic[0]["communities"] == ["Football Fans United"]
    assert organic[0]["created_span_days"] > 365


def test_network_analysis_beats_the_fixed_rule(db):
    r = q.rings(db)
    assert r["coordinated_accounts"] == 25
    assert r["fixed_rule_would_flag"] == 35  # the old rule also flags the 10 innocent fans


def test_pagerank_matches_networkx_definition():
    g = nx.DiGraph([("a", "b"), ("b", "c"), ("c", "a"), ("d", "c")])
    pr = pagerank(g)
    assert abs(sum(pr.values()) - 1) < 1e-9
    assert max(pr, key=pr.get) == "c"


def test_influence_ranks_fringe_hubs_first(db):
    top = q.influence(db)
    assert top[0]["source_type"] == "fringe"
    assert top == sorted(top, key=lambda r: -r["influence"])
