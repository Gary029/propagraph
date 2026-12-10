"""Scale benchmark: does Propagraph hold up beyond the 564-node demo?

Builds a store with N copies of the Veridia world (each copy generated with its own seed and its own
id prefix, so the graph is N times bigger, not N times the same nodes), then times the load, the
network analysis and every query the product runs. Results go to stdout and, with --write, to
docs/benchmark.md.
"""
import platform
import random
import statistics
import time
from pathlib import Path

import relate

from . import analysis
from . import queries as q
from .generate import build_dataset
from .store import NODE_LOADS, REL_LOADS, ROOT, SCHEMA

REL_KEYS = list(REL_LOADS)


def _prefixed(ds: dict, p: str) -> dict:
    out = {}
    for key, rows in ds.items():
        if key in REL_KEYS:
            out[key] = [[f"{p}{r[0]}", f"{p}{r[1]}", *r[2:]] for r in rows]
        else:
            out[key] = [{**r, "id": f"{p}{r['id']}"} for r in rows]
    return out


def _time(fn, repeat=5):
    xs = []
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        xs.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(xs), 1)


def run(copies: int = 50, path: Path | None = None) -> dict:
    path = path or (ROOT / "bench" / f"bench-{copies}.rl")
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        path.unlink()
    db = relate.connect(str(path))
    try:
        for s in SCHEMA[:-1] + [SCHEMA[-2]]:   # indexes + hash vector index (no AI model needed)
            db.execute(s).consume()
        t0 = time.perf_counter()
        db.autocommit = False
        for c in range(copies):
            ds = _prefixed(build_dataset(seed=1000 + c), f"w{c:03d}-")
            for key, stmt in NODE_LOADS.items():
                db.execute(stmt, {"rows": ds[key]}).consume()
            for key, stmt in REL_LOADS.items():
                db.execute(stmt, {"rows": ds[key]}).consume()
        db.commit()
        load_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        db.autocommit = False
        found = analysis.run(db)
        db.commit()
        analysis_s = time.perf_counter() - t1
        nodes = db.execute("MATCH (n) RETURN count(n) AS c").single()["c"]
        rels = db.execute("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        rng = random.Random(1)
        heads = [r["post_id"] for r in db.execute(
            "MATCH (:Source {type: 'mainstream'})-[:PUBLISHED]->(p:Post)-[:EXPRESSES]->() RETURN p.id AS post_id").data()]
        nars = [r["id"] for r in db.execute("MATCH (n:Narrative) RETURN n.id AS id").data()]
        timings = {
            "trace (5-hop origin)": _time(lambda: q.trace(db, rng.choice(heads))),
            "match (vector search + graph hop)": _time(lambda: q.match(db, "foreign plot to weaken our children with fluoride", mode="hash")),
            "gaps (path existence per community)": _time(lambda: q.gaps(db, rng.choice(nars))),
            "rings (clusters + members)": _time(lambda: q.rings(db), repeat=3),
            "influence (PageRank results)": _time(lambda: q.influence(db)),
        }
    finally:
        db.close()
    size_mb = round(path.stat().st_size / 1e6, 1)
    return {"copies": copies, "nodes": nodes, "relationships": rels, "store_mb": size_mb,
            "load_s": round(load_s, 1), "analysis_s": round(analysis_s, 1), "analysis": found,
            "query_ms_median": timings, "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
            "relate": relate.__version__ if hasattr(relate, "__version__") else "1.6.0"}


def to_markdown(results: list[dict]) -> str:
    lines = ["# Propagraph scale benchmark", "",
             f"Machine: {results[0]['machine']}. Relate {results[0]['relate']} (Python, embedded, single file).",
             "Each row builds N independent copies of the Veridia world (own seed, own ids), runs the network",
             "analysis, then times every product query (median of repeated runs). Reproduce with",
             "`python -m propagraph bench --copies 1 10 50 --write`.", "",
             "| Copies | Nodes | Relationships | Store | Load | Louvain + PageRank | " +
             " | ".join(results[0]["query_ms_median"]) + " |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | " + " | ".join("---:" for _ in results[0]["query_ms_median"]) + " |"]
    for r in results:
        lines.append(f"| {r['copies']} | {r['nodes']:,} | {r['relationships']:,} | {r['store_mb']} MB | {r['load_s']} s | "
                     f"{r['analysis_s']} s | " + " | ".join(f"{v} ms" for v in r["query_ms_median"].values()) + " |")
    lines += ["", "Coordinated clusters found per run: " +
              ", ".join(f"{r['copies']} copies: {r['analysis']['coordinated']} of {r['analysis']['clusters']} clusters"
                        for r in results) + " (one planted ring per copy).", ""]
    return "\n".join(lines)
