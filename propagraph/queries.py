"""The Cypher behind every Propagraph answer. Shared by the CLI, the MCP server and the web view."""
from . import semantic
from .embed import DIM, embed

CYPHER = {
    "trace": """
MATCH p = (start:Post {id: $post_id})-[:CITES]->{0,20}(root:Post)
WHERE NOT (root)-[:CITES]->()
WITH p ORDER BY length(p) DESC LIMIT 1
UNWIND range(0, length(p)) AS i
WITH p, i, nodes(p)[i] AS post
MATCH (s:Source)-[:PUBLISHED]->(post)
OPTIONAL MATCH (post)-[:USES_TECHNIQUE]->(t:Technique)
WITH p, i, post, s, t ORDER BY t.name
RETURN length(p) - i AS hop, post.id AS post_id, post.title AS title, post.text AS text,
       toString(post.published) AS published, s.name AS source, s.type AS source_type,
       s.followers AS followers, collect(t.name) AS techniques
ORDER BY hop
""".strip(),
    "match": f"""
MATCH (p:Post)
SEARCH p IN (VECTOR INDEX post_embedding FOR vector($embedding, {DIM}, FLOAT32) LIMIT $k) SCORE AS score
MATCH (s:Source)-[:PUBLISHED]->(p)
OPTIONAL MATCH (p)-[:EXPRESSES]->(n:Narrative)
RETURN p.id AS post_id, p.title AS title, round(score, 3) AS score, s.name AS source, s.type AS source_type,
       n.id AS narrative_id, n.summary AS narrative
ORDER BY score DESC
""".strip(),
    "match_semantic": f"""
MATCH (p:Post)
SEARCH p IN (VECTOR INDEX post_semantic FOR vector($embedding, {semantic.SEM_DIM}, FLOAT32) LIMIT $k) SCORE AS score
MATCH (s:Source)-[:PUBLISHED]->(p)
OPTIONAL MATCH (p)-[:EXPRESSES]->(n:Narrative)
RETURN p.id AS post_id, p.title AS title, round(score, 3) AS score, s.name AS source, s.type AS source_type,
       n.id AS narrative_id, n.summary AS narrative
ORDER BY score DESC
""".strip(),
    "gaps": """
MATCH (n:Narrative {id: $narrative_id})<-[:EXPRESSES]-(:Post)<-[:SHARED]-(a:Account)-[:MEMBER_OF]->(c:Community)
WITH n, c, count(DISTINCT a) AS exposed
OPTIONAL MATCH (c)<-[:MEMBER_OF]-(r:Account)-[:SHARED]->(:FactCheck)-[:DEBUNKS]->(n)
WITH c, exposed, count(DISTINCT r) AS reached
RETURN c.name AS community, c.region AS region, exposed, reached, reached > 0 AS fact_check_arrived
ORDER BY fact_check_arrived, exposed DESC
""".strip(),
    "clusters": """
MATCH (c:Cluster)
RETURN c.id AS cluster, c.coordinated AS coordinated, c.size AS size, c.density AS density,
       c.median_minutes AS median_minutes, toString(c.created_first) AS created_first,
       toString(c.created_last) AS created_last, c.created_span_days AS created_span_days,
       c.narratives AS narratives, c.posts_boosted AS posts_boosted, c.communities AS communities
ORDER BY coordinated DESC, size DESC
""".strip(),
    "cluster_members": """
MATCH (a:Account)-[:IN_CLUSTER]->(c:Cluster {id: $cluster_id})
OPTIONAL MATCH (a)-[:MEMBER_OF]->(m:Community)
RETURN a.handle AS account, toString(date(a.created)) AS created, m.name AS community
ORDER BY created
""".strip(),
    "all_cluster_members": """
MATCH (a:Account)-[:IN_CLUSTER]->(c:Cluster)
OPTIONAL MATCH (a)-[:MEMBER_OF]->(m:Community)
RETURN c.id AS cluster, a.handle AS account, toString(date(a.created)) AS created, m.name AS community
ORDER BY cluster, created
""".strip(),
    "influence": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
WHERE s.influence IS NOT NULL
RETURN s.name AS source, s.type AS source_type, round(s.influence, 4) AS influence,
       count(p) AS posts, max(p.pagerank) AS top_post_rank
ORDER BY influence DESC LIMIT 10
""".strip(),
    "rings_rule": """
MATCH (a:Account)-[r:AMPLIFIED]->(p:Post)-[:EXPRESSES]->(n:Narrative)
WHERE r.minutes_after <= 10
WITH a, count(DISTINCT n) AS narratives, count(DISTINCT p) AS fast_boosts
WHERE narratives >= 2
OPTIONAL MATCH (a)-[:MEMBER_OF]->(c:Community)
RETURN a.handle AS account, toString(date(a.created)) AS created, narratives, fast_boosts,
       count(c) AS communities
ORDER BY fast_boosts DESC, account
""".strip(),
    "narratives": """
MATCH (n:Narrative)<-[:EXPRESSES]-(p:Post)
WITH n, count(p) AS posts, min(p.published) AS first_seen, max(p.published) AS last_seen
OPTIONAL MATCH (f:FactCheck)-[:DEBUNKS]->(n)
RETURN n.id AS id, n.summary AS summary, posts, toString(first_seen) AS first_seen,
       toString(last_seen) AS last_seen, collect(f.title) AS fact_checks
ORDER BY first_seen
""".strip(),
    "headlines": """
MATCH (s:Source {type: 'mainstream'})-[:PUBLISHED]->(p:Post)-[:EXPRESSES]->(n:Narrative)
RETURN p.id AS post_id, p.title AS title, s.name AS source, n.id AS narrative_id,
       toString(p.published) AS published
ORDER BY published
""".strip(),
    "network_posts": """
MATCH (n:Narrative {id: $narrative_id})<-[:EXPRESSES]-(p:Post)<-[:PUBLISHED]-(s:Source)
RETURN p.id AS id, p.title AS title, toString(p.published) AS published, s.name AS source, s.type AS source_type,
       s.followers AS followers, p.text AS text
""".strip(),
    "narrative_of": """
MATCH (:Post {id: $post_id})-[:EXPRESSES]->(n:Narrative) RETURN n.id AS id
""".strip(),
    "network_cites": """
MATCH (n:Narrative {id: $narrative_id})<-[:EXPRESSES]-(a:Post)-[:CITES]->(b:Post)
RETURN a.id AS source, b.id AS target
""".strip(),
    "network_communities": """
MATCH (n:Narrative {id: $narrative_id})<-[:EXPRESSES]-(p:Post)<-[:SHARED]-(:Account)-[:MEMBER_OF]->(c:Community)
RETURN c.id AS community, c.name AS name, p.id AS post, count(*) AS shares
""".strip(),
    "network_ring": """
MATCH (a:Account)-[r:AMPLIFIED]->(p:Post)-[:EXPRESSES]->(n:Narrative {id: $narrative_id})
WHERE r.minutes_after <= 10 AND (a)-[:IN_CLUSTER]->(:Cluster {coordinated: true})
RETURN a.id AS account, a.handle AS handle, p.id AS post
""".strip(),
    "stats": """
MATCH (n) WITH labels(n)[0] AS label, count(*) AS c RETURN label, c ORDER BY label
""".strip(),
}


def trace(db, post_id: str) -> dict:
    rows = db.execute(CYPHER["trace"], {"post_id": post_id}).data()
    if not rows:
        return {"post_id": post_id, "found": False, "chain": []}
    prev = set()
    for r in rows:  # hop 0 = origin, so walk from the origin outwards
        techs = set(r["techniques"])
        r["added_techniques"] = sorted(techs - prev) if r["hop"] > 0 else sorted(techs)
        prev = techs
    origin, latest = rows[0], rows[-1]
    return {"post_id": post_id, "found": True, "hops": latest["hop"], "origin": origin, "chain": rows}


# Relate reports cosine similarity on a 0-1 scale, (1 + cos) / 2, so 0.5 means unrelated.
# Calibrated on the demo data (see tests/test_match.py).
THRESHOLD = {"hash": 0.62, "ai": 0.82}
RELATED = {"hash": 0.62, "ai": 0.72}


def match(db, text: str, k: int = 5, mode: str = "auto") -> dict:
    """mode: "ai" (multilingual model), "hash" (built-in word hashing) or "auto" (ai if installed)."""
    if mode == "auto":
        mode = "ai" if semantic.available() else "hash"
    if mode == "ai":
        rows = db.execute(CYPHER["match_semantic"], {"embedding": semantic.embed_one(text), "k": k}).data()
    else:
        rows = db.execute(CYPHER["match"], {"embedding": embed(text), "k": k}).data()
    threshold = THRESHOLD[mode]
    votes = {}
    for r in rows:
        if r["narrative_id"] and r["score"] >= threshold:
            votes.setdefault(r["narrative_id"], []).append(r["score"])
    best = max(votes.items(), key=lambda kv: (len(kv[1]), max(kv[1])), default=None)
    verdict = None
    if best:
        nid, scores = best
        summary = next(r["narrative"] for r in rows if r["narrative_id"] == nid)
        verdict = {"narrative_id": nid, "narrative": summary, "best_score": max(scores),
                   "supporting_posts": len(scores)}
    related = None
    if not verdict and rows and rows[0]["narrative_id"] and rows[0]["score"] >= RELATED[mode]:
        related = {"narrative_id": rows[0]["narrative_id"], "narrative": rows[0]["narrative"],
                   "score": rows[0]["score"]}
    return {"text": text, "mode": mode, "matches": rows, "verdict": verdict, "related_topic": related}


def gaps(db, narrative_id: str) -> dict:
    rows = db.execute(CYPHER["gaps"], {"narrative_id": narrative_id}).data()
    unreached = [r for r in rows if not r["fact_check_arrived"]]
    return {"narrative_id": narrative_id, "communities": rows,
            "exposed_communities": len(rows), "unreached_communities": len(unreached),
            "unreached_accounts": sum(r["exposed"] for r in unreached)}


def rings(db) -> dict:
    """Coordination clusters found by network analysis (see analysis.py), with their members."""
    clusters = db.execute(CYPHER["clusters"]).data()
    members = {}
    for m in db.execute(CYPHER["all_cluster_members"]).data():   # one query, not one per cluster
        members.setdefault(m.pop("cluster"), []).append(m)
    for c in clusters:
        c["members"] = members.get(c["cluster"], [])
    rule = db.execute(CYPHER["rings_rule"]).data()
    flagged = sum(c["size"] for c in clusters if c["coordinated"])
    return {"clusters": clusters, "coordinated_accounts": flagged, "fixed_rule_would_flag": len(rule)}


def influence(db) -> list:
    return db.execute(CYPHER["influence"]).data()


def narratives(db) -> list:
    return db.execute(CYPHER["narratives"]).data()


def headlines(db) -> list:
    return db.execute(CYPHER["headlines"]).data()


def stats(db) -> dict:
    nodes = {r["label"]: r["c"] for r in db.execute(CYPHER["stats"]).data()}
    rels = {r["t"]: r["c"] for r in db.execute(
        "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c ORDER BY t").data()}
    return {"nodes": nodes, "relationships": rels}
