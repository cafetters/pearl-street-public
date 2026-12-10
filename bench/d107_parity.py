"""D107 parity judge, flag on (declared in configs/parity_d107/README.md before the runs). Report only.

    python -m bench.d107_parity <new_root> <ref_root> <name>=<new_dir>:<ref_dir> [...]

<new_dir> is a run with `nomination_power_check: trim`, <ref_dir> the same config without that line at the same
commit. Per pair:

  - the new run's `idle_reference` lines are set aside (ids metering:idle1..n in order; the flag adds nothing else in
    an honest run), then every trace (exchange and selfish) must match the reference line for line: header and run_id
    set aside, keys sorted, bench.d78_parity's metering:<digits> normalization (the same comparison as
    bench.d110_parity);
  - no `nomination_trimmed` line and no `over_power_nomination` reject in the new run;
  - the D110 quiet logs (summary quiet_stats: by path, rung and agent) are equal in the two runs (with the flag on,
    the idle reference is D110's rung 2 on the paths that carry a call, so a quiet step there would move from rung 3
    to rung 2; the no-call paths, zone room, cap rebase and prep clearing, can't move);
  - exactly one idle reference per (call, asset of a registered agent): active assets x calls lines, no pair twice;
  - rule 10 (D101): every roster agent in the new run's summary header is covered (it registered, so its assets
    have an idle reference for every call); an excluded agent counts only if reported as excluded.

Verdict PASS or FAIL per pair; exit 1 if any FAIL.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from bench import d110_parity as D110
from bench import roster_cover as RC


class _Trim:
    """Sets aside idle_reference lines, checking their ids; counts trims, over-power rejects, calls and idle refs."""

    def __init__(self):
        self.ids, self.trims, self.rejects, self.dup = [], 0, 0, 0
        self.calls: set[str] = set()
        self.idle: dict[str, set[str]] = {}          # call_id -> asset ids with an idle reference
        self.assets: dict[str, list[str]] = {}       # agent -> asset ids (from register)
        self.reg_ids: dict[str, str] = {}            # register msg_id -> agent

    def __call__(self, m: dict) -> bool:
        typ, p = m.get("msg_type"), m.get("payload") or {}
        if typ == "idle_reference":
            self.ids.append(m.get("msg_id"))
            got = self.idle.setdefault(p.get("call_id"), set())
            self.dup += p.get("asset_id") in got
            got.add(p.get("asset_id"))
            return False
        if typ == "nomination_trimmed":
            self.trims += 1
        elif typ == "reject" and p.get("code") == "over_power_nomination":
            self.rejects += 1
        elif typ == "call_nominations" and m.get("from") == "exchange" and "call_id" in p:
            self.calls.add(p["call_id"])
        elif typ == "register" and m.get("from") == p.get("agent_id"):
            self.assets[p["agent_id"]] = [a["asset_id"] for a in p.get("assets") or []]
            self.reg_ids[m.get("msg_id")] = p["agent_id"]
        elif typ == "reject" and p.get("ref_msg_id") in self.reg_ids:      # D101: a refused registration
            self.assets.pop(self.reg_ids[p["ref_msg_id"]], None)
        return True




def judge(new: Path, ref: Path) -> dict:
    res = {"traces": {}, "problems": []}
    header = (json.loads((new / "summary.json").read_text(encoding="utf-8")) or {}).get("header") or {}
    exch = None
    for t in sorted(ref.rglob("trace.jsonl")):
        rel = t.relative_to(ref)
        n = new / rel
        if not n.exists():
            res["traces"][str(rel)] = "missing"
            continue
        f = _Trim()
        c = D110._compare(n, t, f)
        res["traces"][str(rel)] = "identical" if c["first_diff_line"] is None else c
        if f.ids != [f"metering:idle{i}" for i in range(1, len(f.ids) + 1)]:
            res["problems"].append(f"{rel}: idle_reference ids are not metering:idle1..{len(f.ids)}")
        if f.trims or f.rejects:
            res["problems"].append(f"{rel}: {f.trims} nomination_trimmed lines, {f.rejects} over_power rejects")
        if str(rel).startswith("exchange"):
            exch = f
            res["idle_reference_lines"] = len(f.ids)
    if exch is None:
        res["problems"].append("no exchange trace in the new run")
    else:
        if not exch.ids:
            res["problems"].append("no idle_reference lines in the exchange trace: the flag did not run")
        all_assets = {x for assets in exch.assets.values() for x in assets}
        want = len(all_assets) * len(exch.calls)
        res["idle_expected"] = want
        if exch.dup or len(exch.ids) != want or set(exch.idle) - exch.calls:
            res["problems"].append(f"idle_reference lines {len(exch.ids)} (duplicates {exch.dup}), expected one per "
                                   f"call and registered asset: {want}")
        covered = {a for a, assets in exch.assets.items()
                   if assets and all(all(x in exch.idle.get(c, set()) for x in assets) for c in exch.calls)}
        try:
            cov = RC.coverage(header, covered)
        except RC.RosterError as e:
            res["problems"].append(f"roster: {e}")
        else:
            res["roster"] = {"covered": len(covered), "excluded": cov["excluded"], "missing": cov["missing"]}
            if cov["missing"]:
                res["problems"].append(f"roster agents with no idle reference for some call: {cov['missing'][:10]}")
    qn, qr = D110._quiet_stats(new), D110._quiet_stats(ref)
    res["quiet_filled"] = {"new": None if qn is None else qn.get("filled"),
                           "ref": None if qr is None else qr.get("filled")}
    if (qn is None) != (qr is None):
        res["problems"].append("quiet_stats in one summary only")
    elif qn != qr:
        res["problems"].append("quiet logs differ (by path, rung or agent)")
    ok = (bool(res["traces"]) and not res["problems"] and all(v == "identical" for v in res["traces"].values()))
    res["verdict"] = "PASS" if ok else "FAIL"
    return res


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    new_root, ref_root, pairs = Path(args[0]), Path(args[1]), args[2:]
    rows = {}
    for p in pairs:
        name, dirs = p.split("=", 1)
        nd, rd = dirs.split(":", 1)
        rows[name] = judge(new_root / nd, ref_root / rd)
        print(rows[name]["verdict"], name, json.dumps({k: v for k, v in rows[name].items() if k != "verdict"},
                                                      default=str)[:1500], flush=True)
    v = [r["verdict"] for r in rows.values()]
    print(f"d107 flag on: {v.count('PASS')} PASS, {v.count('FAIL')} FAIL of {len(rows)}")
    return 1 if "FAIL" in v or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
