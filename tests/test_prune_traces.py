"""scripts/prune_traces.py: list changes nothing; apply trims only listed traces and keeps the header [synthetic]."""
import json
import os
import time

import pytest

from scripts import prune_traces as PT


def _run(root, name, age_days, lines=3):
    d = root / name / "exchange_x"
    d.mkdir(parents=True)
    t = d / "trace.jsonl"
    rows = [{"type": "header", "config": {"seed": 1}, "git_commit": "abc"}] + [{"i": i} for i in range(lines - 1)]
    t.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (root / name / "summary.json").write_text("{}", encoding="utf-8")
    old = time.time() - age_days * 86400
    os.utime(t, (old, old))
    return t


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(PT, "REPO", tmp_path)
    root = tmp_path / "runs" / "cloud"
    return root


def test_list_selects_old_unkept_and_changes_nothing(runs, tmp_path):
    a = _run(runs, "old_a", 10)
    b = _run(runs, "old_keep", 10)
    c = _run(runs, "new_c", 1)
    keep = tmp_path / "keep.txt"
    keep.write_text("old_keep  # twin\n", encoding="utf-8")
    got = PT.candidates(runs, 7, PT._keep_patterns(keep))
    assert got == [a]
    out = tmp_path / "list.txt"
    r = PT.write_list(got, out, 7)
    assert r["n"] == 1 and a.exists() and b.exists() and c.exists()
    assert a.as_posix() in out.read_text(encoding="utf-8")


def test_apply_trims_listed_traces_and_keeps_header(runs, tmp_path):
    a = _run(runs, "old_a", 10)
    b = _run(runs, "old_b", 10)
    lst = tmp_path / "list.txt"
    lst.write_text("# comment\n" + a.as_posix() + "\n", encoding="utf-8")
    r = PT.apply(lst)
    assert r["trimmed"] == 1 and not r["refused"]
    assert not a.exists() and b.exists()
    hdr = json.loads((a.parent / "trace_header.json").read_text(encoding="utf-8"))
    assert hdr["git_commit"] == "abc" and hdr["config"]["seed"] == 1
    note = json.loads((a.parent / "trace_pruned.json").read_text(encoding="utf-8"))
    assert note["lines"] == 3 and len(note["sha256"]) == 64
    assert (runs / "old_a" / "summary.json").exists()


def test_apply_refuses_paths_outside_runs_and_bad_headers(runs, tmp_path):
    outside = tmp_path / "elsewhere" / "trace.jsonl"
    outside.parent.mkdir()
    outside.write_text('{"a": 1}\n', encoding="utf-8")
    bad = _run(runs, "bad", 10)
    bad.write_text("not json\n", encoding="utf-8")
    other = runs / "x" / "notes.jsonl"
    other.parent.mkdir(parents=True)
    other.write_text("{}\n", encoding="utf-8")
    lst = tmp_path / "list.txt"
    lst.write_text("\n".join(p.as_posix() for p in (outside, bad, other)) + "\n", encoding="utf-8")
    r = PT.apply(lst)
    assert r["trimmed"] == 0 and len(r["refused"]) == 3
    assert outside.exists() and bad.exists() and other.exists()
