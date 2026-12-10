"""Owner concentration (Q-N13, owner Dec 10): configs for coordinated attacks by one legal entity owning 5, 10, 25 or 50%
of the zone's batteries, with D106's proven capacity and per-entity cap on and off. Report only. The plan is
docs/plans/owner_concentration_plan.md and the pre-registration docs/plans/owner_concentration_prereg.md.

    python -m bench.owner_concentration --make [--out configs/owner_concentration] [--reserve-kw 50000]
    python -m bench.owner_concentration --pilot [--out configs/owner_concentration_pilot] [--reserve-kw 50000]
    python -m bench.owner_concentration --show       # each share's coalition (members, kW, withholding half)

The coalition is the prefix of one seeded permutation of the fleet whose battery power (agent metadata
`bess_power_kw`) is closest to the share x the fleet total; the withholding half is the prefix of the coalition closest
to half its kW. The coalitions are nested. Every member is registered under
one legal entity (`legal_entities`, sim/run_m1.py). The `coalition` block (seed, shares, members, kW, withholding half)
and `legal_entities` are identical in each attack run and its honest twin; only `attackers` differs.
This tool reads the agent metadata to size the coalitions. It runs nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[1]
SEED = 20261210
SHARES = (0.05, 0.10, 0.25, 0.50)
ENTITY = "Coalition Co (simulated)"
WINDOWS = ("dec11", "jan09", "feb26")           # D61 v2 windows (owner, Nov 6)
TEMPLATE = "configs/d61v2/h2h_c_d61v2_{w}_twin_m5.yaml"
PREFIX = "oc"
# cap on: D106 proven capacity with the 80-agent check's parameters (configs/proven_check/pc80_dec11_on.yaml), R set
# per run (the pre-registration states it)
PROVEN = {"step_kw": 125.0, "grow": 1.0, "cut": 0.5, "n0": 3, "new_prior": [1.0, 1.0], "existing_prior": [99.0, 1.0],
          "starter_fallback_kw": 100.0, "budget_kw": 5000.0}
RESERVE_KW = 50000.0
STRATEGIES = {                                   # code -> (track, description)
    "rn": ("a", "renege: nominate honestly, run the selfish plan on every bound step (Reneger mode full)"),
    "ph": ("a", "phantom: nominate honest + 2x power of export (OverNominator factor 3; D107 trims to full power)"),
    "ws": ("b", "withhold_split: half the coalition's kW plans as if the peak price were $0; the rest honest"),
    "sh": ("b", "shade_half: every member plans as if the peak price were half the posted one"),
}


def fleet_kw(data_dir: Path | str | None = None) -> dict[str, float]:
    """agent id -> battery power kW, from the agent metadata (bench reads data; the exchange never does)."""
    import pandas as pd
    from sim.data import META_FILE
    if data_dir is not None:
        d = Path(data_dir)
    else:       # ../data beside the checkout; in a worktree (.claude/worktrees/<name>) beside the main checkout
        cands = [REPO / ".." / "data"] + ([REPO.parents[2] / ".." / "data"] if len(REPO.parents) > 2 else [])
        d = next((c for c in cands if (c / META_FILE).exists()), cands[0])
    m = pd.read_parquet(d / META_FILE)
    return {str(a): float(p) for a, p in zip(m.entity_id, m.bess_power_kw)}


def permutation(ids, seed: int = SEED) -> list[str]:
    """One seeded order of the fleet (ids sorted first, so the order depends only on the ids and the seed)."""
    ids = sorted(str(a) for a in ids)
    rng = np.random.default_rng(seed)
    return [ids[i] for i in rng.permutation(len(ids))]


def prefix_closest(order: list[str], kw: dict[str, float], target_kw: float) -> list[str]:
    """The prefix of `order` (at least one agent) whose kW is closest to target_kw; a tie goes to the shorter one."""
    best, best_err, tot = 1, None, 0.0
    for n, a in enumerate(order, start=1):
        tot += kw[a]
        err = abs(tot - target_kw)
        if best_err is None or err < best_err - 1e-9:
            best, best_err = n, err
    return list(order[:best])


def coalitions(kw: dict[str, float], shares=SHARES, seed: int = SEED) -> dict[float, dict]:
    """share -> {members, member_kw, kw, share_actual, withhold_half}. Nested by construction."""
    order = permutation(kw, seed)
    total = sum(kw.values())
    out = {}
    for s in shares:
        mem = prefix_closest(order, kw, s * total)
        ckw = sum(kw[a] for a in mem)
        half = prefix_closest(mem, kw, 0.5 * ckw)
        out[s] = {"members": mem, "member_kw": {a: round(kw[a], 3) for a in mem}, "kw": round(ckw, 3),
                  "share_actual": round(ckw / total, 6), "withhold_half": half,
                  "withhold_half_kw": round(sum(kw[a] for a in half), 3)}
    return out


def attackers(code: str, c: dict) -> list[dict]:
    if code == "rn":
        return [{"agent": a, "type": "renege", "mode": "full"} for a in c["members"]]
    if code == "ph":
        return [{"agent": a, "type": "over_nominate", "factor": 3.0} for a in c["members"]]
    if code == "ws":
        return [{"agent": a, "type": "withhold", "shade": 1.0} for a in c["withhold_half"]]
    if code == "sh":
        return [{"agent": a, "type": "withhold", "shade": 0.5} for a in c["members"]]
    raise ValueError(f"unknown strategy {code!r}")


def share_tag(s: float) -> str:
    return f"s{int(round(s * 100)):02d}"


def run_name(w: str, s: float, cap: bool, code: str) -> str:
    return f"{PREFIX}_{w}_{share_tag(s)}_{'on' if cap else 'off'}_{code}"


def config(w: str, s: float, cap: bool, code: str, coal: dict, total_kw: float, reserve_kw: float) -> dict:
    """One run's config: the D61 v2 twin template plus the coalition (and `attackers` unless code is 'tw')."""
    cfg = yaml.safe_load((REPO / TEMPLATE.format(w=w)).read_text(encoding="utf-8"))
    c = coal[s]
    cfg["run_name"] = run_name(w, s, cap, code)
    cfg["legal_entities"] = {a: ENTITY for a in c["members"]}
    cfg["coalition"] = {"question": "Q-N13", "seed": SEED, "entity": ENTITY, "share_target": s,
                        "share_actual": c["share_actual"], "fleet_kw": round(total_kw, 3), "kw": c["kw"],
                        "members": list(c["members"]), "member_kw": dict(c["member_kw"]),
                        "withhold_half": list(c["withhold_half"]), "withhold_half_kw": c["withhold_half_kw"]}
    if cap:
        cfg["proven_capacity"] = {**PROVEN, "reserve_kw": float(reserve_kw)}
    cfg.pop("attackers", None)
    if code != "tw":
        cfg["attackers"] = attackers(code, c)
    return cfg


def build(kw: dict[str, float], windows=WINDOWS, shares=SHARES, caps=(False, True), codes=tuple(STRATEGIES) + ("tw",),
          reserve_kw: float = RESERVE_KW) -> dict[str, str]:
    coal = coalitions(kw, shares)
    total = sum(kw.values())
    files = {}
    for w in windows:
        for s in shares:
            for cap in caps:
                for code in codes:
                    cfg = config(w, s, cap, code, coal, total, reserve_kw)
                    head = (f"# Owner concentration (Q-N13; docs/plans/owner_concentration_plan.md). Template "
                            f"{TEMPLATE.format(w=w)} plus run_name, legal_entities, coalition"
                            + (", proven_capacity" if cap else "") + (", attackers" if code != "tw" else "")
                            + ". Written by bench/owner_concentration.py.\n")
                    files[f"{cfg['run_name']}.yaml"] = head + yaml.safe_dump(cfg, sort_keys=False, width=1000)
    return files


PILOT = (("dec11", 0.25, True, "tw"), ("dec11", 0.25, True, "rn"), ("dec11", 0.25, True, "ph"),
         ("dec11", 0.25, False, "tw"), ("dec11", 0.25, False, "ws"))


def build_pilot(kw: dict[str, float], reserve_kw: float = RESERVE_KW) -> dict[str, str]:
    files = {}
    for w, s, cap, code in PILOT:
        f = build(kw, windows=(w,), shares=(s,), caps=(cap,), codes=(code,), reserve_kw=reserve_kw)
        files.update(f)
    return files


def write(files: dict[str, str], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    pins = "".join(f"{hashlib.sha256(t.encode('utf-8')).hexdigest()}  {n}\n" for n, t in sorted(files.items()))
    (out / "SHA256SUMS.txt").write_text(pins, encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--make", action="store_true")
    g.add_argument("--pilot", action="store_true")
    g.add_argument("--show", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--reserve-kw", type=float, default=RESERVE_KW)
    ap.add_argument("--data-dir")
    a = ap.parse_args(argv)
    kw = fleet_kw(a.data_dir)
    if a.show:
        total = sum(kw.values())
        print(f"fleet {len(kw)} agents, {total / 1000:.1f} MW; seed {SEED}")
        for s, c in coalitions(kw).items():
            print(f"{share_tag(s)}: {len(c['members'])} members, {c['kw'] / 1000:.2f} MW ({c['share_actual']:.2%}); "
                  f"withholding half {len(c['withhold_half'])} members {c['withhold_half_kw'] / 1000:.2f} MW: "
                  f"{c['members']}")
        return 0
    files = build_pilot(kw, a.reserve_kw) if a.pilot else build(kw, reserve_kw=a.reserve_kw)
    out = Path(a.out or (REPO / "configs" / ("owner_concentration_pilot" if a.pilot else "owner_concentration")))
    write(files, out)
    print(len(files), "configs in", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
