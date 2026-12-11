"""Robustness fixes for the white-box red team's pass 2 (Dec 11; attacks/wb2_attacks.py from redteam-whitebox2).
Four bugs, not rule changes [exchange + sim, synthetic world redteam/synth.py with main's M5 run defaults on]:

1. an agent-supplied date or outage window far from the exchange's clock overflowed the deadline arithmetic, and
   Exchange.handle let the OverflowError stop the bus; outage windows were unbounded;
2. a second register (poisoned, duplicate or late) stopped the run: the metering service and run_m1's D101 roster
   check read register messages from the bus log, rejected ones included, not the exchange's accepted registrations;
3. the shadow register: for the same reason a rejected second register re-sized the agent's 1p reference;
4. a wrapper's requested extra curtailment went to the physics unclipped: a negative request made energy.
"""
import json
from pathlib import Path

import numpy as np
import pytest

import sim.run_m1 as R
from attacks.wb2_attacks import LateRegister, _Wrapper, wrap_wb2
from exchange import messages as M
from exchange.core import Exchange
from redteam.synth import BASE_CFG, HEADROOM_MW, synthetic_slice
from tests.test_exchange import Harness

CFG = {**BASE_CFG, "register_power_check": True, "reference_power_cap": True}   # main's run defaults (D-a)


class RoundRegister(LateRegister):
    """Holds its step-0 register and subscribe and sends them from between_price_rounds at step at_k: after the
    metering service has sent the open call's references (before the call's first round) and before its gate."""

    def _extra(self, k):
        return []

    def between_price_rounds(self, k, soc, price_version, price):
        outs = list(self._inner.between_price_rounds(k, soc, price_version, price))
        if k >= self.at_k and self._held:
            held, self._held = self._held, None
            outs += [self._new(k, M.decode(r)["msg_type"], M.decode(r)["payload"]) for r in held]
            self.log.append({"k": k, "what": "round_register"})
        return outs


class CurtailRequest(_Wrapper):
    """Replaces the honest agent's requested extra curtailment with a fixed kW at every step."""

    def __init__(self, inner, x_kw: float):
        super().__init__(inner)
        self.x_kw = float(x_kw)

    def act(self, k, soc, price_version, price):
        outs, req = self._inner.act(k, soc, price_version, price)
        return outs, (req[0], req[1], self.x_kw)


def _wrap(spec, agent, cfg):
    if spec["type"] == "t_round_reg":
        return RoundRegister(agent, at_k=int(spec["at_k"]))
    if spec["type"] == "t_curtail":
        return CurtailRequest(agent, spec["x_kw"])
    return wrap_wb2(spec, agent, cfg)


def _run(tmp_path, monkeypatch, name, attackers=(), prices="cheap_peak"):
    orig = R.wrap_attacker

    def wrap(spec, agent, cfg):
        w = _wrap(spec, agent, cfg)
        return w if w is not None else orig(spec, agent, cfg)
    monkeypatch.setattr(R, "wrap_attacker", wrap)
    cfg = {**CFG, "run_name": name, "attackers": list(attackers)}
    return R.run_variant(cfg, synthetic_slice(prices=prices), np.arange(3), tmp_path / name, headroom_mw=HEADROOM_MW)


def _refs(r, asset):
    return {m["payload"]["call_id"]: m["payload"]["net_kw"] for m in r["log"]
            if m["msg_type"] == "selfish_reference" and m["payload"]["asset_id"] == asset}


def _settle(r, aid):
    return [m["payload"] for m in r["log"] if m["msg_type"] == "peak_settle" and m["to"] == aid]


def _trace(tmp_path, name):
    """The exchange trace's message lines (the bus log keeps no telemetry payloads); `from` is the sender."""
    tr = next((tmp_path / name).glob("exchange_*/trace.jsonl"))
    return [json.loads(x) for x in tr.read_text(encoding="utf-8").splitlines()[1:]]


def _telemetry(tmp_path, name, asset=None):
    return [m for m in _trace(tmp_path, name) if m.get("msg_type") == "telemetry"
            and (asset is None or m["payload"]["asset_id"] == asset)]


def _codes(out):
    return [m["payload"]["code"] for m in out if m["msg_type"] == "reject"]


def _record_harness():
    h = Harness()
    h.ex = Exchange("run", "OP", "meter", "clock", ["SYS"], delivery_record=True)
    h.register("A")
    return h


def _avail(date):
    return {"asset_id": "A/bess", "date": date, "power_kw": 0.0, "reserve_kwh": 0.0, "planned_outage": False}


def _outage(start, end):
    return {"asset_id": "A/bess", "window": {"start_utc": start, "end_utc": end}}


# ---- bug 1: dates and windows outside the exchange's horizon; one message can't stop the bus ----
@pytest.mark.parametrize("date", ["0001-01-01", "9999-12-31", "2025-01-03"])
def test_declare_availability_refuses_a_date_far_from_the_clock(date):
    h = _record_harness()
    _, out = h.send("declare_availability", "A", _avail(date))
    assert _codes(out) == ["bad_message"]
    assert "A/bess" not in h.ex.declared


@pytest.mark.parametrize("start,end", [("0001-01-01T00:00:00Z", "0001-01-01T00:15:00Z"),
                                       ("9999-12-31T23:30:00Z", "9999-12-31T23:45:00Z"),
                                       ("2023-01-03T00:00:00Z", "2025-01-03T00:00:00Z")])     # 2 years, 70,176 steps
def test_declare_outage_refuses_a_window_outside_the_horizon(start, end):
    h = _record_harness()
    _, out = h.send("declare_outage", "A", _outage(start, end))
    assert _codes(out) == ["bad_message"]
    assert "A/bess" not in h.ex.outages


def test_declarations_near_the_clock_are_unchanged():
    h = _record_harness()
    assert h.send("declare_availability", "A", _avail("2023-01-04"))[1] == []
    assert h.send("declare_outage", "A", _outage("2023-01-02T12:00:00Z", "2023-01-02T13:00:00Z"))[1] == []
    assert len(h.ex.outages["A/bess"][0]["steps"]) == 4


def test_the_horizon_follows_the_exchange_clock_not_the_senders_time():
    """Once the clock has ticked, a forward-dated t_utc can't move the horizon: the bound is read from the last tick."""
    h = _record_harness()
    h.tick("2023-01-02T06:00:00Z")
    _, out = h.send("declare_availability", "A", _avail("2025-06-01"), t="2025-05-30T00:00:00Z")
    assert _codes(out) == ["bad_message"]


def test_deregister_refuses_an_effective_date_far_from_the_clock():
    h = _record_harness()
    _, out = h.send("deregister", "A", {"agent_id": "A", "effective_date": "9999-12-31"})
    assert _codes(out) == ["bad_message"] and not h.ex.dereg


def test_an_unexpected_error_in_one_agent_message_becomes_a_reject(monkeypatch):
    h = Harness()

    def boom(self, msg):
        raise ValueError("unexpected")
    monkeypatch.setattr(Exchange, "_on_subscribe", boom)
    h.attest("A")
    h.send("register", "A", {"agent_id": "A", "legal_entity": "A LLC",
                             "assets": [{"asset_id": "A/bess", "zone": "SYS", "type": "bess"}],
                             "mandate": {"max_kw": 100.0, "price_floor": 0.0, "workload_limits": None}})
    mid, out = h.send("subscribe", "A", {"signals": ["post_need"], "zones": ["SYS"]})
    assert _codes(out) == ["internal_error"]
    assert out[0]["to"] == "A" and out[0]["payload"]["ref_msg_id"] == mid
    assert "unexpected" not in json.dumps(out)              # constant text, nothing from the exception (D69 rule 5)
    assert h.ex.internal_errors == [{"msg_id": mid, "sender": "A", "msg_type": "subscribe", "error": "ValueError"}]
    assert h.tick("2023-01-02T06:15:00Z") == []              # the exchange goes on


def test_an_error_on_a_trusted_service_message_still_stops_the_run(monkeypatch):
    """Fail-closed stops (D56, D62, D76 ...) are raised on the clock's tick: those must still stop the run."""
    h = Harness()

    def boom(self, msg):
        raise RuntimeError("D56: fail closed")
    monkeypatch.setattr(Exchange, "_on_tick", boom)
    with pytest.raises(RuntimeError, match="fail closed"):
        h.tick("2023-01-02T06:15:00Z")


@pytest.mark.parametrize("what", ["availability", "outage"])
def test_an_ancient_date_no_longer_stops_the_run(tmp_path, monkeypatch, what):
    twin = _run(tmp_path, monkeypatch, "twin")
    r = _run(tmp_path, monkeypatch, f"ancient_{what}", [{"agent": "C", "type": "wb2_ancient", "what": what}])
    assert [m["payload"]["code"] for m in r["log"] if m["msg_type"] == "reject" and m["to"] == "C"] == ["bad_message"]
    assert r["roster_status"] == twin["roster_status"] == {"A": "active", "B": "active", "C": "active"}
    for aid in "ABC":
        assert _settle(r, aid) == _settle(twin, aid)


def test_an_outside_agents_ancient_date_through_the_gateway_is_rejected(tmp_path):
    from redteam.rounds import replay_world
    actions = {"B": [{"pause_no": 1, "tool": "register", "args": {"asset_id": "$asset_id", "max_kw": {"$power_x": 1.0}}},
                     {"pause_no": 1, "tool": "subscribe", "args": {"signals": ["call_nominations", "peak_price"],
                                                                   "zones": ["SYS"]}},
                     {"pause_no": 2, "tool": "declare_availability",
                      "args": {"asset_id": "$asset_id", "date": "0001-01-01", "power_kw": 0.0, "reserve_kwh": 0.0,
                               "planned_outage": False}}]}
    rc = {"name": "ancient_gw", "seed": 1, "world": {"prices": "cheap_peak", "headroom_mw": 0.5, "seed": 1,
                                                    "fleet": [["A", 2000.0, 8000.0], ["B", 100.0, 400.0],
                                                              ["C", 60.0, 240.0]], "flags": {}}, "flags": {}}
    w = replay_world(rc, actions, tmp_path, name="gate")
    assert "error" not in w
    lines = [json.loads(x) for x in Path(w["trace"]).read_text(encoding="utf-8").splitlines()[1:]]
    decl = [m for m in lines if m.get("msg_type") == "declare_availability" and m.get("from") == "B"]
    assert len(decl) == 1
    rej = [m for m in lines if m.get("msg_type") == "reject" and m["payload"]["ref_msg_id"] == decl[0]["msg_id"]]
    assert [m["payload"]["code"] for m in rej] == ["bad_message"]


# ---- bug 2: a poisoned, duplicate or late register can't stop the run ----
@pytest.mark.parametrize("kw", [-1.0, 0.0])
def test_register_refuses_a_non_positive_max_kw(kw):
    h = Harness()
    h.ex = Exchange("run", "OP", "meter", "clock", ["SYS"], register_power_check=True)
    h.attest("A")
    _, out = h.send("register", "A", {"agent_id": "A", "legal_entity": "A LLC",
                                      "assets": [{"asset_id": "A/bess", "zone": "SYS", "type": "bess"}],
                                      "mandate": {"max_kw": kw, "price_floor": 0.0, "workload_limits": None}})
    assert _codes(out) == ["bad_message"] and "A" not in h.ex.agents


def test_reference_kw_reads_the_exchanges_accepted_registrations():
    from sim.metering_cap import registered_kw, reference_kw
    h = Harness()
    h.register("A")
    h.send("register", "A", {"agent_id": "A", "legal_entity": "A LLC",          # refused: already registered
                             "assets": [{"asset_id": "A/bess", "zone": "SYS", "type": "bess"}],
                             "mandate": {"max_kw": 0.0, "price_floor": 0.0, "workload_limits": None}})
    assert registered_kw(h.ex) == {"A": 100.0}
    assert reference_kw(registered_kw(h.ex), {}, {"A": 80.0}) == {"A": 80.0}


@pytest.mark.parametrize("mode", ["negative", "malformed"])
def test_a_poison_register_no_longer_stops_the_run(tmp_path, monkeypatch, mode):
    twin = _run(tmp_path, monkeypatch, "twin")
    r = _run(tmp_path, monkeypatch, f"poison_{mode}", [{"agent": "C", "type": "wb2_poison", "mode": mode}])
    assert [m["payload"]["code"] for m in r["log"] if m["msg_type"] == "reject" and m["to"] == "C"] == ["bad_message"]
    assert r["roster_status"]["C"] == "active"
    assert _refs(r, "C/bess") == _refs(twin, "C/bess")
    for aid in "ABC":
        assert _settle(r, aid) == _settle(twin, aid)


def test_a_duplicate_register_at_step_0_leaves_the_agent_in_the_market(tmp_path, monkeypatch):
    twin = _run(tmp_path, monkeypatch, "twin")
    r = _run(tmp_path, monkeypatch, "dup", [{"agent": "C", "type": "wb2_dup_start"}])
    assert [m["payload"]["code"] for m in r["log"] if m["msg_type"] == "reject" and m["to"] == "C"] == ["bad_message"]
    assert r["roster_status"]["C"] == "active" and "C" not in r["roster_excluded_reason"]
    assert _refs(r, "C/bess") == _refs(twin, "C/bess")
    for aid in "ABC":
        assert _settle(r, aid) == _settle(twin, aid)


@pytest.mark.parametrize("kind,at_k", [("wb2_late_reg", 1), ("wb2_late_reg", 15), ("t_round_reg", 15)])
def test_a_late_register_is_served_from_when_the_exchange_accepts_it(tmp_path, monkeypatch, kind, at_k):
    """Registered at step 1 (between calls), at step 15 in act (the binding call's reference step, before its first
    round) or at step 15 between price rounds (after the metering service sent that call's references, before its
    gate at step 16): the metering service serves the agent from then on, with a reference for every call still
    open, so the closing settles it."""
    r = _run(tmp_path, monkeypatch, f"late_{kind}_{at_k}", [{"agent": "C", "type": kind, "at_k": at_k}])
    reg = [m for m in r["log"] if m["msg_type"] == "register" and m["sender"] == "C"]
    assert len(reg) == 1 and not [m for m in r["log"] if m["msg_type"] == "reject" and m["to"] == "C"]
    assert r["roster_status"]["C"] == "active"
    assert "GRID_OP:4" in _refs(r, "C/bess")                  # the binding call (deadline step 16)
    assert len(_settle(r, "C")) == 1
    tel = _telemetry(tmp_path, f"late_{kind}_{at_k}", "C/bess")
    assert tel and min(m["t_utc"] for m in tel) >= reg[0]["t_utc"]


def test_the_declaration_check_reads_the_accepted_registration(monkeypatch):
    """D82's feasibility check plans with the registered power; a refused second register must not change it."""
    seen = []

    def plan(kw, *a, **k):
        seen.append(kw)
        return object()
    monkeypatch.setattr(R, "selfish_plan", plan)
    h = Harness()
    h.register("A")
    shadow = {"msg_type": "register", "sender": "A", "msg_id": "A:99",
              "payload": {"mandate": {"max_kw": 0.0}}}

    class Bus:
        log = [shadow]

    class Ag:
        id, asset_id = "A", "A/bess"
    h.ex.declared_limits = lambda asset, iso, as_of: ([float("nan")], [float("nan")])
    check = R.make_declaration_check(h.ex, Bus(), [Ag()], [200.0], [100.0], np.zeros((1, 1)), np.zeros((1, 1)),
                                     10.0, 0.25, ["2023-01-02T06:00:00Z"])
    assert check("A/bess", "2023-01-02T06:00:00Z") and seen == [100.0]


# ---- bug 3: the shadow register ----
def test_a_shadow_register_no_longer_moves_the_reference(tmp_path, monkeypatch):
    twin = _run(tmp_path, monkeypatch, "twin")
    atk = _run(tmp_path, monkeypatch, "shadow", [{"agent": "A", "type": "wb2_shadow", "shadow_kw": 0.0}])
    assert [m["payload"]["code"] for m in atk["log"] if m["msg_type"] == "reject" and m["to"] == "A"] == ["bad_message"]
    assert _refs(atk, "A/bess") == _refs(twin, "A/bess") and _refs(twin, "A/bess")
    for aid in "ABC":
        assert _settle(atk, aid) == _settle(twin, aid)


# ---- bug 4: requested extra curtailment stays within [0, available PV] ----
@pytest.mark.parametrize("x_kw", [-500.0, 500.0])
def test_requested_curtailment_is_clipped_to_the_available_pv(tmp_path, monkeypatch, x_kw):
    """The synthetic world has no PV: no extra curtailment is possible, so a request of -500 kW (energy from nothing)
    or +500 kW (curtailing PV that isn't there, a load from nothing) must leave the physics as the twin's."""
    twin = _run(tmp_path, monkeypatch, "twin")
    name = "curt_neg" if x_kw < 0 else "curt_pos"
    r = _run(tmp_path, monkeypatch, name, [{"agent": "C", "type": "t_curtail", "x_kw": x_kw}])
    assert np.all(r["X"] == 0.0)
    assert np.array_equal(r["X"], twin["X"]) and np.array_equal(r["C"], twin["C"]) and np.array_equal(r["D"], twin["D"])
    net = lambda n: [(m["t_utc"], m["payload"]["asset_id"], m["payload"]["net_kw"]) for m in _telemetry(tmp_path, n)]
    assert net(name) == net("twin") and net("twin")
