"""Check one online news article by its address.

    python -m propagraph article https://www.example.com/news/some-story

Reads the page (through the same SSRF guard as live mode), then reports:
  - the outlet's own name, the headline and the publish date from the page
  - sentences that use propaganda techniques (multilingual model proposes, the local LLM confirms if running)
  - published fact-checks on the headline's claim, from the 12,000-claim library, in any language
  - what the article links to, and whether fact-checkers have flagged this outlet or those sources before
  - the same story elsewhere: other outlets in GDELT with the same headline, and who carried it first

The article text is used for the analysis only; it is never stored.
"""
from __future__ import annotations

import math
from collections import Counter

from . import live, semantic
from .embed import embed


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


SAME_AI, SAME_HASH = 0.80, 0.60     # raw cosine; equal to 0.90 and 0.80 on Relate's 0-1 similarity scale


def same_story(headline: str, url: str, articles: list, use_ai: bool) -> list:
    """GDELT articles whose headline tells the same story, earliest first, excluding this article itself."""
    own = live.norm_url(url)
    rows = [a for a in articles if a.get("title") and live.norm_url(a.get("url", "")) != own]
    if not rows:
        return []
    if use_ai:
        vecs = semantic.embed_many([headline] + [a["title"] for a in rows])
        base, cut, sims = vecs[0], SAME_AI, [_cos(vecs[0], v) for v in vecs[1:]]
    else:
        base, cut = embed(headline), SAME_HASH
        sims = [_cos(base, embed(a["title"])) for a in rows]
    out, seen = [], set()
    for a, s in sorted(zip(rows, sims), key=lambda x: x[0]["seendate"]):
        dom = (a.get("domain") or "").lower()
        if s >= cut and dom not in seen:
            seen.add(dom)
            out.append({"outlet": dom, "title": a["title"].strip(), "url": a["url"], "seen": live.gdelt_time(a["seendate"]),
                        "language": a.get("language"), "country": a.get("sourcecountry"), "similarity": round(s, 3)})
    return out


def check(url: str, coverage: bool = True, use_llm: bool | None = None, gdelt_tries: int = 2) -> dict:
    if not live.public_url(url):
        raise ValueError("Only public http(s) addresses can be checked.")
    page = live.read_page(url)
    if not page:
        raise ValueError("The page could not be read (blocked, not HTML, or too large).")
    domain = live.host(url)
    headline = page["headline"] or ""
    out = {"url": url, "domain": domain, "outlet": page["site_name"] or domain, "headline": headline,
           "published": page["published"], "words_read": len(page["text"].split())}

    # 1. technique flags, sentence by sentence
    from . import techniques as T
    sents = T.sentences(page["text"])
    found = T.detect(sents, mode="strict") if sents else []
    candidates = sum(len(r) for r in found)
    if use_llm is None:
        use_llm = T.llm_available()
    if use_llm and candidates:
        found = T.verify(found)
    flags = [d for row in found for d in row]
    out["techniques"] = {"sentences_read": len(sents), "candidates": candidates, "confirmed_by_llm": bool(use_llm),
                         "flags": [{"technique": d["name"], "sentence": d["sentence"], "score": d["score"]} for d in flags],
                         "by_technique": dict(Counter(d["name"] for d in flags).most_common())}

    # 2. fact-checks on the headline's claim, any language
    use_ai = semantic.available()
    from . import factchecks as fc
    if use_ai and fc.LIBRARY.exists() and headline:
        found_fc = fc.search(headline, 5)
        out["factchecks"] = {"fact_checked": found_fc["fact_checked"], "matches": found_fc["matches"]}
    else:
        out["factchecks"] = {"fact_checked": None, "matches": [],
                             "note": "needs requirements-ai.txt and factchecks.rl"}

    # 3. what it links to, and fact-check history of the outlet and its sources
    linked = Counter(live.host(u) for u in page["links"])
    out["links"] = [{"domain": d, "links": n, "factcheck": d in live.FACTCHECK_DOMAINS} for d, n in linked.most_common(12)]
    out["outlet_history"] = fc.outlet_history([domain] + list(linked)) if fc.LIBRARY.exists() else []

    # 4. the same story elsewhere, from GDELT (one request)
    out["same_story"] = None
    if coverage and headline:
        try:
            arts = live.fetch_gdelt(live.gdelt_query(headline), timespan="4weeks", maxrecords=150, retries=gdelt_tries)
            out["same_story"] = same_story(headline, url, arts, use_ai)
        except Exception as e:      # throttling or network: the rest of the check still stands
            out["same_story_error"] = str(e)[:160]
    return out
