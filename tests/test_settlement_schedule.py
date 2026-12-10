"""D114 (proposed, owner Dec 10): provisional peak statements on a published schedule. The default (no schedule or
end_of_run) changes nothing; daily statements state each local day after a lag, only to agents with priced steps,
and add up to the closing settlement; the closing peak_settle is unchanged. Synthetic data only."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from exchange import core as C
from exchange import messages as M
from exchange.core import Exchange

TZ = "America/Chicago"


def _ts(day: str, hours):
    """UTC strings for local (Chicago) hours on a local day."""
    out = []
    for h in hours:
        d = datetime.fromisoformat(day).replace(tzinfo=ZoneInfo(TZ)) + timedelta(hours=h)
        out.append(C.fmt_t(d.astimezone(timezone.utc)))
    return out


def _stand_in(schedule, prices, meter, ref, holds=None):
    """An Exchange stand-in (as tests/test_d56_resettle.py does) with the statement methods bound."""
    msgs = []
    ex = SimpleNamespace(
        peak_settled={t: (p, "call") for t, p in prices.items()}, step_h=0.25, step=timedelta(minutes=15),
        agents={a: {"assets": [f"{a}/bess"]} for a in meter}, settlement_rule="today",
        net_meter={f"{a}/bess": v for a, v in meter.items()}, reference={f"{a}/bess": v for a, v in ref.items()},
        settlement_reference="recorded", tz=ZoneInfo(TZ), peak_done=False,
        statement_cfg=C._statement_schedule(schedule, True), stated_days=set(), statement_no={}, _step_day={})
    ex._msg = lambda typ, to, now, payload: msgs.append({"msg_type": typ, "to": to, "t": now, **payload}) or msgs[-1]
    ex._holds = holds or (lambda aid, t: True)
    for name in ("_metered", "_local_date", "_period_key", "_next_period", "_statement_due_utc", "_local_midnight_utc", "_statements",
                 "_statement_msgs", "_peak_settle"):
        setattr(ex, name, getattr(Exchange, name).__get__(ex))
    return ex


def _world():
    d1, d2, d3 = _ts("2023-07-17", [17, 18]), _ts("2023-07-18", [17, 18]), _ts("2023-07-19", [17])
    prices = dict(zip(d1 + d2 + d3, [40.0, 60.0, 0.0, 80.0, 25.0]))      # d2's first step priced 0 (not stated)
    meter = {"A": dict(zip(d1 + d2 + d3, [-500.0, -300.0, -200.0, 100.0, -50.0])),
             "B": dict(zip(d1 + d2 + d3, [-1000.0, -1000.0, -900.0, -800.0, -700.0]))}
    ref = {"A": dict(zip(d1 + d2 + d3, [-900.0, -900.0, -900.0, -900.0, -900.0])),
           "B": dict(zip(d1 + d2 + d3, [-1000.0, -1000.0, -900.0, -800.0, -700.0]))}
    return d1, d2, d3, prices, meter, ref


def test_validation():
    assert C._statement_schedule(None, True) is None
    assert C._statement_schedule({"mode": "end_of_run"}, False) is None
    assert C._statement_schedule({"mode": "daily"}, True) == {"mode": "daily", "lag_days": 1, "hour_local": 6}
    assert C._statement_schedule({"mode": "monthly"}, True) == {"mode": "monthly", "day_of_month": 2, "hour_local": 6}
    for bad in ({"mode": "weekly"}, {"mode": "monthly", "day_of_month": 29}, {"mode": "monthly", "lag_days": 1},
                {"mode": "daily", "lag_days": 0}, {"mode": "daily", "lag_days": True},
                {"mode": "daily", "hour_local": 24}, {"mode": "daily", "extra": 1}, {"mode": "end_of_run", "lag_days": 1},
                "daily"):
        with pytest.raises(ValueError):
            C._statement_schedule(bad, True)
    with pytest.raises(ValueError, match="price_mode"):
        C._statement_schedule({"mode": "daily"}, False)


def test_message_type_registered():
    assert "peak_statement" in M.EXCHANGE_TYPES and "peak_statement" in M.REQUIRED


def test_daily_statements_on_schedule_and_closing_tail_add_up_to_the_closing_settlement():
    d1, d2, d3, prices, meter, ref = _world()
    ex = _stand_in({"mode": "daily", "lag_days": 1, "hour_local": 6}, prices, meter, ref)
    before = ex._statement_due_utc("2023-07-17")
    assert before == "2023-07-18T11:00:00Z"                     # Jul 18 06:00 CDT
    assert ex._statements("2023-07-18T10:45:00Z", final=False) == []      # not due yet
    s1 = ex._statements(before, final=False)
    assert {m["to"] for m in s1} == {"A", "B"} and all(m["msg_type"] == "peak_statement" for m in s1)
    a1 = next(m for m in s1 if m["to"] == "A")
    assert a1["period"] == {"start_utc": "2023-07-17T05:00:00Z", "end_utc": "2023-07-18T05:00:00Z"}
    assert a1["steps"] == 2 and a1["statement_no"] == 1 and a1["provisional"] and not a1["closing"]
    assert a1["next_statement_utc"] == "2023-07-19T11:00:00Z"
    assert ex._statements(before, final=False) == []               # each day once
    s2 = ex._statements("2023-07-19T11:00:00Z", final=False)
    assert {m["to"] for m in s2} == {"A", "B"} and next(m for m in s2 if m["to"] == "A")["steps"] == 1
    tail = ex._statements("2023-07-20T05:00:00Z", final=True)    # the close, before Jul 19's statement is due
    assert len(tail) == 2 and all(m["closing"] and m["next_statement_utc"] is None for m in tail)
    assert next(m for m in tail if m["to"] == "A")["statement_no"] == 3
    closing = {m["to"]: m["net_usd"] for m in Exchange._peak_settle(ex, "2023-07-20T05:00:00Z")}
    for a in ("A", "B"):
        total = sum(m["net_usd"] for m in s1 + s2 + tail if m["to"] == a)
        assert total == pytest.approx(closing[a], rel=1e-12, abs=1e-9)
    assert ex.peak_done                                           # only the closing call sets it


def test_closing_settlement_identical_with_and_without_a_schedule():
    d1, d2, d3, prices, meter, ref = _world()
    a = _stand_in(None, prices, meter, ref)
    b = _stand_in({"mode": "daily"}, prices, meter, ref)
    b._statements("2023-07-19T11:00:00Z", final=False)
    ma = [m for m in Exchange._peak_settle(a, "x")]
    mb = [m for m in Exchange._peak_settle(b, "x")]
    strip = lambda ms: [(m["to"], m["steps"], m["charge_usd"].hex(), m["refund_usd"].hex()) for m in ms]   # noqa
    assert strip(ma) == strip(mb)


def test_no_statement_for_an_agent_without_priced_steps_that_day():
    d1, d2, d3, prices, meter, ref = _world()
    # B holds nothing on Jul 17 (tenure from Jul 18)
    ex = _stand_in({"mode": "daily"}, prices, meter, ref,
                   holds=lambda aid, t: aid != "B" or t >= "2023-07-18T05:00:00Z")
    s1 = ex._statements(ex._statement_due_utc("2023-07-17"), final=False)
    assert [m["to"] for m in s1] == ["A"]


def test_hour_follows_local_wall_time_across_dst():
    ex = _stand_in({"mode": "daily", "lag_days": 1, "hour_local": 6}, {}, {"A": {}}, {"A": {}})
    assert ex._statement_due_utc("2023-03-11") == "2023-03-12T11:00:00Z"    # CDT starts Mar 12 (06:00 CDT)
    assert ex._statement_due_utc("2023-03-10") == "2023-03-11T12:00:00Z"    # 06:00 CST
    assert ex._statements("2023-03-12T11:00:00Z", final=False) == []        # nothing priced: no message


def test_exchange_publishes_the_schedule_only_when_set():
    base = dict(run_id="r", operator_id="op", metering_id="meter", clock_id="clock", zones=["z"], price_mode=True,
                settlement_reference="selfish_1p")
    on = Exchange(**base, settlement_schedule={"mode": "daily"})
    off = Exchange(**base)
    assert Exchange(**base, settlement_schedule={"mode": "end_of_run"}).config == off.config
    assert on.config["settlement_schedule"] == {"mode": "daily", "lag_days": 1, "hour_local": 6}
    assert "settlement_schedule" not in off.config and off.statement_cfg is None


@pytest.mark.parametrize("rule", ["today", "max_first_call"])
def test_real_exchange_closing_tail_statement_and_unchanged_closing_settlement(rule, monkeypatch):
    """Through the real Exchange (tests/test_max_rule's two-call world, one local day): the closing tick sends one
    closing statement per agent before peak_settle; it adds up to peak_settle, which is bit-identical to the run
    without a schedule (both settlement rules)."""
    import tests.test_max_rule as TM
    from tests.test_price_mode import P

    def run(schedule):
        got = {}

        class PS(P):
            def __init__(self, **kw):
                super().__init__(**kw, **({"settlement_schedule": schedule} if schedule else {}))

        def settle(h):
            msgs = h.send("tick", "clock", {"final": True}, t=TM.END)[1]
            got["msgs"] = msgs
            return {m["to"]: m["payload"] for m in msgs if m["msg_type"] == "peak_settle"}

        monkeypatch.setattr(TM, "P", PS)
        monkeypatch.setattr(TM, "_settle", settle)
        _, st, _, _ = TM._two_calls(rule)
        return st, got["msgs"]

    off, msgs_off = run(None)
    on, msgs_on = run({"mode": "daily", "lag_days": 1, "hour_local": 6})
    assert not [m for m in msgs_off if m["msg_type"] == "peak_statement"]
    hexed = lambda st: {a: tuple(p[k].hex() for k in ("charge_usd", "refund_usd", "net_usd")) for a, p in st.items()}  # noqa
    assert hexed(on) == hexed(off)
    stm = [m for m in msgs_on if m["msg_type"] == "peak_statement"]
    assert {m["to"] for m in stm} == set(on) and all(m["payload"]["closing"] for m in stm)
    types = [m["msg_type"] for m in msgs_on]
    assert max(i for i, t in enumerate(types) if t == "peak_statement") < types.index("peak_settle")
    for m in stm:
        assert m["payload"]["net_usd"] == pytest.approx(on[m["to"]]["net_usd"], rel=1e-12, abs=1e-9)


def test_monthly_statement_on_day_2_for_the_previous_month_and_closing_tail():
    days = ["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-02"]
    ts = [x for d in days for x in _ts(d, [17])]
    prices = dict(zip(ts, [40.0, 60.0, 30.0, 20.0]))
    meter = {"A": dict(zip(ts, [-500.0, -300.0, -200.0, -100.0]))}
    ref = {"A": dict(zip(ts, [-900.0] * 4))}
    ex = _stand_in({"mode": "monthly", "day_of_month": 2, "hour_local": 6}, prices, meter, ref)
    due = ex._statement_due_utc("2023-01-01")
    assert due == "2023-02-02T12:00:00Z"                           # Feb 2 06:00 CST
    assert ex._statements("2023-02-02T11:45:00Z", final=False) == []
    jan = ex._statements(due, final=False)
    assert len(jan) == 1 and jan[0]["steps"] == 2 and not jan[0]["closing"]
    assert jan[0]["period"] == {"start_utc": "2023-01-01T06:00:00Z", "end_utc": "2023-02-01T06:00:00Z"}
    assert jan[0]["next_statement_utc"] == "2023-03-02T12:00:00Z"
    tail = ex._statements("2023-02-03T06:00:00Z", final=True)
    assert len(tail) == 1 and tail[0]["closing"] and tail[0]["steps"] == 2
    closing = Exchange._peak_settle(ex, "2023-02-03T06:00:00Z")[0]["net_usd"]
    assert jan[0]["net_usd"] + tail[0]["net_usd"] == pytest.approx(closing, rel=1e-12, abs=1e-9)
    assert ex._next_period("2023-12-01") == "2024-01-01"
