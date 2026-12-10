"""Skipped charging: the owner's rule ("as_discharge") against today's rule at the same point, from saved runs of the
next proven-capacity run (docs/plans/proven_next_prereg.md, amendment 1). Report only [sim, synthetic].

    python -m bench.proven_sc_compare <runs root>

Per-agent counted relief is not in proven.json (it keeps fleet sums per step), so it is rebuilt from the point's
trace with the exchange's own rules (exchange/proven.py): replaying the trace in order, at each binding call's
aggregate every agent's counted relief per step is rate x min(latest nomination - 1p reference, ceiling), firm the
same at the firm ceiling (0 on probation), then the zone limit and R exactly as exchange/core.py (B is off in every
point). The proven state at that moment comes from proven.json's starting state and its events. The rebuild is
checked against the fleet sums the exchange logged (`check` per point: largest gap in counted kW over the steps
judged in that call)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from exchange import proven as P

PAIRS = ("one_big_n5_nolim", "one_big_n5_lim", "many_big_n5_nolim", "many_big_n5_lim", "sybil_n5_nolim")
STEP_H = 0.25


def _steps(window: dict) -> list[str]:
    import pandas as pd
    a = pd.Timestamp(window["start_utc"])
    b = pd.Timestamp(window["end_utc"])
    n = int((b - a) / pd.Timedelta(minutes=15))
    return [(a + pd.Timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(n)]


def rebuild(point_dir: Path) -> dict:
    var = next(Path(point_dir).glob("exchange_*"))
    pr = json.loads((var / "proven.json").read_text(encoding="utf-8"))
    cfg = P.Config.from_dict(pr["config"])
    init = pr["initial"]
    state = {a: {"proven_kw": v["proven_kw"], "rate": v["rate"], "new": v["new"]} for a, v in init.items()}
    events = sorted(pr["events"], key=lambda e: e["record_t_utc"])
    entity = {a: v.get("legal_entity") for a, v in init.items()}
    asset_of: dict = {}
    latest: dict = {}                 # agent -> t -> kW (latest accepted nomination)
    pending: dict = {}                # msg_id -> (agent, {t: kW}) until not refused
    ref: dict = {}                    # call -> asset -> t -> kW
    idle: dict = {}
    calls: dict = {}                  # binding call_id -> window steps
    per_step: dict = {}               # t -> agent -> (c, f) at the binding aggregate of the call that set t
    step_call: dict = {}
    ei = 0
    with open(var / "trace.jsonl", encoding="utf-8") as fh:
        for line in fh:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if not isinstance(m, dict) or "msg_type" not in m:
                continue
            now = m.get("t_utc", "")
            while ei < len(events) and events[ei]["record_t_utc"] <= now:
                e = events[ei]
                state[e["agent_id"]] = {"proven_kw": e["proven_kw_after"], "rate": e["rate_after"],
                                        "new": e["new_after"]}
                ei += 1
            mt, p, frm = m["msg_type"], m.get("payload") or {}, m.get("from")
            if mt == "register":
                asset_of[frm] = [x["asset_id"] for x in p.get("assets", [])]
            elif mt == "call_nominations" and frm == "GRID_OP" and p.get("binding"):
                calls[m["msg_id"]] = _steps(p["window"])
            elif mt == "nominate":
                pending[m["msg_id"]] = (frm, p["call_id"], p["kw"])
            elif mt == "reject":
                pending.pop(p.get("ref_msg_id"), None)
            elif mt in ("selfish_reference", "idle_reference"):
                d = ref if mt == "selfish_reference" else idle
                d.setdefault(p["call_id"], {})[p["asset_id"]] = dict(zip(_steps(p["window"]), p["net_kw"]))
            elif mt == "nomination_aggregate" and p.get("binding"):
                # settle pending nominations (a refusal follows its nomination at once in the trace)
                for a, cid, kw in pending.values():
                    st = calls.get(cid)
                    if st is not None and len(st) == len(kw):
                        latest.setdefault(a, {}).update({t: float(v) for t, v in zip(st, kw) if v is not None})
                pending.clear()
                cid = p["call_id"]
                for t in calls.get(cid, []):
                    rows = {}
                    for a, s in state.items():
                        v = latest.get(a, {}).get(t)
                        r = _sum(ref.get(cid, {}), asset_of.get(a, []), t)
                        i = _sum(idle.get(cid, {}), asset_of.get(a, []), t)
                        if v is None:
                            v = r
                        if v is None or r is None or i is None:
                            continue
                        stt = P.State(proven_kw=s["proven_kw"], alpha=1.0, beta=1.0, new=s["new"], clean_calls=0)
                        mx, mf = P.ceilings(r, i, stt, cfg)
                        relief = v - r
                        c = relief if relief <= 0 else s["rate"] * min(relief, mx)
                        f = 0.0 if (relief <= 0 or s["new"]) else s["rate"] * min(relief, mf)
                        rows[a] = [c, f]
                    _caps(rows, entity, cfg)
                    per_step[t] = rows
                    step_call[t] = cid
    return {"per_step": per_step, "step_call": step_call, "pr": pr}


def _sum(d: dict, assets: list, t: str):
    tot = 0.0
    for x in assets:
        v = d.get(x, {}).get(t)
        if v is None:
            return None
        tot += v
    return tot if assets else None


def _caps(rows: dict, entity: dict, cfg: P.Config) -> None:
    """The zone limit and R as exchange/core.py _counted_values (B is off)."""
    unt = {a: max(0.0, c - f) for a, (c, f) in rows.items() if c > 0}
    if cfg.zone_limit_pct is not None:
        trusted = sum(max(0.0, f) for c, f in rows.values() if c > 0)
        k = P.zone_limit_scale(unt, trusted, cfg.zone_limit_pct, cfg.zone_limit_kw)
        if k < 1.0:
            for a in unt:
                rows[a][0] = rows[a][1] + k * unt[a]
    pos = {a: c for a, (c, f) in rows.items() if c > 0}
    caps = P.contingency_scale(pos, {a: entity.get(a) for a in pos}, cfg.reserve_kw)
    for a, k in caps.items():
        if k < 1.0:
            rows[a][0] *= k
            rows[a][1] *= k


def measures(point_dir: Path, row: dict) -> dict:
    rb = rebuild(point_dir)
    steps = rb["pr"]["steps"]
    big = lambda a: a[0] in "BS"            # noqa: E731  the newcomers (big batteries, or sybils)
    gap, newc, exist, n = 0.0, [], [], 0
    for t, s in steps.items():
        rows = rb["per_step"].get(t)
        if rows is None or rb["step_call"].get(t) != s["call_id"]:
            continue
        n += 1
        tot = sum(max(0.0, c) for c, _ in rows.values())
        gap = max(gap, abs(tot - s["counted_kw"]))
        newc.append(sum(max(0.0, c) for a, (c, _) in rows.items() if big(a)))
        exist.append(sum(max(0.0, c) for a, (c, _) in rows.items() if a.startswith("H")))
    settle = row["settlement_usd"]
    return {"check_steps": n, "check_max_gap_kw": gap,
            "newcomers_counted_max_kw": max(newc, default=0.0), "newcomers_counted_kwh": sum(newc) * STEP_H,
            "existing_counted_max_kw": max(exist, default=0.0), "existing_counted_kwh": sum(exist) * STEP_H,
            "fleet_counted_kwh": sum(s["counted_kw"] for s in steps.values()) * STEP_H,
            "peak_in_calls_mw": row["system"]["peak_in_calls_mw"], "peak_mw": row["system"]["peak_mw"],
            "rebound_peak_mw": row["system"]["rebound_peak_mw"],
            "peak_uncovered_kw": row.get("peak_uncovered_kw"), "uncovered_kwh": row.get("uncovered_kwh"),
            "zone_limit_cut_kwh": row.get("zone_limit_cut_kwh"), "reserve_cut_kwh": row.get("reserve_cut_kwh"),
            "steps_at_cap": row["prices"]["steps_at_cap"],
            "newcomers_usd": sum(v for a, v in settle.items() if big(a)),
            "existing_usd": sum(v for a, v in settle.items() if a.startswith("H")),
            "newcomers_final_proven_kw": {a: v["proven_kw"] for a, v in (row.get("final") or {}).items() if big(a)}}


def main(root: Path) -> int:
    out = {}
    for base in PAIRS:
        for name in (base, base + "_sc3", base + "_sc3p"):     # today, as_discharge, proven_only (option 3)
            run = root / f"pn_{name}"
            f = run / "summary.json"
            if not f.is_file():
                print(f"missing {f}")
                continue
            row = json.loads(f.read_text(encoding="utf-8"))["rows"][0]
            out[name] = measures(run / name, row)
            print(name, json.dumps({k: v for k, v in out[name].items() if k != "newcomers_final_proven_kw"}))
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    sys.exit(main(Path(ap.parse_args().root)))
