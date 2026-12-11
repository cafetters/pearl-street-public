"""Ownership-share cap, proof B (docs/plans/ownership_cap_plan.md): the coalition re-run configs.

    python -m bench.ownership_cap_configs        # writes configs/ownership_cap/ocap_jan09_<sNN>_<on|off>_<code>.yaml

Each is a copy of configs/owner_concentration/oc_jan09_<sNN>_on_<code>.yaml (D106's cap on, R = 50 MW) with only
run_name changed; the `off` copy also sets `ownership_cap: false`. `on` runs with the code default (0.10)."""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SHARES = ("s10", "s25", "s50")
CODES = ("tw", "rn", "ph", "ws", "sh")


def make(out_dir: Path = REPO / "configs/ownership_cap") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for s in SHARES:
        for code in CODES:
            src = REPO / f"configs/owner_concentration/oc_jan09_{s}_on_{code}.yaml"
            text = src.read_text(encoding="utf-8")
            for cap in ("on", "off"):
                name = f"ocap_jan09_{s}_{cap}_{code}"
                new = re.sub(r"^run_name: \S+", f"run_name: {name}", text, count=1, flags=re.M)
                head = (f"# Ownership-cap proof B: copy of {src.relative_to(REPO).as_posix()} with only run_name changed"
                        + ("; ownership_cap: false appended" if cap == "off" else "") + "\n")
                body = head + new + ("" if new.endswith("\n") else "\n") + ("ownership_cap: false\n" if cap == "off" else "")
                p = out_dir / f"{name}.yaml"
                p.write_text(body, encoding="utf-8")
                written.append(p)
    return written


if __name__ == "__main__":
    for p in make():
        print(p.relative_to(REPO).as_posix())
