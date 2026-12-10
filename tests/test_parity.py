"""The browser (web/embed.js) must embed text exactly like Python (propagraph/embed.py)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from propagraph.embed import embed, tokens

WEB = Path(__file__).resolve().parent.parent / "web"
TEXTS = ["The new water fluoride law is a foreign plot to weaken Veridian children.",
         "Vaccines, autism and the 'plots' they're poisoning us with!",
         "Gudang penuh, krisis gandum itu direkayasa kementerian.", ""]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_and_python_embedders_agree():
    script = (f"import {{ embed, tokens }} from {json.dumps((WEB / 'embed.js').as_uri())};"
              f"const t = {json.dumps(TEXTS)};"
              "console.log(JSON.stringify(t.map((x) => [tokens(x), embed(x)])));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    for text, (js_tokens, js_vec) in zip(TEXTS, js):
        assert js_tokens == tokens(text)
        assert max(abs(a - b) for a, b in zip(js_vec, embed(text))) < 1e-6
