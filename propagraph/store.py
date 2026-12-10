"""Write the Veridia dataset into a Relate store (propagraph.rl, or a directory for the desk)."""
import json
import shutil
from pathlib import Path

import relate

from . import analysis, semantic
from .embed import DIM
from .generate import build_dataset

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE = ROOT / "propagraph.rl"
SEMANTIC_CACHE = ROOT / "data" / "semantic_vectors.json"


def connect(path=DEFAULT_STORE, read_only=False):
    return relate.connect(str(path), read_only=read_only)


SCHEMA = [
    # Uniqueness constraints: every id is unique, and each constraint owns the index lookups use.
    *[f"CREATE CONSTRAINT {lbl.lower()}_id IF NOT EXISTS FOR (n:{lbl}) REQUIRE n.id IS UNIQUE"
      for lbl in ("Post", "Source", "Account", "Narrative", "Community", "Technique", "FactCheck", "Cluster")],
    f"CREATE VECTOR INDEX post_embedding IF NOT EXISTS FOR (p:Post) ON (p.embedding) "
    f"OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}",
    f"CREATE VECTOR INDEX post_semantic IF NOT EXISTS FOR (p:Post) ON (p.semantic) "
    f"OPTIONS {{indexConfig: {{`vector.dimensions`: {semantic.SEM_DIM}, `vector.similarity_function`: 'cosine'}}}}",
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

SEMANTIC_LOAD = (f"UNWIND $rows AS r MATCH (p:Post {{id: r.id}}) "
                 f"SET p.semantic = vector(r.semantic, {semantic.SEM_DIM}, FLOAT32)")


def semantic_vectors(posts: list) -> dict:
    """AI vectors per post: from the committed cache, or computed (and cached) if the model is installed."""
    cache = json.loads(SEMANTIC_CACHE.read_text(encoding="utf-8")) if SEMANTIC_CACHE.exists() else {}
    want = {p["id"]: p["title"] + ". " + p["text"] for p in posts}
    if all(k in cache for k in want):
        return {k: cache[k] for k in want}
    if not semantic.available():
        return {}
    ids = list(want)
    vecs = semantic.embed_many([want[i] for i in ids])
    cache = dict(zip(ids, vecs))
    SEMANTIC_CACHE.parent.mkdir(exist_ok=True)
    SEMANTIC_CACHE.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    return cache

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
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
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
        sem = semantic_vectors(ds["posts"])
        if sem:
            db.execute(SEMANTIC_LOAD, {"rows": [{"id": k, "semantic": v} for k, v in sem.items()]}).consume()
        found = analysis.run(db)
        db.commit()
        counts = db.execute(
            "MATCH (n) WITH labels(n)[0] AS label, count(*) AS c RETURN label, c ORDER BY label"
        ).data()
        rels = db.execute("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
    finally:
        db.close()
    return {"nodes": {r["label"]: r["c"] for r in counts}, "relationships": rels, "path": str(path),
            "ai_vectors": len(sem), "analysis": found}
