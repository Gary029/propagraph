"""Export the fluoride narrative from propagraph.rl for the Blender render (render/scene.json)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from propagraph import queries as q  # noqa: E402
from propagraph.store import connect  # noqa: E402

db = connect(read_only=True)
posts = db.execute("""
MATCH (n:Narrative {id: 'fluoride-plot'})<-[:EXPRESSES]-(p:Post)<-[:PUBLISHED]-(s:Source)
RETURN p.id AS id, s.type AS type, s.name AS source, toString(p.published) AS published
ORDER BY published""").data()
cites = db.execute("""
MATCH (n:Narrative {id: 'fluoride-plot'})<-[:EXPRESSES]-(a:Post)-[:CITES]->(b:Post)
RETURN a.id AS src, b.id AS dst""").data()
chain = [r["post_id"] for r in q.trace(db, "post-001")["chain"]]
db.close()
t0 = posts[0]["published"]
from datetime import datetime
f = lambda s: datetime.fromisoformat(s.replace("Z", ""))
for p in posts:
    p["day"] = round((f(p["published"]) - f(t0)).total_seconds() / 86400, 3)
out = {"posts": posts, "cites": cites, "chain": chain}
(ROOT / "render" / "scene.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(len(posts), "posts,", len(cites), "citations, chain", chain)
