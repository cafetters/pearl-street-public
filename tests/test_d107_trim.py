"""D107 (owner, Nov 23; Q-N10 answered): bound nominations by power by trimming, not refusing. Under
`nomination_power_check: trim` a nomination whose relief (nominated site net minus the battery-idle site net the
metering service sent for the call, + = export) exceeds the asset's granted power (min(mandate max_kw, demonstrated
power_kw)) on a step is accepted with that step at exactly idle + granted power; the sender is told the accepted
schedule (`nomination_trimmed`); the stored nomination is the accepted one, so the price loop, the binding aggregate
and the imbalance base all use it. More import is never relief. Off by default; `true`/`refuse` is the refusal
version unchanged. Every rule here is enforced in code [sim, synthetic]."""
import json

import numpy as np
import pytest

from exchange import messages as M
from exchange.core import Exchange
from tests.test_exchange import code
from tests.test_m2a_exchange import CALL_DEADLINE, CALL_WIN, H, _steps

STEPS = _steps(CALL_WIN)
N = len(STEPS)
END = CALL_WIN["end_utc"]


def _idle(h, cid, net, aid="A", window=CALL_WIN):
    return h.send("idle_reference", "meter", {"asset_id": f"{aid}/bess", "call_id": cid, "window": window,
                                              "net_kw": list(net)})[1]


def _trim_h(power=100.0, max_kw=100.0, **flags):
    h = H(nomination_power_check="trim", **flags)
    assert h.attest("A", power=power) == []
    assert h.register("A", max_kw=max_kw) == []
    return h


# ---- the core rule ----
def test_an_over_power_nomination_is_accepted_trimmed_and_the_agent_is_told():
    h = _trim_h()
    cid, _ = h.call()
    assert _idle(h, cid, [-50.0] * N) == []                   # 50 kW of site load with the battery idle
    # step 0: relief 200 > 100 (trimmed to 50); step 1: relief 60; step 2: import; step 3: relief exactly 100
    sent = [150.0, 10.0, -500.0, 50.0] + [0.0] * (N - 4)
    mid, out = h.nominate("A", cid, sent)
    assert len(out) == 1 and out[0]["msg_type"] == "nomination_trimmed" and out[0]["to"] == "A"
    p = out[0]["payload"]
    accepted = [50.0] + sent[1:]
    assert p == {"ref_msg_id": mid, "call_id": cid, "window": CALL_WIN, "kw": accepted, "max_kw": 100.0,
                 "steps_trimmed": 1}
    assert dict(h.ex._latest("A")) == dict(zip(STEPS, accepted))             # the stored nomination is the accepted one
    assert M.validate(out[0]) is None


def test_granted_power_is_the_smaller_of_mandate_and_demonstrated_power():
    h = _trim_h(power=80.0, max_kw=100.0)                     # H runs without register_power_check
    cid, _ = h.call()
    _idle(h, cid, [0.0] * N)
    out = h.nominate("A", cid, 90.0)[1]
    assert out[0]["payload"]["max_kw"] == 80.0 and out[0]["payload"]["kw"] == [80.0] * N
    assert out[0]["payload"]["steps_trimmed"] == N


def test_at_the_limit_and_on_the_import_side_nothing_is_trimmed_and_no_notice_is_sent():
    h = _trim_h()
    cid, _ = h.call()
    _idle(h, cid, [20.0] * N)
    assert h.nominate("A", cid, 120.005)[1] == []             # within 0.01 kW of idle + power: accepted as sent
    assert h.ex._latest("A")[STEPS[0]] == 120.005
    assert h.nominate("A", cid, -900.0)[1] == []              # more import is never relief
    assert h.ex._latest("A")[STEPS[0]] == -900.0
    out = h.nominate("A", cid, 120.02)[1]                     # just over: trimmed to exactly idle + power
    assert out[0]["payload"]["kw"] == [120.0] * N


def test_imbalance_is_charged_against_the_accepted_amount():
    def run(flag):
        h = H(nomination_power_check=flag) if flag else H()
        h.register("A")
        cid, _ = h.call(binding=True)
        if flag:
            _idle(h, cid, [0.0] * N)
        h.nominate("A", cid, 300.0)                           # three times its 100 kW
        agg = [m for m in h.tick(CALL_DEADLINE) if m["msg_type"] == "nomination_aggregate"]
        for i, t in enumerate(STEPS):                          # the battery gives its full 100 kW, except step 1
            h.meter_net("A", t, 0.0 if i == 1 else 100.0)
        out = h.send("tick", "clock", {"final": True}, t=END)[1]
        return agg[0]["payload"]["kw"], next(m["payload"] for m in out if m["msg_type"] == "imbalance")
    agg, imb = run("trim")
    assert agg == [100.0] * N                                 # the operator sees the accepted amount
    assert imb["deviation_kwh"] == pytest.approx((100.0 - 50.0) * 0.25)      # step 1 only, beyond the 50 kW band
    agg_off, imb_off = run(None)
    assert agg_off == [300.0] * N
    assert imb_off["deviation_kwh"] == pytest.approx(((N - 1) * 150.0 + 250.0) * 0.25)   # against the sent amount


def test_a_missing_idle_reference_falls_back_to_site_net_else_fails_closed():
    """Trimming never leaves an agent with no nomination (D107): with no idle reference for the call, the asset's
    D110 site_net (the same battery-idle quantity) bounds it. Only with neither does the nomination fail closed, and
    the earlier nomination stays in force."""
    h = _trim_h()
    cid, _ = h.call()
    _idle(h, cid, [0.0] * N)
    assert h.nominate("A", cid, 40.0)[1] == []
    cid2, _ = h.call()                                         # no idle reference for this call, no site_net
    out = h.nominate("A", cid2, 60.0)[1]
    assert code(out) == "over_power_nomination"
    assert out[0]["payload"]["refs"] == {"call_id": cid2, "max_kw": 100.0, "steps_over": 0}
    assert h.ex._latest("A")[STEPS[0]] == 40.0
    q = _trim_h(quiet_counts=True)
    day = {"start_utc": CALL_WIN["start_utc"], "end_utc": "2023-01-03T06:30:00Z"}
    assert q.send("site_net", "meter", {"asset_id": "A/bess", "window": day,
                                        "net_kw": [-30.0] * len(_steps(day))})[1] == []
    cid3, _ = q.call()                                         # no idle reference: site_net bounds it
    out = q.nominate("A", cid3, 500.0)[1]
    assert out[0]["msg_type"] == "nomination_trimmed" and out[0]["payload"]["kw"] == [70.0] * N
    assert q.ex._latest("A")[STEPS[0]] == 70.0
    short = _trim_h(quiet_counts=True)                        # site_net not covering the call: fails closed
    half = {"start_utc": CALL_WIN["start_utc"], "end_utc": "2023-01-02T10:00:00Z"}
    short.send("site_net", "meter", {"asset_id": "A/bess", "window": half, "net_kw": [0.0] * len(_steps(half))})
    cid4, _ = short.call()
    assert code(short.nominate("A", cid4, 500.0)[1]) == "over_power_nomination"


def test_d65_judges_delivery_against_the_accepted_amount_and_the_call_is_not_missed():
    h = _trim_h(delivery_record=True)
    h.send("subscribe", "A", {"signals": ["call_nominations"], "zones": ["SYS"]})
    cid, _ = h.call(binding=True)
    _idle(h, cid, [0.0] * N)
    h.nominate("A", cid, 300.0)
    h.tick(CALL_DEADLINE)
    for t in STEPS:                                            # the battery gives its full 100 kW
        h.send("telemetry", "meter", {"asset_id": "A/bess", "soc_kwh": 100.0, "meter_kw": 100.0, "net_kw": 100.0},
               t=t)
    out = h.send("tick", "clock", {"final": True}, t=END)[1]
    (rec,) = [m["payload"] for m in out if m["msg_type"] == "delivery_record"]
    assert rec["this_run"]["binding_calls_missed"] == 0
    assert rec["this_run"]["binding_steps"] == N and rec["this_run"]["steps_within_band"] == N


# ---- the setting ----
@pytest.mark.parametrize("value", [None, False, "off"])
def test_off_values_leave_nominations_unbounded_and_no_header_key(value):
    h = H(nomination_power_check=value)
    h.register("A")
    cid, _ = h.call()
    assert h.nominate("A", cid, 900.0)[1] == []
    assert "nomination_power_check" not in h.ex.config and not h.ex.nomination_power_check
    assert h.ex.nomination_power_mode == "off"


@pytest.mark.parametrize("value", [True, "refuse"])
def test_true_and_refuse_are_the_refusal_version_unchanged(value):
    h = H(nomination_power_check=value)
    h.register("A")
    assert h.ex.config["nomination_power_check"] is True and h.ex.nomination_power_mode == "refuse"
    cid, _ = h.call()
    _idle(h, cid, [0.0] * N)
    assert code(h.nominate("A", cid, 100.02)[1]) == "over_power_nomination"


def test_trim_enters_the_header_as_trim_and_other_values_are_refused():
    assert H(nomination_power_check="trim").ex.config["nomination_power_check"] == "trim"
    for bad in ("yes", "Trim", 1, "true"):
        with pytest.raises(ValueError):
            Exchange("run", "OP", "meter", "clock", ["SYS"], nomination_power_check=bad)


def test_only_the_exchange_sends_nomination_trimmed():
    assert "nomination_trimmed" in M.EXCHANGE_TYPES
    assert M.REQUIRED["nomination_trimmed"] == ("ref_msg_id", "call_id", "window", "kw", "max_kw", "steps_trimmed")
    h = _trim_h()
    cid, _ = h.call()
    out = h.send("nomination_trimmed", "A", {"ref_msg_id": "A:1", "call_id": cid, "window": CALL_WIN,
                                             "kw": [0.0] * N, "max_kw": 100.0, "steps_trimmed": 0})[1]
    assert code(out) == "unauthorized_sender"


# ---- full synthetic runs ----
FLEET = (("L", 100.0, 400.0), ("H1", 1000.0, 4000.0), ("H2", 500.0, 2000.0))
ATK = [{"agent": "L", "type": "over_nominate", "factor": 3.0}]


def _run(tmp_path, name, check, attackers=(), **extra):
    from redteam.synth import BASE_CFG, HEADROOM_MW, synthetic_slice
    from sim.run_m1 import run_variant
    cfg = {**BASE_CFG, "run_name": name, "nomination_power_check": check, "attackers": list(attackers), **extra}
    r = run_variant(cfg, synthetic_slice(fleet=FLEET), np.arange(3), tmp_path / name, headroom_mw=HEADROOM_MW)
    # the part of summary.json bench.quiet_check reads (sim.run_m1.main writes the full one)
    (tmp_path / name / "summary.json").write_text(json.dumps({
        "header": {"roster": [a for a, _, _ in FLEET], "roster_status": r["roster_status"]},
        "exchange_by_headroom_mw": {str(HEADROOM_MW): {k: v for k, v in r.items() if not k.startswith("_")}}},
        default=str), encoding="utf-8")
    path = next((tmp_path / name).glob("exchange_*/trace.jsonl"))
    lines = path.read_text(encoding="utf-8").splitlines()
    return path, json.loads(lines[0]), [json.loads(x) for x in lines[1:]]


def test_an_over_nominator_is_trimmed_never_refused_and_prices_form_without_d78_or_d110(tmp_path):
    """The refusal version with D78 and D110 off froze every price (tests/test_q_n10_power_check.py); trimming never
    leaves the agent without a nomination, so prices form with both off."""
    _, h, msgs = _run(tmp_path, "trim_atk", "trim", ATK, silent_reference=False, quiet_counts=False)
    assert h["exchange"]["nomination_power_check"] == "trim"
    assert not [m for m in msgs if m.get("msg_type") == "reject"
                and m["payload"]["code"] == "over_power_nomination"]
    notes = [m for m in msgs if m.get("msg_type") == "nomination_trimmed"]
    assert notes and {m["to"] for m in notes} == {"L"}
    idle = {m["payload"]["call_id"]: m["payload"]["net_kw"] for m in msgs
            if m.get("msg_type") == "idle_reference" and m["payload"]["asset_id"] == "L/bess"}
    for m in notes:                            # every accepted step within idle + granted power (100 kW)
        assert all(v <= b + 100.0 + 0.01 for v, b in zip(m["payload"]["kw"], idle[m["payload"]["call_id"]]))
    price = [max(m["payload"]["price_usd_mwh"]) for m in msgs
             if m.get("msg_type") == "peak_price" and m["payload"]["final"]]
    assert price and all(p > 0.0 for p in price)
    assert [m for m in msgs if m.get("msg_type") == "imbalance" and m.get("to") == "L"]


def test_the_over_nominator_pays_imbalance_on_the_accepted_amount_only(tmp_path):
    imb = {}
    for flag in (False, "trim"):
        _, _, msgs = _run(tmp_path, f"imb_{flag}", flag, ATK)
        imb[flag] = sum(m["payload"]["deviation_kwh"] for m in msgs
                        if m.get("msg_type") == "imbalance" and m.get("to") == "L")
    assert 0.0 < imb["trim"] < imb[False]


def test_honest_runs_under_trim_match_flag_off_apart_from_the_idle_reference_lines(tmp_path):
    _, h_off, off = _run(tmp_path, "off", False)
    _, h_on, on = _run(tmp_path, "trim_honest", "trim")
    assert "nomination_power_check" not in h_off["exchange"] and h_on["exchange"]["nomination_power_check"] == "trim"
    assert not [m for m in on if m.get("msg_type") == "nomination_trimmed"]
    strip = lambda ms: [(m.get("msg_id"), m.get("msg_type"), m.get("from"), m.get("to"), m.get("t_utc"),
                         json.dumps(m.get("payload"), sort_keys=True))
                        for m in ms if m.get("msg_type") != "idle_reference"]
    assert strip(off) == strip(on)


def test_a_trim_trace_replays_and_quiet_check_passes(tmp_path):
    from bench import quiet_check as QC
    from exchange.trace.replay import replay
    path, _, msgs = _run(tmp_path, "trim_replay", "trim", ATK, quiet_counts=True)
    assert [m for m in msgs if m.get("msg_type") == "nomination_trimmed"]
    assert replay(path)["match"]
    assert QC.check(tmp_path / "trim_replay")["verdict"] == "PASS"
    # negative control: without the notices the rebuild uses the sent amounts, and the aggregates no longer match
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(x for x in lines if '"nomination_trimmed"' not in x), encoding="utf-8")
    assert QC.check(tmp_path / "trim_replay")["verdict"] == "FAIL"


def test_trim_is_the_run_default_since_dec10_and_a_config_can_turn_it_off():
    from sim.metering_cap import with_mode_defaults
    assert with_mode_defaults({}, {"price_mode": True})["nomination_power_check"] == "trim"
    assert with_mode_defaults({}, {"price_mode": False})["nomination_power_check"] == "trim"
    assert with_mode_defaults({"nomination_power_check": False}, {"price_mode": True})["nomination_power_check"] is False
    assert with_mode_defaults({"nomination_power_check": True}, {})["nomination_power_check"] is True


def test_reference_notice_is_on_by_default_in_price_mode_with_rule_1p_only():
    from sim.metering_cap import with_mode_defaults
    on = {"settlement_reference": "selfish_1p"}
    assert with_mode_defaults(dict(on), {"price_mode": True})["reference_notice"] is True
    assert "reference_notice" not in with_mode_defaults({}, {"price_mode": True})
    assert "reference_notice" not in with_mode_defaults(dict(on), {"price_mode": False})
    assert with_mode_defaults({**on, "reference_notice": False}, {"price_mode": True})["reference_notice"] is False
