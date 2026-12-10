# Non-functional tests

Measured 10 December 2026 on a Windows 11 laptop. The scale results are in [benchmark.md](benchmark.md).

## Performance

| Check | Result |
|---|---|
| Build the store from scratch (564 nodes, 3,601 relationships, incl. Louvain + PageRank) | about 1.3 s |
| `trace` / `match` / `gaps` / `rings` / `influence` (median of 7) | 0.7 / 0.4 / 1.1 / 4.4 / 0.4 ms |
| 50x scale (28,201 nodes, 176,418 relationships) | trace 1.3 ms, rings 292 ms, 50 of 50 rings found |
| `ask` with the local 7B model | about 14 s, answer correct (5 hops to TruthDrop) |
| Web page: first render | 45 ms DOM ready; Relate WASM store loaded in about 400 ms |
| Web page: download | Relate engine 9.3 MB raw, 3.5 MB gzipped on GitHub Pages. The 1.5 MB 3D library now loads only when The Network is opened. |

## Reliability

| Failure | Behaviour |
|---|---|
| 16 reader threads x 20 traces at once | 0.11 s, 0 errors |
| Store missing | `Relate: store not found. Build it with: python -m propagraph build`, exit 1 |
| Malformed Cypher | Relate's parse error with a caret under the problem, exit 1 |
| Write through CLI `cypher` or Bolt | refused: the store is opened read-only |
| GDELT unreachable | clean `URLError`, nothing written |
| Ollama stopped | clean `URLError`; the detector falls back to prototype-only scoring |
| `neo4j.env` missing | tells the user to copy `neo4j.env.example` |
| Unknown post id | `No post with id post-999.` |
| Two desk writers at once | lock retry, one transaction per report (tests/test_desk.py) |

## Accessibility (WCAG 2.1 AA checks)

- `lang="en"`, landmarks (header, nav, main, footer), heading order with no skipped levels, alt text on the image.
- **Fixed:** the Cypher console textarea now has a label; tabs are linked to their panels (`aria-controls`, `role="tabpanel"`) and follow the WAI-ARIA tabs pattern (arrow keys, Home, End, roving tabindex).
- `:focus-visible` styles and a `prefers-reduced-motion` guard on every transition.
- At 375 px wide: no horizontal page overflow in any section, and no tap target under 24 px.

## Portability and reproducibility

- CI runs the core tests on Ubuntu and Windows, plus an AI job with the models cached.
- 57 tests, all passing: core, analysis, matching, live, desk, Node/Python embedding parity, MCP tools, fact-checks, AI and security.
