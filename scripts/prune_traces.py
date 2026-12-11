"""Trim old run traces to their header line, on an owner-approved list (owner, Dec 11: laptop disk).

    python scripts/prune_traces.py list  [--root runs/cloud] [--days 7] [--keep runs/prune_keep.txt] [--out FILE]
    python scripts/prune_traces.py apply FILE

`list` finds every trace.jsonl under --root whose file is older than --days, skips any path containing a line of the
keep file (one substring per line, # comments), and writes FILE: one trace path per line, with a comment header
giving the count, the total size and the space it would really free (a hard-linked trace frees nothing until its
last link goes). Nothing is changed. Read the list, delete lines to keep those traces, then hand it to `apply`.

`apply` trims exactly the traces in FILE. For each one it writes, next to it:
  trace_header.json   the trace's first line (config, seed, git commit: CLAUDE.md's required header)
  trace_pruned.json   original size, line count, sha256 and the UTC time it was trimmed
and then deletes trace.jsonl. summary.json, reports, logs and every other file stay. A trimmed run can't be
re-judged from its trace; rerun it on Maritime at the commit in trace_header.json if that is ever needed.
A path that is not a trace.jsonl under runs/, or whose first line isn't a JSON object, is refused and left alone.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _keep_patterns(path: Path | None) -> list[str]:
    if path is None or not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line.replace("\\", "/"))
    return out


def candidates(root: Path, days: float, keep: list[str], now: float | None = None) -> list[Path]:
    now = time.time() if now is None else now
    cut = now - days * 86400
    out = []
    for p in sorted(root.rglob("trace.jsonl")):
        if not p.is_file() or p.stat().st_mtime > cut:
            continue
        rel = p.as_posix()
        if any(k in rel for k in keep):
            continue
        out.append(p)
    return out


def _gb(n: int) -> str:
    return f"{n / 1e9:.2f} GB"


def write_list(paths: list[Path], out: Path, days: float) -> dict:
    total = sum(p.stat().st_size for p in paths)
    frees = sum(p.stat().st_size for p in paths if p.stat().st_nlink <= 1)
    head = [f"# prune_traces list, {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
            f"# {len(paths)} traces older than {days:g} days, {_gb(total)} in total; frees about {_gb(frees)} "
            f"(hard-linked traces free nothing until their last link is trimmed)",
            "# delete a line to keep that trace; then: python scripts/prune_traces.py apply <this file>"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(head + [p.as_posix() for p in paths]) + "\n", encoding="utf-8")
    return {"n": len(paths), "total_bytes": total, "frees_bytes": frees}


def trim(p: Path) -> dict:
    p = p.resolve()
    runs = (REPO / "runs").resolve()
    if p.name != "trace.jsonl" or runs not in p.parents:
        raise ValueError(f"not a trace.jsonl under runs/: {p}")
    h = hashlib.sha256()
    n, first = 0, None
    with open(p, "rb") as f:
        for line in f:
            if first is None:
                first = line
            h.update(line)
            n += 1
    try:
        header = json.loads(first or b"")
    except ValueError:
        header = None
    if not isinstance(header, dict):
        raise ValueError(f"first line is not a JSON object: {p}")
    size = p.stat().st_size
    (p.parent / "trace_header.json").write_text(json.dumps(header, indent=1, sort_keys=True), encoding="utf-8")
    (p.parent / "trace_pruned.json").write_text(json.dumps({
        "trace": "trace.jsonl", "bytes": size, "lines": n, "sha256": h.hexdigest(),
        "pruned_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "trimmed by scripts/prune_traces.py on an owner-approved list; header kept in trace_header.json"},
        indent=1), encoding="utf-8")
    os.remove(p)
    return {"path": p.as_posix(), "bytes": size}


def apply(listfile: Path) -> dict:
    done, refused = [], []
    for line in listfile.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = Path(line)
        p = p if p.is_absolute() else REPO / p
        if not p.exists():
            refused.append((line, "missing"))
            continue
        try:
            done.append(trim(p))
        except (ValueError, OSError) as e:
            refused.append((line, str(e)))
    return {"trimmed": len(done), "bytes": sum(d["bytes"] for d in done), "refused": refused}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("list")
    a.add_argument("--root", default="runs/cloud")
    a.add_argument("--days", type=float, default=7.0)
    a.add_argument("--keep", default="runs/prune_keep.txt")
    a.add_argument("--out", default=None)
    b = sub.add_parser("apply")
    b.add_argument("file")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        root = Path(args.root)
        root = root if root.is_absolute() else REPO / root
        keep = Path(args.keep)
        keep = keep if keep.is_absolute() else REPO / keep
        out = Path(args.out) if args.out else REPO / "runs" / f"prune_list_{datetime.now().strftime('%Y%m%d')}.txt"
        r = write_list(candidates(root, args.days, _keep_patterns(keep)), out, args.days)
        print(f"{r['n']} traces, {_gb(r['total_bytes'])} total, frees about {_gb(r['frees_bytes'])}; list: {out}")
        return 0
    r = apply(Path(args.file))
    print(f"trimmed {r['trimmed']} traces ({_gb(r['bytes'])}); refused {len(r['refused'])}")
    for line, why in r["refused"]:
        print(f"  refused {line}: {why}")
    return 1 if r["refused"] else 0


if __name__ == "__main__":
    sys.exit(main())
