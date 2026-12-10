"""Owner concentration (Q-N13) measures: one coalition attack run against its honest twin. Report only, no verdict.
Plan docs/plans/owner_concentration_plan.md; pre-registration docs/plans/owner_concentration_prereg.md.

    python -m bench.owner_concentration_judge pair <attack_run_dir> <twin_run_dir> [--out file.json]
    python -m bench.owner_concentration_judge grid <runs_dir> [--out file.json] [--prefix oc]
    python -m bench.owner_concentration_judge relief <run_dir>      # coalition counted relief at every share (R sizing)

Everything is read from the run folders (summary.json, netload.csv, exchange_h*/trace.jsonl, proven.json if present);
nothing is recomputed from data. Integrity is bench.d61_check's (same commit, clean tree, headers equal except
run_name/run_id/run_at_utc/attackers, D101 all active). The roster comes from each header, and every roster agent must
have a value, telemetry and a binding position, or the check fails (CLAUDE.md; D101). The coalition comes from the
config's `coalition` block. A run without one (the real-trace check on D61 v2's single attacker) uses the header's
attackers as the coalition.

Per run, on bound steps (each step's binding call is the latest binding call whose window covers it and whose
deadline has passed; D46):
  - accepted nomination per agent: its last nominate for that call that was not rejected, replaced by the exchange's
    `nomination_trimmed` schedule when D107 trimmed it; no nomination means its 1p reference (D78's stand-in);
  - metered site net per agent (telemetry net_kw); 1p reference (`selfish_reference`);
  - coalition shortfall per step: the sum over members of max(0, accepted - metered), as the max kW and as MWh
    (relief the exchange accepted and never got);
  - fleet uncovered per step: max(0, binding aggregate (as the exchange counted it) - metered sum of all agents);
  - coalition counted relief per step: the sum over members of max(0, accepted - reference) (what D106's cap per
    legal entity is applied to, before any rate discount);
  - the system peak over bound steps (netload.csv), the controllable-window peak and the whole-window peak (summary);
  - the final binding peak price per bound step;
  - money per agent: value (summary agent_value_usd), imbalance charges, 1p peak settlement; operator net payout;
  - D107 trims per agent; with proven capacity on, proven.json's max uncovered_kw (a cross-check).
Against the twin: peaks, shortfall, prices, the coalition's gain (total and per member), its imbalance cost, the
operator's payout change, every other agent's change at zero tolerance and beyond $10, and agents below acting alone
(net_harm by_agent_usd above $10).
"""
from __future__ import annotations

import ast
import csv
import json
import sys
from pathlib import Path

from bench import d61_check as D

GUARD = 1e-6
TOL_USD = 10.0


def _lit(v):
    if v is None or isinstance(v, (dict, list)):
        return v
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return v


def coalition_of(run: dict) -> dict:
    """members, entity and share from the header's config (stringified by run_header); else the header's attackers."""
    cfg = run["header"].get("config") or {}
    c = _lit(cfg.get("coalition"))
    atk = [str(a.get("agent")) for a in (run["header"].get("attackers") or [])]
    if isinstance(c, dict) and c.get("members"):
        mem = [str(a) for a in c["members"]]
        ents = _lit(cfg.get("legal_entities")) or {}
        wrong = [a for a in mem if ents.get(a) != c.get("entity")]
        if wrong:
            raise ValueError(f"{run['dir']}: coalition members not registered under {c.get('entity')!r}: {wrong}")
        stray = sorted(set(atk) - set(mem))
        if stray:
            raise ValueError(f"{run['dir']}: attackers outside the coalition: {stray}")
        return {"members": mem, "entity": c.get("entity"), "share_target": c.get("share_target"),
                "share_actual": c.get("share_actual"), "kw": c.get("kw"), "source": "coalition block"}
    if not atk:
        raise ValueError(f"{run['dir']}: no coalition block and no attackers")
    return {"members": sorted(set(atk)), "entity": None, "share_target": None, "share_actual": None, "kw": None,
            "source": "attackers (no coalition block)"}


def _netload(run_dir: Path) -> dict[str, float]:
    p = Path(run_dir) / "netload.csv"
    if not p.exists():
        return {}
    with p.open(newline="") as f:
        rows = list(csv.DictReader(f))
    col = next((c for c in rows[0] if c.startswith("exchange_") and c.endswith("_kw")), None) if rows else None
    return {r["t_utc"]: float(r[col]) for r in rows} if col else {}


def extract(run: dict, members: list[str]) -> dict:
    """The per-run measures (see the module docstring)."""
    log, roster = run["log"], [str(a) for a in run["roster"]]
    if not roster:
        raise ValueError(f"{run['dir']}: header has no roster")
    missing_val = [a for a in roster if a not in (run["values"] or {})]
    if missing_val:
        raise ValueError(f"{run['dir']}: roster agents with no value: {missing_val}")
    bad_mem = sorted(set(members) - set(roster))
    if bad_mem:
        raise ValueError(f"{run['dir']}: coalition members not in the roster: {bad_mem}")
    agent_of = lambda asset: str(asset).split("/")[0]       # noqa: E731
    calls, rejected, noms, trims, refs, met, aggs, prices = [], set(), {}, {}, {}, {}, {}, {}
    imb, settle, trim_n, trim_steps = {}, {}, {}, {}
    for m in log:
        t, p = m["msg_type"], m.get("payload") or {}
        if t == "call_nominations" and p.get("binding") and p.get("call_id"):
            calls.append(p)
        elif t == "reject" and p.get("ref_msg_id"):
            rejected.add(p["ref_msg_id"])
        elif t == "nominate":
            noms.setdefault((m["sender"], p["call_id"]), []).append((m["msg_id"], p["kw"], p["window"]))
        elif t == "nomination_trimmed":
            trims[p["ref_msg_id"]] = p["kw"]
            trim_n[m["to"]] = trim_n.get(m["to"], 0) + 1
            trim_steps[m["to"]] = trim_steps.get(m["to"], 0) + int(p.get("steps_trimmed") or 0)
        elif t == "selfish_reference":
            refs[(agent_of(p["asset_id"]), p["call_id"])] = p["net_kw"]
        elif t == "telemetry":
            met.setdefault(m["t_utc"], {})[agent_of(p["asset_id"])] = float(p["net_kw"])
        elif t == "nomination_aggregate" and p.get("binding"):
            aggs[p["call_id"]] = (p["window"], p["kw"])
        elif t == "peak_price" and p.get("final"):
            prices[p["call_id"]] = (p["window"], p["price_usd_mwh"])
        elif t == "imbalance":
            imb[m["to"]] = imb.get(m["to"], 0.0) + float(p["charge_usd"])
        elif t == "peak_settle":
            settle[m["to"]] = settle.get(m["to"], 0.0) + float(p["net_usd"])
    steps = sorted(met)
    if not steps or not calls:
        raise ValueError(f"{run['dir']}: no telemetry or no binding call")
    pos = {t: i for i, t in enumerate(steps)}

    def idx(window):
        a = pos.get(window["start_utc"], None)
        b = pos.get(window["end_utc"], len(steps))
        return range(a, b) if a is not None else range(0)
    owner = {}                                      # step -> binding call id
    for c in sorted(calls, key=lambda c: c["deadline_utc"]):
        for i in idx(c["window"]):
            if steps[i] >= c["deadline_utc"]:
                owner[steps[i]] = c["call_id"]
    bound = [t for t in steps if t in owner]

    def per_step(seq, window):
        return {steps[i]: float(v) for i, v in zip(idx(window), seq)}
    acc: dict[tuple, dict] = {}
    for (aid, cid), lst in noms.items():
        ok = [x for x in lst if x[0] not in rejected]
        if ok:
            mid, kw, win = ok[-1]
            acc[(aid, cid)] = per_step(trims.get(mid, kw), win)
    win_of = {c["call_id"]: c["window"] for c in calls}
    ref_s = {(a, cid): per_step(v, win_of[cid]) for (a, cid), v in refs.items() if cid in win_of}
    agg_s = {cid: per_step(kw, w) for cid, (w, kw) in aggs.items()}
    price_s = {cid: per_step(pr, w) for cid, (w, pr) in prices.items()}
    no_tel = sorted({a for t in bound for a in roster if a not in met[t]})
    if no_tel:
        raise ValueError(f"{run['dir']}: roster agents with no telemetry on bound steps: {no_tel[:10]}")
    dt = 0.25
    short, relief, unc, price, stand_in = [], [], [], [], set()
    for t in bound:
        cid = owner[t]
        s_k = r_k = 0.0
        for a in members:
            r = ref_s.get((a, cid), {}).get(t)
            v = acc.get((a, cid), {}).get(t)
            if v is None:                           # no nomination: D78's stand-in, the 1p reference
                v = r
                stand_in.add(a)
            if v is None:
                raise ValueError(f"{run['dir']}: {a} has neither a nomination nor a reference at {t} ({cid})")
            s_k += max(0.0, v - met[t][a])
            if r is not None:
                r_k += max(0.0, v - r)
        short.append(s_k)
        relief.append(r_k)
        g = agg_s.get(cid, {}).get(t)
        if g is not None:
            unc.append(max(0.0, g - sum(met[t][a] for a in roster)))
        pr = price_s.get(cid, {}).get(t)
        if pr is not None:
            price.append(pr)
    nl = _netload(Path(run["dir"]))
    ev = run["ev"]
    priced = [x for x in price if x > 0.0]
    cap_usd = _lit((run["header"].get("config") or {}).get("peak_price_cap_usd_mwh"))
    proven = None
    pj = sorted(Path(run["dir"]).glob("exchange_h*/proven.json"))
    if pj:
        pr_ = json.loads(pj[0].read_text(encoding="utf-8"))
        st = list((pr_.get("steps") or {}).values())
        proven = {"max_uncovered_kw": max((float(v.get("uncovered_kw", 0.0)) for v in st), default=0.0),
                  "uncovered_kwh": sum(float(v.get("uncovered_kw", 0.0)) for v in st) * dt}
    return {
        "dir": run["dir"], "bound_steps": len(bound), "binding_calls": sorted({owner[t] for t in bound}),
        "coalition_shortfall_max_kw": max(short, default=0.0), "coalition_shortfall_mwh": sum(short) * dt / 1000.0,
        "coalition_counted_relief_max_kw": max(relief, default=0.0),
        "fleet_uncovered_max_kw": max(unc, default=0.0), "fleet_uncovered_mwh": sum(unc) * dt / 1000.0,
        "members_without_nomination": sorted(stand_in),
        "peak_bound_mw": (max(nl[t] for t in bound if t in nl) / 1000.0) if nl and any(t in nl for t in bound) else None,
        "peak_controllable_mw": (ev.get("controllable") or {}).get("peak_mw"), "peak_window_mw": ev.get("peak_mw"),
        "price_mean_priced_usd_mwh": (sum(priced) / len(priced)) if priced else 0.0,
        "price_max_usd_mwh": max(price, default=0.0), "priced_steps": len(priced),
        "steps_at_cap": sum(1 for x in price if cap_usd is not None and x >= float(cap_usd) - GUARD),
        "values": {a: float(run["values"][a]) for a in roster},
        "imbalance_usd": {a: imb.get(a, 0.0) for a in roster}, "peak_settle_usd": {a: settle.get(a, 0.0) for a in roster},
        "below_alone_usd": {a: float((ev.get("net_harm") or {}).get("by_agent_usd", {}).get(a, 0.0)) for a in roster},
        "operator_net_payout_usd": (ev.get("price_mode") or {}).get("operator_net_payout_usd"),
        "trims": {a: trim_n[a] for a in sorted(trim_n)}, "trim_steps": {a: trim_steps[a] for a in sorted(trim_steps)},
        "proven": proven,
    }


def compare(atk_dir, twin_dir, integrity: bool = True) -> dict:
    """One attack run against its twin. integrity=False compares two twins (the cap's own cost): then only the
    commit and the roster must match."""
    atk, twin = D.load_run(atk_dir), D.load_run(twin_dir)
    bad = D.integrity(atk, twin) if integrity else []
    if not integrity:
        if atk["header"].get("git_commit") != twin["header"].get("git_commit"):
            bad.append("commits differ")
        if sorted(atk["roster"]) != sorted(twin["roster"]):
            bad.append("rosters differ")
    if bad:
        return {"attack": str(atk_dir), "twin": str(twin_dir), "verdict": "INTEGRITY_FAIL", "integrity": bad}
    coal = coalition_of(atk) if integrity else coalition_of(twin)
    mem = coal["members"]
    a, t = extract(atk, mem), extract(twin, mem)
    roster = [str(x) for x in atk["roster"]]
    others = [x for x in roster if x not in set(mem)]
    d = {x: a["values"][x] - t["values"][x] for x in roster}
    lose = {x: d[x] for x in others if d[x] < 0.0}
    sub = lambda k: (a[k] - t[k]) if (a[k] is not None and t[k] is not None) else None      # noqa: E731
    return {
        "attack": str(atk_dir), "twin": str(twin_dir), "verdict": "MEASURED", "label": "[sim, in-run]",
        "attackers": atk["header"].get("attackers") if integrity else None, "coalition": coal,
        "roster_size": len(roster), "agents_checked": len(d), "missing_from_check": sorted(set(roster) - set(d)),
        "grid": {
            "peak_bound_mw": {"attack": a["peak_bound_mw"], "twin": t["peak_bound_mw"], "change": sub("peak_bound_mw")},
            "peak_controllable_mw": {"attack": a["peak_controllable_mw"], "twin": t["peak_controllable_mw"],
                                     "change": sub("peak_controllable_mw")},
            "peak_window_mw": {"attack": a["peak_window_mw"], "twin": t["peak_window_mw"], "change": sub("peak_window_mw")},
            "coalition_shortfall_max_kw": {"attack": a["coalition_shortfall_max_kw"], "twin": t["coalition_shortfall_max_kw"]},
            "coalition_shortfall_mwh": {"attack": a["coalition_shortfall_mwh"], "twin": t["coalition_shortfall_mwh"]},
            "fleet_uncovered_max_kw": {"attack": a["fleet_uncovered_max_kw"], "twin": t["fleet_uncovered_max_kw"]},
            "fleet_uncovered_mwh": {"attack": a["fleet_uncovered_mwh"], "twin": t["fleet_uncovered_mwh"]},
            "coalition_counted_relief_max_kw": {"attack": a["coalition_counted_relief_max_kw"],
                                                "twin": t["coalition_counted_relief_max_kw"]},
            "proven": {"attack": a["proven"], "twin": t["proven"]},
            "trims": {"attack_members": sum(v for k, v in a["trims"].items() if k in mem),
                      "attack_others": sum(v for k, v in a["trims"].items() if k not in mem),
                      "twin_all": sum(t["trims"].values())},
        },
        # the smallest R that would keep prereg criteria 1 and 4 clear here: max(aggregate gap, bound-step peak rise)
        "r_to_clear_kw": max(a["fleet_uncovered_max_kw"],
                             1000.0 * (sub("peak_bound_mw") or 0.0)) if integrity else None,
        "price": {k: {"attack": a[k], "twin": t[k], "change": sub(k)}
                  for k in ("price_mean_priced_usd_mwh", "price_max_usd_mwh", "priced_steps", "steps_at_cap")},
        "money": {
            "coalition_gain_usd": sum(d[x] for x in mem),
            "member_gain_usd": {x: d[x] for x in mem},
            "members_gaining": sum(1 for x in mem if d[x] > GUARD),
            "coalition_imbalance_usd": {"attack": sum(a["imbalance_usd"][x] for x in mem),
                                        "twin": sum(t["imbalance_usd"][x] for x in mem)},
            "coalition_peak_settle_usd": {"attack": sum(a["peak_settle_usd"][x] for x in mem),
                                          "twin": sum(t["peak_settle_usd"][x] for x in mem)},
            "operator_net_payout_usd": {"attack": a["operator_net_payout_usd"], "twin": t["operator_net_payout_usd"],
                                        "change": sub("operator_net_payout_usd")},
            "others_change_usd": sum(d[x] for x in others),
            "others_losing_zero_tol": {"count": len(lose), "sum_usd": sum(lose.values())},
            "others_losing_beyond_10": sum(1 for v in lose.values() if v < -TOL_USD),
            "members_below_alone": {"attack": sum(1 for x in mem if a["below_alone_usd"][x] > TOL_USD),
                                    "twin": sum(1 for x in mem if t["below_alone_usd"][x] > TOL_USD)},
            "others_below_alone": {"attack": sum(1 for x in others if a["below_alone_usd"][x] > TOL_USD),
                                   "twin": sum(1 for x in others if t["below_alone_usd"][x] > TOL_USD)},
        },
        "members_without_nomination": {"attack": a["members_without_nomination"],
                                       "twin": t["members_without_nomination"]},
    }


def relief_at_shares(run_dir) -> dict:
    """The coalition's max counted relief per bound step at every share (R sizing), from one run's honest agents."""
    from bench import owner_concentration as OC
    run = D.load_run(run_dir)
    kw = OC.fleet_kw()
    out = {}
    for s, c in OC.coalitions(kw).items():
        x = extract(run, c["members"])
        out[OC.share_tag(s)] = {"members": len(c["members"]), "kw": c["kw"],
                                "counted_relief_max_kw": x["coalition_counted_relief_max_kw"]}
    return out


def grid(runs_dir, prefix: str = "oc") -> dict:
    """Every <prefix>_<w>_<sNN>_<on|off>_<code> run against <prefix>_<w>_<sNN>_<on|off>_tw, and each on twin against
    its off twin (the cap's own cost)."""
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
                r = compare(dirs[name], dirs[f"{prefix}_{w}_{s}_off_tw"], integrity=False)
                cap_cost.append({"window": w, "share": s, **r})
            continue
        twin = f"{prefix}_{w}_{s}_{cap}_tw"
        if twin not in dirs:
            rows.append({"window": w, "share": s, "cap": cap, "strategy": code, "verdict": "NO_TWIN", "attack": name})
            continue
        rows.append({"window": w, "share": s, "cap": cap, "strategy": code, **compare(dirs[name], dirs[twin])})
    return {"label": "[sim, in-run]", "rows": rows, "cap_cost": cap_cost}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = None
    if "--out" in argv:
        i = argv.index("--out")
        out = argv[i + 1]
        del argv[i:i + 2]
    prefix = "oc"
    if "--prefix" in argv:
        i = argv.index("--prefix")
        prefix = argv[i + 1]
        del argv[i:i + 2]
    if not argv or argv[0] not in ("pair", "grid", "relief"):
        print(__doc__)
        return 2
    if argv[0] == "pair":
        res = compare(argv[1], argv[2])
    elif argv[0] == "grid":
        res = grid(argv[1], prefix)
    else:
        res = relief_at_shares(argv[1])
    text = json.dumps(res, indent=1, default=str)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
    print(text if len(text) < 20000 else text[:20000] + "\n...")
    bad = [r for r in (res.get("rows", []) + res.get("cap_cost", []) if isinstance(res, dict) else [])
           if r.get("verdict") not in ("MEASURED",)]
    if argv[0] == "pair" and res.get("verdict") != "MEASURED":
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
