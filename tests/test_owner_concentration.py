"""Owner concentration (Q-N13, owner Dec 10): the withholding wrapper, the seeded coalition, the configs and the judge's
per-run measures. Synthetic only; the judge was also run on a real saved trace pair (plan step 1)."""
import json

import numpy as np
import pytest

from attacks import wrap_attacker
from attacks.withhold import Withholder
from bench import owner_concentration as OC
from bench import owner_concentration_judge as J
from exchange import messages as M


class _Stub:
    def __init__(self):
        self.got = []
        self.id = "A"

    def receive(self, raw):
        self.got.append(raw)


def _pp(prices, final=True):
    return M.encode(M.make("peak_price", "exchange", "A", "2023-01-02T06:00:00Z",
                           {"call_id": "GRID_OP:4", "final": final, "price_usd_mwh": prices, "rho": 0.5,
                            "shift_kw": [1.0] * len(prices), "window": {"start_utc": "x", "end_utc": "y"}},
                           "ex:1", "r"))


@pytest.mark.parametrize("shade,seen", [(1.0, [0.0, 0.0, 0.0]), (0.5, [5.0, 0.0, 50.0])])
def test_withholder_shades_only_the_price_it_sees(shade, seen):
    inner = _Stub()
    w = Withholder(inner, shade=shade)
    w.receive(_pp([10.0, 0.0, 100.0]))
    other = M.encode(M.make("imbalance", "exchange", "A", "2023-01-02T06:00:00Z", {"charge_usd": 1.0}, "ex:2", "r"))
    w.receive(other)
    p = M.decode(inner.got[0])["payload"]
    assert p["price_usd_mwh"] == seen
    assert p["rho"] == 0.5 and p["shift_kw"] == [1.0, 1.0, 1.0] and p["final"] is True    # nothing else touched
    assert inner.got[1] == other                                                          # other messages pass as sent
    assert w.log == [{"call_id": "GRID_OP:4", "final": True, "steps": 3, "posted_sum_usd_mwh": 110.0,
                      "seen_sum_usd_mwh": sum(seen)}]
    assert w.id == "A"                                                                    # the rest is the inner agent's


@pytest.mark.parametrize("shade", [0.0, -0.1, 1.5])
def test_withholder_refuses_a_shade_outside_0_to_1(shade):
    with pytest.raises(ValueError):
        Withholder(_Stub(), shade=shade)


def test_wrap_attacker_builds_the_withholder():
    w = wrap_attacker({"agent": "A", "type": "withhold", "shade": 0.5}, _Stub(), {})
    assert isinstance(w, Withholder) and w.shade == 0.5
    assert wrap_attacker({"agent": "A", "type": "withhold"}, _Stub(), {}).shade == 1.0


KW = {f"X{i:02d}": float(100 + 37 * i) for i in range(40)}


def test_coalitions_are_seeded_nested_and_closest_to_each_share():
    c1, c2 = OC.coalitions(KW), OC.coalitions(KW)
    assert c1 == c2                                                          # reproducible
    assert OC.coalitions(KW, seed=1) != c1                                   # the seed matters
    total = sum(KW.values())
    prev: list = []
    for s in OC.SHARES:
        m = c1[s]["members"]
        assert m[:len(prev)] == prev                                         # nested: one permutation's prefixes
        prev = m
        got = sum(KW[a] for a in m)
        order = OC.permutation(KW)
        err = abs(got - s * total)
        for n in range(1, len(order) + 1):                                   # no prefix is closer
            assert abs(sum(KW[a] for a in order[:n]) - s * total) >= err - 1e-9
        assert c1[s]["share_actual"] == pytest.approx(got / total, abs=1e-6)
        half = c1[s]["withhold_half"]
        assert half == m[:len(half)] and half                                 # a prefix of the coalition


def test_attackers_per_strategy():
    c = OC.coalitions(KW)[0.25]
    assert {a["agent"] for a in OC.attackers("rn", c)} == set(c["members"])
    assert all(a == {"agent": a["agent"], "type": "renege", "mode": "full"} for a in OC.attackers("rn", c))
    assert all(a["type"] == "over_nominate" and a["factor"] == 3.0 for a in OC.attackers("ph", c))
    ws = OC.attackers("ws", c)
    assert [a["agent"] for a in ws] == c["withhold_half"] and all(a["shade"] == 1.0 for a in ws)
    assert all(a["shade"] == 0.5 for a in OC.attackers("sh", c)) and len(OC.attackers("sh", c)) == len(c["members"])
    with pytest.raises(ValueError):
        OC.attackers("zz", c)


def test_attack_and_twin_configs_differ_only_in_name_and_attackers():
    ids = ["COM_01", "DC_08", "PVB_39", "PVB_12"] + [f"PVB_{i:02d}" for i in range(13, 40)]
    kw = {a: 1000.0 + 50 * i for i, a in enumerate(ids)}
    coal, total = OC.coalitions(kw), sum(kw.values())
    for cap in (False, True):
        twin = OC.config("dec11", 0.25, cap, "tw", coal, total, 50000.0)
        assert "attackers" not in twin
        assert twin["legal_entities"] == {a: OC.ENTITY for a in coal[0.25]["members"]}
        assert ("proven_capacity" in twin) == cap
        if cap:
            assert twin["proven_capacity"]["reserve_kw"] == 50000.0
        for code in OC.STRATEGIES:
            atk = OC.config("dec11", 0.25, cap, code, coal, total, 50000.0)
            diff = {k for k in set(atk) | set(twin) if atk.get(k) != twin.get(k)}
            assert diff == {"run_name", "attackers"}, diff
            assert atk["run_name"] == f"oc_dec11_s25_{'on' if cap else 'off'}_{code}"


def test_build_writes_120_configs_with_unique_names():
    ids = [f"PVB_{i:02d}" for i in range(1, 41)]
    files = OC.build({a: 500.0 + 10 * i for i, a in enumerate(ids)})
    assert len(files) == 3 * 4 * 2 * 5 and len(set(files)) == len(files)


# ---- the judge's per-run measures, on a hand-built trace ----

def _msg(t, typ, frm, to, payload, mid):
    return {"msg_type": typ, "sender": frm, "to": to, "t_utc": t, "payload": payload, "msg_id": mid}


T = ["2023-01-02T10:00:00Z", "2023-01-02T10:15:00Z", "2023-01-02T10:30:00Z"]


def _run(trim=False, reject_last=False):
    w1 = {"start_utc": T[0], "end_utc": "2023-01-02T10:45:00Z"}
    w2 = {"start_utc": T[1], "end_utc": "2023-01-02T10:45:00Z"}
    log = [
        _msg(T[0], "call_nominations", "GRID_OP", "exchange", {"binding": True, "call_id": "C1", "window": w1,
                                                               "deadline_utc": T[0]}, "g1"),
        _msg(T[0], "call_nominations", "GRID_OP", "exchange", {"binding": True, "call_id": "C2", "window": w2,
                                                               "deadline_utc": T[1]}, "g2"),
        _msg(T[0], "nominate", "A", "exchange", {"call_id": "C1", "window": w1, "kw": [100.0, 100.0, 100.0]}, "A:1"),
        _msg(T[0], "nominate", "A", "exchange", {"call_id": "C2", "window": w2, "kw": [300.0, 300.0]}, "A:2"),
        _msg(T[0], "nominate", "B", "exchange", {"call_id": "C1", "window": w1, "kw": [0.0, 0.0, 0.0]}, "B:1"),
    ]
    if trim:
        log.append(_msg(T[0], "nomination_trimmed", "exchange", "A",
                        {"ref_msg_id": "A:2", "call_id": "C2", "window": w2, "kw": [200.0, 200.0], "steps_trimmed": 2},
                        "ex:9"))
    if reject_last:
        log.append(_msg(T[0], "reject", "exchange", "A", {"ref_msg_id": "A:2"}, "ex:8"))
    for cid, w, n in (("C1", w1, 3), ("C2", w2, 2)):
        for a in ("A", "B"):
            log.append(_msg(T[0], "selfish_reference", "metering", "exchange",
                            {"asset_id": f"{a}/bess", "call_id": cid, "net_kw": [0.0] * n}, f"m{cid}{a}"))
    for t in T:
        for a, v in (("A", 50.0), ("B", 0.0)):
            log.append(_msg(t, "telemetry", "metering", "exchange", {"asset_id": f"{a}/bess", "net_kw": v}, f"t{t}{a}"))
    log.append(_msg(T[1], "nomination_aggregate", "exchange", "GRID_OP",
                    {"binding": True, "call_id": "C2", "window": w2, "kw": [250.0, 250.0]}, "ag2"))
    log.append(_msg(T[1], "peak_price", "exchange", "*", {"call_id": "C2", "final": True, "window": w2,
                                                          "price_usd_mwh": [10.0, 0.0]}, "pp2"))
    log.append(_msg(T[2], "imbalance", "exchange", "A", {"charge_usd": 7.0}, "im"))
    return {"dir": "synthetic", "log": log, "roster": ["A", "B"], "values": {"A": 1.0, "B": 2.0},
            "header": {"config": {}}, "ev": {"net_harm": {"by_agent_usd": {"A": 0.0, "B": 0.0}}}}


def test_extract_locks_each_step_to_the_latest_binding_call_and_uses_the_accepted_schedule():
    x = J.extract(_run(), ["A"])
    # step 0: C1 (100 nominated, 50 metered); steps 1-2: C2 took over (300 nominated, 50 metered)
    assert x["binding_calls"] == ["C1", "C2"] and x["bound_steps"] == 3
    assert x["coalition_shortfall_max_kw"] == 250.0
    assert x["coalition_shortfall_mwh"] == pytest.approx((50 + 250 + 250) * 0.25 / 1000)
    assert x["coalition_counted_relief_max_kw"] == 300.0
    assert x["fleet_uncovered_max_kw"] == 200.0                       # 250 counted aggregate - (50 + 0) metered
    assert x["price_max_usd_mwh"] == 10.0 and x["priced_steps"] == 1
    assert x["imbalance_usd"] == {"A": 7.0, "B": 0.0}
    t = J.extract(_run(trim=True), ["A"])                             # D107: the trimmed schedule is the accepted one
    assert t["coalition_shortfall_max_kw"] == 150.0 and t["trims"] == {"A": 1} and t["trim_steps"] == {"A": 2}
    r = J.extract(_run(reject_last=True), ["A"])                      # a rejected nomination: the reference stands in
    assert r["coalition_shortfall_max_kw"] == 50.0 and r["members_without_nomination"] == ["A"]


def test_extract_fails_on_a_roster_agent_missing_from_the_check():
    run = _run()
    run["values"] = {"A": 1.0}
    with pytest.raises(ValueError, match="no value"):
        J.extract(run, ["A"])
    run = _run()
    run["log"] = [m for m in run["log"] if not (m["msg_type"] == "telemetry" and m["payload"]["asset_id"] == "B/bess")]
    with pytest.raises(ValueError, match="no telemetry"):
        J.extract(run, ["A"])
    with pytest.raises(ValueError, match="not in the roster"):
        J.extract(_run(), ["Z"])


def test_coalition_of_reads_the_block_and_checks_the_entity():
    c = {"members": ["A", "B"], "entity": OC.ENTITY, "share_target": 0.05, "share_actual": 0.04, "kw": 1.0}
    run = {"dir": "x", "header": {"config": {"coalition": str(c), "legal_entities": str({"A": OC.ENTITY,
                                                                                         "B": OC.ENTITY})},
                                  "attackers": [{"agent": "A"}]}}
    assert J.coalition_of(run)["members"] == ["A", "B"]
    run["header"]["config"]["legal_entities"] = str({"A": OC.ENTITY})
    with pytest.raises(ValueError, match="not registered"):
        J.coalition_of(run)
    run = {"dir": "x", "header": {"config": {}, "attackers": [{"agent": "DC_08"}]}}
    assert J.coalition_of(run)["members"] == ["DC_08"]


# ---- one synthetic run: a withholding member of a two-member legal entity ----

def test_withholding_member_offers_less_delivers_what_it_nominates_and_raises_no_imbalance(tmp_path):
    from sim.run_m1 import run_variant
    from tests.test_d58_margin import _cfg
    from tests.test_replay import synthetic_slice
    s = synthetic_slice()
    s.meta.loc[0, "bess_power_kw"] = 2000.0
    s.meta.loc[0, "bess_energy_kwh"] = 8000.0
    ents = {"A": OC.ENTITY, "B": OC.ENTITY}
    out = {}
    for name, atk in (("tw", []), ("ws", [{"agent": "A", "type": "withhold", "shade": 1.0}])):
        cfg = _cfg(run_name=name, legal_entities=ents, attackers=atk, delivery_record=True,
                   peak_response_margin_usd_mwh=5.0,
                   ownership_cap=False)     # a two-agent world: the cap (on by default since Dec 10) would refuse B
        out[name] = run_variant(cfg, s, np.arange(2), tmp_path / name, headroom_mw=0.5)
    tw, ws = out["tw"], out["ws"]
    a = ws["agents"][0]
    assert type(a).__name__ == "Withholder" and a.log
    regs = {m["sender"]: m["payload"]["legal_entity"] for m in ws["log"] if m["msg_type"] == "register"}
    assert regs == ents                                                   # one legal entity for both
    imb = {m["to"]: m["payload"]["deviation_kwh"] for m in ws["log"] if m["msg_type"] == "imbalance"}
    assert imb.get("A", 0.0) == 0.0                                       # it delivers what it nominates
    ps = lambda r: {m["to"]: m["payload"]["net_usd"] for m in r["log"] if m["msg_type"] == "peak_settle"}   # noqa
    assert ps(ws)["A"] < ps(tw)["A"]                                     # it offered (and was paid for) less relief
    fin = lambda r: max(max(m["payload"]["price_usd_mwh"]) for m in r["log"]                          # noqa: E731
                        if m["msg_type"] == "peak_price" and m["payload"]["final"])
    assert fin(ws) >= fin(tw)                                             # the price does not fall
    hdr = json.loads(next((tmp_path / "ws").glob("exchange_*/trace.jsonl")).read_text().splitlines()[0])
    assert hdr["attackers"] == [{"agent": "A", "type": "withhold", "shade": 1.0}]
