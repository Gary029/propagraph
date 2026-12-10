"""The investigation desk: several analyst agents work the same Relate graph at once.

Relate allows one writer per store and any number of readers, and its transactions are isolated
(a reader sees the last committed state; an open transaction is invisible until commit). The desk
is built on exactly that:

- Each analyst runs in its own thread with its own read-only connection, so all of them
  investigate in parallel.
- Analysts never write. They send a report (a list of findings, each naming its evidence nodes)
  to the editor.
- The editor owns the single writer and commits each report as ONE transaction. Before committing
  it re-checks that every piece of evidence exists in the graph; if any is missing the whole
  report is rolled back, so a half-true report never lands.
- Findings are MERGEd on a key, so two analysts who find the same thing produce one finding with
  confirmations = 2 instead of a duplicate.

The desk store is a Relate DIRECTORY store (desk/), not a single file: a directory store lets
read-only connections open alongside the writer, which a single .rl bundle does not.
"""
import queue
import threading
import time
from pathlib import Path

import relate

from . import queries as q
from .store import ROOT, build_store

DESK = ROOT / "desk"

DESK_SCHEMA = [  # uniqueness constraints double as merge keys for `relate push` to Neo4j/Aura
    "CREATE CONSTRAINT finding_key IF NOT EXISTS FOR (f:Finding) REQUIRE f.key IS UNIQUE",
    "CREATE CONSTRAINT analyst_name IF NOT EXISTS FOR (a:Analyst) REQUIRE a.name IS UNIQUE",
]

CHECK_EVIDENCE = "UNWIND $ids AS id OPTIONAL MATCH (x {id: id}) RETURN id, x IS NOT NULL AS found"

FILE_FINDING = """
MERGE (f:Finding {key: $key})
  ON CREATE SET f.kind = $kind, f.summary = $summary, f.confirmations = 1, f.filed_at = datetime()
  ON MATCH SET f.confirmations = f.confirmations + 1
MERGE (a:Analyst {name: $analyst})
MERGE (a)-[:FILED]->(f)
WITH f
UNWIND $evidence AS id
MATCH (x {id: id})
MERGE (f)-[:CITES_EVIDENCE]->(x)
RETURN f.confirmations AS confirmations
""".strip()

FINDINGS = """
MATCH (a:Analyst)-[:FILED]->(f:Finding)
OPTIONAL MATCH (f)-[:CITES_EVIDENCE]->(x)
RETURN f.kind AS kind, f.summary AS summary, f.confirmations AS confirmations,
       collect(DISTINCT a.name) AS analysts, count(DISTINCT x) AS evidence
ORDER BY confirmations DESC, kind, summary
""".strip()


class Evidence(Exception):
    pass


def file_report(db, analyst: str, findings: list[dict]) -> str | None:
    """Commit one analyst's report atomically. Raises Evidence (after rollback) if any evidence is missing."""
    db.autocommit = False
    try:
        for f in findings:
            rows = db.execute(CHECK_EVIDENCE, {"ids": f["evidence"]}).data()
            missing = [r["id"] for r in rows if not r["found"]]
            if missing:
                raise Evidence(f"evidence not in the graph: {', '.join(missing)}")
            db.execute(FILE_FINDING, {"key": f["key"], "kind": f["kind"], "summary": f["summary"],
                                      "analyst": analyst, "evidence": f["evidence"]}).consume()
        return db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.autocommit = True


# ---- analysts: each opens its own read-only snapshot in its own thread ----

def tracer(r, headlines):
    out = []
    for h in headlines:
        t = q.trace(r, h)
        if t["found"]:
            o = t["origin"]
            out.append({"key": f"origin:{o['post_id']}:{h}", "kind": "origin",
                        "summary": f"{h} traces {t['hops']} hops back to {o['source']}",
                        "evidence": [c["post_id"] for c in t["chain"]]})
    return out


def gap_checker(r, _):
    out = []
    for n in q.narratives(r):
        for c in q.gaps(r, n["id"])["communities"]:
            if not c["fact_check_arrived"]:
                cid = r.execute("MATCH (c:Community {name: $n}) RETURN c.id AS id", {"n": c["community"]}).single()["id"]
                out.append({"key": f"gap:{n['id']}:{cid}", "kind": "debunk-gap",
                            "summary": f"{c['community']} saw '{n['id']}' but never the fact-check",
                            "evidence": [n["id"], cid]})
    return out


def ring_hunter(r, _):
    out = []
    for c in q.rings(r)["clusters"]:
        if c["coordinated"]:
            out.append({"key": f"cluster:{c['cluster']}", "kind": "coordinated-cluster",
                        "summary": f"{c['size']} accounts opened within {c['created_span_days']} days boost together",
                        "evidence": [c["cluster"]]})
    return out


def careless(r, _):
    # One real finding plus one about a post that does not exist: the editor must reject the whole report.
    return [{"key": "origin:post-002:post-001", "kind": "origin",
             "summary": "post-001 traces 5 hops back to TruthDrop (anonymous blog)",
             "evidence": ["post-001", "post-002"]},
            {"key": "origin:post-999", "kind": "origin", "summary": "post-999 is the real origin",
             "evidence": ["post-999"]}]


def run_desk(fresh: bool = True) -> dict:
    if fresh or not DESK.exists():
        build_store(DESK)
    writer = relate.connect(str(DESK))
    for s in DESK_SCHEMA:
        writer.execute(s).consume()
    heads = [h["post_id"] for h in q.headlines(writer)]
    half = len(heads) // 2
    analysts = [
        ("Tracer A", tracer, heads[: half + 3]),   # the two tracers overlap on 6 headlines,
        ("Tracer B", tracer, heads[half - 3:]),    # so those findings get confirmations = 2
        ("Gap checker", gap_checker, None),
        ("Ring hunter", ring_hunter, None),
        ("Careless intern", careless, None),
    ]
    inbox: queue.Queue = queue.Queue()

    def work(name, fn, arg):
        t0 = time.perf_counter()
        r = relate.connect(str(DESK), read_only=True)   # own snapshot, own thread
        try:
            inbox.put((name, fn(r, arg), round((time.perf_counter() - t0) * 1000), None))
        except Exception as e:  # a crashed analyst still reports
            inbox.put((name, [], 0, repr(e)))
        finally:
            r.close()

    threads = [threading.Thread(target=work, args=a, name=a[0]) for a in analysts]
    for t in threads:
        t.start()
    log = []
    for _ in threads:   # the editor: single writer, one transaction per report
        name, findings, ms, crash = inbox.get()
        entry = {"analyst": name, "findings": len(findings), "worked_ms": ms}
        if crash:
            entry.update(outcome="crashed", detail=crash)
        else:
            try:
                entry.update(outcome="committed", bookmark=file_report(writer, name, findings))
            except Evidence as e:
                entry.update(outcome="rolled back", detail=str(e))
        log.append(entry)
    for t in threads:
        t.join()
    summary = writer.execute(
        "MATCH (f:Finding) RETURN count(f) AS findings, sum(CASE WHEN f.confirmations > 1 THEN 1 ELSE 0 END) "
        "AS confirmed_twice").single()
    leaked = writer.execute("MATCH (f:Finding {key: 'origin:post-999'}) RETURN count(f) AS n").single()["n"]
    writer.close()
    return {"reports": log, "findings": summary["findings"], "confirmed_by_two": summary["confirmed_twice"],
            "rejected_findings_in_graph": leaked, "store": str(DESK)}


def findings(path: Path = DESK) -> list:
    r = relate.connect(str(path), read_only=True)
    try:
        return r.execute(FINDINGS).data()
    finally:
        r.close()


def file_one(analyst: str, kind: str, summary: str, evidence: list[str], retries: int = 20) -> dict:
    """File a single finding from another process (e.g. an MCP agent). The store admits one writer at a
    time, so a busy store is retried with backoff instead of failing."""
    key = f"{kind}:{':'.join(sorted(evidence))}"
    for attempt in range(retries):
        try:
            w = relate.connect(str(DESK))
        except relate.OperationalError as e:
            if "locked" not in str(e):
                raise
            time.sleep(0.2 * (attempt + 1))
            continue
        try:
            bookmark = file_report(w, analyst, [{"key": key, "kind": kind, "summary": summary, "evidence": evidence}])
            return {"filed": True, "key": key, "bookmark": bookmark}
        except Evidence as e:
            return {"filed": False, "key": key, "reason": str(e)}
        finally:
            w.close()
    return {"filed": False, "key": key, "reason": "store stayed locked by another writer"}
