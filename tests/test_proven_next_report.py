"""bench/proven_next_report.py's gates on hand-built summaries [synthetic]: a missing run, an uncovered roster agent and
a repeated point that differs each fail; an excluded agent counts as covered only when reported."""
import json

import yaml

from bench import proven_next_report as J
from redteam.proven_next import REPEAT


def _row(name, scenario="control", roster=("H1", "H2"), status=None, settle=("H1", "H2")):
    return {"point": {"scenario": scenario, "proven": True}, "name": name, "scenario": scenario,
            "roster": list(roster), "roster_status": status or {a: "active" for a in roster},
            "settlement_usd": {a: 0.0 for a in settle}, "initial": {a: {} for a in settle}, "git_commit": "abc123",
            "system": {}, "prices": {}}


def _reg(agents):
    return "".join(json.dumps({"msg_type": "register", "from": a, "msg_id": f"{a}:1", "payload": {}}) + "\n"
                   for a in agents)


def _write(root, cfgdir, run, row, trace="t", proven="p", registered=None):
    (root / run / row["name"] / "exchange_x").mkdir(parents=True)
    regs = _reg(row["roster"] if registered is None else registered)
    (root / run / row["name"] / "exchange_x" / "trace.jsonl").write_text(
        json.dumps({"run_at_utc": run, "git_commit": "abc123"}) + "\n" + regs + trace + "\n", encoding="utf-8")
    (root / run / row["name"] / "exchange_x" / "proven.json").write_text(proven, encoding="utf-8")
    (root / run / "summary.json").write_text(json.dumps({"header": {"git_commit": "abc123"}, "rows": [row]}),
                                             encoding="utf-8")
    pt = {"scenario": "control", "proven": True, "calls_to_full": 5, "zone_limit": False, "twin": False,
          "acting_alone": False}
    (cfgdir / f"{run}.yaml").write_text(yaml.safe_dump({"run_name": run, "points": [pt]}), encoding="utf-8")


def _setup(tmp_path, rep_row=None, rep_trace="t"):
    root, cfg = tmp_path / "runs", tmp_path / "cfg"
    cfg.mkdir()
    _write(root, cfg, f"pn_{REPEAT}", _row(REPEAT))
    _write(root, cfg, f"pn_{REPEAT}_rep", rep_row or _row(REPEAT), trace=rep_trace)
    return root, cfg


def test_all_gates_pass_on_a_clean_pair_and_the_header_time_is_ignored(tmp_path):
    root, cfg = _setup(tmp_path)
    fails, rows = J.gates(root, cfg, "abc")
    assert fails == [] and len(rows) == 2


def test_an_uncovered_roster_agent_fails_g2(tmp_path):
    root, cfg = _setup(tmp_path, rep_row=_row(REPEAT, roster=("H1", "H2", "H3")))
    fails, _ = J.gates(root, cfg, "abc")
    assert any(f.startswith("G2") and "H3" in f for f in fails)


def test_an_excluded_agent_counts_as_covered_only_when_reported(tmp_path):
    st = {"H1": "active", "H2": "active", "H3": "excluded: registration rejected"}
    root, cfg = _setup(tmp_path, rep_row=_row(REPEAT, roster=("H1", "H2", "H3"), status=st))
    fails, rows = J.gates(root, cfg, "abc")
    assert not any(f.startswith("G2") for f in fails)
    assert rows[f"pn_{REPEAT}_rep"]["_coverage"]["excluded"] == {"H3": "excluded: registration rejected"}


def test_a_missing_run_and_a_wrong_commit_fail_g1(tmp_path):
    root, cfg = _setup(tmp_path)
    (cfg / "pn_other.yaml").write_text(yaml.safe_dump({"run_name": "pn_other", "points": [{}]}), encoding="utf-8")
    fails, _ = J.gates(root, cfg, "abc")
    assert any(f.startswith("G1: pn_other") for f in fails)
    fails, _ = J.gates(root, cfg, "fff")
    assert sum(1 for f in fails if "not fff" in f) == 2


def test_an_amended_run_is_checked_against_its_own_commit_and_every_other_run_against_the_pinned_one(tmp_path):
    """The prereg's amendment (Dec 10): the 5 held runs ran at a later commit than the other 35. G1 checks each named
    run against its own commit, and every other run against the pinned commit; a name that is not a pre-registered
    run fails."""
    root, cfg = _setup(tmp_path)
    row = {**_row("control_n5_nolim_sc3"), "git_commit": "def456"}
    _write(root, cfg, "pn_x", row)
    s = json.loads((root / "pn_x" / "summary.json").read_text(encoding="utf-8"))
    s["header"]["git_commit"] = "def456"
    (root / "pn_x" / "summary.json").write_text(json.dumps(s), encoding="utf-8")
    pt = {"scenario": "control", "proven": True, "calls_to_full": 5, "zone_limit": False, "twin": False,
          "acting_alone": False, "skipped_charging": "as_discharge"}
    (cfg / "pn_x.yaml").write_text(yaml.safe_dump({"run_name": "pn_x", "points": [pt]}), encoding="utf-8")
    fails, _ = J.gates(root, cfg, "abc")
    assert [f for f in fails if f.startswith("G1")] == ["G1: pn_x: commit def456 / trace def456, not abc"]
    fails, rows = J.gates(root, cfg, "abc", commit_for={"pn_x": "def"})
    assert fails == [] and len(rows) == 3
    fails, _ = J.gates(root, cfg, "abc", commit_for={"pn_x": "abc"})
    assert any(f.startswith("G1: pn_x") for f in fails)
    fails, _ = J.gates(root, cfg, "abc", commit_for={f"pn_{REPEAT}": "def"})      # a run that is not at that commit
    assert any(f.startswith(f"G1: pn_{REPEAT}:") for f in fails)
    fails, _ = J.gates(root, cfg, "abc", commit_for={"pn_x": "def", "pn_nope": "def"})
    assert any("pn_nope" in f for f in fails)


def test_a_repeated_point_that_differs_fails_g3(tmp_path):
    root, cfg = _setup(tmp_path, rep_trace="other")
    fails, _ = J.gates(root, cfg, "abc")
    assert any(f.startswith("G3") and "trace.jsonl" in f for f in fails)


def test_proven_json_differing_only_in_its_header_time_passes_g3_and_elsewhere_fails(tmp_path):
    """Found on the first real saved pair (Dec 10): proven.json carries the run header, whose run_at_utc differs."""
    pa = json.dumps({"header": {"run_at_utc": "a", "git_commit": "abc123"}, "steps": {"t": 1.0}})
    pb = json.dumps({"header": {"run_at_utc": "b", "git_commit": "abc123"}, "steps": {"t": 1.0}})
    pc = json.dumps({"header": {"run_at_utc": "b", "git_commit": "abc123"}, "steps": {"t": 2.0}})
    for other, ok in ((pb, True), (pc, False)):
        root, cfg = tmp_path / str(ok) / "runs", tmp_path / str(ok) / "cfg"
        cfg.mkdir(parents=True)
        _write(root, cfg, f"pn_{REPEAT}", _row(REPEAT), proven=pa)
        _write(root, cfg, f"pn_{REPEAT}_rep", _row(REPEAT), proven=other)
        fails, _ = J.gates(root, cfg, "abc")
        assert (fails == []) is ok, fails


def test_g2_takes_coverage_from_the_trace_so_an_agent_missing_from_it_fails_even_with_a_settlement_row(tmp_path):
    """A flag-off point has no starting states, and its settlement rows are filled for the whole fleet, so coverage
    must come from the point's own trace: an agent that never registered there is not covered."""
    root, cfg = tmp_path / "runs", tmp_path / "cfg"
    cfg.mkdir()
    _write(root, cfg, f"pn_{REPEAT}", {**_row(REPEAT), "initial": None}, registered=["H1"])
    _write(root, cfg, f"pn_{REPEAT}_rep", {**_row(REPEAT), "initial": None})
    fails, _ = J.gates(root, cfg, "abc")
    assert any(f.startswith(f"G2: pn_{REPEAT}:") and "H2" in f for f in fails), fails


def test_g2_does_not_count_a_refused_registration_as_covered(tmp_path):
    root, cfg = tmp_path / "runs", tmp_path / "cfg"
    cfg.mkdir()
    rej = json.dumps({"msg_type": "reject", "from": "exchange", "msg_id": "x:1", "payload": {"ref_msg_id": "H2:1"}})
    _write(root, cfg, f"pn_{REPEAT}", _row(REPEAT), trace=rej)
    _write(root, cfg, f"pn_{REPEAT}_rep", _row(REPEAT), trace=rej)
    fails, _ = J.gates(root, cfg, "abc")
    assert any(f.startswith("G2") and "H2" in f for f in fails), fails
