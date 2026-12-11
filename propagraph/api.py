"""Propagraph online: the newspaper (web/) plus a small read-only API, in one process for Cloud Run.

    python -m propagraph.api            # serves on $PORT (default 8080), all interfaces

    GET /api/health                     -> {"ok": true, ...}
    GET /api/article?url=<https://...>  -> the single-article check (see article.py), without the local LLM
    GET /api/factcheck?q=<claim>        -> published fact-checks on a claim, any language

Safety (see docs/security.md):
  - read-only: the stores are opened read-only, nothing is ever written
  - article fetches go through live.public_url(): public http(s) addresses only, every redirect re-checked
  - per-client rate limits and a cap on concurrent article checks; inputs are length-limited
  - CORS only for the GitHub Pages demo and local development
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import threading
import time
import urllib.parse
from collections import defaultdict, deque
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
ALLOWED_ORIGINS = {"https://gary029.github.io", "http://127.0.0.1:8077", "http://localhost:8077"}
LIMITS = {"article": (6, 60), "factcheck": (30, 60)}      # requests per window (seconds), per client
ARTICLE_SLOTS = threading.BoundedSemaphore(int(os.environ.get("ARTICLE_SLOTS", "3")))
_hits: dict = defaultdict(deque)
_hits_lock = threading.Lock()


def allowed(client: str, kind: str, now: float | None = None) -> bool:
    """Sliding-window rate limit per client and endpoint."""
    n, window = LIMITS[kind]
    now = time.monotonic() if now is None else now
    with _hits_lock:
        q = _hits[(client, kind)]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= n:
            return False
        q.append(now)
        return True


def article_payload(url: str) -> tuple[int, dict]:
    from .article import check
    if not url or len(url) > 2048:
        return 400, {"error": "Give the article's address as ?url=https://..."}
    if not ARTICLE_SLOTS.acquire(timeout=20):
        return 503, {"error": "Busy checking other articles; try again in a moment."}
    try:
        r = check(url, coverage=True, use_llm=False, gdelt_tries=1)   # one GDELT try: a web visitor should not wait out its throttling
    except ValueError as e:
        return 422, {"error": str(e)}
    finally:
        ARTICLE_SLOTS.release()
    r["techniques"]["flags"] = r["techniques"]["flags"][:12]
    if r.get("same_story"):
        r["same_story_total"] = len(r["same_story"])
        r["same_story"] = r["same_story"][:40]
    return 200, r


def factcheck_payload(q: str) -> tuple[int, dict]:
    from . import factchecks as fc
    q = (q or "").strip()
    if not q or len(q) > 300:
        return 400, {"error": "Give a claim of up to 300 characters as ?q=..."}
    found = fc.search(q, 5)
    if not found.get("available"):
        return 503, {"error": "The fact-check library is not available on this server."}
    return 200, {"query": q, "fact_checked": found["fact_checked"], "matches": found["matches"]}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".wasm": "application/wasm", ".js": "text/javascript", ".json": "application/json",
                      ".rl": "application/octet-stream"}
    server_version = "Propagraph"
    sys_version = ""

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        super().end_headers()

    def client(self) -> str:
        # Cloud Run puts the caller first in X-Forwarded-For
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def send_json(self, status: int, body: dict):
        data = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parts = urllib.parse.urlsplit(self.path)
        if not parts.path.startswith("/api/"):
            return super().do_GET()
        qs = urllib.parse.parse_qs(parts.query)
        try:
            if parts.path == "/api/health":
                return self.send_json(200, {"ok": True, "service": "propagraph", "read_only": True})
            if parts.path == "/api/article":
                if not allowed(self.client(), "article"):
                    return self.send_json(429, {"error": "Too many article checks; wait a minute."})
                return self.send_json(*article_payload(qs.get("url", [""])[0]))
            if parts.path == "/api/factcheck":
                if not allowed(self.client(), "factcheck"):
                    return self.send_json(429, {"error": "Too many checks; wait a minute."})
                return self.send_json(*factcheck_payload(qs.get("q", [""])[0]))
            return self.send_json(404, {"error": "Unknown endpoint."})
        except Exception:   # never leak a stack trace
            return self.send_json(500, {"error": "The check failed on the server."})

    def do_POST(self):
        self.send_json(405, {"error": "Read-only service."})

    do_PUT = do_DELETE = do_PATCH = do_POST

    def log_message(self, fmt, *args):
        if os.environ.get("PROPAGRAPH_LOG") == "1":
            super().log_message(fmt, *args)


def main():
    port = int(os.environ.get("PORT", "8080"))
    host = os.environ.get("HOST", "0.0.0.0")
    handler = functools.partial(Handler, directory=str(WEB))
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"Propagraph online at http://{host}:{port}/", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
