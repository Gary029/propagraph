"""Propagraph command line.

    python -m propagraph build                 rebuild propagraph.rl from the seeded generator
    python -m propagraph narratives            list narratives and their fact-checks
    python -m propagraph trace post-001        follow a post back to the origin of its claim
    python -m propagraph match "some text"     is this text a known narrative, reworded?
    python -m propagraph gaps fluoride-plot    communities that saw the claim but not the fact-check
    python -m propagraph rings                 coordination clusters (Louvain on co-boosting accounts)
    python -m propagraph influence             sources the chains depend on (PageRank over CITES)
    python -m propagraph desk                  five analyst agents investigate at once; one writer, one transaction each
    python -m propagraph findings              what the desk filed
    python -m propagraph cypher "MATCH ..."    run any read-only Cypher against the store
    python -m propagraph web                   open the browser view (Relate running as WebAssembly)
    python -m propagraph live "claim" --lang english   real news coverage from GDELT, into live/<claim>.rl
    python -m propagraph live "election fraud" --lang english --saved   replay a saved live check offline
    python -m propagraph article https://...                         check one online news article

Add --json to any query command for machine-readable output.
"""
import argparse
import json
import os
import sys
import textwrap

from . import queries as q
from .store import DEFAULT_STORE, build_store, connect

if os.name == "nt":
    os.system("")  # enable ANSI colours in Windows terminals
    sys.stdout.reconfigure(encoding="utf-8")

C = {"anonymous": "90", "fringe": "33", "influencer": "35", "mainstream": "34", "factcheck": "32"}


_CTRL = dict.fromkeys(list(range(0, 32)) + [127] + list(range(128, 160)))


def clean(text) -> str:
    """External text (news titles, outlet names, fact-check claims) may not carry terminal escape sequences."""
    return str(text if text is not None else "").translate(_CTRL)


def col(text, code):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else str(text)


def bold(t):
    return col(t, "1")


def dim(t):
    return col(t, "2")


def wrap(t, indent="      "):
    return textwrap.fill(t, 88, initial_indent=indent, subsequent_indent=indent)


def show_trace(res):
    if not res["found"]:
        print(f"No post with id {res['post_id']}.")
        return
    chain = res["chain"]
    o = chain[0]
    print(bold(f"\n{res['post_id']} traces back {res['hops']} hops to {o['source']} ({o['source_type']}), "
               f"first published {o['published'][:10]}.\n"))
    for r in reversed(chain):
        tag = col(f"[{r['source_type']}]", C.get(r["source_type"], "0"))
        mark = col(" ORIGIN", "31;1") if r["hop"] == 0 else ""
        print(f"  hop {r['hop']}  {tag} {bold(r['source'])}  {dim(r['published'][:16].replace('T', ' '))}{mark}")
        print(wrap(f"\"{clean(r['title'])}\" - {r['text']}"))
        added = ", ".join("+" + t for t in r["added_techniques"])
        print(dim(f"      techniques: {', '.join(r['techniques']) or 'none'}") + (f"   {col(added, '1')}" if added else ""))
        if r["hop"] > 0:
            print(dim("        |  cites"))
            print(dim("        v"))
    print()


def show_match(res):
    v = res["verdict"]
    if v:
        print(bold(f"\nMatches narrative '{v['narrative_id']}' (best similarity {v['best_score']}, "
                   f"{v['supporting_posts']} supporting posts):"))
        print(wrap(v["narrative"], "  "))
    elif res.get("related_topic"):
        t = res["related_topic"]
        print(bold(f"\nSame topic as '{t['narrative_id']}' (similarity {t['score']}), but not the same claim."))
    else:
        print(bold("\nNo known narrative matches this text."))
    how = "multilingual AI model" if res["mode"] == "ai" else "built-in word hashing"
    print(dim(f"\n  nearest posts ({how}, 0.5 = unrelated, 1.0 = identical):"))
    for r in res["matches"]:
        print(f"  {r['score']:.3f}  {r['post_id']}  {clean(r['title'])[:48]:<48}  {dim(r['narrative_id'] or '-')}")
    print()


def show_gaps(res):
    print(bold(f"\n'{res['narrative_id']}' reached {res['exposed_communities']} communities; "
               f"the fact-check never arrived in {res['unreached_communities']} of them "
               f"({res['unreached_accounts']} exposed accounts).\n"))
    for r in res["communities"]:
        state = col("fact-check arrived", "32") if r["fact_check_arrived"] else col("NEVER SAW THE FACT-CHECK", "31;1")
        bar = "#" * r["exposed"]
        print(f"  {r['community']:<22} {bar:<20} {r['exposed']:>3} exposed  {r['reached']:>2} reached  {state}")
    print()


def show_rings(res):
    print()
    print(bold(f"Network analysis found {len(res['clusters'])} clusters of accounts that boost the same posts within "
               f"minutes of each other. {res['coordinated_accounts']} accounts are in clusters scored as coordinated."))
    print(dim(f"  (A fixed rule, 'boosts 2+ narratives within 10 minutes', would flag {res['fixed_rule_would_flag']} accounts.)"))
    for c in res["clusters"]:
        verdict = col("COORDINATED", "31;1") if c["coordinated"] else col("organic", "32")
        print()
        print(f"  {c['cluster']}  {verdict}  {c['size']} accounts  density {c['density']}  "
              f"median {c['median_minutes']} min to boost  {c['narratives']} narratives")
        print(dim(f"    accounts opened {c['created_first']} to {c['created_last']} ({c['created_span_days']} days apart); "
                  f"communities: {', '.join(c['communities']) or 'none'}"))
        print(dim("    " + ", ".join(m["account"] for m in c["members"][:8]) + (" ..." if len(c["members"]) > 8 else "")))
    print()


def show_influence(rows):
    print()
    print(bold("Sources the laundering chains depend on (PageRank over CITES, summed per source):"))
    print()
    for r in rows:
        tag = col(f"[{r['source_type']}]", C.get(r["source_type"], "0"))
        print(f"  {r['influence']:.4f}  {tag:<22} {r['source']}  {dim(str(r['posts']) + ' posts')}")
    print()


def show_live(res):
    s = res["summary"]
    first = s["first_seen"][:16].replace("T", " ")
    print()
    print(bold(f"Live desk: \"{clean(s['claim'])}\" in {s['articles']} articles from {s['outlets']} outlets in "
               f"{s['countries']} countries and {s.get('languages', 1)} languages, first seen {first}. Fact-checks found: {s['fact_checks']}."))
    print()
    print(dim("  First seen (GDELT's first sighting of each article):"))
    for r in res["first_seen"][:6]:
        when = r["published"][:16].replace("T", " ")
        print(f"  {when}  {clean(r['outlet']):<28} {(r['country'] or ''):<16} {clean(r['title'])[:60]}")
    if len(res["chain"]) > 1:
        print()
        print(dim("  Near-duplicate headlines (wording 0.8+ on a 0-1 scale within 72 hours; inferred, not confirmed citations):"))
        for r in reversed(res["chain"]):
            sim = (f"  similarity {r['similarity_to_previous']}" if r["similarity_to_previous"] is not None
                   else col("  EARLIEST", "31;1"))
            when = r["published"][:16].replace("T", " ")
            print(f"  hop {r['hop']}  {when}  {clean(r['outlet']):<28}{dim(sim)}")
            print(dim(f"         {clean(r['title'])[:84]}"))
    cov = res.get("link_coverage")
    if cov:
        print()
        print(dim(f"  What the coverage cites (read {cov['pages_read']} of {cov['articles']} article pages; links inside paragraphs only):"))
        for r in res["cited_sources"][:8]:
            fc = col("  fact-check", "32") if r["source_type"] == "factcheck" else ""
            print(f"  {r['citing_articles']:>4} articles link to {clean(r['domain'])}{fc}")
        for r in res.get("syndication", [])[:3]:
            print()
            print(bold(f"  One story, {r['articles']} articles on {r['outlets']} outlets:") + dim(" identical citation fingerprint"))
            print(dim(f"    \"{clean(r['example_title'])[:80]}\" on {', '.join(r['example_outlets'][:4])} ..."))
            print(dim(f"    cites: {', '.join(r['fingerprint'][:6])}"))
        for c in res.get("citations", [])[:5]:
            print(f"  {clean(c['from_outlet'])} cites {clean(c['to_outlet'])}" + (col("  (fact-check)", "32") if c["to_factcheck"] else ""))
    if res.get("languages"):
        print()
        print(dim("  How it spread across languages (first sighting per language; 'ai' = matched by the multilingual model):"))
        for r in res["languages"]:
            print(f"  {r['first_seen'][:10]}  {r['language']:<14} {r['articles']:>3} articles  "
                  f"{dim(str(r['matched_by_ai']) + ' by ai')}  {dim(', '.join(c for c in r['countries'] if c))}")
    for r in res.get("same_story", [])[:5]:
        print()
        print(f"  {bold('Same story, two languages')} ({r['similarity']}): {r['earlier_language']} -> {r['language']}")
        print(dim(f"    {clean(r['earlier_outlet'])}: {clean(r['earlier_title'])[:80]}"))
        print(dim(f"    {clean(r['outlet'])}: {clean(r['title'])[:80]}"))
    if res.get("techniques"):
        print()
        print(dim("  Sentences flagged for review by two local models (SemEval-2020 techniques; flags, not findings):"))
        for t in res["techniques"]:
            print(f"  {clean(t['technique']):<28} {t['distinct_sentences']:>3} distinct sentences in {t['articles']:>3} articles")
    if res.get("worldwide_factchecks"):
        print()
        print(dim("  Published fact-checks of this claim, worldwide (library of 12,000; meaning 0.8+ = same claim):"))
        for m in res["worldwide_factchecks"][:5]:
            print(f"  {clean(m['verdict'])[:20]:<20} {clean(m['checker'])[:22]:<22} {m['date']}  {dim(m['claim'][:70])}")
    if res.get("outlet_history"):
        print()
        print(dim("  Outlets in this coverage (or that it links to) whose claims fact-checkers reviewed before:"))
        for o in res["outlet_history"][:8]:
            print(f"  {clean(o['outlet']):<26} {o['claims']:>5} fact-checked claims by {o['checkers']} fact-checkers, latest {o['latest']}")
    print()
    print(dim("  Countries where the claim ran, and whether a fact-check was published there:"))
    for r in res["gaps"]:
        state = col("fact-check published", "32") if r["fact_check_published"] else col("no fact-check found", "31")
        print(f"  {clean(r['country']) or 'Unknown':<24} {r['articles']:>3} articles  {state}")
    print()
    print(dim(f"  Saved to {res['store']}"))
    print()


def show_desk(res):
    print()
    print(bold(f"Investigation desk: {len(res['reports'])} analysts worked the graph in parallel; "
               f"{res['findings']} findings committed, {res['confirmed_by_two']} confirmed by two analysts."))
    print(dim("  Each analyst read its own snapshot; the editor committed each report as one transaction."))
    print()
    for r in res["reports"]:
        state = (col(f"committed {r['bookmark']}", "32") if r["outcome"] == "committed"
                 else col(r["outcome"].upper(), "31;1"))
        extra = dim(f"  ({r['detail']})") if r.get("detail") else ""
        print(f"  {r['analyst']:<16} {r['findings']:>3} findings  worked {r['worked_ms']:>4} ms  {state}{extra}")
    print()
    print(dim(f"  Findings from rejected reports in the graph: {res['rejected_findings_in_graph']}. Store: {res['store']}"))
    print()


def show_plan(node, depth=0):
    act = node.get("actual") or {}
    stats = f"rows {act.get('rows')}, {act.get('time_ms')} ms" if act else f"est. rows {node.get('estimated_rows')}"
    print(f"  {'  ' * depth}{node['operator']:<22} {dim(stats)}  {dim((node.get('details') or '')[:70])}")
    for child in node.get("children") or []:
        show_plan(child, depth + 1)


def show_factchecks(res):
    if not res.get("available"):
        print(res.get("reason"))
        return
    print()
    head = "Fact-checked before." if res["fact_checked"] else "No published fact-check found for this exact claim."
    print(bold(head) + dim(f"  (hybrid search: meaning + words over the fact-check library)"))
    print()
    for m in res["matches"]:
        strong = (m["meaning"] or 0) >= 0.8
        verdict = col(f"{clean(m['verdict'])[:24]:<24}", "31;1" if strong else "2")
        print(f"  {verdict} {clean(m['checker'])[:22]:<22} {m['date']}  {dim('meaning ' + str(m['meaning']))}")
        print(wrap(m["claim"][:220], "      "))
        print(dim(f"      {clean(m['url'])}"))
    print()


def show_article(r):
    print()
    print(bold(clean(r["outlet"])) + dim(f"  {r['domain']}" + (f"  published {str(r['published'])[:10]}" if r["published"] else "")))
    print(wrap(f'"{clean(r["headline"])}"', "  "))
    t = r["techniques"]
    print()
    print(bold("Sentences flagged for review") + dim(f"  {t['sentences_read']} read, {t['candidates']} candidates"
          + (", kept if the local LLM agreed" if t["confirmed_by_llm"] else ", not LLM-checked") + "; flags, not findings"))
    if not t["flags"]:
        print("  None flagged.")
    for f in t["flags"][:8]:
        print(f"  {col(f['technique'], '31'):<28} " + wrap(f'"{clean(f["sentence"])[:220]}"', "      ").lstrip())
    fcs = r["factchecks"]
    print()
    print(bold("Fact-checked before?") + dim("  hybrid search over 12,000 published fact-checks, any language"))
    if fcs["fact_checked"] is None:
        print("  " + fcs.get("note", "not available"))
    elif not fcs["matches"]:
        print("  No close fact-check.")
    else:
        print("  " + ("Yes: this claim has been reviewed." if fcs["fact_checked"] else "No close match; nearest reviews:"))
        for m in fcs["matches"][:4]:
            print(f"  {clean(m['verdict'])[:22]:<22} {clean(m['checker'])[:22]:<22} {m['date']}  " + (f"meaning {m['meaning']}" if m['meaning'] is not None else "words only"))
            print(wrap(clean(m["claim"])[:160], "      "))
    if r["links"]:
        print()
        print(bold("What it links to") + dim("  links inside its paragraphs"))
        print("  " + ", ".join(f"{clean(l['domain'])} ({l['links']})" + (" [fact-check]" if l["factcheck"] else "") for l in r["links"]))
    if r["outlet_history"]:
        print()
        print(bold("Flagged before") + dim("  sites here where fact-checkers found claims"))
        print("  " + ", ".join(f"{clean(o['outlet'])} ({o['claims']})" for o in r["outlet_history"][:8]))
    if r.get("same_story") is not None:
        ss = r["same_story"]
        print()
        print(bold("The same story elsewhere") + dim("  GDELT, last 4 weeks, earliest first"))
        if not ss:
            print("  No other outlet with the same headline.")
        else:
            copies = sum(1 for x in ss if x["similarity"] >= 0.95)
            countries = sorted({x["country"] for x in ss if x["country"]})
            langs = sorted({x["language"] for x in ss if x["language"]})
            print(f"  {len(ss)} other outlets in {len(countries)} countries and {len(langs)} languages: "
                  f"{copies} with the headline almost word for word (syndicated), {len(ss) - copies} in their own words.")
            print(f"  First seen: {clean(ss[0]['outlet'])}, {ss[0]['seen'][:16].replace('T', ' ')}.")
            for x in ss[:8]:
                print(f"  {x['seen'][:16].replace('T', ' ')}  {clean(x['outlet'])[:30]:<30} {clean(x['country'] or '')[:14]:<14} {x['similarity']}")
            if len(ss) > 8:
                print(dim(f"  ... and {len(ss) - 8} more (--json for all)"))
        if ss and r["published"] and ss[0]["seen"] < str(r["published"])[:19]:
            print(dim(f"  {ss[0]['outlet']} had it before this article was published."))
    elif r.get("same_story_error"):
        print()
        print(dim("Same-story search skipped: " + r["same_story_error"]))
    print()


def show_rows(rows):
    for r in rows:
        print("  " + "  ".join(f"{dim(k)}={v}" for k, v in r.items()))
    print(dim(f"  ({len(rows)} rows)"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="propagraph", description="Trace how propaganda narratives are laundered.")
    ap.add_argument("--store", default=str(DEFAULT_STORE), help="path to the Relate store (default: propagraph.rl)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a report")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="rebuild the store from the seeded generator")
    sub.add_parser("stats", help="node and relationship counts")
    sub.add_parser("narratives", help="list narratives")
    sub.add_parser("headlines", help="mainstream posts that carry a narrative")
    p = sub.add_parser("trace", help="trace a post back to its origin")
    p.add_argument("post_id")
    p = sub.add_parser("match", help="match text to a known narrative")
    p.add_argument("text")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--mode", choices=["auto", "ai", "hash"], default="auto",
                   help="ai = multilingual model (pip install -r requirements-ai.txt), hash = built-in")
    p = sub.add_parser("gaps", help="communities the fact-check never reached")
    p.add_argument("narrative_id")
    sub.add_parser("rings", help="coordination clusters found by network analysis")
    sub.add_parser("influence", help="sources the laundering chains depend on (PageRank)")
    p = sub.add_parser("desk", help="several analyst agents investigate at once (transactions)")
    p.add_argument("--keep", action="store_true", help="add to the existing desk/ store instead of rebuilding it")
    sub.add_parser("findings", help="list the findings filed on the investigation desk")
    p = sub.add_parser("factcheck", help="has this claim been fact-checked anywhere? (12,000 real fact-checks)")
    p.add_argument("claim")
    p.add_argument("-k", type=int, default=5)
    p = sub.add_parser("factchecks", help="build the fact-check library from the Data Commons ClaimReview feed")
    p.add_argument("--build", metavar="FEED_JSON", help="path to a downloaded data.json")
    p.add_argument("--download", action="store_true", help="download the feed first (about 200 MB)")
    p.add_argument("--since", default="2025-01-01")
    p = sub.add_parser("ask", help="plain-language question, answered by a local LLM (Ollama) writing Cypher")
    p.add_argument("question", nargs="?")
    p.add_argument("--eval", action="store_true", help="score 10 known questions with and without self-repair")
    p.add_argument("--model", default="qwen2.5-coder:7b")
    p = sub.add_parser("techniques", help="AI propaganda-technique detector: label text, or --eval for held-out accuracy")
    p.add_argument("text", nargs="?")
    p.add_argument("--eval", action="store_true", help="recalibrate on half the demo posts, score on the other half")
    p = sub.add_parser("serve", help="serve propagraph.rl over Bolt + HTTP for Neo4j drivers and tools (relate CLI)")
    p.add_argument("--bolt", type=int, default=7687)
    p.add_argument("--http", type=int, default=7474)
    p = sub.add_parser("aura", help="push desk findings to Neo4j Aura, or pull a slice back (relate CLI)")
    p.add_argument("action", choices=["push", "pull"])
    p.add_argument("--dry-run", action="store_true", help="push: print the plan only")
    p.add_argument("--kind", default="origin", help="pull: which findings to pull back")
    sub.add_parser("viz", help="export Neo4j-style visualisations (neo4j-viz) to docs/")
    p = sub.add_parser("bench", help="scale benchmark: N copies of the demo world, every query timed")
    p.add_argument("--copies", type=int, nargs="+", default=[1, 10, 50])
    p.add_argument("--write", action="store_true", help="write docs/benchmark.md")
    p = sub.add_parser("cypher", help="run a read-only Cypher query")
    p.add_argument("query")
    p.add_argument("--profile", action="store_true", help="show Relate's plan with measured rows and timings")
    sub.add_parser("export-web", help="write web/graph.json and web/queries.json from the store")
    p = sub.add_parser("live", help="check real news coverage of a claim via GDELT")
    p.add_argument("claim")
    p.add_argument("--lang", default=None, help="GDELT source language, e.g. english or indonesian")
    p.add_argument("--timespan", default="4weeks", help="GDELT timespan, e.g. 1week, 4weeks")
    p.add_argument("--saved", action="store_true", help="show the saved live/<claim>.rl instead of asking GDELT")
    p.add_argument("--refresh-names", action="store_true",
                   help="read outlets' own names (og:site_name) from the saved check's article pages")
    p = sub.add_parser("article", help="check one online news article by its address")
    p.add_argument("url")
    p.add_argument("--no-coverage", action="store_true", help="skip the GDELT search for the same story elsewhere")
    p.add_argument("--no-llm", action="store_true", help="skip the local LLM confirmation of technique flags")
    p = sub.add_parser("web", help="serve the browser view")
    p.add_argument("--port", type=int, default=8077)
    a = ap.parse_args(argv)

    if a.cmd == "build":
        res = build_store(a.store)
        from .export import export_web
        export_web(a.store)
        print(json.dumps(res, indent=2) if a.json else f"Built {res['path']}: {res['nodes']}, "
              f"{res['relationships']} relationships. Web export refreshed.")
        return
    if a.cmd == "export-web":
        from .export import export_web
        print(export_web(a.store))
        return
    if a.cmd == "factcheck":
        from .factchecks import search
        res = search(a.claim, a.k)
        if a.json:
            print(json.dumps(res, indent=2, default=str))
        else:
            show_factchecks(res)
        return
    if a.cmd == "factchecks":
        from . import factchecks as fc
        feed = a.build
        if a.download:
            import urllib.request
            feed = str(fc.ROOT / "data" / "claimreview.json")
            print(f"Downloading {fc.FEED} ...")
            urllib.request.urlretrieve(fc.FEED, feed)
        if not feed:
            sys.exit("Give --build path/to/data.json or --download.")
        print(json.dumps(fc.build_library(feed, since=a.since), indent=2))
        return
    if a.cmd == "ask":
        from . import ask as A
        try:
            if a.eval or not a.question:
                r = A.evaluate(a.model)
                if a.json:
                    print(json.dumps(r, indent=2))
                    return
                print()
                for mode in ("no_repair", "repair"):
                    print(bold(f"  {mode.replace('_', ' ')}: {r[mode]['correct']} of {r[mode]['of']} correct"))
                print()
                return
            res = A.ask(a.question, model=a.model)
        except OSError as e:
            sys.exit(f"Could not reach Ollama on 127.0.0.1:11434 ({e}). Start it with: ollama serve")
        if a.json:
            print(json.dumps(res, indent=2, default=str))
            return
        print()
        for i, step in enumerate(res["attempts"], 1):
            print(dim(f"  attempt {i}:"))
            print("    " + step["cypher"].replace(chr(10), chr(10) + "    "))
            if step.get("error"):
                print(col(f"    Relate: {step['error']}", "33"))
            if step.get("check"):
                print(col(f"    check: {step['check'][:160]}", "33"))
        if res["rows"] is not None:
            print()
            show_rows(res["rows"][:10])
        if res.get("answer"):
            print()
            print(bold("  " + res["answer"]))
        print(dim(f"  ({res['seconds']} s, local model, nothing left this machine)"))
        print()
        return
    if a.cmd == "techniques":
        from . import techniques as T
        if a.eval or not a.text:
            r = T.evaluate()
            if a.json:
                print(json.dumps(r, indent=2))
                return
            m = r["micro"]
            print()
            print(bold(f"Held-out accuracy on {r['test_posts']} demo posts (calibrated on {r['calibration_posts']} others): "
                       f"precision {m['precision']}, recall {m['recall']}, F1 {m['f1']}"))
            print()
            for v in r["per_technique"].values():
                print(f"  {v['name']:<28} P {v['precision']:.2f}  R {v['recall']:.2f}  F1 {v['f1']:.2f}  "
                      f"{dim('n=' + str(v['test_positives']) + ', cut ' + str(v['cut']))}")
            print()
            return
        found = T.detect([a.text])[0]
        if a.json:
            print(json.dumps(found, indent=2, ensure_ascii=False))
        elif not found:
            print("  No technique found.")
        for d in ([] if a.json else found):
            print(f"  {d['name']:<28} {d['score']}  \"{d['sentence'][:90]}\"")
        return
    if a.cmd == "serve":
        from .neo4j_bridge import serve
        sys.exit(serve(a.bolt, a.http))
    if a.cmd == "aura":
        from . import neo4j_bridge as nb
        sys.exit(nb.push(dry_run=a.dry_run) if a.action == "push" else nb.pull(kind=a.kind))
    if a.cmd == "viz":
        from .viz import export
        for path in export():
            print(path)
        return
    if a.cmd == "bench":
        from . import bench
        results = [bench.run(n) for n in a.copies]
        md = bench.to_markdown(results)
        print(md)
        if a.write:
            (bench.ROOT / "docs" / "benchmark.md").write_text(md, encoding="utf-8")
        return
    if a.cmd == "desk":
        from .desk import run_desk
        res = run_desk(fresh=not a.keep)
        print(json.dumps(res, indent=2, default=str)) if a.json else show_desk(res)
        return
    if a.cmd == "findings":
        from .desk import findings
        rows = findings()
        print(json.dumps(rows, indent=2, default=str)) if a.json else show_rows(rows)
        return
    if a.cmd == "article":
        from .article import check
        try:
            r = check(a.url, coverage=not a.no_coverage, use_llm=False if a.no_llm else None)
        except ValueError as e:
            sys.exit(str(e))
        if a.json:
            print(json.dumps(r, indent=2, ensure_ascii=False, default=str))
            return
        show_article(r)
        return
    if a.cmd == "live":
        from .live import build_live, report
        try:
            if a.refresh_names:
                from .live import LIVE_DIR, refresh_names, slugify
                n = refresh_names(LIVE_DIR / f"{slugify(a.claim + (' ' + a.lang if a.lang else ''))}.rl")
                print(f"Outlet names read from article pages: {n}")
                return
            if a.saved:
                from .live import LIVE_DIR, slugify
                path = LIVE_DIR / f"{slugify(a.claim + (' ' + a.lang if a.lang else ''))}.rl"
                if not path.exists():
                    sys.exit(f"No saved check at {path}. Saved: {', '.join(f.stem for f in LIVE_DIR.glob('*.rl'))}")
                res = report(path)
            else:
                res = report(build_live(a.claim, a.timespan, lang=a.lang))
        except Exception as e:  # network, throttling or no on-topic coverage
            sys.exit(f"Live check failed: {e}")
        print(json.dumps(res, indent=2, default=str) if a.json else "", end="")
        if not a.json:
            show_live(res)
        return
    if a.cmd == "web":
        from .webserver import serve
        serve(a.port)
        return

    db = connect(a.store, read_only=True)
    try:
        if a.cmd == "stats":
            res = q.stats(db)
        elif a.cmd == "narratives":
            res = q.narratives(db)
        elif a.cmd == "headlines":
            res = q.headlines(db)
        elif a.cmd == "trace":
            res = q.trace(db, a.post_id)
        elif a.cmd == "match":
            res = q.match(db, a.text, a.k, a.mode)
        elif a.cmd == "gaps":
            res = q.gaps(db, a.narrative_id)
        elif a.cmd == "rings":
            res = q.rings(db)
        elif a.cmd == "influence":
            res = q.influence(db)
        elif a.cmd == "cypher":
            if a.profile:
                cur = db.execute("PROFILE " + a.query)
                rows = cur.data()
                summary = cur.consume()
                res = {"rows": rows[:20], "plan": summary.plan, "elapsed_ms": summary.elapsed_ms,
                       "notifications": summary.notifications}
            else:
                res = db.execute(a.query).data()
    finally:
        db.close()

    if a.json:
        print(json.dumps(res, indent=2, default=str))
    elif a.cmd == "trace":
        show_trace(res)
    elif a.cmd == "match":
        show_match(res)
    elif a.cmd == "gaps":
        show_gaps(res)
    elif a.cmd == "rings":
        show_rings(res)
    elif a.cmd == "influence":
        show_influence(res)
    elif a.cmd == "cypher" and a.profile:
        show_rows(res["rows"])
        print()
        print(bold(f"Plan (PROFILE), {res['elapsed_ms']} ms total:"))
        show_plan(res["plan"]["root"])
        for n in res["notifications"]:
            print(col(f"  {n.get('title')}: {n.get('description')}", "33"))
            if n.get("remedy"):
                print(dim(f"    remedy: {n['remedy']}"))
        print()
    elif a.cmd == "stats":
        print(json.dumps(res, indent=2))
    else:
        show_rows(res)


def run():
    """Entry point: Relate's own error messages, not Python stack traces."""
    import relate
    try:
        main()
    except relate.Error as e:
        msg = str(e)
        if "database not found" in msg:
            msg = "store not found. Build it with: python -m propagraph build"
        sys.exit(f"Relate: {msg}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    run()
