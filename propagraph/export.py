"""Export the Relate store for the browser view.

The web page loads web/graph.json into Relate's WebAssembly build and runs the very
same Cypher (web/queries.json) in the browser. graph.json is read out of propagraph.rl,
so the store stays the single source of truth.
"""
import json
from pathlib import Path

from .queries import CYPHER
from .store import DEFAULT_STORE, NODE_LOADS, REL_LOADS, SCHEMA, connect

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
    finally:
        db.close()
    WEB.mkdir(exist_ok=True)
    (WEB / "graph.json").write_text(json.dumps({"nodes": nodes, "rels": rels}, separators=(",", ":")),
                                    encoding="utf-8")
    from .live import FACTCHECK_DOMAINS, LIVE_CYPHER, LIVE_LOADS, LIVE_SCHEMA
    loads = {"schema": SCHEMA, "nodes": NODE_LOADS, "rels": REL_LOADS}
    live = {"schema": LIVE_SCHEMA, "loads": LIVE_LOADS, "cypher": LIVE_CYPHER,
            "factcheck_domains": sorted(FACTCHECK_DOMAINS)}
    (WEB / "queries.json").write_text(json.dumps({"loads": loads, "cypher": CYPHER, "live": live}, indent=2),
                                      encoding="utf-8")
    from .live import LIVE_DIR
    samples = sorted(LIVE_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime) if LIVE_DIR.exists() else []
    if samples:
        (WEB / "live-sample.json").write_text(samples[-1].read_text(encoding="utf-8"), encoding="utf-8")
    n = sum(len(v) for v in nodes.values())
    m = sum(len(v) for v in rels.values())
    return f"Wrote web/graph.json ({n} nodes, {m} relationships) and web/queries.json"
