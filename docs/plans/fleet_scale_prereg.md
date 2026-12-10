# Fleet scaling at 80, 400 and 800 agents: pre-registration (report only)

> **Pre-registration.** Written Dec 10 (about 10:50 ET) on branch `fleet-scale` (plan:
> `docs/plans/fleet_scale_plan.md`). The **run commit** is the commit that adds this file. The five main runs below
> use it, and none of them has run before it. Report only: no milestone, decision or default depends on the result.
> Nothing is merged.

## The question

Does arm C still converge, and does a run finish in reasonable time, with 5 x and 10 x the fleet? Arm C here means:

- price mode and rule 1p;
- today's defaults: D107 trim, D109, D110, 30 rounds per gate, the 100 $/MWh peak-price cap, and the stop rule
  (1 MW, 6 $/MWh, 3 rounds in a row).

## Already known before this file (queues 1a and 1b at `788328a`; Maritime Small)

**Time.** The plan's time problem came from the Dec 9 re-check run. That run took 4,370 s for the full Jan 12-13
window at 80 agents (0.445 s per agent-round). Today the same config (parity config 2, `fs_c_jan12_h100_m5_full`)
took 705 s, at 0.071 s per agent-round. Its results were the same as Dec 9's:

- the same per-gate final max excess (1.88, 0.83, 1.88 and 2.37 MW, all 4 gates at the 30-round cap);
- 13 agents harmed, $6,818.

So Maritime ran about 6 x slower on Dec 9. That queue had 83 runs, so contention is the likely cause; it isn't
measured. That is the platform's speed, not the code's.

**Probe** (timing only, not a result): Jan 13 calls only, 2 rounds per gate.

| agents | wall | seconds per agent-round | peak memory |
|---|---|---|---|
| 80 (the control, 30 rounds) | 276 s | 0.055 | 316 MB |
| 400 | 143 s | 0.059 | 495 MB |
| 800 | 279 s | 0.058 | 767 MB |

Seconds per agent-round stay flat in N. Disclosed: the probe's two rounds are early rounds, and later rounds can be
slower.

**Scaled M0 ceilings** (queue 1b, `bench.m0_fleet`; both regressions pass):

| agents | recorded peak | ceiling | relief | solve |
|---|---|---|---|---|
| 80 | 2,441.2 MW | 2,314.1 MW | 127.1 MW | (`runs/m0_jan12`) |
| 400 | 12,218.5 MW | 11,566.8 MW | 651.7 MW | 19 s |
| 800 | 24,420.3 MW | 23,116.4 MW | 1,303.9 MW | 83 s |

Relief scales about k x.

**Gates.** With `call_dates: [2023-01-13]` the control ran two price-round gates, at 18:45Z and at 20:45Z (the Jan 13
binding call), not the single gate the plan expected. Recorded as found.

## So the main runs are the full window, as the owner asked, plus the one-gate runs

Projected from the full 80-agent run x N / 80 at a flat 0.071 s per agent-round: about 60 min at 400 and about 120 min
at 800. At 800 that is right at the 240-min cap with the PLAN's 2 x margin. Disclosed: if Maritime is as slow as on
Dec 9, the 800 full run will not finish. The one-gate runs (about 50 min projected at 800) still answer the question
in that case.

| run (config `configs/fleet_scale/<run>.yaml`) | agents | effective headroom | gates | M0 ceiling |
|---|---|---|---|---|
| `fs_c_jan12_h100_m5_full_k5` | 400 | 500 MW | all 4 | `runs/m0_jan12_k5` |
| `fs_c_jan12_h100_m5_full_k10` | 800 | 1,000 MW | all 4 | `runs/m0_jan12_k10` |
| `fs_c_jan12_h100_m5_d13_k1` | 80 | 100 MW | Jan 13 calls | `runs/m0_jan12` |
| `fs_c_jan12_h100_m5_d13_k5` | 400 | 500 MW | Jan 13 calls | `runs/m0_jan12_k5` |
| `fs_c_jan12_h100_m5_d13_k10` | 800 | 1,000 MW | Jan 13 calls | `runs/m0_jan12_k10` |

- **80-agent comparisons, from queue 1a at `788328a`.** Same code; this file adds documents only:
  - `fs_c_jan12_h100_m5_full` for the full window;
  - `fs_c_jan12_h100_m5_d13` for the one-gate runs.
- **The queue:**
  - one queue, concurrency 5, budget 7;
  - `--measured-runtime-s 7200`, so the time limit is 240 min, the cap for this work. This is a projection, not a
    measured 800-agent runtime;
  - disclosed: this departs from the PLAN rule that a run type with no measured runtime gets a 24 h pilot. The cap
    comes from the request.
- **Seeds:** fleet_scale seed 11 for all runs; run seed 1.

## What is reported (`bench/fleet_scale_report.py`, from the saved files only)

For each run:

- **Time and memory:** wall time and peak memory; the exchange run's time; seconds per round; seconds per
  agent-round.
- **Per gate:** rounds; whether it met the stop rule; whether it ran to the 30-round cap; steps at the price cap;
  final max excess (MW, and per k MW); final dual residual.
- **Prices:** settled prices (priced steps, max, mean) and the operator's net payout.
- **Peaks:** selfish and exchange peaks for the window and for each local day; peak vs selfish; share of the
  selfish-to-ceiling gap, against the run's own fleet size's ceiling.
- **Harm:** agents harmed and total net harm (section 8's tolerance).
- **Failures:** any run that fails, times out or misses a roster agent (`FAIL_roster`; the roster comes from each
  run's header). `bench/fleet_scale_report.py` was checked first on the real Dec 9 re-check run.

**Plain categories for "converges"** (per gate):

- (a) met the stop rule within 30 rounds;
- (b) ran to the cap, with final max excess at most k MW (the 1 MW band scaled with the fleet);
- (c) ran to the cap, with final max excess above k MW.

Per run, report also whether the peak is below selfish. All of this sits next to the 80-agent runs: at 80, every gate
ran to the cap, with final max excess 0.8 to 2.4 MW.

**"Reasonable time":** each run's wall time against the 240-min cap of this work and against 12 h (the PLAN's 24 h
sandbox limit with the 2 x margin; beyond it a run needs chunking, which isn't built). A run that times out is
reported with the progress the launcher logged.

**k1 identity:** `fs_c_jan12_h100_m5_d13_k1`'s trace must equal the 80-agent control's (`fs_c_jan12_h100_m5_d13` at
`788328a`) line for line after the header, once the run name is replaced. If it doesn't, that is reported as a bug.

**Recorded as found.** No rerun and no change of setting after seeing results. A failed or timed-out run is reported
as such.

## Spend

Before this file: $0.015 for this work (queue 1a $0.0118, queue 1b $0.0030). Parity queue 2 at main's commit is
running, about $0.008. The cap is $5. Queue 3's worst case is 7 sandboxes x 4 h x $0.022/h, about $0.62.
