"""Write the Veridia dataset into a Relate single-file store (propagraph.rl)."""
from pathlib import Path

import relate

from .embed import DIM
from .generate import build_dataset

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE = ROOT / "propagraph.rl"


def connect(path=DEFAULT_STORE, read_only=False):
    return relate.connect(str(path), read_only=read_only)


SCHEMA = [
    "CREATE INDEX post_id IF NOT EXISTS FOR (p:Post) ON (p.id)",
    "CREATE INDEX source_id IF NOT EXISTS FOR (s:Source) ON (s.id)",
    "CREATE INDEX account_id IF NOT EXISTS FOR (a:Account) ON (a.id)",
    "CREATE INDEX narrative_id IF NOT EXISTS FOR (n:Narrative) ON (n.id)",
    f"CREATE VECTOR INDEX post_embedding IF NOT EXISTS FOR (p:Post) ON (p.embedding) "
    f"OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}",
]

NODE_LOADS = {
    "sources": "UNWIND $rows AS r CREATE (:Source {id: r.id, name: r.name, type: r.type, followers: r.followers})",
    "narratives": "UNWIND $rows AS r CREATE (:Narrative {id: r.id, summary: r.summary, topic: r.topic})",
    "techniques": "UNWIND $rows AS r CREATE (:Technique {id: r.id, name: r.name, description: r.description})",
    "communities": "UNWIND $rows AS r CREATE (:Community {id: r.id, name: r.name, region: r.region})",
    "accounts": "UNWIND $rows AS r CREATE (:Account {id: r.id, handle: r.handle, created: datetime(r.created)})",
    "factchecks": "UNWIND $rows AS r CREATE (:FactCheck {id: r.id, title: r.title, text: r.text, "
                  "verdict: r.verdict, published: datetime(r.published)})",
    "posts": f"UNWIND $rows AS r CREATE (:Post {{id: r.id, title: r.title, text: r.text, layer: r.layer, "
             f"published: datetime(r.published), embedding: vector(r.embedding, {DIM}, FLOAT32)}})",
}

REL_LOADS = {
    "published": "UNWIND $rows AS r MATCH (s:Source {id: r[0]}), (p:Post {id: r[1]}) CREATE (s)-[:PUBLISHED]->(p)",
    "fc_published": "UNWIND $rows AS r MATCH (s:Source {id: r[0]}), (f:FactCheck {id: r[1]}) CREATE (s)-[:PUBLISHED]->(f)",
    "cites": "UNWIND $rows AS r MATCH (a:Post {id: r[0]}), (b:Post {id: r[1]}) CREATE (a)-[:CITES]->(b)",
    "expresses": "UNWIND $rows AS r MATCH (p:Post {id: r[0]}), (n:Narrative {id: r[1]}) CREATE (p)-[:EXPRESSES]->(n)",
    "uses": "UNWIND $rows AS r MATCH (p:Post {id: r[0]}), (t:Technique {id: r[1]}) CREATE (p)-[:USES_TECHNIQUE]->(t)",
    "member_of": "UNWIND $rows AS r MATCH (a:Account {id: r[0]}), (c:Community {id: r[1]}) CREATE (a)-[:MEMBER_OF]->(c)",
    "shared": "UNWIND $rows AS r MATCH (a:Account {id: r[0]}), (p:Post {id: r[1]}) MERGE (a)-[:SHARED]->(p)",
    "shared_fc": "UNWIND $rows AS r MATCH (a:Account {id: r[0]}), (f:FactCheck {id: r[1]}) MERGE (a)-[:SHARED]->(f)",
    "amplified": "UNWIND $rows AS r MATCH (a:Account {id: r[0]}), (p:Post {id: r[1]}) "
                 "CREATE (a)-[:AMPLIFIED {minutes_after: r[2]}]->(p)",
    "debunks": "UNWIND $rows AS r MATCH (f:FactCheck {id: r[0]}), (n:Narrative {id: r[1]}) CREATE (f)-[:DEBUNKS]->(n)",
}


def build_store(path=DEFAULT_STORE, seed=None) -> dict:
    path = Path(path)
    if path.exists():
        path.unlink()
    ds = build_dataset() if seed is None else build_dataset(seed)
    db = connect(path)
    try:
        for stmt in SCHEMA:
            db.execute(stmt).consume()
        db.autocommit = False
        for key, stmt in NODE_LOADS.items():
            db.execute(stmt, {"rows": ds[key]}).consume()
        for key, stmt in REL_LOADS.items():
            rows = [list(r) for r in ds[key]]
            db.execute(stmt, {"rows": rows}).consume()
        db.commit()
        counts = db.execute(
            "MATCH (n) WITH labels(n)[0] AS label, count(*) AS c RETURN label, c ORDER BY label"
        ).data()
        rels = db.execute("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
    finally:
        db.close()
    return {"nodes": {r["label"]: r["c"] for r in counts}, "relationships": rels, "path": str(path)}
