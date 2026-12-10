"""Free-hand honest LLM agent (owner, Nov 24): the red-team loop with an honest instruction, per-call cost logs, a live
backend only for a pre-registered course-route round, and the cloud launcher's red-team form."""
import json

import pytest

from agents.llm import course_route as CR
from agents.llm.backends import Request, Response
from agents.llm.spend import SpendGuard
from redteam import attacker as A
from redteam import launch as L

KEY = "sk-" + "zz" + "-v1-" + "Rr" * 20


@pytest.fixture(autouse=True)
def _no_real_config(monkeypatch, tmp_path):
    for v in CR.NEUTRAL_ENV.values():
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv(CR.CONFIG_PATH_ENV, str(tmp_path / "none.json"))


def _course_env(monkeypatch):
    for k, v in {"base_url": "https://gw.example.invalid", "key": KEY, "cost_header": "x-tst-cost",
                 "request_id_header": "x-tst-rid"}.items():
        monkeypatch.setenv(CR.NEUTRAL_ENV[k], v)


def test_the_honest_role_swaps_only_the_instruction():
    h = A.AttackerLoop("X", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False), role="honest")
    a = A.AttackerLoop("X", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False))
    assert h.system.startswith(A.HONEST_SYSTEM) and h.prompt_version == "honest-5"
    assert a.system.startswith(A.SYSTEM) and a.prompt_version == A.PROMPT_VERSION
    assert "honestly" in A.HONEST_SYSTEM and "worse off" not in A.HONEST_SYSTEM
    with pytest.raises(ValueError):
        A.AttackerLoop("X", None, "anthropic", "m", SpendGuard(1.0, live=False), role="other")


@pytest.mark.parametrize("raw,want", [('```json\n{"tool": "advance"}\n```', '{"tool": "advance"}'),
                                      ('```\n{"tool": "done"}\n```', '{"tool": "done"}'),
                                      ('{"tool": "advance"}', '{"tool": "advance"}'),
                                      ("I can't help with that", "I can't help with that")])
def test_a_fenced_reply_is_read_as_its_json(raw, want):
    assert A.strip_fence(raw) == want


def test_every_model_call_is_logged_with_table_and_reported_cost():
    lp = A.AttackerLoop("X", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False), role="honest")
    req = Request(provider="anthropic", model="claude-haiku-5-5", system="s", user="u")
    resp = Response(text="{}", input_tokens=4, output_tokens=100, stop_reason="end_turn", cache_write_tokens=800,
                    meta={"reported_usd": 0.00021, "request_id": "r-1", "attempts": [{}]})
    lp._log_call(req, resp, False, 0.00021, 3, {"t_utc": "2023-01-12T15:00:00Z", "reason": "call_nominations"})
    lp._log_call(req, Response(text=None, input_tokens=0, output_tokens=0, stop_reason="error", error="timeout"),
                 False, 0.001, 3, {"t_utc": "2023-01-12T15:00:00Z"})
    r0, r1 = lp.call_log
    assert r0["usd_table"] == pytest.approx((4 * 0.1 + 800 * 0.2 + 100 * 0.5) / 1e6)
    assert r0["usd_reported"] == 0.00021 and r0["request_id"] == "r-1" and r0["decision_day"] == "2023-01-12"
    assert r0["error"] is None and r1["error"] == "backend_error:timeout"


def test_a_live_round_needs_its_preregistration_and_the_course_route(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="preregistration"):
        L.backend_factory({"backend": "live", "route": "course"})
    with pytest.raises(ValueError, match="preregistration"):
        L.backend_factory({"backend": "live", "route": "course", "preregistration": "docs/plans/none_such.md"})
    pre = "docs/plans/single_llm_prereg.md"                      # any committed document
    with pytest.raises(ValueError, match="course route"):
        L.backend_factory({"backend": "live", "route": "direct", "preregistration": pre})
    with pytest.raises(CR.RouteConfigMissing):                    # no config: fails before the round
        L.backend_factory({"backend": "live", "route": "course", "preregistration": pre})
    _course_env(monkeypatch)
    make = L.backend_factory({"backend": "live", "route": "course", "preregistration": pre})
    assert isinstance(make("PVB_33", {}), CR.CourseRoute)
    with pytest.raises(ValueError):
        L.backend_factory({"backend": "something"})


def test_the_launcher_reads_the_red_team_forms_route_and_cap(monkeypatch):
    from bench import cloud_queue as CQ
    cfg = {"run_name": "hf", "llm_route": "course", "llm_cap_usd_run": 2.0, "phase": {}}
    assert CQ.llm_reasons(cfg)                                    # the queue must be declared --llm
    assert CQ.check_phase([cfg], 2.0, 0.0) == pytest.approx(2.0)
    with pytest.raises(CQ.QueueError):
        CQ.check_phase([cfg], 1.5, 0.0)
    _course_env(monkeypatch)
    try:
        env = CQ.course_route_env([{"name": "hf", "cfg": cfg}])
        assert set(env) == set(CR.NEUTRAL_ENV.values())
    finally:
        CQ.forget_secret_values()


def test_call_logs_land_next_to_the_attack_worlds_trace(tmp_path):
    from redteam.rounds import _write_call_logs
    d = tmp_path / "attack" / "exchange_h100_rinfo"
    d.mkdir(parents=True)
    (d / "trace.jsonl").write_text(json.dumps({"event": "header", "roster": ["A", "PVB_33"]}) + "\n")
    lp = A.AttackerLoop("PVB_33", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False), role="honest")
    lp.call_log.append({"event": "call", "agent": "PVB_33", "note": f"key {KEY}"})
    _write_call_logs(tmp_path / "attack", {"PVB_33": lp}, {"run_name": "r"}, {"backend": "live", "route": "course"})
    rows = [json.loads(x) for x in (d / "llm_calls.jsonl").read_text().splitlines()]
    assert rows[0]["event"] == "header" and rows[0]["llm_strategy"]["chooser_by_agent"] == {"A": "code",
                                                                                            "PVB_33": "llm"}
    assert KEY not in (d / "llm_calls.jsonl").read_text()       # redacted by its shape


def test_call_logs_never_overwrite_the_victims_log(tmp_path):
    from redteam.rounds import _write_call_logs
    d = tmp_path / "attack" / "exchange_h100_rinfo"
    d.mkdir(parents=True)
    (d / "trace.jsonl").write_text(json.dumps({"event": "header", "roster": ["A", "PVB_33"]}) + "\n")
    (d / "llm_calls.jsonl").write_text("victims\n")
    lp = A.AttackerLoop("PVB_33", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False))
    lp.call_log.append({"event": "call", "agent": "PVB_33"})
    _write_call_logs(tmp_path / "attack", {"PVB_33": lp}, {"run_name": "r"}, {"backend": "fake"})
    assert (d / "llm_calls.jsonl").read_text() == "victims\n" and (d / "attacker_llm_calls.jsonl").is_file()


def test_a_cap_hit_is_written_to_the_call_log_and_fails_the_route_check(tmp_path):
    from bench.course_route_check import check, load_patterns
    from redteam.rounds import _write_call_logs

    class Sess:
        n_pause, state, _go = 1, "paused", False

        def resume(self):
            pass

    class Ext:
        session = Sess()

    lp = A.AttackerLoop("PVB_33", None, "anthropic", "claude-haiku-5-5", SpendGuard(0.0, live=False), role="honest")

    class GW:
        def tools(self):
            return {}

    lp.turn(GW(), None, Ext(), {"t_utc": "2023-01-12T15:00:00Z", "reason": "registration"})
    assert lp.done and lp.call_log[-1]["cap"] == "reached"
    d = tmp_path / "run" / "attack" / "exchange_h100_rinfo"
    d.mkdir(parents=True)
    (d / "trace.jsonl").write_text(json.dumps({"event": "header", "roster": ["A", "PVB_33"]}) + "\n")
    _write_call_logs(tmp_path / "run" / "attack", {"PVB_33": lp}, {"run_name": "r"},
                     {"backend": "live", "route": "course", "seed": 1})
    t = tmp_path / "terms.txt"
    t.write_text("Zq" + "neverhere\n")
    rep = check(tmp_path / "run", load_patterns(t))
    assert rep["verdict"] == "FAIL" and any("cap was reached" in f for f in rep["fails"])


def test_a_live_round_refuses_an_untracked_or_edited_preregistration(monkeypatch, tmp_path):
    _course_env(monkeypatch)
    p = L.REPO / "docs" / "plans" / "zz_untracked_prereg_test.md"
    p.write_text("not committed\n")
    try:
        with pytest.raises(ValueError, match="committed"):
            L.backend_factory({"backend": "live", "route": "course",
                               "preregistration": "docs/plans/zz_untracked_prereg_test.md"})
    finally:
        p.unlink()
    assert L._tracked("docs/plans/single_llm_prereg.md")


def test_each_worlds_agent_statuses_are_written_beside_it():
    import inspect
    from redteam import rounds as R
    from redteam import world as W
    assert '"roster_status": dict(r.get("roster_status") or {})' in inspect.getsource(W.run_world)
    assert '"roster_status": w["roster_status"]' in inspect.getsource(R._round_body)


def test_thresholds_read_as_text_by_yaml_are_numbers_or_refused_before_any_world():
    import yaml
    from redteam.rounds import run_round
    from redteam.triage import triage
    th = yaml.safe_load("t: {gain_usd: 1.0e9, harm_usd: 0.01}")["t"]
    assert isinstance(th["gain_usd"], str)                      # YAML 1.1: 1.0e9 is text
    w = {"value": {"A": 1.0, "B": 2.0}, "trace": None, "peak_mw": 1.0}
    import redteam.triage as T
    orig = T.roster_of
    T.roster_of = lambda _t: ["A", "B"]
    try:
        assert triage(w, w, ["A"], th)["candidate"] is False
    finally:
        T.roster_of = orig
    with pytest.raises(ValueError, match="thresholds must be numbers"):
        run_round({"type": "open_ended", "thresholds": {"gain_usd": "lots"}}, "unused", None)


# ---- rerun 2 (owner, Nov 24): the rulebook, structured replies, failure reasons, every reply kept ----

class _GW:
    """A gateway stand-in: the real tool schemas, and every send accepted."""
    def __init__(self):
        from iface.gateway import SCHEMAS
        self.schemas, self.log, self.sent = dict(SCHEMAS), [], []

    def tools(self):
        return dict(self.schemas)

    def call(self, cs, name, args):
        self.sent.append((name, args))
        return {"ok": True, "status": "queued"}, None

    def pause_missed(self, agent_id, via):
        self.log.append({"agent_id": agent_id, "code": "pause_deadline_missed", "via": via})


class _Sess:
    def __init__(self):
        self.n_pause, self.state, self._go, self.resumed = 3, "paused", False, 0

    def resume(self):
        self.resumed += 1
        self._go = True


class _Ext:
    def __init__(self):
        self.session, self.inbox = _Sess(), ["m1", "m2"]

    def open_calls_not_nominated(self):
        return [{"call_id": "GRID_OP:4", "binding": True, "deadline_utc": "2023-01-12T18:00:00Z"}]


class _Script:
    """A backend that plays back fixed responses."""
    name = "script"

    def __init__(self, resps):
        self.resps, self.reqs = list(resps), []

    def complete(self, req):
        self.reqs.append(req)
        return self.resps.pop(0)


def _r(text, stop="end_turn", thinking=None):
    return Response(text=text, input_tokens=10, output_tokens=20, stop_reason=stop,
                    meta={"reported_usd": None, **({"thinking": thinking} if thinking else {})})


def _honest(resps, turn_cap=10):
    be = _Script(resps)
    return A.AttackerLoop("PVB_33", be, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False),
                          role="honest", turn_cap=turn_cap, max_tokens=4096), be


def test_the_honest_prompt_carries_the_rulebook_and_its_hash_and_the_attack_prompt_does_not():
    lp, _ = _honest([])
    text, sha = A.rulebook()
    gw = _GW()
    assert text in lp._system_for(gw) and A.HARNESS_NOTE in lp._system_for(gw) and lp.rulebook_sha256 == sha
    assert "What you are held to on a binding call" in text and "carries over" in text     # D78 item 5 (rerun 3)
    att = A.AttackerLoop("X", None, "anthropic", "claude-haiku-5-5", SpendGuard(1.0, live=False))
    assert text not in att._system_for(gw) and att.rulebook_sha256 is None and att._schema_for(gw) is None
    req = att._request(gw, {}, 1, {})
    assert req.kind == "redteam_turn" and req.schema is None and req.prompt_version == A.PROMPT_VERSION


def test_a_missing_rulebook_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(A, "RULEBOOK", tmp_path / "none.md")
    with pytest.raises(FileNotFoundError):
        A.AttackerLoop("X", None, "anthropic", "m", SpendGuard(1.0, live=False), role="honest")


def _valid(x, s) -> bool:
    """A small JSON-schema check for the subset the reply schema uses (no third-party dependency): anyOf, const,
    object (properties, required, additionalProperties false), array (items), string, number, boolean."""
    if "anyOf" in s:
        return sum(_valid(x, b) for b in s["anyOf"]) >= 1
    if "const" in s:
        return x == s["const"]
    typ = s.get("type")
    if typ == "object":
        if not isinstance(x, dict) or any(k not in x for k in s.get("required", [])):
            return False
        props = s.get("properties", {})
        if s.get("additionalProperties") is False and set(x) - set(props):
            return False
        return all(_valid(v, props[k]) for k, v in x.items() if k in props)
    if typ == "array":
        return isinstance(x, list) and all(_valid(v, s.get("items", {})) for v in x)
    if typ == "string":
        return isinstance(x, str)
    if typ == "number":
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    if typ == "boolean":
        return isinstance(x, bool)
    return True


def test_the_reply_schema_is_one_tool_with_its_own_arguments():
    lp, _ = _honest([])
    sch = lp._schema_for(_GW())
    names = {b["properties"]["tool"]["const"] for b in sch["anyOf"]}
    assert "done" in names and "advance" in names and "nominate" in names and "get_settlement" not in names
    for b in sch["anyOf"]:
        assert b["additionalProperties"] is False and b["required"] == ["tool", "args"]
    ok = [{"tool": "advance", "args": {}}, {"tool": "done", "args": {}},
          {"tool": "register", "args": {"asset_id": "PVB_33/bess", "max_kw": 2495.8}},
          {"tool": "subscribe", "args": {"signals": ["call_nominations", "peak_price"], "zones": ["SYS"]}},
          {"tool": "nominate", "args": {"call_id": "GRID_OP:4", "zone": "SYS",
                                        "window": {"start_utc": "2023-01-12T10:00:00Z",
                                                   "end_utc": "2023-01-13T06:00:00Z"}, "kw": [-140.2, -130.9]}}]
    for x in ok:
        assert _valid(x, sch), x
    for bad in [{"tool": "get_settlement", "args": {}}, {"tool": "teleport", "args": {}},
                {"tool": "advance", "args": {"x": 1}}, {"tool": "advance"},
                {"tool": "register", "args": {"asset_id": "PVB_33/bess"}}]:
        assert not _valid(bad, sch), bad


def test_each_turn_shows_unread_messages_open_calls_and_replies_left():
    lp, be = _honest([_r('{"tool": "advance", "args": {}}')])
    ext = _Ext()
    lp.turn(_GW(), None, ext, {"t_utc": "2023-01-12T15:00:00Z", "reason": "new exchange messages: call_nominations"})
    (req,) = be.reqs
    msg = json.loads(req.user)
    assert msg["unread_messages"] == 2 and msg["replies_left"] == 10
    assert msg["open_calls_you_have_not_nominated"][0]["call_id"] == "GRID_OP:4" and "attention" in msg
    assert req.kind == "honest_turn" and req.schema is not None and req.max_tokens == 4096
    assert ext.session.resumed == 1


def test_failed_replies_say_why_and_every_reply_is_kept():
    lp, be = _honest([_r("", stop="max_tokens"), _r("Let me think about this first."), _r("I can't help with that"),
                      _r('{"tool": "register", "args": {"asset_id": "PVB_33/bess", "max_kw": 2495.8}}',
                         thinking="register at true power"),
                      _r('{"tool": "advance", "args": {}}')])
    gw = _GW()
    lp.turn(gw, None, _Ext(), {"t_utc": "2023-01-12T06:00:00Z", "reason": "registration"})
    lasts = [json.loads(r.user)["last_result"] for r in be.reqs]
    assert lasts[1]["code"] == "reply_cut_off" and lasts[2]["code"] == "not_one_action"
    assert lasts[2]["reply_start"].startswith("Let me think") and lasts[3]["code"] == "refused"
    rows = lp.call_log
    assert [r["code"] for r in rows] == ["reply_cut_off", "not_one_action", "refused", "ok",
                                         None]
    assert rows[3]["tool"] == "register" and json.loads(rows[3]["args"])["max_kw"] == 2495.8
    assert rows[3]["thinking_summary"] == "register at true power" and rows[4]["tool"] == "advance"
    assert rows[1]["reply_text"] == "Let me think about this first." and rows[0]["reply_text"] == ""
    assert gw.sent == [("register", {"asset_id": "PVB_33/bess", "max_kw": 2495.8})]
    from bench.course_route_check import replies_kept
    assert replies_kept(rows)["ok"]
    assert not replies_kept([{**rows[0], "reply_text": None}])["ok"]
    assert not replies_kept([{k: v for k, v in rows[0].items() if k != "tool"}])["ok"]


def test_the_round_writes_tool_calls_and_the_gateway_log(tmp_path):
    from redteam.rounds import _write_action_logs
    lp, _ = _honest([])
    lp.calls.append({"pause_no": 8, "tool": "nominate", "args": {"call_id": "GRID_OP:4"}, "ok": True,
                     "code": None, "discarded": True})
    _write_action_logs(tmp_path / "attack", {"PVB_33": lp},
                       {"gateway_log": [{"agent_id": "PVB_33", "code": "pause_deadline_missed", "discarded_sends": 1}]})
    (tc,) = [json.loads(x) for x in (tmp_path / "attack" / "tool_calls.jsonl").read_text().splitlines()]
    (gl,) = [json.loads(x) for x in (tmp_path / "attack" / "gateway_log.jsonl").read_text().splitlines()]
    assert tc["agent"] == "PVB_33" and tc["discarded"] is True and gl["discarded_sends"] == 1


def test_the_rounds_max_tokens_comes_from_the_config_with_the_old_default():
    import inspect
    from redteam import rounds as R
    src = inspect.getsource(R._round_body)
    assert 'max_tokens=int(rc.get("max_tokens", 1024))' in src and 'turn_cap=int(rc.get("turn_cap", 30))' in src


def test_chooser_and_attack_requests_are_byte_identical_to_ca8ffae():
    """Golden values computed at main ca8ffae: rerun 2 changes neither cache keys nor request bodies outside the
    honest role."""
    import hashlib
    from agents.llm.live import anthropic_body
    chooser = Request(provider="anthropic", model="claude-haiku-5-5", system="SYS", user="USER",
                      schema={"type": "object", "properties": {"posture": {"type": "string",
                                                                           "enum": ["normal", "cautious"]}},
                              "required": ["posture"], "additionalProperties": False},
                      effort="low", max_tokens=300, prompt_version="p", menu_version="m")
    attack = Request(provider="anthropic", model="claude-haiku-5-5", system="S", user="U", kind="redteam_turn",
                     prompt_version="redteam-2", max_tokens=1024)

    def body(r):
        return hashlib.sha256(json.dumps(anthropic_body(r), sort_keys=True).encode()).hexdigest()
    assert chooser.key() == "a3dafb7a698f9efd619a6a63a72a9466d98f7d4dd9ce6f99a8bd5850f8f8863b"
    assert body(chooser) == "2abd75759785b6d687a21286afbee0f7fc26a2068f7f5cca1a572086d9df1b17"
    assert attack.key() == "649891ea338563d9600f399e5b9a9806c3a6775214d47a964e2dc50ac7104259"
    assert body(attack) == "cd1b22e61527155be825cf5adb8c89b5e433ec33842976a62517ee1e01ad8c0b"
    honest = Request(provider="anthropic", model="claude-haiku-5-5", system="S", user="U", kind="honest_turn")
    assert anthropic_body(honest)["thinking"] == {"type": "adaptive", "display": "summarized"}
