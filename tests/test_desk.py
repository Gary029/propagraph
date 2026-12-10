"""The investigation desk: parallel readers, one writer, atomic reports, merged findings."""
import threading

import pytest

from propagraph import desk


@pytest.fixture()
def desk_dir(tmp_path, monkeypatch):
    path = tmp_path / "desk"
    monkeypatch.setattr(desk, "DESK", path)
    return path


def test_parallel_analysts_and_atomic_reports(desk_dir):
    res = desk.run_desk(fresh=True)
    outcome = {r["analyst"]: r["outcome"] for r in res["reports"]}
    assert outcome["Careless intern"] == "rolled back"
    assert all(v == "committed" for k, v in outcome.items() if k != "Careless intern")
    assert res["rejected_findings_in_graph"] == 0
    assert res["confirmed_by_two"] == 6          # the two tracers overlap on six headlines
    bookmarks = [r["bookmark"] for r in res["reports"] if r["outcome"] == "committed"]
    assert len(set(bookmarks)) == len(bookmarks)  # one transaction per report


def test_rolled_back_report_leaves_no_trace(desk_dir):
    desk.run_desk(fresh=True)
    rows = desk.findings(desk_dir)
    assert not any("post-999" in r["summary"] for r in rows)
    # the intern's valid finding was also discarded: only the tracer filed it
    f = next(r for r in rows if r["summary"].startswith("post-001 traces"))
    assert "Careless intern" not in f["analysts"]


def test_concurrent_writers_take_turns_without_losing_updates(desk_dir):
    desk.run_desk(fresh=True)
    results = []

    def agent(i):
        results.append(desk.file_one(f"Agent-{i}", "agent-note", "chain confirmed", ["post-001", "post-002"]))

    threads = [threading.Thread(target=agent, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(r["filed"] for r in results)
    note = next(r for r in desk.findings(desk_dir) if r["kind"] == "agent-note")
    assert note["confirmations"] == 4 and len(note["analysts"]) == 4


def test_finding_with_missing_evidence_is_refused(desk_dir):
    desk.run_desk(fresh=True)
    r = desk.file_one("Agent", "origin", "made up", ["post-404"])
    assert r["filed"] is False and "post-404" in r["reason"]
