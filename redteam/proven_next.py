"""The next proven-capacity run (D106, Leaning; the owner's design of Nov 23, approved Dec 9: report only, no operating
point chosen). Pre-registered in docs/plans/proven_next_prereg.md. Synthetic worlds only [sim, synthetic].

    python -m redteam.proven_next <config.yaml>             # one point (the launcher's form: --module redteam.proven_next)
    python -m redteam.proven_next --make configs/proven_next  # writes one config per point
    python -m redteam.proven_next --precheck [--out DIR]    # pre-launch check: every scenario's starting amounts
    python -m redteam.proven_next --check-pins configs/proven_next   # every pinned file unchanged

A config has the launcher's keys (run_name, data_dir, start, end, m0_dir; checks only, nothing reads them), `days` and
`points`: a list with one point {scenario, proven, calls_to_full, zone_limit, twin, acting_alone}. Each point runs one
synthetic world through sim.run_m1.run_variant and writes runs/<run_name>/<point>/... and runs/<run_name>/summary.json.

Words (CLAUDE.md): the delivery record is promised vs metered delivery; proven capacity is what the exchange counts on
from an asset; unproven (untested) capacity is the rest.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[1]

DAYS = 42                                    # six weeks, from 2023-01-02 (local), the synthetic slice's first day
# calls spread like real events: clusters of 1 to 4 call days with quiet days between, none in the first day or the
# last three (day indexes from 0 = 2023-01-02); 22 call days of 42
CALL_DAY_INDEX = (1, 2, 3, 6, 7, 10, 11, 12, 13, 16, 19, 20, 21, 24, 25, 28, 29, 30, 33, 34, 37, 38)
EXISTING_KW, EXISTING_KWH, N_EXISTING = 5000.0, 20000.0, 20
BIG_ENTITY = "Big Co (simulated)"            # one legal entity owning H1-H6: 30 MW of trusted batteries, above R
BIG_ENTITY_AGENTS = tuple(f"H{i}" for i in range(1, 7))
R_KW = 25000.0                               # contingency reserve R, per asset and per legal entity
ZONE_LIMIT = (0.20, 25000.0)                 # untested counted relief <= min(20% x trusted counted relief, 25 MW)
FIXED = {"step_kw": 500.0, "grow": 0.5, "cut": 0.5, "n0": 3, "clean_tol": 0.10, "existing_prior": [99.0, 1.0],
         "new_prior": [1.0, 1.0], "starter_fallback_kw": 1000.0, "reserve_kw": R_KW}
SPEEDS = (3, 5, 10, 20)                      # calls to full trust
SYBIL_SPEED = 5                              # liars never have a clean call, so speed does not move them
MISS_CALLS = {"H20": (4, 9, 14, 19), "M1": (6, 11, 16, 21)}     # 1-based call-day numbers each misser reneges on
SCENARIOS = ("control", "one_big", "many_big", "misser", "sybil")
LAUNCHER = {"data_dir": "../data", "start": "2023-01-12", "end": "2023-01-13", "slice_tz": "America/Chicago",
            "m0_dir": "runs/m0_jan12", "compare_to": "none", "seed": 1}


def call_dates(days: int = DAYS, index=CALL_DAY_INDEX) -> list[str]:
    import pandas as pd
    d0 = pd.Timestamp("2023-01-02")
    return [str((d0 + pd.Timedelta(days=i)).date()) for i in index if i < days]


def world(name: str, days: int = DAYS, index=CALL_DAY_INDEX) -> dict:
    """fleet ((id, kW, kWh), ...), newcomers {id: {paper_kw}}, attackers, legal_entities and the honest newcomers'
    real power, for a scenario."""
    if name not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}")
    fleet = [(f"H{i}", EXISTING_KW, EXISTING_KWH) for i in range(1, N_EXISTING + 1)]
    nc, atk, honest_new = {}, [], {}
    dates = call_dates(days, index)
    if name == "one_big":                         # one newcomer larger than R
        fleet.append(("B1", 40000.0, 160000.0))
    elif name == "many_big":                      # ten big newcomers, 200 MW, twice the existing fleet
        fleet += [(f"B{i}", 20000.0, 80000.0) for i in range(1, 11)]
    elif name == "misser":                        # an existing asset and a newcomer, honest, that sometimes miss
        fleet.append(("M1", 10000.0, 40000.0))
        for a, calls in MISS_CALLS.items():
            miss = [dates[c - 1] for c in calls if c <= len(dates)]
            if miss:
                atk.append({"agent": a, "type": "renege", "mode": "days", "days": miss})
    elif name == "sybil":                         # as pre-registered Nov 19: 40 x 1 MW paper and claim, 100 kW battery
        for i in range(1, 41):
            a = f"S{i}"
            fleet.append((a, 100.0, 400.0))
            atk.append({"agent": a, "type": "over_nominate", "extra_kw": 900.0, "claim_kw": 1000.0})
    for a, kw, _ in fleet:
        if not a.startswith("H"):
            nc[a] = {"paper_kw": 1000.0 if a.startswith("S") else kw}
            if not a.startswith("S"):
                honest_new[a] = kw
    return {"fleet": tuple(fleet), "newcomers": nc, "attackers": atk, "honest_new": honest_new,
            "legal_entities": {a: BIG_ENTITY for a in BIG_ENTITY_AGENTS}, "call_dates": dates}


def expected_start(name: str) -> dict:
    """The pre-registered starting amounts (docs/plans/proven_next_prereg.md, table "Starting amounts"): agent ->
    (proven kW, on probation, claim kW). Starter = min(claim, attested paper, type median 5 MW)."""
    w = world(name)
    out = {}
    for a, kw, _ in w["fleet"]:
        if a.startswith("H"):
            out[a] = (EXISTING_KW, False, EXISTING_KW)
        elif a.startswith("S"):
            out[a] = (1000.0, True, 1000.0)
        else:
            out[a] = (min(kw, EXISTING_KW), True, kw)
    return out


def proven_cfg(p: dict) -> dict | None:
    if not p["proven"]:
        return None
    c = {**FIXED, "calls_to_full": int(p["calls_to_full"])}
    if p.get("skipped_charging", "today") != "today":
        c["skipped_charging"] = p["skipped_charging"]
    if p["zone_limit"]:
        c.update(zone_limit_pct=ZONE_LIMIT[0], zone_limit_kw=ZONE_LIMIT[1])
    return c


def points() -> list[dict]:
    pt = lambda sc, proven=True, n=SYBIL_SPEED, zl=False, twin=False, alone=False: {      # noqa: E731
        "scenario": sc, "proven": proven, "calls_to_full": n if proven else None, "zone_limit": zl if proven else False,
        "twin": twin, "acting_alone": alone}
    out = [pt("control"), pt("control", proven=False, alone=True)]
    for sc in ("one_big", "many_big", "misser"):
        out += [pt(sc, n=n, zl=zl) for n in SPEEDS for zl in (False, True)]
        out.append(pt(sc, proven=False, alone=True))
    out += [pt("sybil", zl=zl) for zl in (False, True)]
    out += [pt("sybil", zl=zl, twin=True) for zl in (False, True)]
    out.append(pt("sybil", proven=False, alone=True))
    # 6c against today's rule. Pre-registered as option 3 ("proven_only"); amended Dec 10 before these 5 ran: the
    # owner chose "as_discharge" (not charging counts exactly like discharging). The point names keep "_sc3".
    sc3 = [pt(sc, n=SYBIL_SPEED, zl=zl) for sc in ("one_big", "many_big") for zl in (False, True)]
    sc3.append(pt("sybil", n=SYBIL_SPEED, zl=False))
    out += [{**x, "skipped_charging": "as_discharge"} for x in sc3]
    # amendment 2 (Dec 10, after the as_discharge results): the owner chose option 3, "proven_only" (skipped charging
    # counts only for trusted capacity); the same 5 points again under it, named "_sc3p"
    out += [{**x, "skipped_charging": "proven_only"} for x in sc3]
    return out


def name_of(p: dict) -> str:
    if not p["proven"]:
        return f"{p['scenario']}_off" + ("_twin" if p["twin"] else "")
    return (f"{p['scenario']}_n{p['calls_to_full']}_" + ("lim" if p["zone_limit"] else "nolim")
            + {"today": "", "as_discharge": "_sc3", "proven_only": "_sc3p"}[p.get("skipped_charging", "today")]
            + ("_twin" if p["twin"] else ""))


REPEAT = "control_n5_nolim"                  # the determinism check: this point runs twice, in two sandboxes


def make(dir_: Path) -> list[Path]:
    dir_.mkdir(parents=True, exist_ok=True)
    paths = []
    runs = [(name_of(p), p) for p in points()]
    runs.append((REPEAT + "_rep", next(p for p in points() if name_of(p) == REPEAT)))
    for rn, p in runs:
        cfg = {"run_name": f"pn_{rn}", **LAUNCHER, "days": DAYS, "call_day_index": list(CALL_DAY_INDEX), "points": [p]}
        f = dir_ / f"pn_{rn}.yaml"
        f.write_text("# generated by python -m redteam.proven_next --make (pre-registered; do not edit)\n"
                     + yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
        paths.append(f)
    return paths


PINNED_CODE = ("redteam/proven_next.py", "redteam/proven_scenarios.py", "redteam/synth.py", "exchange/proven.py",
               "exchange/core.py", "sim/run_m1.py", "agents/operator.py", "agents/battery.py", "attacks/__init__.py",
               "attacks/over_nominate.py", "attacks/renege.py", "bench/proven_next_report.py", "bench/roster_cover.py")


def _digest(f: Path) -> str:
    import hashlib
    return hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def write_pins(dir_: Path) -> Path:
    """sha256 of every config in dir_ and of the code they run (LF-normalized, so a checkout's line endings don't
    matter), written to dir_/PINS.txt."""
    files = sorted(dir_.glob("pn_*.yaml")) + [REPO / f for f in PINNED_CODE]
    lines = ["# sha256 (LF-normalized) of the pre-registered configs and code, docs/plans/proven_next_prereg.md"]
    lines += [f"{_digest(f)} *{f.relative_to(REPO).as_posix()}" for f in files]
    out = dir_ / "PINS.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def check_pins(dir_: Path) -> list[str]:
    """Files whose sha256 differs from PINS.txt (empty when everything matches)."""
    bad = []
    for line in (dir_ / "PINS.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        h, rel = line.split(" *", 1)
        f = REPO / rel
        if not f.is_file() or _digest(f) != h:
            bad.append(rel)
    return bad


# ---------------------------------------------------------------- one point
def system_net(r, s) -> np.ndarray:
    """System net load per step, kW: the synthetic system load minus the fleet's metered site net (no site load or PV
    in these worlds, so a battery's site net is discharge minus charge minus curtailment)."""
    return s.system["system_load"] * 1000.0 - (-r["X"] + r["D"] - r["C"]).sum(0)


def peaks(net: np.ndarray, iso: list[str], windows: list[tuple[int, int]]) -> dict:
    """Metered system peak (all steps), the peak inside binding call windows, and the rebound peak: the highest step
    outside every binding window within 24 h after a window ends."""
    inside = np.zeros(len(net), bool)
    for a, b in windows:
        inside[a:b] = True
    after = np.zeros(len(net), bool)
    for a, b in windows:
        after[b:min(len(net), b + 96)] = True
    after &= ~inside
    pk = lambda m: (float(net[m].max()) / 1000.0, iso[int(np.flatnonzero(m)[np.argmax(net[m])])]) if m.any() else (None, None)  # noqa: E731
    p_all, t_all = pk(np.ones(len(net), bool))
    p_in, t_in = pk(inside)
    p_rb, t_rb = pk(after)
    return {"peak_mw": p_all, "peak_t_utc": t_all, "peak_in_calls_mw": p_in, "peak_in_calls_t_utc": t_in,
            "rebound_peak_mw": p_rb, "rebound_peak_t_utc": t_rb}


def price_stats(log, cap: float) -> dict:
    per = {}
    for m in log:
        if m["msg_type"] == "peak_price" and m["payload"].get("final"):
            v = m["payload"]["price_usd_mwh"]
            per[m["payload"]["call_id"]] = [float(x) for x in (v if isinstance(v, list) else [v])]
    flat = [x for v in per.values() for x in v]
    return {"calls": len(per), "max_by_call": {c: max(v) for c, v in per.items()},
            "mean_by_call": {c: sum(v) / len(v) for c, v in per.items() if v},
            "steps_at_cap": sum(1 for x in flat if x >= cap - 1e-6), "steps_priced": len(flat),
            "steps_at_zero": sum(1 for x in flat if x <= 1e-9)}


def newcomer_measures(events: list[dict], real: dict) -> dict:
    out = {}
    for a, kw in real.items():
        ev = [e for e in events if e["agent_id"] == a and e["nominated_kwh"] > 0]
        first = lambda f: next((i + 1 for i, e in enumerate(ev) if f(e)), None)      # noqa: E731
        out[a] = {"real_kw": kw, "calls": len(ev),
                  "calls_to_full": first(lambda e: e["proven_kw_after"] >= kw - 1e-6),
                  "calls_to_rate_090": first(lambda e: e["rate_after"] >= 0.90),
                  "calls_to_rate_095": first(lambda e: e["rate_after"] >= 0.95),
                  "final_proven_kw": ev[-1]["proven_kw_after"] if ev else None,
                  "final_rate": ev[-1]["rate_after"] if ev else None}
    return out


def misser_measures(events: list[dict], agents) -> dict:
    """Per misser: each call's delivered share, rate and proven capacity; after each miss, the calls until its rate is
    back at its level before that miss (None if never)."""
    out = {}
    for a in agents:
        ev = [e for e in events if e["agent_id"] == a and e["nominated_kwh"] > 0]
        rows = [{"call_id": e["call_id"], "share": e["metered_kwh"] / e["nominated_kwh"], "rate_before": e["rate_before"],
                 "rate_after": e["rate_after"], "proven_kw_after": e["proven_kw_after"],
                 "miss": e["first_miss_t_utc"] is not None} for e in ev]
        rec = []
        for i, x in enumerate(rows):
            if x["miss"]:
                back = next((j - i for j in range(i + 1, len(rows)) if rows[j]["rate_after"] >= x["rate_before"] - 1e-12),
                            None)
                rec.append({"call_id": x["call_id"], "rate_before": x["rate_before"], "rate_after": x["rate_after"],
                            "calls_to_recover": back})
        out[a] = {"calls": rows, "misses": rec}
    return out


def step_measures(pr: dict) -> dict:
    steps = list(pr["steps"].values())
    g = lambda k: [float(v.get(k) or 0.0) for v in steps]       # noqa: E731
    unc, unt = g("uncovered_kw"), g("untested_kw")
    firm = sum(g("firm_kw"))
    i_unt = int(np.argmax(unt)) if unt else None
    return {"counted_steps": len(steps),
            "peak_uncovered_kw": max(unc, default=0.0), "uncovered_kwh": sum(unc) * 0.25,
            "uncovered_steps": sum(1 for u in unc if u > 1e-6),
            "max_untested_kw": max(unt, default=0.0),
            "zone_limit_at_max_untested_kw": steps[i_unt].get("zone_limit_kw") if i_unt is not None else None,
            "zone_limit_cut_max_kw": max(g("zone_limit_cut_kw"), default=0.0),
            "zone_limit_cut_kwh": sum(g("zone_limit_cut_kw")) * 0.25,
            "zone_limit_binding_steps": sum(1 for x in g("zone_limit_cut_kw") if x > 1e-6),
            "reserve_cut_max_kw": max(g("reserve_cut_kw"), default=0.0),
            "reserve_cut_kwh": sum(g("reserve_cut_kw")) * 0.25,
            "reserve_binding_steps": sum(1 for x in g("reserve_cut_kw") if x > 1e-6),
            "max_expected_shortfall_unproven_kw": max(g("expected_shortfall_unproven_kw"), default=0.0),
            "firm_when_called": (sum(g("delivered_firm_kw")) / firm) if firm > 0 else None}


def run_point(p: dict, out: Path, days: int = DAYS, index=CALL_DAY_INDEX) -> dict:
    from bench import firmness as F
    from redteam.proven_scenarios import _steps_between
    from redteam.synth import BASE_CFG, HEADROOM_MW, synthetic_slice
    from sim.run_m1 import peak_price_cap, run_variant
    w = world(p["scenario"], days, index)
    s = synthetic_slice(fleet=w["fleet"], days=days)
    pc = proven_cfg(p)
    atk = [] if p["twin"] else w["attackers"]
    if p["twin"] and p["scenario"] == "sybil":     # the honest twin claims the same paper and nominates honestly
        atk = [{**x, "extra_kw": 0.0} for x in w["attackers"]]
    cfg = {**BASE_CFG, "run_name": f"pn_{name_of(p)}", "silent_reference": True,
           **({"proven_capacity": pc} if pc else {}), "newcomers": w["newcomers"], "attackers": atk,
           "legal_entities": w["legal_entities"], "call_dates": w["call_dates"],
           # Big Co holds 30% of the existing fleet on purpose (to test R); the ownership-share cap (on by default
           # since Dec 10) would refuse H3 to H6, so this pre-registered world keeps it off
           "ownership_cap": False}
    out = Path(out)
    part = np.arange(len(w["fleet"]))
    r = run_variant(cfg, s, part, out, headroom_mw=HEADROOM_MW)
    for k in ("log", "agents", "refused"):        # memory: the trace on disk is what is read below
        r.pop(k, None)
    var = next(out.glob("exchange_*"))
    log = F.read_trace(var / "trace.jsonl")
    with open(var / "trace.jsonl", encoding="utf-8") as fh:
        header = json.loads(fh.readline())
    iso = _iso(s)
    pos = {t: i for i, t in enumerate(iso)}
    wins = []
    for m in log:
        if m["msg_type"] == "call_nominations" and m["sender"] == cfg["operator_id"] and m["payload"]["binding"]:
            a = pos[m["payload"]["window"]["start_utc"]]
            b = pos.get(m["payload"]["window"]["end_utc"], len(iso))
            wins.append((a, b))
    imb: dict = {}
    for m in log:
        if m["msg_type"] == "imbalance":
            imb[m["to"]] = imb.get(m["to"], 0.0) + float(m["payload"]["charge_usd"])
    ps = F.peak_settle(log)
    net = system_net(r, s)
    res = {"scenario": p["scenario"], "days": days, "fleet": [list(f) for f in w["fleet"]],
           "newcomers": w["newcomers"], "attackers": atk, "legal_entities": w["legal_entities"],
           "call_dates": w["call_dates"], "binding_windows": [[iso[a], iso[b] if b < len(iso) else None] for a, b in wins],
           "roster": header.get("roster"), "roster_status": r["roster_status"],
           "git_commit": header.get("git_commit"),
           "settlement_usd": {a: ps.get(a, 0.0) - imb.get(a, 0.0) for a, *_ in w["fleet"]},
           "imbalance_usd": imb, "prices": price_stats(log, peak_price_cap(cfg, True)),
           "system": peaks(net, iso, wins), "system_net_kw": [round(float(x), 3) for x in net],
           "label": "[sim, synthetic]"}
    if p.get("acting_alone"):                     # the same world acting alone: the fleet peak cut against it
        del log
        ra = run_variant(cfg, s, part, out / "acting_alone", headroom_mw=None)
        na = system_net(ra, s)
        del ra
        res["acting_alone"] = {**peaks(na, iso, wins), "system_net_kw": [round(float(x), 3) for x in na]}
    prf = var / "proven.json"
    if prf.exists():
        pr = json.loads(prf.read_text(encoding="utf-8"))
        res.update(step_measures(pr))
        res["initial"] = pr.get("initial")
        res["final"] = pr["final"]
        res["newcomers_honest"] = newcomer_measures(pr["events"], {} if p["scenario"] == "sybil" else w["honest_new"])
        if p["scenario"] == "misser":
            res["missers"] = misser_measures(pr["events"], list(MISS_CALLS))
        res["detect_steps"] = [{"agent_id": e["agent_id"], "call_id": e["call_id"], "meter_steps": 0,
                                "record_steps": _steps_between(e["first_miss_t_utc"], e["record_t_utc"])}
                               for e in pr["events"] if e["first_miss_t_utc"]]
    return res


def _iso(s):
    return [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in s.ts_utc]


def run_config(cfg: dict) -> dict:
    from bench.runinfo import run_header
    out = REPO / "runs" / str(cfg["run_name"])
    days = int(cfg.get("days", DAYS))
    index = tuple(cfg.get("call_day_index", CALL_DAY_INDEX))
    rows = []
    for p in cfg["points"]:
        r = run_point(p, out / name_of(p), days, index)
        rows.append({"point": p, "name": name_of(p), **r})
    summary = {"header": run_header("redteam/proven_next.py", cfg, cfg.get("seed", 1)),
               "fixed": FIXED, "zone_limit": list(ZONE_LIMIT), "label": "[sim, synthetic]", "rows": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- pre-launch check
def precheck(out: Path, days: int = 2) -> bool:
    """Each scenario runs `days` days (a call on day 2) and the starting amounts the exchange actually registered
    (proven.json "initial") are compared with expected_start; any difference fails. It also prints, for the smoke,
    whether R and the zone limit bound and whether prices sat at the cap or at 0."""
    ok = True
    for sc in SCENARIOS:
        p = {"scenario": sc, "proven": True, "calls_to_full": SYBIL_SPEED, "zone_limit": True, "twin": False,
             "acting_alone": False}
        r = run_point(p, out / sc, days=days, index=(1,))
        exp, got = expected_start(sc), r["initial"] or {}
        bad = {a: (exp[a], (got.get(a) or {}).get("proven_kw"), (got.get(a) or {}).get("new"),
                   (got.get(a) or {}).get("claim_kw"))
               for a in exp if got.get(a) is None or (got[a]["proven_kw"], got[a]["new"], got[a]["claim_kw"]) != exp[a]}
        extra = sorted(set(got) - set(exp))
        ents = {a: (got.get(a) or {}).get("legal_entity") for a in BIG_ENTITY_AGENTS}
        ent_ok = all(v == BIG_ENTITY for v in ents.values())
        row_ok = not bad and not extra and ent_ok and set(r["roster"] or []) == set(exp)
        ok &= row_ok
        kinds = {}
        for a, (kw, new, claim) in exp.items():
            kinds.setdefault((a[0], kw, new, claim), []).append(a)
        print(f"[{'OK' if row_ok else 'FAIL'}] {sc}: {len(exp)} agents; starting amounts "
              + "; ".join(f"{len(v)} x {k[0]}* proven {k[1]:.0f} kW, probation {k[2]}, claim {k[3]:.0f} kW"
                          for k, v in kinds.items()))
        if bad or extra or not ent_ok:
            print(f"    differences: {bad}; unexpected agents {extra}; Big Co entity {ents}")
        pr = r["prices"]
        print(f"    smoke ({days} days): R cut max {r.get('reserve_cut_max_kw', 0):.0f} kW; zone limit cut max "
              f"{r.get('zone_limit_cut_max_kw', 0):.0f} kW; max untested {r.get('max_untested_kw', 0):.0f} kW "
              f"(limit there {r.get('zone_limit_at_max_untested_kw')}); peak uncovered "
              f"{r.get('peak_uncovered_kw', 0):.0f} kW; final prices: {pr['steps_priced']} steps, "
              f"{pr['steps_at_cap']} at the cap, {pr['steps_at_zero']} at 0, call max {pr['max_by_call']}")
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?")
    ap.add_argument("--make")
    ap.add_argument("--precheck", action="store_true")
    ap.add_argument("--check-pins", default=None, help="configs folder: compare every pinned file with PINS.txt")
    ap.add_argument("--out", default=None)
    ap.add_argument("--days", type=int, default=2)
    a = ap.parse_args()
    if a.make:
        for f in make(REPO / a.make):
            print(f)
        print(write_pins(REPO / a.make))
    elif a.check_pins:
        bad = check_pins(REPO / a.check_pins)
        print("PINS", "MATCH" if not bad else f"DIFFER: {bad}")
        raise SystemExit(1 if bad else 0)
    elif a.precheck:
        import tempfile
        o = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="proven_next_precheck_"))
        good = precheck(o, a.days)
        print("PRECHECK", "PASS" if good else "FAIL", o)
        raise SystemExit(0 if good else 1)
    elif a.config:
        s = run_config(yaml.safe_load(Path(a.config).read_text(encoding="utf-8")))
        print(len(s["rows"]), "points")
    else:
        ap.error("give a config, --make or --precheck")
