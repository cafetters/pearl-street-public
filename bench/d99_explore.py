"""D99 convergence exploration (Dec 9, report only): the M2c synthetic designed and undersized cases under a fixed,
pre-declared list of zone-price variants (docs/research/2026-12-09-d99-convergence.md lists them before any ran).

Every variant changes only config keys: price_rounds_per_gate, zone_alpha_scale, and the experimental zone_step block
(exchange/zones.py, default off). Synthetic grid only (sim/synth_grid.py, made-up numbers); nothing from the challenge dataset.

    python -m bench.d99_explore --variants base,r40 [--cases designed,undersized] [--out runs/d99]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from bench import m2c_synth as M
from bench.runinfo import run_header
from sim import synth_grid as S

LP_DUAL_TA_USD_MWH = 30.7          # M2c report: the network LP's tA dual, designed case

# name -> (rounds per gate, extra config). Fixed in the research note (commit 3b27971) before any variant ran.
WARM, HALF, RB_OFF = {"warm_day": True}, {"shift_scale": 0.5}, {"price_rb_tau": 1.0}
VARIANTS = {
    "base": (20, {}),
    "r21": (21, {}),
    "r40": (40, {}),
    "r41": (41, {}),
    "r80": (80, {}),
    "rb_off": (20, dict(RB_OFF)),
    "x3": (20, {"zone_alpha_scale": 3.0}),
    "warm_day": (20, {"zone_step": dict(WARM)}),
    "shift_half": (20, {"zone_step": dict(HALF)}),
    "shift_off": (20, {"zone_step": {"shift_scale": 0.0}}),
    "ema": (40, {"zone_step": {"ema": 0.5}}),
    "dimin": (40, {"zone_step": {"dimin_a0": 10.0, "dimin_decay": 5.0}}),
    "combo": (20, {"zone_step": {**WARM, **HALF}, **RB_OFF}),
    # post-hoc (added after the fixed list ran; labelled as such in the note): is combo robust to the round count?
    "combo_r21": (21, {"zone_step": {**WARM, **HALF}, **RB_OFF}),
    "combo_r40": (40, {"zone_step": {**WARM, **HALF}, **RB_OFF}),
    "combo_r80": (80, {"zone_step": {**WARM, **HALF}, **RB_OFF}),
}
RAM_GATE_GB = 0.85


def free_ram_gb():
    """Free physical RAM (GB) on Windows; None elsewhere (no gate)."""
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys / 2**30
    except Exception:
        return None


def _settled_lambda_by_day(r, gates, el="tA"):
    """tA's lambda in force at settlement, max per local day ($/MWh): each step takes the final round of the last
    binding gate that priced it."""
    binding = {g["call_id"] for g in (gates or []) if g["binding"]}
    idx = {t: i for i, t in enumerate(S.iso(S.run_slice(days=2, prices="midday").ts_utc))}
    lam = {}
    for m in r["log"]:
        p = m.get("payload") or {}
        if m.get("msg_type") == "zone_price" and p.get("element") == el and p.get("final") and p["call_id"] in binding:
            i0 = idx[p["window"]["start_utc"]]
            for j, v in enumerate(p["lambda_usd_mwh"]):
                lam[i0 + j] = v
    out = {}
    for i, v in lam.items():
        d = f"day{i // S.STEPS_PER_DAY + 1}"
        out[d] = max(out.get(d, 0.0), v)
    return out


def _dc_dispatched(r, undersized):
    """DC flow of the dispatched schedule against the exchange's own limit (0.9 x rating): steps over and max excess
    MW per element. AC loading at the DC limit can sit above 90% (voltage drop), so this is kept apart from AC."""
    f = S.flows_mw(S.injections_from_run(r, list(S.run_slice(days=2, prices="midday").ids), undersized)).abs()
    rating = S.branch_table().set_index("key").rating_mva
    out = {}
    for k in S.MONITORED:
        ex = f[k].to_numpy() - 0.9 * float(rating[k])
        out[k] = {"steps_over": int((ex > 1e-6).sum()), "steps_over_100kw": int((ex > 0.1).sum()),
                  "excess_mwh": float(ex.clip(min=0).sum() * 0.25), "max_excess_mw": float(max(ex.max(), 0.0))}
    return out


def _lam_tA(r, el="tA"):
    """Per gate: tA's final-round lambda max and the max over all rounds ($/MWh)."""
    out = {}
    for m in r["log"]:
        if m["msg_type"] == "zone_price" and m["payload"]["element"] == el:
            p = m["payload"]
            g = out.setdefault(p["call_id"], {"final_max": 0.0, "max_any_round": 0.0, "rounds": 0})
            g["max_any_round"] = max(g["max_any_round"], max(p["lambda_usd_mwh"]))
            g["rounds"] = max(g["rounds"], p["round"])
            if p["final"]:
                g["final_max"] = max(p["lambda_usd_mwh"])
    return out


def _dc_excess_path(r):
    """Per gate: the exchange's own (DC) max zone excess, kW, per round, from the price log."""
    out = {}
    for x in r.get("price_log") or []:
        if x.get("closing") or "zone_max_excess_kw" not in x:
            continue
        out.setdefault(x["call_id"], []).append(round(max(x["zone_max_excess_kw"].values()), 1))
    return out


def run_one(variant, case, s, part, tmp, alone_cache):
    rounds, extra = VARIANTS[variant]
    und = case == "undersized"
    t0 = time.time()
    c = M._case(f"{case}_{variant}", s, part, tmp, rounds, undersized=und, extra_cfg=extra,
                alone=alone_cache.get(case))
    alone_cache.setdefault(case, c["_alone"])
    r = c.pop("_run")
    c.pop("_alone", None)
    c.pop("_value_with", None)
    c["variant"], c["extra_cfg"], c["wall_secs"] = variant, extra, round(time.time() - t0, 1)
    c["lambda_tA"] = _lam_tA(r)
    c["lambda_l14"] = _lam_tA(r, "l14")
    c["dc_excess_kw_by_round"] = _dc_excess_path(r)
    c["rho_by_round"] = {}
    for x in r.get("price_log") or []:
        if not x.get("closing"):
            c["rho_by_round"].setdefault(x["call_id"], []).append(x["rho"])
    c["below_alone"] = {a: v for a, v in c["value_vs_alone_usd"].items() if v < 0}
    c["settled_lambda_tA_by_day"] = _settled_lambda_by_day(r, c["gates"])
    c["settled_lambda_l14_by_day"] = _settled_lambda_by_day(r, c["gates"], "l14")
    c["dc_dispatched"] = _dc_dispatched(r, und)
    rem = c.pop("remaining_violation_mw", None) or {}
    c["ac_over_90"] = {k: {"steps_over_100kw": sum(1 for v in d.values() if v > 0.1),
                           "excess_mwh": float(sum(d.values()) * 0.25)} for k, d in rem.items()}
    return c


def row(c):
    g = c["gates"] or []
    conv = ", ".join(f"{x['rounds']}{'C' if x['converged'] else 'L'}" for x in g)
    el = "l14" if c["case"].startswith("undersized") else "tA"
    lam = ", ".join(f"{v:.1f}" for v in c[f"settled_lambda_{el}_by_day"].values())
    dc = c["dc_dispatched"]
    below = ", ".join(f"{a} {v:+.2f}" for a, v in sorted(c["below_alone"].items())) or "none"
    return (f"| {c['variant']} | {c['ac_max_pct']['tA']:.2f} | {c['steps_over_90']['tA']}, {c['steps_over_90']['tB']}, "
            f"{c['steps_over_90']['l14']} | {dc['tA']['steps_over']}, {dc['tB']['steps_over']}, {dc['l14']['steps_over']} "
            f"| {dc['tA']['max_excess_mw'] * 1000:.0f} | {dc['tA']['steps_over_100kw']} | {dc['tA']['excess_mwh']:.2f} "
            f"| {c['ac_over_90']['tA']['excess_mwh']:.2f} | {conv} | {el} {lam} | {below} |")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--variants", default="base")
    ap.add_argument("--cases", default="designed,undersized")
    ap.add_argument("--out", default="runs/d99")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="d99_"))
    s_mid = S.run_slice(days=2, prices="midday")
    part = np.arange(len(s_mid.ids))
    alone = {}
    for case in a.cases.split(","):
        for v in a.variants.split(","):
            if v not in VARIANTS:
                raise SystemExit(f"unknown variant {v}")
            ram = free_ram_gb()
            while ram is not None and ram < RAM_GATE_GB:          # CLAUDE.md: laptop jobs need >= 0.85 GB free
                print(f"waiting: free RAM {ram:.2f} GB < {RAM_GATE_GB}", flush=True)
                time.sleep(60)
                ram = free_ram_gb()
            c = run_one(v, case, s_mid, part, tmp, alone)
            res = {"header": run_header("bench/d99_explore.py", {"variant": v, "case": case,
                                                                  "rounds": VARIANTS[v][0], **VARIANTS[v][1],
                                                                  **M.BASE_CFG}), "result": c}
            (out / f"{case}_{v}.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
            print(case, row(c), f"({c['wall_secs']} s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
