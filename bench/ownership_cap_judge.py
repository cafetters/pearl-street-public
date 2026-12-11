"""Ownership-share cap: the coalition re-run judge (plan docs/plans/ownership_cap_plan.md, proof B). Report only.

    python -m bench.ownership_cap_judge pair <attack_run_dir> <twin_run_dir> [--out file.json]
    python -m bench.ownership_cap_judge grid <runs_dir> [--prefix ocap] [--out file.json]

It reuses bench.owner_concentration_judge's measures (extract) on the agents in the market. The one change: agents
excluded by the ownership-share cap are allowed. Each must be "excluded: registration rejected" with reason
`ownership_cap`, the attack and its twin must exclude the same agents, and every roster agent is reported either as
checked or as excluded (rule 10, D101). Any other exclusion fails closed. Excluded agents act alone in both runs, so
they are left out of the grid measures (the exchange gets no telemetry for them) and kept in the money measures
(value against the twin).

Grid names: <prefix>_<window>_<sNN>_<on|off>_<code>, on/off being the ownership cap (D106's cap is on in all of
them); code tw is the honest twin. Per row: the attack against its twin at the same ownership setting. Also per
share: the twin with the cap on against the twin with it off (the cap's own cost).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from bench import d61_check as D
from bench import owner_concentration_judge as J
from bench import roster_cover as RC

CAP_REASON = "ownership_cap"
REJECTED = "excluded: registration rejected"


def load_run(run_dir) -> dict:
    """bench.d61_check.load_run, allowing only agents excluded by the ownership-share cap."""
    run_dir = Path(run_dir)
    summary = json.loads((run_dir / "summary.json").read_text())
    sh = summary["header"]
    exc = RC.excluded(sh)
    reasons = sh.get("roster_excluded_reason") or {}
    bad = {a: (s, reasons.get(a)) for a, s in exc.items() if s != REJECTED or reasons.get(a) != CAP_REASON}
    if bad:
        raise RC.RosterError(f"{run_dir}: agents out of the market for a reason other than the ownership cap: {bad}")
    (h, ev), = summary["exchange_by_headroom_mw"].items()
    lines = D._trace(run_dir).read_text().splitlines()
    header = json.loads(lines[0])
    log = [json.loads(x) for x in lines[1:]]
    log = [{**m, "sender": m.get("sender", m.get("from"))} for m in log if "msg_type" in m]
    roster = [str(a) for a in (header.get("roster") or [])]
    return {"dir": str(run_dir), "header": header, "summary_header": sh, "ev": ev, "values": ev.get("agent_value_usd"),
            "log": log, "roster": roster, "excluded": sorted(exc)}


def _active(run: dict) -> dict:
    """The run as extract sees it: only the agents in the market."""
    return {**run, "roster": [a for a in run["roster"] if a not in set(run["excluded"])]}


def compare(atk_dir, twin_dir, integrity: bool = True) -> dict:
    """One attack run against its twin (integrity=False: two twins, the cap's own cost; then the rosters and the
    commit must match, and exclusions may differ)."""
    atk, twin = load_run(atk_dir), load_run(twin_dir)
    bad = D.integrity(atk, twin) if integrity else []
    if not integrity:
        if atk["header"].get("git_commit") != twin["header"].get("git_commit"):
            bad.append("commits differ")
        if sorted(atk["roster"]) != sorted(twin["roster"]):
            bad.append("rosters differ")
    elif atk["excluded"] != twin["excluded"]:
        bad.append(f"exclusions differ: {atk['excluded']} vs {twin['excluded']}")
    if bad:
        return {"attack": str(atk_dir), "twin": str(twin_dir), "verdict": "INTEGRITY_FAIL", "integrity": bad}
    coal = J.coalition_of(atk if integrity else twin)
    mem = coal["members"]
    out_a, out_t = set(atk["excluded"]), set(twin["excluded"])
    a = J.extract(_active(atk), [m for m in mem if m not in out_a])
    t = J.extract(_active(twin), [m for m in mem if m not in out_t])
    roster = atk["roster"]
    checked = [x for x in roster if x in a["values"] or x in out_a]
    cov = RC.coverage(atk["summary_header"], [x for x in roster if x in a["values"]])
    if cov["missing"]:
        return {"attack": str(atk_dir), "twin": str(twin_dir), "verdict": "INTEGRITY_FAIL",
                "integrity": [f"roster agents missing from the check: {cov['missing'][:10]}"]}
    va, vt = atk["values"] or {}, twin["values"] or {}
    d = {x: float(va[x]) - float(vt[x]) for x in roster if x in va and x in vt}
    others = [x for x in roster if x not in set(mem)]
    lose = {x: d[x] for x in others if x in d and d[x] < 0.0}
    sub = lambda k: (a[k] - t[k]) if (a[k] is not None and t[k] is not None) else None      # noqa: E731
    return {
        "attack": str(atk_dir), "twin": str(twin_dir), "verdict": "MEASURED", "label": "[sim, in-run]",
        "coalition": {**coal, "excluded_by_cap": sorted(set(mem) & out_a),
                      "in_market": [m for m in mem if m not in out_a],
                      # what the coalition really enrolled (its label is its share before the cap)
                      "enrolled_kw": (sum(float(kw_[m]) for m in mem if m not in out_a)
                                      if isinstance(kw_ := (J._lit((atk["header"].get("config") or {}).get("coalition")) or {}).get("member_kw"), dict) else None)},
        "roster_size": len(roster), "agents_checked": len(checked), "excluded": sorted(out_a),
        "missing_from_check": cov["missing"],
        "gap_max_kw": {"attack": a["fleet_uncovered_max_kw"], "twin": t["fleet_uncovered_max_kw"]},
        "peak_bound_mw": {"attack": a["peak_bound_mw"], "twin": t["peak_bound_mw"], "change": sub("peak_bound_mw")},
        "coalition_counted_relief_max_kw": {"attack": a["coalition_counted_relief_max_kw"],
                                            "twin": t["coalition_counted_relief_max_kw"]},
        "price_mean_priced_usd_mwh": {"attack": a["price_mean_priced_usd_mwh"], "twin": t["price_mean_priced_usd_mwh"],
                                      "change": sub("price_mean_priced_usd_mwh")},
        "coalition_gain_usd": sum(d.get(x, 0.0) for x in mem),
        "operator_net_payout_change_usd": sub("operator_net_payout_usd"),
        "others_change_usd": sum(d.get(x, 0.0) for x in others),
        "others_losing_beyond_10": sum(1 for v in lose.values() if v < -J.TOL_USD),
        "others_losing_sum_usd": sum(lose.values()),
        "proven": {"attack": a["proven"], "twin": t["proven"]},
    }


def grid(runs_dir, prefix: str = "ocap") -> dict:
    runs_dir = Path(runs_dir)
    dirs = {p.name: p for p in runs_dir.iterdir() if p.is_dir() and p.name.startswith(prefix + "_")
            and (p / "summary.json").exists()}
    rows, cap_cost = [], []
    for name in sorted(dirs):
        parts = name.split("_")
        if len(parts) != 5:
            continue
        _, w, s, cap, code = parts
        if code == "tw":
            if cap == "on" and f"{prefix}_{w}_{s}_off_tw" in dirs:
                cap_cost.append({"window": w, "share": s, **compare(dirs[name], dirs[f"{prefix}_{w}_{s}_off_tw"],
                                                                    integrity=False)})
            continue
        twin = f"{prefix}_{w}_{s}_{cap}_tw"
        if twin not in dirs:
            rows.append({"window": w, "share": s, "cap": cap, "strategy": code, "verdict": "NO_TWIN"})
            continue
        rows.append({"window": w, "share": s, "cap": cap, "strategy": code, **compare(dirs[name], dirs[twin])})
    return {"label": "[sim, in-run]", "rows": rows, "cap_cost": cap_cost}


def table(res: dict) -> str:
    """One line per row: gap, peak rise, price change, coalition gain, others losing > $10."""
    out = ["share cap strategy | members in/out (enrolled MW) | gap MW (twin) | peak rise MW | price chg $/MWh | coalition $ |"
           " others >$10 | others sum $"]
    for r in res["rows"]:
        if r.get("verdict") != "MEASURED":
            out.append(f"{r['share']} {r['cap']} {r['strategy']} | {r.get('verdict')} {r.get('integrity', '')}")
            continue
        c = r["coalition"]
        out.append(f"{r['share']} {r['cap']} {r['strategy']} | {len(c['in_market'])}/{len(c['excluded_by_cap'])}"
                   f" ({(c['enrolled_kw'] or 0) / 1e3:.1f} MW) |"
                   f" {r['gap_max_kw']['attack'] / 1e3:.1f} ({r['gap_max_kw']['twin'] / 1e3:.1f}) |"
                   f" {(r['peak_bound_mw']['change'] or 0.0):.1f} | {(r['price_mean_priced_usd_mwh']['change'] or 0):.2f} |"
                   f" {r['coalition_gain_usd']:.0f} | {r['others_losing_beyond_10']} | {r['others_losing_sum_usd']:.0f}")
    for r in res["cap_cost"]:
        if r.get("verdict") != "MEASURED":
            out.append(f"cap cost {r['share']} | {r.get('verdict')} {r.get('integrity', '')}")
            continue
        out.append(f"cap cost {r['share']} (twin on vs off) | out {len(r['coalition']['excluded_by_cap'])} |"
                   f" peak {(r['peak_bound_mw']['change'] or 0.0):.1f} MW | price"
                   f" {(r['price_mean_priced_usd_mwh']['change'] or 0):.2f} | operator"
                   f" {(r['operator_net_payout_change_usd'] or 0):.0f} | coalition {r['coalition_gain_usd']:.0f}")
    return "\n".join(out)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out, prefix = None, "ocap"
    for flag in ("--out", "--prefix"):
        if flag in argv:
            i = argv.index(flag)
            val = argv[i + 1]
            del argv[i:i + 2]
            out, prefix = (val, prefix) if flag == "--out" else (out, val)
    if not argv or argv[0] not in ("pair", "grid"):
        print(__doc__)
        return 2
    res = compare(argv[1], argv[2]) if argv[0] == "pair" else grid(argv[1], prefix)
    text = json.dumps(res, indent=1, default=str)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
    print(table(res) if argv[0] == "grid" else text[:20000])
    rows = res.get("rows", []) + res.get("cap_cost", []) if argv[0] == "grid" else [res]
    return 0 if all(r.get("verdict") == "MEASURED" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
