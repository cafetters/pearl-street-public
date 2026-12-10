# Reference notice parity (`reference_notice: true`)

Declared Dec 10, before any branch run. Report only; not a pre-registration. Build plan:
`docs/plans/reference_notice_plan.md`. Branch `reference-notice`, built on `origin/main` `2b3d4d7`.

The 22 configs here are the 11 `configs/parity/*.yaml` (today's default configuration: D109, D110 and D107 trim on by
default; eight set `d62_guarantee: true`, which pins `silent_reference` off, so their notices cover binding calls only)
with one header comment line added and:

- `_rn0`: `run_name` suffixed `_rn0`, nothing else (flag off);
- `_rn1`: `run_name` suffixed `_rn1` and `reference_notice: true` appended (flag on).

The renames keep each run in its own `runs/cloud/<run_name>/` folder.

## Runs

1. **Main**: the 11 `configs/parity/*.yaml` unchanged, at `2b3d4d7` (queue `rn-main`, into `runs/cloud/<name>/`).
2. **Branch, flag off**: the 11 `_rn0` at the branch commit.
3. **Branch, flag on**: the 11 `_rn1` at the branch commit.

## Judges and pass rules

- **Flag off** (`python -m bench.reference_notice_check parity runs/cloud runs/cloud <name>=<name>_rn0:<name> ...`):
  every trace (exchange and selfish) identical line for line with `run_id` set aside and no id normalization (no
  notice line may appear); headers (trace line 1 and the summary's) equal leaving out only `run_id`, `git_commit`,
  `run_at_utc`, `run_name` and `reference_notice`; `summary.json` otherwise equal leaving out wall-time fields. Pass in
  11 of 11. (Main runs are in this worktree's `runs/cloud/<name>/`, launched from here at `2b3d4d7`; the main
  checkout's older `runs/cloud/h2h_c_jan06_h100_m5` is not used.)
- **Flag on against main** (`... parity runs/cloud runs/cloud <name>=<name>_rn1:<name> ... --notices`): the same,
  after dropping the new run's `reference_notice` lines; and `notices` PASS: for every accepted reference exactly one
  notice to the asset's holder only, same numbers, `imbalance_base` = binding and D78 on, ids `ex:rn1..n`,
  after the reference, before the call's first price round and
  before its deadline; every roster agent of the summary header covered for every call that carries references
  (D101: an excluded agent only if reported excluded). Pass in 11 of 11. Money (`peak_settle`), imbalance, peak prices
  and binding aggregates are then identical by construction (they are trace lines).
- **Expected differences, declared:** header `reference_notice: true` (flag on) and `run_name` (both); `run_id` on every
  line; in the summary, `messages_per_day` gains `reference_notice` and `messages_total` grows by the notice count.
  Anything else is a FAIL.
- **What a FAIL would mean:** flag off, the build changed a run it should not touch; flag on, a reference agent changed
  behaviour on seeing its reference, or a notice was missing, late, wrong or sent to the wrong agent. Either blocks a
  default-on proposal.

## Judge self-test

On the first real flag-on trace, before the verdicts: `notices` PASS; the same trace with one notice line removed, one
notice's `net_kw` changed by 0.001, or one notice readdressed to another agent: FAIL each. Results in the plan doc.
