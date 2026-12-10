"""D99 option (b) (exploration, Dec 10; report only; docs/plans/d99_option_b_plan.md): the exchange solves for the zone
prices directly. Off unless the Exchange gets `zone_lp`; absent, nothing here is imported or run.

Per price round, over a call's steps, for the zone members only: a network-constrained relief LP on 1p's battery model
(D56: power, usable energy with capacity = usable / 0.8 and a 10-90% band, a stand-in one-way efficiency), the members'
latest nominations, and the public value of energy (day-ahead price plus the current system peak price). Its row duals
are the zone prices `lambda_k,t`; its schedule is each member's prox centre in the `b_centre` variant.

Unlike exchange/zones.py this module is not plain Python: it needs numpy and scipy (HiGHS), imported inside solve()
so that a run without `zone_lp` never loads them. No file reads (exchange/ rule): every input is passed in.

Units: kW and kWh for assets, MW for flows, $/MWh for prices; dt in hours.

    members  [{"asset", "rows": {k: ptdf}, "p_kw", "cap_kwh", "s0_kwh", "base_kw": [..], "nom_kw": [..]}]
             base_kw: site net with the battery idle (+ = export); nom_kw: the latest nominated site net
    elements [{"key", "limit_mw", "base_mw": [..], "cap_usd_mwh"}]   base_mw: flow from everything that is not an
             exchange asset (signed, from -> to), as in zones.Element
    value    [..] $/MWh per step: what one MWh exported at that step is worth to a member (DA + peak price)

Rows per element k and step t (two-sided |flow| <= limit, each with a slack priced at c_k per MWh):
    flow_kt = base_kt + sum_a ptdf_ka x (base_a,t + d_a,t - c_a,t) / 1000
    flow_kt - sp_kt <= limit_k        -flow_kt - sn_kt <= limit_k
Dynamics: s_t = s_{t-1} + eta c_t dt - d_t dt / eta, s_{-1} = s0, band [0.1, 0.9] x cap.
Objective ($): sum_t,a [-value_t (d - c) + wear d + reg (e+ + e-)] x dt / 1000 + terminal x short_a
               + sum_k,t c_k x dt x (sp + sn)
with (d - c) - (nom - base) = e+ - e- (a tie-break toward the nominations) and s_end + short_a >= s_term_a (the energy
the nominated plan ends with under the same model; soft).
lambda_kt ($/MWh) = the binding row's dual / dt, at most c_k; direction = +1 for the upper row, -1 for the lower.
"""
from __future__ import annotations

import time

ETA = 0.95                 # 1p's stand-in one-way efficiency (sim/reference.py ETA_REF); not registered
BAND = (0.1, 0.9)          # 1p's energy window, of capacity = usable / 0.8
REG_USD_MWH = 0.01         # tie-break toward the nominations
KEYS = {"da_usd_mwh", "wear_usd_mwh", "centre", "eta", "reg_usd_mwh"}


def check(cfg: dict) -> dict:
    """Validate the Exchange's zone_lp input; returns a plain dict with defaults filled."""
    if not isinstance(cfg, dict):
        raise ValueError("zone_lp must be a dict")
    bad = set(cfg) - KEYS
    if bad:
        raise ValueError(f"zone_lp: unknown keys {sorted(bad)}")
    da = cfg.get("da_usd_mwh")
    if not isinstance(da, dict) or not da:
        raise ValueError("zone_lp.da_usd_mwh must map step times to $/MWh")
    out = {"da_usd_mwh": {str(t): float(v) for t, v in da.items()},
           "wear_usd_mwh": float(cfg["wear_usd_mwh"]) if "wear_usd_mwh" in cfg else None,
           "centre": cfg.get("centre", True), "eta": float(cfg.get("eta", ETA)),
           "reg_usd_mwh": float(cfg.get("reg_usd_mwh", REG_USD_MWH))}
    if out["wear_usd_mwh"] is None or not out["wear_usd_mwh"] >= 0:
        raise ValueError("zone_lp.wear_usd_mwh (the stand-in wear, $/MWh discharged) is required and >= 0")
    if not isinstance(out["centre"], bool):                 # strict: 1 == True in Python
        raise ValueError("zone_lp.centre must be true or false")
    if not 0 < out["eta"] <= 1:
        raise ValueError("zone_lp.eta must be in (0, 1]")
    if not out["reg_usd_mwh"] >= 0:
        raise ValueError("zone_lp.reg_usd_mwh must be >= 0")
    if any(v != v or abs(v) == float("inf") for v in out["da_usd_mwh"].values()):
        raise ValueError("zone_lp.da_usd_mwh must be finite")
    return out


def model_energy(s0: float, net_kw, dt: float, eta: float, lo: float, hi: float) -> float:
    """Energy (kWh) after a battery net export path under the model (clipped to the band each step)."""
    s = s0
    for b in net_kw:
        s += (eta * max(-b, 0.0) - max(b, 0.0) / eta) * dt
        s = min(hi, max(lo, s))
    return s


def solve(members: list, elements: list, value: list, dt: float, wear: float, eta: float = ETA,
          reg: float = REG_USD_MWH) -> dict:
    """One relief LP. Returns {"lam": {k: [$/MWh]}, "dir": {k: [+1/-1/0]}, "site_kw": {asset: [site net]},
    "flow_mw": {k: [..]}, "slack_mw": {k: [..]}, "status", "secs", "obj"}. Raises on a solver failure (fail
    closed)."""
    import numpy as np
    import scipy.sparse as sp
    from scipy.optimize import linprog

    t0 = time.time()
    L = len(value)
    na, nk = len(members), len(elements)
    if L == 0 or na == 0 or nk == 0:
        raise ValueError("zone_lp: nothing to solve (no steps, members or elements)")
    val = np.asarray(value, float)
    # per member block: c, d, s, ep, em (5L) + short (1); then per element: sp, sn (2L)
    nb = 5 * L + 1
    nx = na * nb + nk * 2 * L
    lb, ub, cost = np.zeros(nx), np.full(nx, np.inf), np.zeros(nx)
    K = dt / 1000.0
    eq_r, eq_c, eq_v, beq = [], [], [], []
    ub_r, ub_c, ub_v, bub = [], [], [], []
    row = 0
    s_term, lohi = [], []
    for a, m in enumerate(members):
        o = a * nb
        P, cap = float(m["p_kw"]), float(m["cap_kwh"])
        ea, wa = float(m.get("eta", eta)), float(m.get("wear", wear))   # an accepted offer report, else the stand-ins
        lo, hi = BAND[0] * cap, BAND[1] * cap
        s0 = min(hi, max(lo, float(m["s0_kwh"])))
        base, nom = np.asarray(m["base_kw"], float), np.asarray(m["nom_kw"], float)
        if base.shape != (L,) or nom.shape != (L,):
            raise ValueError(f"zone_lp: {m['asset']}: base_kw and nom_kw need one value per step")
        bnom = nom - base
        st = model_energy(s0, bnom, dt, ea, lo, hi)
        s_term.append(st)
        lohi.append((lo, hi))
        ub[o:o + L] = P                        # charge
        ub[o + L:o + 2 * L] = P                # discharge
        lb[o + 2 * L:o + 3 * L], ub[o + 2 * L:o + 3 * L] = lo, hi
        cost[o:o + L] = val * K                # charging costs the value of energy
        cost[o + L:o + 2 * L] = (-val + wa) * K
        cost[o + 3 * L:o + 5 * L] = reg * K
        cost[o + 5 * L] = (max(float(val.max()), 0.0) + wa) / ea / 1000.0   # $/kWh short of s_term
        for t in range(L):
            # dynamics: s_t - s_{t-1} - eta dt c_t + dt/eta d_t = 0 (t = 0: = s0)
            eq_r += [row] * 3
            eq_c += [o + 2 * L + t, o + t, o + L + t]
            eq_v += [1.0, -ea * dt, dt / ea]
            if t > 0:
                eq_r.append(row)
                eq_c.append(o + 2 * L + t - 1)
                eq_v.append(-1.0)
            beq.append(s0 if t == 0 else 0.0)
            row += 1
            # deviation: d - c - ep + em = bnom
            eq_r += [row] * 4
            eq_c += [o + L + t, o + t, o + 3 * L + t, o + 4 * L + t]
            eq_v += [1.0, -1.0, -1.0, 1.0]
            beq.append(float(bnom[t]))
            row += 1
    nrow_eq = row
    row = 0
    # terminal: -s_end - short <= -s_term
    for a in range(na):
        o = a * nb
        ub_r += [row, row]
        ub_c += [o + 3 * L - 1, o + 5 * L]
        ub_v += [-1.0, -1.0]
        bub.append(-s_term[a])
        row += 1
    elem_rows = {}
    so = na * nb
    for k, e in enumerate(elements):
        base_mw = np.asarray(e["base_mw"], float)
        if base_mw.shape != (L,):
            raise ValueError(f"zone_lp: {e['key']}: base_mw needs one value per step")
        lim = float(e["limit_mw"])
        cost[so + 2 * k * L:so + (2 * k + 2) * L] = float(e["cap_usd_mwh"]) * dt
        const = base_mw.copy()
        for a, m in enumerate(members):
            r = float(m["rows"].get(e["key"], 0.0))
            if r:
                const = const + r * np.asarray(m["base_kw"], float) / 1000.0
        rows_up, rows_dn = [], []
        for side, sgn in (("up", 1.0), ("dn", -1.0)):
            for t in range(L):
                for a, m in enumerate(members):
                    r = float(m["rows"].get(e["key"], 0.0))
                    if r:
                        o = a * nb
                        ub_r += [row, row]
                        ub_c += [o + L + t, o + t]
                        ub_v += [sgn * r / 1000.0, -sgn * r / 1000.0]
                ub_r.append(row)
                ub_c.append(so + (2 * k + (0 if side == "up" else 1)) * L + t)
                ub_v.append(-1.0)
                bub.append(lim - sgn * float(const[t]))
                (rows_up if side == "up" else rows_dn).append(row)
                row += 1
        elem_rows[e["key"]] = (rows_up, rows_dn, const)
    Aeq = sp.csr_matrix((eq_v, (eq_r, eq_c)), shape=(nrow_eq, nx))
    Aub = sp.csr_matrix((ub_v, (ub_r, ub_c)), shape=(row, nx))
    res = linprog(cost, A_ub=Aub, b_ub=np.asarray(bub), A_eq=Aeq, b_eq=np.asarray(beq),
                  bounds=np.c_[lb, ub], method="highs")
    if res.status != 0:
        raise RuntimeError(f"zone_lp: solver failed: {res.message}")
    x = res.x
    marg = -np.asarray(res.ineqlin.marginals)          # >= 0 for <= rows in a minimization
    out = {"lam": {}, "dir": {}, "site_kw": {}, "flow_mw": {}, "slack_mw": {}, "status": int(res.status),
           "obj": float(res.fun), "s_term_kwh": {}}
    for a, m in enumerate(members):
        o = a * nb
        c, d = x[o:o + L], x[o + L:o + 2 * L]
        out["site_kw"][m["asset"]] = [float(v) for v in np.asarray(m["base_kw"], float) + d - c]
        out["s_term_kwh"][m["asset"]] = float(s_term[a])
    for k, e in enumerate(elements):
        rows_up, rows_dn, const = elem_rows[e["key"]]
        flow = const.copy()
        for a, m in enumerate(members):
            r = float(m["rows"].get(e["key"], 0.0))
            if r:
                o = a * nb
                flow = flow + r * (x[o + L:o + 2 * L] - x[o:o + L]) / 1000.0
        up, dn = marg[rows_up] / dt, marg[rows_dn] / dt
        cap = float(e["cap_usd_mwh"])
        lam = np.minimum(cap, np.maximum(up, dn))
        lam = np.where(lam > 1e-9, lam, 0.0)
        dirs = np.where(up >= dn, 1.0, -1.0)
        dirs = np.where(lam > 0, dirs, np.sign(flow))
        sl = x[so + 2 * k * L:so + (2 * k + 1) * L] + x[so + (2 * k + 1) * L:so + (2 * k + 2) * L]
        out["lam"][e["key"]] = [float(v) for v in lam]
        out["dir"][e["key"]] = [float(v) for v in dirs]
        out["flow_mw"][e["key"]] = [float(v) for v in flow]
        out["slack_mw"][e["key"]] = [float(v) for v in sl]
    out["secs"] = time.time() - t0
    return out
