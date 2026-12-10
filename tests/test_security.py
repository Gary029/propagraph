"""Security regressions: SSRF guard, web output escaping and link schemes, CSP, terminal escapes, secrets."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from propagraph.live import public_url, read_page

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:11434/api/version", "http://localhost:7474/", "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.1/", "http://192.168.1.1/", "http://[::1]/", "http://0.0.0.0/",
    "file:///etc/passwd", "javascript:alert(1)", "ftp://example.com/x",
])
def test_ssrf_guard_refuses_non_public_targets(url):
    assert public_url(url) is False


def test_page_reader_never_touches_localhost():
    assert read_page("http://127.0.0.1:11434/api/version") is None


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_web_escaping_and_link_schemes():
    payload = json.dumps("<img src=x onerror=alert(1)>\"'")
    script = (f"import {{ esc, safeUrl }} from {json.dumps((ROOT / 'web' / 'safe.js').as_uri())};"
              f"console.log(JSON.stringify([esc({payload}), safeUrl('javascript:alert(1)'),"
              "safeUrl('data:text/html,x'), safeUrl('https://example.com/a?b=1'), safeUrl('not a url')]));")
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                                    check=True).stdout)
    assert "<" not in out[0] and '"' not in out[0] and "'" not in out[0]
    assert out[1] == "#" and out[2] == "#" and out[4] == "#"
    assert out[3] == "https://example.com/a?b=1"


def test_web_page_has_a_content_security_policy():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'http-equiv="Content-Security-Policy"' in html
    assert "object-src 'none'" in html and "default-src 'self'" in html


def test_cli_strips_terminal_escape_sequences():
    from propagraph.__main__ import clean
    assert "\x1b" not in clean("title\x1b[2J\x1b]0;x\x07") and "\x07" not in clean("a\x07b")


def test_aura_credentials_are_never_tracked():
    ignored = subprocess.run(["git", "check-ignore", "-q", "neo4j.env"], cwd=ROOT).returncode == 0
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "neo4j.env"], cwd=ROOT,
                             capture_output=True).returncode == 0
    assert ignored and not tracked
