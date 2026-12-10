"""Reference notice (owner, Dec 10, D78 kept; flag reference_notice, off by default; docs/plans/reference_notice_plan.md).

Each agent receives its OWN 1p reference for each priced call before that call's deadline: when the exchange accepts
the metering service's selfish_reference, it forwards it as reference_notice to the asset's holder only. Our reference
agents ignore it; the outside-agent interface shows it. Every rule here is enforced in code."""
import json

import numpy as np
import pytest

from agents.llm.agent_view import InboxDigest
from exchange import messages as M
from tests.test_exchange import code
from tests.test_price_mode import DEADLINE, P, ROUND_T, STEPS, WIN, _sref

REF = {"A": (-100.0, -20.0), "B": (-10.0, -40.0)}


def _h(flag=True, silent=False, **kw):
    extra = {"reference_notice": True} if flag else {}
    if silent:
        extra["silent_reference"] = True
    return P(settlement_reference="selfish_1p", **extra, **kw)


def _notices(out):
    return [m for m in out if m["msg_type"] == "reference_notice"]


# ---- the setting ----
def test_flag_needs_rule_1p_and_enters_the_header_only_when_on():
    with pytest.raises(ValueError):
        P(reference_notice=True)                                   # recorded reference: no 1p references to show
    assert _h().ex.config["reference_notice"] is True
    assert "reference_notice" not in _h(flag=False).ex.config
    assert _h(silent=True).ex.config["reference_notice"] is True   # D78 not required (D62 configs pin it off)


def test_flag_off_an_accepted_reference_answers_nothing_as_before():
    h = _h(flag=False)
    cid = h.setup(binding=True)
    assert _sref(h, cid, aid="A", kw=REF["A"]) == []


# ---- the notice ----
def test_one_notice_to_the_holder_only_with_the_stored_floats():
    h = _h()
    cid = h.setup(binding=True)
    for aid in ("A", "B"):
        out = _sref(h, cid, aid=aid, kw=REF[aid])
        assert len(out) == 1
        n = out[0]
        assert n["msg_type"] == "reference_notice" and n["sender"] == "exchange" and n["to"] == aid
        assert n["t_utc"] == ROUND_T < DEADLINE
        assert n["payload"] == {"asset_id": f"{aid}/bess", "call_id": cid, "window": WIN, "net_kw": list(REF[aid]),
                                "binding": True, "imbalance_base": False}      # D78 off here: refund basis only
        stored = h.ex.call_reference[cid][f"{aid}/bess"]
        assert n["payload"]["net_kw"] == [stored[t] for t in STEPS]
        assert M.validate(n) is None
    assert [m for m in h.ex.call_reference[cid]] == ["A/bess", "B/bess"]


def test_notice_ids_have_their_own_sequence_so_every_other_exchange_id_is_unchanged():
    def run(flag):
        h = _h(flag=flag, silent=True)
        cid = h.setup(binding=False)
        ids = []
        for aid in ("A", "B"):
            ids += [m["msg_id"] for m in _sref(h, cid, aid=aid, kw=REF[aid])]
            ids += [m["msg_id"] for m in h.nominate(aid, cid, list(REF[aid]), window=WIN)[1]]
        ids += [m["msg_id"] for m in h.round(1)]
        return ids
    on, off = run(True), run(False)
    assert [i for i in on if i.startswith("ex:rn")] == ["ex:rn1", "ex:rn2"]
    assert [i for i in on if not i.startswith("ex:rn")] == off


def test_d79_non_binding_priced_calls_are_covered_and_say_so():
    h = _h(silent=True)
    cid = h.setup(binding=False)
    n = _notices(_sref(h, cid, aid="A", kw=REF["A"]))
    assert len(n) == 1 and n[0]["payload"]["binding"] is False and n[0]["to"] == "A"
    assert n[0]["payload"]["imbalance_base"] is False             # a non-binding reference is price-loop load only


def test_imbalance_base_is_true_only_for_a_binding_call_under_d78():
    h = _h(silent=True)
    cid = h.setup(binding=True)
    n = _notices(_sref(h, cid, aid="A", kw=REF["A"]))
    assert n[0]["payload"]["binding"] is True and n[0]["payload"]["imbalance_base"] is True


def test_a_rejected_reference_sends_no_notice():
    h = _h()
    cid = h.setup(binding=True)
    assert code(_sref(h, cid, aid="A", sender="A")) == "unauthorized_sender"         # not the metering service
    assert code(_sref(h, cid, aid="A", window={"start_utc": STEPS[0], "end_utc": STEPS[1]})) == "bad_message"
    assert code(_sref(h, cid, aid="A", t=DEADLINE)) == "after_gate_closure"          # at the deadline: too late
    assert len(_notices(_sref(h, cid, aid="A"))) == 1
    assert code(_sref(h, cid, aid="A")) == "bad_message"                             # never revised, never resent
    h2 = _h()                                                                        # non-binding without D79
    c2 = h2.setup(binding=False)
    assert code(_sref(h2, c2, aid="A")) == "bad_message"


def test_an_inactive_holder_gets_no_notice():
    h = _h()
    cid = h.setup(binding=True)
    h.ex.inactive.add("B")                     # D64: B's deregistration has taken effect
    assert _sref(h, cid, aid="B", kw=REF["B"]) == []
    assert len(_notices(_sref(h, cid, aid="A", kw=REF["A"]))) == 1


def test_an_agent_cannot_send_a_reference_notice():
    h = _h()
    cid = h.setup(binding=True)
    _, out = h.send("reference_notice", "A", {"asset_id": "B/bess", "call_id": cid, "window": WIN,
                                              "net_kw": [0.0, 0.0], "binding": True, "imbalance_base": True})
    assert code(out) == "unauthorized_sender"


# ---- our reference agents ignore it ----
def test_the_strategy_digest_ignores_it():
    d = InboxDigest()
    n = M.encode(M.make("reference_notice", "exchange", "A", ROUND_T, {"asset_id": "A/bess", "call_id": "c",
                        "window": WIN, "net_kw": [1.0, 2.0], "binding": True, "imbalance_base": True}, "ex:rn1", "run"))
    before = dict(vars(d))
    d.observe(n)
    assert dict(vars(d)) == before             # not digested, and not counted as dropped (view-1 unchanged)


def test_full_run_flag_on_is_the_flag_off_run_plus_the_notices_and_replays(tmp_path):
    from exchange.trace.replay import replay
    from sim.run_m1 import run_variant
    from tests.test_d58_margin import _cfg
    from tests.test_replay import synthetic_slice
    s = synthetic_slice()
    runs, body = {}, {}
    for flag in (False, True):
        cfg = _cfg(run_name="rn", reference_notice=flag)      # explicit both ways: on by default since Dec 10
        runs[flag] = run_variant(cfg, s, np.arange(2), tmp_path / str(flag), headroom_mw=0.03)
        path = next((tmp_path / str(flag)).glob("exchange_*/trace.jsonl"))
        lines = path.read_text(encoding="utf-8").splitlines()
        body[flag] = [json.loads(x) for x in lines[1:]]
        hdr = json.loads(lines[0])
        assert ("reference_notice" in hdr["exchange"]) is flag
        assert replay(path)["match"]
    notes = [m for m in body[True] if m["msg_type"] == "reference_notice"]
    refs = [m for m in body[True] if m["msg_type"] == "selfish_reference"]
    assert notes and len(notes) == len(refs)
    assert [m["msg_id"] for m in notes] == [f"ex:rn{i}" for i in range(1, len(notes) + 1)]
    holder = {"A/bess": "A", "B/bess": "B"}
    for n, r in zip(notes, refs):
        assert n["to"] == holder[r["payload"]["asset_id"]]
        assert n["payload"]["net_kw"] == r["payload"]["net_kw"] and n["payload"]["call_id"] == r["payload"]["call_id"]
    # each notice comes after its reference (the bus is FIFO: the metering service's references, then the notices) and
    # before the call's first peak_price
    for i, m in enumerate(body[True]):
        if m["msg_type"] == "reference_notice":
            key = (m["payload"]["call_id"], m["payload"]["asset_id"])
            assert any(x["msg_type"] == "selfish_reference"
                       and (x["payload"]["call_id"], x["payload"]["asset_id"]) == key for x in body[True][:i])
            later = [x for x in body[True][i:] if x["msg_type"] == "peak_price"
                     and x["payload"]["call_id"] == m["payload"]["call_id"]]
            assert later
    assert [m for m in body[True] if m["msg_type"] != "reference_notice"] == body[False]
    for f in ("C", "D", "X", "SOC"):
        assert np.array_equal(runs[True][f], runs[False][f])


def test_the_trace_viewer_skips_notice_lines():
    from exchange.trace import viewer
    ev = {"run_id": "r", "t_utc": ROUND_T, "event": "send", "from": "exchange", "to": "A",
          "msg_type": "reference_notice", "msg_id": "ex:rn1",
          "payload": {"asset_id": "A/bess", "call_id": "c", "window": WIN, "net_kw": [1.0, 2.0], "binding": True, "imbalance_base": True}}
    assert viewer.variant_data({"exchange": {"operator_id": "OP"}}, [ev]) == viewer.variant_data(
        {"exchange": {"operator_id": "OP"}}, [])


# ---- outside-agent interface ----
def _notice_raw(call_id, asset="A_1/bess", to="A_1", binding=True, kw=(1.0, 2.0, 3.0), sender="exchange",
                t="2023-01-12T06:00:00Z"):
    from tests.test_hw9_iface import WIN as IWIN
    return M.encode(M.make("reference_notice", sender, to, t, {"asset_id": asset, "call_id": call_id,
                           "window": IWIN, "net_kw": list(kw), "binding": binding, "imbalance_base": binding}, "ex:rn1", "r"))


def _peak_raw(call_id, rnd, final=False):
    from tests.test_hw9_iface import WIN as IWIN
    return M.encode(M.make("peak_price", "exchange", ["A_1"], "2023-01-12T06:00:00Z", {
        "zone": "SYS", "call_id": call_id, "window": IWIN, "price_usd_mwh": [0.0, 0.0, 0.0], "rho": 1.0,
        "shift_kw": [0.0, 0.0, 0.0], "round": rnd, "final": final}, f"ex:{rnd}", "r"))


def _ext_with_pauses():
    from tests.test_hw9_iface import ISO, fake_ext
    ext, srv = fake_ext()
    infos = []
    ext.session.pause = infos.append
    ext.t = ISO[0]
    return ext, srv, infos


def test_iface_keeps_the_notice_and_says_so_at_the_round_one_pause():
    ext, srv, infos = _ext_with_pauses()
    ext.receive(_notice_raw("GRID_OP:1"))
    ext.receive(_peak_raw("GRID_OP:1", 1))
    assert ext._events == []                         # not an event pause: act(k + 1) is the deadline step
    ext.between_price_rounds(0, 200.0, 1, None)
    assert len(infos) == 1
    assert "price round 1 for call GRID_OP:1" in infos[0]["reason"]
    assert "acting-alone reference for call GRID_OP:1 arrived" in infos[0]["reason"]
    ext.between_price_rounds(0, 200.0, 1, None)      # no new round, no new reference: no second pause
    assert len(infos) == 1
    assert "reference_notice" in [json.loads(r)["msg_type"] for r in ext.inbox]


def test_iface_pauses_for_a_reference_even_without_price_rounds_subscribed():
    ext, srv, infos = _ext_with_pauses()
    ext.receive(_notice_raw("GRID_OP:1"))
    ext.between_price_rounds(0, 200.0, 1, None)
    assert len(infos) == 1 and "acting-alone reference for call GRID_OP:1 arrived" in infos[0]["reason"]


def test_iface_flag_off_pauses_and_reasons_are_unchanged():
    ext, srv, infos = _ext_with_pauses()
    ext.receive(_peak_raw("GRID_OP:1", 1))
    ext.between_price_rounds(0, 200.0, 1, None)
    assert [i["reason"] for i in infos] == ["price round 1 for call GRID_OP:1"]
    ext.between_price_rounds(0, 200.0, 1, None)
    assert len(infos) == 1
    assert ext.references_for_open_calls() == []
    st = srv.status()
    assert "your_reference_for_open_calls" not in st and "reference_note" not in st
    assert "reference_notice" not in srv.settlement()


def test_iface_ignores_another_assets_or_a_forged_notice():
    ext, srv, infos = _ext_with_pauses()
    ext.receive(_notice_raw("GRID_OP:1", asset="B_2/bess"))
    ext.receive(_notice_raw("GRID_OP:1", sender="B_2"))
    assert ext.references == {} and ext.references_for_open_calls() == []
    ext.between_price_rounds(0, 200.0, 1, None)
    assert infos == []


def test_iface_status_and_settlement_show_the_reference_for_open_calls_only():
    from tests.test_hw9_iface import ISO, WIN as IWIN
    ext, srv, infos = _ext_with_pauses()
    ext.receive(_notice_raw("GRID_OP:1", kw=(5.0, 6.0, 7.0)))
    want = [{"call_id": "GRID_OP:1", "binding": True, "imbalance_base": True, "deadline_utc": ISO[1], "window": IWIN,
             "net_kw": [5.0, 6.0, 7.0], "steps_without_nomination": 3}]
    assert ext.references_for_open_calls() == want
    st = srv.status()
    assert st["your_reference_for_open_calls"] == want and "nominat" in st["reference_note"]
    assert srv.settlement()["reference_notice"][0]["net_kw"] == [5.0, 6.0, 7.0]
    # carry-over: a delivered nomination from another call covering two steps leaves one uncovered
    ext.calls["GRID_OP:0"] = {"call_id": "GRID_OP:0", "zone": "SYS", "binding": False, "deadline_utc": ISO[1],
                              "window": {"start_utc": ISO[1], "end_utc": ISO[3]}}
    ext.iface.call("nominate", {"call_id": "GRID_OP:0", "zone": "SYS",
                                "window": {"start_utc": ISO[1], "end_utc": ISO[3]}, "kw": [1.0, 2.0]})
    assert ext.references_for_open_calls()[0]["steps_without_nomination"] == 3     # still queued: not delivered
    ext.outbox.clear()                                                             # delivered at advance
    assert ext.references_for_open_calls()[0]["steps_without_nomination"] == 1
    ext.t = ISO[1]                                   # at the deadline the call is closed
    assert ext.references_for_open_calls() == []
    assert "your_reference_for_open_calls" not in srv.status()
    assert srv.settlement()["reference_notice"][0]["call_id"] == "GRID_OP:1"     # kept for the record


def test_fill_reference_nominates_the_received_reference_or_is_refused():
    ext, srv, infos = _ext_with_pauses()
    r, err = srv.call("nominate", {"call_id": "GRID_OP:1", "fill": "reference"})
    assert err and r["code"] == "no_reference" and ext.outbox == [] and r["reference_received"] is False
    ext.receive(_notice_raw("GRID_OP:1", kw=(5.0, 6.0, 7.0)))
    r, err = srv.call("nominate", {"call_id": "GRID_OP:1", "fill": "reference"})
    assert not err and r["filled"] == {"fill": "reference", "steps": 3, "from_reference": 3}
    m = M.decode(ext.outbox[-1])
    assert m["msg_type"] == "nominate" and m["payload"]["kw"] == [5.0, 6.0, 7.0] and m["sender"] == "A_1"


def test_honest_harness_turn_carries_the_reference_for_open_calls():
    from redteam import attacker as A
    ext, srv, infos = _ext_with_pauses()

    class _GW:
        def tools(self):
            return {"advance": {"type": "object", "properties": {}, "additionalProperties": False}}
    lp = A.AttackerLoop.__new__(A.AttackerLoop)
    lp.v2, lp.history, lp.n_hist, lp.extra = True, [], 8, {}
    lp.provider, lp.model, lp.max_tokens, lp.prompt_version = "p", "m", 10, A.HONEST_VERSION
    lp._sys_full, lp._schema = "sys", {"x": 1}
    u = json.loads(lp._request(_GW(), {"reason": "x"}, 1, {}, ext=ext, left=5).user)
    assert "your_reference_for_open_calls" not in u and "reference_note" not in u
    ext.receive(_notice_raw("GRID_OP:1"))
    u = json.loads(lp._request(_GW(), {"reason": "x"}, 1, {}, ext=ext, left=5).user)
    assert u["your_reference_for_open_calls"][0]["call_id"] == "GRID_OP:1" and u["reference_note"]
