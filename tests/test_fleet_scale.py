"""Fleet scaling (owner, Dec 10; sim/fleet_scale.py, off by default): k x the fleet from seeded copies of the recorded
sites, with unique ids, a system scaled as k copies of the region, and the operator's headroom x k. Every rule here
is enforced in code [sim, synthetic]."""
import numpy as np
import pandas as pd
import pytest

import sim.run_m1 as R
from exchange import messages as M
from redteam.synth import BASE_CFG, synthetic_slice
from sim import fleet_scale as F
from sim.data import Slice


def site_slice(days: int = 1) -> Slice:
    """Three sites with load, PV, curtailment and recorded battery power, one Central day from local midnight."""
    s = synthetic_slice(days=days)
    n, T = s.shape
    hour = np.asarray(s.ts_utc.tz_convert("America/Chicago").hour)
    rng = np.random.default_rng(0)
    load = 50 + 20 * rng.random((n, T)) + 30 * np.exp(-((hour - 19) ** 2) / 4)
    pv = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None) * np.array([[80.0], [40.0], [20.0]])
    curt = 0.1 * pv
    bess = 10 * np.sin(np.arange(T) / 8.0)[None, :] * np.ones((n, 1))
    agent = {**s.agent, "load": load, "pv": pv, "curt": curt, "bess": bess, "pnet": pv - curt + bess - load}
    sys_load = s.system["system_load"] + load.sum(0) / 1000.0
    system = {**s.system, "system_load": sys_load,
              "net_disp": sys_load - (pv - curt + bess).sum(0) / 1000.0}
    meta = s.meta.copy()
    meta["poi_limit_kw"] = [500.0, 300.0, 100.0]
    meta["peak_kw"] = [100.0, 90.0, 80.0]
    return Slice(s.ids, s.ts_utc, s.dt_h, agent, system, meta)


def cfg(**fs):
    return {**BASE_CFG, "headroom_mw": [0.5], "agents": "all", **({"fleet_scale": fs} if fs else {})}


# ---- off by default ----
def test_without_the_key_config_and_slice_come_back_unchanged():
    s, c = site_slice(), cfg()
    c2, s2 = F.apply(c, s)
    assert c2 is c and s2 is s and F.setting(c) is None
    F.check_run(c, s)                                   # no key: nothing to check


def test_k1_keeps_the_slice_and_records_the_effective_values():
    s = site_slice()
    c2, s2 = F.apply(cfg(k=1), s)
    assert s2 is s
    eff = c2[F.EFFECTIVE]
    assert eff["k"] == 1 and eff["agents"] == 3 and c2["headroom_mw"] == [0.5] and eff["registered_power_ratio"] == 1.0


# ---- copies ----
def test_copy_zero_is_the_recorded_fleet_and_copies_have_unique_valid_ids():
    s = site_slice()
    c2, s2 = F.apply(cfg(k=4, seed=3), s)
    assert s2.shape == (12, s.shape[1])
    for key, v in s.agent.items():
        assert np.array_equal(s2.agent[key][:3], v)
    assert list(s2.ids[:3]) == list(s.ids)
    assert list(s2.ids[3:6]) == ["A_R01", "B_R01", "C_R01"] and s2.ids[-1] == "C_R03"
    assert len(set(s2.ids)) == 12 and list(s2.meta["entity_id"]) == list(s2.ids)
    assert all(M.ID_RE.fullmatch(str(x)) for x in s2.ids)
    assert pd.DataFrame.equals(s2.meta.iloc[:3].reset_index(drop=True), s.meta.reset_index(drop=True))
    assert c2[F.EFFECTIVE]["agents"] == 12


def test_copy_factors_stay_in_their_ranges_and_keep_each_site_consistent():
    s = site_slice()
    fs = F.setting(cfg(k=6, seed=5))
    s2 = F.scale_slice(s, fs)
    n = 3
    for r in range(1, 6):
        d = F.draws(n, r, fs)
        rows = slice(r * n, (r + 1) * n)
        assert np.all(np.abs(d["load"] - 1) <= 0.10) and np.all(np.abs(d["pv"] - 1) <= 0.10)
        assert np.all(np.abs(d["bat"] - 1) <= 0.15) and np.all(np.abs(d["shift"]) <= 2)
        m = s2.meta.iloc[rows]
        f_p = m.bess_power_kw.to_numpy() / s.meta.bess_power_kw.to_numpy()
        f_e = m.bess_energy_kwh.to_numpy() / s.meta.bess_energy_kwh.to_numpy()
        assert np.allclose(f_p, d["bat"]) and np.allclose(f_e, d["bat"])          # same duration
        assert np.allclose(s2.agent["bess"][rows], s.agent["bess"] * d["bat"][:, None])
        assert np.array_equal(s2.agent["soc"][rows], s.agent["soc"]) and np.array_equal(s2.agent["soh"][rows],
                                                                                       s.agent["soh"])
        assert np.all(m.poi_limit_kw.to_numpy() >= s.meta.poi_limit_kw.to_numpy())    # never tighter
        for i in range(n):
            sh = int(d["shift"][i])
            assert np.allclose(s2.agent["load"][r * n + i], np.roll(s.agent["load"][i], sh) * d["load"][i])
            assert np.allclose(s2.agent["pv"][r * n + i], np.roll(s.agent["pv"][i], sh) * d["pv"][i])
            assert np.allclose(s2.agent["curt"][r * n + i], np.roll(s.agent["curt"][i], sh) * d["pv"][i])
    a = s2.agent
    assert np.allclose(a["pnet"][n:], a["pv"][n:] - a["curt"][n:] + a["bess"][n:] - a["load"][n:])
    assert np.all(a["curt"] <= a["pv"] + 1e-9)


def test_the_system_is_k_copies_of_the_region_and_prices_stay_recorded():
    s = site_slice()
    k = 5
    s2 = F.scale_slice(s, F.setting(cfg(k=k)))
    bg = s.system["system_load"] - s.agent["load"].sum(0) / 1000.0
    assert np.allclose(s2.system["system_load"], k * bg + s2.agent["load"].sum(0) / 1000.0)
    a = s2.agent
    assert np.allclose(s2.system["net_disp"], s2.system["system_load"] - (a["pv"] - a["curt"] + a["bess"]).sum(0) / 1000.0)
    for key in ("price_rt", "price_da", "bg_load_scale"):
        assert np.array_equal(s2.system[key], s.system[key])


def test_draws_are_seeded_and_a_copy_does_not_depend_on_k():
    s = site_slice()
    a3 = F.scale_slice(s, F.setting(cfg(k=3, seed=7)))
    b3 = F.scale_slice(s, F.setting(cfg(k=3, seed=7)))
    a2 = F.scale_slice(s, F.setting(cfg(k=2, seed=7)))
    c3 = F.scale_slice(s, F.setting(cfg(k=3, seed=8)))
    for key in a3.agent:
        assert np.array_equal(a3.agent[key], b3.agent[key])
        assert np.array_equal(a3.agent[key][:6], a2.agent[key])
    assert not np.array_equal(a3.agent["load"][3:], c3.agent["load"][3:])


def test_operator_headroom_and_layer_scale_with_k():
    s = site_slice()
    c2, s2 = F.apply({**cfg(k=10), "headroom_mw": 100, "layer_mw": 25}, s)
    eff = c2[F.EFFECTIVE]
    assert c2["headroom_mw"] == 1000 and c2["layer_mw"] == 250
    assert eff["headroom_mw_config"] == 100 and eff["layer_mw_config"] == 25
    assert eff["registered_power_ratio"] == pytest.approx(s2.meta.bess_power_kw.sum() / s.meta.bess_power_kw.sum())
    c3, _ = F.apply(cfg(k=3), s)
    assert c3["headroom_mw"] == [1.5]
    for key in ("price_tol_excess_mw", "price_rounds_per_gate", "price_tol_dual_usd_mwh"):
        assert c3.get(key) == cfg().get(key)


# ---- fails closed ----
@pytest.mark.parametrize("extra", [{"warmup_days": 1}, {"attackers": [{"agent": "A", "type": "x"}]},
                                   {"agents": ["A", "B"]}, {"data_centers": "deferral"}, {"dc_deferral": True},
                                   {"daily_energy": True}, {"llm_strategy": {"chooser": "fixed"}},
                                   {"legal_entities": {"A": "X"}}, {"proven_capacity": {"x": 1}},
                                   {"newcomers": {"A": {}}}, {"pf_check": True}, {"peak_steps": "controllable"}])
def test_unsupported_settings_are_refused(extra):
    with pytest.raises(ValueError, match="fleet_scale is not built"):
        F.setting({**cfg(k=2), **extra})


@pytest.mark.parametrize("fs", [{"k": 0}, {"k": 2.0}, {"k": True}, {"k": 21}, {"seed": 1}, {"k": 2, "x": 1},
                                {"k": 2, "load_jitter": 0.6}, {"k": 2, "phase_steps": -1}])
def test_bad_fleet_scale_values_are_refused(fs):
    with pytest.raises(ValueError):
        F.setting({**cfg(), "fleet_scale": fs})


def test_phase_shift_needs_whole_local_days():
    s = site_slice()
    cut = Slice(s.ids, s.ts_utc[4:], s.dt_h, {k: v[:, 4:] for k, v in s.agent.items()},
                {k: v[4:] for k, v in s.system.items()}, s.meta)
    with pytest.raises(ValueError, match="whole local days"):
        F.scale_slice(cut, F.setting(cfg(k=2)))
    F.scale_slice(cut, F.setting(cfg(k=2, phase_steps=0)))      # no shift: no need


def test_a_scaled_run_never_uses_another_fleet_sizes_ceiling():
    m80 = {"slice": {"agents": 80}, "ceiling_15min": {"peak_min_mw": 1.0}}
    assert F.m0_for_run(cfg(), m80, 400, "p") == (m80, None)                 # no key: unchanged
    m, note = F.m0_for_run(cfg(k=5), m80, 400, "p")
    assert m is None and "no M0 ceiling at this fleet size" in note
    m400 = {"slice": {"agents": 400}}
    assert F.m0_for_run(cfg(k=5), m400, 400, "p") == (m400, None)
    assert F.m0_for_run(cfg(k=5), None, 400, "p") == (None, None)


def test_run_variant_refuses_a_fleet_scale_config_without_its_scaled_slice(tmp_path):
    with pytest.raises(ValueError, match="does not scale the slice"):
        R.run_variant(cfg(k=2), site_slice(), np.arange(3), tmp_path, headroom_mw=1.0)


# ---- a scaled run: every copy registers under its own identity ----
def test_a_scaled_price_mode_run_registers_every_copy_with_its_own_identity(tmp_path):
    c2, s2 = F.apply({**cfg(k=2, seed=4), "price_rounds_per_gate": 3}, site_slice())
    r = R.run_variant(c2, s2, np.arange(6), tmp_path, headroom_mw=c2["headroom_mw"][0])
    assert r["header"]["roster"] == list(s2.ids)
    assert set(r["roster_status"].values()) == {"active"}
    regs = [m for m in r["log"] if m["msg_type"] == "register"]
    lims = [m["payload"] for m in r["log"] if m["msg_type"] == "asset_limits"]
    assert sorted(m["sender"] for m in regs) == sorted(s2.ids)
    assets = [x["asset_id"] for m in regs for x in m["payload"]["assets"]]
    entities = [m["payload"]["legal_entity"] for m in regs]
    assert len(set(assets)) == 6 and len(set(entities)) == 6
    assert sorted((p["agent_id"], p["owner"], p["asset_id"]) for p in lims) == sorted(
        (m["sender"], m["payload"]["legal_entity"], m["payload"]["assets"][0]["asset_id"]) for m in regs)
    assert not [m for m in r["log"] if m["msg_type"] == "reject"]
    assert any(m["msg_type"] == "nominate" and m["sender"] == "A_R01" for m in r["log"])
    assert r["header"]["config"][F.EFFECTIVE]


# ---- the report reads the roster from the run header ----
def _summary(by_agent, roster=("A", "B"), status=None):
    h = {"roster": list(roster), **({"roster_status": status} if status else {})}
    return {"header": h, "agents": len(roster), "selfish": {"peak_mw": 10.0},
            "exchange_by_headroom_mw": {"0.5": {"net_harm": {"by_agent_usd": by_agent, "agents_harmed": 0},
                                                "price_mode": {"gates": [], "rounds_per_gate_cap": 30}}}}


def test_report_fails_a_run_whose_check_misses_a_roster_agent(tmp_path):
    import json
    from bench import fleet_scale_report as FR
    cases = {"ok": _summary({"A": 0.0, "B": 0.0}), "miss": _summary({"A": 0.0}),
             "exc": _summary({"A": 0.0}, status={"A": "active", "B": "excluded: never registered"}),
             "none": _summary({"A": 0.0}, roster=())}
    for name, summ in cases.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "summary.json").write_text(json.dumps(summ))
    assert FR.row(tmp_path / "ok")["roster"]["status"] == "ok"
    assert FR.row(tmp_path / "miss")["roster"]["missing"] == ["B (headroom 0.5)"]
    r = FR.row(tmp_path / "exc")["roster"]
    assert r["status"] == "ok" and r["excluded"] == {"B": "excluded: never registered"}
    assert FR.row(tmp_path / "none")["roster"]["status"] == "FAIL_roster"
    assert FR.main([str(tmp_path / "ok"), str(tmp_path / "miss")]) == 1
