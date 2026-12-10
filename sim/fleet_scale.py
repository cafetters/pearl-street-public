"""Fleet scaling (owner, Dec 10; off by default): a run at scale k has k x the 80 recorded sites.

Config key `fleet_scale` (absent: nothing changes, the same Slice object and config come back):

    fleet_scale: {k: 5, seed: 11}          # optional: load_jitter, pv_jitter, battery_jitter, phase_steps

Copy 0 is the recorded fleet, unchanged. Copies 1..k-1 repeat every recorded site with seeded variations, each site
drawing its own factors (docs/plans/fleet_scale_plan.md):
  load x U(1 - load_jitter, 1 + load_jitter) (also peak_kw); pv and recorded curtailment x U(1 - pv_jitter, ...);
  battery power, energy and recorded battery power x U(1 - battery_jitter, ...) (SOC % and SOH unchanged, so the
  recorded SOC path stays feasible); load, pv and curtailment shifted circularly by an integer in
  [-phase_steps, phase_steps] steps (the slice must be whole local days, so the wrap joins midnight to midnight);
  POI x max(1, pv factor, battery factor), never tighter than the original; pnet = pv - curt + bess - load.
A copy's id is `<id>_R<rr>`; asset id, legal entity and metering attestations derive from the id.

The system is scaled as k copies of the region: system_load_k = k x (system_load - recorded agents' load) + every
site's load; net_load_dispatched the same way. Prices stay as recorded (exogenous). The operator's headroom and
layer are k x the configured values (`scaled_config`); the convergence tolerance and every price-mode setting stay
as configured.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from sim.data import Slice

KEY = "fleet_scale"
EFFECTIVE = "fleet_scale_effective"
DEFAULTS = {"seed": 1, "load_jitter": 0.10, "pv_jitter": 0.10, "battery_jitter": 0.15, "phase_steps": 2}
ALLOWED = {"k", *DEFAULTS}
# settings copy-sites would break, or that need per-agent data the copies don't have: refused with fleet_scale
REFUSED = ("dc_deferral", "dc_joint", "daily_energy", "llm_strategy", "attackers", "newcomers", "legal_entities",
           "proven_capacity", "pf_check", "dc_declare_tighter")
MAX_K = 20


def setting(cfg: dict) -> dict | None:
    """The validated fleet_scale block with defaults filled in, or None when the key is absent. Fails closed on a bad
    value or a setting fleet scaling doesn't support."""
    if KEY not in cfg:
        return None
    fs = cfg[KEY]
    if not isinstance(fs, dict) or "k" not in fs:
        raise ValueError("fleet_scale must be a mapping with k (and optionally seed, load_jitter, pv_jitter, "
                         "battery_jitter, phase_steps)")
    bad = set(fs) - ALLOWED
    if bad:
        raise ValueError(f"fleet_scale: unknown keys {sorted(bad)}")
    out = {**DEFAULTS, **fs}
    k = out["k"]
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= MAX_K:
        raise ValueError(f"fleet_scale.k must be a whole number from 1 to {MAX_K}, not {k!r}")
    for j in ("load_jitter", "pv_jitter", "battery_jitter"):
        v = out[j]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < 0.5:
            raise ValueError(f"fleet_scale.{j} must be a number in [0, 0.5), not {v!r}")
    for j in ("seed", "phase_steps"):
        v = out[j]
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"fleet_scale.{j} must be a whole number >= 0, not {v!r}")
    on = [key for key in REFUSED if cfg.get(key)]
    if cfg.get("warmup_days"):
        on.append("warmup_days")
    if cfg.get("data_centers") not in (None, "battery"):
        on.append("data_centers")
    if cfg.get("peak_steps", "all") != "all":
        on.append("peak_steps (D57's controllable ceiling is built for 80 agents)")
    if cfg.get("agents", "all") != "all":
        on.append("agents (must be all)")
    if on:
        raise ValueError(f"fleet_scale is not built with {on}")
    return out


def replica_id(aid, r: int) -> str:
    return f"{aid}_R{r:02d}"


def draws(n: int, r: int, fs: dict) -> dict[str, np.ndarray]:
    """Copy r's per-site factors and shifts, from its own seeded stream (copy r's draws don't depend on k)."""
    rng = np.random.default_rng([int(fs["seed"]), int(r)])
    u = lambda w: rng.uniform(1.0 - w, 1.0 + w, n)       # noqa: E731
    f_load, f_pv, f_bat = u(fs["load_jitter"]), u(fs["pv_jitter"]), u(fs["battery_jitter"])
    shift = rng.integers(-fs["phase_steps"], fs["phase_steps"] + 1, n)
    return {"load": f_load, "pv": f_pv, "bat": f_bat, "shift": shift}


def _whole_days(s: Slice, tz: str) -> None:
    loc = s.ts_utc.tz_convert(tz)
    steps_day = round(24 / s.dt_h)
    if loc[0].hour or loc[0].minute or len(loc) % steps_day:
        raise ValueError("fleet_scale's phase shift needs a slice of whole local days starting at midnight")


def scale_slice(s: Slice, fs: dict | None, tz: str = "America/Chicago") -> Slice:
    """The slice at fleet scale fs["k"]. None or k == 1: the same object back."""
    if fs is None or fs["k"] == 1:
        return s
    if fs["phase_steps"]:
        _whole_days(s, tz)
    k, (n, T) = fs["k"], s.shape
    a = s.agent
    pv0 = np.nan_to_num(a["pv"])
    agent = {key: [v] for key, v in a.items()}
    metas, ids = [s.meta], [s.ids]
    for r in range(1, k):
        d = draws(n, r, fs)
        roll = lambda x: np.stack([np.roll(x[i], int(d["shift"][i])) for i in range(n)])     # noqa: E731
        load = roll(a["load"]) * d["load"][:, None]
        pv = roll(pv0) * d["pv"][:, None]
        curt = roll(a["curt"]) * d["pv"][:, None]
        bess = a["bess"] * d["bat"][:, None]
        new = {"load": load, "pv": pv, "curt": curt, "bess": bess, "soc": a["soc"].copy(), "soh": a["soh"].copy(),
               "pnet": pv - curt + bess - load}
        if set(new) != set(a):
            raise ValueError(f"fleet_scale: slice agent keys {sorted(a)} are not the ones it knows")
        for key in a:
            agent[key].append(new[key])
        m = s.meta.copy()
        m["entity_id"] = [replica_id(x, r) for x in s.meta["entity_id"]]
        m["bess_power_kw"] = s.meta["bess_power_kw"].to_numpy() * d["bat"]
        m["bess_energy_kwh"] = s.meta["bess_energy_kwh"].to_numpy() * d["bat"]
        m["poi_limit_kw"] = s.meta["poi_limit_kw"].to_numpy() * np.maximum(1.0, np.maximum(d["pv"], d["bat"]))
        m["peak_kw"] = s.meta["peak_kw"].to_numpy() * d["load"]
        metas.append(m)
        ids.append(np.array([replica_id(x, r) for x in s.ids]))
    agent = {key: np.concatenate(v, axis=0) for key, v in agent.items()}
    all_ids = np.concatenate(ids)
    if len(set(all_ids.tolist())) != len(all_ids):
        raise ValueError("fleet_scale: duplicate agent ids")
    system = dict(s.system)
    rec_load_mw = a["load"].sum(0) / 1000.0
    new_load_mw = agent["load"].sum(0) / 1000.0
    sl = k * (s.system["system_load"] - rec_load_mw) + new_load_mw
    system["system_load"] = sl
    if "net_disp" in system:
        extra = agent["pv"][n:] - agent["curt"][n:] + agent["bess"][n:]
        system["net_disp"] = s.system["net_disp"] + (sl - s.system["system_load"]) - extra.sum(0) / 1000.0
    meta = pd.concat(metas, ignore_index=True)
    return replace(s, ids=all_ids, agent=agent, system=system, meta=meta)


def scaled_config(cfg: dict, fs: dict | None, s0: Slice, s: Slice) -> dict:
    """cfg with the operator scaled (headroom_mw and layer_mw x k) and the effective values recorded under
    fleet_scale_effective. None: cfg unchanged (the same object)."""
    if fs is None:
        return cfg
    k = fs["k"]
    h = cfg["headroom_mw"]
    hs = [x * k for x in h] if isinstance(h, list) else h * k
    p0 = float(np.sum(s0.meta["bess_power_kw"]))
    eff = {"k": k, "agents": int(len(s.ids)), "agents_recorded": int(len(s0.ids)), "seed": fs["seed"],
           "jitter": {j: fs[j] for j in ("load_jitter", "pv_jitter", "battery_jitter", "phase_steps")},
           "headroom_mw_config": h, "headroom_mw": hs,
           "layer_mw_config": cfg["layer_mw"], "layer_mw": cfg["layer_mw"] * k,
           "registered_power_ratio": float(np.sum(s.meta["bess_power_kw"])) / p0 if p0 else None,
           "background": "system load outside the fleet x k; prices as recorded",
           "operator": "headroom and layer x k; convergence tolerance and price-mode settings as configured"}
    return {**cfg, "headroom_mw": hs, "layer_mw": cfg["layer_mw"] * k, EFFECTIVE: eff}


def apply(cfg: dict, s: Slice, tz: str = "America/Chicago") -> tuple[dict, Slice]:
    """(cfg, slice) at the config's fleet scale. Without fleet_scale: both returned unchanged (same objects)."""
    fs = setting(cfg)
    if fs is None:
        return cfg, s
    s1 = scale_slice(s, fs, tz)
    return scaled_config(cfg, fs, s, s1), s1


def m0_for_run(cfg: dict, m0: dict | None, n_agents: int, path) -> tuple[dict | None, str | None]:
    """(the M0 ceiling a run may use, a note). With fleet_scale, a ceiling built for another number of agents is
    dropped with a note, so share of ceiling and gap share are left out rather than computed against the wrong fleet.
    Without fleet_scale: (m0, None), unchanged."""
    if KEY not in cfg or m0 is None or m0.get("slice", {}).get("agents") == n_agents:
        return m0, None
    return None, (f"no M0 ceiling at this fleet size: {path} has {m0.get('slice', {}).get('agents')} agents, the run "
                  f"{n_agents}; share of ceiling and gap share are left out")


def check_run(cfg: dict, s: Slice) -> None:
    """run_variant's guard: a config with fleet_scale must come with its scaled slice (entry points that call
    run_variant directly don't scale)."""
    if KEY not in cfg:
        return
    eff = cfg.get(EFFECTIVE)
    if not isinstance(eff, dict) or int(eff.get("agents", -1)) != len(s.ids):
        raise ValueError("fleet_scale: this entry point does not scale the slice (apply sim.fleet_scale.apply "
                         "first)")
