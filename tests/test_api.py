"""The online API: read-only, rate-limited, SSRF-guarded, no stack traces."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from propagraph import api


@pytest.fixture(scope="module")
def base():
    import functools
    import http.server
    handler = functools.partial(api.Handler, directory=str(api.WEB))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url, method="GET", headers=None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_health_and_page(base):
    status, _, body = get(base + "/api/health")
    assert status == 200 and json.loads(body)["read_only"] is True
    status, headers, _ = get(base + "/")
    assert status == 200 and headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("url", ["http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:8099/api/health",
                                 "file:///etc/passwd", "javascript:alert(1)"])
def test_article_refuses_non_public(base, url):
    api._hits.clear()
    status, _, body = get(base + "/api/article?url=" + urllib.parse.quote(url, safe=""))
    assert status == 422 and "public" in json.loads(body)["error"]


def test_writes_and_unknown_paths_refused(base):
    assert get(base + "/api/article", method="POST")[0] == 405
    assert get(base + "/api/nope")[0] == 404
    assert get(base + "/%2e%2e/neo4j.env")[0] == 404


def test_cors_only_for_the_demo(base):
    _, h, _ = get(base + "/api/health", headers={"Origin": "https://gary029.github.io"})
    assert h.get("Access-Control-Allow-Origin") == "https://gary029.github.io"
    _, h, _ = get(base + "/api/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in h


def test_rate_limit():
    api._hits.clear()
    assert all(api.allowed("1.2.3.4", "article", now=100 + i) for i in range(6))
    assert not api.allowed("1.2.3.4", "article", now=106)
    assert api.allowed("5.6.7.8", "article", now=106)          # another client is not affected
    assert api.allowed("1.2.3.4", "article", now=100 + 61)     # the window slides
