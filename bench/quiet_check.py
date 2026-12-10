"""D110 check: rebuild, from a run's trace alone, which agents were quiet (no nomination for a step) when the exchange
summed nominations, and what each quiet agent-step counted as; compare with what the exchange published and logged.

    python -m bench.quiet_check <run_dir> [--json out.json]

<run_dir> holds summary.json and one exchange_h*/trace.jsonl. The trace is replayed message by message: accepted
nominate, register, selfish_reference, idle_reference and site_net messages (a message the exchange rejected is
dropped; one the exchange trimmed under D107 counts at the accepted schedule its nomination_trimmed gives),
deregistrations, and the exchange's nomination_aggregate and peak_price outputs.

Two sums are rebuilt, because their inputs are all in the trace:
  nomination_aggregate  each published total is recomputed from the agents' latest nominations plus, for a quiet
                        agent-step, its stand-in under the run's own rule: with quiet_counts (D110), the 1p reference for
                        the call, else the battery-idle net for the call, else site_net, else 0; without it, D78's 1p
                        reference under silent_reference, else 0. Every total must match.
  price_loop            at each call's first price round, the quiet agent-steps on the priced steps (steps with a zone
                        target). With quiet_counts, each one is filled at its rung; without it, a step no rule fills
                        leaves the zone load unknown, so the step's price is frozen (reported as unfilled).
With quiet_counts the per-agent and per-rung counts must equal the run's quiet log (summary quiet_stats). Zone room,
cap rebase and prep clearing also add pending prep and are not rebuilt here; their logged counts are reported as is.

Rule 10 with D101: every roster agent gets a row; an agent out of the market is reported as excluded. Verdict:
PASS (flag on, everything matches), FAIL, or REPORT (flag off: the quiet steps found and which went unfilled; this is
the negative control). Fails closed on traces it is not built for: D47 cap rebases (which clip nominations without a
nominate message), multi-zone runs and proven capacity (counted
totals). Lines the bus dropped (D69) are skipped, as replay does.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from bench import roster_cover as RC

TOL_KW = 1e-6


class CheckFailed(RuntimeError):
    pass


def _steps(window) -> list[str]:
    from exchange.core import fmt_t, parse_t
    from datetime import timedelta
    t, end, out = parse_t(window["start_utc"]), parse_t(window["end_utc"]), []
    while t < end:
        out.append(fmt_t(t))
        t += timedelta(minutes=15)
    return out


def _trace_path(run_dir: Path) -> Path:
    paths = sorted(Path(run_dir).glob("exchange_h*/trace.jsonl"))
    if len(paths) != 1:
        raise CheckFailed(f"{run_dir}: expected one exchange trace, found {len(paths)}")
    return paths[0]


def _summary(run_dir: Path) -> tuple[dict, dict]:
    s = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    evs = list((s.get("exchange_by_headroom_mw") or {}).values())
    if len(evs) != 1:
        raise CheckFailed(f"{run_dir}: expected one exchange result in summary.json, found {len(evs)}")
    return s.get("header") or {}, evs[0]


def _rejected_ids(path: Path) -> set[str]:
    out = set()
    with open(path, encoding="utf-8") as f:
        next(f)
        for line in f:
            if '"reject"' not in line:
                continue
            m = json.loads(line)
            if m.get("msg_type") == "reject" and m["payload"].get("ref_msg_id"):
                out.add((m["to"], m["payload"]["ref_msg_id"]))
    return out


def rebuild(run_dir) -> dict:
    run_dir = Path(run_dir)
    sh, ev = _summary(run_dir)
    path = _trace_path(run_dir)
    rejected = _rejected_ids(path)
    with open(path, encoding="utf-8") as f:
        header = json.loads(next(f))
        exc = header.get("exchange") or {}
        quiet, silent = bool(exc.get("quiet_counts")), bool(exc.get("silent_reference"))
        operator, metering = exc.get("operator_id", "GRID_OP"), exc.get("metering_id", "metering")
        zones = exc.get("zones") or []
        if len(zones) > 1:
            raise CheckFailed("bench.quiet_check is not built for multi-zone runs")
        if exc.get("proven_capacity"):
            raise CheckFailed("bench.quiet_check is not built for proven capacity (the aggregate publishes counted "
                              "values, not nominations)")
        agent_assets: dict[str, list[str]] = {}
        latest: dict[str, dict[str, float]] = defaultdict(dict)
        last_nom: dict[str, str] = {}                # D107: each agent's latest accepted nominate msg_id
        inactive: set[str] = set()
        calls: dict[str, list[str]] = {}
        targets: dict[str, float] = {}
        sref: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        idle: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        site: dict[str, dict[str, float]] = {}
        agg = {"checked": 0, "mismatch": [], "quiet": defaultdict(int), "rungs": defaultdict(int),
               "unfilled": defaultdict(int)}
        price = {"calls": 0, "quiet": defaultdict(int), "rungs": defaultdict(int), "unfilled": defaultdict(int)}
        priced_calls: set[str] = set()

        def stand_in(aid, cid, t):
            """(value, rung) under the run's rule; rung None: nothing fills the step (flag off)."""
            assets = agent_assets[aid]
            stores = [(1, sref.get(cid, {}))] if (quiet or silent) else []
            if quiet:
                stores += [(2, idle.get(cid, {})), (3, site)]
            for rung, store in stores:
                vals = [store.get(x, {}).get(t) for x in assets]
                if all(v is not None for v in vals):
                    return sum(vals), rung
            return (0.0, 4) if quiet else (None, None)

        def active():
            return [a for a in agent_assets if a not in inactive]

        for line in f:
            m = json.loads(line)
            typ, p, frm = m.get("msg_type"), m.get("payload") or {}, m.get("from")
            if typ is None or m.get("event") not in ("send", "broadcast") or "reason" in m:
                continue                             # D69: a line the bus dropped never reached the exchange
            if (frm, m.get("msg_id")) in rejected:
                continue
            if typ == "cap_rebase":
                raise CheckFailed("bench.quiet_check is not built for D47 cap rebases (clipped nominations have no "
                                  "nominate message)")
            if typ == "register" and frm == p.get("agent_id"):
                agent_assets[frm] = [a["asset_id"] for a in p["assets"]]
            elif typ == "deregister":
                inactive.add(p["agent_id"])          # conservative: as of the message, not its effective date
            elif typ == "call_nominations" and frm == operator:
                calls[m["msg_id"]] = _steps(p["window"])
            elif typ == "zone_target" and frm == operator:
                targets.update(zip(_steps(p["window"]), p["target_kw"]))
            elif typ == "nominate" and frm in agent_assets:
                latest[frm].update(zip(calls.get(p["call_id"], _steps(p["window"])), map(float, p["kw"])))
                last_nom[frm] = m.get("msg_id")
            elif typ == "nomination_trimmed" and frm == "exchange" and m.get("to") in agent_assets:
                # D107: the exchange stored the accepted schedule, not the one sent; it answers that agent's latest
                # accepted nominate, else the rebuild can't place it
                if p.get("ref_msg_id") is None or p["ref_msg_id"] != last_nom.get(m["to"]):
                    raise CheckFailed(f"nomination_trimmed {m.get('msg_id')} does not answer {m['to']}'s latest "
                                      "nomination")
                latest[m["to"]].update(zip(calls.get(p["call_id"], _steps(p["window"])), map(float, p["kw"])))
            elif typ == "selfish_reference" and frm == metering:
                sref[p["call_id"]][p["asset_id"]] = dict(zip(_steps(p["window"]), map(float, p["net_kw"])))
            elif typ == "idle_reference" and frm == metering:
                idle[p["call_id"]][p["asset_id"]] = dict(zip(_steps(p["window"]), map(float, p["net_kw"])))
            elif typ == "site_net" and frm == metering:
                site[p["asset_id"]] = dict(zip(_steps(p["window"]), map(float, p["net_kw"])))
            elif typ == "nomination_aggregate" and frm == "exchange":
                cid, steps = p["call_id"], calls[p["call_id"]]
                total = [0.0] * len(steps)
                for aid in active():
                    for i, t in enumerate(steps):
                        v = latest[aid].get(t)
                        if v is None:
                            agg["quiet"][aid] += 1
                            v, rung = stand_in(aid, cid, t)
                            if rung is None:
                                agg["unfilled"][aid] += 1
                                v = 0.0
                            else:
                                agg["rungs"][f"rung{rung}"] += 1
                        total[i] += v
                agg["checked"] += 1
                bad = [(steps[i], a, b) for i, (a, b) in enumerate(zip(total, p["kw"]))
                       if abs(a - b) > TOL_KW * max(1.0, abs(b))]
                if bad:
                    agg["mismatch"].append({"call_id": cid, "first": bad[0], "steps": len(bad)})
            elif typ == "peak_price" and frm == "exchange" and p["call_id"] not in priced_calls:
                cid = p["call_id"]
                priced_calls.add(cid)
                price["calls"] += 1
                for aid in active():
                    for t in calls[cid]:
                        if t not in targets or latest[aid].get(t) is not None:
                            continue
                        price["quiet"][aid] += 1
                        _, rung = stand_in(aid, cid, t)
                        if rung is None:
                            price["unfilled"][aid] += 1
                        else:
                            price["rungs"][f"rung{rung}"] += 1
    return {"header": header, "summary_header": sh, "ev": ev, "quiet_counts": quiet, "silent_reference": silent,
            "agents": sorted(agent_assets), "agg": agg, "price": price}


def check(run_dir) -> dict:
    r = rebuild(run_dir)
    h = {**r["header"], **{k: v for k, v in r["summary_header"].items() if k in ("roster", "roster_status")}}
    st = RC.statuses(h)
    cov = RC.coverage(h, [a for a in r["agents"] if st.get(a) == RC.ACTIVE])
    problems = []
    if cov["missing"]:
        problems.append(f"roster agents not covered: {cov['missing']}")
    if r["agg"]["mismatch"]:
        problems.append(f"{len(r['agg']['mismatch'])} published aggregates differ from the rebuild, first "
                        f"{r['agg']['mismatch'][0]}")
    rows = {}
    for a in st:
        if a in cov["excluded"]:
            rows[a] = {"status": cov["excluded"][a]}
        else:
            rows[a] = {"status": "active", "aggregate_quiet": r["agg"]["quiet"].get(a, 0),
                       "aggregate_unfilled": r["agg"]["unfilled"].get(a, 0),
                       "price_quiet": r["price"]["quiet"].get(a, 0),
                       "price_unfilled": r["price"]["unfilled"].get(a, 0)}
    out = {"run": str(run_dir), "quiet_counts": r["quiet_counts"], "silent_reference": r["silent_reference"],
           "aggregates_checked": r["agg"]["checked"], "price_calls_checked": r["price"]["calls"],
           "aggregate_rungs": dict(r["agg"]["rungs"]), "price_rungs": dict(r["price"]["rungs"]),
           "quiet_agent_steps": {"aggregate": sum(r["agg"]["quiet"].values()),
                                 "price": sum(r["price"]["quiet"].values())},
           "unfilled_agent_steps": {"aggregate": sum(r["agg"]["unfilled"].values()),
                                    "price": sum(r["price"]["unfilled"].values())},
           "by_agent": rows, "excluded": cov["excluded"]}
    if r["quiet_counts"]:
        qs = r["ev"].get("quiet_stats")
        if qs is None:
            problems.append("quiet_counts is on but the summary has no quiet_stats")
        else:
            logged = qs.get("by_path_agent", {})
            for path, rebuilt in (("nomination_aggregate", r["agg"]), ("price_loop", r["price"])):
                want = {a: n for a, n in rebuilt["quiet"].items() if n}
                if logged.get(path, {}) != want:
                    problems.append(f"{path}: quiet log per agent {logged.get(path, {})} != rebuilt {want}")
                if qs.get("by_path", {}).get(path, {}) != dict(rebuilt["rungs"]):
                    problems.append(f"{path}: quiet log rungs {qs.get('by_path', {}).get(path, {})} != rebuilt "
                                    f"{dict(rebuilt['rungs'])}")
            if out["unfilled_agent_steps"]["aggregate"] or out["unfilled_agent_steps"]["price"]:
                problems.append(f"quiet_counts is on but steps went unfilled: {out['unfilled_agent_steps']}")
            out["quiet_stats_logged"] = qs
        out["verdict"] = "FAIL" if problems else "PASS"
    else:
        out["verdict"] = "FAIL" if problems else "REPORT"     # flag off: the negative control reports what it finds
    out["problems"] = problems
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("--json", default=None, help="write the full result here")
    a = ap.parse_args(argv)
    try:
        res = check(a.run_dir)
    except (CheckFailed, RC.RosterError) as e:
        print(f"FAIL: {e}")
        return 1
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    brief = {k: res[k] for k in ("verdict", "quiet_counts", "silent_reference", "aggregates_checked",
                                 "price_calls_checked", "quiet_agent_steps", "unfilled_agent_steps",
                                 "aggregate_rungs", "price_rungs", "excluded", "problems")}
    print(json.dumps(brief, indent=1))
    noisy = {a: v for a, v in res["by_agent"].items() if v.get("aggregate_quiet") or v.get("price_quiet")}
    print("agents with quiet steps:", json.dumps(noisy))
    return 1 if res["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
