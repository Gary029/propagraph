"""Bridges to the Neo4j ecosystem through the `relate` CLI (install: https://relatedb.ai/docs/get-started/install).

serve: Neo4j drivers, Neo4j Browser and HTTP clients query propagraph.rl over Bolt / Query API v2.
push:  the investigation desk's findings, with their evidence, go to a shared Neo4j Aura database.
pull:  any desk pulls a slice of that shared graph back into a local Relate file.
"""
import os
import shutil
import subprocess
from pathlib import Path

from .store import DEFAULT_STORE, ROOT

DESK = ROOT / "desk"
ENV = ROOT / "neo4j.env"
FINDINGS = "MATCH (a:Analyst)-[f:FILED]->(x:Finding)-[c:CITES_EVIDENCE]->(e) RETURN a, f, x, c, e"


def relate_bin() -> str:
    found = shutil.which("relate") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "relate" / "relate.exe")
    if not Path(found).exists() and not shutil.which("relate"):
        raise SystemExit("The relate CLI is not installed. See https://relatedb.ai/docs/get-started/install")
    return found


def serve(bolt: int = 7687, http: int = 7474, auth: str = "none") -> int:
    cmd = [relate_bin(), "serve", "--database", str(DEFAULT_STORE), "--read-only",
           "--bolt", str(bolt), "--http", str(http), "--auth", auth, "--bolt-identity", "Neo4j/5.26.0"]
    print(f"Serving {DEFAULT_STORE.name} read-only: bolt://127.0.0.1:{bolt}  http://127.0.0.1:{http}/db/neo4j/query/v2")
    print("Neo4j driver:  GraphDatabase.driver('bolt://127.0.0.1:%d', auth=None)   (Ctrl+C to stop)" % bolt)
    return subprocess.call(cmd)


def push(dry_run: bool = True, env: Path = ENV) -> int:
    if not env.exists():
        raise SystemExit(f"{env.name} not found: copy neo4j.env.example to neo4j.env and fill in your Aura details.")
    cmd = [relate_bin(), "push", "--to", str(env), "--database", str(DESK), "--query", FINDINGS]
    return subprocess.call(cmd + (["--dry-run"] if dry_run else []))


def pull(out: Path = ROOT / "aura-mirror.rl", kind: str = "origin", env: Path = ENV) -> int:
    if not env.exists():
        raise SystemExit(f"{env.name} not found: copy neo4j.env.example to neo4j.env and fill in your Aura details.")
    if out.exists():
        out.unlink()
    query = ("MATCH (a:Analyst)-[f:FILED]->(x:Finding {kind: $kind})-[c:CITES_EVIDENCE]->(e) RETURN a, f, x, c, e")
    code = subprocess.call([relate_bin(), "pull", "--from", str(env), "--query", query,
                            "--param", f"kind={kind}", "--database", str(out)])
    if code == 0:
        subprocess.call([relate_bin(), "--database", str(out), "--read-only", "--mode", "table",
                         "MATCH (x:Finding) RETURN x.kind AS kind, count(x) AS findings, sum(x.confirmations) AS confirmations"])
    return code
