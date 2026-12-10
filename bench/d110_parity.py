"""D110 parity judge (declared in configs/parity_d110/README.md before the runs). Report only.

Two comparisons, each run against its reference by folder:

  flag-off   <new>/ (branch d110, no quiet_counts key: D109 on in price mode) against <ref>/ (main): bench.d78_parity's
             rule. Every trace matches line for line once the header, run_id, D79's non-binding selfish_reference
             lines (exact count) and the shifted metering:<n> ids are set aside. Arm A and B runs run no price rounds,
             so D79 expects no lines there and the traces must be identical.
  flag-on    <new>/ (quiet_counts: true) against <ref>/ (the flag-off run at the same commit). The new trace's
             site_net lines are set aside (one per active agent, ids metering:siteN, every other metering id
             unchanged). If the run's quiet log (summary quiet_stats) counts no filled agent-step, every trace must
             then be identical. If it counts any, the traces must be identical up to the first difference and the
             run is reported as a finding (FILLED) with its counts and that first difference; never set aside.

Traces are compared as they are read, line by line (the same normalization as bench.d78_parity: run_id dropped, keys
sorted, metering:<digits> ids replaced), so memory stays small on a laptop.

    python -m bench.d110_parity flag-off <new_root> <ref_root> <name>=<new_dir>:<ref_dir> [...]
    python -m bench.d110_parity flag-on  <new_root> <ref_root> <name>=<new_dir>:<ref_dir> [...]
    python -m bench.d110_parity same     <new_root> <ref_root> <name>=<new_dir>:<ref_dir> [...]   (merge retest, Dec 9)
"""
from __future__ import annotations

import json
import sys
from itertools import zip_longest
from pathlib import Path

from bench import d78_parity as D78


def _quiet_stats(run: Path) -> dict | None:
    s = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    evs = list((s.get("exchange_by_headroom_mw") or {}).values())
    return evs[0].get("quiet_stats") if len(evs) == 1 else None


def _norm1(m: dict) -> str:
    return D78._norm([m])[0]


def _lines(path: Path):
    with open(path, encoding="utf-8") as f:
        next(f)                                           # the header line
        for line in f:
            yield json.loads(line)


class _Off:
    """bench.d78_parity.strip_d79 as a stream: drops selfish_reference lines for non-binding calls, counting them and
    what they should be (assets with a binding-call reference x non-binding calls that ran price rounds)."""

    def __init__(self):
        self.binding, self.priced, self.assets, self.removed = {}, set(), set(), 0

    def __call__(self, m: dict) -> bool:
        p = m.get("payload") or {}
        typ = m.get("msg_type")
        if typ == "call_nominations" and "call_id" in p:
            self.binding[p["call_id"]] = bool(p.get("binding"))
        elif typ == "peak_price":
            self.priced.add(p.get("call_id"))
        elif typ == "selfish_reference":
            b = self.binding.get(p["call_id"])
            if b is True:
                self.assets.add(p["asset_id"])
            elif b is False:
                self.removed += 1
                return False
        return True

    def expected(self) -> int:
        return len(self.assets) * len({c for c in self.priced if self.binding.get(c) is False})


class _On:
    """Drops the site_net lines, checking their ids run metering:site1..n."""

    def __init__(self):
        self.ids = []

    def __call__(self, m: dict) -> bool:
        if m.get("msg_type") == "site_net":
            self.ids.append(m.get("msg_id"))
            return False
        return True


def _compare(new: Path, ref: Path, keep) -> dict:
    """Line by line: the first differing line (index after filtering) or None, and the line counts."""
    first, n_ref, n_new, sample = None, 0, 0, None
    a_it = (_norm1(m) for m in _lines(ref))
    b_it = (_norm1(m) for m in _lines(new) if keep(m))
    for i, (a, b) in enumerate(zip_longest(a_it, b_it)):
        n_ref += a is not None
        n_new += b is not None
        if first is None and a != b:
            first, sample = i, {"ref": (a or "")[:300], "new": (b or "")[:300]}
    return {"first_diff_line": first, "ref_lines": n_ref, "new_lines": n_new, **({"sample": sample} if sample else {})}


def judge_off(new: Path, ref: Path) -> dict:
    res = {"traces": {}, "d79_lines": {}}
    for t in sorted(ref.rglob("trace.jsonl")):
        rel = t.relative_to(ref)
        n = new / rel
        if not n.exists():
            res["traces"][str(rel)] = "missing"
            continue
        f = _Off()
        c = _compare(n, t, f)
        res["d79_lines"][str(rel)] = {"removed": f.removed, "expected": f.expected()}
        if f.removed != f.expected():
            res["traces"][str(rel)] = f"d79 lines {f.removed} vs expected {f.expected()}"
        else:
            res["traces"][str(rel)] = "identical" if c["first_diff_line"] is None else c
    ok = bool(res["traces"]) and all(v == "identical" for v in res["traces"].values())
    res["verdict"] = "PASS" if ok else "FAIL"
    return res


def judge_on(new: Path, ref: Path) -> dict:
    qs = _quiet_stats(new)
    res = {"traces": {}, "site_net_lines": {}, "quiet_stats": qs}
    if qs is None:
        res.update(verdict="FAIL", why="no quiet_stats in the flag-on summary")
        return res
    filled = int(qs.get("filled", 0))
    bad_ids = False
    for t in sorted(ref.rglob("trace.jsonl")):
        rel = t.relative_to(ref)
        n = new / rel
        if not n.exists():
            res["traces"][str(rel)] = "missing"
            continue
        f = _On()
        c = _compare(n, t, f)
        res["site_net_lines"][str(rel)] = len(f.ids)
        if f.ids != [f"metering:site{i}" for i in range(1, len(f.ids) + 1)]:
            res["traces"][str(rel)] = f"site_net ids not metering:site1..{len(f.ids)}"
            bad_ids = True
            continue
        res["traces"][str(rel)] = "identical" if c["first_diff_line"] is None else c
    if bad_ids or any(v == "missing" for v in res["traces"].values()):
        res["verdict"] = "FAIL"
    elif filled == 0:
        res["verdict"] = "PASS" if all(v == "identical" for v in res["traces"].values()) else "FAIL"
    else:
        res["verdict"] = "FILLED"          # a finding: the stand-in fired with nobody quiet on purpose
    exch = [k for k in res["site_net_lines"] if k.startswith("exchange")]
    if exch and not res["site_net_lines"][exch[0]]:
        res["verdict"] = "FAIL"
        res["why"] = "no site_net lines in the exchange trace"
    return res


def judge_same(new: Path, ref: Path) -> dict:
    """Merge retest (Dec 9): the same config at two commits. Every trace identical (header and run_id set aside, the
    usual normalization) and the quiet logs equal; nothing else set aside."""
    res = {"traces": {}, "quiet_stats_equal": _quiet_stats(new) == _quiet_stats(ref)}
    for t in sorted(ref.rglob("trace.jsonl")):
        rel = t.relative_to(ref)
        n = new / rel
        if not n.exists():
            res["traces"][str(rel)] = "missing"
            continue
        c = _compare(n, t, lambda m: True)
        res["traces"][str(rel)] = "identical" if c["first_diff_line"] is None else c
    ok = bool(res["traces"]) and res["quiet_stats_equal"] and all(v == "identical" for v in res["traces"].values())
    res["verdict"] = "PASS" if ok else "FAIL"
    return res


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    mode, new_root, ref_root, pairs = args[0], Path(args[1]), Path(args[2]), args[3:]
    fn = {"flag-off": judge_off, "flag-on": judge_on, "same": judge_same}[mode]
    rows = {}
    for p in pairs:
        name, dirs = p.split("=", 1)
        nd, rd = dirs.split(":", 1)
        rows[name] = fn(new_root / nd, ref_root / rd)
        print(rows[name]["verdict"], name, json.dumps({k: v for k, v in rows[name].items() if k != "verdict"},
                                                      default=str)[:1500], flush=True)
    verdicts = [r["verdict"] for r in rows.values()]
    print(f"{mode}: {verdicts.count('PASS')} PASS, {verdicts.count('FILLED')} FILLED, {verdicts.count('FAIL')} FAIL "
          f"of {len(rows)}")
    return 1 if "FAIL" in verdicts else 0


if __name__ == "__main__":
    sys.exit(main())
