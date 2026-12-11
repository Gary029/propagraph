# Security review (OWASP Top 10, 2021)

Reviewed 10 December 2026 against every entry point: the web page, the CLI, the MCP server, `relate serve`, the
live-news fetcher, the local AI, the Aura round trip and CI. Each fix has a regression test in
`tests/test_security.py` (15 tests).

| OWASP | Where it could bite | Status |
|---|---|---|
| A01 Broken access control | `relate serve` and the web server | Both bind to 127.0.0.1 only, `relate serve` runs `--read-only` (a `CREATE` over Bolt is refused). MCP `run_cypher` and `ask` pass every query through Relate's `classify()` and refuse anything that is not read-only. The desk is the only writer, and every report is checked against the evidence. |
| A02 Cryptographic failures / secrets | Aura credentials | `neo4j.env` is git-ignored and never tracked (test). A scan of tracked files and full git history found no keys, tokens or passwords. Relate reads the file itself; no credential goes on a command line. |
| A03 Injection: Cypher | queries, `ask` | All data goes in as `$parameters`. The one f-string with a name read from the store (`ask.schema`) now escapes backticks. The CLI `cypher` command opens the store read-only. |
| A03 Injection: XSS | web page shows text from real news sites | All text goes through `esc()`. **Fixed:** links from GDELT and ClaimReview could carry a `javascript:` or `data:` URL; `safeUrl()` now allows only http(s). Dates from feeds are escaped too. **Added:** a Content-Security-Policy (`object-src 'none'`, scripts only from this site and jsDelivr) and `no-referrer`. |
| A03 Injection: terminal | CLI prints news headlines | **Fixed:** control characters are stripped, so a headline cannot carry terminal escape sequences. |
| A03 Injection: prompt | article sentences go to the local LLM judge | **Fixed:** the sentence is fenced as data, fence markers are stripped, and only an exact `YES` or `NO` is accepted, so instructions hidden in an article can flip at most one review flag. The model cannot write: `ask` is gated by `classify()` and a 5 s timeout. |
| A04 Insecure design | the detector could be read as a verdict | Technique hits are labelled "flags for review", and near-duplicates are "inferred, not confirmed citations". |
| A05 Security misconfiguration | CI | **Fixed:** `tests.yml` now has `permissions: contents: read`. `pages.yml` keeps only what Pages needs. |
| A06 Vulnerable components | Python packages | `pip-audit`: the only finding was pip itself (PYSEC-2026-3721), upgraded to 26.3.1. **Added** Dependabot for pip and GitHub Actions. |
| A07 Identification and authentication | `relate serve --auth none` | Acceptable only because it is loopback and read-only. Do not expose it on a network without `--auth`. |
| A08 Software and data integrity | CI actions, CDN | **Fixed:** every GitHub Action is pinned to a commit SHA. The Relate WASM engine and 3D library are vendored, not loaded from a CDN. transformers.js (optional in-browser AI) comes from jsDelivr at a pinned version, and the CSP limits scripts to that host. |
| A09 Logging and monitoring | the desk | Every accepted and rejected report is recorded with its analyst and evidence. Errors now print Relate's message, not a stack trace. |
| A10 SSRF | live mode fetches every article URL GDELT returns; `article` fetches a URL the user gives | **Fixed:** `public_url()` resolves the host and refuses loopback, private, link-local (cloud metadata), multicast and non-http(s) targets, and every redirect is re-checked. A hostile feed entry cannot reach Ollama, `relate serve`, the LAN or 169.254.169.254. |

## Known limits

- The browser console (Archive Room) runs any Cypher the visitor types, but only on their own in-memory copy.
- Relate CLI sends anonymous usage metrics by default; turn them off with `relate telemetry off`.

## The online API (Cloud Run)

`propagraph/api.py` serves the newspaper and two read-only checks (`/api/article`, `/api/factcheck`) on Google
Cloud Run. It adds a public entry point, so it gets its own controls (tests in `tests/test_api.py`):

| Risk | Control |
|---|---|
| SSRF through `?url=` | the same `public_url()` guard as live mode, every redirect re-checked; 422 for anything else |
| Abuse and cost | 6 article checks and 30 fact-check searches per client per minute; at most 3 article checks at once; Cloud Run capped at 2 instances, 0 when idle |
| Writes | none possible: no write endpoint (POST/PUT/DELETE answer 405), stores opened read-only |
| Information leaks | errors are short messages, never stack traces; `Server` header carries no version |
| Path traversal | static files only from `web/`; `..` paths answer 404 |
| Cross-site use | CORS allowed only for the GitHub Pages demo and local development |
| Clickjacking, MIME sniffing | `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` |
| Secrets in the image | `.dockerignore`/`.gcloudignore` are allow-lists: only the package, `web/`, the two stores and the build files are uploaded; `neo4j.env` never is |
| Prompt injection | the online checks run without the local LLM |
