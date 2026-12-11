"""Ownership-share cap (owner, Dec 10; docs/plans/ownership_cap_plan.md).

register refuses (`ownership_cap`) a request that would make one legal entity hold more than max_share of the zone's
battery power: the demonstrated power_kw of every attested asset with meter history. An entity holding nothing in
the zone may always register one asset. Whole assets only. Class default off; runs default on at 0.10
(sim/metering_cap.with_mode_defaults). 10% is a rough figure from synthetic data (the owner-concentration sweep)."""
import pytest

from exchange.core import Exchange
from exchange.trace.replay import exchange_config
from sim.metering_cap import with_mode_defaults
from tests.test_exchange import Harness, code

ENT = "Big Co (simulated)"


class H(Harness):
    def __init__(self, share=0.10, **kw):
        super().__init__()
        self.ex = Exchange("run", "OP", "meter", "clock", ["SYS"], ownership_cap=share, **kw)

    def att(self, aid, power, owner=None, history_days=None, agent=None, t=None):
        p = {"asset_id": f"{aid}/bess", "usable_kwh": 4 * power, "power_kw": power, "pv_kwh_per_day": 0.0,
             "owner": owner or f"{aid} LLC", "agent_id": agent or aid}
        if history_days is not None:
            p["history_days"] = history_days
        return self.send("asset_limits", "meter", p, **({"t": t} if t else {}))[1]

    def reg(self, aid, owner=None, asset=None, max_kw=None, t=None):
        asset = asset or f"{aid}/bess"
        kw = max_kw if max_kw is not None else self.ex.limits[asset]["power_kw"]
        return self.send("register", aid, {"agent_id": aid, "legal_entity": owner or f"{aid} LLC",
                                           "assets": [{"asset_id": asset, "zone": "SYS", "type": "bess"}],
                                           "mandate": {"max_kw": kw, "price_floor": 0.0, "workload_limits": None}},
                         **({"t": t} if t else {}))[1]


def _zone(h, sizes, owners):
    for aid, kw in sizes.items():
        h.att(aid, kw, owner=owners.get(aid))


def test_entity_is_held_to_its_share_in_whole_assets_and_a_smaller_later_asset_can_fit():
    h = H()
    sizes = {"A": 40.0, "B": 50.0, "C": 30.0, "D": 5.0, **{f"X{i}": 870.0 / 9 for i in range(1, 10)}}  # zone 995 kW
    _zone(h, sizes, {a: ENT for a in "ABCD"})
    assert h.reg("A", ENT) == []                       # 40 kW: the entity's first asset
    assert h.reg("B", ENT) == []                       # 90 kW <= 99.5 kW
    out = h.reg("C", ENT)                              # 120 kW > 99.5 kW
    assert code(out) == "ownership_cap"
    refs = out[0]["payload"]["refs"]
    assert refs["entity_kw"] == 90.0 and refs["request_kw"] == 30.0 and refs["max_share"] == 0.10
    assert refs["zone_kw"] == pytest.approx(995.0) and refs["cap_kw"] == pytest.approx(99.5)
    assert "C" not in h.ex.agents and "C/bess" not in h.ex.asset_owner
    assert ENT not in out[0]["payload"]["detail"]       # D69 rule 5: nothing from the message is echoed
    assert h.reg("D", ENT) == []                       # 95 kW: a later, smaller asset still fits


def test_a_single_site_above_the_cap_is_admitted_and_the_entitys_next_asset_is_refused():
    h = H()
    _zone(h, {"BIG": 300.0, "S": 10.0, "O1": 400.0, "O2": 290.0}, {"BIG": ENT, "S": ENT})
    assert h.reg("BIG", ENT) == []                     # 30% of 1000 kW, but the entity held nothing
    assert code(h.reg("S", ENT)) == "ownership_cap"    # anything more is refused
    assert h.reg("O1") == [] and h.reg("O2") == []     # single-site entities: never limited


def test_a_first_request_with_several_assets_gets_no_grandfathering():
    h = H()
    _zone(h, {f"X{i}": 105.0 for i in range(1, 9)}, {})     # with P1 and P2 below: zone 1000 kW
    for x in ("P1", "P2"):                             # one agent, M, attested for both assets of one entity
        h.att(x, 80.0, owner=ENT, agent="M")
    out = h.send("register", "M", {"agent_id": "M", "legal_entity": ENT, "mandate": {"max_kw": 160.0, "price_floor": 0.0},
                                   "assets": [{"asset_id": f"{x}/bess", "zone": "SYS", "type": "bess"}
                                              for x in ("P1", "P2")]})[1]
    assert code(out) == "ownership_cap" and out[0]["payload"]["refs"]["request_kw"] == 160.0


def test_power_is_measured_in_attested_kw_never_the_claim_and_unattested_assets_are_refused():
    h = H(attested_owners=False)
    _zone(h, {"A": 50.0, "B": 60.0, **{f"X{i}": 100.0 for i in range(1, 9)}}, {})      # zone 910 kW, cap 91 kW
    assert h.reg("A", ENT) == []
    out = h.reg("B", ENT, max_kw=1.0)                  # a 1 kW claim doesn't fit a 60 kW battery under the cap
    assert code(out) == "ownership_cap" and out[0]["payload"]["refs"]["request_kw"] == 60.0
    out = h.send("register", "Z", {"agent_id": "Z", "legal_entity": "Z LLC", "mandate": {"max_kw": 5.0, "price_floor": 0.0},
                                   "assets": [{"asset_id": "Z/bess", "zone": "SYS", "type": "bess"}]})[1]
    assert code(out) == "ownership_cap"                # no attested limits: refused, never counted as 0 kW


def test_separate_entities_never_limit_each_other():
    h = H()
    _zone(h, {f"A{i}": 100.0 for i in range(10)}, {})
    assert all(h.reg(f"A{i}") == [] for i in range(10))     # each its own entity, each 10%


def test_newcomer_paper_is_left_out_of_the_zone_but_counts_in_its_entity():
    h = H()
    _zone(h, {"A": 50.0, **{f"X{i}": 100.0 for i in range(1, 10)}}, {"A": ENT})   # zone with history: 950 kW
    h.att("P", 5000.0, owner=ENT, history_days=0)      # paper kW: would make the zone 5950 kW
    assert h.reg("A", ENT) == []
    out = h.reg("P", ENT)
    assert code(out) == "ownership_cap"
    assert out[0]["payload"]["refs"]["zone_kw"] == pytest.approx(950.0)
    assert out[0]["payload"]["refs"]["request_kw"] == 5000.0


def test_a_deregistered_asset_stops_counting_and_a_software_swap_is_not_double_counted():
    h = H(require_nominations=True, scarcity_usd_mwh=500.0, delivery_record=True)
    _zone(h, {"A": 60.0, "B": 30.0, "C": 30.0, "D": 30.0, **{f"X{i}": 100.0 for i in range(1, 9)}},
          {a: ENT for a in "ABCD"})                                  # zone 950 kW, cap 95 kW
    assert h.reg("A", ENT) == [] and h.reg("B", ENT) == []         # 90 kW
    assert code(h.reg("C", ENT)) == "ownership_cap"
    h.send("deregister", "B", {"agent_id": "B", "effective_date": "2023-01-03"})
    h.tick("2023-01-03T06:00:00Z")                                   # B is inactive from here
    h.att("A", 60.0, owner=ENT, agent="A2", t="2023-01-03T06:05:00Z")
    assert code(h.reg("C", ENT, t="2023-01-03T06:08:00Z")) == "ownership_cap"   # a refusal is final for the run
    assert h.reg("D", ENT, t="2023-01-03T06:10:00Z") == []          # 60 + 30 kW: fits once B is gone
    h.send("deregister", "A", {"agent_id": "A", "effective_date": "2023-01-04"}, t="2023-01-03T06:20:00Z")
    h.tick("2023-01-04T06:00:00Z")
    assert h.reg("A2", ENT, asset="A/bess", t="2023-01-04T06:10:00Z") == []   # swap: A no longer counts


def test_off_by_default_in_the_class_and_the_header_key_only_when_on():
    h = Harness()
    for aid in "AB":
        h.attest(aid, power=500.0, owner=ENT)
        assert h.send("register", aid, {"agent_id": aid, "legal_entity": ENT,
                                        "assets": [{"asset_id": f"{aid}/bess", "zone": "SYS", "type": "bess"}],
                                        "mandate": {"max_kw": 500.0, "price_floor": 0.0}})[1] == []
    assert "ownership_cap" not in h.ex.config
    assert H(0.05).ex.config["ownership_cap"] == {"max_share": 0.05}
    assert H(True).ex.config["ownership_cap"] == {"max_share": 0.10}
    assert H(False).ex.ownership_cap is None and H(None).ex.ownership_cap is None
    for bad in (0, 0.0, 1.5, -0.1, "0.1", {"max_share": True}):
        with pytest.raises(ValueError):
            Exchange("run", "OP", "meter", "clock", ["SYS"], ownership_cap=bad)
    with pytest.raises(ValueError):
        Exchange("run", "OP", "meter", "clock", ["Z1", "Z2"], ownership_cap=0.10)


def test_replay_reads_the_cap_from_the_header():
    cfg = exchange_config({"exchange": {"run_id": "r", "operator_id": "OP", "metering_id": "m", "clock_id": "c",
                                        "zones": ["SYS"], "ownership_cap": {"max_share": 0.1}}})
    assert Exchange(**cfg).ownership_cap == 0.1


def test_runs_default_the_cap_on_at_ten_percent_and_a_config_can_turn_it_off():
    assert with_mode_defaults({}, {"price_mode": True})["ownership_cap"] == 0.10
    assert with_mode_defaults({}, {"price_mode": False})["ownership_cap"] == 0.10
    assert with_mode_defaults({"ownership_cap": False}, {})["ownership_cap"] is False
    assert with_mode_defaults({"ownership_cap": 0.05}, {})["ownership_cap"] == 0.05


def test_run_m1_passes_the_setting_to_the_exchange_and_proven_next_keeps_big_co():
    import inspect
    from redteam import proven_next
    from sim import run_m1
    assert 'ownership_cap=cfg.get("ownership_cap")' in inspect.getsource(run_m1.run_variant)
    assert '"ownership_cap": False' in inspect.getsource(proven_next)
