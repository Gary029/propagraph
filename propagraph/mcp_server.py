"""Propagraph MCP server: lets an AI agent (Claude Code, Cursor, ...) investigate the graph.

Run:   python -m propagraph.mcp_server
Every tool opens the Relate store read-only, so an agent can never alter the evidence.
"""
from mcp.server.fastmcp import FastMCP

from . import queries as q
from .store import DEFAULT_STORE, connect

mcp = FastMCP("propagraph")


def _db():
    return connect(DEFAULT_STORE, read_only=True)


@mcp.tool()
def list_narratives() -> list:
    """List every known narrative with its post count, first/last sighting and fact-checks."""
    db = _db()
    try:
        return q.narratives(db)
    finally:
        db.close()


@mcp.tool()
def list_headlines() -> list:
    """List mainstream posts that carry a narrative (good starting points for trace_origin)."""
    db = _db()
    try:
        return q.headlines(db)
    finally:
        db.close()


@mcp.tool()
def trace_origin(post_id: str) -> dict:
    """Follow a post's CITES links back to the origin of its claim.
    Returns every hop (source, type, date, text) and the propaganda techniques added at each hop."""
    db = _db()
    try:
        return q.trace(db, post_id)
    finally:
        db.close()


@mcp.tool()
def match_text(text: str, k: int = 5) -> dict:
    """Check whether a piece of text is a known narrative, reworded (vector search + graph hop)."""
    db = _db()
    try:
        return q.match(db, text, k)
    finally:
        db.close()


@mcp.tool()
def debunk_gaps(narrative_id: str) -> dict:
    """Communities whose members shared a narrative, and whether its fact-check ever reached them."""
    db = _db()
    try:
        return q.gaps(db, narrative_id)
    finally:
        db.close()


@mcp.tool()
def amplifier_rings() -> dict:
    """Accounts that boosted 2+ narratives within 10 minutes of publication. Patterns, not verdicts."""
    db = _db()
    try:
        return q.rings(db)
    finally:
        db.close()


@mcp.tool()
def run_cypher(query: str) -> list:
    """Run a read-only Cypher query. Labels: Source, Post, Narrative, Technique, Account, Community,
    FactCheck. Relationships: PUBLISHED, CITES, EXPRESSES, USES_TECHNIQUE, SHARED, AMPLIFIED,
    MEMBER_OF, DEBUNKS. Results are capped at 100 rows."""
    db = _db()
    try:
        # Plan without running: refuse anything that would write, before it touches the store.
        kind = db.classify(query).query_type
        if kind != "r":
            return [{"error": f"refused: this statement would {'write' if 'w' in kind else 'change the schema'}. "
                              "run_cypher is read-only; use file_finding to record a finding."}]
        db.statement_timeout = 5  # seconds; a runaway agent query stops instead of hanging the server
        try:
            return [r.to_dict() if hasattr(r, "to_dict") else dict(r) for r in db.execute(query).fetch(100)]
        except Exception as e:  # agent-ready errors: what failed and whether to retry
            return [{"error": str(e).splitlines()[0], "gql_status": getattr(e, "gql_status", None),
                     "retryable": getattr(e, "retryable", None)}]
    finally:
        db.close()


@mcp.tool()
def live_check(claim: str, lang: str = "english", timespan: str = "4weeks") -> dict:
    """Check REAL news coverage of a claim via GDELT: first sightings, a likely echo chain
    (inferred from timing and headline similarity, not confirmed citations), and countries
    where no fact-check was found. GDELT throttles heavily; this can take a minute."""
    from .live import build_live, report
    return report(build_live(claim, timespan, lang=lang or None))


@mcp.tool()
def check_article(url: str) -> dict:
    """Check one online news article by its address: the outlet's own name, headline and date; sentences
    flagged for propaganda techniques (flags for a person to read, not findings); published fact-checks on
    its claim from 12,000, in any language; what it links to; and the same story at other outlets in GDELT,
    with who had it first. Only public http(s) addresses are fetched. Takes up to a minute."""
    from .article import check
    try:
        return check(url)
    except ValueError as e:
        return {"error": str(e)}


@mcp.tool()
def file_finding(analyst: str, kind: str, summary: str, evidence: list[str]) -> dict:
    """File a finding on the shared investigation desk (desk/ store). Several agents may call this at
    once: Relate admits one writer at a time, so busy calls wait and retry. The finding is committed in
    one transaction, and only if every evidence id (post, narrative, community or cluster id) exists;
    the same finding from two agents is merged and its confirmations count goes up."""
    from .desk import file_one
    return file_one(analyst, kind, summary, evidence)


@mcp.tool()
def list_findings() -> list:
    """Findings on the investigation desk, with how many analysts confirmed each."""
    from .desk import findings
    return findings()


@mcp.tool()
def find_factchecks(claim: str, k: int = 5) -> dict:
    """Search 12,000 real published fact-checks (ClaimReview, 2025 onward, 162 fact-checkers worldwide)
    by meaning and by words, in any language. Returns verdicts, fact-checkers, dates and links."""
    from .factchecks import search
    return search(claim, k)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
