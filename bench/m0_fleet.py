"""M0 ceiling at fleet scale as a launcher run (owner, Dec 10): `python -m bench.cloud_queue ... --module bench.m0_fleet`.

    python -m bench.m0_fleet <config.yaml>

The config is a run config with `fleet_scale` set. Its m0_dir names the recorded fleet's M0 folder for the window, only
so the launcher's window check passes; it is not read. bench.m0's plain ceiling is built on the scaled slice
(sim.fleet_scale) and written to runs/<run_name>/ (ceiling.json, dual_15min.csv, run.json), with summary.json (the
ceiling, for the launcher) and trace.jsonl (one header line: config, seed, git commit). Copy the folder to the
scaled runs' m0_dir afterwards; sim/run_m1.py uses a ceiling only when its agent count equals the run's.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from bench import m0
from bench.runinfo import run_header
from sim import fleet_scale
from sim.data import REPO


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cfg_path = Path(argv[0])
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    if fleet_scale.setting(cfg) is None:
        raise SystemExit("bench.m0_fleet needs a config with fleet_scale")
    name = str(cfg["run_name"])
    out = REPO / "runs" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "trace.jsonl").write_text(json.dumps({"event": "header", **run_header("bench/m0_fleet.py", cfg,
                                                                                  cfg.get("seed"))}) + "\n",
                                     encoding="utf-8")
    tmp = out / "m0_config.yaml"           # the same config, writing into this run's folder
    tmp.write_text(yaml.safe_dump({**cfg, "m0_dir": f"runs/{name}"}, sort_keys=False), encoding="utf-8")
    m0.main(tmp)
    ceiling = json.loads((out / "ceiling.json").read_text(encoding="utf-8"))
    (out / "summary.json").write_text(json.dumps({"header": run_header("bench/m0_fleet.py", cfg, cfg.get("seed")),
                                                  "ceiling": ceiling}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
