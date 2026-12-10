import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from propagraph import semantic  # noqa: E402
from propagraph.store import build_store, connect  # noqa: E402

AI = semantic.available() and os.environ.get("PROPAGRAPH_TEST_AI", "1") == "1"
needs_ai = pytest.mark.skipif(not AI, reason="multilingual model not installed (pip install -r requirements-ai.txt)")


@pytest.fixture(scope="session")
def store_path(tmp_path_factory):
    """A fresh build of the demo store, so tests never depend on (or touch) the committed file."""
    path = tmp_path_factory.mktemp("store") / "test.rl"
    build_store(path)
    return path


@pytest.fixture()
def db(store_path):
    conn = connect(store_path, read_only=True)
    yield conn
    conn.close()
