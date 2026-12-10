"""Network analysis on the Relate graph, written back into the store.

Relate has no built-in graph algorithms, so Propagraph reads the relevant subgraphs out with Cypher,
runs NetworkX, and writes the results back as nodes, relationships and properties. Every later
query (CLI, MCP, browser) then reads the results from the graph like any other data.

1. Coordination clusters. Two accounts are linked when they both boosted the same post within
   10 minutes of each other; the link weight counts how often that happened. Louvain community
   detection (per connected component, to avoid its resolution limit) groups the accounts, and each cluster is scored on how tightly and how fast it acts
   and how young its accounts are. No account is flagged by a fixed rule on its own behaviour.

2. Influence. PageRank on the CITES graph (a post that is cited by posts that are themselves cited
   gains rank), summed per source, shows which outlets the laundering chains depend on.
"""
from itertools import combinations
from statistics import median

import networkx as nx

WINDOW_MIN = 10
RESOLUTION = 1.0

CLEAR = [
    "MATCH (c:Cluster) DETACH DELETE c",
    "MATCH (a:Account) REMOVE a.cluster",
    "MATCH (p:Post) REMOVE p.pagerank",
    "MATCH (s:Source) REMOVE s.influence",
]


def coordination_clusters(db, seed: int = 7) -> list[dict]:
    rows = db.execute(
        "MATCH (a:Account)-[r:AMPLIFIED]->(p:Post) "
        "RETURN p.id AS post, a.id AS account, r.minutes_after AS m").data()
    by_post = {}
    for r in rows:
        by_post.setdefault(r["post"], []).append((r["account"], r["m"]))
    g = nx.Graph()
    for boosts in by_post.values():
        boosts.sort(key=lambda x: x[1])
        for (a, ma), (b, mb) in combinations(boosts, 2):
            if a != b and abs(ma - mb) <= WINDOW_MIN:
                w = g.get_edge_data(a, b, {"weight": 0})["weight"]
                g.add_edge(a, b, weight=w + 1)
    if g.number_of_nodes() == 0:
        return []
    created = {r["id"]: r["created"] for r in db.execute(
        "MATCH (a:Account) RETURN a.id AS id, toString(date(a.created)) AS created").data()}
    minutes = {}
    for r in rows:
        minutes.setdefault(r["account"], []).append(r["m"])
    clusters = []
    # Louvain per connected component: on one big graph its resolution limit merges
    # small dense groups (a ring and a fast fan group) once the whole graph grows (see bench.py).
    groups = []
    for comp in nx.connected_components(g):
        if len(comp) < 3:
            continue
        groups += nx.community.louvain_communities(g.subgraph(comp), weight="weight", resolution=RESOLUTION, seed=seed)
    groups.sort(key=lambda m: (-len(m), min(m)))
    for i, members in enumerate(groups):
        if len(members) < 3:
            continue
        sub = g.subgraph(members)
        days = sorted(created[a] for a in members)
        span = (_d(days[-1]) - _d(days[0]))
        clusters.append({
            "id": f"cluster-{i + 1:02d}",
            "members": sorted(members),
            "size": len(members),
            "density": round(nx.density(sub), 3),
            "co_boosts": int(sum(d["weight"] for _, _, d in sub.edges(data=True))),
            "median_minutes": median(m for a in members for m in minutes[a]),
            "created_first": days[0], "created_last": days[-1], "created_span_days": span,
        })
    for c in clusters:
        # Coordinated: dense, boosts within minutes, accounts opened within a few weeks of each other.
        c["coordinated"] = c["density"] >= 0.5 and c["median_minutes"] <= WINDOW_MIN and c["created_span_days"] <= 30
    return clusters


def _d(s: str) -> int:
    from datetime import date
    y, m, d = map(int, s.split("-"))
    return date(y, m, d).toordinal()


def pagerank(g: "nx.DiGraph", alpha: float = 0.85, iters: int = 100, tol: float = 1e-10) -> dict:
    """Plain power-iteration PageRank (avoids SciPy). Dangling posts spread their rank evenly."""
    nodes = list(g.nodes)
    if not nodes:
        return {}
    n = len(nodes)
    rank = dict.fromkeys(nodes, 1.0 / n)
    out = {v: g.out_degree(v) for v in nodes}
    for _ in range(iters):
        dangling = alpha * sum(rank[v] for v in nodes if out[v] == 0) / n
        new = dict.fromkeys(nodes, (1.0 - alpha) / n + dangling)
        for v in nodes:
            if out[v]:
                share = alpha * rank[v] / out[v]
                for w in g.successors(v):
                    new[w] += share
        if sum(abs(new[v] - rank[v]) for v in nodes) < tol:
            return new
        rank = new
    return rank


def influence(db) -> tuple[dict, dict]:
    g = nx.DiGraph()
    g.add_edges_from((r["a"], r["b"]) for r in db.execute(
        "MATCH (a:Post)-[:CITES]->(b:Post) RETURN a.id AS a, b.id AS b").data())
    pr = pagerank(g)
    src = {}
    for r in db.execute("MATCH (s:Source)-[:PUBLISHED]->(p:Post) RETURN s.id AS s, p.id AS p").data():
        src[r["s"]] = src.get(r["s"], 0.0) + pr.get(r["p"], 0.0)
    return pr, src


def run(db) -> dict:
    """Run every analysis inside the caller's open transaction and write the results back."""
    for stmt in CLEAR:
        db.execute(stmt).consume()
    clusters = coordination_clusters(db)
    db.execute(
        "UNWIND $rows AS c CREATE (:Cluster {id: c.id, size: c.size, density: c.density, co_boosts: c.co_boosts, "
        "median_minutes: c.median_minutes, created_first: date(c.created_first), "
        "created_last: date(c.created_last), created_span_days: c.created_span_days, coordinated: c.coordinated})",
        {"rows": [{k: v for k, v in c.items() if k != "members"} for c in clusters]}).consume()
    db.execute(
        "UNWIND $rows AS r MATCH (a:Account {id: r.account}), (c:Cluster {id: r.cluster}) "
        "SET a.cluster = r.cluster CREATE (a)-[:IN_CLUSTER]->(c)",
        {"rows": [{"account": a, "cluster": c["id"]} for c in clusters for a in c["members"]]}).consume()
    # Summaries computed once here, so reads never re-scan every boost of every member.
    db.execute(
        "MATCH (c:Cluster)<-[:IN_CLUSTER]-(a:Account) "
        "OPTIONAL MATCH (a)-[:AMPLIFIED]->(p:Post) OPTIONAL MATCH (p)-[:EXPRESSES]->(n:Narrative) "
        "OPTIONAL MATCH (a)-[:MEMBER_OF]->(m:Community) "
        "WITH c, count(DISTINCT n) AS narratives, count(DISTINCT p) AS posts, collect(DISTINCT m.name) AS comms "
        "SET c.narratives = narratives, c.posts_boosted = posts, c.communities = comms").consume()
    pr, src = influence(db)
    db.execute("UNWIND $rows AS r MATCH (p:Post {id: r.id}) SET p.pagerank = r.v",
               {"rows": [{"id": k, "v": round(v, 6)} for k, v in pr.items()]}).consume()
    db.execute("UNWIND $rows AS r MATCH (s:Source {id: r.id}) SET s.influence = r.v",
               {"rows": [{"id": k, "v": round(v, 6)} for k, v in src.items()]}).consume()
    return {"clusters": len(clusters), "coordinated": sum(c["coordinated"] for c in clusters),
            "ranked_posts": len(pr)}
