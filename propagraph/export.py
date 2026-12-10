"""Export the Relate store for the browser view.

The web page loads web/graph.json into Relate's WebAssembly build and runs the very
same Cypher (web/queries.json) in the browser. graph.json is read out of propagraph.rl,
so the store stays the single source of truth.
"""
import json
from pathlib import Path

from .queries import CYPHER
from .store import DEFAULT_STORE, NODE_LOADS, REL_LOADS, SCHEMA, SEMANTIC_LOAD, connect

WEB = Path(__file__).resolve().parent.parent / "web"

NODE_READS = {
    "sources": "MATCH (s:Source) RETURN s.id AS id, s.name AS name, s.type AS type, s.followers AS followers ORDER BY id",
    "narratives": "MATCH (n:Narrative) RETURN n.id AS id, n.summary AS summary, n.topic AS topic ORDER BY id",
    "techniques": "MATCH (t:Technique) RETURN t.id AS id, t.name AS name, t.description AS description ORDER BY id",
    "communities": "MATCH (c:Community) RETURN c.id AS id, c.name AS name, c.region AS region ORDER BY id",
    "accounts": "MATCH (a:Account) RETURN a.id AS id, a.handle AS handle, "
                "left(toString(a.created), 19) AS created ORDER BY id",
    "factchecks": "MATCH (f:FactCheck) RETURN f.id AS id, f.title AS title, f.text AS text, f.verdict AS verdict, "
                  "left(toString(f.published), 19) AS published ORDER BY id",
    "posts": "MATCH (p:Post) RETURN p.id AS id, p.title AS title, p.text AS text, p.layer AS layer, "
             "left(toString(p.published), 19) AS published, p.embedding AS embedding ORDER BY id",
}

REL_READS = {
    "published": "MATCH (s:Source)-[:PUBLISHED]->(p:Post) RETURN [s.id, p.id] AS r",
    "fc_published": "MATCH (s:Source)-[:PUBLISHED]->(f:FactCheck) RETURN [s.id, f.id] AS r",
    "cites": "MATCH (a:Post)-[:CITES]->(b:Post) RETURN [a.id, b.id] AS r",
    "expresses": "MATCH (p:Post)-[:EXPRESSES]->(n:Narrative) RETURN [p.id, n.id] AS r",
    "uses": "MATCH (p:Post)-[:USES_TECHNIQUE]->(t:Technique) RETURN [p.id, t.id] AS r",
    "member_of": "MATCH (a:Account)-[:MEMBER_OF]->(c:Community) RETURN [a.id, c.id] AS r",
    "shared": "MATCH (a:Account)-[:SHARED]->(p:Post) RETURN [a.id, p.id] AS r",
    "shared_fc": "MATCH (a:Account)-[:SHARED]->(f:FactCheck) RETURN [a.id, f.id] AS r",
    "amplified": "MATCH (a:Account)-[x:AMPLIFIED]->(p:Post) RETURN [a.id, p.id, x.minutes_after] AS r",
    "debunks": "MATCH (f:FactCheck)-[:DEBUNKS]->(n:Narrative) RETURN [f.id, n.id] AS r",
}


# Results of the analysis step (analysis.py) and the AI vectors, read back out of the store so the
# browser graph holds exactly what propagraph.rl holds.
EXTRA_READS = {
    "clusters": "MATCH (c:Cluster) RETURN c.id AS id, c.size AS size, c.density AS density, c.co_boosts AS co_boosts, "
                "c.median_minutes AS median_minutes, toString(c.created_first) AS created_first, "
                "toString(c.created_last) AS created_last, c.created_span_days AS created_span_days, "
                "c.coordinated AS coordinated, c.narratives AS narratives, c.posts_boosted AS posts_boosted, "
                "c.communities AS communities ORDER BY id",
    "in_cluster": "MATCH (a:Account)-[:IN_CLUSTER]->(c:Cluster) RETURN [a.id, c.id] AS r",
    "pagerank": "MATCH (p:Post) WHERE p.pagerank IS NOT NULL RETURN [p.id, p.pagerank] AS r",
    "influence": "MATCH (s:Source) WHERE s.influence IS NOT NULL RETURN [s.id, s.influence] AS r",
    "semantic": "MATCH (p:Post) WHERE p.semantic IS NOT NULL RETURN p.id AS id, p.semantic AS semantic ORDER BY id",
}
EXTRA_LOADS = {
    "clusters": "UNWIND $rows AS c CREATE (:Cluster {id: c.id, size: c.size, density: c.density, co_boosts: c.co_boosts, "
                "median_minutes: c.median_minutes, created_first: date(c.created_first), "
                "created_last: date(c.created_last), created_span_days: c.created_span_days, coordinated: c.coordinated, "
                "narratives: c.narratives, posts_boosted: c.posts_boosted, communities: c.communities})",
    "in_cluster": "UNWIND $rows AS r MATCH (a:Account {id: r[0]}), (c:Cluster {id: r[1]}) "
                  "SET a.cluster = r[1] CREATE (a)-[:IN_CLUSTER]->(c)",
    "pagerank": "UNWIND $rows AS r MATCH (p:Post {id: r[0]}) SET p.pagerank = r[1]",
    "influence": "UNWIND $rows AS r MATCH (s:Source {id: r[0]}) SET s.influence = r[1]",
    "semantic": SEMANTIC_LOAD,
}


def export_web(store=DEFAULT_STORE) -> str:
    db = connect(store, read_only=True)
    try:
        nodes = {}
        for key, stmt in NODE_READS.items():
            rows = db.execute(stmt).data()
            for r in rows:
                if "embedding" in r:
                    r["embedding"] = [round(float(x), 5) for x in r["embedding"].values]
            nodes[key] = rows
        rels = {key: [r["r"] for r in db.execute(stmt).data()] for key, stmt in REL_READS.items()}
        extra = {}
        for key, stmt in EXTRA_READS.items():
            rows = db.execute(stmt).data()
            if key == "semantic":
                rows = [{"id": r["id"], "semantic": [round(float(x), 4) for x in r["semantic"].values]} for r in rows]
            elif "r" in (rows[0] if rows else {}):
                rows = [r["r"] for r in rows]
            extra[key] = rows
    finally:
        db.close()
    WEB.mkdir(exist_ok=True)
    (WEB / "graph.json").write_text(json.dumps({"nodes": nodes, "rels": rels, "extra": extra}, separators=(",", ":")),
                                    encoding="utf-8")
    from .live import FACTCHECK_DOMAINS, LIVE_CYPHER, LIVE_LOADS, LIVE_SCHEMA
    loads = {"schema": SCHEMA, "nodes": NODE_LOADS, "rels": REL_LOADS, "extra": EXTRA_LOADS}
    live = {"schema": LIVE_SCHEMA, "loads": LIVE_LOADS, "cypher": LIVE_CYPHER,
            "factcheck_domains": sorted(FACTCHECK_DOMAINS)}
    (WEB / "queries.json").write_text(json.dumps({"loads": loads, "cypher": CYPHER, "live": live}, indent=2),
                                      encoding="utf-8")
    from .live import LIVE_DIR
    samples = sorted(LIVE_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime) if LIVE_DIR.exists() else []
    if samples:
        export_editions(samples)
    n = sum(len(v) for v in nodes.values())
    m = sum(len(v) for v in rels.values())
    return f"Wrote web/graph.json ({n} nodes, {m} relationships) and web/queries.json"


def export_editions(samples: list) -> None:
    """Every saved live check becomes a web edition (web/editions/<slug>.json) plus an index for the picker.
    Outlet names are read back from each check's own .rl store, so older saves gain them too."""
    from .store import connect
    out = WEB / "editions"
    out.mkdir(exist_ok=True)
    index = []
    for f in reversed(samples):                       # newest first
        d = json.loads(f.read_text(encoding="utf-8"))
        store = f.with_suffix(".rl")
        if store.exists():
            db = connect(store, read_only=True)
            names = {r["d"]: r["n"] for r in db.execute(
                "MATCH (s:Source) WHERE s.name IS NOT NULL AND s.name <> s.id RETURN s.id AS d, s.name AS n").data()}
            d.setdefault("derived", {}).setdefault("outlet_names", {}).update(names)
            outlets = db.execute("MATCH (s:Source)-[:PUBLISHED]->(:Post) RETURN count(DISTINCT s) AS n").data()[0]["n"]
            articles = db.execute("MATCH (p:Post) RETURN count(p) AS n").data()[0]["n"]
        else:
            outlets = articles = None
        (out / f"{f.stem}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        index.append({"slug": f.stem, "claim": d["claim"], "fetched": d["fetched"], "articles": articles, "outlets": outlets})
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (WEB / "live-sample.json").write_text((out / f"{index[0]['slug']}.json").read_text(encoding="utf-8"), encoding="utf-8")
