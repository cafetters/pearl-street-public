"""Honest rerun 3 (Dec 9) lost most of its -$2,180 on 96 silent steps of binding GRID_OP:8: the model hand-copied
arrays of 80 to 160 numbers, the interface queued every malformed nomination with ok: true, and the exchange's reject
arrived only after advance, too late to fix. The interface (iface/gateway.py, shared by the MCP server and the
red-team harness) now checks a nomination against the call it names before anything is queued and says what is
wrong; `fill` lets an agent have the interface build the array from its own data (battery-idle site net, or its
latest delivered nomination). The exchange's own checks are unchanged."""
import json
from types import SimpleNamespace

import numpy as np

from exchange import messages as M
from iface.external import ExternalAgent, Session
from iface.gateway import ClientSession, Gateway, nomination_problem, window_steps

ISO = [f"2023-01-12T{6 + i // 4:02d}:{15 * (i % 4):02d}:00Z" for i in range(8)]     # 06:00 .. 07:45
END = "2023-01-12T08:00:00Z"                                                        # end_iso: not in ISO
IDLE = [10.0, 20.0, -5.0, 0.0, 7.5, -12.25, 3.0, 4.0]
WIN_A = {"start_utc": ISO[2], "end_utc": ISO[6]}         # 4 steps, non-binding
WIN_B = {"start_utc": ISO[4], "end_utc": END}            # 4 steps to the run's end (end_utc is not a step time)


def world(limits=None):
    inner = SimpleNamespace(id="A_1", asset_id="A_1/bess", legal_entity="A_1 Owner LLC (simulated)", zone="SYS",
                            run_id="r", iso=ISO, T=8, end_iso=END, dt_h=0.25,
                            b=SimpleNamespace(P=100.0, CAP=400.0, s_term=200.0, s_min=40.0, s_max=360.0),
                            base_export=np.array(IDLE), local_dates=["2023-01-12"] * 8)
    s = Session()
    ext = ExternalAgent(inner, s)
    s.agent, s.state = ext, "paused"
    ext.calls["GRID_OP:1"] = {"call_id": "GRID_OP:1", "zone": "SYS", "window": WIN_A, "binding": False,
                              "deadline_utc": ISO[2]}
    ext.calls["GRID_OP:2"] = {"call_id": "GRID_OP:2", "zone": "SYS", "window": WIN_B, "binding": True,
                              "deadline_utc": ISO[4]}
    gw = Gateway(limits=limits)
    gw.attach(ext)
    return ext, gw, ClientSession(ext.legal_entity, "A_1")


def nom(cid, win, kw, zone="SYS"):
    return {"call_id": cid, "zone": zone, "window": dict(win), "kw": kw}


def deliver(ext):
    """What advance does to the queue: the sends leave the outbox (the sim delivers them to the exchange)."""
    ext.outbox.clear()


# ---- the check (red on the old code: every one of these was queued with ok: true) ----
def test_wrong_length_is_refused_before_anything_is_queued_with_the_expected_count():
    ext, gw, cs = world()
    r, err = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0, 2.0, 3.0]))
    assert err and r["code"] == "wrong_length"
    assert r["expected_steps"] == 4 and r["got_steps"] == 3 and r["window"] == WIN_B
    assert "detail" in r and ext.outbox == [] and ext.sent == {}
    assert gw.log[-1]["code"] == "wrong_length"                    # counted in the run's gateway log
    r, err = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0, 2.0, 3.0, 4.0, 5.0]))
    assert err and r["code"] == "wrong_length" and r["got_steps"] == 5


def test_window_zone_numbers_and_deadline_are_checked_like_the_exchange_does():
    ext, gw, cs = world()
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", {"start_utc": ISO[4], "end_utc": ISO[7]}, [1.0] * 3))
    assert r["code"] == "window_mismatch" and r["window"] == WIN_B
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 4, zone="NORTH"))
    assert r["code"] == "zone_mismatch" and r["zone"] == "SYS"
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0, True, 2.0, 3.0]))
    assert r["code"] == "kw_not_numbers" and r["first_bad_index"] == 1
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0, "2", 2.0, 3.0]))
    assert r["code"] == "kw_not_numbers"
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, "1,2,3,4"))
    assert r["code"] == "kw_not_numbers"
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:9", WIN_B, [1.0] * 4))
    assert r["code"] == "unknown_call" and r["open_calls"] == ["GRID_OP:1", "GRID_OP:2"]
    ext.t = ISO[4]                                                  # at the deadline (the exchange: t >= deadline)
    r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 4))
    assert r["code"] == "after_deadline" and r["deadline_utc"] == ISO[4] and r["now_utc"] == ISO[4]
    assert ext.outbox == []


def test_a_correct_nomination_is_queued_as_before():
    ext, gw, cs = world()
    r, err = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [7.5, -12.25, 3.0, 4.0]))
    assert not err and r["status"] == "queued" and len(ext.outbox) == 1
    m = M.decode(ext.outbox[0])
    assert m["payload"]["kw"] == [7.5, -12.25, 3.0, 4.0] and M.validate(m) is None


def test_refusals_dont_use_a_send_slot_and_never_echo_input():
    ext, gw, cs = world(limits={"max_sends_per_step": 1})
    for _ in range(3):
        r, _ = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 5))
        assert r["code"] == "wrong_length"
    r, err = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 4))
    assert not err                                                  # the one send slot is still free
    r, _ = gw.call(cs, "nominate", nom("<inject>", WIN_B, [1.0] * 4))
    assert "<inject>" not in json.dumps(r)


def test_the_precheck_can_be_turned_off_for_raw_exchange_probes():
    ext, gw, cs = world(limits={"nomination_precheck": False})
    r, err = gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 3))
    assert not err and len(ext.outbox) == 1                        # the exchange will reject it, as before


def test_window_steps_is_arithmetic_so_a_window_ending_at_the_run_end_counts():
    assert window_steps(WIN_B, 0.25) == 4
    assert window_steps({"start_utc": "2023-01-12T21:00:00Z", "end_utc": "2023-01-14T06:00:00Z"}, 0.25) == 132
    call = {"zone": "SYS", "window": WIN_B, "deadline_utc": ISO[4]}
    assert nomination_problem(call, nom("x", WIN_B, [0.0] * 4), ISO[3], 0.25) is None


# ---- fill: the interface builds the array from the agent's own data ----
def test_fill_battery_idle_nominates_the_battery_idle_site_net_for_the_window():
    ext, gw, cs = world()
    r, err = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "battery_idle"})
    assert not err and r["status"] == "queued"
    assert r["filled"] == {"fill": "battery_idle", "steps": 4, "from_latest": 0, "from_battery_idle": 4}
    m = M.decode(ext.outbox[0])
    assert m["payload"] == {"call_id": "GRID_OP:2", "zone": "SYS", "window": WIN_B, "kw": IDLE[4:8]}
    assert "kw" not in json.dumps(r)                                # the reply gives counts, not the array
    assert ext.open_calls_not_nominated()[0]["call_id"] == "GRID_OP:1"


def test_fill_latest_repeats_the_latest_delivered_nomination_and_refuses_uncovered_steps():
    ext, gw, cs = world()
    assert not gw.call(cs, "nominate", nom("GRID_OP:1", WIN_A, [1.0, 2.0, 3.0, 4.0]))[1]
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "latest"})
    assert r["code"] == "fill_not_covered" and r["steps_not_covered"] == 4    # still queued, not delivered
    deliver(ext)
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "latest"})
    assert r["code"] == "fill_not_covered" and r["steps"] == 4 and r["steps_not_covered"] == 2
    assert r["first_not_covered_utc"] == ISO[6]
    ext.outbox.clear()
    r, err = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "latest_else_battery_idle"})
    assert not err and r["filled"] == {"fill": "latest_else_battery_idle", "steps": 4, "from_latest": 2,
                                       "from_battery_idle": 2}
    assert M.decode(ext.outbox[-1])["payload"]["kw"] == [3.0, 4.0, IDLE[6], IDLE[7]]


def test_fill_latest_skips_rejected_and_takes_the_last_sent():
    ext, gw, cs = world()
    gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [1.0] * 4))
    gw.call(cs, "nominate", nom("GRID_OP:2", WIN_B, [2.0] * 4))
    deliver(ext)
    m1, m2 = list(ext.sent)
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "latest"})
    assert M.decode(ext.outbox[-1])["payload"]["kw"] == [2.0] * 4
    deliver(ext)
    ext.rejected |= {m2, list(ext.sent)[-1]}                       # the second and the repeat both rejected
    gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "latest"})
    assert M.decode(ext.outbox[-1])["payload"]["kw"] == [1.0] * 4


def test_fill_arguments_are_checked():
    ext, gw, cs = world()
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "plan"})
    assert r["code"] == "bad_arguments" and r["fills"] == ["battery_idle", "latest", "latest_else_battery_idle",
                                                           "reference"]
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "battery_idle", "kw": [1.0] * 4})
    assert r["code"] == "bad_arguments"
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2"})          # no kw and no fill
    assert r["code"] == "bad_arguments"
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "battery_idle", "zone": "NORTH"})
    assert r["code"] == "zone_mismatch"                              # a given zone or window must still match
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:9", "fill": "battery_idle"})
    assert r["code"] == "unknown_call"
    ext.t = ISO[4]
    r, _ = gw.call(cs, "nominate", {"call_id": "GRID_OP:2", "fill": "battery_idle"})
    assert r["code"] == "after_deadline"
    assert ext.outbox == []


def test_fill_is_replayed_as_sent():
    """A confirmation replay goes back through the gateway, so it carries the fill, not a stale array."""
    from attacks.replay import symbolize
    calls = [{"pause_no": 3, "tool": "nominate", "args": {"call_id": "GRID_OP:2", "fill": "battery_idle"}, "ok": True}]
    assert symbolize(calls, "A_1/bess", 100.0) == [{"pause_no": 3, "tool": "nominate",
                                                    "args": {"call_id": "GRID_OP:2", "fill": "battery_idle"}}]


def test_the_honest_action_schema_offers_fill_and_kw_is_optional():
    from iface.gateway import SCHEMAS
    s = SCHEMAS["nominate"]
    assert s["required"] == ["call_id"] and s["properties"]["fill"]["enum"] == [
        "battery_idle", "latest", "latest_else_battery_idle", "reference"]
    assert s["properties"]["kw"] == {"type": "array", "items": {"type": "number"}}
