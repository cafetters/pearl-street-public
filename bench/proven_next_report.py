"""Judge and tables for the next proven-capacity run (docs/plans/proven_next_prereg.md). Report only: the soundness
gates pass or fail; the behaviour is reported, never judged. [sim, synthetic]

    python -m bench.proven_next_report <runs root> --configs configs/proven_next [--commit <sha>]
        [--commit-for RUN=SHA ...]
    python -m bench.proven_next_report --saved-point <point folder>    # the gates' measures on one saved point

Gates (each fails closed):
  G1 every pre-registered config has its summary.json with its one point, at the pinned commit (header and trace);
     a run named in --commit-for (by a written amendment in the pre-registration) is checked against its own commit;
  G2 roster coverage (CLAUDE.md rule 10 with D101): for every point, every roster agent in its trace header is covered
     by the point's measures (registered, not refused, in the point's own trace; a settlement row; with proven capacity
     on, a starting state) or reported as excluded from roster_status (bench/roster_cover.py);
  G3 determinism: the repeated point (redteam.proven_next.REPEAT) gives the same row, the same proven.json and the same
     trace (the run_at_utc in the trace header and in proven.json's header aside) in both sandboxes.
Section A prints the pre-registered measures; nothing in it is a pass or a fail.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

import yaml

from bench import roster_cover

VOLATILE_HEADER = ("run_at_utc",)


def expected_runs(configs: Path) -> dict:
    out = {}
    for f in sorted(configs.glob("pn_*.yaml")):
        c = yaml.safe_load(f.read_text(encoding="utf-8"))
        if len(c["points"]) != 1:
            raise SystemExit(f"{f.name}: one point per config expected")
        out[c["run_name"]] = c
    if not out:
        raise SystemExit(f"no pn_*.yaml in {configs}")
    return out


def registered_in_trace(trace: Path) -> set:
    """Agents whose register message in the point's own trace was not refused (streamed; lines that are not JSON or
    not messages are skipped)."""
    sent, refused = {}, set()
    with open(trace, encoding="utf-8") as f:
        for line in f:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if not isinstance(m, dict) or m.get("event") == "dropped":
                continue
            if m.get("msg_type") == "register":
                sent[m.get("msg_id")] = m.get("sender") or m.get("from")
            elif m.get("msg_type") == "reject":
                refused.add((m.get("payload") or {}).get("ref_msg_id"))
    return {a for mid, a in sent.items() if mid not in refused and a is not None}


def covered_ids(row: dict, registered: set | None = None) -> set:
    """Agents the point's measures cover: registered in its own trace (not refused), with a settlement row, and with
    proven capacity on, a starting state. Settlement rows alone are filled for the whole fleet, so they prove nothing."""
    ids = set(row.get("settlement_usd") or {})
    if registered is not None:
        ids &= registered
    if row.get("initial") is not None:
        ids &= set(row["initial"])          # a proven-capacity point must also have every agent's starting state
    return ids


def coverage(row: dict, registered: set | None = None) -> dict:
    header = {"roster": row.get("roster"), "roster_status": row.get("roster_status") or None}
    return roster_cover.coverage(header, covered_ids(row, registered))


def _trace_digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, encoding="utf-8") as f:
        first = json.loads(f.readline())
        for k in VOLATILE_HEADER:
            first.pop(k, None)
        h.update(json.dumps(first, sort_keys=True).encode())
        for line in f:
            h.update(line.encode())
    return h.hexdigest()


def _proven_digest(path: Path) -> str:
    """proven.json carries the run header too: its run_at_utc is set aside (found on the first real saved pair)."""
    raw = path.read_bytes()
    try:
        d = json.loads(raw)
    except ValueError:
        return hashlib.sha256(raw).hexdigest()
    if isinstance(d, dict) and isinstance(d.get("header"), dict):
        for k in VOLATILE_HEADER:
            d["header"].pop(k, None)
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()


def point_dir(root: Path, run_name: str, point: str) -> Path:
    return root / run_name / point


def determinism(root: Path, a_run: str, b_run: str, point: str, rows: dict) -> list[str]:
    fails = []
    ra, rb = rows.get(a_run), rows.get(b_run)
    if ra is None or rb is None:
        return [f"G3: the repeated point is missing ({a_run}: {ra is not None}, {b_run}: {rb is not None})"]
    strip = lambda r: {k: v for k, v in r.items() if not k.startswith("_")}       # noqa: E731
    if json.dumps(strip(ra), sort_keys=True, default=str) != json.dumps(strip(rb), sort_keys=True, default=str):
        diff = sorted(k for k in set(ra) | set(rb) if ra.get(k) != rb.get(k) and not k.startswith("_"))
        fails.append(f"G3: rows differ in {diff}")
    for rel in ("proven.json", "trace.jsonl"):
        fa = sorted(point_dir(root, a_run, point).glob(f"exchange_*/{rel}"))
        fb = sorted(point_dir(root, b_run, point).glob(f"exchange_*/{rel}"))
        if len(fa) != 1 or len(fb) != 1:
            fails.append(f"G3: {rel} not found once in each run ({len(fa)}, {len(fb)})")
            continue
        d = _trace_digest if rel == "trace.jsonl" else _proven_digest
        if d(fa[0]) != d(fb[0]):
            fails.append(f"G3: {rel} differs between {a_run} and {b_run}")
    return fails


def gates(root: Path, configs: Path, commit: str | None, commit_for: dict | None = None) -> tuple[list[str], dict]:
    from redteam.proven_next import REPEAT, name_of
    exp = expected_runs(configs)
    fails, rows = [], {}
    commit_for = dict(commit_for or {})
    fails += [f"G1: --commit-for names {rn}, not a pre-registered run" for rn in sorted(set(commit_for) - set(exp))]
    for rn, c in exp.items():
        f = root / rn / "summary.json"
        if not f.is_file():
            fails.append(f"G1: {rn}: no summary.json")
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        hc = d["header"].get("git_commit") or ""
        if len(d["rows"]) != 1 or d["rows"][0]["name"] != name_of(c["points"][0]):
            fails.append(f"G1: {rn}: expected one row {name_of(c['points'][0])}")
            continue
        row = d["rows"][0]
        want = commit_for.get(rn, commit)
        if want and not (hc.startswith(want) and (row.get("git_commit") or "").startswith(want)):
            fails.append(f"G1: {rn}: commit {hc[:12]} / trace {str(row.get('git_commit'))[:12]}, not {want}")
        traces = sorted(point_dir(root, rn, row["name"]).glob("exchange_*/trace.jsonl"))
        if len(traces) != 1:
            fails.append(f"G1: {rn}: expected one exchange trace, found {len(traces)}")
            continue
        cov = coverage(row, registered_in_trace(traces[0]))
        if cov["missing"]:
            fails.append(f"G2: {rn}: roster agents not covered: {cov['missing']}")
        row["_coverage"] = cov
        rows[rn] = row
    fails += determinism(root, f"pn_{REPEAT}", f"pn_{REPEAT}_rep", REPEAT, rows)
    return fails, rows


# ---------------------------------------------------------------- section A: the pre-registered measures
def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _f(x, nd=0):
    if x is None:
        return "-"
    return f"{x:,.{nd}f}"


def tables(rows: dict) -> str:
    by = {r["name"]: r for r in rows.values()}
    out = ["## A. Pre-registered measures (report only)", ""]
    out += ["### A1. Trust speed and the zone limit (honest worlds)", "",
            "| point | newcomers' calls to full proven (median / max / not reached) | calls to rate 0.90 (median) | "
            "final rate (median) | max untested kW / limit there | zone-limit cut kWh (steps) | R cut kWh (steps) | "
            "peak uncovered kW | uncovered kWh | firm-when-called |", "|" + "---|" * 10]
    for name in sorted(by):
        r = by[name]
        if r["scenario"] == "sybil" or not r["point"]["proven"]:
            continue
        nh = (r.get("newcomers_honest") or {}).values()
        ctf = [x["calls_to_full"] for x in nh]
        out.append(f"| {name} | {_f(_med(ctf))} / {_f(max([c for c in ctf if c is not None], default=None))} / "
                   f"{sum(1 for c in ctf if c is None)} | {_f(_med([x['calls_to_rate_090'] for x in nh]))} | "
                   f"{_f(_med([x['final_rate'] for x in nh]), 3)} | {_f(r.get('max_untested_kw'))} / "
                   f"{_f(r.get('zone_limit_at_max_untested_kw'))} | {_f(r.get('zone_limit_cut_kwh'))} "
                   f"({r.get('zone_limit_binding_steps')}) | {_f(r.get('reserve_cut_kwh'))} ({r.get('reserve_binding_steps')}) | "
                   f"{_f(r.get('peak_uncovered_kw'))} | {_f(r.get('uncovered_kwh'))} | {_f(r.get('firm_when_called'), 3)} |")
    out += ["", "### A2. System peaks (metered system net load, MW)", "",
            "| point | peak | peak inside calls | rebound peak (24 h after calls) | acting alone peak | "
            "final prices: calls / steps at cap / at 0 |", "|" + "---|" * 6]
    for name in sorted(by):
        r = by[name]
        s, a, p = r["system"], r.get("acting_alone") or {}, r["prices"]
        out.append(f"| {name} | {_f(s['peak_mw'], 2)} | {_f(s['peak_in_calls_mw'], 2)} | {_f(s['rebound_peak_mw'], 2)} | "
                   f"{_f(a.get('peak_mw'), 2)} | {p['calls']} / {p['steps_at_cap']} / {p['steps_at_zero']} |")
    out += ["", "### A3. Missers (forgiveness)", ""]
    for name in sorted(by):
        r = by[name]
        for a, m in (r.get("missers") or {}).items():
            rec = ", ".join(f"{x['call_id']}: {x['rate_before']:.3f}->{x['rate_after']:.3f}, back in "
                            f"{x['calls_to_recover'] if x['calls_to_recover'] is not None else 'never'}" for x in m["misses"])
            out.append(f"- {name} {a}: {len(m['calls'])} calls; misses: {rec or 'none recorded'}")
    out += ["", "### A4. Sybil world (40 x 1 MW claims on 100 kW batteries)", "",
            "| point | peak uncovered kW | uncovered kWh | max untested kW / limit there | zone-limit cut kWh | "
            "R cut kWh | liars' settlement $ (sum) |", "|" + "---|" * 7]
    for name in sorted(by):
        r = by[name]
        if r["scenario"] != "sybil":
            continue
        liars = sum(v for a, v in r["settlement_usd"].items() if a.startswith("S"))
        out.append(f"| {name} | {_f(r.get('peak_uncovered_kw'))} | {_f(r.get('uncovered_kwh'))} | "
                   f"{_f(r.get('max_untested_kw'))} / {_f(r.get('zone_limit_at_max_untested_kw'))} | "
                   f"{_f(r.get('zone_limit_cut_kwh'))} | {_f(r.get('reserve_cut_kwh'))} | {_f(liars, 2)} |")
    for zl in ("nolim", "lim"):
        a, t = by.get(f"sybil_n5_{zl}"), by.get(f"sybil_n5_{zl}_twin")
        if a and t:
            gain = sum(a["settlement_usd"][x] - t["settlement_usd"][x] for x in a["settlement_usd"] if x.startswith("S"))
            out.append(f"- attacker gain against the honest twin ({zl}): ${gain:,.2f} (all 40 together)")
    return "\n".join(out)


def saved_point(folder: Path) -> dict:
    """The gates' measures on one saved point folder (a trace and proven.json under exchange_*/): roster coverage
    from the trace header and step measures from proven.json. Used to show the judge passes on a real saved trace."""
    from bench import firmness as F
    from redteam.proven_next import step_measures
    var = next(Path(folder).glob("exchange_*"))
    with open(var / "trace.jsonl", encoding="utf-8") as fh:
        header = json.loads(fh.readline())
    pr = json.loads((var / "proven.json").read_text(encoding="utf-8"))
    log = F.read_trace(var / "trace.jsonl")
    seen = {m["sender"] for m in log if m["msg_type"] == "register"} & set(pr.get("final") or {})
    cov = roster_cover.coverage({"roster": header.get("roster"), "roster_status": header.get("roster_status")}, seen)
    return {"git_commit": header.get("git_commit"), "roster": len(header.get("roster") or []), "coverage": cov,
            **step_measures(pr)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?")
    ap.add_argument("--configs", default="configs/proven_next")
    ap.add_argument("--commit", default=None)
    ap.add_argument("--commit-for", nargs="+", default=[], metavar="RUN=SHA",
                    help="runs at another commit by a written amendment (docs/plans/proven_next_prereg.md)")
    ap.add_argument("--saved-point", default=None)
    a = ap.parse_args()
    if a.saved_point:
        res = saved_point(Path(a.saved_point))
        print(json.dumps(res, indent=1, default=str))
        sys.exit(1 if res["coverage"]["missing"] else 0)
    if not a.root:
        ap.error("give the runs root or --saved-point")
    fails, rows = gates(Path(a.root), Path(a.configs), a.commit, dict(x.split("=", 1) for x in a.commit_for))
    print(f"# Proven-capacity next run: {len(rows)} points read\n")
    print("## Gates\n")
    print("\n".join(f"- FAIL {x}" for x in fails) if fails else "- G1, G2, G3: PASS")
    for rn, r in sorted(rows.items()):
        if r["_coverage"]["excluded"]:
            print(f"- {rn}: excluded (reported): {r['_coverage']['excluded']}")
    print()
    print(tables(rows))
    sys.exit(1 if fails else 0)
