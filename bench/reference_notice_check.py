"""Reference notice judge (owner, Dec 10; docs/plans/reference_notice_plan.md; declared in
configs/parity_reference_notice/README.md before the runs). Report only.

    python -m bench.reference_notice_check notices <run dir> [<run dir> ...]
    python -m bench.reference_notice_check parity <new_root> <ref_root> <name>=<new_dir>:<ref_dir> [...] [--notices]

notices: in a run with `reference_notice: true`, read the exchange trace and the run's summary header:
  - every accepted `selfish_reference` (metering to exchange; none was rejected) has exactly one `reference_notice`,
    from the exchange, addressed to that asset's holder only (a single id, never a list), with the reference's
    asset_id, call_id, window and net_kw, the call's `binding`, and `imbalance_base` = binding and the header's
    silent_reference; its line comes after the reference and before the call's first `peak_price`; its t_utc is
    before the call's deadline;
  - no notice without a reference, none to another agent; notice ids run ex:rn1..n in order;
  - every call that must carry references (binding priced calls; non-binding priced calls too when the header sets
    silent_reference, D79) has a reference and a notice for every asset of every registered agent;
  - CLAUDE.md roster rule (D101): the roster comes from the summary header; an agent is covered if every one of its
    assets got its notice for every such call; an excluded agent counts only as reported excluded. FAIL if any roster
    agent is missing.
  A trace with deregistrations is not supported (fails closed).

parity: each <new_dir> against its <ref_dir>: every trace (exchange and selfish) line for line once run_id and, in the
new trace only, the reference_notice lines are set aside. No id is normalized: this build adds no metering line, so a
shifted id is a difference. Headers (each trace's line 1 and the summary's `header`) must be equal leaving out only
HEADER_SKIP (run_id, git_commit, run_at_utc, run_name, reference_notice) wherever they appear. summary.json must be
equal leaving out wall-time fields (bench.parity_check.SUMMARY_SKIP and any key containing "wall"),
`reference_notice` inside `messages_per_day`, and `messages_total` less the notice count.
With --notices the new run must also pass `notices`.

Exit 1 if any FAIL.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from itertools import zip_longest

from bench import roster_cover as RC
from bench.parity_check import _skipped


HEADER_SKIP = {"run_id", "git_commit", "run_at_utc", "run_name", "reference_notice"}


class CheckFailed(Exception):
    pass


def _exchange_trace(run: Path) -> Path:
    found = sorted(run.glob("exchange_*/trace.jsonl"))
    if len(found) != 1:
        raise CheckFailed(f"{run}: expected one exchange trace, found {len(found)}")
    return found[0]


def _summary_header(run: Path) -> dict:
    f = run / "summary.json"
    if not f.is_file():
        raise CheckFailed(f"{run}: no summary.json")
    return (json.loads(f.read_text(encoding="utf-8")) or {}).get("header") or {}


def notices(run: Path) -> dict:
    """The notices check on one run folder (see the module text). Returns counts; raises CheckFailed."""
    path = _exchange_trace(run)
    with open(path, encoding="utf-8") as f:
        header = json.loads(next(f))
        ex = header.get("exchange") or {}
        if not ex.get("reference_notice"):
            raise CheckFailed(f"{path}: the header does not set reference_notice")
        metering = ex.get("metering_id", "metering")
        silent = bool(ex.get("silent_reference"))
        calls: dict[str, dict] = {}
        first_price: dict[str, int] = {}
        reg: dict[str, str] = {}                 # register msg_id -> agent
        assets: dict[str, list[str]] = {}        # agent -> asset ids
        refs: dict[tuple, tuple] = {}            # (call, asset) -> (line index, payload, msg_id)
        notes: list[tuple] = []                  # (line index, message)
        rejected: set[str] = set()
        for i, line in enumerate(f):
            m = json.loads(line)
            typ, p, frm = m.get("msg_type"), m.get("payload") or {}, m.get("from")
            if m.get("event") == "dropped":
                continue
            if typ == "deregister":
                raise CheckFailed(f"{path}: deregistrations are not supported by this check")
            if typ == "call_nominations" and frm == "exchange":
                calls.setdefault(p["call_id"], p)
            elif typ == "peak_price" and frm == "exchange":
                first_price.setdefault(p["call_id"], i)
            elif typ == "register" and frm == p.get("agent_id"):
                reg[m["msg_id"]] = p["agent_id"]
                assets[p["agent_id"]] = [a["asset_id"] for a in p.get("assets") or []]
            elif typ == "reject" and frm == "exchange":
                rejected.add(p.get("ref_msg_id"))
            elif typ == "selfish_reference" and frm == metering:
                key = (p["call_id"], p["asset_id"])
                if key in refs:
                    raise CheckFailed(f"{path}: two selfish_reference lines for {key}")
                refs[key] = (i, p, m["msg_id"])
            elif typ == "reference_notice":
                notes.append((i, m))
    for mid in rejected & {r[2] for r in refs.values()}:
        raise CheckFailed(f"{path}: selfish_reference {mid} was rejected (the run should have stopped)")
    for mid, aid in reg.items():
        if mid in rejected:
            assets.pop(aid, None)                # D101: a refused registration leaves the agent out
    holder = {x: a for a, xs in assets.items() for x in xs}
    ids = [m["msg_id"] for _, m in notes]
    if ids != [f"ex:rn{k}" for k in range(1, len(ids) + 1)]:
        raise CheckFailed(f"{path}: notice ids are not ex:rn1..{len(ids)}")
    by_key: dict[tuple, tuple] = {}
    for i, m in notes:
        p = m.get("payload") or {}
        key = (p.get("call_id"), p.get("asset_id"))
        if m.get("from") != "exchange":
            raise CheckFailed(f"{path}: notice {m['msg_id']} not from the exchange")
        if key in by_key:
            raise CheckFailed(f"{path}: two notices for {key}")
        if key not in refs:
            raise CheckFailed(f"{path}: notice {m['msg_id']} has no accepted reference")
        ri, rp, _ = refs[key]
        call = calls.get(key[0])
        if call is None:
            raise CheckFailed(f"{path}: notice {m['msg_id']} names an unknown call")
        if m.get("to") != holder.get(key[1]) or not isinstance(m.get("to"), str):
            raise CheckFailed(f"{path}: notice {m['msg_id']} addressed to {m.get('to')!r}, holder "
                              f"{holder.get(key[1])!r}")
        want = {"asset_id": rp["asset_id"], "call_id": rp["call_id"], "window": rp["window"], "net_kw": rp["net_kw"],
                "binding": bool(call["binding"]), "imbalance_base": bool(call["binding"]) and silent}
        if p != want:
            raise CheckFailed(f"{path}: notice {m['msg_id']} payload differs from its reference")
        if not i > ri:
            raise CheckFailed(f"{path}: notice {m['msg_id']} comes before its reference")
        if key[0] not in first_price or not i < first_price[key[0]]:
            raise CheckFailed(f"{path}: notice {m['msg_id']} is not before the call's first peak_price")
        if not m["t_utc"] < call["deadline_utc"]:
            raise CheckFailed(f"{path}: notice {m['msg_id']} at {m['t_utc']}, deadline {call['deadline_utc']}")
        by_key[key] = (i, m)
    missing_notice = sorted(set(refs) - set(by_key))
    if missing_notice:
        raise CheckFailed(f"{path}: {len(missing_notice)} accepted references without a notice, e.g. "
                          f"{missing_notice[:3]}")
    expected = sorted(c for c in first_price if calls.get(c, {}).get("binding") or silent)
    if not expected:
        raise CheckFailed(f"{path}: no priced call carries references")
    covered = {a for a, xs in assets.items() if xs and all((c, x) in by_key for c in expected for x in xs)}
    gaps = sorted((c, x) for a, xs in assets.items() for x in xs for c in expected if (c, x) not in by_key)
    if gaps:
        raise CheckFailed(f"{path}: {len(gaps)} (call, asset) pairs of registered agents without a notice, e.g. "
                          f"{gaps[:3]}")
    try:
        cov = RC.coverage(_summary_header(run), covered)
    except RC.RosterError as e:
        raise CheckFailed(f"{run}: roster: {e}")
    if cov["missing"]:
        raise CheckFailed(f"{run}: roster agents without their notices: {cov['missing'][:10]}")
    return {"notices": len(notes), "calls_with_references": len(expected), "agents_covered": len(covered),
            "excluded": cov["excluded"]}


class _Count:
    def __init__(self):
        self.n = 0

    def __call__(self, m: dict) -> bool:
        if m.get("msg_type") == "reference_notice":
            self.n += 1
            return False
        return True


def _eq(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def _strip_header(h):
    """A header without HEADER_SKIP keys, at any depth."""
    if isinstance(h, dict):
        return {k: _strip_header(v) for k, v in h.items() if k not in HEADER_SKIP}
    if isinstance(h, list):
        return [_strip_header(v) for v in h]
    return h


def _diff(a, b, path="", out=None, n_notes=0):
    """Paths where two summaries differ, leaving out HEADER_SKIP in the header, wall fields and the notice counts."""
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if path == "" and k == "header":
                if _strip_header(a.get(k)) != _strip_header(b.get(k)):
                    out.append("/header")
                continue
            if _skipped(k):
                continue
            p = f"{path}/{k}"
            if k == "reference_notice" and "/messages_per_day/" in p:
                continue
            if k not in a or k not in b:
                out.append(p)
                continue
            if k == "messages_total" and isinstance(a[k], int) and isinstance(b[k], int):
                if b[k] - a[k] != n_notes:
                    out.append(p)
                continue
            _diff(a[k], b[k], p, out, n_notes)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(path)
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                _diff(x, y, f"{path}[{i}]", out, n_notes)
    elif not _eq(a, b):
        out.append(path)
    return out


def _lines(path: Path):
    with open(path, encoding="utf-8") as f:
        yield json.loads(next(f))                         # the header line
        for line in f:
            yield json.loads(line)


def _norm(m: dict) -> str:
    if m.get("event") == "header":
        return json.dumps(_strip_header(m), sort_keys=True)
    m = dict(m)
    m.pop("run_id", None)
    return json.dumps(m, sort_keys=True)


def _compare(new: Path, ref: Path, keep) -> dict:
    """Line by line, header included (HEADER_SKIP set aside), run_id dropped, no id normalization."""
    first, n_ref, n_new, sample = None, 0, 0, None
    a_it = (_norm(m) for m in _lines(ref))
    b_it = (_norm(m) for m in _lines(new) if keep(m))
    for i, (a, b) in enumerate(zip_longest(a_it, b_it)):
        n_ref += a is not None
        n_new += b is not None
        if first is None and a != b:
            first, sample = i, {"ref": (a or "")[:300], "new": (b or "")[:300]}
    return {"first_diff_line": first, "ref_lines": n_ref, "new_lines": n_new, **({"sample": sample} if sample else {})}


def parity(new: Path, ref: Path) -> dict:
    res = {"traces": {}, "notice_lines": {}}
    exch_notes = 0
    for t in sorted(ref.rglob("trace.jsonl")):
        rel = t.relative_to(ref)
        n = new / rel
        if not n.exists():
            res["traces"][str(rel)] = "missing"
            continue
        cnt = _Count()
        c = _compare(n, t, cnt)
        res["notice_lines"][str(rel)] = cnt.n
        if str(rel).startswith("exchange"):
            exch_notes += cnt.n
        res["traces"][str(rel)] = "identical" if c["first_diff_line"] is None else c
    sa = json.loads((ref / "summary.json").read_text(encoding="utf-8"))
    sb = json.loads((new / "summary.json").read_text(encoding="utf-8"))
    res["summary_diffs"] = _diff(sa, sb, n_notes=exch_notes)[:20]
    ok = (bool(res["traces"]) and all(v == "identical" for v in res["traces"].values())
          and not res["summary_diffs"])
    res["verdict"] = "PASS" if ok else "FAIL"
    return res


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in ("notices", "parity"):
        print(__doc__)
        return 2
    rows = {}
    if args[0] == "notices":
        for d in args[1:]:
            try:
                rows[d] = {"verdict": "PASS", **notices(Path(d))}
            except CheckFailed as e:
                rows[d] = {"verdict": "FAIL", "why": str(e)}
    else:
        with_notices = "--notices" in args
        rest = [a for a in args[1:] if a != "--notices"]
        new_root, ref_root, pairs = Path(rest[0]), Path(rest[1]), rest[2:]
        for p in pairs:
            name, dirs = p.split("=", 1)
            nd, rd = dirs.split(":", 1)
            r = parity(new_root / nd, ref_root / rd)
            if with_notices:
                try:
                    r["notices"] = notices(new_root / nd)
                except CheckFailed as e:
                    r["notices"] = {"FAIL": str(e)}
                    r["verdict"] = "FAIL"
            rows[name] = r
    for k, r in rows.items():
        print(r["verdict"], k, json.dumps({a: b for a, b in r.items() if a != "verdict"}, default=str)[:1500],
              flush=True)
    v = [r["verdict"] for r in rows.values()]
    print(f"reference_notice {args[0]}: {v.count('PASS')} PASS, {v.count('FAIL')} FAIL of {len(rows)}")
    return 1 if "FAIL" in v or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
