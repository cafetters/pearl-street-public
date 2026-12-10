"""D99 option (b) exploration (Dec 10; report only; docs/plans/d99_option_b_plan.md): the exchange solves a relief LP
on 1p's battery model each price round and publishes its duals as lambda_k (`zone_lp`, off unless set).

LP: the dual equals the hand-computed cost of relief; it saturates at the zone cap in an undersized case with the
slack reported; the lower row (reversed flow) gives direction -1; no overload means lambda 0 and the nominations kept;
the terminal row keeps the energy the nominated plan ends with; overlapping zones price jointly.
Exchange: absent means no config key and no zone_centre; zone_lp needs grid_zones and excludes zone_step; a round's
lambda is the LP's; zone_centre goes to holders only and moves each member to the LP schedule; missing inputs fail
closed. Agent: zone_centre replaces the per-element shift. Run: a 1-day synthetic run with zone_lp replays from its
trace and lowers the worst overload against acting alone."""
import json

import numpy as np
import pytest

from exchange import messages as M
from exchange import zone_lp as ZL
from tests.test_m2c_exchange import ZONES, Z, _zone_msgs
from tests.test_price_mode import DEADLINE, K, ROUND_T, STEPS, WIN

L8 = 8


def _member(asset="B", rows=None, p=1000.0, cap=5000.0, s0=2500.0, nom=None, base=None, L=L8):
    return {"asset": asset, "rows": rows or {"k": -1.0}, "p_kw": p, "cap_kwh": cap, "s0_kwh": s0,
            "base_kw": list(base or [0.0] * L), "nom_kw": list(nom or [0.0] * L)}


def _elem(base, key="k", limit=1.0, cap=300.0):
    return {"key": key, "limit_mw": limit, "base_mw": list(base), "cap_usd_mwh": cap}


# ---- the LP ----
def test_dual_equals_the_cost_of_relief_for_one_battery():
    r = ZL.solve([_member()], [_elem([0.5] * 6 + [1.5, 0.5])], [40.0] * L8, 1.0, 10.0)
    eta, reg = ZL.ETA, ZL.REG_USD_MWH
    # discharge 1 MWh more at the overload (earns 40, pays wear 10) and buy back 1/eta^2 MWh at 40; the tie-break
    # costs reg on both legs
    want = 40.0 / eta ** 2 - 40.0 + 10.0 + reg * (1.0 + 1.0 / eta ** 2)
    assert r["lam"]["k"][6] == pytest.approx(want, abs=1e-6)
    assert all(v == 0.0 for i, v in enumerate(r["lam"]["k"]) if i != 6)
    assert r["dir"]["k"][6] == 1.0
    assert r["flow_mw"]["k"][6] == pytest.approx(1.0, abs=1e-9)
    assert max(r["slack_mw"]["k"]) == 0.0


def test_undersized_dual_saturates_at_the_cap_and_the_slack_is_reported():
    r = ZL.solve([_member()], [_elem([0.5] * 6 + [2.5, 0.5], cap=300.0)], [40.0] * L8, 1.0, 10.0)
    assert r["lam"]["k"][6] == pytest.approx(300.0)
    assert r["slack_mw"]["k"][6] == pytest.approx(0.5, abs=1e-9)                # 1.5 MW over, 1 MW of battery
    assert max(r["lam"]["k"]) <= 300.0


def test_reversed_flow_binds_the_lower_row_and_gives_direction_minus_one():
    r = ZL.solve([_member()], [_elem([-0.5] * 6 + [-1.5, -0.5])], [40.0] * L8, 1.0, 10.0)
    assert r["lam"]["k"][6] > 0 and r["dir"]["k"][6] == -1.0
    assert r["flow_mw"]["k"][6] == pytest.approx(-1.0, abs=1e-9)                # the battery charges to relieve


def test_no_overload_means_zero_lambda_and_the_nominations_kept():
    r = ZL.solve([_member()], [_elem([0.2] * L8)], [40.0] * L8, 1.0, 10.0)
    assert r["lam"]["k"] == [0.0] * L8
    assert r["site_kw"]["B"] == pytest.approx([0.0] * L8, abs=1e-6)


def test_the_model_redispatches_a_nominated_cycle_it_finds_unprofitable():
    """Documented risk (plan section 5, model mismatch): the LP optimises 1p's model, not the agent's own, so a
    nominated cycle that loses money under the model's constants is not kept even with no overload."""
    nom = [0.0, 100.0, -100.0, 0.0, 0.0, 50.0, -50.0, 0.0]
    r = ZL.solve([_member(nom=nom)], [_elem([0.2] * L8)], [40.0] * L8, 1.0, 10.0)
    assert r["lam"]["k"] == [0.0] * L8
    assert r["site_kw"]["B"] != pytest.approx(nom, abs=1e-6)


def test_terminal_keeps_the_energy_the_nominated_plan_ends_with():
    val = [40.0] * 7 + [200.0]                       # tempting to sell stored energy at the last step
    r = ZL.solve([_member()], [_elem([0.2] * L8)], val, 1.0, 10.0)
    lo, hi = 0.1 * 5000.0, 0.9 * 5000.0
    end = ZL.model_energy(2500.0, r["site_kw"]["B"], 1.0, ZL.ETA, lo, hi)
    assert end >= r["s_term_kwh"]["B"] - 1e-6


def test_overlapping_zones_price_jointly_and_sign_aware():
    L = 4
    both = _member("B3", rows={"tA": -0.4, "tB": -0.6}, L=L)
    a_only = _member("B1", rows={"tA": -1.0}, p=100.0, L=L)
    els = [_elem([0.0, 1.3, 0.0, 0.0], key="tA"), _elem([0.0, 1.3, 0.0, 0.0], key="tB")]
    r = ZL.solve([a_only, both], els, [40.0] * L, 1.0, 10.0)
    for k in ("tA", "tB"):
        assert r["flow_mw"][k][1] <= 1.0 + 1e-9 and r["lam"][k][1] > 0       # both relieved, both priced
    # B3's net relief value equals its marginal cost (it is the marginal unit on both)
    v = 0.4 * r["lam"]["tA"][1] + 0.6 * r["lam"]["tB"][1]
    assert v == pytest.approx(40.0 / ZL.ETA ** 2 - 40.0 + 10.0 + ZL.REG_USD_MWH * (1 + 1 / ZL.ETA ** 2), abs=1e-6)


def test_check_validates_the_input():
    good = {"da_usd_mwh": {STEPS[0]: 40.0}, "wear_usd_mwh": 10.0}
    assert ZL.check(good)["centre"] is True and ZL.check(good)["eta"] == ZL.ETA
    for bad in ({"wear_usd_mwh": 10.0}, {**good, "wear_usd_mwh": -1.0}, {**good, "centre": 1},
                {**good, "eta": 1.5}, {**good, "typo": 1}, {"da_usd_mwh": {STEPS[0]: float("nan")}, "wear_usd_mwh": 1}):
        with pytest.raises(ValueError):
            ZL.check(bad)


# ---- the exchange ----
DA = {t: 40.0 for t in STEPS}


class ZLP(Z):
    def __init__(self, zone_lp=None, **kw):
        kw.setdefault("quiet_counts", True)
        lp = {"da_usd_mwh": DA, "wear_usd_mwh": 10.0} if zone_lp is None else zone_lp
        super().__init__(zone_lp=lp, **kw)

    def setup(self, soc=125.0, **kw):
        cid = super().setup(**kw)
        for aid in ("A", "B", "C"):
            self.send("site_net", "meter", {"asset_id": f"{aid}/bess", "window": WIN, "net_kw": [0.0, 0.0]},
                      t=ROUND_T)
            if soc is not None:
                self.send("telemetry", "meter", {"asset_id": f"{aid}/bess", "soc_kwh": soc, "meter_kw": 0.0},
                          t=ROUND_T)
        return cid


def _nominate_all(h, cid, kw=(-80.0, 0.0)):
    for aid in ("A", "B", "C"):
        h.nominate(aid, cid, list(kw), window=WIN)


def test_absent_means_no_config_key_and_no_zone_centre():
    h = Z()
    cid = h.setup()
    _nominate_all(h, cid)
    out = h.round(1)
    assert "zone_lp" not in h.ex.config and h.ex.zone_lp is None
    assert not _zone_msgs(out, "zone_centre")


def test_zone_lp_needs_grid_zones_and_excludes_zone_step():
    from tests.test_price_mode import P
    with pytest.raises(ValueError):
        P(settlement_reference="selfish_1p", zone_lp={"da_usd_mwh": DA, "wear_usd_mwh": 10.0})
    with pytest.raises(ValueError):
        ZLP(zone_step={"warm_day": True})


def test_a_round_takes_lambda_from_the_lp_and_sends_each_holder_its_centre():
    h = ZLP()
    cid = h.setup()
    _nominate_all(h, cid)                                   # A, B: 80 kW load at step 0; flow 0.32 MW > 0.1
    out = h.round(1)
    zp = _zone_msgs(out, "zone_price")[0]["payload"]
    assert zp["shift_kw"] == [0.0, 0.0]                     # no dual-ascent step, so no per-element shift
    assert zp["lambda_usd_mwh"][0] > 0 and zp["direction"][0] == 1.0
    row = [x for x in h.ex.price_log if x.get("round") == 1][-1]
    assert zp["lambda_usd_mwh"][0] == pytest.approx(round(row["zone_lp"]["lam_max_usd_mwh"]["z1"], 6))
    zc = _zone_msgs(out, "zone_centre")
    assert sorted(m["to"] for m in zc) == ["A", "B"]        # holders only; C is in no zone
    lp = h.ex._zlp["site_kw"]
    for m in zc:
        x = m["payload"]["asset_id"]
        assert m["payload"]["shift_kw"] == pytest.approx([y - n for y, n in zip(lp[x], (-80.0, 0.0))], abs=1e-6)
    # the LP schedule relieves the element (A and B move toward export at step 0)
    flow0 = 0.2 + sum(r * lp[f"{a}/bess"][0] / 1000.0 for a, r in (("A", -1.0), ("B", -0.5)))
    assert flow0 <= 0.1 + 1e-9


def test_centre_false_sends_prices_only():
    h = ZLP(zone_lp={"da_usd_mwh": DA, "wear_usd_mwh": 10.0, "centre": False})
    cid = h.setup()
    _nominate_all(h, cid)
    out = h.round(1)
    assert _zone_msgs(out, "zone_price") and not _zone_msgs(out, "zone_centre")


def test_missing_soc_fails_closed():
    h = ZLP()
    cid = h.setup(soc=None)
    _nominate_all(h, cid)
    with pytest.raises(RuntimeError, match="no telemetry SOC"):
        h.round(1)


def test_the_value_of_energy_adds_the_peak_price_and_uses_only_published_day_ahead_prices():
    h = ZLP(zone_lp={"da_usd_mwh": {**DA, "2023-01-01T07:00:00Z": 7.0}, "wear_usd_mwh": 10.0})
    h.setup()
    assert h.ex._zlp_da(STEPS[0], ROUND_T) == 40.0
    # before Jan 2's prices publish (12:00 local on Jan 1), the exchange falls back to the same step a day earlier
    assert h.ex._zlp_da(STEPS[0], "2023-01-01T12:00:00Z") == 7.0
    with pytest.raises(RuntimeError):
        h.ex._zlp_da(STEPS[1], "2023-01-01T12:00:00Z")      # neither published nor a published day earlier


# ---- the agent ----
def test_zone_centre_replaces_the_per_element_shift():
    from tests.test_m2a_agents import ISO, END, L, agent
    win = {"start_utc": ISO[0], "end_utc": END}

    def msg(typ, payload):
        return M.encode(M.make(typ, "exchange", "A", ISO[0], payload, f"ex:{typ}", "run"))
    a = agent(price_mode=True)
    a.receive(msg("zone_rows", {"rows": {"A/bess": {"z1": -0.5}}}))
    a.receive(msg("zone_price", {"element": "z1", "call_id": "c1", "window": win, "lambda_usd_mwh": [1.0] * L,
                                 "direction": [1.0] * L, "shift_kw": [10.0] * L, "round": 1, "final": False}))
    a.receive(msg("zone_centre", {"asset_id": "A/bess", "call_id": "c1", "window": win,
                                  "shift_kw": [float(i) for i in range(L)], "round": 1, "final": False}))
    a._read_inbox()
    assert np.allclose(a.zone_shift[:L], np.arange(L))
    b = agent(price_mode=True)                              # another asset's centre is ignored
    b.receive(msg("zone_rows", {"rows": {"A/bess": {"z1": -0.5}}}))
    b.receive(msg("zone_centre", {"asset_id": "Z/bess", "call_id": "c1", "window": win, "shift_kw": [5.0] * L,
                                  "round": 1, "final": False}))
    b._read_inbox()
    assert not np.any(b.zone_shift)


# ---- a run ----
@pytest.fixture(scope="module")
def lp_run(tmp_path_factory):
    from sim import synth_grid as S
    from sim.run_m1 import run_variant
    from tests.test_m2c_run import CFG
    tmp = tmp_path_factory.mktemp("zlp")
    s = S.run_slice(days=1, prices="midday")
    part = np.arange(len(s.ids))
    sf = run_variant(CFG, s, part, tmp / "alone")
    r = run_variant({**CFG, "zone_lp": {}}, s, part, tmp, headroom_mw=0.5, grid_zones=S.grid_zones(s))
    return s, sf, r, tmp


def test_an_option_b_run_replays_from_its_trace_and_lowers_the_worst_overload(lp_run):
    from exchange.trace.replay import replay
    from sim import synth_grid as S
    s, sf, r, tmp = lp_run
    path = next(tmp.glob("exchange_h0.5*/trace.jsonl"))
    head = json.loads(path.read_text().splitlines()[0])
    assert head["exchange"]["zone_lp"]["centre"] is True and len(head["exchange"]["zone_lp"]["da_usd_mwh"]) == 96
    assert replay(path)["match"]
    assert any(m["msg_type"] == "zone_centre" for m in r["log"])
    rating = S.branch_table().set_index("key").rating_mva

    def worst(run):
        f = S.flows_mw(S.injections_from_run(run, s.ids)).abs()
        return {k: float((f[k] - 0.9 * rating[k]).max()) for k in S.MONITORED}
    alone, zoned = worst(sf), worst(r)
    assert all(zoned[k] <= alone[k] + 1e-9 for k in S.MONITORED)
    assert zoned["tA"] < alone["tA"]


# ---- the optional offer report (zone_offer; docs/plans/d99b_offer_report_plan.md) ----
def _offer(h, aid, rt=0.85, cost=10.0, asset=None):
    return h.send("zone_offer", aid, {"asset_id": asset or f"{aid}/bess", "rt_efficiency": rt,
                                      "cost_usd_mwh": cost}, t=ROUND_T)[1]


def _attest(h, aid, rt):
    return h.send("asset_limits", "meter", {"asset_id": f"{aid}/bess", "usable_kwh": 200.0, "power_kw": 100.0,
                                            "pv_kwh_per_day": 40.0, "owner": f"{aid} LLC", "agent_id": aid,
                                            "rt_efficiency": rt})[1]


def test_per_member_efficiency_and_wear_move_the_dual_as_computed_by_hand():
    m = dict(_member(), eta=0.9, wear=20.0)
    r = ZL.solve([m], [_elem([0.5] * 6 + [1.5, 0.5])], [40.0] * L8, 1.0, 10.0)
    want = 40.0 / 0.9 ** 2 - 40.0 + 20.0 + ZL.REG_USD_MWH * (1.0 + 1.0 / 0.9 ** 2)
    assert r["lam"]["k"][6] == pytest.approx(want, abs=1e-6)


def test_offer_needs_zone_lp_the_holder_and_a_zone_asset():
    from tests.test_exchange import code
    h = Z()
    h.setup()
    assert code(_offer(h, "A")) == "bad_message"                      # zone_lp off
    h = ZLP()
    h.setup()
    assert code(_offer(h, "B", asset="A/bess")) == "unauthorized_sender"
    assert code(_offer(h, "C")) == "bad_message"                      # C is in no zone
    assert code(_offer(h, "A", cost=51.0)) == "bad_message"           # above 5 x the stand-in wear
    assert code(_offer(h, "A", rt=1.2)) == "bad_message"


def test_attested_efficiency_wins_and_an_offer_off_it_is_refused():
    from tests.test_exchange import code
    h = ZLP()
    for aid in ("A", "B", "C"):
        _attest(h, aid, 0.85)
    cid = h.setup()
    assert code(_offer(h, "A", rt=0.80)) == "bad_message"             # 0.05 off the meter's 0.85
    assert _offer(h, "B", rt=0.86, cost=12.0) == []                   # within 0.02: accepted, attested still used
    _nominate_all(h, cid)
    h.round(1)
    off = h.ex.gate["offers"]
    assert off["A/bess"] == {"rt": 0.85, "rt_source": "attested", "wear": 10.0, "wear_source": "stand-in"}
    assert off["B/bess"]["rt"] == 0.85 and off["B/bess"]["wear"] == 12.0


def test_offer_is_filed_once_frozen_per_call_and_used_from_the_next_gate():
    from tests.test_exchange import code
    h = ZLP()
    cid = h.setup()
    _nominate_all(h, cid)
    h.round(1)                                                       # the gate opens with no report: stand-ins
    assert h.ex.gate["offers"]["A/bess"]["rt_source"] == "stand-in"
    assert _offer(h, "A", rt=0.81) == []
    h.round(2)
    assert h.ex.gate["offers"]["A/bess"]["rt_source"] == "stand-in"   # frozen for this call
    assert code(_offer(h, "A", rt=0.90)) == "bad_message"             # never revised
    assert h.ex._zlp_offers_in_force()["A/bess"] == {"rt": 0.81, "rt_source": "reported (provisional)",
                                                     "wear": 10.0, "wear_source": "reported"}


def test_unattested_report_is_voided_once_the_meter_contradicts_it():
    h = ZLP()
    h.setup()
    assert _offer(h, "A", rt=0.70) == []
    h.ex.zone_obs["A/bess"] = {"e_c": 200.0, "s_c": 180.0, "e_d": 160.0, "s_d": 180.0}   # 0.9 x 0.889 = 0.8
    f = h.ex._zlp_offers_in_force()["A/bess"]
    assert f["rt_source"] == "stand-in" and f["voided_observed_rt"] == pytest.approx(0.8)
    assert h.ex.zone_offers["A/bess"]["void"]


def test_observed_efficiency_accumulates_from_telemetry():
    h = ZLP()
    h.setup(soc=100.0)
    soc = 100.0
    for i in range(8):                                               # 4 steps charging at 100 kW, 4 discharging
        kw = -100.0 if i < 4 else 100.0
        soc += 0.9 * 25.0 if kw < 0 else -25.0 / 0.9
        ts = f"2023-01-02T{7 + i // 4:02d}:{(i % 4) * 15:02d}:00Z"
        h.send("telemetry", "meter", {"asset_id": "A/bess", "soc_kwh": soc, "meter_kw": kw}, t=ts)
    assert h.ex._observed_rt("A/bess") == pytest.approx(0.81)


def test_a_report_belongs_to_its_holder():
    h = ZLP()
    h.setup()
    assert _offer(h, "A") == []
    h.ex.zone_offers["A/bess"]["agent"] = "someone-else"              # as after the asset changes hands
    assert h.ex._zlp_offers_in_force()["A/bess"]["wear_source"] == "stand-in"


def test_agent_sends_its_offer_once_at_registration():
    from tests.test_m2a_agents import agent
    a = agent(price_mode=True, zone_offer={"rt_efficiency": 0.85, "cost_usd_mwh": 10.0})
    assert [M.decode(x)["msg_type"] for x in a.start(0)] == ["register", "subscribe", "zone_offer"]
    assert [M.decode(x)["msg_type"] for x in agent(price_mode=True).start(0)] == ["register", "subscribe"]
