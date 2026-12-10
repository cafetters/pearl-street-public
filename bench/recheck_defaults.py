"""
Re-check of two milestone passes under today's code defaults (report only; docs/plans/recheck_defaults_prereg.md).

M2a (D75 restated gate, $5, 23 windows) and M3 (D61 v2, 60 runs) were judged before D109 (`silent_reference` on by
default in price mode with rule 1p) and D110 (`quiet_counts` on by default). This tool writes the re-check configs,
shows how each one resolves under today's code, prints the launch arguments, and judges M2a. M3 is judged by the
Nov 11 path unchanged (`bench.d61v2_cloud --judge-only`), which already maps `_rc1` names to their twins.

    python -m bench.recheck_defaults configs  [--out configs/recheck_defaults]
    python -m bench.recheck_defaults resolve  [--configs configs/recheck_defaults]
    python -m bench.recheck_defaults launch   [--m2a-m0-root ../pearl-street] [--m3-m0-root ../pearl-street-v2run]
    python -m bench.recheck_defaults headers  --runs runs/cloud --commit <run commit> [--names <run> ...]
    python -m bench.recheck_defaults m2a      --feas ../pearl-street/runs/nov01/feas_m5.json --out <dir>
                                              [--suffix _rc1] [--configs configs/recheck_defaults]
                                              [--windows w ...] [--compare ../pearl-street/runs/nov03/item3/m2a_gate.json]

configs: byte copies (LF) of each source with one header comment line added and `run_name` given the suffix. The 23
  M2a copies also append `nomination_span: horizon` (the line configs/parity writes, D86): on Oct 31 the code default
  was `horizon`; today absent means `operating_day`, which D62 configs refuse (12 of the 23) and which would silently
  change the other 11. The 60 M3 copies change nothing else (they already write silent_reference: true and
  nomination_span: operating_day; quiet_counts is absent, so D110's default applies).
m2a: the D75 gate as bench.m2a_block --gate applies it at $5, with only the run-name lookup replaced. Per window the
  cell is computed as bench.nov01 cell did (bench.d56_resettle.load_cell + evaluate) from runs/<run>/, with the
  feasibility taken from the original file (keys renamed to the suffixed runs; each source entry must name the
  configs/nov01 file the copy came from: feasibility is an LP on the config's window and target, no exchange code).
  Then bench.m2a_block.cell_block, bench.nov01.horizon and bench.m2a_block.restated_gate run unchanged. Runs must sit
  at runs/<run_name>/ (move them there from runs/cloud/<run_name>/). Fails closed (exit 2) on a missing run or cell.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SUFFIX = "_rc1"
OUT = REPO / "configs" / "recheck_defaults"
PREREG = "docs/plans/recheck_defaults_prereg.md"
SPAN_LINE = "nomination_span: horizon        # item 2 (Nov 6): D86 flip, written in"   # configs/parity's exact line
M2A_SRC = REPO / "configs" / "nov01"
M3_SRC = REPO / "configs" / "d61v2"
MARGIN = 5.0


class Refused(Exception):
    pass


def m2a_windows() -> list[str]:
    from bench import nov01 as N
    return list(N.D58_WINDOWS) + list(N.OVN_WINDOWS)


def m2a_sources() -> list[Path]:
    from bench import nov01 as N
    return [M2A_SRC / f"{N.run_name(w, MARGIN)}.yaml" for w in m2a_windows()]


def m3_sources() -> list[Path]:
    """The 60 D61 v2 main runs: every generated v2 config except the m0_ (M0) files, the sep05 smoke configs and the
    conditional max-rule reruns (`_max`), as bench.d61v2_cloud selected them on Nov 11."""
    out = [p for p in sorted(M3_SRC.glob("h2h_c_d61v2_*.yaml")) if not p.stem.endswith("_max")]
    if len(out) != 60:
        raise Refused(f"expected 60 D61 v2 main configs in {M3_SRC}, found {len(out)}")
    return out


def copy_text(src_text: str, src_rel: str, suffix: str, append_span: bool) -> str:
    """The re-check copy of one config: a header comment line, run_name + suffix (exactly one top-level run_name line),
    every other line unchanged, and for M2a the D86 span line appended. Refuses a source that already sets
    nomination_span when appending, or one that sets silent_reference / quiet_counts false (old behaviour pinned)."""
    lines = src_text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    raw = yaml.safe_load(src_text)
    for key in ("silent_reference", "quiet_counts"):
        if key in raw and not raw[key]:
            raise Refused(f"{src_rel}: sets {key}: {raw[key]} (pins the old behaviour; owner decides)")
    hits = [i for i, x in enumerate(lines) if x.startswith("run_name:")]
    if len(hits) != 1:
        raise Refused(f"{src_rel}: expected one run_name line, found {len(hits)}")
    name = str(raw["run_name"])
    i = hits[0]
    if f"run_name: {name}" not in lines[i]:
        raise Refused(f"{src_rel}: run_name line {lines[i]!r} doesn't read as {name!r}")
    lines[i] = lines[i].replace(f"run_name: {name}", f"run_name: {name}{suffix}", 1)
    what = "run_name changed"
    if append_span:
        if "nomination_span" in raw:
            raise Refused(f"{src_rel}: already sets nomination_span")
        lines.append(SPAN_LINE)
        what += " and nomination_span: horizon appended (D86: the code default on Oct 31)"
    head = f"# Re-check of defaults ({suffix.strip('_')}, {PREREG}): copy of {src_rel} with {what}"
    return "\n".join([head, *lines]) + "\n"


def configs_cmd(out: Path, suffix: str = SUFFIX) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for srcs, span in ((m2a_sources(), True), (m3_sources(), False)):
        for src in srcs:
            rel = src.relative_to(REPO).as_posix()
            text = copy_text(src.read_text(encoding="utf-8"), rel, suffix, span)
            dst = out / f"{src.stem}{suffix}.yaml"
            dst.write_bytes(text.encode("utf-8"))
            written.append(dst)
    print(f"{len(written)} configs written to {out}")
    return written


def resolved(cfg_path: Path) -> dict:
    """How sim.run_m1 resolves one config's settings before a run (raises where the run would refuse)."""
    from sim.data import load_config
    from sim.metering_cap import with_m5_defaults, with_mode_defaults
    from sim.run_m1 import m2a_flags, nomination_span
    cfg = with_m5_defaults(load_config(cfg_path))
    span = nomination_span(cfg)
    cfg = with_mode_defaults(cfg, m2a_flags(cfg))
    return {"run_name": cfg["run_name"], "nomination_span": span, "silent_reference": bool(cfg.get("silent_reference")),
            "quiet_counts": bool(cfg.get("quiet_counts")), "d62_guarantee": bool(cfg.get("d62_guarantee", False)),
            "register_power_check": cfg.get("register_power_check"),
            "reference_power_cap": cfg.get("reference_power_cap"), "price_mode": bool(cfg.get("price_mode")),
            "settlement_reference": cfg.get("settlement_reference"),
            "margin": cfg.get("peak_response_margin_usd_mwh")}


def resolve_cmd(configs: Path) -> int:
    paths = sorted(configs.glob("*.yaml"))
    bad = []
    for p in paths:
        try:
            r = resolved(p)
        except ValueError as e:
            bad.append(p.name)
            print(f"{p.name}: REFUSED by sim.run_m1: {e}")
            continue
        flag = "" if (r["silent_reference"] and r["quiet_counts"]) else "   <-- default not applied"
        if flag:
            bad.append(p.name)
        print(f"{r['run_name']}: span={r['nomination_span']} silent_reference={r['silent_reference']} "
              f"quiet_counts={r['quiet_counts']} d62={r['d62_guarantee']} m={r['margin']}{flag}")
    print(f"{len(paths)} configs, {len(bad)} refused or without the defaults")
    return 2 if bad or not paths else 0


def launch_args(configs: Path, m2a_m0_root: str, m3_m0_root: str) -> list[str]:
    """--run <config> <M0 folder> pairs for bench.cloud_queue, M2a windows first (Nov 1 order), then M3 in the order
    bench.d61v2_cloud used (window by window: $5 twin and cells, then the m = 0 twins and cells). Paths relative to
    the repo root; M0 folders from each config's m0_dir (default runs/m0, as sim.run_m1) under the given checkouts."""
    from bench import d61v2_cloud as V
    out = []
    for src in m2a_sources():
        p = configs / f"{src.stem}{SUFFIX}.yaml"
        cfg = yaml.safe_load(p.read_text(encoding="utf-8"))
        out += ["--run", p.relative_to(REPO).as_posix(), f"{m2a_m0_root}/{cfg.get('m0_dir', 'runs/m0')}"]
    items = V.select(configs, glob="h2h_c_d61v2_*.yaml")
    for p, cfg in items:
        out += ["--run", Path(p).resolve().relative_to(REPO).as_posix(), f"{m3_m0_root}/{cfg['m0_dir']}"]
    return out


def run_defaults(run_dir: Path, commit: str) -> list[str]:
    """Problems with one run folder's exchange trace header: not at `commit` (or -dirty), or the exchange's own
    settings block without silent_reference and quiet_counts both true (the defaults this re-check is about)."""
    paths = sorted(Path(run_dir).glob("exchange_*/trace.jsonl"))
    if len(paths) != 1:
        return [f"expected one exchange trace, found {len(paths)}"]
    with open(paths[0], encoding="utf-8") as f:
        h = json.loads(f.readline())
    bad = []
    c = str(h.get("git_commit") or "")
    if c.endswith("-dirty") or not commit or not c.startswith(commit) or len(commit) < 7:
        bad.append(f"git_commit {c!r} is not {commit!r}")
    ex = h.get("exchange") or {}
    for key in ("silent_reference", "quiet_counts"):
        if ex.get(key) is not True:
            bad.append(f"exchange {key} is {ex.get(key)!r}, not true")
    return bad


def headers_cmd(runs: Path, commit: str, names: list[str]) -> int:
    bad = 0
    for n in names:
        probs = run_defaults(runs / n, commit) if (runs / n).is_dir() else ["no run folder"]
        bad += bool(probs)
        print(f"{n}: {'ok' if not probs else '; '.join(probs)}")
    print(f"{len(names)} runs, {bad} with problems")
    return 2 if bad or not names else 0


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def mapped_feasibility(feas: Path, windows: list[str], suffix: str, out: Path) -> Path:
    """The original feasibility file's entries for these windows, keyed by the suffixed run names."""
    from bench import nov01 as N
    from bench.runinfo import run_header
    cells = json.loads(feas.read_text())["cells"]
    mapped = {}
    for w in windows:
        src = N.run_name(w, MARGIN)
        if src not in cells:
            raise Refused(f"{src}: not in {feas}")
        e = cells[src]
        if Path(e.get("config", "")).as_posix() != f"configs/nov01/{src}.yaml":
            raise Refused(f"{src}: feasibility entry is for {e.get('config')!r}, not configs/nov01/{src}.yaml")
        mapped[src + suffix] = {**e, "run_name": src + suffix, "mapped_from": src}
    f = out / "feasibility_mapped.json"
    f.write_text(json.dumps({"header": run_header("bench/recheck_defaults.py", {"feas": str(feas), "suffix": suffix}),
                             "source": str(feas), "source_sha256_lf": _sha(feas), "cells": mapped}, indent=1))
    return f


def compute_cells(windows: list[str], suffix: str, configs: Path, feas_file: Path, out: Path) -> dict[str, dict]:
    """bench.nov01 cell for each suffixed run (d56_resettle unchanged), written to out/cells/; window -> cell."""
    from bench import d56_resettle as D
    from bench import nov01 as N
    from bench.runinfo import run_header
    cdir = out / "cells"
    cdir.mkdir(parents=True, exist_ok=True)
    files = D.FEASIBILITY_FILES
    res_by_w = {}
    try:
        D.FEASIBILITY_FILES = [feas_file]
        for w in windows:
            run = N.run_name(w, MARGIN) + suffix
            if not (REPO / "runs" / run / "summary.json").exists():
                raise Refused(f"{run}: no runs/{run}/summary.json (move it from runs/cloud/{run})")
            head = {**run_header("bench/recheck_defaults.py", {"run": run}), "tool_sha256_16": D.tool_sha()}
            meta, arr = D.load_cell(run, cfg_path=configs / f"{run}.yaml")
            res = D.evaluate(meta, arr)
            head["roster"] = res["roster"]
            (cdir / f"{run}.json").write_text(json.dumps({"header": head, **res}, indent=1, default=float))
            (res_by_w[w],) = D.load_results([run], cdir)
    finally:
        D.FEASIBILITY_FILES = files
    return res_by_w


def gate(windows: list[str], suffix: str, cells: dict[str, dict]) -> tuple[dict, list[dict], dict]:
    """bench.m2a_block's $5 gate on the suffixed runs: cell_block, nov01.horizon and restated_gate unchanged; only
    nov01.window_cell (the run-name lookup) is replaced for the call."""
    from bench import m2a_block as M
    from bench import nov01 as N
    orig = N.window_cell

    def window_cell(w, m):
        if m != MARGIN:
            raise Refused(f"the re-check judges ${MARGIN:g} only, not {m}")
        return N.run_name(w, m) + suffix, cells.get(w)

    try:
        N.window_cell = window_cell
        rows = [M.cell_block(w, MARGIN) for w in windows]
        hz = N.horizon(MARGIN)
    finally:
        N.window_cell = orig
    h = hz["horizon"]
    g = M.restated_gate(rows, bool(h and h["pass"]))
    g["original_pass"] = sum(r["pass"] for r in rows)
    return g, rows, hz


ROW_FIELDS = ("feasible", "settlement_harmed_1p", "settlement_harm_1p_usd", "harmed_1p", "harm_1p_usd",
              "peak_vs_selfish_mw", "peak_below_selfish", "steps_over_beyond_band", "d51_band_rule",
              "roster_complete", "d57_peak_before_first_gate", "pass")
GATE_FIELDS = ("pass", "fails", "windows", "judged_for_iii", "excluded_infeasible", "excluded_d57", "original_pass")


def compare(g: dict, rows: list[dict], ref_path: Path) -> dict:
    """Differences from the Nov 3 gate output (bench.m2a_block --gate, margin $5): gate fields and per-window rows."""
    ref = json.loads(ref_path.read_text())
    (rg,) = [x for x in ref["gates"] if x["margin"] == MARGIN]
    rr = {r["window"]: r for r in ref["rows"] if r["margin"] == MARGIN}
    gd = {k: {"nov03": rg.get(k), "now": g.get(k)} for k in GATE_FIELDS if rg.get(k) != g.get(k)}
    rd = {}
    for r in rows:
        o = rr.get(r["window"])
        if o is None:
            rd[r["window"]] = "not in the Nov 3 output"
            continue
        d = {k: {"nov03": o.get(k), "now": r.get(k)} for k in ROW_FIELDS if o.get(k) != r.get(k)}
        if d:
            rd[r["window"]] = d
    return {"reference": str(ref_path), "reference_sha256_lf": _sha(ref_path), "gate_differences": gd,
            "row_differences": rd, "identical": not gd and not rd}


def m2a_cmd(a) -> int:
    from bench.runinfo import run_header
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    windows = a.windows or m2a_windows()
    configs = Path(a.configs)
    try:
        feas = mapped_feasibility(Path(a.feas), windows, a.suffix, out)
        cells = compute_cells(windows, a.suffix, configs, feas, out)
        g, rows, hz = gate(windows, a.suffix, cells)
    except Refused as e:
        print(f"REFUSED: {e}")
        return 2
    res = {"header": run_header("bench/recheck_defaults.py", {"suffix": a.suffix, "configs": str(configs),
                                                              "windows": ",".join(windows)}),
           "all_23_windows": windows == m2a_windows(), "gate": g, "rows": rows,
           "horizon": {k: v for k, v in hz.items() if k != "windows"}}
    if a.compare:
        res["compare_nov03"] = compare(g, rows, Path(a.compare))
    (out / "m2a_gate.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(g))
    if a.compare:
        c = res["compare_nov03"]
        print("identical to Nov 3:", c["identical"], json.dumps(c["gate_differences"]),
              f"{len(c['row_differences'])} windows differ")
    verdict = "PASS" if g["pass"] and res["all_23_windows"] else ("FAIL" if res["all_23_windows"] else "SUBSET")
    print(f"M2a D75 gate at ${MARGIN:g}: {verdict}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("configs")
    c.add_argument("--out", default=str(OUT))
    r = sub.add_parser("resolve")
    r.add_argument("--configs", default=str(OUT))
    la = sub.add_parser("launch")
    la.add_argument("--configs", default=str(OUT))
    la.add_argument("--m2a-m0-root", default="../pearl-street")
    la.add_argument("--m3-m0-root", default="../pearl-street-v2run")
    hd = sub.add_parser("headers")
    hd.add_argument("--runs", required=True)
    hd.add_argument("--commit", required=True)
    hd.add_argument("--configs", default=str(OUT))
    hd.add_argument("--names", nargs="*")
    m = sub.add_parser("m2a")
    m.add_argument("--feas", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--suffix", default=SUFFIX)
    m.add_argument("--configs", default=str(OUT))
    m.add_argument("--windows", nargs="*")
    m.add_argument("--compare")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "configs":
            configs_cmd(Path(a.out))
            return 0
        if a.cmd == "resolve":
            return resolve_cmd(Path(a.configs))
        if a.cmd == "launch":
            print(" ".join(launch_args(Path(a.configs).resolve(), a.m2a_m0_root, a.m3_m0_root)))
            return 0
        if a.cmd == "headers":
            names = a.names or [p.stem for p in sorted(Path(a.configs).glob("*.yaml"))]
            return headers_cmd(Path(a.runs), a.commit, names)
    except Refused as e:
        print(f"REFUSED: {e}")
        return 2
    return m2a_cmd(a)


if __name__ == "__main__":
    sys.exit(main())
