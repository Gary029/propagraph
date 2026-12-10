"""A library of real, published fact-checks (ClaimReview), searchable by meaning and by words.

Source: the Google Data Commons ClaimReview feed (no key):
  https://storage.googleapis.com/datacommons-feeds/claimreview/latest/data.json
About 100,000 fact-checks from fact-checkers worldwide (CC BY-NC 4.0, via Data Commons and
Google Fact Check Tools). Propagraph keeps the ones published from 2025 onward in factchecks.rl:

  (:Claim {text, verdict, date, url, semantic})-[:CHECKED_BY]->(:FactChecker)
  (:Claim)-[:APPEARED_ON]->(:Outlet)      where the fact-checker says the claim appeared
  (:Claim)-[:SAID_BY]->(:Speaker)

Search is hybrid, in one Cypher statement: a vector search on the multilingual embedding and a
full-text search on the claim text are each ranked, then fused with reciprocal-rank fusion (RRF).
"""
import hashlib
import re
import urllib.parse
from datetime import date
from pathlib import Path

import relate

from . import semantic
from .store import ROOT

LIBRARY = ROOT / "factchecks.rl"
FEED = "https://storage.googleapis.com/datacommons-feeds/claimreview/latest/data.json"
SINCE = "2025-01-01"

SCHEMA = [
    "CREATE CONSTRAINT claim_id IF NOT EXISTS FOR (c:Claim) REQUIRE c.id IS UNIQUE",
    "CREATE CONSTRAINT checker_id IF NOT EXISTS FOR (f:FactChecker) REQUIRE f.id IS UNIQUE",
    "CREATE CONSTRAINT outlet_id IF NOT EXISTS FOR (o:Outlet) REQUIRE o.id IS UNIQUE",
    "CREATE CONSTRAINT speaker_name IF NOT EXISTS FOR (s:Speaker) REQUIRE s.name IS UNIQUE",
    "CREATE FULLTEXT INDEX claim_text FOR (c:Claim) ON EACH [c.text] "
    "OPTIONS {indexConfig: {`fulltext.analyzer`: 'standard-folding'}}",
    f"CREATE VECTOR INDEX claim_semantic IF NOT EXISTS FOR (c:Claim) ON (c.semantic) "
    f"OPTIONS {{indexConfig: {{`vector.dimensions`: {semantic.SEM_DIM}, `vector.similarity_function`: 'cosine'}}}}",
]

LOADS = {
    "claims": f"UNWIND $rows AS r CREATE (:Claim {{id: r.id, text: r.text, verdict: r.verdict, date: date(r.date), "
              f"url: r.url, semantic: vector(r.semantic, {semantic.SEM_DIM}, FLOAT32)}})",
    "checkers": "UNWIND $rows AS r MATCH (c:Claim {id: r.claim}) MERGE (f:FactChecker {id: r.domain}) "
                "ON CREATE SET f.name = r.name CREATE (c)-[:CHECKED_BY]->(f)",
    "outlets": "UNWIND $rows AS r MATCH (c:Claim {id: r.claim}) MERGE (o:Outlet {id: r.domain}) "
               "CREATE (c)-[:APPEARED_ON]->(o)",
    "speakers": "UNWIND $rows AS r MATCH (c:Claim {id: r.claim}) MERGE (s:Speaker {name: r.name}) "
                "CREATE (c)-[:SAID_BY]->(s)",
}

# Hybrid search: vector ranks and full-text ranks fused by reciprocal-rank fusion (k = 60).
HYBRID = f"""
CALL {{
  MATCH (c:Claim)
  SEARCH c IN (VECTOR INDEX claim_semantic FOR vector($embedding, {semantic.SEM_DIM}, FLOAT32) LIMIT 20) SCORE AS s
  WITH c, s ORDER BY s DESC
  WITH collect(c) AS cs, collect(s) AS ss
  UNWIND range(0, size(cs) - 1) AS i
  RETURN cs[i] AS c, 1.0 / (60 + i + 1) AS rrf, ss[i] AS meaning, null AS words
  UNION ALL
  MATCH (c:Claim)
  SEARCH c IN (FULLTEXT INDEX claim_text FOR $words LIMIT 20) SCORE AS s
  WITH c, s ORDER BY s DESC
  WITH collect(c) AS cs, collect(s) AS ss
  UNWIND range(0, size(cs) - 1) AS i
  RETURN cs[i] AS c, 1.0 / (60 + i + 1) AS rrf, null AS meaning, ss[i] AS words
}}
WITH c, sum(rrf) AS fused, max(meaning) AS meaning, max(words) AS words
MATCH (c)-[:CHECKED_BY]->(f:FactChecker)
OPTIONAL MATCH (c)-[:APPEARED_ON]->(o:Outlet)
RETURN c.text AS claim, c.verdict AS verdict, toString(c.date) AS date, c.url AS url, f.name AS checker,
       round(fused, 5) AS fused, round(meaning, 3) AS meaning, round(words, 3) AS words,
       collect(DISTINCT o.id)[0..5] AS appeared_on
ORDER BY fused DESC LIMIT $k
""".strip()

OUTLET_HISTORY = """
UNWIND $domains AS d
MATCH (o:Outlet {id: d})<-[:APPEARED_ON]-(c:Claim)-[:CHECKED_BY]->(f:FactChecker)
WITH d, count(DISTINCT c) AS claims, count(DISTINCT f) AS checkers, collect(DISTINCT c.verdict)[0..4] AS verdicts,
     max(c.date) AS latest
RETURN d AS outlet, claims, checkers, verdicts, toString(latest) AS latest
ORDER BY claims DESC
""".strip()

STATS = """
MATCH (c:Claim) WITH count(c) AS claims, min(c.date) AS first, max(c.date) AS last
MATCH (f:FactChecker) WITH claims, first, last, count(f) AS checkers
MATCH (o:Outlet) RETURN claims, checkers, count(o) AS outlets, toString(first) AS first, toString(last) AS last
""".strip()

MEANING_CUT = 0.8   # Relate's 0-1 scale: below this the best fact-check is about something else


def _host(url: str) -> str:
    h = urllib.parse.urlsplit(url or "").netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def _clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).replace("�", "'").strip()


def read_feed(path: Path, since: str = SINCE) -> list[dict]:
    import ijson
    today = date.today().isoformat()
    out, seen = [], set()
    with open(path, "rb") as f:
        for el in ijson.items(f, "dataFeedElement.item"):
            for cr in (el.get("item") or []):
                text, day = _clean(cr.get("claimReviewed")), (cr.get("datePublished") or "")[:10]
                if not text or not (since <= day <= today) or not re.match(r"\d{4}-\d{2}-\d{2}$", day):
                    continue
                url = cr.get("url") or ""
                cid = hashlib.sha1((url + "|" + text).encode("utf-8")).hexdigest()[:16]
                if cid in seen:
                    continue
                seen.add(cid)
                author = cr.get("author") or {}
                item = cr.get("itemReviewed") or {}
                speaker = (item.get("author") or {}).get("name") if isinstance(item.get("author"), dict) else None
                appearances = []
                for a in (item.get("appearance") or []):
                    u = a.get("url") if isinstance(a, dict) else a
                    h = _host(u) if isinstance(u, str) else ""
                    if h and h != _host(url):
                        appearances.append(h)
                out.append({"id": cid, "text": text[:600], "verdict": _clean((cr.get("reviewRating") or {}).get("alternateName"))[:80],
                            "date": day, "url": url, "checker": _clean(author.get("name")) or _host(url),
                            "checker_domain": _host(author.get("url") or url), "speaker": _clean(speaker)[:120],
                            "appeared_on": sorted(set(appearances))[:10]})
    return out


def build_library(feed_path: Path, out: Path = LIBRARY, since: str = SINCE) -> dict:
    rows = read_feed(Path(feed_path), since)
    vectors = semantic.embed_many([r["text"] for r in rows])
    for r, v in zip(rows, vectors):
        r["semantic"] = v
    if out.exists():
        out.unlink()
    db = relate.connect(str(out))
    try:
        for s in SCHEMA:
            db.execute(s).consume()
        db.autocommit = False
        for i in range(0, len(rows), 2000):
            db.execute(LOADS["claims"], {"rows": rows[i:i + 2000]}).consume()
        db.execute(LOADS["checkers"], {"rows": [{"claim": r["id"], "domain": r["checker_domain"], "name": r["checker"]} for r in rows]}).consume()
        db.execute(LOADS["outlets"], {"rows": [{"claim": r["id"], "domain": d} for r in rows for d in r["appeared_on"]]}).consume()
        db.execute(LOADS["speakers"], {"rows": [{"claim": r["id"], "name": r["speaker"]} for r in rows if r["speaker"]]}).consume()
        db.commit()
        stats = db.execute(STATS).single()
    finally:
        db.close()
    return {**dict(stats), "store": str(out), "store_mb": round(out.stat().st_size / 1e6, 1)}


def _words(text: str) -> str:
    """Full-text query from free text: plain words only (Lucene operators and quotes removed)."""
    return " ".join(re.findall(r"\w{3,}", text, re.UNICODE)[:12]) or text


def search(text: str, k: int = 5, path: Path = LIBRARY) -> dict:
    if not path.exists():
        return {"available": False, "reason": "factchecks.rl not built (python -m propagraph factchecks --build)"}
    db = relate.connect(str(path), read_only=True)
    try:
        rows = db.execute(HYBRID, {"embedding": semantic.embed_one(text), "words": _words(text), "k": k}).data()
    finally:
        db.close()
    strong = [r for r in rows if (r["meaning"] or 0) >= MEANING_CUT]
    return {"available": True, "query": text, "matches": rows, "fact_checked": bool(strong), "strong_matches": len(strong)}


def outlet_history(domains: list[str], path: Path = LIBRARY) -> list:
    if not path.exists() or not domains:
        return []
    db = relate.connect(str(path), read_only=True)
    try:
        return db.execute(OUTLET_HISTORY, {"domains": sorted(set(domains))}).data()
    finally:
        db.close()


def stats(path: Path = LIBRARY) -> dict:
    db = relate.connect(str(path), read_only=True)
    try:
        return dict(db.execute(STATS).single())
    finally:
        db.close()
