"""D99 exploration (Dec 9, report only): the experimental zone_step block (exchange/zones.py), default off.
Absent means today's behaviour exactly and no new config key; each option does what docs/research/2026-12-09-d99-
convergence.md says: warm_day, shift_scale, ema, dimin_a0/dimin_decay. Bad blocks are refused."""
import pytest

from exchange import zones as ZN
from tests.test_m2c_exchange import ZONES, Z
from tests.test_price_mode import WIN

STEP_H = 0.25
DAY1, DAY2 = "2023-01-02T23:00:00Z", "2023-01-03T23:00:00Z"


def book(zone_step=None, alpha=1e-6):
    el = ZN.Element(key="k", rows={"A": -1.0, "B": -0.5}, limit_mw=1.0, base_mw={DAY1: 2.0, DAY2: 2.0},
                    cap_usd_mwh=300.0)
    return ZN.ZoneBook([el], step_h=STEP_H, alpha=alpha, zone_step=zone_step)


IDLE = {"A": {}, "B": {}}


def test_absent_block_is_todays_update_exactly():
    a, b = book(), book({"shift_scale": 1.0})        # a block whose options are all neutral
    for _ in range(5):
        a.update([DAY1], IDLE)
        b.update([DAY1], IDLE)
    assert a.lam == b.lam and a.dlam == b.dlam
    assert a.zone_step is None


@pytest.mark.parametrize("bad", [{}, {"nope": 1}, {"shift_scale": 1.5}, {"ema": 1.0}, {"dimin_a0": 2.0},
                                 {"dimin_a0": 0.0, "dimin_decay": 5.0}, "x"])
def test_bad_blocks_are_refused(bad):
    with pytest.raises(ValueError):
        book(bad)


def test_shift_scale_scales_the_centre_shift():
    full, half, off = book(), book({"shift_scale": 0.5}), book({"shift_scale": 0.0})
    for bk in (full, half, off):
        bk.set_rho(1e-6)
        bk.update([DAY1], IDLE)
    u = full.shift_unit_kw("k", DAY1)
    assert u > 0
    assert half.shift_unit_kw("k", DAY1) == pytest.approx(0.5 * u)
    assert off.shift_unit_kw("k", DAY1) == 0.0


def test_ema_publishes_a_damped_lambda():
    plain, damp = book(), book({"ema": 0.5})
    plain.update([DAY1], IDLE)
    damp.update([DAY1], IDLE)
    assert damp.lam["k"][DAY1] == pytest.approx(0.5 * plain.lam["k"][DAY1])
    plain.update([DAY1], IDLE)
    damp.update([DAY1], IDLE)                           # raw iterate = plain's; published = 0.5 old + 0.5 raw
    assert damp._raw["k"][DAY1] == pytest.approx(plain.lam["k"][DAY1])
    assert damp.lam["k"][DAY1] == pytest.approx(0.5 * (0.5 * plain.lam["k"][DAY1] / 2) + 0.5 * plain.lam["k"][DAY1])


def test_warm_day_starts_a_new_step_from_yesterdays_lambda():
    cold, warm = book(), book({"warm_day": True})
    for bk in (cold, warm):
        for _ in range(3):
            bk.update([DAY1], IDLE)
        bk.update([DAY2], IDLE)
    step = cold.lam["k"][DAY2]                           # one step from 0
    assert warm.lam["k"][DAY2] == pytest.approx(warm.lam["k"][DAY1] + step)
    assert warm.lam["k"][DAY2] > cold.lam["k"][DAY2]


def test_dimin_factor_decays_by_round_and_scales_the_step():
    bk = book({"dimin_a0": 10.0, "dimin_decay": 5.0})
    assert bk.dimin_factor(1) == pytest.approx(10.0)
    assert bk.dimin_factor(6) == pytest.approx(5.0)
    assert book().dimin_factor(7) == 1.0
    bk.set_rho(2e-6, bk.dimin_factor(1))
    n2 = 1.0 + 0.25
    assert bk.alpha_k["k"] == pytest.approx(2e-6 * 10.0 / n2)


def test_exchange_flag_off_writes_no_key_and_on_records_it():
    off = Z()
    assert "zone_step" not in off.ex.config
    on = Z(zone_step={"warm_day": True, "shift_scale": 0.5})
    assert on.ex.config["zone_step"] == {"warm_day": True, "shift_scale": 0.5}
    assert on.ex.zonebook.zone_step["shift_scale"] == 0.5


def test_exchange_refuses_zone_step_without_zones():
    from tests.test_price_mode import P
    with pytest.raises(ValueError):
        P(zone_step={"warm_day": True})


def test_exchange_round_with_dimin_uses_the_scaled_step():
    h = Z(zone_step={"dimin_a0": 4.0, "dimin_decay": 1.0})
    ref = Z()
    for x in (h, ref):
        cid = x.setup()
        for aid in ("A", "B", "C"):
            x.nominate(aid, cid, [-80.0, -80.0], window=WIN)
        x.round(1)
    k = ZONES[0]["key"]
    assert h.ex.zonebook.alpha_k[k] == pytest.approx(4.0 * ref.ex.zonebook.alpha_k[k])
