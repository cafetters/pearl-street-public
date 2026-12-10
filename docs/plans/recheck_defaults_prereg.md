# Re-check: do M2a's and M3's passes still hold with D109 and D110 on by default?

> **Pre-registration (report only).** Written Dec 9 on branch `recheck-defaults`, from the D110 merge candidate
> `88f8ea8`. The **run commit** is the commit that adds this file
> (`git log -1 --format=%H -- docs/plans/recheck_defaults_prereg.md`). Every run uses it. None of these 83 configs has
> run before that commit. Nothing is committed on `recheck-defaults` until both judges below have run, because the
> D90 replay needs the judging checkout's HEAD to be the run commit (or judge from a detached worktree at it).

## Why

Two milestone passes were judged before two new code defaults existed:

- **D109:** `silent_reference` (D78, with D79's references) is on by default in price mode with rule 1p.
- **D110:** `quiet_counts` is on by default. A registered agent that sends no nomination for a step counts at a
  stand-in wherever nominations are summed.

The passes are:

- **M2a**, passed Nov 3 under D75's restated gate at the $5 margin (23 windows, 100 MW, arm C, rule 1p, cap 100).
- **M3**, passed Nov 11 under D85 (D61 v2): 35 PASS, 5 NOT_EXERCISED, 0 FAIL at $5.

The question is plain: run the same configs on today's code, with its defaults, and apply the same judges with the same
pass rules. Do both passes still hold?

The re-check judges the code as it behaves now by default. So other defaults added since the original runs apply
too:

- D-a's two M5 defenses (`register_power_check`, `reference_power_cap`), on unless a config says false;
- D101's roster statuses.

The one default held back is D86's `nomination_span` for M2a (below), because M2a's configs predate it.

## The runs (83)

**M2a, 23 runs.** These are the 23 windows of the Nov 1 queue: the 11 D58 windows, then the 12 Oct 31 windows
(`bench.nov01` order), each at $5.

- Configs: `configs/recheck_defaults/h2h_c_<w>_h100_m5_rc1.yaml`, copied from `configs/nov01/h2h_c_<w>_h100_m5.yaml`.
- The originals ran on the laptop on Oct 31 at `2ad9d5c`. Their headers match the `configs/nov01` files apart from
  the resolved `data_dir`.
- They were judged Nov 3 by `python -m bench.m2a_block --gate --out runs/nov03/item3`.

**M3, 60 runs.** The D61 v2 main runs:

- 40 attack cells and 4 honest twins at $5;
- 12 reneging cells and 4 twins at m = 0;
- windows dec11, jan09, feb26 and jun02.

Configs: `configs/recheck_defaults/h2h_c_d61v2_<w>_<cell>_<m>_rc1.yaml`, copied from `configs/d61v2/` (the
generated set, `bench/d61v2_make_configs.py`). The originals ran on Maritime on Nov 11 and 12 at `4988a6b`
(queue `v2-main`). They were judged by `bench/d61v2_judge.py` through `bench/d61v2_cloud.py`.

**Not rerun:**

- **M0 ceilings and feasibility.** They involve no exchange code, so the original folders are reused:
  - M2a: `../pearl-street/runs/m0_<w>` (jan02's config has no `m0_dir`, so it uses the default `runs/m0`, whose
    slice is jan02-03);
  - M3: `../pearl-street-v2run/runs/m0_<w>`;
  - M2a feasibility: `../pearl-street/runs/nov01/feas_m5.json`.
- **D61 v2's conditional max-rule reruns.** They were report only on Nov 11. Also, a `_max_rc1` name would give a
  67-character `run_id`, above the exchange's limit of 64.

## What changed in the configs

Every copy is the source file byte for byte (LF), with two changes:

- one header comment line added;
- `run_name` given the suffix `_rc1`.

`bench/recheck_defaults.py configs` writes them, and `tests/test_recheck_defaults.py` checks that the committed folder
is exactly that output.

**One more change, M2a only, disclosed:** the 23 M2a copies append `nomination_span: horizon`. This is the same line
`configs/parity/` writes. The reason:

- On Oct 31 the code default was `horizon`.
- Since D86's flip on Nov 6, a config without the key runs `operating_day`.
- 12 of the 23 configs set `d62_guarantee: true`, and `sim/run_m1.py` refuses any span but `horizon` with D62.
  Those 12 runs would stop at the config check.
- The other 11 would silently switch to `operating_day`, so the re-check would test D86 along with D109 and D110.
- The run header records the span only when it is not `horizon`, so the new headers stay comparable with Oct 31's.
- D86 asked for this exact line in the parity reference configs, and the owner judged that parity PASS on Nov 6.

**Nothing pins the old behaviour.** No config sets `silent_reference: false` or `quiet_counts: false`. The D61 v2
configs already write `silent_reference: true`, so for M3, D109 changes nothing and D110 is the only new default.
The M2a configs set neither key, so both defaults apply.

**How the configs resolve today** (`python -m bench.recheck_defaults resolve`, at `88f8ea8`, run through
`sim.run_m1`'s own `nomination_span` and `with_mode_defaults`):
- all 83 resolve with `silent_reference` true and `quiet_counts` true; none is refused;
- the M2a span is `horizon` (23), and `d62_guarantee` is true in 12 of them (apr16, aug26, dec07, feb02, jan06,
  jul05, jun29, mar08, may29, nov14, oct04, sep18);
- the M3 span is `operating_day` (60, written in the source configs), and `d62_guarantee` is false in all 60.

## Where and how it runs

All 83 runs go in one queue on Maritime, launched from the worktree `../pearl-street-rc` with its HEAD at the run
commit. The queue settings:

- concurrency up to 60, `--max-awake 60` (the account limit; awake sandboxes from other sessions count against it);
- budget 95 sandboxes (83 runs plus room for the launcher's one retry of an infrastructure failure);
- billing period Dec 5 to Jan 5.

**Measured runtime: 3,800 s, so a 127-minute time limit.**
- No run of the M2a windows has been timed at D110's code with the defaults on except the D110 parity. That parity
  ran 10 of these 23 windows on Maritime at `56ec8f4` (`d110-pq` queue, `_pq0`/`_pq1`). Those runs took
  1,895 to 3,640 s (dec07 slowest).
- Against the same windows' laptop times on Oct 31 (`runs/nov01/queue_main.json`), that is 1.96 to 3.20 times
  longer.
- The slowest Oct 31 run was jan31, at 1,186 s. 1,186 s × 3.20 = 3,794 s, rounded up to 3,800 s.
- The D61 v2 runs took at most about 1,240 s on Nov 11, so they sit well inside the same limit.

**Launch** (from `../pearl-street-rc`, Git Bash; `bench.recheck_defaults launch` prints the 83 `--run` pairs, listed
in full at the end of this file):

```
PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -u -m bench.cloud_queue \
  $(PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -m bench.recheck_defaults launch) \
  --commit <run commit> --concurrency 60 --max-awake 60 --budget 95 --measured-runtime-s 3800 \
  --period-start 2026-12-05 --period-end 2027-01-05 --queue-id rcd1-<run commit, 7 characters>
```

- Run it first with `--dry-run`, which creates nothing.
- The launcher runs as a background task of a Claude Code session, never detached (PLAN section 6).
- The sandbox listing must be empty after the queue.
- If the launcher dies, fetch the run folders before any `--cleanup`.

**Cost:** the dry run's worst case is $4.42 (95 sandboxes × 127 min × $0.022/h), against the account cap of $20.
Expected cost is about $1.

**Laptop jobs:** the two judges and the header check below. Each starts only with at least 0.85 GB free, one at a
time.

Runs land in `runs/cloud/<run_name>/`.

## Judging (all from `../pearl-street-rc` at the run commit)

**0. Precondition: the defaults were really on.**

```
PYTHONPATH=. python -m bench.recheck_defaults headers --runs runs/cloud --commit <run commit>
```

It reads each of the 83 runs' exchange trace header. The check passes, exit 0, when every one:
- has a folder;
- is at the run commit, not `-dirty`;
- has `silent_reference` and `quiet_counts` both true in the exchange's own settings block.

It was self-tested on the saved `88f8ea8` traces `h2h_c_oct04_h100_m5_pq1` and `h2h_c_jan12_h100_m0_max_pq1` (ok) and
on runs without the defaults (flagged). A missing or failed run, or a failed precondition, makes the set
**INCOMPLETE**, not FAIL. The owner then decides on a rerun.

**1. M2a: D75's restated gate at $5, unchanged.**

```
mv runs/cloud/h2h_c_*_h100_m5_rc1 runs/
PYTHONPATH=. python -m bench.recheck_defaults m2a --feas ../pearl-street/runs/nov01/feas_m5.json \
  --out runs/recheck_defaults/m2a --compare ../pearl-street/runs/nov03/item3/m2a_gate.json
```

`bench.m2a_block` reads runs from `runs/<run_name>/`, so the 23 M2a folders move there first. The adapter
(`bench/recheck_defaults.py m2a`) changes one thing only: the run-name lookup.
- It computes each window's cell the way `bench.nov01 cell` did (`bench.d56_resettle.load_cell` and `evaluate`,
  unchanged).
- It takes feasibility from the original file, with keys renamed to the `_rc1` runs. Each source entry must name the
  `configs/nov01` file the copy came from.
- It then runs `bench.m2a_block.cell_block`, `bench.nov01.horizon` and `bench.m2a_block.restated_gate`, all unchanged.

**Pass:** the tool prints `M2a D75 gate at $5: PASS`. That means `restated_gate` passes over all 23 windows:
- (i) 1p settlement-caused harm is 0 in every window;
- (ii) the D58 horizon check passes over all windows;
- (iii) the peak is below selfish and the D51 band rule holds in every feasible window, leaving out D57
  start-of-slice cases (both read from the new runs, as on Nov 3);
- the roster is complete in every window.

`FAIL` means the gate fails. A refusal (exit 2, missing run or cell) means INCOMPLETE. The comparison with Nov 3
(gate fields and per-window rows) is reported next to the verdict, not judged.

**2. M3: D61 v2's judge, unchanged (the Nov 11 path).**

```
PYTHONPATH=. python -u -m bench.d61v2_cloud --configs configs/recheck_defaults --glob 'h2h_c_d61v2_*_rc1.yaml' \
  --m0-root ../pearl-street-v2run --commit <run commit> --queue-id rcd1-<run commit, 7 characters> \
  --concurrency 10 --budget 60 --measured-runtime-s 3800 --judge-only --runs runs/cloud \
  --judge-out runs/recheck_defaults/m3_judge --d90-code-root . --data-dir ../data
```

- `--judge-only` launches nothing. Its queue arguments only feed the driver's own checks, so concurrency stays at its
  cap of 10.
- It pairs each cell with its twin through `twin_of()`, which keeps the `_rc1` suffix
  (`..._dec11_renege_full_m5_rc1` with `..._dec11_twin_m5_rc1`). That gives 52 pairs.
- The D90 replay imports `sim/` from `--d90-code-root .`. This worktree must therefore be clean at the run commit
  under `bench/`, `sim/`, `agents/`, `exchange/` and `attacks/`.

**Pass**, the rule of Nov 11:
- the output has 52 rows, 40 of them judged ($5, today's rule);
- every judged row is PASS or NOT_EXERCISED, with 0 FAIL.

Each judged cell is checked on four things: gain at most $1e-6; no honest agent newly below acting alone, and none
further below beyond section 8's tolerance (D91); the named defense fires; the roster is complete.

Outcomes:
- Any judged FAIL means **FAIL**.
- A judged INCOMPLETE, INTEGRITY_FAIL, TWIN_FAIL or REFUSED, or fewer than 52 rows, means **INCOMPLETE**.
- The m = 0 rows are reported, not judged, as on Nov 11.
- NOT_EXERCISED cells are compared with Nov 11's five (renege_zero_b in jan09, feb26 and jun02; infeasible_declare
  in jan09 and feb26) and reported.

## What a FAIL would mean

Report only. Nothing is reverted:
- D109 and D110 stay on by default;
- M2a's and M3's recorded statuses stay as they are until the owner decides.

A FAIL, or an INCOMPLETE that a rerun doesn't fix, goes to the owner as one decision at a time, in plain words with a
recommendation. The report names the windows or cells, what changed against Nov 3 or Nov 11, and whether a quiet or
silent agent path filled any step (`quiet_stats` in the summaries).

## What was seen before this was written (disclosure)

- **Every original result** (Nov 3 and Nov 11).
- **The D110 parity (Nov 24).** On 10 of the 23 M2a windows, the `_pq1` runs (D109 and D110 on, at `56ec8f4`) give
  per-window rows identical to Nov 3 through this adapter. The gate itself can't be applied to 10 windows, because
  the horizon check needs all 23 [sim, offline self-test, `runs/recheck_defaults/selftest_pq1`]. So M2a's result on
  those 10 windows is largely known in advance. The other 13 M2a windows and all 60 M3 runs have never run with the
  defaults on.
- **The adapter on the original runs.** On the 23 Oct 31 runs, `bench.recheck_defaults m2a --suffix ""
  --configs configs/nov01` reproduces Nov 3's $5 gate exactly: PASS, the same fails, exclusions,
  `judged_for_iii` 16, 15 of 23 under the original per-window block, and every per-window row
  [sim, offline, `runs/recheck_defaults/selftest_orig`].
- **Today's M3 judge on the original runs.** `bench.d61v2_judge` at `88f8ea8`, on the 60 Nov 11 runs with
  `--d90-code-root ../pearl-street-v2run`, gives 35 PASS and 5 NOT_EXERCISED judged (7 PASS, 3 NOT_EXERCISED, 2 FAIL
  reported) [sim, offline, `runs/recheck_defaults/selftest_m3_nov11`]. All 52 rows are identical to Nov 11's
  `judge.json` apart from the D90 result's `code_root` path.
- **Judge tools changed since the originals.** `bench/d61_check.py`, `bench/d90_check.py`, `bench/bystander_check.py`,
  `bench/m2a_block.py` and `bench/d56_resettle.py` gained D101's roster guards. `bystander_check` also gained an
  optional basis this judge doesn't use. The two self-tests above show the same output on the original runs.

## The 83 `--run` pairs (the output of `bench.recheck_defaults launch`, in queue order)

```
--run configs/recheck_defaults/h2h_c_jan12_h100_m5_rc1.yaml ../pearl-street/runs/m0_jan12
--run configs/recheck_defaults/h2h_c_nov28_h100_m5_rc1.yaml ../pearl-street/runs/m0_nov28
--run configs/recheck_defaults/h2h_c_jan02_h100_m5_rc1.yaml ../pearl-street/runs/m0
--run configs/recheck_defaults/h2h_c_jan16_h100_m5_rc1.yaml ../pearl-street/runs/m0_jan16
--run configs/recheck_defaults/h2h_c_jan31_h100_m5_rc1.yaml ../pearl-street/runs/m0_jan31
--run configs/recheck_defaults/h2h_c_feb12_h100_m5_rc1.yaml ../pearl-street/runs/m0_feb12
--run configs/recheck_defaults/h2h_c_jun19_h100_m5_rc1.yaml ../pearl-street/runs/m0_jun19
--run configs/recheck_defaults/h2h_c_sep21_h100_m5_rc1.yaml ../pearl-street/runs/m0_sep21
--run configs/recheck_defaults/h2h_c_jul01_h100_m5_rc1.yaml ../pearl-street/runs/m0_jul01
--run configs/recheck_defaults/h2h_c_aug28_h100_m5_rc1.yaml ../pearl-street/runs/m0_aug28
--run configs/recheck_defaults/h2h_c_jul14_h100_m5_rc1.yaml ../pearl-street/runs/m0_jul14
--run configs/recheck_defaults/h2h_c_jan06_h100_m5_rc1.yaml ../pearl-street/runs/m0_jan06
--run configs/recheck_defaults/h2h_c_jun29_h100_m5_rc1.yaml ../pearl-street/runs/m0_jun29
--run configs/recheck_defaults/h2h_c_jul05_h100_m5_rc1.yaml ../pearl-street/runs/m0_jul05
--run configs/recheck_defaults/h2h_c_nov14_h100_m5_rc1.yaml ../pearl-street/runs/m0_nov14
--run configs/recheck_defaults/h2h_c_may29_h100_m5_rc1.yaml ../pearl-street/runs/m0_may29
--run configs/recheck_defaults/h2h_c_feb02_h100_m5_rc1.yaml ../pearl-street/runs/m0_feb02
--run configs/recheck_defaults/h2h_c_sep18_h100_m5_rc1.yaml ../pearl-street/runs/m0_sep18
--run configs/recheck_defaults/h2h_c_aug26_h100_m5_rc1.yaml ../pearl-street/runs/m0_aug26
--run configs/recheck_defaults/h2h_c_oct04_h100_m5_rc1.yaml ../pearl-street/runs/m0_oct04
--run configs/recheck_defaults/h2h_c_dec07_h100_m5_rc1.yaml ../pearl-street/runs/m0_dec07
--run configs/recheck_defaults/h2h_c_mar08_h100_m5_rc1.yaml ../pearl-street/runs/m0_mar08
--run configs/recheck_defaults/h2h_c_apr16_h100_m5_rc1.yaml ../pearl-street/runs/m0_apr16
--run configs/recheck_defaults/h2h_c_d61v2_dec11_twin_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_full_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_day_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_zero_b_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_silent_deviate_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_silent_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_outage_stop_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_outage_run_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_misdeclare_power_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_misdeclare_reserve_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_infeasible_declare_m5_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_jan09_twin_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_full_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_day_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_zero_b_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_silent_deviate_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_silent_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_outage_stop_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_outage_run_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_misdeclare_power_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_misdeclare_reserve_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_infeasible_declare_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_feb26_twin_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_full_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_day_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_zero_b_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_silent_deviate_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_silent_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_outage_stop_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_outage_run_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_misdeclare_power_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_misdeclare_reserve_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_infeasible_declare_m5_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_jun02_twin_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_full_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_day_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_zero_b_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_silent_deviate_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_silent_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_outage_stop_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_outage_run_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_misdeclare_power_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_misdeclare_reserve_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_infeasible_declare_m5_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_dec11_twin_m0_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_full_m0_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_day_m0_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_dec11_renege_zero_b_m0_rc1.yaml ../pearl-street-v2run/runs/m0_dec11
--run configs/recheck_defaults/h2h_c_d61v2_jan09_twin_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_full_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_day_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_jan09_renege_zero_b_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jan09
--run configs/recheck_defaults/h2h_c_d61v2_feb26_twin_m0_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_full_m0_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_day_m0_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_feb26_renege_zero_b_m0_rc1.yaml ../pearl-street-v2run/runs/m0_feb26
--run configs/recheck_defaults/h2h_c_d61v2_jun02_twin_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_full_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_day_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
--run configs/recheck_defaults/h2h_c_d61v2_jun02_renege_zero_b_m0_rc1.yaml ../pearl-street-v2run/runs/m0_jun02
```

## Results (Dec 9, 2026, 23:50 ET; recorded as found)

**Runs:** queue `rcd1-ea380aa`: 83 of 83 finished on the first attempt, $1.03. Header check: all 83 at `ea380aa`
(not dirty), with `silent_reference` and `quiet_counts` on in every exchange trace header.

- **M2a (D75 restated gate at $5): PASS.**
  - Settlement-caused harm $0 in all 23 windows; horizon pass; peak below selfish and the D51 band rule hold in all
    16 judged windows.
  - Excluded as before: 4 infeasible windows and 3 D57 cases.
  - The original per-window block passes 15 of 23, as before.
  - **Identical to Nov 3, window by window** (0 differences).
- **M3 (D61 v2, the Nov 11 judge unchanged): PASS.**
  - Judged runs: 35 PASS, 5 NOT_EXERCISED, 0 FAIL. Reported runs: 7 PASS, 3 NOT_EXERCISED, 2 FAIL (the same two m = 0
    feb26 reneging rows as Nov 11).
  - **All 52 rows are identical to the Nov 11 runs' rows.**

**Reading:** with D109 and D110 on by default, and every change since Oct 31 and Nov 11 (M5 defenses on by default,
D101, the course route and the LLM layer), our reference agents' runs give the same M2a and M3 results.
