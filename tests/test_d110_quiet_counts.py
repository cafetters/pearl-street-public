"""D110 (owner, Nov 23): a quiet agent always counts, in every mode (flag quiet_counts, off until its parity passes).
Wherever the exchange sums agents' nominations (price loop, binding aggregate, D50 zone room, D47 cap rebase, arm A
prep clearing), a registered, active agent with no nomination for a step counts at, in order: its 1p reference for
the call; else its battery-idle site net for the call; else its recorded site load (site_net, from the metering
service); else 0. Paths with no call start at the site load. The stand-in is for the sums only: no imbalance base,
delivery credit or payout comes from rungs 2 to 4. Every rule here is enforced in code."""
import numpy as np
import pytest

from tests.test_exchange import GATE, code
from tests.test_m2a_exchange import CALL_DEADLINE, CALL_WIN, H, _steps, report
from tests.test_price_mode import DEADLINE, P, ROUND_T, STEPS, WIN, _sref

END = "2023-01-02T07:30:00Z"
NOM_A = [-120.0, -30.0]                 # A's nomination (site net, + = export): 120 and 30 kW of load
SITE_B = [-10.0, -40.0]                 # B's battery-idle site load
IDLE_B = [-15.0, -35.0]                 # B's battery-idle site net for one call (Q-N10's idle_reference)
REF_B = [-12.0, -45.0]                  # B's 1p reference for the call


def _site(h, aid, kw, window=WIN, sender="meter", t=ROUND_T):
    return h.send("site_net", sender, {"asset_id": f"{aid}/bess", "window": window, "net_kw": list(kw)}, t=t)[1]


def _idle(h, cid, aid, kw, window=WIN, t=ROUND_T):
    return h.send("idle_reference", "meter", {"asset_id": f"{aid}/bess", "call_id": cid, "window": window,
                                              "net_kw": list(kw)}, t=t)[1]


# ---- the flag and the site_net message ----
def test_flag_has_no_prerequisites_and_enters_the_header_only_when_on():
    assert H(quiet_counts=True).ex.config["quiet_counts"] is True            # arm A: no price mode, no rule 1p
    assert P(quiet_counts=True).ex.config["quiet_counts"] is True
    assert "quiet_counts" not in H().ex.config and "quiet_counts" not in P().ex.config


def test_site_net_comes_only_from_metering_only_under_the_flag_once_per_asset_and_well_formed():
    off = P()
    off.setup()
    assert code(_site(off, "B", SITE_B)) == "bad_message"
    h = P(quiet_counts=True)
    h.setup()
    assert code(_site(h, "B", SITE_B, sender="A")) == "unauthorized_sender"
    assert code(_site(h, "B", [1.0])) == "bad_message"                       # one value per step
    assert code(_site(h, "B", [1.0, float("nan")])) == "bad_message"
    assert _site(h, "B", SITE_B) == []
    assert code(_site(h, "B", SITE_B)) == "bad_message"                      # never revised
    assert h.ex.site_net["B/bess"] == dict(zip(STEPS, SITE_B))


# ---- the stand-in's order ----
def test_rungs_in_order_reference_then_idle_then_site_load_then_zero():
    h = P(settlement_reference="selfish_1p", nomination_power_check=True, quiet_counts=True)
    cid = h.setup(binding=True)          # binding: rule 1p's reference is accepted without silent_reference
    t = STEPS[1]
    seen = lambda path: h.ex.quiet_seen[(path, "B", cid, t)]
    assert h.ex._stand_in("B", cid, t, "p4") == 0.0 and seen("p4") == 4
    assert _site(h, "B", SITE_B) == []
    assert h.ex._stand_in("B", cid, t, "p3") == SITE_B[1] and seen("p3") == 3
    assert _idle(h, cid, "B", IDLE_B) == []
    assert h.ex._stand_in("B", cid, t, "p2") == IDLE_B[1] and seen("p2") == 2
    assert _sref(h, cid, aid="B", kw=REF_B) == []
    assert h.ex._stand_in("B", cid, t, "p1") == REF_B[1] and seen("p1") == 1
    # paths with no call start at the site load
    assert h.ex._stand_in("B", None, t, "nocall") == SITE_B[1] and h.ex.quiet_seen[("nocall", "B", None, t)] == 3


def test_rung_one_works_without_silent_reference():
    h = P(settlement_reference="selfish_1p", quiet_counts=True)
    assert not h.ex.silent_reference
    cid = h.setup(binding=True)
    _sref(h, cid, aid="B", kw=REF_B)
    h.nominate("A", cid, NOM_A, window=WIN)
    assert h.ex._zone_load("SYS", STEPS[0], cid) == pytest.approx(-NOM_A[0] - REF_B[0])


def test_flag_off_nothing_changes_d78_as_built():
    h = P(settlement_reference="selfish_1p")
    cid = h.setup(binding=True)
    _sref(h, cid, aid="B", kw=REF_B)
    h.nominate("A", cid, NOM_A, window=WIN)
    assert h.ex._zone_load("SYS", STEPS[0], cid) is None     # silent_reference off: one quiet agent, no zone load
    assert h.ex.quiet_seen == {}


# ---- price loop ----
def _price(flag, b_nominates):
    h = P(quiet_counts=True) if flag else P()
    cid = h.setup()
    if flag:
        _site(h, "B", SITE_B)
    h.nominate("A", cid, NOM_A, window=WIN)
    if b_nominates:
        h.nominate("B", cid, SITE_B, window=WIN)
    return h, cid, h.round(1)[0]["payload"]["price_usd_mwh"]


def test_one_quiet_agent_no_longer_freezes_the_price_in_any_mode():
    _, _, frozen = _price(False, b_nominates=False)
    assert frozen == [0.0, 0.0]                                   # recorded reference, no D78: the price keeps 0
    h, cid, quiet = _price(True, b_nominates=False)
    _, _, twin = _price(True, b_nominates=True)
    assert quiet[0] > 0.0 and quiet == twin                      # as if B had nominated its site load
    assert h.ex.quiet_stats()["by_path"]["price_loop"] == {"rung3": 2}


def test_an_all_quiet_zone_no_longer_converges_at_zero_prices():
    off = P(price_streak=2)
    off.setup()
    rounds = [off.round(r)[0]["payload"] for r in (1, 2, 3)]
    assert rounds[-1]["final"] and rounds[-1]["price_usd_mwh"] == [0.0, 0.0]     # the documented case
    h = P(price_streak=2, quiet_counts=True)
    h.setup()
    for aid in ("A", "B"):
        _site(h, aid, [-80.0, -30.0])                             # 160 kW of load on step 1, over the 100 kW target
    p = h.round(1)[0]["payload"]
    assert p["price_usd_mwh"][0] > 0.0 and not p["final"]


# ---- binding aggregate ----
def _bound(flag, silent_reference=False, ref_b=False):
    kw = {"settlement_reference": "selfish_1p", "silent_reference": silent_reference}
    h = P(quiet_counts=True, **kw) if flag else P(**kw)
    cid = h.setup(binding=True)
    _sref(h, cid, aid="A", kw=NOM_A)
    if ref_b:
        _sref(h, cid, aid="B", kw=REF_B)
    if flag:
        _site(h, "B", SITE_B)
    h.nominate("A", cid, NOM_A, window=WIN)
    h.round(1)
    agg = [m for m in h.tick(DEADLINE) if m["msg_type"] == "nomination_aggregate"][0]["payload"]
    for t, b in zip(STEPS, (-75.0, -100.0)):          # B deviates far from any stand-in
        h.meter_net("A", t, NOM_A[STEPS.index(t)])
        h.meter_net("B", t, b)
    imb = {m["to"]: m["payload"] for m in h.tick(END) if m["msg_type"] == "imbalance"}
    return h, agg, imb


def test_binding_aggregate_counts_the_stand_in_but_creates_no_imbalance_base():
    _, off, _ = _bound(False)
    assert off["kw"] == pytest.approx(NOM_A)                     # B counted as 0
    h, on, imb = _bound(True)
    assert on["kw"] == pytest.approx([a + b for a, b in zip(NOM_A, SITE_B)])
    assert on["n_agents"] == 1                                   # still counts nominating agents only
    assert "B" not in imb and not h.ex.baseline.get("B")        # rung 3: for the sum only, never a base
    assert h.ex.quiet_stats()["by_path"]["nomination_aggregate"] == {"rung3": 2}


def test_d78s_base_at_the_reference_is_unchanged_by_the_flag():
    h0, agg0, imb0 = _bound(False, silent_reference=True, ref_b=True)
    h1, agg1, imb1 = _bound(True, silent_reference=True, ref_b=True)
    assert agg1["kw"] == pytest.approx(agg0["kw"])               # rung 1 = D78's reference
    assert imb1["B"] == imb0["B"] and h1.ex.baseline["B"] == h0.ex.baseline["B"]
    assert h1.ex.ref_base == h0.ex.ref_base


# ---- arm A prep clearing (no call: site load) ----
LATE = {"start_utc": "2023-01-02T14:00:00Z", "end_utc": "2023-01-02T15:00:00Z"}
FULL = {"start_utc": "2023-01-02T06:30:00Z", "end_utc": "2023-01-02T15:00:00Z"}


def _late_offer(flag, site_kw=None):
    """test_m2a_exchange's missing_nominations case: nobody nominated 14:00, where A's offer puts its prep."""
    h = H(prep_clearing=True, quiet_counts=True) if flag else H(prep_clearing=True)
    for a in ("A", "B", "C"):
        h.register(a)
    if site_kw is not None:
        for a in ("A", "B", "C"):
            assert _site(h, a, [site_kw] * len(_steps(FULL)), window=FULL) == []
    cid, _ = h.call()
    for a in ("A", "B", "C"):
        h.nominate(a, cid, 0.0)
    h.tick(CALL_DEADLINE)
    h.target(50.0, window=FULL)
    nid, _ = h.need(kw=100)
    h.offer_prep("A", nid, 100, 1.0, {"start_utc": LATE["start_utc"], "kw": [10.0]})
    return h, h.tick(GATE)


def test_prep_clearing_counts_quiet_agents_at_their_site_load_instead_of_skipping():
    _, out = _late_offer(False)
    assert [r for _, r in report(out)["skipped"]] == ["missing_nominations"]
    h, out = _late_offer(True, site_kw=-5.0)                     # 15 kW of zone load: room 35, the 10 kW prep fits
    assert report(out)["skipped"] == [] and [m for m in out if m["msg_type"] == "award"]
    assert h.ex.quiet_stats()["by_path"]["prep_clearing"] == {"rung3": 3}
    _, out = _late_offer(True, site_kw=-15.0)                    # 45 kW: room 5, the prep no longer fits
    assert [r for _, r in report(out)["skipped"]] == ["over_target"]
    _, out = _late_offer(True)                                   # no site load sent: rung 4, zero
    assert report(out)["skipped"] == []


# ---- zone room (D50) and cap rebase (D47): the same call-less zone load ----
def test_zone_room_is_published_for_steps_with_a_quiet_agent():
    def run(flag):
        h = H(prep_clearing=True, sequential_clearing=True, publish_room=True, quiet_counts=flag)
        for a in ("A", "B", "C"):
            h.register(a)
        steps = _steps(CALL_WIN)
        if flag:
            _site(h, "C", [-20.0] * len(steps), window=CALL_WIN)
        cid, _ = h.call()
        for a in ("A", "B"):                                     # C stays quiet
            h.nominate(a, cid, -10.0)
        h.tick(CALL_DEADLINE)
        h.send("zone_target", "OP", {"zone": "SYS", "window": CALL_WIN, "target_kw": [100.0] * len(steps)})
        _, out = h.send("post_need", "OP", {"zone": "SYS", "window": WIN_A, "kw_needed": 50.0, "mode": "scheduled",
                                            "price_cap": 50.0, "gate_utc": GATE, "priority": 1})
        return [m for m in out if m["msg_type"] == "zone_room"][0]["payload"]["room_kw"]
    assert all(r is None for r in run(False))
    assert run(True) == pytest.approx([60.0] * len(run(True)))   # 100 - 10 - 10 - 20


WIN_A = {"start_utc": "2023-01-02T12:00:00Z", "end_utc": "2023-01-02T12:30:00Z"}


def test_cap_rebase_and_every_call_less_path_see_a_full_zone_load():
    h = H(prep_clearing=True, quiet_counts=True)
    for a in ("A", "B"):
        h.register(a)
    steps = _steps(CALL_WIN)
    _site(h, "B", [-20.0] * len(steps), window=CALL_WIN)
    cid, _ = h.call()
    h.nominate("A", cid, -10.0)
    t = steps[3]
    assert h.ex._zone_load("SYS", t, path="cap_rebase") == pytest.approx(30.0)
    assert h.ex.quiet_seen[("cap_rebase", "B", None, t)] == 3
    off = H(prep_clearing=True)
    for a in ("A", "B"):
        off.register(a)
    cid, _ = off.call()
    off.nominate("A", cid, -10.0)
    assert off.ex._zone_load("SYS", t) is None


# ---- who counts ----
def test_inactive_and_unregistered_agents_stay_out_of_the_sums():
    h = H(prep_clearing=True, quiet_counts=True)
    for a in ("A", "B"):
        h.register(a)
    h.attest("C")                                                # attested, never registered (D101: excluded)
    steps = _steps(CALL_WIN)
    for a in ("B", "C"):
        _site(h, a, [-20.0] * len(steps), window=CALL_WIN)
    cid, _ = h.call()
    h.nominate("A", cid, -10.0)
    t = steps[0]
    assert h.ex._zone_load("SYS", t) == pytest.approx(30.0)      # A 10 + B 20; C not in the market
    h.ex.inactive.add("B")                                       # D64: deregistration in effect
    assert h.ex._zone_load("SYS", t) == pytest.approx(10.0)
    assert all(k[1] != "C" for k in h.ex.quiet_seen)


# ---- full runs: header, replay, metering ids, flag off unchanged ----
def test_full_run_sends_site_net_keeps_other_metering_ids_and_replays(tmp_path):
    import json

    from exchange.trace.replay import replay
    from sim.run_m1 import run_variant
    from tests.test_d58_margin import _cfg
    from tests.test_replay import synthetic_slice
    s = synthetic_slice()
    runs = {}
    for flag in (False, True):
        cfg = _cfg(run_name="q", quiet_counts=flag)          # explicit both ways: the default is on
        runs[flag] = run_variant(cfg, s, np.arange(2), tmp_path / str(flag), headroom_mw=0.03)
    meter = lambda r: [(m["msg_id"], m["msg_type"]) for m in r["log"] if m["sender"] == "metering"]
    on, off = meter(runs[True]), meter(runs[False])
    site = [x for x in on if x[1] == "site_net"]
    assert [i for i, _ in site] == ["metering:site1", "metering:site2"]
    assert [x for x in on if x[1] != "site_net"] == off            # every other metering id unchanged
    assert "quiet_stats" in runs[True] and "quiet_stats" not in runs[False]
    path = next((tmp_path / "True").glob("exchange_*/trace.jsonl"))
    assert json.loads(path.read_text().splitlines()[0])["exchange"]["quiet_counts"] is True
    assert replay(path)["match"]
    # every agent nominates here: the stand-in never fires, so the market is the flag-off run's
    pick = lambda r, typ: [(m["to"], m["payload"]) for m in r["log"] if m["msg_type"] == typ]
    assert runs[True]["quiet_stats"]["filled"] == 0
    for typ in ("peak_settle", "imbalance", "peak_price", "nomination_aggregate"):
        assert pick(runs[True], typ) == pick(runs[False], typ)


def test_default_on_no_key_is_byte_identical_to_flag_on_and_false_turns_it_off(tmp_path):
    """D110's default (Nov 24, after its parity): a config without the key runs with quiet_counts on, in every mode;
    an explicit false runs without it (no site_net, no quiet log)."""
    from sim.metering_cap import with_mode_defaults
    from sim.run_m1 import run_variant
    from tests.test_d58_margin import _cfg
    from tests.test_replay import synthetic_slice
    assert with_mode_defaults({}, {"price_mode": False})["quiet_counts"] is True
    assert with_mode_defaults({"quiet_counts": False}, {"price_mode": True})["quiet_counts"] is False
    s = synthetic_slice()
    r1 = run_variant(_cfg(run_name="a"), s, np.arange(2), tmp_path / "a", headroom_mw=0.03)
    r2 = run_variant(_cfg(run_name="a", quiet_counts=True), s, np.arange(2), tmp_path / "b", headroom_mw=0.03)
    assert r1["log"] == r2["log"] and "quiet_stats" in r1
    r3 = run_variant(_cfg(run_name="a", quiet_counts=False), s, np.arange(2), tmp_path / "c", headroom_mw=0.03)
    assert "quiet_stats" not in r3 and not [m for m in r3["log"] if m["msg_type"] == "site_net"]
