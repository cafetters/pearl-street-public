"""Fleet scaling report (owner, Dec 10; docs/plans/fleet_scale_prereg.md): one row per arm C run, read from its saved
files only (no simulation). Report only; no pass/fail on the mechanism.

For each run folder: summary.json (header with the roster and roster_status, the exchange run per headroom, the price
loop's per-gate record, settled prices, peaks, net harm) and, for a cloud run, cloud/metrics.json (wall time and peak
memory) and netload.csv (each local day's peak).

Roster (CLAUDE.md, D101): the roster comes from the run header. Every roster agent must appear in net harm's per-agent
check or be reported there as excluded; a run with a missing agent is marked FAIL_roster, and so is a run whose header
has no roster.

Columns: agents, k, effective headroom; wall time, peak memory, the exchange run's time, seconds per round and per
agent-round; per gate: rounds, whether it met the stop rule, whether it ran to the round cap, steps at the price cap,
final max excess (MW, and as a share of k MW) and dual residual; settled prices; selfish and exchange peaks (window
and per local day), peak vs selfish, share of the selfish-to-ceiling gap when the run has its own fleet size's
ceiling; agents harmed and total net harm; the operator's net payout.

Run:  python -m bench.fleet_scale_report <run dir> [<run dir> ...] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from bench import roster_cover as RC


def _roster(summary: dict) -> dict:
    """{"status": ok | FAIL_roster, "excluded": {...}, "missing": [...]}, from the header and net harm's per-agent check."""
    h = summary.get("header") or {}
    exch = summary.get("exchange_by_headroom_mw") or {}
    try:
        if not exch:
            raise RC.RosterError("no exchange run in the summary")
        out = {"excluded": {}, "missing": []}
        for hk, ev in exch.items():
            cov = RC.coverage(h, (ev.get("net_harm") or {}).get("by_agent_usd", {}).keys())
            out["excluded"].update(cov["excluded"])
            out["missing"] += [f"{a} (headroom {hk})" for a in cov["missing"]]
        out["roster_size"] = len(h.get("roster") or [])
        out["status"] = "FAIL_roster" if out["missing"] else "ok"
        return out
    except RC.RosterError as e:
        return {"status": "FAIL_roster", "error": str(e), "excluded": {}, "missing": []}


def _day_peaks(run: Path, col: str) -> dict:
    f = run / "netload.csv"
    if not f.is_file():
        return {}
    d = pd.read_csv(f)
    if col not in d:
        return {}
    d["day"] = d.t_central.str[:10]
    return {day: round(float(v) / 1e3, 1) for day, v in d.groupby("day")[col].max().items()}


def row(run: Path) -> dict:
    run = Path(run)
    s = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    met = run / "cloud" / "metrics.json"
    metrics = json.loads(met.read_text(encoding="utf-8")) if met.is_file() else {}
    fs = s.get("fleet_scale") or {}
    k = int(fs.get("k", 1))
    n = int(s.get("agents") or 0)
    out = {"run": run.name, "agents": n, "k": k, "fleet_scale": bool(fs), "roster": _roster(s),
           "git_commit": (s.get("header") or {}).get("git_commit"),
           "wall_s": metrics.get("elapsed_s"), "max_rss_mb": metrics.get("max_rss_mb"), "exit": metrics.get("exit"),
           "m0_note": fs.get("m0_note"), "m0": s.get("m0"),
           "selfish_peak_mw": (s.get("selfish") or {}).get("peak_mw"),
           "selfish_runtime_s": (s.get("selfish") or {}).get("runtime_s"),
           "selfish_day_peaks_mw": _day_peaks(run, "selfish_kw"), "by_headroom": {}}
    for hk, ev in (s.get("exchange_by_headroom_mw") or {}).items():
        pm = ev.get("price_mode") or {}
        cap = pm.get("rounds_per_gate_cap")
        rs = pm.get("round_secs") or {}
        n_rounds = sum(int(g.get("rounds", 0)) for g in pm.get("gates", []))
        gates = [{"call_id": g.get("call_id"), "binding": g.get("binding"), "t_utc": g.get("t_utc"),
                  "rounds": g.get("rounds"), "met_stop_rule": g.get("converged"),
                  "ran_to_round_cap": cap is not None and g.get("rounds") == cap and not g.get("converged"),
                  "steps_at_price_cap": g.get("rounds_at_cap"),
                  "final_max_excess_mw": g.get("final_max_excess_mw"),
                  "final_max_excess_per_k_mw": (g["final_max_excess_mw"] / k
                                                if g.get("final_max_excess_mw") is not None else None),
                  "final_dual_res_usd_mwh": g.get("final_dual_res_usd_mwh"),
                  "max_pi_usd_mwh": g.get("max_pi_usd_mwh"), "rho_end": g.get("rho_end")}
                 for g in pm.get("gates", [])]
        nh = ev.get("net_harm") or {}
        variant = next((c[:-3] for c in pd.read_csv(run / "netload.csv", nrows=0).columns
                        if c.startswith("exchange_") and c.endswith("_kw")), None) if (run / "netload.csv").is_file() else None
        out["by_headroom"][hk] = {
            "exchange_runtime_s": ev.get("runtime_s"), "rounds_total": n_rounds, "rounds_per_gate_cap": cap,
            "round_secs_mean": rs.get("mean"), "round_secs_total": rs.get("total"),
            "secs_per_agent_round": (rs["mean"] / n if rs.get("mean") and n else None),
            "gates": gates,
            "gates_met_stop_rule": sum(1 for g in gates if g["met_stop_rule"]),
            "gates_ran_to_round_cap": sum(1 for g in gates if g["ran_to_round_cap"]),
            "settled": pm.get("settled"), "max_peak_price_usd_mwh": pm.get("max_peak_price_usd_mwh"),
            "operator_net_payout_usd": pm.get("operator_net_payout_usd"),
            "peak_mw": ev.get("peak_mw"), "peak_central": ev.get("peak_central"),
            "peak_vs_selfish_mw": ev.get("peak_vs_selfish_mw"),
            "share_of_selfish_to_ceiling_gap": ev.get("share_of_selfish_to_ceiling_gap"),
            "day_peaks_mw": _day_peaks(run, f"{variant}_kw") if variant else {},
            "agents_harmed": nh.get("agents_harmed"), "total_net_harm_usd": nh.get("total_net_harm_usd"),
            "agents_worse_off_than_selfish": ev.get("agents_worse_off_than_selfish")}
    return out


def table(rows: list[dict]) -> str:
    head = ("| run | agents | wall min | peak MB | s/round | s/agent-round | gate rounds (cap?) | final max excess MW "
            "| settled $/MWh max/mean | peak vs selfish MW | gap share | harmed | net harm $ | roster |")
    lines = [head, "|" + "---|" * 14]
    for r in rows:
        for hk, b in r["by_headroom"].items():
            g = "; ".join(f"{x['rounds']}{' cap' if x['ran_to_round_cap'] else ''}" for x in b["gates"])
            ex = "; ".join(f"{x['final_max_excess_mw']:.2f}" for x in b["gates"] if x["final_max_excess_mw"] is not None)
            st = b["settled"] or {}
            gs = b["share_of_selfish_to_ceiling_gap"]
            f = lambda v, p=1: "" if v is None else f"{v:,.{p}f}"      # noqa: E731
            lines.append(f"| {r['run']} | {r['agents']} | {f(r['wall_s'] and r['wall_s'] / 60)} | {f(r['max_rss_mb'], 0)} "
                         f"| {f(b['round_secs_mean'])} | {f(b['secs_per_agent_round'], 3)} | {g} | {ex} "
                         f"| {f(st.get('max_usd_mwh'))}/{f(st.get('mean_usd_mwh'))} | {f(b['peak_vs_selfish_mw'])} "
                         f"| {'' if gs is None else f'{gs:.1%}'} | {b['agents_harmed']} | {f(b['total_net_harm_usd'], 0)} "
                         f"| {r['roster']['status']} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    rows = [row(Path(p)) for p in a.runs]
    print(table(rows))
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    bad = [r["run"] for r in rows if r["roster"]["status"] != "ok"]
    if bad:
        print(f"FAIL_roster: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
