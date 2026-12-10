"""Neo4j's own graph visualisation (neo4j-viz / NVL) for Propagraph results.

Relate query results go straight into relate.viz.to_visualization_graph, so the same Cypher the CLI
runs produces a Neo4j-style interactive graph. Writes standalone HTML pages to docs/.
Requires:  pip install neo4j-viz
"""
from pathlib import Path

from relate.viz import to_visualization_graph

from .store import ROOT, connect

VIEWS = {
    "viz-trace.html": ("The laundering chain behind post-001, with the sources that published each hop", """
MATCH p = (s:Post {id: 'post-001'})-[:CITES]->{0,20}(r:Post)
WHERE NOT (r)-[:CITES]->()
UNWIND nodes(p) AS post
MATCH (src:Source)-[pub:PUBLISHED]->(post)
OPTIONAL MATCH (post)-[u:USES_TECHNIQUE]->(t:Technique)
RETURN p, src, pub, u, t
"""),
    "viz-ring.html": ("The coordinated cluster found by Louvain and the posts it boosted within minutes", """
MATCH (c:Cluster {coordinated: true})<-[ic:IN_CLUSTER]-(a:Account)-[amp:AMPLIFIED]->(post:Post)-[e:EXPRESSES]->(n:Narrative)
WHERE amp.minutes_after <= 10
RETURN c, ic, a, amp, post, e, n LIMIT 400
"""),
}

CAPTIONS = {"Post": "title", "Source": "name", "Technique": "name", "Account": "handle", "Cluster": "id",
            "Narrative": "id", "Community": "name"}


def export(out_dir: Path = ROOT / "docs") -> list[str]:
    db = connect(read_only=True)
    written = []
    try:
        for name, (title, cypher) in VIEWS.items():
            vg = to_visualization_graph(db.execute(cypher), node_caption=CAPTIONS)
            try:  # colour by node label, so posts, sources and techniques read apart
                vg.color_nodes(field="labels")
            except Exception:
                pass
            html = vg.render(height="720px", theme="light").data
            page = (f"<!doctype html><meta charset='utf-8'><title>{title}</title>"
                    f"<body style='margin:0;font-family:Georgia,serif;background:#f5f0e6'>"
                    f"<p style='padding:12px 16px;margin:0'>{title}. Rendered by neo4j-viz from a Relate query "
                    f"(propagraph/viz.py).</p>{html}</body>")
            (out_dir / name).write_text(page, encoding="utf-8")
            written.append(str(out_dir / name))
    finally:
        db.close()
    return written
