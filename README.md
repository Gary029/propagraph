# Propagraph

**Propaganda is laundered through a chain of sources. Propagraph shows the chain.**

Propagraph traces how a propaganda narrative travels from an anonymous blog, through fringe sites,
influencers and coordinated accounts, into the mainstream news, and finds the communities that
never received the fact-check. It runs on [Relate](https://relatedb.ai), an embedded graph database,
from the command line, from AI agents over MCP, and in the browser as WebAssembly. A live mode
checks real news coverage of any claim and reads what that coverage actually cites.

**Try it in your browser, nothing to install: [gary029.github.io/propagraph](https://gary029.github.io/propagraph/)**
(Relate runs inside the page as WebAssembly.)

![Front page: a national headline traced 5 hops back to an anonymous blog](docs/trace.jpg)

> The demo graph is **fictional**: the country Veridia, its outlets, influencers, accounts and claims are
> invented, so the planted chain is always there to find. Live mode uses real, public news coverage.

[![tests](https://github.com/Gary029/propagraph/actions/workflows/tests.yml/badge.svg)](https://github.com/Gary029/propagraph/actions/workflows/tests.yml)

## For judges: two minutes

| | |
| --- | --- |
| **See it** | [gary029.github.io/propagraph](https://gary029.github.io/propagraph/): Relate runs in the page as WebAssembly, nothing to install |
| **Check a real article online** | [propagraph-1074829970097.us-central1.run.app](https://propagraph-1074829970097.us-central1.run.app): the same paper on Google Cloud Run, plus a read-only API: paste any news link on the Live Desk, or search 12,000 fact-checks from Claim Check |
| **Run it** | `pip install -r requirements.txt`, then `python -m propagraph trace post-001` |
| **The stores** | [`propagraph.rl`](propagraph.rl) (single file, 564 nodes, 3,601 relationships), [`factchecks.rl`](factchecks.rl) (12,019 real fact-checks), [`live/vaccine-autism.rl`](live/) (real news), [`desk/`](desk/) (directory store) |

What to look for, each with its evidence:

- **One Cypher path query** traces a national headline 5 hops back to an anonymous blog ([setup](#setup-and-run)).
- **Network analysis written back into the graph** flags 25 of 25 ring accounts and 0 of 10 real fast fans; a fixed rule would flag all 35 ([network analysis](#network-analysis)).
- **Hybrid search in one statement** (vector + full-text, fused) over 12,019 real fact-checks: an Indonesian question finds Indonesian fact-checks ([fact-checks](#has-it-been-fact-checked-before)).
- **Real news, read article by article:** 47 of 78 reports on one claim were a single syndicated story ([live mode](#live-mode-real-news-coverage)).
- **Check any article by its address:** `python -m propagraph article <url>` flags technique sentences, finds fact-checks in any language, and finds the same story at other outlets: one radio item turned up at 82 outlets, 57 word for word ([check one article](#check-one-article)).
- **Local AI with held-out numbers:** technique detection at precision 0.92 / recall 0.88; a local LLM writes Cypher and repairs it from Relate's own errors, 8 of 10 correct ([local AI](#local-ai-that-does-analysis)).
- **Several agents, one graph:** parallel read-only snapshots, one transactional writer, whole-report rollback ([desk](#investigation-desk-several-agents-one-graph)).
- **Neo4j's own tools:** the official driver over `relate serve` (Bolt), Relate's MCP, and a tested Aura round trip, push and pull ([ecosystem](#works-with-the-neo4j-ecosystem)).
- **Scale:** 50 times the data (176,418 relationships), trace still 1.3 ms ([benchmark](#does-it-scale)).

**Contents:** [Use case](#use-case) · [How it uses Relate](#how-it-uses-relate) · [Setup](#setup-and-run) ·
[Neo4j ecosystem](#works-with-the-neo4j-ecosystem) · [Context graph](#the-desk-as-a-context-graph) ·
[The chain, rendered](#the-chain-rendered) · [Fact-checks](#has-it-been-fact-checked-before) ·
[Local AI](#local-ai-that-does-analysis) · [Matching](#multilingual-ai-matching-optional) ·
[Network analysis](#network-analysis) · [Scale](#does-it-scale) · [Desk](#investigation-desk-several-agents-one-graph) ·
[Live mode](#live-mode-real-news-coverage) · [Browser view](#browser-view) · [MCP](#ai-agents-over-mcp) ·
[Tests](#tests) · [Data](#where-the-data-lives) · [Responsible use](#responsible-use)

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
| Where did this headline come from? | `(:Post)-[:CITES]->*(origin:Post)` back to a post that cites nothing |
| Is this text a known narrative, reworded or translated? | vector search on `Post.semantic`, then `(:Post)-[:EXPRESSES]->(:Narrative)` |
| Which communities never saw the fact-check? | `(:Community)<-[:MEMBER_OF]-(:Account)-[:SHARED]->(:Post)-[:EXPRESSES]->(n)` with no path to `(:FactCheck)-[:DEBUNKS]->(n)` |
| What framing was added along the way? | `(:Post)-[:USES_TECHNIQUE]->(:Technique)` at each hop ([SemEval-2020](https://aclanthology.org/2020.semeval-1.186/) labels) |
| Which accounts act as one? | Louvain clusters of accounts that `AMPLIFIED` the same posts within minutes, written back as `(:Account)-[:IN_CLUSTER]->(:Cluster)` |
| Which outlets do the chains depend on? | PageRank over `CITES`, written back as `Source.influence` |
| In real coverage, is this one story or many? | articles whose `LINKS_TO` sets are identical (a shared citation fingerprint) |

None of these questions can be answered from a single post or a flat table. They are path and
structure questions.

## How it uses Relate

Propagraph uses two of Relate's storage modes, each for a reason:

| Store | Mode | Why this mode |
| --- | --- | --- |
| [`propagraph.rl`](propagraph.rl) | **single file** | The graph *is* the evidence. One portable file is committed here, handed to a fact-checking team, opened offline, and inspected by judges without running anything. The CLI and MCP tools open it read-only, so investigation never alters it. |
| [`live/<claim>.rl`](live/) | **single file** | Each live check becomes its own evidence file that can be shared or replayed. |
| [`factchecks.rl`](factchecks.rl) | **single file** | 12,019 real published fact-checks: a reference library every check can consult offline. |
| [`desk/`](desk/) | **directory** | The investigation desk has one writer and several readers working at the same time. A directory store lets read-only connections open while the writer holds it; a single `.rl` bundle admits one process at a time. |

**What the demo graph models:** 564 nodes and 3,601 relationships.

| Node | Count | Relationship | Count |
| --- | ---: | --- | ---: |
| `Source` (anonymous, fringe, influencer, mainstream, fact-check) | 40 | `PUBLISHED` | 203 |
| `Post` (title, text, date, two embeddings, PageRank) | 200 | `CITES` | 114 |
| `Narrative` | 3 | `EXPRESSES` | 117 |
| `Technique` | 8 | `USES_TECHNIQUE` | 226 |
| `Account` | 300 | `SHARED` | 505 |
| `Community` | 8 | `AMPLIFIED {minutes_after}` | 2,123 |
| `FactCheck` | 3 | `MEMBER_OF` / `DEBUNKS` | 275 / 3 |
| `Cluster` (from network analysis) | 2 | `IN_CLUSTER` | 35 |

**Relate features used**

- **Quantified path patterns** (`-[:CITES]->{0,20}`) for origin tracing, bounded because Relate's own `PROFILE`
  advisor flagged the unbounded form, and an `OPTIONAL MATCH` path count that finds communities with no path to
  the fact-check.
- **Hybrid search in one statement**: a vector search and a **full-text index** search over 12,019 fact-checks,
  each ranked inside a `CALL { ... UNION ALL ... }` subquery and fused with reciprocal-rank fusion.
- **Uniqueness constraints** on every id (`REQUIRE n.id IS UNIQUE`): duplicates are refused, and lookups use
  the constraint's index.
- **Agent safety**: `classify()` plans an agent's Cypher without running it and refuses anything that would write;
  `statement_timeout` stops runaway queries; errors return Relate's `gql_status` and `retryable` flag.
- **Two cosine vector indexes**: `post_semantic` (384-d multilingual model) and `post_embedding` (256-d built-in hashing),
  each queried with `SEARCH ... SCORE` and followed by graph hops in the same statement.
- **Transactions**: the store build, every live check and every desk report commit in one transaction;
  the desk rolls back a whole report when its evidence does not check out.
- **One writer, many readers**: the desk's analysts read their own snapshots in parallel while one editor writes.
- **Write-back of analysis**: NetworkX results become `Cluster` nodes, `IN_CLUSTER` relationships and
  `pagerank` / `influence` properties, so every later query reads them as graph data.
- **Three runtimes, one set of Cypher**: the Python package (`relate-db`) for the CLI, MCP server and desk, and
  `@relate/relate-wasm` in the browser, which loads the exported graph and runs **the same queries**.

## Setup and run

Prerequisites: Python 3.10+ (CI runs 3.12 on Ubuntu and Windows).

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

**Everything else**

```bash
python -m propagraph gaps fluoride-plot              # 3 of 8 communities never saw the fact-check
python -m propagraph rings                           # coordination clusters from network analysis
python -m propagraph influence                       # outlets the chains depend on (PageRank)
python -m propagraph match "Foreign governments secretly designed the fluoride rules to make our kids weaker"
python -m propagraph desk                            # five analyst agents investigate at once
python -m propagraph findings                        # what the desk filed
python -m propagraph live "vaccine autism" --saved  # replay the saved real-news check (all languages)
python -m propagraph narratives | headlines | stats
python -m propagraph cypher "MATCH (s:Source)-[:PUBLISHED]->(p:Post) RETURN s.type, count(p)"
python -m propagraph trace post-001 --json           # any command, as JSON
python -m propagraph build                           # regenerate the store from the seeded generator
```

## Works with the Neo4j ecosystem

Propagraph's stores are plain Relate stores, so Neo4j's own tools work on them through the
[`relate` CLI](https://relatedb.ai/docs/get-started/install):

**Bolt and HTTP for Neo4j drivers and tools**

```bash
python -m propagraph serve            # relate serve --database propagraph.rl --read-only --bolt 7687 --http 7474
```

```python
from neo4j import GraphDatabase      # the official Neo4j driver, unchanged
with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=None) as drv:
    recs, _, _ = drv.execute_query(
        "MATCH p = (s:Post {id: 'post-001'})-[:CITES]->{0,20}(r:Post) WHERE NOT (r)-[:CITES]->() "
        "MATCH (src:Source)-[:PUBLISHED]->(r) RETURN length(p) AS hops, src.name AS origin")
    print(recs)   # [<Record hops=5 origin='TruthDrop (anonymous blog)'>]
```

The same example as a script: `python examples/neo4j_driver.py` (with `python -m propagraph serve` running).

To explore it in **Neo4j Browser**, run `relate serve --database propagraph.rl --read-only --bolt 7687 --auth neo4j:<a password you choose>`,
open [browser.neo4j.io](https://browser.neo4j.io), and connect to `bolt://localhost:7687` with that user and password.

**Relate's own MCP server** is registered next to Propagraph's in [`.mcp.json`](.mcp.json)
(`relate serve --mcp stdio --read-only`, tools `read_cypher` and `get_schema`), so an agent gets generic graph access
and the 11 domain tools side by side.

**A shared team graph on Neo4j Aura**: the investigation desk's findings, with the evidence they cite, push to Aura;
any desk pulls a slice back into a local file.

```bash
cp neo4j.env.example neo4j.env        # fill in your Aura instance
python -m propagraph aura push --dry-run
python -m propagraph aura push
python -m propagraph aura pull --kind origin     # into aura-mirror.rl
```

Run against a real AuraDB Free instance: the push sent 257 rows in 3.4 s; a second push created 0 and updated 257
(idempotent, because every label merges on a Relate uniqueness constraint); the pull brought the 20 origin findings,
their 26 confirmations and their evidence back into [`aura-mirror.rl`](aura-mirror.rl). Vectors stay local: the push
sends a copy made with `relate clone` without them, after the first attempt showed that Aura's 64-bit lists cannot
come back into Relate's 32-bit vectors without losing precision ([round-trip notes](docs/aura-round-trip.md)).

**neo4j-viz**: `python -m propagraph viz` renders the laundering chain and the coordinated ring as Neo4j's interactive
graph view ([docs/viz-trace.html](docs/viz-trace.html), [docs/viz-ring.html](docs/viz-ring.html)) straight from a
Relate cursor via `relate.viz.to_visualization_graph`. Install the extras with `pip install -r requirements-neo4j.txt`.

## The desk as a context graph

The investigation desk keeps more than answers. Every finding records **who** filed it, **what evidence path** it
cites, and **how many analysts confirmed it**: decision traces stored as graph data
(`(:Analyst)-[:FILED]->(:Finding)-[:CITES_EVIDENCE]->(:Post|:Narrative|:Community|:Cluster)`). The next agent
reads the reasoning, not just the result, which is the "connected context" this hackathon is about.

## The chain, rendered

![The fluoride narrative as a model table, rendered in Blender from propagraph.rl](docs/chain-render.png)

Every post of the fluoride narrative as a printed sheet, placed by day (left to right) and source type (front to
back). The paper stock tells the type, as tinted newsprint does: grey anonymous, kraft fringe, lilac influencer,
blue mainstream, the origin on red stock. Grey threads are citations; the red thread is the laundering chain.
The scene is generated from the graph, not drawn: [`render/export_scene.py`](render/export_scene.py) queries
`propagraph.rl` and [`render/chain_scene.py`](render/chain_scene.py) builds it in Blender:

```bash
python render/export_scene.py
blender -b --python render/chain_scene.py -- docs/chain-render.png 2400 1350
```

## Has it been fact-checked before?

```bash
python -m propagraph factcheck "Vaksin menyebabkan autisme pada anak"
```

```
Fact-checked before.
  Hoaks                    Pontianak Post         2025-05-19  meaning 0.843
      Vaksin Bill Gates Sebabkan Autisme di Vietnam Naik 300 Persen
  Klaim tidak benar        Espos.id               2025-05-18  meaning 0.812
      Vaksin TBC Bill Gates Picu Lonjakan Autisme di Vietnam
```

[`factchecks.rl`](factchecks.rl) holds **12,019 real fact-checks from 162 fact-checkers** (January 2025 to
December 2026), taken from the [Google Data Commons ClaimReview feed](https://storage.googleapis.com/datacommons-feeds/claimreview/latest/data.json)
(about 100,000 fact-checks, no key; CC BY-NC 4.0 via Data Commons and Google Fact Check Tools):

```
(:Claim {text, verdict, date, url, semantic})-[:CHECKED_BY]->(:FactChecker)
(:Claim)-[:APPEARED_ON]->(:Outlet)        where the fact-checker says the claim appeared
(:Claim)-[:SAID_BY]->(:Speaker)
```

Search combines meaning (the multilingual vector index) and words (a full-text index) in one Cypher statement,
so an English question finds German, Japanese and Indonesian fact-checks, and an Indonesian question finds
Indonesian ones. A best match scoring 0.8 or more on meaning counts as "fact-checked before". Live mode attaches
these results to every check, and lists which outlets in the coverage have had claims fact-checked before.
Rebuild the library with `python -m propagraph factchecks --download`.

## Local AI that does analysis

Two local models do real work on the graph, on the user's machine, with measured accuracy
([full write-up](docs/ai-eval.md)):

**Propaganda-technique detection.** The multilingual model compares each sentence with example sentences for the
SemEval-2020 techniques. Calibrated on half the labelled demo posts and scored on the other half: **precision 0.92,
recall 0.88** in strict mode. On real articles, a local language model then judges each candidate ("does this
sentence *use* the technique, or report facts?") and the survivors are shown as *sentences flagged for review*;
a hand check shows why that caution matters (most candidates in mainstream news are near misses).

```bash
python -m propagraph techniques "This is the biggest cover-up in history. Every real patriot knows our children are in danger."
python -m propagraph techniques --eval
```

**Ask in plain language.** A local language model (Ollama, Qwen2.5-Coder 7B) writes Cypher from the schema Relate
reports; Relate's `classify()` refuses writes before anything runs; Relate's own error messages and result checks
(no rows, only nulls, a null at the top of a descending sort) go back to the model, which repairs its query.
7 of 10 known questions right in one shot, **8 of 10 with self-repair** (the 3B model: 6 and 7).

```bash
python -m propagraph ask "Which source has the highest influence score?"
```

Setup: install [Ollama](https://ollama.com), then `ollama pull qwen2.5-coder:7b` (or `:3b` for smaller GPUs).

## Multilingual AI matching (optional)

Propagraph ships two matchers for "is this text a known narrative?":

| Matcher | Install | Reads | Strength | Weakness |
| --- | --- | --- | --- | --- |
| Built-in word hashing | nothing | the same words | instant, offline, identical in Python and the browser | misses rewordings in other words or languages; cannot tell a true statement from the claim if they share words |
| Multilingual AI model ([paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)) | `pip install -r requirements-ai.txt` (about 240 MB on first use) | meaning, in 50+ languages | Indonesian matches English; separates "same topic" from "same claim" | a model download |

The AI vectors for every post are already inside `propagraph.rl` (cached in `data/semantic_vectors.json`), so the
store needs no model; the model is only needed to embed new text. `match` uses AI when it is installed
(`--mode ai|hash` to choose). Measured on the demo data (Relate's cosine scale, 0.5 = unrelated, 1.0 = identical):

| Text | Hashing | AI |
| --- | --- | --- |
| English rewording of the fluoride claim | 0.67, match | 0.91, match |
| Same claim in Indonesian | no match | 0.90, match |
| Indonesian grain rumour | 0.61, wrong narrative | 0.85, correct narrative |
| A true statement about the fluoride law | 0.68, wrongly "known" | 0.79, "same topic, different claim" |
| Off-topic economics news | no match | no match |

The browser's Claim Check runs the same model through [transformers.js](https://github.com/huggingface/transformers.js)
when you tick "Use the multilingual AI model".

## Network analysis

Relate has no built-in graph algorithms, so [`analysis.py`](propagraph/analysis.py) reads subgraphs out with
Cypher, runs NetworkX, and writes the results back into the store:

- **Coordination clusters.** Accounts are linked when they boosted the same post within 10 minutes of each other.
  Louvain community detection groups them, and each cluster is scored on density, speed and how far apart its
  accounts were opened. The demo hides two fast groups: a 25-account ring and 10 real football fans who react quickly.

  | | Fixed rule ("fast on 2+ narratives") | Network analysis |
  | --- | --- | --- |
  | Accounts flagged | 35 | 25 |
  | Ring accounts caught | 25 / 25 | 25 / 25 |
  | Innocent fans flagged | 10 | 0 (found as a cluster, scored organic: opened 9 years apart) |

- **Influence.** PageRank over `CITES`, summed per source, shows the outlets the chains depend on: three fringe
  sites rank highest.

## Does it scale?

`python -m propagraph bench --copies 1 10 50 --write` builds N independent copies of the demo world and times
every query ([full results](docs/benchmark.md)):

| Copies | Nodes | Relationships | trace | match | gaps | rings | Coordinated rings found |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 564 | 3,417 | 0.8 ms | 0.3 ms | 0.8 ms | 4 ms | 1 of 1 |
| 10 | 5,640 | 35,107 | 0.7 ms | 0.6 ms | 1.3 ms | 43 ms | 10 of 10 |
| 50 | 28,201 | 176,418 | 1.3 ms | 1.2 ms | 2.1 ms | 292 ms | 50 of 50 |

Path and vector queries stay flat as the graph grows 50 times. The benchmark caught two real problems that are
now fixed: Louvain's resolution limit merged each ring with its fan group on the larger graph (it now runs per
connected component), and the cluster view ran one query per cluster (now one query, with cluster totals
written back during analysis), which took `rings` from 2.3 s to 0.3 s at 50 copies.

Inspect any query's plan with measured timings:

```bash
python -m propagraph cypher "MATCH (p:Post {id: 'post-001'}) RETURN p.title" --profile
```

## Investigation desk: several agents, one graph

```bash
python -m propagraph desk
```

Five analyst agents (two tracers, a gap checker, a ring hunter and a careless intern) each open their own read-only
snapshot of `desk/` and investigate in parallel threads. An editor holds the single writer and commits each
analyst's report as **one transaction**, after checking that every piece of evidence exists:

```
  Careless intern    2 findings  ROLLED BACK  (evidence not in the graph: post-999)
  Gap checker        7 findings  committed relate:11
  Tracer B          13 findings  committed relate:12
  Tracer A          13 findings  committed relate:13
  Ring hunter        1 findings  committed relate:14
```

The intern's report is rejected whole, so its one valid finding does not land either. Findings are `MERGE`d on a
key, so the two tracers' six overlapping findings become six findings with `confirmations: 2`, not duplicates.
AI agents can file findings too, through the MCP `file_finding` tool: when several agent processes write at
once, Relate's single-writer lock makes them take turns (each retries until the writer is free), and no update
is lost (`tests/test_desk.py` runs four at once).

## Check one article

Online, without installing anything: open [the Cloud Run edition](https://propagraph-1074829970097.us-central1.run.app), go to the **Live Desk** and paste a
link into "check one article by its address" (the GitHub Pages demo uses the same API). The online check skips the
local language model and makes a single GDELT request, so a busy GDELT shows as "did not answer in time" rather
than a long wait. From the command line:

```bash
python -m propagraph article https://www.example.com/news/some-story
```

Paste the address of any online news article. Propagraph reads the page (public addresses only, through the
same SSRF guard as live mode) and reports:

- the outlet's own name, the headline and the publish date, from the page itself
- sentences flagged for propaganda techniques: the multilingual model proposes, the local LLM confirms
  if Ollama is running. Flags for a person to read, not findings
- published fact-checks on the headline's claim, from 12,000, in any language
- what the article links to, and which of those sites fact-checkers have flagged before
- the same story at other outlets (GDELT, last 4 weeks): how many copied the headline almost word for word,
  how many told it in their own words, and who had it first

A syndicated radio item about Rudy Giuliani's Medal of Freedom turned up at 82 other outlets in 5 countries
and 2 languages, 57 of them word for word, first seen at 00:30 UTC the night before. The text is used for the
analysis only and never stored. Agents get the same check as the MCP tool `check_article`. It runs from the
command line and MCP, not the browser: other sites do not let a web page read their articles.

Deploy your own copy (Google Cloud Run, scales to zero when idle):

```bash
gcloud run deploy propagraph --source . --region us-central1 --allow-unauthenticated   --memory 2Gi --min-instances 0 --max-instances 2
```

## Live mode: real news coverage

```bash
python -m propagraph live "vaccines cause autism"                  # all languages (default)
python -m propagraph live "vaksin menyebabkan autisme" --lang indonesian
```

![Live Desk: "election fraud" in 136 real articles across 21 countries and six languages, spread on a table in 3D](docs/live.jpg)

The saved "election fraud" edition, in the browser: every article is a sheet printed in its language, one row
per country in the order the story reached it. The tall pile on 24 November is mostly one radio item
(Rudy Giuliani's Medal of Freedom) syndicated across a network of stations in a single day. **Play the spread** steps through the first article in each
country.

1. Ask [GDELT](https://www.gdeltproject.org/), a free index of news in 65 languages, for articles about the claim.
   With no `--lang`, the search runs on GDELT's English translations of every language, so coverage anywhere
   in the world can come back.
2. **Read each article page** (up to 250) and keep the articles that are about the claim: either the article's
   own text contains the claim's key words, or the **multilingual model** rates its headline and opening text
   as about the claim (any language). Each kept article records which test it passed. Only links and these
   decisions are saved, never article text.
3. Load the kept articles into `live/<claim>.rl` with the links found **inside their paragraphs**:
   `CITES {observed: true}` when an article links to another article in the set, `LINKS_TO` when it links to
   another outlet.
4. Report: first sightings, how the claim spread **across languages**, `LIKELY_SAME_STORY` links (articles in
   two languages that tell the same story within 72 hours, by the multilingual model), the outlets the coverage
   cites, **citation fingerprints** (many articles citing exactly the same sources are one story republished),
   near-duplicate headlines, and the countries where no fact-check was found.

The committed sample (`live/vaccine-autism.rl`, 4 weeks, all languages) shows why reading the articles matters:
GDELT returned 92 articles; 78 were about the claim, in English and Italian, from 3 countries; and **47 of them
were one syndicated story**, a Gallup poll piece that 47 local station sites republished with identical
citations. Read as headlines, that looks like 47 independent reports. (This claim was mostly US news that
month; the Italian article was about the scientific fraud behind it.)

What live mode cannot do: GDELT throttles requests heavily (a check can take minutes), sites that block readers
fall back to their headline, and `LIKELY_ECHOES` (near-duplicate headlines, wording 0.8+ on the 0-1 scale within
72 hours) is an inference, labelled as one everywhere. In the browser's Live Desk, a new check can only read
headlines (browsers may not fetch other sites' pages); "Open the saved edition" replays a full CLI check.

## Browser view

```bash
python -m propagraph web                             # opens http://127.0.0.1:8077
```

The web view is a newspaper, *The Propagraph*, with Relate running inside the page as WebAssembly:

| Section | What it shows |
| --- | --- |
| Front Page | The trace of a headline back to its origin, written up as a story, with the chain in interactive 3D: time left to right, one row per kind of source, each post a printed sheet (its outlet, date and real headline) sized by audience. Click a sheet and it lifts off the table to be read, with the full post beside it. **Play the chain** walks hop by hop with what each step did |
| The Network | Who carried the claim and who never heard the correction: posts, citations and communities in 3D (printed sheets for posts, crowd badges for communities: black = never reached by the fact-check), plus the PageRank hubs |
| Claim Check | Paste any text: word hashing, or the multilingual AI model in the browser |
| Corrections | Which communities never saw the fact-check |
| The Amplifiers | Coordination clusters from network analysis, coordinated vs organic |
| Archive Room | A live Cypher console over the whole graph |
| Live Desk | Real coverage from GDELT in a second in-page Relate graph, spread in 3D by country, day and language. Saved editions (e.g. "election fraud": 136 articles incl. BBC News and Newsweek; AP and NBC News most cited) replay instantly, with outlets' own names read from their pages |

Every section prints the Cypher that produced it.

![The Network: the narrative in 3D, with the laundering path as a red thread](docs/network.jpg)

![Corrections: 3 of 8 communities never saw the fact-check](docs/gaps.jpg)

## AI agents over MCP

The MCP server has twelve tools. Seven read the demo store read-only (`list_narratives`, `list_headlines`,
`trace_origin`, `match_text`, `debunk_gaps`, `amplifier_rings`, `run_cypher`), `find_factchecks` searches the
fact-check library, `live_check` runs a live check, `check_article` checks one article by its address, and `file_finding` / `list_findings` let several agents work
the investigation desk together. `run_cypher` plans each statement with Relate's `classify()` first and refuses
anything that would write, with a 5-second timeout.
[`.mcp.json`](.mcp.json) registers it for Claude Code when you open the repo with the venv active:

```bash
claude   # then ask: "Where did the fluoride headline come from, and who never saw the fact-check?"
```

Any other MCP client can run `python -m propagraph.mcp_server` over stdio.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

42 tests cover the planted chain, debunk gaps, both matchers (AI tests skip without the model), the cluster and
PageRank results, live mode on offline fixtures (on-topic filter, paragraph-only links, citations, echoes),
the desk's rollback and concurrent writers, uniqueness constraints, the fact-check library in English and
Indonesian, the MCP tool list and its write refusal, and that `web/embed.js` produces exactly the
same vectors as Python. [GitHub Actions](.github/workflows/tests.yml) runs them on Ubuntu and Windows, plus
the AI tests with the model cached.

## Where the data lives

| Path | What it is |
| --- | --- |
| [`propagraph.rl`](propagraph.rl) | **The persistent demo store** (single file). Everything reads from here. |
| [`factchecks.rl`](factchecks.rl) | 12,019 real fact-checks with full-text and vector indexes (CC BY-NC 4.0, Data Commons) |
| [`desk/`](desk/) | The investigation desk store (directory mode) with the desk's committed findings |
| [`docs/security.md`](docs/security.md) | OWASP Top 10 security review and the fixes, each with a test; controls for the online API |
| [`propagraph/api.py`](propagraph/api.py), [`Dockerfile`](Dockerfile) | The Cloud Run service: the paper plus the read-only article and fact-check API |
| [`docs/nft.md`](docs/nft.md) | Non-functional tests: performance, reliability, accessibility |
| [`docs/benchmark.md`](docs/benchmark.md) | Scale benchmark results |
| [`render/`](render/) | The Blender scene, generated from the graph |
| [`propagraph/neo4j_bridge.py`](propagraph/neo4j_bridge.py) | `serve`, Aura `push` / `pull` through the relate CLI |
| [`live/`](live/) | Saved live checks: one `.rl` store per claim, plus the GDELT response, saved links and on-topic decisions |
| [`data/semantic_vectors.json`](data/semantic_vectors.json) | Cached AI vectors for the demo posts, so builds need no model |
| [`propagraph/generate.py`](propagraph/generate.py) | Seeded generator for the fictional Veridia dataset (seed 42, fully reproducible) |
| [`propagraph/store.py`](propagraph/store.py) | Schema, both vector indexes and the loader |
| [`propagraph/queries.py`](propagraph/queries.py) | Every Cypher query, shared by the CLI, MCP server and web view |
| [`propagraph/analysis.py`](propagraph/analysis.py) | Louvain clusters and PageRank, written back into the graph |
| [`propagraph/desk.py`](propagraph/desk.py) | The multi-agent investigation desk |
| [`propagraph/live.py`](propagraph/live.py) | Live mode: GDELT, page reading, citations, fingerprints |
| [`web/`](web/) | The newspaper view; `graph.json` is exported from `propagraph.rl` |

## Responsible use

- **The demo is fictional.** No real outlet, person, account or country is named in the Veridia data.
- **Patterns, not verdicts.** Propagraph shows citation chains, similarity scores, timing and clusters. It never
  labels a person as a propagandist; every result lists the edges behind it so a human can check them.
- **Live mode names real outlets.** It reports what was published and what it links to; inferred links are
  labelled as inferred, and a syndicated story is shown as syndication, not wrongdoing.
- **Read-only by default.** The demo store is opened read-only by every tool; only the desk accepts writes.
- Real-world use needs human review, a correction process and care with personal data.

## Project files

- [DESIGN.md](DESIGN.md): the design system for the web view (a broadsheet newspaper).
- [LICENSE](LICENSE): MIT. Vendored: Relate WASM (Apache-2.0), 3d-force-graph (MIT).

Built for the [Relate by Neo4j Hackathon](https://relate.devpost.com/) ("Context, connected").
