"""Re-check of M2a and M3 under today's defaults (bench/recheck_defaults.py; docs/plans/recheck_defaults_prereg.md):
the configs are the sources with only the declared changes, every M3 cell maps to its twin under the _rc1 names, run
ids stay within the exchange's 64-character limit, and the adapter and header checks fail closed."""
import json
from pathlib import Path

import pytest
import yaml

from bench import d61v2_cloud as V
from bench import d61v2_judge as J
from bench import recheck_defaults as R

SRC = "run_name: h2h_c_x_h100_m5\ndata_dir: ../data   # comment\nprice_mode: true\n"


def test_copy_text_changes_only_the_declared_lines():
    out = R.copy_text(SRC, "configs/nov01/x.yaml", "_rc1", append_span=True).split("\n")
    assert out[0].startswith("# Re-check of defaults (rc1, docs/plans/recheck_defaults_prereg.md): copy of "
                             "configs/nov01/x.yaml with run_name changed and nomination_span: horizon appended")
    assert out[1:] == ["run_name: h2h_c_x_h100_m5_rc1", "data_dir: ../data   # comment", "price_mode: true",
                       R.SPAN_LINE, ""]
    plain = R.copy_text(SRC, "configs/d61v2/x.yaml", "_rc1", append_span=False).split("\n")
    assert plain[1:] == ["run_name: h2h_c_x_h100_m5_rc1", "data_dir: ../data   # comment", "price_mode: true", ""]


@pytest.mark.parametrize("text, why", [
    (SRC + "silent_reference: false\n", "pins the old behaviour"),
    (SRC + "quiet_counts: false\n", "pins the old behaviour"),
    (SRC + "nomination_span: operating_day\n", "already sets nomination_span"),
    ("data_dir: ../data\n", "one run_name line"),
])
def test_copy_text_refuses(text, why):
    with pytest.raises(R.Refused, match=why):
        R.copy_text(text, "x.yaml", "_rc1", append_span=True)


def test_committed_configs_are_exactly_the_generated_copies():
    have = {p.name: p.read_bytes().replace(b"\r\n", b"\n") for p in R.OUT.glob("*.yaml")}
    want = {}
    for srcs, span in ((R.m2a_sources(), True), (R.m3_sources(), False)):
        for src in srcs:
            want[f"{src.stem}_rc1.yaml"] = R.copy_text(src.read_text(encoding="utf-8"),
                                                       src.relative_to(R.REPO).as_posix(), "_rc1", span).encode()
    assert len(want) == 83 and len(R.m2a_sources()) == 23
    assert have == want


def test_every_m3_cell_has_its_twin_and_run_ids_fit():
    items = V.select(R.OUT, glob="h2h_c_d61v2_*.yaml")
    names = {c["run_name"] for _, c in items}
    assert len(items) == 60
    pairs = V.judge_pairs(items)
    assert len(pairs) == 52 and all(t in names and t.endswith("_rc1") for _, t in pairs)
    assert sum(J.judged_cell(c) for _, c in items if "_twin_" not in c["run_name"]) == 40
    for p in R.OUT.glob("*.yaml"):
        n = yaml.safe_load(p.read_text(encoding="utf-8"))["run_name"]
        assert n == p.stem and len(f"{n}-exchange_h100_rinfo") <= 64


def _trace(tmp_path, name, commit, ex):
    d = tmp_path / name / "exchange_h100_rinfo"
    d.mkdir(parents=True)
    (d / "trace.jsonl").write_text(json.dumps({"git_commit": commit, "exchange": ex}) + "\n{}\n")
    return tmp_path / name


def test_run_defaults(tmp_path):
    on = {"silent_reference": True, "quiet_counts": True}
    assert R.run_defaults(_trace(tmp_path, "a", "abcdef1234", on), "abcdef1") == []
    assert R.run_defaults(_trace(tmp_path, "b", "abcdef1234-dirty", on), "abcdef1")
    assert R.run_defaults(_trace(tmp_path, "c", "0bcdef1234", on), "abcdef1")
    assert R.run_defaults(_trace(tmp_path, "d", "abcdef1234", {"silent_reference": True}), "abcdef1")
    assert R.run_defaults(tmp_path / "missing", "abcdef1")
    assert R.headers_cmd(tmp_path, "abcdef1", ["a"]) == 0
    assert R.headers_cmd(tmp_path, "abcdef1", ["a", "b"]) == 2


def test_mapped_feasibility_checks_the_source_config(tmp_path):
    f = tmp_path / "feas.json"
    f.write_text(json.dumps({"cells": {"h2h_c_jan12_h100_m5": {"config": "configs/nov01/h2h_c_jan12_h100_m5.yaml",
                                                                "run_name": "h2h_c_jan12_h100_m5", "feasible": True}}}))
    out = json.loads(R.mapped_feasibility(f, ["jan12"], "_rc1", tmp_path).read_text())["cells"]
    assert out == {"h2h_c_jan12_h100_m5_rc1": {"config": "configs/nov01/h2h_c_jan12_h100_m5.yaml",
                                               "run_name": "h2h_c_jan12_h100_m5_rc1", "feasible": True,
                                               "mapped_from": "h2h_c_jan12_h100_m5"}}
    f.write_text(json.dumps({"cells": {"h2h_c_jan12_h100_m5": {"config": "configs/h2h/other.yaml"}}}))
    with pytest.raises(R.Refused, match="not configs/nov01"):
        R.mapped_feasibility(f, ["jan12"], "_rc1", tmp_path)
    with pytest.raises(R.Refused, match="not in"):
        R.mapped_feasibility(f, ["jan06"], "_rc1", tmp_path)


def test_gate_restores_the_lookup_and_refuses_other_margins(monkeypatch):
    from bench import m2a_block as M
    from bench import nov01 as N
    orig = N.window_cell
    seen = []

    def boom(w, m):
        seen.append(N.window_cell(w, m))
        raise RuntimeError("stop")

    monkeypatch.setattr(M, "cell_block", boom)
    with pytest.raises(RuntimeError):
        R.gate(["jan12"], "_rc1", {"jan12": {"cell": 1}})
    assert seen == [("h2h_c_jan12_h100_m5_rc1", {"cell": 1})]
    assert N.window_cell is orig

    def other_margin(w, m):
        N.window_cell(w, 10.0)

    monkeypatch.setattr(M, "cell_block", other_margin)
    with pytest.raises(R.Refused, match="judges \\$5 only"):
        R.gate(["jan12"], "_rc1", {})
    assert N.window_cell is orig


def test_compute_cells_fails_closed_on_a_missing_run(tmp_path):
    feas = tmp_path / "f.json"
    feas.write_text("{}")
    with pytest.raises(R.Refused, match="no runs/h2h_c_jan12_h100_m5_zz_missing/summary.json"):
        R.compute_cells(["jan12"], "_zz_missing", R.OUT, feas, tmp_path)
