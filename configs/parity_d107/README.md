# D107 parity (trim an over-power nomination: `nomination_power_check: trim`)

Declared Dec 9, before any of these runs. Report only; not a pre-registration. Build plan: `docs/plans/d107_trim_plan.md`.

Branch `d107-trim`, built on `88f8ea8` (the D110 merge candidate: D109 and D110 on by default).

## 1. Flag off against the base (`same`)

The 15 configs `configs/parity_d110/*_pq1.yaml`, unchanged bytes (today's default configuration at `88f8ea8`: 11 arm C
windows, 3 arm A, arm B jan12 with `referee: collect`), run at the d107 commit. Reference: the same 15 configs at
`88f8ea8` from the D110 merge retest, in `../pearl-street-d110/runs/cloud/<name>/` (read only; copied, never moved).

Judge: `python -m bench.d110_parity same runs/cloud ../pearl-street-d110/runs/cloud <name>=<name>:<name> [...]`
(arm B's folder is `h2h_b_jan12_h100_pq1_rc`). Pass: every trace identical (header and run_id set aside) and the quiet
logs equal, in all 15. Nothing else is set aside. The base runs are used only if the D110 merge retest's own result
(its `same` verdict 15 of 15, quiet_check PASS on all 15 and full pytest 0 failed at `88f8ea8`) is recorded in
`configs/parity_d110/README.md`; otherwise the 15 configs run at `88f8ea8` too, into `runs/cloud/_d107_base/`, and are
judged the same way.

## 2. Flag on (trim) against flag off, same commit

The 15 configs in this folder: every `_pq1` config of part 1, byte-for-byte, with `_pq1` in `run_name` replaced by
`_ptrim` and one line appended, `nomination_power_check: trim` (arm B: `h2h_b_jan12_h100_ptrim_rc`). Arm A and B
have never run with a power bound (the Q-N10 refusal parity was arm C only); the same pass rule applies to them, and
a trim in an honest arm A or B run is a FAIL, not a finding.

Reference: the flag-off run of part 1 (same commit). Judge:
`python -m bench.d107_parity runs/cloud runs/cloud <name>=<name>_ptrim:<name>_pq1 [...]` (arm B:
`h2h_b_jan12_h100=h2h_b_jan12_h100_ptrim_rc:h2h_b_jan12_h100_pq1_rc`).

**Declared before the runs:**
- **Expected trace differences:** the `idle_reference` lines the flag adds (one per active agent per call, ids
  `metering:idle1..n` in order). They are set aside; every other line of every trace must be identical.
- **Expected header difference:** `nomination_power_check: trim` (new key).
- **Pass:** traces identical as above; exactly one idle reference per call and registered asset (contiguous ids); no
  `nomination_trimmed` line and no `over_power_nomination` reject (in all 880 reference registrations each agent
  registers `max_kw` at its demonstrated power, D102, and the reference agent never nominates relief above its
  power); the D110 quiet logs equal by path, rung and agent (the idle reference is D110's rung 2 on the paths that
  carry a call; arm B's fills are all on the zone-room path, which has no call, so they can't move); every roster
  agent of the header covered, an excluded agent only if reported as excluded (D101).
- **What a FAIL would mean:** with the flag off, the build changed a run it should not touch; with the flag on, the
  check trimmed an honest nomination or changed something beyond the idle lines. Either blocks a default-on proposal.

**Judge self-test (Dec 9, saved real traces, before any D107 run):** the Q-N10 refusal run
`../pearl-street-m5/runs/cloud/_qn10_parity/h2h_c_apr16_h100_m5` (flag on, 560 idle lines = 80 agents x 7 calls)
against main `../pearl-street-cloud/runs/cloud/_par_main/h2h_c_apr16_h100_m5`: PASS (both traces identical, 560 of
560 idle lines, roster 80 covered). The same run with one nomination changed by 0.001 kW: FAIL (first difference at
line 324). With one idle line removed: FAIL (559 of 560; PVB_50 not covered). Those runs predate D110, so neither has
a quiet log, which the judge accepts; it fails if only one run has one.

## 3. Full pytest on Maritime

`runs/d107/pt_d107.yaml` (module `bench.cloud_pytest`), its own queue. Pass: 0 failed.

If 1 to 3 pass, a decision-log entry proposing trim on by default is drafted in `runs/d107/plan_updates.md`; the
owner decides.
