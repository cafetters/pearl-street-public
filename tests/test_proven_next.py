"""The next proven-capacity run's building blocks (owner, Nov 23 design; Dec 9 approval; D106 Leaning). Each is off
unless a config sets it, so every existing run is unchanged. Hand-built inputs and tiny synthetic worlds only
[sim, synthetic].

- growth tied to metered delivery: `calls_to_full` N, a clean call grows proven capacity by the call's metered peak / N;
- one zone-wide hard limit on untested counted relief: min(pct x trusted counted relief, a hard kW limit);
- the run record keeps each agent's starting state (the pre-launch check reads it);
- an over-nominator can claim its paper in its register (the sybil world as pre-registered);
- a reneger on a list of days (an honest asset that sometimes misses);
- legal entities shared by several agents (one entity's assets summing above R);
- binding calls only on listed local dates (calls spread like real events).
"""
import math

import numpy as np
import pandas as pd
import pytest

from exchange import proven as P

CFG = P.Config(step_kw=500.0, grow=0.5, cut=0.5, clean_tol=0.10, n0=3, new_prior=(1.0, 1.0),
               existing_prior=(99.0, 1.0), starter_fallback_kw=1000.0, budget_kw=None, reserve_kw=25000.0)


# ---------------------------------------------------------------- growth tied to metered delivery
@pytest.mark.parametrize("n", [3, 5, 10, 20])
def test_growth_with_calls_to_full_reaches_the_metered_peak_within_n_clean_calls(n):
    """A 20 MW newcomer at a 5 MW starter: each clean call adds its metered peak / N, never past the metered peak, so
    it reaches 20 MW in ceil(15 / (20 / N)) clean calls (at most N)."""
    from dataclasses import replace
    cfg = replace(CFG, calls_to_full=n)
    s = P.initial(False, 0.0, 20000.0, 20000.0, 5000.0, cfg)
    assert s.proven_kw == 5000.0
    calls = 0
    while s.proven_kw < 20000.0 - 1e-6:
        s = P.update(s, nominated_kwh=1000.0, metered_kwh=1000.0, metered_peak_kw=20000.0, cfg=cfg)
        calls += 1
        assert calls <= n
    assert calls == math.ceil(15000.0 / (20000.0 / n))
    s2 = P.update(s, 1000.0, 1000.0, 20000.0, cfg)
    assert s2.proven_kw == 20000.0                              # never past the metered peak


def test_growth_with_calls_to_full_never_passes_this_calls_metered_peak():
    from dataclasses import replace
    cfg = replace(CFG, calls_to_full=3)
    s = P.State(proven_kw=1000.0, alpha=1.0, beta=1.0, new=True, clean_calls=0)
    s = P.update(s, 100.0, 100.0, metered_peak_kw=1500.0, cfg=cfg)
    assert s.proven_kw == pytest.approx(1500.0)                  # 1000 + 1500 / 3 = 1500, the metered peak
    s = P.update(s, 100.0, 100.0, metered_peak_kw=1200.0, cfg=cfg)
    assert s.proven_kw == pytest.approx(1500.0)                  # a lower peak never cuts it on a clean call


def test_without_calls_to_full_growth_stays_grow_times_step():
    s = P.State(proven_kw=1000.0, alpha=1.0, beta=1.0, new=True, clean_calls=0)
    s = P.update(s, 100.0, 100.0, metered_peak_kw=9000.0, cfg=CFG)
    assert s.proven_kw == pytest.approx(1250.0)                  # 0.5 x 500


def test_old_configs_load_unchanged_and_new_keys_are_optional():
    old = {"step_kw": 100.0, "grow": 0.5, "cut": 0.5, "n0": 3, "clean_tol": 0.10, "existing_prior": [99.0, 1.0],
           "starter_fallback_kw": 1000.0, "new_prior": [1.0, 1.0], "budget_kw": 1000.0, "reserve_kw": 5000.0}
    c = P.Config.from_dict(old)
    assert c.budget_kw == 1000.0 and c.calls_to_full is None and c.zone_limit_pct is None and c.zone_limit_kw is None
    new = {k: v for k, v in old.items() if k != "budget_kw"}
    c2 = P.Config.from_dict({**new, "calls_to_full": 5, "zone_limit_pct": 0.2, "zone_limit_kw": 25000.0})
    assert c2.budget_kw is None and c2.calls_to_full == 5 and c2.zone_limit_pct == 0.2 and c2.zone_limit_kw == 25000.0
    assert P.portfolio_scale({"a": 5000.0}, {"a": 0.5}, None) == 1.0          # no budget: B off
    with pytest.raises(ValueError):
        P.Config.from_dict({**new, "zone_limit_pct": 0.2})                    # both halves of the limit, or neither
    with pytest.raises(ValueError):
        P.Config.from_dict({**new, "calls_to_full": 0})


# ---------------------------------------------------------------- the zone-wide hard limit on untested relief
def test_zone_limit_caps_untested_counted_relief_at_the_lower_of_the_share_and_the_hard_limit():
    unproven = {"a": 6000.0, "b": 4000.0}
    # trusted counted relief 40 MW: 20% is 8 MW, under the 25 MW hard limit; untested 10 MW is scaled to 8 MW
    k = P.zone_limit_scale(unproven, 40000.0, 0.20, 25000.0)
    assert k == pytest.approx(0.8)
    assert sum(v * k for v in unproven.values()) == pytest.approx(8000.0)
    # trusted 200 MW: 20% is 40 MW, so the 25 MW hard limit binds on 30 MW untested
    assert P.zone_limit_scale({"a": 30000.0}, 200000.0, 0.20, 25000.0) == pytest.approx(25000.0 / 30000.0)
    # under the limit: no change (exactly 1.0, so nothing is rescaled)
    assert P.zone_limit_scale({"a": 1000.0}, 200000.0, 0.20, 25000.0) == 1.0
    # no trusted relief: the share is 0, so untested relief counts 0
    assert P.zone_limit_scale({"a": 1000.0}, 0.0, 0.20, 25000.0) == 0.0
    assert P.zone_limit_scale({}, 0.0, 0.20, 25000.0) == 1.0


# ---------------------------------------------------------------- the reneger on a list of days
def test_reneger_days_mode_reneges_only_on_its_listed_days():
    from attacks.renege import Reneger

    class Inner:
        nom = np.array([1.0, 1.0, np.nan, 1.0])
    r = Reneger(Inner(), mode="days", days=["2023-01-03", "2023-01-05"],
                local_dates=["2023-01-02", "2023-01-03", "2023-01-03", "2023-01-05"])
    assert [r._reneges(k) for k in range(4)] == [False, True, False, True]
    with pytest.raises(ValueError):
        Reneger(Inner(), mode="days", local_dates=["2023-01-02"])


# ---------------------------------------------------------------- binding calls only on listed dates
def _op(call_dates=None, days=4):
    from agents.operator import GridOperator
    ts = pd.date_range("2023-01-02 06:00", periods=96 * days, freq="15min", tz="UTC")
    iso = list(ts.strftime("%Y-%m-%dT%H:%M:%SZ"))
    end = (ts[-1] + pd.Timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return GridOperator("OP", iso, end, ts.tz_convert("America/Chicago"), "run", "SYS", headroom_kw=500,
                        layer_kw=50, price_cap=500, post_hour=9, gate_lead_steps=4, rounds="info", nominations=True,
                        price_mode=True, nomination_span="operating_day", info_hour=12,
                        **({"call_dates": call_dates} if call_dates is not None else {}))


def test_operator_calls_only_on_listed_dates():
    every = _op()
    assert all(d["calls"] for d in every.days)
    some = _op(call_dates=["2023-01-03", "2023-01-05"])
    loc = pd.date_range("2023-01-02 06:00", periods=96 * 4, freq="15min", tz="UTC").tz_convert("America/Chicago")
    dates = [str(loc[d["steps"][0]].date()) for d in some.days]
    called = [dt for dt, d in zip(dates, some.days) if d["calls"]]
    assert called == ["2023-01-03", "2023-01-05"]
    assert all(b for d in some.days for _, _, b in d["calls"][-1:])          # each called day ends with a binding call
    steps = some.price_round_steps()
    assert len([1 for _, b in steps.values() if b]) == 2
    with pytest.raises(ValueError):
        _op(call_dates=["2023-02-30"])


# ---------------------------------------------------------------- run-level pieces, tiny synthetic worlds
PC = {"step_kw": 500.0, "grow": 0.5, "cut": 0.5, "n0": 3, "clean_tol": 0.10, "new_prior": [1.0, 1.0],
      "existing_prior": [99.0, 1.0], "starter_fallback_kw": 1000.0, "reserve_kw": 25000.0}


def _run(tmp_path, fleet, extra, days=1):
    from bench import firmness as F
    from redteam.synth import BASE_CFG, HEADROOM_MW, synthetic_slice
    from sim.run_m1 import run_variant
    import json
    s = synthetic_slice(fleet=fleet, days=days)
    cfg = {**BASE_CFG, "run_name": "pn", "silent_reference": True, **extra}
    r = run_variant(cfg, s, np.arange(len(fleet)), tmp_path, headroom_mw=HEADROOM_MW)
    var = next(tmp_path.glob("exchange_*"))
    pr = json.loads((var / "proven.json").read_text(encoding="utf-8")) if (var / "proven.json").exists() else None
    return r, F.read_trace(var / "trace.jsonl"), pr


def test_sybil_claiming_its_paper_starts_at_its_paper_and_the_record_keeps_every_starting_state(tmp_path):
    """The Nov 23 correction: a sybil with 1 MW paper and a 100 kW battery must start at 1 MW (min(claim, paper,
    type median)), which needs its register to claim the paper. The run record lists every agent's starting state."""
    fleet = (("H1", 5000.0, 20000.0), ("H2", 5000.0, 20000.0), ("S1", 100.0, 400.0))
    extra = {"proven_capacity": PC, "newcomers": {"S1": {"paper_kw": 1000.0}},
             "attackers": [{"agent": "S1", "type": "over_nominate", "extra_kw": 900.0, "claim_kw": 1000.0}]}
    r, log, pr = _run(tmp_path, fleet, extra)
    reg = [m for m in log if m["msg_type"] == "register" and m["sender"] == "S1"]
    assert reg and reg[0]["payload"]["mandate"]["max_kw"] == 1000.0
    assert pr["initial"]["S1"]["proven_kw"] == 1000.0 and pr["initial"]["S1"]["new"]
    assert pr["initial"]["H1"]["proven_kw"] == 5000.0 and not pr["initial"]["H1"]["new"]
    assert set(pr["initial"]) == {"H1", "H2", "S1"}


def test_shared_legal_entity_reaches_the_exchange_and_the_metering_attestation(tmp_path):
    fleet = (("H1", 5000.0, 20000.0), ("H2", 5000.0, 20000.0), ("H3", 5000.0, 20000.0))
    extra = {"proven_capacity": PC, "legal_entities": {"H1": "Big Co (simulated)", "H2": "Big Co (simulated)"},
             "ownership_cap": False}     # Big Co holds 67% of this 15 MW zone; the cap (on by default) would refuse H2
    r, log, pr = _run(tmp_path, fleet, extra)
    assert r["roster_status"] == {"H1": "active", "H2": "active", "H3": "active"}       # D69 rule 6 accepted both
    ent = {m["sender"]: m["payload"]["legal_entity"] for m in log if m["msg_type"] == "register"}
    assert ent["H1"] == ent["H2"] == "Big Co (simulated)" and ent["H3"] != ent["H1"]
    own = {m["payload"]["agent_id"]: m["payload"]["owner"] for m in log if m["msg_type"] == "asset_limits"}
    assert own["H1"] == own["H2"] == "Big Co (simulated)"


def test_zone_limit_holds_untested_counted_relief_under_the_limit_at_every_step(tmp_path):
    """Four 1 MW sybils (100 kW batteries) next to two trusted 5 MW batteries; the zone limit is 20% of the trusted
    counted relief, at most 500 kW. Every recorded step keeps untested counted relief within the limit in force."""
    fleet = (("H1", 5000.0, 20000.0), ("H2", 5000.0, 20000.0)) + tuple((f"S{i}", 100.0, 400.0) for i in range(1, 5))
    nc = {f"S{i}": {"paper_kw": 1000.0} for i in range(1, 5)}
    atk = [{"agent": f"S{i}", "type": "over_nominate", "extra_kw": 900.0, "claim_kw": 1000.0} for i in range(1, 5)]
    lim = {**PC, "zone_limit_pct": 0.20, "zone_limit_kw": 500.0}
    r, log, pr = _run(tmp_path / "on", fleet, {"proven_capacity": lim, "newcomers": nc, "attackers": atk})
    steps = list(pr["steps"].values())
    assert steps
    assert all(v["untested_kw"] <= v["zone_limit_kw"] + 1e-6 for v in steps)
    assert max(v["zone_limit_cut_kw"] for v in steps) > 0                   # it binds somewhere
    assert all(v["zone_limit_kw"] <= 500.0 + 1e-9 for v in steps)
    r2, log2, pr2 = _run(tmp_path / "off", fleet, {"proven_capacity": PC, "newcomers": nc, "attackers": atk})
    assert max(v["untested_kw"] for v in pr2["steps"].values()) > 500.0      # without the limit it is above
    assert all(v["zone_limit_kw"] is None for v in pr2["steps"].values())


def test_calls_on_listed_dates_only_in_a_run(tmp_path):
    fleet = (("H1", 5000.0, 20000.0), ("H2", 5000.0, 20000.0))
    r, log, pr = _run(tmp_path, fleet, {"proven_capacity": PC, "call_dates": ["2023-01-03"]}, days=3)
    calls = [m["payload"] for m in log if m["msg_type"] == "call_nominations" and m["payload"]["binding"]
             and m["sender"] == "GRID_OP"]
    # the call for Jan 3 (local) is made on Jan 2 and its window runs to the end of Jan 3 (operating_day span)
    assert len(calls) == 1 and calls[0]["window"]["end_utc"] == "2023-01-04T06:00:00Z"
    assert calls[0]["window"]["start_utc"] >= "2023-01-02T06:00:00Z"


# ---------------------------------------------------------------- 6c option 3: skipped charging only for proven capacity
def test_skipped_charging_counts_only_up_to_proven_capacity_with_proven_only():
    """Relief = export above idle + skipped charging (idle - reference). Today the ceiling counts all skipped charging
    plus proven + step of export. With skipped_charging "proven_only" the skipped part counts only up to proven
    capacity: a 40 MW newcomer proven at 5 MW, whose reference charges at 40 MW, counts at most 5 + 5 + 0.5 MW, not
    40 + 5 + 0.5; a liar at proven 0 counts only the step of export."""
    from dataclasses import replace
    s = P.State(proven_kw=5000.0, alpha=1.0, beta=1.0, new=True, clean_calls=0)
    assert P.ceilings(ref_kw=-40000.0, idle_kw=0.0, s=s, cfg=CFG) == (45500.0, 45000.0)          # today
    c3 = replace(CFG, skipped_charging="proven_only")
    assert P.ceilings(ref_kw=-40000.0, idle_kw=0.0, s=s, cfg=c3) == (10500.0, 10000.0)
    liar = P.State(proven_kw=0.0, alpha=1.0, beta=3.0, new=True, clean_calls=0)
    assert P.ceilings(ref_kw=-1000.0, idle_kw=0.0, s=liar, cfg=c3) == (500.0, 0.0)
    # a trusted asset whose reference charges at most at its power: unchanged
    t = P.State(proven_kw=5000.0, alpha=99.0, beta=1.0, new=False, clean_calls=0, trusted=True, seen_kw=5000.0)
    for ref in (-5000.0, -2000.0, 0.0, 3000.0):
        assert P.ceilings(ref, 0.0, t, c3) == P.ceilings(ref, 0.0, t, CFG)
    assert P.Config.from_dict({**PC, "skipped_charging": "proven_only"}).skipped_charging == "proven_only"
    assert P.Config.from_dict(PC).skipped_charging == "today"
    with pytest.raises(ValueError):
        P.Config.from_dict({**PC, "skipped_charging": "never"})


# ---------------------------------------------------------------- 6c, the owner's choice (Dec 10): skipped charging as discharge
def _old_ceilings(ref_kw, idle_kw, s, cfg):
    """The two rules exactly as they were before "as_discharge" was added (copied from exchange/proven.py at b293e05)."""
    if cfg.skipped_charging == "proven_only":
        skip = min(idle_kw - ref_kw, s.proven_kw)
        return (max(0.0, s.proven_kw + cfg.step_kw + skip), max(0.0, s.proven_kw + skip))
    return (max(0.0, idle_kw + s.proven_kw + cfg.step_kw - ref_kw), max(0.0, idle_kw + s.proven_kw - ref_kw))


_GRID_REF = (-40000.0, -20000.0, -5000.0, -1000.0, -0.5, 0.0, 0.5, 1000.0, 5000.0, 30000.0)
_GRID_IDLE = (-3000.0, 0.0, 2000.0)
_GRID_PROVEN = (0.0, 1000.0, 5000.0, 25000.0)


def test_today_and_proven_only_ceilings_are_unchanged_by_the_new_option():
    from dataclasses import replace
    for rule in ("today", "proven_only"):
        cfg = replace(CFG, skipped_charging=rule)
        for pk in _GRID_PROVEN:
            s = P.State(proven_kw=pk, alpha=1.0, beta=1.0, new=True, clean_calls=0)
            for ref in _GRID_REF:
                for idle in _GRID_IDLE:
                    assert P.ceilings(ref, idle, s, cfg) == _old_ceilings(ref, idle, s, cfg), (rule, pk, ref, idle)


def test_skipped_charging_as_discharge_counts_relief_from_either_source_only_up_to_proven_plus_step():
    """Not charging counts exactly like discharging: export above idle and skipped charging together count at most
    proven + step (firm: proven). The 40 MW newcomer proven at 5 MW, whose reference charges at 40 MW, counts at most
    5.5 MW (today 45.5 MW, option 3 10.5 MW); a trusted 5 MW battery whose reference charges at 5 MW counts 5.5 MW,
    not 10.5 MW (unlike option 3, assets with meter history are affected); where the reference does not charge
    (ref >= idle) nothing changes; it is never looser than today's rule or option 3."""
    from dataclasses import replace
    ad = replace(CFG, skipped_charging="as_discharge")
    po = replace(CFG, skipped_charging="proven_only")
    s = P.State(proven_kw=5000.0, alpha=1.0, beta=1.0, new=True, clean_calls=0)
    assert P.ceilings(ref_kw=-40000.0, idle_kw=0.0, s=s, cfg=ad) == (5500.0, 5000.0)
    t = P.State(proven_kw=5000.0, alpha=99.0, beta=1.0, new=False, clean_calls=0, trusted=True, seen_kw=5000.0)
    assert P.ceilings(-5000.0, 0.0, t, ad) == (5500.0, 5000.0)
    assert P.ceilings(-5000.0, 0.0, t, CFG) == (10500.0, 10000.0)
    liar = P.State(proven_kw=0.0, alpha=1.0, beta=3.0, new=True, clean_calls=0)
    assert P.ceilings(-1000.0, 0.0, liar, ad) == (500.0, 0.0)
    for pk in _GRID_PROVEN:
        s = P.State(proven_kw=pk, alpha=1.0, beta=1.0, new=True, clean_calls=0)
        for ref in _GRID_REF:
            for idle in _GRID_IDLE:
                got = P.ceilings(ref, idle, s, ad)
                today, opt3 = P.ceilings(ref, idle, s, CFG), P.ceilings(ref, idle, s, po)
                assert got[0] <= pk + CFG.step_kw and got[1] <= pk
                assert got[0] <= today[0] and got[1] <= today[1]
                assert got[0] <= opt3[0] and got[1] <= opt3[1]
                if ref >= idle:
                    assert got == today
                assert got == (max(0.0, pk + CFG.step_kw + min(idle - ref, 0.0)), max(0.0, pk + min(idle - ref, 0.0)))


def test_skipped_charging_as_discharge_is_set_from_the_run_config():
    from redteam import proven_next as N
    assert P.Config.from_dict({**PC, "skipped_charging": "as_discharge"}).skipped_charging == "as_discharge"
    assert P.Config.from_dict({**PC, "skipped_charging": "proven_only"}).skipped_charging == "proven_only"
    p = {"scenario": "one_big", "proven": True, "calls_to_full": 5, "zone_limit": False, "twin": False,
         "acting_alone": False, "skipped_charging": "as_discharge"}
    assert N.proven_cfg(p)["skipped_charging"] == "as_discharge"
    assert P.Config.from_dict(N.proven_cfg(p)).skipped_charging == "as_discharge"
    assert N.name_of(p) == "one_big_n5_nolim_sc3"
    assert N.name_of({**p, "skipped_charging": "today"}) == "one_big_n5_nolim"
    sc3 = [x for x in N.points() if N.name_of(x).endswith("_sc3")]
    assert len(sc3) == 5 and all(x["skipped_charging"] == "as_discharge" for x in sc3)
    # amendment 2: the same 5 points under option 3 ("proven_only"), named _sc3p
    assert N.name_of({**p, "skipped_charging": "proven_only"}) == "one_big_n5_nolim_sc3p"
    sc3p = [x for x in N.points() if N.name_of(x).endswith("_sc3p")]
    assert len(sc3p) == 5 and all(x["skipped_charging"] == "proven_only" for x in sc3p)
    assert sorted(N.name_of(x)[:-1] for x in sc3p) == sorted(N.name_of(x) for x in sc3)
    assert len({N.name_of(x) for x in N.points()}) == len(N.points())          # no two points share a name
