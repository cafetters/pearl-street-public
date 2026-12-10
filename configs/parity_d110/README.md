# D110 parity (D109 default and the quiet_counts flag)

Declared Nov 24, before any of these runs. Report only; not a pre-registration.

15 windows, each run three ways. Configs are byte-for-byte copies of their base with `run_name` changed (suffix) and,
for `_pq1`, one line appended:

| Base | Windows |
|---|---|
| `configs/parity/*.yaml` (arm C, price mode, rule 1p) | apr16, dec07, feb02, jan06, jan12 (m0_max), jan16, jul05, jun29, mar08, nov28, oct04 |
| `configs/h2h/h2h_a_*_h100.yaml` (arm A, prep clearing) | jan12, jun19, aug28 |
| `configs/h2h/h2h_b_jan12_h100.yaml` (arm B, published zone room) | jan12 |

- `_pmain`: main `3248b16`.
- `_pq0`: branch `d110`, no `quiet_counts` key (D109: `silent_reference` on by default in price mode with rule 1p).
- `_pq1`: branch `d110`, `quiet_counts: true` appended.

Arm A and B have had no parity set before; this adds one. **Amended Nov 24, 11:58 ET, after the first launch and
before any arm A or B run did work:** the arm A and B bases predate D86 (Nov 6), and today's code refuses arm A with
any span but `horizon`, so all 12 arm A and B runs stopped at the config check. Their 12 configs now also append
`nomination_span: horizon` (the line D86 asked arm A configs to write). Nothing else changes; the judge and the
declared rules below are unchanged. **Amended again Nov 24, 12:10 ET:** arm B on main stopped at the award referee
(`referee: abort`; PVB_22, 291.7 kWh short under the D34 cap; D50's entry records that B never completed a run), so
its traces can't be compared. The arm B configs (and the arm B demonstrations) now set `referee: collect` (log every
undeliverable award and continue) with run names ending `_rc`; the abort runs are kept as run, not judged. Arm B (`publish_room`) is in because D50's zone room is the
call-less path most likely to meet a step with no nomination in a normal run.

**Judge:** `bench/d110_parity.py` (self-tested Nov 24 on the saved arm A trace `runs/h2h_a_jan12_h100`: 80 simulated
`site_net` lines set aside gives PASS; one nomination changed by 0.001 kW gives FAIL; the same with a nonzero quiet
log gives FILLED).

**Declared before the runs:**
1. **Flag off, `_pq0` against `_pmain`** (`flag-off`, bench.d78_parity's rule): every trace identical once the header,
   `run_id`, D79's non-binding `selfish_reference` lines (exact count: assets x non-binding priced calls) and the
   shifted `metering:<n>` ids are set aside. Arm A and B run no price rounds: D79 expects no lines there, so the traces
   must be identical. This repeats the Nov 21 D78 default-on parity (11 of 11) at the new code and adds 4 windows.
2. **Flag on, `_pq1` against `_pq0`** (`flag-on`): the `site_net` lines are set aside (one per active agent, ids
   `metering:site1..n`; every other metering id unchanged).
   - Quiet log empty (`quiet_stats.filled` 0): every trace identical. PASS.
   - Quiet log not empty: traces identical up to the first difference; the run is a finding (FILLED), reported with
     its fill counts by path and rung and its first difference. Not set aside, and not a failure by itself: it shows
     where an agent had no nomination in a normal run.
   - Anything else (a difference with an empty quiet log, wrong `site_net` ids, a missing trace): FAIL.
3. `bench/quiet_check.py` runs on every `_pq1` run: PASS required (every published aggregate rebuilt, quiet log
   matches the rebuild).

**What a FAIL would mean:** with the flag off, D110's code changed a run it should not touch; with the flag on and
nobody quiet, the flag changed something other than the sums it fills. Either blocks the default flip.

Run (from the `d110` worktree): `python -m bench.cloud_queue --run configs/parity_d110/<name>_<suf>.yaml
../pearl-street/runs/m0_<w> [...] --commit <commit> --budget <n> --measured-runtime-s 2400 --queue-id <id>`
(`_pmain` at `3248b16`, the others at the d110 commit), then move each run to `runs/cloud/_d110_<suf>/<name>/` and
judge with `python -m bench.d110_parity flag-off runs/cloud/_d110_pq0 runs/cloud/_d110_pmain <name>=<name>:<name>
[...]` and `flag-on runs/cloud/_d110_pq1 runs/cloud/_d110_pq0 ...`.

## Result (Nov 24, 12:55 ET)

Runs: main `3248b16`, branch `56ec8f4` (arm A and B relaunched with the amendments above; 9 runs fetched by
`runs/m5/rescue/rescue.py` after the owner's laptop closed, sandboxes kept awake, every cleanup confirmed).
Judged with `bench/d110_parity.py` (streaming version, same rules; self-test unchanged).

1. **Flag off vs main: 15 of 15 PASS.** 11 arm C identical apart from D79's lines (160 per window, exact count);
   3 arm A and arm B (referee collect) identical.
2. **Flag on vs off: 14 PASS, 1 FILLED, 0 FAIL.** The 11 arm C and 3 arm A windows: quiet log empty, traces
   identical apart from the 80 `site_net` lines. **Arm B jan12: FILLED (finding).** Its first `zone_room` (trace
   line 250) was null for 188 steps today: every agent's steps beyond its nominations. With the flag, the 15,040
   agent-steps (80 x 188) count at site load. Outcome: agents harmed 25 to 16, net harm $15,809 to $9,909, peak
   2,513.37 to 2,513.76 MW, need left uncovered 1,615,691 to 1,604,108 kWh.
3. **bench/quiet_check.py: PASS on all 15 flag-on runs** (and the 3 flag-on demonstrations).

## Merge retest (declared Dec 9, before any of these runs)

`d110` merges into main at a merge commit (M). Main moved 11 commits since `3248b16` (LLM work, test fixes); the trial
merge had no conflicts. Before the merge is pushed:

1. Full pytest on M (Maritime sandbox): 0 failed.
2. The 15 `_pq1` configs (unchanged bytes) run at M, into `runs/cloud/<name>/` (the Nov 24 `_pq1` runs, `56ec8f4`,
   moved first to `runs/cloud/_d110_pq1_nov24/`). Judge
   `python -m bench.d110_parity same runs/cloud runs/cloud/_d110_pq1_nov24 <name>=<name>:<name>`: every trace identical (header and run_id set aside, the usual normalization) and the quiet logs
   equal. Nothing else is set aside. At M, D109 and D110 are on by default, so `_pq1` (quiet_counts true) is today's
   default configuration.
3. `bench/quiet_check.py` PASS on all 15.

Self-test of `same` (Dec 9, saved traces): `h2h_a_jan12_h100_pq1` against itself PASS; against `_pq0` FAIL (first
difference at line 80, the `site_net` lines). Any FAIL in 1 to 3 blocks the merge push and is reported.

## Merge retest result (Dec 9, 22:35 ET)

1. Full pytest at `88f8ea8` (Maritime, `d110-mrg-pt2-88f8ea8`): 1,392 passed, 0 failed, 14 skipped. Attempt 1 in queue
   `d110-mrg-88f8ea8` was launched without `--module bench.cloud_pytest`, so it ran `sim.run_m1` on the pytest config and
   stopped (`KeyError: 'agents'`); no test ran. Relaunched correctly; disclosed.
2. `same`: 15 PASS, 0 FAIL of 15 (every trace identical to the Nov 24 `_pq1` runs, quiet logs equal).
3. quiet_check: PASS on all 15.

Merged into main by fast-forward to `88f8ea8` (owner's go, Dec 9).
