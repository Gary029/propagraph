"""Ask the graph in plain language, answered by a local language model (Ollama) writing Cypher for Relate.

1. The schema is read from the store itself (labels, relationship types, property keys).
2. The local model writes one Cypher query.
3. Relate plans it with classify() before anything runs: writes are refused.
4. It runs with a statement timeout. If Relate returns an error, the exact error text (Relate's errors
   name the problem and often a remedy) goes back to the model, which repairs its query (max 3 tries).
5. The model answers from the returned rows only.

Nothing leaves the machine: the model runs in Ollama on localhost.
Setup:  install Ollama (https://ollama.com), then `ollama pull qwen2.5-coder:7b` (or :3b on smaller GPUs).
"""
import json
import re
import time
import urllib.request

from .store import connect

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen2.5-coder:7b"   # 8/10 with self-repair; qwen2.5-coder:3b scores 7/10 and is faster

EXAMPLES = """
Q: Where did post post-001 come from?
MATCH p = (s:Post {id: 'post-001'})-[:CITES]->{0,20}(r:Post) WHERE NOT (r)-[:CITES]->()
MATCH (src:Source)-[:PUBLISHED]->(r) RETURN src.name AS origin, length(p) AS hops

Q: How many posts does each narrative have?
MATCH (n:Narrative)<-[:EXPRESSES]-(p:Post) RETURN n.id AS narrative, count(p) AS posts ORDER BY posts DESC

Q: Which communities shared the narrative grain-hoax?
MATCH (n:Narrative {id: 'grain-hoax'})<-[:EXPRESSES]-(:Post)<-[:SHARED]-(:Account)-[:MEMBER_OF]->(c:Community)
RETURN DISTINCT c.name AS community
""".strip()

RULES = """You write one read-only Cypher query for an embedded openCypher graph database (Relate).
Rules: use only the labels, relationship types and properties in the schema; return named columns;
add LIMIT 25 unless counting; never write, create, delete or set anything.
Reply with the query only, inside a ```cypher block."""


def schema(db) -> str:
    labels = [r["l"] for r in db.execute("MATCH (n) UNWIND labels(n) AS l RETURN DISTINCT l ORDER BY l").data()]
    lines = []
    for lb in labels:
        quoted = lb.replace("`", "``")   # a label name can never break out of its backticks
        keys = db.execute(f"MATCH (n:`{quoted}`) WITH n LIMIT 50 UNWIND keys(n) AS k RETURN DISTINCT k ORDER BY k").data()
        keys = [k["k"] for k in keys if k["k"] not in ("embedding", "semantic")]
        lines.append(f"(:{lb} {{{', '.join(keys)}}})")
    pats = db.execute("MATCH (a)-[r]->(b) RETURN DISTINCT labels(a)[0] AS a, type(r) AS t, labels(b)[0] AS b ORDER BY t").data()
    lines += [f"(:{p['a']})-[:{p['t']}]->(:{p['b']})" for p in pats]
    lines.append("Meanings: Cluster.size = number of accounts in the cluster; Cluster.coordinated = true for a "
                 "coordinated ring; Source.influence and Post.pagerank = PageRank scores (higher = more relied on); "
                 "a fact-check reaches a community when a member SHARED the FactCheck that DEBUNKS the narrative.")
    ids = db.execute("MATCH (n:Narrative) RETURN collect(n.id) AS ids").single()["ids"]
    lines.append(f"Narrative ids: {', '.join(ids)}. Source.type is one of anonymous, fringe, influencer, mainstream, factcheck.")
    return "\n".join(lines)


def chat(messages: list, model: str = MODEL, timeout: int = 120) -> str:
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "options": {"temperature": 0, "num_ctx": 4096}}).encode()
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["message"]["content"]


def extract(text: str) -> str:
    m = re.search(r"```(?:cypher)?\s*(.+?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip().rstrip(";")


def result_problem(cypher: str, rows: list, schema_text: str):
    """Results that run but look wrong get a specific hint back to the model (part of self-repair)."""
    if not rows:
        used = sorted(set(re.findall(r":([A-Z_]{3,})\b", cypher)))
        dirs = [ln for ln in schema_text.splitlines() if any(f"[:{t}]" in ln for t in used)]
        return ("The query ran but returned no rows. Check each relationship's direction against the schema"
                + (": " + "; ".join(dirs) if dirs else "") + ". Also check property values and labels.")
    if all(all(v is None for v in r.values()) for r in rows):
        return ("The query returned only null values. Filter with WHERE x IS NOT NULL (nulls sort first in DESC "
                "order) and return the name of what you found, not only the number.")
    if re.search(r"ORDER\s+BY\s+.+\bDESC\b", cypher, re.I | re.S) and any(v is None for v in rows[0].values()):
        return ("The top row has a null value: in Cypher, nulls sort first in DESC order. Add WHERE <sorted "
                "property> IS NOT NULL before sorting.")
    return None


def ask(question: str, repair: bool = True, answer: bool = True, model: str = MODEL, max_tries: int = 3) -> dict:
    db = connect(read_only=True)
    db.statement_timeout = 5
    t0 = time.perf_counter()
    try:
        schema_text = schema(db)
        messages = [{"role": "system", "content": RULES + "\n\nSchema:\n" + schema_text + "\n\nExamples:\n" + EXAMPLES},
                    {"role": "user", "content": question}]
        attempts = []
        for _ in range(max_tries if repair else 1):
            cypher = extract(chat(messages, model))
            step = {"cypher": cypher}
            try:
                kind = db.classify(cypher).query_type
                if kind != "r":
                    raise ValueError(f"refused: the query would {'write' if 'w' in kind else 'change the schema'}; "
                                     "write a read-only MATCH ... RETURN query")
                rows = [r.to_dict() if hasattr(r, "to_dict") else dict(r) for r in db.execute(cypher).fetch(25)]
                step["rows"] = rows
                problem = result_problem(cypher, rows, schema_text) if repair else None
                if problem is None:
                    attempts.append(step)
                    break
                step["check"] = problem
                attempts.append(step)
                messages += [{"role": "assistant", "content": f"```cypher\n{cypher}\n```"},
                             {"role": "user", "content": problem + " Reply with the corrected query only."}]
                continue
            except Exception as e:
                err = str(e).strip()
                step["error"] = err.splitlines()[0][:300]
                attempts.append(step)
                messages += [{"role": "assistant", "content": f"```cypher\n{cypher}\n```"},
                             {"role": "user", "content": f"Relate rejected that query with this error:\n{err[:800]}\n"
                                                         "Fix the query. Reply with the corrected query only."}]
        final = attempts[-1]
        out = {"question": question, "attempts": attempts, "cypher": final["cypher"], "rows": final.get("rows"),
               "error": final.get("error"), "repaired": len(attempts) > 1 and "rows" in final}
        if answer and final.get("rows") is not None:
            out["answer"] = chat([
                {"role": "system", "content": "Answer the question in one or two sentences using ONLY the rows given. "
                                              "If the rows are empty, say nothing was found. Do not add facts."},
                {"role": "user", "content": f"Question: {question}\nRows: {json.dumps(final['rows'][:25], default=str)}"}],
                model).strip()
        out["seconds"] = round(time.perf_counter() - t0, 1)
        return out
    finally:
        db.close()


# ---- evaluation: questions whose correct answer is known from the product's own queries ----
EVAL = [
    ("Which source first published the claim behind post-001?", lambda rows: "TruthDrop" in json.dumps(rows)),
    ("How many hops is post-001 from its origin?", lambda rows: "5" in json.dumps(rows)),
    ("How many narratives are in the graph?", lambda rows: re.search(r"\b3\b", json.dumps(rows)) is not None),
    ("How many accounts are there?", lambda rows: "300" in json.dumps(rows)),
    ("Which cluster is coordinated and how many accounts does it have?", lambda rows: "25" in json.dumps(rows)),
    ("Which communities never shared the fact-check for fluoride-plot?",
     lambda rows: all(c in json.dumps(rows) for c in ("Northern Farmers", "Riverside Parents", "Retirees Coast"))),
    ("Which source has the highest influence score?", lambda rows: "Daily Sentinel Online" in json.dumps(rows)),
    ("How many mainstream sources are there?", lambda rows: "6" in json.dumps(rows)),
    ("Which propaganda technique is used by the most posts?", lambda rows: "Loaded Language" in json.dumps(rows)),
    ("How many posts cite another post?", lambda rows: re.search(r"\b1(0[0-9]|1[0-9])\b", json.dumps(rows)) is not None),
]


def evaluate(model: str = MODEL) -> dict:
    results = {}
    for mode in ("no_repair", "repair"):
        ok, detail = 0, []
        for q, check in EVAL:
            r = ask(q, repair=(mode == "repair"), answer=False, model=model)
            good = r["rows"] is not None and check(r["rows"])
            ok += good
            detail.append({"question": q, "correct": good, "tries": len(r["attempts"]), "error": r["error"]})
        results[mode] = {"correct": ok, "of": len(EVAL), "detail": detail}
    return results
