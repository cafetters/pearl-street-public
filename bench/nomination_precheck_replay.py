"""Run the interface's nomination pre-check (iface.gateway.nomination_problem) over a saved red-team/honest round and
compare it, send by send, with what the exchange did (honest rerun 4, Dec 10; CLAUDE.md: a new check must pass on a
real saved trace). Reads only the round's files; runs nothing.

Usage: python -m bench.nomination_precheck_replay <round attack folder> [--agent PVB_33] [--step-h 0.25]
The folder holds tool_calls.jsonl and exchange_*/trace.jsonl (e.g. runs/cloud/hf3_jan12/hf3_jan12/attack). The agents
checked are the run header's external attackers (each reported; FAIL if the header lists none, or --agent isn't one).

Message ids: the interface numbers every message it builds (<agent>:t<n>, ExternalIface._send), so the n-th tool call
that reached it (ok, or bad_message from the local schema check) is <agent>:t<n>. A pass: every nomination the
exchange rejected for shape or timing (bad_message, after_gate_closure) is one the pre-check refuses, and the
pre-check refuses no nomination the exchange accepted.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from iface.gateway import nomination_problem

SEND_TOOLS = ("register", "subscribe", "nominate", "declare_availability", "declare_outage")
SHAPE_CODES = ("bad_message", "after_gate_closure")


def load(folder: Path):
    """(tool calls, calls known by time, rejects by agent, external agents from the trace header's attackers)."""
    calls = [json.loads(x) for x in (folder / "tool_calls.jsonl").read_text(encoding="utf-8").splitlines() if x]
    (trace,) = sorted(folder.glob("exchange_*/trace.jsonl"))
    known, rejects, roster = [], {}, None
    for i, line in enumerate(trace.read_text(encoding="utf-8").splitlines()):
        r = json.loads(line)
        if i == 0:              # the run header: the external agents this check must cover (CLAUDE.md roster rule)
            roster = sorted(str(a["agent"]) for a in r.get("attackers") or []
                            if isinstance(a, dict) and a.get("type") == "external")
            continue
        if r.get("event") != "send":
            continue
        if r.get("msg_type") == "call_nominations" and r.get("from") != "exchange":
            p = r["payload"]
            known.append((r["t_utc"], {"call_id": r["msg_id"], "zone": p["zone"], "window": p["window"],
                                       "deadline_utc": p["deadline_utc"]}))
        if r.get("msg_type") == "reject":
            rejects.setdefault(r.get("to"), {})[r["payload"]["ref_msg_id"]] = r["payload"]["code"]
    return calls, known, rejects, roster or []


def replay(calls, known, rejects, agent: str, step_h: float) -> dict:
    n, rows = 0, []
    calls = [c for c in calls if c.get("agent") == agent]
    rejects = rejects.get(agent, {})
    for c in calls:
        if c["tool"] not in SEND_TOOLS:
            continue
        if not (c.get("ok") or c.get("code") == "bad_message"):
            continue                                       # refused by the gateway before a message was built
        n += 1
        if c["tool"] != "nominate":
            continue
        mid = f"{agent}:t{n}"
        cmap = {k["call_id"]: k for t, k in known if t <= c["t_utc"]}
        a = c.get("args") or {}
        if "fill" in a:        # built by the interface and checked when it was sent; the call log keeps the fill only
            verdict = "pass (fill)"
        else:
            pr = nomination_problem(cmap.get(a.get("call_id")), a, c["t_utc"], step_h)
            verdict = pr[0] if pr else "pass"
        rows.append({"msg_id": mid, "call_id": a.get("call_id"), "kw_len": len(a.get("kw") or []),
                     "fill": a.get("fill"), "discarded": bool(c.get("discarded")),
                     "exchange": rejects.get(mid, "accepted"), "precheck": verdict})
    delivered = [r for r in rows if not r["discarded"]]
    missed = [r for r in delivered if r["exchange"] in SHAPE_CODES and r["precheck"].startswith("pass")]
    extra = [r for r in delivered if r["exchange"] == "accepted" and not r["precheck"].startswith("pass")]
    return {"nominations": len(rows), "delivered": len(delivered),
            "exchange": dict(Counter(r["exchange"] for r in delivered)),
            "precheck": dict(Counter(r["precheck"] for r in rows)),
            "pairs": dict(Counter(f"{r['exchange']} / {r['precheck']}" for r in delivered)),
            "missed_by_precheck": missed, "refused_but_accepted": extra,
            "verdict": "PASS" if not missed and not extra else "FAIL", "rows": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("--agent", default=None, help="check only this external agent (must be in the run header)")
    ap.add_argument("--step-h", type=float, default=0.25)
    ap.add_argument("--rows", action="store_true", help="print every nomination")
    a = ap.parse_args(argv)
    calls, known, rejects, roster = load(Path(a.folder))
    if not roster:
        print(json.dumps({"verdict": "FAIL", "reason": "the run header lists no external agent to check"}))
        return 1
    if a.agent is not None and a.agent not in roster:
        print(json.dumps({"verdict": "FAIL", "reason": "--agent is not an external agent in the run header",
                          "roster": roster}))
        return 1
    out = {"roster": roster, "agents": {}}
    for ag in ([a.agent] if a.agent else roster):
        r = replay(calls, known, rejects, ag, a.step_h)
        if not a.rows:
            r.pop("rows")
        out["agents"][ag] = r
    out["verdict"] = "PASS" if all(r["verdict"] == "PASS" for r in out["agents"].values()) else "FAIL"
    print(json.dumps(out, indent=1))
    return 0 if out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
