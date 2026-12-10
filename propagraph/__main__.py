"""Propagraph command line.

    python -m propagraph build                 rebuild propagraph.rl from the seeded generator
    python -m propagraph narratives            list narratives and their fact-checks
    python -m propagraph trace post-001        follow a post back to the origin of its claim
    python -m propagraph match "some text"     is this text a known narrative, reworded?
    python -m propagraph gaps fluoride-plot    communities that saw the claim but not the fact-check
    python -m propagraph rings                 accounts that boost several narratives within minutes
    python -m propagraph cypher "MATCH ..."    run any read-only Cypher against the store
    python -m propagraph web                   open the browser view (Relate running as WebAssembly)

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
        print(wrap(f"\"{r['title']}\" - {r['text']}"))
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
    else:
        print(bold("\nNo known narrative matches this text."))
    print(dim("\n  nearest posts:"))
    for r in res["matches"]:
        print(f"  {r['score']:.3f}  {r['post_id']}  {r['title'][:48]:<48}  {dim(r['narrative_id'] or '-')}")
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
    lo, hi = res["created_range"]
    print(bold(f"\n{res['count']} accounts boosted 2+ narratives within 10 minutes of publication; "
               f"all were created between {lo} and {hi}.\n"))
    for r in res["accounts"]:
        print(f"  {r['account']:<22} created {r['created']}  {r['fast_boosts']:>3} fast boosts  "
              f"{r['narratives']} narratives  {r['communities']} communities")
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
    p = sub.add_parser("gaps", help="communities the fact-check never reached")
    p.add_argument("narrative_id")
    sub.add_parser("rings", help="fast multi-narrative amplifiers")
    p = sub.add_parser("cypher", help="run a read-only Cypher query")
    p.add_argument("query")
    sub.add_parser("export-web", help="write web/graph.json and web/queries.json from the store")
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
            res = q.match(db, a.text, a.k)
        elif a.cmd == "gaps":
            res = q.gaps(db, a.narrative_id)
        elif a.cmd == "rings":
            res = q.rings(db)
        elif a.cmd == "cypher":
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
    elif a.cmd == "stats":
        print(json.dumps(res, indent=2))
    else:
        show_rows(res)


if __name__ == "__main__":
    main()
