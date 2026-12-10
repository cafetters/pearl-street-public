"""bench/d99b_cloud.py's helpers (D99 option (b) exploration, report only), checked before any Maritime run: the
AC-anchored zone rows keep the DC rows' sign and limits and move only the base flow; the network LP's per-step duals
come out per element with no slack in the designed case; settled lambda and the price comparison read as declared."""
import numpy as np
import pytest

from bench import d99b_cloud as D
from sim import synth_grid as S


@pytest.fixture(scope="module")
def s1():
    return S.run_slice(days=1, prices="midday")


def test_ac_anchor_moves_only_the_base_flow_and_keeps_its_sign(s1):
    dc, ac = D.zones_for(s1, False, "dc"), D.zones_for(s1, False, "ac")
    for zd, za in zip(dc, ac):
        assert zd["key"] == za["key"] and zd["rows"] == za["rows"] and zd["limit_mw"] == za["limit_mw"]
        bd, ba = np.array(list(zd["base_mw"].values())), np.array(list(za["base_mw"].values()))
        assert np.all(np.sign(bd) == np.sign(ba))
    ta_d = np.array(list(dc[0]["base_mw"].values()))
    ta_a = np.array(list(ac[0]["base_mw"].values()))
    assert dc[0]["key"] == "tA" and abs(ta_a).max() > abs(ta_d).max()        # AC loading sits above DC flow
    with pytest.raises(ValueError):
        D.zones_for(s1, False, "xx")


def test_network_lp_gives_per_step_duals_per_element(s1):
    lp = D.lp_duals(s1, False, "dc")
    assert set(lp["dual_usd_mwh"]) == set(S.MONITORED)
    assert all(len(v) == len(s1.ts_utc) for v in lp["dual_usd_mwh"].values())
    assert max(lp["dual_usd_mwh"]["tA"]) > 0 and lp["slack_mw_max"]["tA"] == pytest.approx(0.0, abs=1e-9)
    assert min(min(v) for v in lp["dual_usd_mwh"].values()) >= -1e-9


def test_compare_prices_reads_priced_steps_only():
    c = D.compare_prices([0.0, 10.0, 0.0, 5.0], [0.0, 12.0, 3.0, 0.0], 2)
    assert c["steps_priced_either"] == 3 and c["steps_priced_both"] == 1
    assert c["max_abs_diff"] == pytest.approx(5.0) and c["mean_abs_diff"] == pytest.approx((2 + 3 + 5) / 3)
    assert c["max_exchange_by_day"] == [10.0, 5.0] and c["max_lp_by_day"] == [12.0, 3.0]


def test_settled_lambda_takes_the_final_round_of_binding_gates_only():
    iso = ["t0", "t1", "t2"]
    log = [{"msg_type": "zone_price", "payload": {"element": "tA", "final": True, "call_id": "c1",
                                                  "window": {"start_utc": "t0"}, "lambda_usd_mwh": [1.0, 2.0, 3.0]}},
           {"msg_type": "zone_price", "payload": {"element": "tA", "final": False, "call_id": "c2",
                                                  "window": {"start_utc": "t1"}, "lambda_usd_mwh": [9.0, 9.0]}},
           {"msg_type": "zone_price", "payload": {"element": "tA", "final": True, "call_id": "c3",
                                                  "window": {"start_utc": "t1"}, "lambda_usd_mwh": [7.0, 7.0]}}]
    gates = [{"call_id": "c1", "binding": True}, {"call_id": "c2", "binding": True},
             {"call_id": "c3", "binding": False}]
    assert D.settled_lambda({"log": log}, gates, "tA", 3, iso) == [1.0, 2.0, 3.0]
