"""Local AI: the technique detector (multilingual model) and the text-to-Cypher assistant (Ollama)."""
import json
import urllib.request

import pytest
from conftest import needs_ai

from propagraph import techniques as T


@needs_ai
def test_technique_detector_held_out_accuracy():
    r = T.evaluate(write=False)
    assert r["test_posts"] > 50
    assert r["micro"]["f1"] >= 0.7 and r["micro"]["recall"] >= 0.85


@needs_ai
def test_technique_detector_reads_indonesian():
    found = {d["technique"] for d in T.detect(["Ini adalah skandal terbesar sepanjang sejarah negeri kita. "
                                               "Anak-anak kita berada dalam bahaya besar jika ini dibiarkan."])[0]}
    assert {"exaggeration", "appeal-to-fear"} <= found


@needs_ai
def test_neutral_text_has_no_technique():
    assert T.detect(["The ministry published its annual report on Tuesday."])[0] == []


def _ollama_up():
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=2)
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _ollama_up(), reason="Ollama not running")
def test_ask_answers_a_known_question():
    from propagraph.ask import ask
    r = ask("How many hops is post-001 from its origin?", answer=False)
    assert "5" in json.dumps(r["rows"])


def test_result_checks_catch_empty_and_null_results():
    from propagraph.ask import result_problem
    schema = "(:Post)-[:USES_TECHNIQUE]->(:Technique)"
    assert "direction" in result_problem("MATCH (t:Technique)-[:USES_TECHNIQUE]->(p) RETURN t", [], schema)
    assert "null" in result_problem("MATCH (s) RETURN s.x", [{"x": None}], schema)
    assert result_problem("MATCH (s) RETURN s.x", [{"x": 1}], schema) is None
    sorted_desc = "MATCH (s:Source) RETURN s.name AS n, s.influence AS i ORDER BY i DESC LIMIT 1"
    assert "nulls sort first" in result_problem(sorted_desc, [{"n": "X", "i": None}], schema)
