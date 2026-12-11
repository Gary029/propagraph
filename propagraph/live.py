"""Live mode: pull real news coverage of a claim from GDELT into its own Relate store.

GDELT's DOC 2.0 API (https://api.gdeltproject.org, free, no key) returns article headlines,
outlets, languages, countries and the time GDELT first saw each article, but not article text
or links. So live mode then downloads each article page (up to 250), keeps the articles whose
paragraph text is about the claim (the headline decides when a page cannot be read), and reads
their outbound links. Only the links and the on-topic decision are saved, never the article text:

- CITES {observed: true}: the article links to another article in the same set (a real citation).
- LINKS_TO {links}: the article links to another outlet's site (what the coverage relies on).

Separately, one Cypher query infers LIKELY_ECHOES links between near-duplicate headlines: each article points
to the most similar earlier headline in the same language within 72 hours, if the wording is at
least 0.8 on Relate's 0-1 cosine scale (0.5 = unrelated). That catches syndicated or copied wording; it is labelled as inferred, never proof.

The same loads and queries run in the browser (web/app.js), via web/queries.json.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import semantic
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
               "ON CREATE SET s.name = coalesce(r.name, r.domain), s.type = r.type, s.country = r.country "
               "MERGE (c:Country {name: r.country}) MERGE (s)-[:IN_COUNTRY]->(c)",
    "posts": f"UNWIND $rows AS r MATCH (s:Source {{id: r.domain}}), (n:Narrative) "
             f"CREATE (p:Post {{id: r.id, title: r.title, url: r.url, published: datetime(r.published), "
             f"language: r.language, matched_by: r.matched_by, relevance: r.relevance, "
             f"embedding: CASE WHEN r.embedding IS NULL THEN null ELSE vector(r.embedding, {DIM}, FLOAT32) END}}) "
             f"CREATE (s)-[:PUBLISHED]->(p) CREATE (p)-[:EXPRESSES]->(n)",
    "factchecks": "UNWIND $rows AS r MATCH (s:Source {id: r.domain}), (n:Narrative) "
                  "CREATE (f:FactCheck {id: r.id, title: r.title, url: r.url, published: datetime(r.published), "
                  "language: r.language}) CREATE (s)-[:PUBLISHED]->(f) CREATE (f)-[:DEBUNKS]->(n)",
    "checked": "UNWIND $ids AS id MATCH (p:Post {id: id}) SET p.links_checked = true",
    "semantic": f"UNWIND $rows AS r MATCH (p:Post {{id: r.id}}) "
                f"SET p.semantic = vector(r.semantic, {semantic.SEM_DIM}, FLOAT32)",
    "same_story": """
MATCH (p:Post), (q:Post)
WHERE p.semantic IS NOT NULL AND q.semantic IS NOT NULL AND p.language <> q.language
  AND q.published < p.published AND q.published >= p.published - duration({hours: 72})
WITH p, q, vector.similarity.cosine(p.semantic, q.semantic) AS sim
WHERE sim >= $threshold
WITH p, q, sim ORDER BY sim DESC
WITH p, collect(q)[0] AS q, max(sim) AS sim
CREATE (p)-[:LIKELY_SAME_STORY {similarity: round(sim, 3)}]->(q)
""".strip(),
    "techniques": "UNWIND $rows AS r MATCH (p:Post {id: r.post}) MERGE (t:Technique {id: r.technique}) "
                  "ON CREATE SET t.name = r.name "
                  "CREATE (p)-[:USES_TECHNIQUE {score: r.score, sentence: r.sentence, by: 'ai+llm'}]->(t)",
    "same_story_rows": "UNWIND $rows AS r MATCH (a:Post {id: r.from}), (b:Post {id: r.to}) "
                       "CREATE (a)-[:LIKELY_SAME_STORY {similarity: r.similarity}]->(b)",
    "cites": "UNWIND $rows AS r MATCH (a:Post {id: r.from}) MATCH (b) WHERE (b:Post OR b:FactCheck) AND b.id = r.to "
             "CREATE (a)-[:CITES {observed: true}]->(b)",
    "links_to": "UNWIND $rows AS r MATCH (a:Post {id: r.from}) "
                "MERGE (s:Source {id: r.domain}) ON CREATE SET s.name = r.domain, s.type = r.type "
                "CREATE (a)-[:LINKS_TO {links: r.links}]->(s)",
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
     count(DISTINCT p.language) AS languages, min(p.published) AS first_seen, max(p.published) AS last_seen
OPTIONAL MATCH (f:FactCheck)-[:DEBUNKS]->(n)
RETURN n.summary AS claim, articles, outlets, countries, languages, toString(first_seen) AS first_seen,
       toString(last_seen) AS last_seen, count(f) AS fact_checks
""".strip(),
    # the 3D spread: every article with its country and language, and every link between two articles
    "live_spread_posts": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
OPTIONAL MATCH (s)-[:IN_COUNTRY]->(c:Country)
RETURN p.id AS id, p.title AS title, toString(p.published) AS published, s.name AS outlet,
       coalesce(c.name, 'Unknown') AS country, p.language AS language, p.matched_by AS matched_by, p.url AS url
ORDER BY published
""".strip(),
    "live_spread_links": """
MATCH (a:Post)-[r:CITES|LIKELY_ECHOES|LIKELY_SAME_STORY]->(b:Post)
RETURN a.id AS source, b.id AS target, type(r) AS kind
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
MATCH path = (end)-[:LIKELY_ECHOES]->{0,20}(root:Post)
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
    "live_cited_sources": """
MATCH (p:Post)-[l:LINKS_TO]->(s:Source)
RETURN s.id AS domain, s.type AS source_type, count(DISTINCT p) AS citing_articles, sum(l.links) AS links
ORDER BY citing_articles DESC, links DESC LIMIT 10
""".strip(),
    "live_citations": """
MATCH (a:Post)-[:CITES]->(b)
MATCH (sa:Source)-[:PUBLISHED]->(a), (sb:Source)-[:PUBLISHED]->(b)
RETURN sa.name AS from_outlet, a.title AS from_title, sb.name AS to_outlet, b.title AS to_title,
       b:FactCheck AS to_factcheck, toString(a.published) AS published
ORDER BY published
""".strip(),
    "live_syndication": """
MATCH (p:Post)-[:LINKS_TO]->(s:Source)
WITH p, s ORDER BY s.id
WITH p, collect(s.id) AS fingerprint
WHERE size(fingerprint) >= 3
WITH fingerprint, collect(p) AS copies
WHERE size(copies) >= 3
MATCH (o:Source)-[:PUBLISHED]->(c:Post) WHERE c IN copies
RETURN fingerprint, size(copies) AS articles, count(DISTINCT o) AS outlets,
       head(collect(c.title)) AS example_title, collect(DISTINCT o.name)[0..6] AS example_outlets
ORDER BY articles DESC LIMIT 5
""".strip(),
    "live_link_coverage": """
MATCH (p:Post)
RETURN count(p) AS articles, sum(CASE WHEN p.links_checked THEN 1 ELSE 0 END) AS pages_read,
       sum(CASE WHEN (p)-[:LINKS_TO|CITES]->() THEN 1 ELSE 0 END) AS with_outbound_links
""".strip(),
    "live_languages": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
OPTIONAL MATCH (s)-[:IN_COUNTRY]->(c:Country)
WITH p.language AS language, count(DISTINCT p) AS articles, min(p.published) AS first_seen,
     collect(DISTINCT c.name) AS countries,
     sum(CASE WHEN p.matched_by = 'ai' THEN 1 ELSE 0 END) AS matched_by_ai
RETURN language, articles, toString(first_seen) AS first_seen, countries[0..4] AS countries, matched_by_ai
ORDER BY first_seen
""".strip(),
    "live_same_story": """
MATCH (a:Post)-[r:LIKELY_SAME_STORY]->(b:Post)
MATCH (sa:Source)-[:PUBLISHED]->(a), (sb:Source)-[:PUBLISHED]->(b)
RETURN a.language AS language, sa.name AS outlet, a.title AS title, toString(a.published) AS published,
       b.language AS earlier_language, sb.name AS earlier_outlet, b.title AS earlier_title, r.similarity AS similarity
ORDER BY similarity DESC LIMIT 10
""".strip(),
    "live_techniques": """
MATCH (p:Post)-[u:USES_TECHNIQUE]->(t:Technique)
WITH t, count(DISTINCT p) AS articles, count(DISTINCT u.sentence) AS distinct_sentences,
     round(avg(u.score), 3) AS mean_score, collect(DISTINCT p.language) AS languages
MATCH (every:Post)
WITH t, articles, distinct_sentences, mean_score, languages, count(every) AS total
RETURN t.name AS technique, distinct_sentences, articles, round(100.0 * articles / total, 1) AS share_pct,
       mean_score, languages
ORDER BY distinct_sentences DESC, articles DESC
""".strip(),
    "live_daily": """
MATCH (s:Source)-[:PUBLISHED]->(p:Post)
WITH date(p.published) AS day, count(p) AS articles, count(DISTINCT s) AS outlets
RETURN toString(day) AS day, articles, outlets ORDER BY day
""".strip(),
}


SKIP_LINK_DOMAINS = re.compile(
    r"(^|\.)(facebook|twitter|x|linkedin|instagram|pinterest|reddit|whatsapp|telegram|tiktok|youtube|google|"
    r"googleapis|gstatic|apple|doubleclick|amazon|amzn|bit|flipboard|newsbreak|feedburner|gravatar|"
    r"wordpress|disqus|cloudflare|addtoany|sharethis|tumblr|threads|bsky|mastodon|spotify|t)\.[a-z.]+$")


class _Links(HTMLParser):
    """Collects links that sit inside paragraph text, where journalists put their citations.
    Menus, footers, share bars and ownership boilerplate live outside <p> and are ignored."""

    def __init__(self):
        super().__init__()
        self.hrefs = []
        self.text = []
        self.in_p = 0
        self.site_name = None
        self.meta = {}          # og:title, article:published_time and similar, first value wins
        self.title = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = dict(attrs)
            key = (a.get("property") or a.get("name") or "").lower()
            if key in ("og:site_name", "application-name") and not self.site_name:
                self.site_name = a.get("content")
            if key and a.get("content") and key not in self.meta:
                self.meta[key] = a.get("content")
        if tag == "title":
            self.in_title = True
        if tag == "p":
            self.in_p += 1
        elif tag == "a" and self.in_p:
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "p" and self.in_p:
            self.in_p -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if self.in_p:
            self.text.append(data)


def host(url: str) -> str:
    h = urllib.parse.urlsplit(url).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def norm_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return host(url) + parts.path.rstrip("/").lower()


def public_url(url: str) -> bool:
    """SSRF guard: only http(s) URLs whose host resolves to public addresses. A hostile feed entry must not make
    the fetcher reach localhost (Ollama, relate serve), the LAN, or cloud metadata endpoints."""
    import ipaddress
    import socket
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError, ValueError):
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return True


class _SafeRedirects(urllib.request.HTTPRedirectHandler):
    """Every redirect target passes the same public-address check as the first URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise urllib.error.URLError(f"redirect to a non-public address refused: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SafeRedirects)


def read_page(url: str, timeout: int = 12) -> dict | None:
    """Paragraph text and outbound links to OTHER sites from one article page; None if unreadable.
    The text is used only to decide whether the article is about the claim; it is never stored."""
    if not public_url(url):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (propagraph research; link check)"})
        with _opener.open(req, timeout=timeout) as r:
            if "html" not in (r.headers.get("Content-Type") or ""):
                return None
            html = r.read(2_000_000).decode("utf-8", "replace")
    except Exception:
        return None
    parser = _Links()
    try:
        parser.feed(html)
    except Exception:
        pass
    own, out = host(url), []
    for href in parser.hrefs:
        absu = urllib.parse.urljoin(url, href.strip())
        if not absu.startswith(("http://", "https://")):
            continue
        h = host(absu)
        if not h or h == own or h.endswith("." + own) or own.endswith("." + h) or SKIP_LINK_DOMAINS.search(h):
            continue
        out.append(absu)
    m = parser.meta
    headline = m.get("og:title") or m.get("twitter:title") or "".join(parser.title)
    return {"links": sorted(set(out)), "text": " ".join(parser.text), "site_name": site_name(parser.site_name, own),
            "headline": re.sub(r"\s+", " ", headline).strip()[:300],
            "published": m.get("article:published_time") or m.get("og:published_time") or m.get("date") or None}


def site_name(raw, domain: str) -> str | None:
    """The outlet's own published name (og:site_name), cleaned; None when missing or not a plausible name."""
    if not raw:
        return None
    name = re.sub(r"\s+", " ", "".join(ch for ch in str(raw) if ch.isprintable())).strip()
    if not 2 <= len(name) <= 48 or name.lower() in ("home", "news", "website", "wordpress", "index"):
        return None
    if name.islower() and " " not in name:      # "bostonherald": just the address again, less clear than the domain
        return None
    return name


def fetch_pages(urls: list[str], workers: int = 8) -> dict:
    with ThreadPoolExecutor(workers) as pool:
        return dict(zip(urls, pool.map(read_page, urls)))


def link_rows(data: dict, links: dict) -> dict:
    """Turn raw outbound links into CITES (to articles in the set) and LINKS_TO (to other outlets) rows."""
    by_url = {norm_url(r["url"]): r["id"] for r in data["posts"] + data["factchecks"]}
    cites, links_to, checked = [], {}, []
    for p in data["posts"]:
        found = links.get(p["url"])
        if found is None:
            continue
        checked.append(p["id"])
        for u in found:
            target = by_url.get(norm_url(u))
            if target and target != p["id"]:
                cites.append({"from": p["id"], "to": target})
                continue
            d = host(u)
            key = (p["id"], d)
            links_to.setdefault(key, {"from": p["id"], "domain": d, "links": 0,
                                      "type": "factcheck" if d in FACTCHECK_DOMAINS or any(
                                          d.endswith("." + f) for f in FACTCHECK_DOMAINS) else "linked"})
            links_to[key]["links"] += 1
    return {"checked": checked, "cites": cites, "links_to": list(links_to.values())}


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


# Words that describe the post, not the claim: news text about the claim rarely contains them.
GENERIC_WORDS = {
    "photo", "photos", "picture", "pictures", "image", "images", "video", "videos", "footage", "clip", "clips",
    "viral", "says", "said", "say", "claim", "claims", "claimed", "shows", "show", "showing", "shown", "new", "news",
    "report", "reports", "reported", "post", "posts", "posted", "people", "today", "really", "allegedly",
    "foto", "gambar", "beredar", "klaim", "berita", "menunjukkan", "unggahan", "viralnya",
}


def search_words(claim: str) -> list:
    """Whole key words for GDELT (not the trimmed stems used for matching): names and places first (capitalised
    words, in the order written), then the longest remaining words; generic words such as "photos" are dropped.
    The browser's gdeltQuery() in web/query.js follows the same rule (tests/test_live.py checks they agree)."""
    from .embed import _STOP
    text = re.sub(r"[A-Za-z0-9]+:\S+", " ", claim)
    seen, names, rest = set(), [], []
    for raw in re.findall(r"[A-Za-z0-9]+", text):
        w = raw.lower()
        if w in seen or w in _STOP or w in GENERIC_WORDS or len(w) < 3:
            continue
        seen.add(w)
        (names if raw[0].isupper() else rest).append(w)
    rest.sort(key=lambda w: (-len(w), w))
    return (names + rest)[:3]


def gdelt_query(claim: str, lang: str | None = None) -> str:
    """Longest key word must appear twice, the rest at least once; the on-topic filter does the rest."""
    words = search_words(claim)
    if not lang:
        # Global: plain words. GDELT matches them in its English translations of 65 languages;
        # repeat2: only matches original-language text, which would drop most foreign coverage.
        return " ".join(words) or claim
    q = " ".join([f'repeat2:"{words[0]}"'] + words[1:]) if words else claim
    return q + (f" sourcelang:{lang}" if lang else "")


def shape(articles: list, claim: str = "", pages: dict | None = None, allow: set | None = None,
          ai_scores: dict | None = None, ai_cut: float = 0.5, match_info: dict | None = None) -> dict:
    """Keep articles about the claim: decided from the article's paragraph text when the page could be
    read (pages), else from its headline. `allow` replays a saved decision (a set of URLs)."""
    posts, fcs, sources, seen = [], [], {}, set()
    words = claim_words(claim)
    for i, a in enumerate(articles):
        if not a.get("url") or a["url"] in seen:
            continue
        by, score = "words", None
        if allow is not None:
            if a["url"] not in allow:
                continue
            by, score = (match_info or {}).get(a["url"], ("words", None))
        elif words:
            page = (pages or {}).get(a["url"])
            score = (ai_scores or {}).get(a["url"])
            if on_topic((a.get("title") or "") + " " + (page["text"] if page else ""), words):
                by = "words"
            elif score is not None and score >= ai_cut:
                by = "ai"          # about the claim in another language or other words
            else:
                continue
        seen.add(a["url"])
        fc = is_factcheck(a)
        dom = (a.get("domain") or "unknown").lower()
        src = sources.setdefault(dom, {"domain": dom, "name": None, "type": "factcheck" if fc else "outlet",
                                       "country": a.get("sourcecountry") or "Unknown"})
        page = (pages or {}).get(a["url"])
        if page and page.get("site_name") and not src["name"]:
            src["name"] = page["site_name"]
        row = {"id": f"art-{i + 1:03d}", "title": (a.get("title") or "").strip(), "url": a["url"],
               "published": gdelt_time(a["seendate"]), "language": a.get("language") or "Unknown",
               "domain": dom, "matched_by": by, "relevance": None if score is None else round(float(score), 3)}
        if fc:
            fcs.append(row)
        else:
            vec = embed(row["title"])
            row["embedding"] = vec if any(vec) else None   # an empty or symbol-only headline has no word vector
            posts.append(row)
    return {"sources": list(sources.values()), "posts": posts, "factchecks": fcs}


AI_CUT = 0.55         # raw cosine, claim vs headline + opening text; 0.50 let in general vaccine news
SAME_STORY = 0.9      # Relate's 0-1 scale: same story told in two languages


def ai_relevance(query: str, raw: list, pages: dict) -> tuple[dict, dict]:
    """Multilingual relevance of every article to the claim, and each article's vector."""
    seen, urls, texts = set(), [], []
    for a in raw:
        u = a.get("url")
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
            texts.append(((a.get("title") or "") + ". " + (pages.get(u, {}).get("text") or "")[:600]).strip())
    if not urls:
        return {}, {}
    vecs = semantic.embed_many([query] + texts)
    q = vecs[0]
    scores = {u: sum(x * y for x, y in zip(q, v)) for u, v in zip(urls, vecs[1:])}
    return scores, dict(zip(urls, vecs[1:]))


def build_live(query: str, timespan: str = "4weeks", threshold: float = 0.8, articles: list | None = None,
               lang: str | None = None, read_pages: bool = True, links: dict | None = None,
               use_ai: bool | None = None) -> Path:
    """Fetch (or take) articles, keep those about the claim in any language, read their links, store it all.
    use_ai: None = use the multilingual model when installed."""
    LIVE_DIR.mkdir(exist_ok=True)
    slug = slugify(query + (" " + lang if lang else ""))
    raw = articles if articles is not None else fetch_gdelt(gdelt_query(query, lang), timespan)
    if links is not None:          # links given (tests, replays): no page reads
        pages = {u: {"links": l, "text": ""} for u, l in links.items() if l is not None}
    elif read_pages:
        pages = {u: v for u, v in fetch_pages(sorted({a["url"] for a in raw if a.get("url")})[:250]).items() if v}
    else:
        pages = {}
    if use_ai is None:
        use_ai = semantic.available()
    scores, vectors = ai_relevance(query, raw, pages) if use_ai else ({}, {})
    data = shape(raw, query, pages, ai_scores=scores, ai_cut=AI_CUT)
    if not data["posts"]:
        raise ValueError(f"GDELT returned {len(raw)} articles, but none is about the claim (checked "
                         f"{len(pages)} article pages{' with the multilingual model' if use_ai else ''}). "
                         f"Try other key words or a longer timespan.")
    links = {u: v["links"] for u, v in pages.items()}
    derived = link_rows(data, links)
    from . import techniques as T
    if use_ai and T.llm_available():
        # Two stages: the multilingual model proposes sentences (strict cuts), the local LLM confirms each.
        # Only confirmed sentences are kept, as flags for a person to review; scores only are stored.
        texts = [p["title"] + ". " + (pages.get(p["url"], {}).get("text") or "") for p in data["posts"]]
        candidates = T.detect(texts, mode="strict")
        confirmed = T.verify(candidates)
        derived["technique_candidates"] = sum(len(c) for c in candidates)
        import hashlib
        derived["techniques"] = [{"post": p["id"], "technique": d["technique"], "name": d["name"], "score": d["score"],
                                  "sentence": hashlib.sha1(d["sentence"].encode("utf-8")).hexdigest()[:12]}
                                 for p, found in zip(data["posts"], confirmed) for d in found]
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
        db.execute(LIVE_LOADS["checked"], {"ids": derived["checked"]}).consume()
        db.execute(LIVE_LOADS["cites"], {"rows": derived["cites"]}).consume()
        db.execute(LIVE_LOADS["links_to"], {"rows": derived["links_to"]}).consume()
        db.execute(LIVE_LOADS["echoes"], {"threshold": threshold}).consume()
        if derived.get("techniques"):
            db.execute(LIVE_LOADS["techniques"], {"rows": derived["techniques"]}).consume()
        if vectors:
            db.execute(LIVE_LOADS["semantic"], {"rows": [{"id": p["id"], "semantic": vectors[p["url"]]}
                                                         for p in data["posts"]]}).consume()
            db.execute(LIVE_LOADS["same_story"], {"threshold": SAME_STORY}).consume()
        db.commit()
        derived["same_story"] = db.execute(
            "MATCH (a:Post)-[r:LIKELY_SAME_STORY]->(b:Post) RETURN a.id AS from, b.id AS to, "
            "r.similarity AS similarity").data()
    finally:
        db.close()
    from . import factchecks as fc
    if use_ai and fc.LIBRARY.exists():
        found = fc.search(query, 5)
        derived["worldwide_factchecks"] = found["matches"]
        derived["fact_checked"] = found["fact_checked"]
        derived["outlet_history"] = fc.outlet_history([s["domain"] for s in data["sources"]] +
                                                      [r["domain"] for r in derived["links_to"]])
    # outlets' own published names (og:site_name), so a replay can show "BBC News" rather than bbc.com
    derived["outlet_names"] = {src["domain"]: src["name"] for src in data["sources"] if src.get("name")}
    kept = data["posts"] + data["factchecks"]
    (LIVE_DIR / f"{slug}.json").write_text(json.dumps(
        {"claim": query, "lang": lang, "timespan": timespan, "fetched": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "pages_read": len(pages), "multilingual_model": bool(use_ai), "on_topic": [r["url"] for r in kept],
         "match_info": {r["url"]: [r.get("matched_by", "words"), r.get("relevance")] for r in kept},
         "articles": raw, "derived": derived}, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def report(path: Path) -> dict:
    db = connect(path, read_only=True)
    try:
        out = {"summary": db.execute(LIVE_CYPHER["live_summary"]).data(),
               "first_seen": db.execute(LIVE_CYPHER["live_first_seen"]).data(),
               "chain": db.execute(LIVE_CYPHER["live_chain"], {"post_id": None}).data(),
               "gaps": db.execute(LIVE_CYPHER["live_gaps"]).data(),
               "daily": db.execute(LIVE_CYPHER["live_daily"]).data(),
               "cited_sources": db.execute(LIVE_CYPHER["live_cited_sources"]).data(),
               "citations": db.execute(LIVE_CYPHER["live_citations"]).data(),
               "link_coverage": db.execute(LIVE_CYPHER["live_link_coverage"]).data()[0],
               "syndication": db.execute(LIVE_CYPHER["live_syndication"]).data(),
               "languages": db.execute(LIVE_CYPHER["live_languages"]).data(),
               "same_story": db.execute(LIVE_CYPHER["live_same_story"]).data(),
               "techniques": db.execute(LIVE_CYPHER["live_techniques"]).data()}
        saved = path.with_suffix(".json")
        if saved.exists():
            d = json.loads(saved.read_text(encoding="utf-8")).get("derived", {})
            out.update({k: d[k] for k in ("worldwide_factchecks", "fact_checked", "outlet_history") if k in d})
    finally:
        db.close()
    out["summary"] = out["summary"][0] if out["summary"] else None
    out["store"] = str(path)
    return out


def refresh_names(path: Path) -> int:
    """For a saved check: read each outlet's own published name from one of its article pages and store it."""
    from .store import connect
    db = connect(path)
    rows = db.execute("MATCH (s:Source)-[:PUBLISHED]->(p:Post) "
                      "WITH s, head(collect(p.url)) AS url RETURN s.id AS domain, url").data()
    pages = fetch_pages([r["url"] for r in rows])
    names = [{"domain": r["domain"], "name": (pages.get(r["url"]) or {}).get("site_name") or r["domain"]} for r in rows]
    db.execute("UNWIND $rows AS r MATCH (s:Source {id: r.domain}) SET s.name = r.name", {"rows": names}).consume()
    return sum(n["name"] != n["domain"] for n in names)
