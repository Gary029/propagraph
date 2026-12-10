"""Live mode: pull real news coverage of a claim from GDELT into its own Relate store.

GDELT's DOC 2.0 API (https://api.gdeltproject.org, free, no key) returns article headlines,
outlets, languages, countries and the time GDELT first saw each article. It does NOT return
article text or the links between articles, so live mode cannot see real citations. Instead,
one Cypher query infers LIKELY_ECHOES links between near-duplicate headlines: each article points
to the most similar earlier headline in the same language within 72 hours, if the wording is at
least 0.6 similar. That catches syndicated or copied wording; it is labelled as inferred, never proof.

The same loads and queries run in the browser (web/app.js), via web/queries.json.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .embed import DIM, embed, tokens
from .store import connect

LIVE_DIR = Path(__file__).resolve().parent.parent / "live"
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"

FACTCHECK_DOMAINS = {
    "snopes.com", "politifact.com", "factcheck.org", "fullfact.org", "leadstories.com", "checkyourfact.com",
    "africacheck.org", "boomlive.in", "altnews.in", "factly.in", "newschecker.in", "vishvasnews.com",
    "turnbackhoax.id", "cekfakta.com", "maldita.es", "newtral.es", "correctiv.org", "faktisk.no",
    "factcheck.afp.com", "healthfeedback.org", "sciencefeedback.co", "logically.ai", "misbar.com",
}
FACTCHECK_WORDS = re.compile(
    r"fact[- ]?check|debunk|\bhoax|\bhoaks|cek fakta|false claim|misleading|no evidence|fake news|bulo|verificaci",
    re.I)

LIVE_SCHEMA = [
    "CREATE INDEX live_post_id IF NOT EXISTS FOR (p:Post) ON (p.id)",
    "CREATE INDEX live_source_id IF NOT EXISTS FOR (s:Source) ON (s.id)",
    f"CREATE VECTOR INDEX post_embedding IF NOT EXISTS FOR (p:Post) ON (p.embedding) "
    f"OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}",
]

LIVE_LOADS = {
    "narrative": "CREATE (:Narrative {id: $id, summary: $summary, fetched: $fetched, timespan: $timespan})",
    "sources": "UNWIND $rows AS r MERGE (s:Source {id: r.domain}) "
               "ON CREATE SET s.name = r.domain, s.type = r.type, s.country = r.country "
               "MERGE (c:Country {name: r.country}) MERGE (s)-[:IN_COUNTRY]->(c)",
    "posts": f"UNWIND $rows AS r MATCH (s:Source {{id: r.domain}}), (n:Narrative) "
             f"CREATE (p:Post {{id: r.id, title: r.title, url: r.url, published: datetime(r.published), "
             f"language: r.language, embedding: vector(r.embedding, {DIM}, FLOAT32)}}) "
             f"CREATE (s)-[:PUBLISHED]->(p) CREATE (p)-[:EXPRESSES]->(n)",
    "factchecks": "UNWIND $rows AS r MATCH (s:Source {id: r.domain}), (n:Narrative) "
                  "CREATE (f:FactCheck {id: r.id, title: r.title, url: r.url, published: datetime(r.published), "
                  "language: r.language}) CREATE (s)-[:PUBLISHED]->(f) CREATE (f)-[:DEBUNKS]->(n)",
    "echoes": """
MATCH (p:Post), (q:Post)
WHERE q.language = p.language AND q.published < p.published
  AND q.published >= p.published - duration({hours: 72})
WITH p, q, vector.similarity.cosine(p.embedding, q.embedding) AS sim
WHERE sim >= $threshold
WITH p, q, sim ORDER BY sim DESC
WITH p, collect(q)[0] AS q, max(sim) AS sim
CREATE (p)-[:LIKELY_ECHOES {similarity: round(sim, 3),
        lag_hours: duration.inSeconds(q.published, p.published).seconds / 3600}]->(q)
""".strip(),
}

LIVE_CYPHER = {
    "live_summary": """
MATCH (n:Narrative)<-[:EXPRESSES]-(p:Post)<-[:PUBLISHED]-(s:Source)-[:IN_COUNTRY]->(c:Country)
WITH n, count(DISTINCT p) AS articles, count(DISTINCT s) AS outlets, count(DISTINCT c) AS countries,
     min(p.published) AS first_seen, max(p.published) AS last_seen
OPTIONAL MATCH (f:FactCheck)-[:DEBUNKS]->(n)
RETURN n.summary AS claim, articles, outlets, countries, toString(first_seen) AS first_seen,
       toString(last_seen) AS last_seen, count(f) AS fact_checks
""".strip(),
    "live_first_seen": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
OPTIONAL MATCH (s)-[:IN_COUNTRY]->(c:Country)
RETURN p.id AS id, p.title AS title, p.url AS url, toString(p.published) AS published,
       s.name AS outlet, c.name AS country, p.language AS language
ORDER BY p.published LIMIT 10
""".strip(),
    "live_chain": """
MATCH (end:Post)
WHERE NOT ()-[:LIKELY_ECHOES]->(end) OR end.id = $post_id
WITH end ORDER BY CASE WHEN end.id = $post_id THEN 0 ELSE 1 END
MATCH path = (end)-[:LIKELY_ECHOES]->*(root:Post)
WHERE NOT (root)-[:LIKELY_ECHOES]->()
WITH path ORDER BY CASE WHEN nodes(path)[0].id = $post_id THEN 0 ELSE 1 END, length(path) DESC LIMIT 1
UNWIND range(0, length(path)) AS i
WITH path, i, nodes(path)[i] AS p
MATCH (s:Source)-[:PUBLISHED]->(p)
RETURN length(path) - i AS hop, p.id AS post_id, p.title AS title, p.url AS url,
       toString(p.published) AS published, s.name AS outlet, p.language AS language,
       CASE WHEN i < length(path) THEN relationships(path)[i].similarity ELSE null END AS similarity_to_previous
ORDER BY hop
""".strip(),
    "live_gaps": """
MATCH (n:Narrative)<-[:EXPRESSES]-(p:Post)<-[:PUBLISHED]-(:Source)-[:IN_COUNTRY]->(c:Country)
WITH n, c, count(DISTINCT p) AS articles
OPTIONAL MATCH (c)<-[:IN_COUNTRY]-(:Source)-[:PUBLISHED]->(f:FactCheck)-[:DEBUNKS]->(n)
WITH c, articles, count(DISTINCT f) AS fact_checks
RETURN c.name AS country, articles, fact_checks, fact_checks > 0 AS fact_check_published
ORDER BY fact_check_published, articles DESC
""".strip(),
    "live_daily": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
WITH date(p.published) AS day, count(p) AS articles, count(DISTINCT s) AS outlets
RETURN toString(day) AS day, articles, outlets ORDER BY day
""".strip(),
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "claim"


def fetch_gdelt(query: str, timespan: str = "4weeks", maxrecords: int = 250, retries: int = 5) -> list:
    url = GDELT + "?" + urllib.parse.urlencode({
        "query": query, "mode": "ArtList", "maxrecords": str(maxrecords), "format": "json",
        "sort": "DateAsc", "timespan": timespan})
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "propagraph/1.0"})
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            if not body.strip().startswith("{"):
                raise ValueError("GDELT: " + body.strip()[:200])
            return json.loads(body).get("articles", [])
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == retries - 1:
                raise
            time.sleep(20 + 15 * attempt)  # GDELT throttles hard; back off further each time
    return []


def gdelt_time(s: str) -> str:
    # "20261203T213000Z" -> "2026-12-03T21:30:00"
    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}T{s[9:11]}:{s[11:13]}:{s[13:15]}"


def is_factcheck(a: dict) -> bool:
    dom = (a.get("domain") or "").lower()
    return (dom in FACTCHECK_DOMAINS or any(dom.endswith("." + d) for d in FACTCHECK_DOMAINS)
            or bool(FACTCHECK_WORDS.search(a.get("title") or ""))
            or bool(re.search(r"fact-?check|cek-fakta|hoaks", a.get("url") or "", re.I)))


def claim_words(query: str) -> set:
    """Key words of the claim, without GDELT operators, stemmed like the embedder."""
    plain = re.sub(r"[a-z0-9]+:\S+", " ", query.lower())
    return set(tokens(plain))


def on_topic(title: str, words: set) -> bool:
    """The headline must contain the claim's key words (all of them, up to two)."""
    stems = {t[:5] for t in tokens(title or "")}
    return sum(1 for w in words if w[:5] in stems) >= min(2, len(words))


def gdelt_query(claim: str, lang: str | None = None) -> str:
    """Longest key word must appear twice, the rest at least once; the headline filter does the rest."""
    words = sorted(claim_words(claim), key=lambda w: (-len(w), w))[:3]
    q = " ".join([f'repeat2:"{words[0]}"'] + words[1:]) if words else claim
    return q + (f" sourcelang:{lang}" if lang else "")


def shape(articles: list, claim: str = "") -> dict:
    posts, fcs, sources, seen = [], [], {}, set()
    words = claim_words(claim)
    for i, a in enumerate(articles):
        if not a.get("url") or a["url"] in seen:
            continue
        if words and not on_topic(a.get("title"), words):
            continue
        seen.add(a["url"])
        fc = is_factcheck(a)
        dom = (a.get("domain") or "unknown").lower()
        sources.setdefault(dom, {"domain": dom, "type": "factcheck" if fc else "outlet",
                                 "country": a.get("sourcecountry") or "Unknown"})
        row = {"id": f"art-{i + 1:03d}", "title": (a.get("title") or "").strip(), "url": a["url"],
               "published": gdelt_time(a["seendate"]), "language": a.get("language") or "Unknown",
               "domain": dom}
        if fc:
            fcs.append(row)
        else:
            row["embedding"] = embed(row["title"])
            posts.append(row)
    return {"sources": list(sources.values()), "posts": posts, "factchecks": fcs}


def build_live(query: str, timespan: str = "4weeks", threshold: float = 0.6, articles: list | None = None,
               lang: str | None = None) -> Path:
    LIVE_DIR.mkdir(exist_ok=True)
    slug = slugify(query + (" " + lang if lang else ""))
    raw = articles if articles is not None else fetch_gdelt(gdelt_query(query, lang), timespan)
    (LIVE_DIR / f"{slug}.json").write_text(json.dumps(
        {"claim": query, "lang": lang, "timespan": timespan, "fetched": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "articles": raw}, ensure_ascii=False, indent=1), encoding="utf-8")
    data = shape(raw, query)
    if not data["posts"]:
        raise ValueError(f"GDELT returned {len(raw)} articles, but no headline mentions the claim. Try other key words or a longer timespan.")
    path = LIVE_DIR / f"{slug}.rl"
    if path.exists():
        path.unlink()
    db = connect(path)
    try:
        for s in LIVE_SCHEMA:
            db.execute(s).consume()
        db.autocommit = False
        db.execute(LIVE_LOADS["narrative"], {"id": slug, "summary": query, "timespan": timespan,
                                             "fetched": time.strftime("%Y-%m-%dT%H:%M:%S")}).consume()
        db.execute(LIVE_LOADS["sources"], {"rows": data["sources"]}).consume()
        db.execute(LIVE_LOADS["posts"], {"rows": data["posts"]}).consume()
        db.execute(LIVE_LOADS["factchecks"], {"rows": data["factchecks"]}).consume()
        db.execute(LIVE_LOADS["echoes"], {"threshold": threshold}).consume()
        db.commit()
    finally:
        db.close()
    return path


def report(path: Path) -> dict:
    db = connect(path, read_only=True)
    try:
        out = {"summary": db.execute(LIVE_CYPHER["live_summary"]).data(),
               "first_seen": db.execute(LIVE_CYPHER["live_first_seen"]).data(),
               "chain": db.execute(LIVE_CYPHER["live_chain"], {"post_id": None}).data(),
               "gaps": db.execute(LIVE_CYPHER["live_gaps"]).data(),
               "daily": db.execute(LIVE_CYPHER["live_daily"]).data()}
    finally:
        db.close()
    out["summary"] = out["summary"][0] if out["summary"] else None
    out["store"] = str(path)
    return out
