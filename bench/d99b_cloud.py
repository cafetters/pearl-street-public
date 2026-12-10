"""D99 option (b) exploration (Dec 10; report only; docs/plans/d99_option_b_prereg.md): M2c's synthetic-grid jobs as
one launcher run on Maritime (`python -m bench.cloud_queue ... --module bench.d99b_cloud`).

    python -m bench.d99b_cloud <config.yaml>

Config keys used: run_name, seed, jobs (a list of "<case>:<variant>"). Other keys (data_dir, start, end, slice_tz,
m0_dir, compare_to) are there for the launcher's checks and are ignored: synthetic grid only (sim/synth_grid.py, made-up
numbers), nothing from the challenge dataset is read.

Writes runs/<run_name>/: trace.jsonl (one header line: config, seed, git commit), summary.json (every job's result),
and <job>/ per job: the exchange traces of the zoned run and its acting-alone twin, and the job's summary.json (so
bench.d110_parity same can compare a job folder across commits).

Self-contained on purpose: base jobs use only what main had at 2b3d4d7 (bench.m2c_synth's BASE_CFG and _ac_check,
sim.run_m1, sim.synth_grid, bench.m0), so the same file runs at the parity commit (main + this file) and at the branch.

Per job: AC loading (pandapower) against 90% (M2c item 2's synthetic half as written: unrounded, 1e-6 MW guard), DC
flows of the dispatched schedule against the exchange's limit, rounds per gate, the settled lambda per step against
the network LP's per-step duals (bench.m0's LP, value mode, rows DC or AC as the job), agents against acting alone
(unrounded), zone settlement, LP seconds per round (option b) and wall time.
"""
from __future__ import annotations

import json
import sys
import time
from contextlib import contextmanager
import traceback
from pathlib import Path

import numpy as np
import yaml

from bench import m2c_synth as M
from bench.runinfo import run_header
from sim import synth_grid as S
from sim.run_m1 import evaluate, net_harm, run_variant

ETA_AGENT = 0.97 * 0.9 ** 0.5        # the synthetic batteries' one-way efficiency (sim/synth_grid.py meta, physics.py)
REP = {"report": True}                 # every battery files its true values (addendum 2)
COMBO = {"zone_step": {"warm_day": True, "shift_scale": 0.5}, "price_rb_tau": 1.0}     # d99-explore's combo
# name -> (rounds per gate, extra config, row anchor). Fixed in the pre-registration before any run.
VARIANTS = {
    "base": (20, {}, "dc"),
    "combo": (20, COMBO, "dc"),
    "combo_r40": (40, COMBO, "dc"),
    "b_price": (20, {"zone_lp": {"centre": False}}, "dc"),
    "b_centre": (20, {"zone_lp": {}}, "dc"),
    "b_centre_r40": (40, {"zone_lp": {}}, "dc"),
    "base_ac": (20, {}, "ac"),
    "combo_r40_ac": (40, COMBO, "ac"),
    "b_centre_ac": (20, {"zone_lp": {}}, "ac"),
    # post-hoc (addendum in the pre-registration, declared after the pilot was seen and before these ran): the LP
    # with the synthetic batteries' own one-way efficiency (0.97 x sqrt(0.9), sim/physics.py) instead of 1p's 0.95
    # stand-in, i.e. a model that matches the agents; and with arm C's rho held at rho0 (price_rb_tau 1.0)
    "b_price_eta": (20, {"zone_lp": {"centre": False, "eta": ETA_AGENT}}, "dc"),
    "b_centre_eta": (20, {"zone_lp": {"eta": ETA_AGENT}}, "dc"),
    "b_centre_eta_rb": (20, {"zone_lp": {"eta": ETA_AGENT}, "price_rb_tau": 1.0}, "dc"),
    "b_centre_eta_rb_ac": (20, {"zone_lp": {"eta": ETA_AGENT}, "price_rb_tau": 1.0}, "ac"),
    # addendum 2 (owner, Dec 10): each battery may file an offer report (round-trip efficiency, marginal cost);
    # rho held at rho0 where marked _rb. Misreports: B1 claims 0.70 round trip; B4 (alone on l14) claims 200 $/MWh
    "b_rep": (20, {"zone_lp": {}, "zone_offer": REP}, "dc"),
    "b_rep_rb": (20, {"zone_lp": {}, "zone_offer": REP, "price_rb_tau": 1.0}, "dc"),
    "b_rep_rb_ac": (20, {"zone_lp": {}, "zone_offer": REP, "price_rb_tau": 1.0}, "ac"),
    "b_rep_noatt_rb": (20, {"zone_lp": {}, "zone_offer": {**REP, "attest": False}, "price_rb_tau": 1.0}, "dc"),
    "b_mis_eta": (20, {"zone_lp": {}, "price_rb_tau": 1.0,
                       "zone_offer": {**REP, "misreport": {"B1": {"rt_efficiency": 0.80}}}}, "dc"),
    "b_mis_eta_noatt": (20, {"zone_lp": {}, "price_rb_tau": 1.0,
                             "zone_offer": {**REP, "attest": False, "misreport": {"B1": {"rt_efficiency": 0.80}}}},
                        "dc"),
    "b_mis_cost25": (20, {"zone_lp": {}, "price_rb_tau": 1.0,
                          "zone_offer": {**REP, "misreport": {"B4": {"cost_usd_mwh": 25.0}}}}, "dc"),
    "b_mis_cost50": (20, {"zone_lp": {}, "price_rb_tau": 1.0,
                          "zone_offer": {**REP, "misreport": {"B4": {"cost_usd_mwh": 50.0}}}}, "dc"),
    "b_mis_cost200": (20, {"zone_lp": {}, "price_rb_tau": 1.0,
                           "zone_offer": {**REP, "misreport": {"B4": {"cost_usd_mwh": 200.0}}}}, "dc"),
}
CASES = {
    "designed": {"undersized": False, "attackers": None},
    "undersized": {"undersized": True, "attackers": None},
    "attack_renege_full": {"undersized": False, "attackers": [{"agent": "B4", "type": "renege", "mode": "full"}],
                           "twin": "designed"},
    "attack_silent": {"undersized": False, "attackers": [{"agent": "B4", "type": "silent"}], "twin": "designed"},
    # addendum 2: cases not run before (combo + AC-anchored rows on new ground)
    "stress": {"undersized": False, "attackers": None, "prices": "cheap_peak"},
    "grid2": {"undersized": False, "attackers": None, "grid": "grid2"},
    "thin": {"undersized": False, "attackers": None, "grid": "thin"},   # B4 pivotal on l14 (misreport runs)
}
ELEMENTS_OF_INTEREST = {"designed": ["tA"], "undersized": ["l14", "tA"], "attack_renege_full": ["l14", "tA"],
                        "attack_silent": ["l14", "tA"], "stress": ["tA"], "grid2": ["tA"], "thin": ["l14", "tA"]}


def zones_for(s, undersized: bool, anchor: str) -> list:
    """The exchange's grid_zones. anchor "dc": S.grid_zones as on main. "ac": the same rows and limits with each
    element's base flow replaced by pandapower's AC loading of the battery-idle baseline (MVA, signed like the DC
    flow), as bench.m0.network_rows_ac anchors the real grid; sensitivities stay DC."""
    gz = S.grid_zones(s, undersized=undersized)
    if anchor == "dc":
        return gz
    if anchor != "ac":
        raise ValueError(f"unknown anchor {anchor!r}")
    T = len(s.ts_utc)
    ac = S.ac_loading(np.zeros((len(s.ids), T)), s.ids, undersized)
    f = S.flows_mw(S.baseline_injections(T, undersized))
    rating = S.branch_table().set_index("key").rating_mva
    keys = S.iso(s.ts_utc)
    for z in gz:
        k = z["key"]
        base = np.sign(f[k].to_numpy(float)) * ac[k].to_numpy(float) / 100.0 * float(rating[k])
        z["base_mw"] = dict(zip(keys, base.tolist()))
    return gz


def lp_duals(s, undersized: bool, anchor: str) -> dict:
    """bench.m0's LP over the slice (value mode, no peak cap) with M2c's network rows, DC or AC-anchored as the job:
    per element, the per-step dual of its row in $/MWh, and the slack per element (MW, max)."""
    from bench import m0 as M0
    T = len(s.ts_utc)
    B = M0.load_bench(s)
    M0.use_slice(B, s)
    rows = S.zone_rows()
    f = S.flows_mw(S.baseline_injections(T, undersized))
    rating = S.branch_table().set_index("key").rating_mva
    keys = list(S.MONITORED)
    g = np.array([[rows[k].get(a, 0.0) for a in s.ids] for k in keys])
    sign = np.sign(f[keys].to_numpy().T)
    if anchor == "dc":
        load = np.array([f[k].abs().to_numpy() for k in keys])
    else:
        ac = S.ac_loading(np.zeros((len(s.ids), T)), s.ids, undersized)
        load = np.array([ac[k].to_numpy() / 100.0 * float(rating[k]) for k in keys])
    rhs = np.array([0.9 * float(rating[k]) for k in keys])[:, None] - load
    net = {"keys": keys, "g": g, "sign": sign, "rhs": rhs}
    cap = M0.Capture(B.linprog)
    orig, B.linprog = B.linprog, cap
    t0 = time.time()
    try:
        x, z = B.build(list(range(B.N)), 0, B.T, B.S0, B.S0, network=net)
    finally:
        B.linprog = orig
    nk = len(keys)
    marg = -np.asarray(cap.last.ineqlin.marginals)[-nk * B.T:].reshape(nk, B.T) / B.DT
    slack = np.asarray(z)[-nk * B.T:].reshape(nk, B.T)
    return {"dual_usd_mwh": {k: marg[i].tolist() for i, k in enumerate(keys)},
            "slack_mw_max": {k: float(slack[i].max()) for i, k in enumerate(keys)}, "secs": time.time() - t0}


def settled_lambda(r, gates, el: str, T: int, iso: list) -> list:
    """Per step, the element's lambda in force at settlement ($/MWh): the final round of the last binding gate that
    priced the step (0 where none did)."""
    binding = {g["call_id"] for g in (gates or []) if g["binding"]}
    idx = {t: i for i, t in enumerate(iso)}
    lam = [0.0] * T
    for m in r["log"]:
        p = m.get("payload") or {}
        if m.get("msg_type") == "zone_price" and p.get("element") == el and p.get("final") and p["call_id"] in binding:
            i0 = idx[p["window"]["start_utc"]]
            for j, v in enumerate(p["lambda_usd_mwh"]):
                if i0 + j < T:
                    lam[i0 + j] = float(v)
    return lam


def compare_prices(ex: list, lp: list, steps_per_day: int) -> dict:
    """Settled lambda against the LP dual per step, on steps where either is above 0.01 $/MWh."""
    e, d = np.asarray(ex, float), np.asarray(lp, float)
    on = (e > 0.01) | (d > 0.01)
    diff = np.abs(e - d)[on]
    days = len(e) // steps_per_day
    return {"steps_priced_either": int(on.sum()), "steps_priced_both": int(((e > 0.01) & (d > 0.01)).sum()),
            "mean_abs_diff": float(diff.mean()) if on.any() else 0.0,
            "max_abs_diff": float(diff.max()) if on.any() else 0.0,
            "max_exchange_by_day": [float(e[i * steps_per_day:(i + 1) * steps_per_day].max()) for i in range(days)],
            "max_lp_by_day": [float(d[i * steps_per_day:(i + 1) * steps_per_day].max()) for i in range(days)]}


def dc_dispatched(r, ids, undersized: bool) -> dict:
    """DC flow of the dispatched schedule against the exchange's DC limit (0.9 x rating), per element."""
    f = S.flows_mw(S.injections_from_run(r, list(ids), undersized)).abs()
    rating = S.branch_table().set_index("key").rating_mva
    out = {}
    for k in S.MONITORED:
        ex = f[k].to_numpy() - 0.9 * float(rating[k])
        out[k] = {"steps_over": int((ex > 1e-6).sum()), "steps_over_100kw": int((ex > 0.1).sum()),
                  "excess_mwh": float(ex.clip(min=0).sum() * 0.25), "max_excess_mw": float(max(ex.max(), 0.0))}
    return out


@contextmanager
def grid_env(grid: str):
    """grid2 (addendum 2): the synthetic grid with the evening peak added 15% higher on buses 1-3 and moved an hour
    earlier (16:00-20:00 local). sim.synth_grid reads these module values at call time; restored afterwards."""
    if grid == "base":
        yield
        return
    if grid not in ("grid2", "thin"):
        raise ValueError(f"unknown grid {grid!r}")
    add, hours = dict(S.PEAK_ADD_MW), S.PEAK_HOURS
    if grid == "grid2":
        S.PEAK_ADD_MW.update({b: v * 1.15 for b, v in add.items() if b in (1, 2, 3)})
        S.PEAK_HOURS = (16, 20)
    else:                 # thin: bus 4's evening peak 1.4x, so l14 needs about 1 MW of B4's 1.5 MW
        S.PEAK_ADD_MW[4] = add[4] * 1.4
    try:
        yield
    finally:
        S.PEAK_ADD_MW.clear()
        S.PEAK_ADD_MW.update(add)
        S.PEAK_HOURS = hours


def run_job(case: str, variant: str, out: Path, alone_cache: dict, lp_cache: dict, seed: int) -> dict:
    spec = CASES[case]
    with grid_env(spec.get("grid", "base")):
        return _run_job(case, variant, out, alone_cache, lp_cache, seed)


def _run_job(case: str, variant: str, out: Path, alone_cache: dict, lp_cache: dict, seed: int) -> dict:
    rounds, extra, anchor = VARIANTS[variant]
    spec = CASES[case]
    und = spec["undersized"]
    env = (spec.get("prices", "midday"), spec.get("grid", "base"))
    s = S.run_slice(days=2, prices=env[0])
    part = np.arange(len(s.ids))
    name = f"{case}_{variant}"
    cfg = {**M.BASE_CFG, "run_name": f"d99b_{name}", "seed": seed, "price_rounds_per_gate": rounds,
           **json.loads(json.dumps(extra))}
    if spec["attackers"]:
        cfg["attackers"] = spec["attackers"]
    jdir = out / name
    t0 = time.time()
    akey = "alone" if env == ("midday", "base") else f"alone_{env[0]}_{env[1]}"
    if akey not in alone_cache:               # acting alone has no zones and no option: one per slice and grid
        alone_cache[akey] = run_variant({**M.BASE_CFG, "run_name": f"d99b_{akey}", "seed": seed}, s, part,
                                        out / akey)
        (out / akey / "summary.json").write_text(json.dumps({"job": akey}), encoding="utf-8")
    sf = alone_cache[akey]
    gz = zones_for(s, und, anchor)
    r = run_variant(cfg, s, part, jdir, headroom_mw=M.HEADROOM_MW, grid_zones=gz)
    wall = time.time() - t0
    rec = s.system["system_load"] * 1000.0
    ev, eva = evaluate(cfg, s, part, r, rec, None, sf), evaluate(cfg, s, part, sf, rec, None, sf)
    pe = float(s.system["price_da"].mean()) / 1000.0
    v_alone = eva["_agent_value"] + sf["SOC"][:, -1] * pe
    v_with = ev["_agent_value"] + r["SOC"][:, -1] * pe
    roster = r["header"]["roster"]
    missing = [a for a in roster if a not in list(s.ids)]
    if missing or sorted(roster) != sorted(map(str, s.ids)):
        raise RuntimeError(f"roster from the header does not match the slice: {roster}")
    nh = net_harm(v_alone, v_with, list(s.ids), roster, 0)
    ac_al, over_al = M._ac_check(sf, s.ids, und)
    ac, over = M._ac_check(r, s.ids, und)
    rating = S.branch_table().set_index("key").rating_mva
    T, iso = len(s.ts_utc), S.iso(s.ts_utc)
    zs = ev.get("zones", {})
    gates = zs.get("gates")
    lam_path_ok = all(max(m["payload"]["lambda_usd_mwh"]) <= S.ZONE_CAP_USD_MWH + 1e-6
                      for m in r["log"] if m["msg_type"] == "zone_price")
    key = (und, anchor, *env)
    if key not in lp_cache:
        lp_cache[key] = lp_duals(s, und, anchor)
    lp = lp_cache[key]
    prices = {}
    for el in ELEMENTS_OF_INTEREST[case]:
        lam = settled_lambda(r, gates, el, T, iso)
        prices[el] = {"settled_lambda_usd_mwh": lam, "lp_dual_usd_mwh": lp["dual_usd_mwh"][el],
                      "compare": compare_prices(lam, lp["dual_usd_mwh"][el], S.STEPS_PER_DAY)}
    lp_secs = [x["zone_lp"]["secs"] for x in (r.get("price_log") or []) if "zone_lp" in x]
    res = {"case": case, "variant": variant, "rounds_per_gate": rounds, "extra_cfg": extra, "anchor": anchor,
           "attackers": spec["attackers"] or [], "wall_secs": round(wall, 1),
           "ac_max_pct": {k: float(ac[k].max()) for k in S.MONITORED},
           "alone_ac_max_pct": {k: float(ac_al[k].max()) for k in S.MONITORED},
           "ac_steps_over_90": {k: len(v) for k, v in over.items()},
           "alone_ac_steps_over_90": {k: len(v) for k, v in over_al.items()},
           "ac_remaining_mw": {k: {iso[i]: float((ac[k].iat[i] - 90.0) / 100 * rating[k]) for i in v}
                               for k, v in over.items()},
           "item2_synthetic_zero_violations": all(not v for v in over.values()),
           "dc_dispatched": dc_dispatched(r, s.ids, und),
           "gates": gates, "unhandled_non_convergence": zs.get("unhandled_non_convergence"),
           "zone_settle_usd_by_agent": zs.get("zone_settle_usd_by_agent"), "lambda_never_above_cap": lam_path_ok,
           "net_harm": {k: nh.get(k) for k in ("agents_harmed", "total_net_harm_usd")},
           "value_vs_alone_usd": {a: float(w - x) for a, w, x in zip(s.ids, v_with, v_alone)},
           "below_alone_usd": {a: float(w - x) for a, w, x in zip(s.ids, v_with, v_alone) if w - x < 0},
           "value_with_usd": {a: float(w) for a, w in zip(s.ids, v_with)},
           "prices": prices, "lp_slack_mw_max": lp["slack_mw_max"],
           "zone_lp_secs_per_round": ({"n": len(lp_secs), "mean": float(np.mean(lp_secs)),
                                       "max": float(np.max(lp_secs))} if lp_secs else None),
           "zone_centre_msgs": sum(1 for m in r["log"] if m["msg_type"] == "zone_centre"),
           "zone_offer_rejects": [m["payload"] for m in r["log"] if m["msg_type"] == "reject"
                                  and any(w in json.dumps(m["payload"]) for w in
                                          ("rt_efficiency", "cost_usd_mwh", "offer report", "zone_offer"))],
           "offers_in_force_last": next((x["zone_lp"].get("offers") for x in reversed(r.get("price_log") or [])
                                         if "zone_lp" in x), None),
           "roster": roster}
    (jdir / "summary.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return res


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cfg = yaml.safe_load(Path(argv[0]).read_text(encoding="utf-8")) or {}
    out = Path("runs") / str(cfg["run_name"])
    out.mkdir(parents=True, exist_ok=True)
    seed = int(cfg.get("seed", 1))
    (out / "trace.jsonl").write_text(json.dumps({"header": run_header("bench/d99b_cloud.py", cfg, seed)}) + "\n",
                                     encoding="utf-8")
    alone, lpc, results, errors = {}, {}, {}, {}
    t0 = time.time()
    for job in cfg["jobs"]:
        case, variant = job.split(":")
        if case not in CASES or variant not in VARIANTS:
            raise SystemExit(f"unknown job {job}")
        try:
            results[f"{case}_{variant}"] = run_job(case, variant, out, alone, lpc, seed)
            c = results[f"{case}_{variant}"]
            print(f"{case}:{variant} AC tA {c['ac_max_pct']['tA']:.2f}% steps>90 {c['ac_steps_over_90']} "
                  f"gates {[(g['rounds'], g['converged']) for g in c['gates'] or []]} below {c['below_alone_usd']} "
                  f"({c['wall_secs']} s)", flush=True)
        except Exception as e:                  # recorded and reported; the other jobs still run
            errors[job] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
    for name, c in results.items():             # thin-zone attacks and misreports: B4's gain against its twin
        twin = CASES[c["case"]].get("twin")
        tname = f"{twin}_{c['variant']}" if twin else None
        if c["variant"].startswith("b_mis_"):    # a misreport against the honest report, same case
            tname = f"{c['case']}_b_rep_rb"
            c["gain_vs_twin_usd"] = {a: c["value_with_usd"][a] - results[tname]["value_with_usd"][a]
                                     for a in c["value_with_usd"]} if tname in results else None
        if tname in results:
            c["attacker_gain_vs_twin_usd"] = c["value_with_usd"]["B4"] - results[tname]["value_with_usd"]["B4"]
    summary = {"run_name": cfg["run_name"], "jobs": cfg["jobs"], "results": results, "errors": errors,
               "lp_duals": {"_".join(map(str, k)): v for k, v in lpc.items()},
               "wall_secs": round(time.time() - t0, 1)}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"jobs": len(cfg["jobs"]), "ok": len(results), "errors": errors}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
