# Propagraph

**Propaganda is laundered through a chain of sources. Propagraph shows the chain.**

Propagraph traces how a propaganda narrative travels from an anonymous blog, through fringe sites,
influencers and coordinated accounts, into the mainstream news, and finds the communities that
never received the fact-check. It runs on [Relate](https://relatedb.ai), an embedded graph database,
from the command line, from an AI agent over MCP, and in the browser as WebAssembly.

![Front page: a national headline traced 5 hops back to an anonymous blog](docs/trace.jpg)

> All data in this repo is **fictional**: the country Veridia, its outlets, influencers, accounts and claims are invented.

## Use case

Fact-checkers debunk one article at a time, but propaganda works as a chain, and the chain is invisible
when you look at any single post:

1. An anonymous blog makes a claim.
2. Fringe sites rewrite it and cite each other, adding loaded language and fear.
3. An influencer shares it to hundreds of thousands of followers.
4. A ring of coordinated accounts boosts it within minutes.
5. A mainstream outlet reports that "residents are asking" about it.

By the end, nobody remembers where it started, and the correction reaches only part of the audience.
The research behind this:

- 81 countries used organised social media manipulation in 2020 ([Oxford Internet Institute](https://demtech.oii.ox.ac.uk/wp-content/uploads/sites/127/2021/01/CyberTroop-Report-2020-v.2.pdf)).
- Misinformation and disinformation rank #2 of 33 global risks for the next two years ([WEF Global Risks Report 2026](https://www3.weforum.org/docs/WEF_Global_Risks_Report_2026.pdf)).
- Graphika traced 44 fake personas whose content was laundered onto 138 websites, including real news outlets ([Graphika, 2026](https://www.graphika.com/reports/umbrae-ex-machina)).
- Only 5.8% of tweets in a misinformation network linked to fact-checks, and fact-checking "nearly disappears" toward the network's core ([Shao et al., PLoS ONE 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC5922526)).

**Who it is for:** fact-checkers, journalists, media-literacy teachers, researchers, and AI agents that
need to answer "where did this claim come from?" with evidence.

**The relationships that matter**

| Question | Graph path |
| --- | --- |
| Where did this headline come from? | `(:Post)-[:CITES]->+(origin:Post)` back to a post that cites nothing |
| Is this new text a known narrative, reworded? | vector search on `Post.embedding`, then `(:Post)-[:EXPRESSES]->(:Narrative)` |
| Which communities never saw the fact-check? | `(:Community)<-[:MEMBER_OF]-(:Account)-[:SHARED]->(:Post)-[:EXPRESSES]->(n)` with no path to `(:FactCheck)-[:DEBUNKS]->(n)` |
| What framing was added along the way? | `(:Post)-[:USES_TECHNIQUE]->(:Technique)` at each hop ([SemEval-2020](https://aclanthology.org/2020.semeval-1.186/) technique labels) |
| Who amplifies everything, instantly? | `(:Account)-[:AMPLIFIED {minutes_after}]->(:Post)` across 2+ narratives |

None of these questions can be answered from a single post or a flat table. They are path questions.

## How it uses Relate

- **Mode:** single file, [`propagraph.rl`](propagraph.rl)
- **Why this mode:** the graph *is* the evidence. One portable file can be committed to this repo,
  handed to a fact-checking team, opened offline, and inspected by judges without running anything.
  The store is opened read-only by the CLI and the MCP server, so investigation never alters it.
- **What the graph models:** 562 nodes and 3,284 relationships.

| Node | Count | Relationship | Count |
| --- | ---: | --- | ---: |
| `Source` (anonymous, fringe, influencer, mainstream, fact-check) | 40 | `PUBLISHED` | 203 |
| `Post` (title, text, date, 256-d embedding) | 200 | `CITES` | 114 |
| `Narrative` | 3 | `EXPRESSES` | 117 |
| `Technique` | 8 | `USES_TECHNIQUE` | 224 |
| `Account` | 300 | `SHARED` | 552 |
| `Community` | 8 | `AMPLIFIED` | 1,796 |
| `FactCheck` | 3 | `MEMBER_OF` / `DEBUNKS` | 275 / 3 |

**Relate features used**

- Cypher quantified path patterns (`-[:CITES]->*`) for origin tracing.
- A cosine `VECTOR INDEX` on `Post.embedding` with the `SEARCH` clause, followed by graph hops in the same query.
- The Python package (`relate-db`) for the generator, CLI and MCP server.
- `@relate/relate-wasm` in the browser: the web view loads the graph exported from `propagraph.rl`
  into an in-memory Relate database and runs **the same Cypher** as the CLI, locally.

## Setup and run

Prerequisites: Python 3.10+ (tested on 3.13, Windows 11).

```bash
git clone https://github.com/Gary029/propagraph.git
cd propagraph
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

**First result: trace a national headline back to its origin**

```bash
python -m propagraph trace post-001
```

```
post-001 traces back 5 hops to TruthDrop (anonymous blog) (anonymous), first published 2026-11-02.

  hop 5  [mainstream] Veridia National Broadcaster  2026-11-11 16:32
  hop 4  [influencer] @mama_rina                    2026-11-09 12:04   +Flag-Waving
  hop 3  [fringe] Real Veridia News                 2026-11-07 13:09   +Name Calling
  hop 2  [fringe] The Unfiltered Wire               2026-11-05 15:46   +Appeal to Fear
  hop 1  [fringe] Veridia Patriot Daily             2026-11-03 17:30   +Loaded Language
  hop 0  [anonymous] TruthDrop (anonymous blog)     2026-11-02 19:58   ORIGIN
```

**More commands**

```bash
python -m propagraph narratives                      # the 3 narratives and their fact-checks
python -m propagraph headlines                       # mainstream posts to trace
python -m propagraph match "Foreign governments secretly designed the fluoride rules to make our kids weaker"
python -m propagraph gaps fluoride-plot              # 3 of 8 communities never saw the fact-check
python -m propagraph rings                           # 25 accounts created in one week boost everything
python -m propagraph cypher "MATCH (s:Source)-[:PUBLISHED]->(p:Post) RETURN s.type, count(p)"
python -m propagraph trace post-001 --json           # any command, as JSON
python -m propagraph build                           # regenerate the store from the seeded generator
```

**Browser view (Relate running as WebAssembly in the page)**

```bash
python -m propagraph web                             # opens http://127.0.0.1:8077
```

The web view is laid out as a newspaper, The Propagraph, with six sections:

| Section | What it shows |
| --- | --- |
| Front Page | The trace of a headline back to its origin, hop by hop |
| The Network | A 3D plate of every post, citation and community for one narrative, with the laundering path drawn as a red thread |
| Claim Check | Paste any text; vector search says whether it is a known narrative |
| Corrections | Which communities never saw the fact-check |
| The Amplifiers | The accounts that boost every narrative within minutes |
| Archive Room | A live Cypher console over the whole graph |
| Live Desk | Real coverage of any claim from GDELT, loaded into a second Relate graph in the page |

Every section shows the Cypher that produced it. The 3D plate uses [3d-force-graph](https://github.com/vasturiano/3d-force-graph) (MIT), vendored in `web/vendor/`.

![The Network: the narrative in 3D, with the laundering path as a red thread](docs/network.jpg)

![Corrections: 3 of 8 communities never saw the fact-check](docs/gaps.jpg)

**Live mode: real news coverage from GDELT**

The Veridia demo is fictional on purpose. Live mode checks a claim against real coverage from
[GDELT](https://www.gdeltproject.org/), a free global news index, and loads it into its own Relate store:

```bash
python -m propagraph live "vaccine autism" --lang english
```

It reports when GDELT first saw the claim and in which outlets, **near-duplicate headlines** (copied or syndicated wording), and the countries where the
claim ran but no fact-check was found. The same pipeline runs in the browser's **Live Desk** section.

Be clear about what it can and cannot show:

- GDELT returns headlines, outlets, countries and the time it first saw each article. It does not return article text
  or links between articles, so live mode cannot see real citations.
- `LIKELY_ECHOES` links are inferred by one Cypher query: each headline points to the most similar earlier headline in
  the same language within 72 hours, if the wording is at least 0.6 similar. That catches syndicated or copied
  headlines; it is not proof that any outlet copied another.
- Fact-checks are recognised by domain (PolitiFact, Snopes, AFP Fact Check, TurnBackHoax, Cek Fakta and others) or by
  words such as "fact check" and "hoaks" in the headline or URL.
- GDELT throttles requests heavily, so a check can take a minute. Each run is saved to `live/<claim>.rl` and
  `live/<claim>.json`; the browser's "Open the saved edition" button replays the latest one without the network.

**AI agents over MCP**

The repo ships an MCP server with eight tools: `list_narratives`, `list_headlines`,
`trace_origin`, `match_text`, `debunk_gaps`, `amplifier_rings` and `run_cypher` read the demo store
read-only, and `live_check` runs a live GDELT check.
[`.mcp.json`](.mcp.json) registers it for Claude Code when you open the repo with the venv active:

```bash
claude   # then ask: "Where did the fluoride headline come from, and who never saw the fact-check?"
```

Any other MCP client can run `python -m propagraph.mcp_server` over stdio.

## Where the data lives

| Path | What it is |
| --- | --- |
| [`propagraph.rl`](propagraph.rl) | **The persistent Relate store** (single file). Everything reads from here. |
| [`propagraph/generate.py`](propagraph/generate.py) | Seeded generator for the fictional Veridia dataset (seed 42, fully reproducible) |
| [`propagraph/store.py`](propagraph/store.py) | Schema, vector index and loader that writes `propagraph.rl` |
| [`propagraph/queries.py`](propagraph/queries.py) | Every Cypher query, shared by the CLI, MCP server and web view |
| [`propagraph/live.py`](propagraph/live.py) | Live mode: GDELT fetch, the live schema and the `LIKELY_ECHOES` inference query |
| [`live/`](live/) | Saved live checks: one `.rl` Relate store and the raw GDELT response per claim |
| [`web/graph.json`](web/graph.json) | Export of `propagraph.rl` for the browser (`python -m propagraph export-web`) |
| [`web/vendor/relate/`](web/vendor/relate/) | Unmodified `@relate/relate-wasm` 1.6.0 (Apache-2.0), vendored for offline use |
| [`web/vendor/3d-force-graph/`](web/vendor/3d-force-graph/) | Unmodified `3d-force-graph` 1.80.3 (MIT) for the 3D plate |

## How matching works

Text is embedded with a small deterministic hashing embedder ([`embed.py`](propagraph/embed.py), mirrored
in [`web/app.js`](web/app.js)): word and bigram features hashed into 256 dimensions. It needs no model
download, so the demo runs offline in seconds and the browser produces the same vectors as Python.
For real-world use, swap in a sentence-embedding model; the vector index and queries stay the same.

## Responsible use

- **Fictional data only.** No real outlet, person, account or country is named in the dataset.
- **Patterns, not verdicts.** Propagraph shows citation chains, similarity scores and timing. It never
  labels a person as a propagandist; every result lists the edges behind it so a human can check them.
- **Read-only for agents.** The MCP server opens the store read-only.
- Real-world use needs human review, a correction process and care with personal data.

## Project files

- [DESIGN.md](DESIGN.md): the design system for the web view (a broadsheet newspaper).
- [LICENSE](LICENSE): MIT. The vendored Relate WASM build is Apache-2.0.

Built for the [Relate by Neo4j Hackathon](https://relate.devpost.com/) ("Context, connected").
