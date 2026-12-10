# D99 option (b): pre-registration of the Maritime runs (Dec 10; report only)

Plan: `docs/plans/d99_option_b_plan.md`. Branch `d99-option-b`. Written and pushed before the pilot; nothing below
changes after any run has been seen. Report only: there is no pass/fail gate for option (b), no D-number, and M2c's
status ("built, not passed") does not change. M2c item 2's synthetic half is reported per job as written.

## Commits

- **Run commit:** the commit that adds this file, on `d99-option-b` (main `4d51c24` merged in: a launcher-only change
  since the branch point `2b3d4d7`; exchange, agents and sim are the same as at `2b3d4d7`).
- **Parity commit:** `55afcb2` on `d99-option-b-parity` = main `4d51c24` + `bench/d99b_cloud.py` and
  `tests/test_d99b_cloud.py` only (the wrapper; no exchange, agent or sim change).
- d99-explore's `zone_step` code is cherry-picked onto the branch (`70f4a9f`, `332c212`, `d87b535`), off by default,
  so its combo runs at the same commit as option (b).

## Jobs (configs in `configs/d99b/`, module `bench.d99b_cloud`)

Synthetic grid only (`sim/synth_grid.py`), 2 days, designed prices ("midday"), arm C with 1p as in
`bench/m2c_synth.py`; launcher keys point at `runs/m0_jan12` for the checks only.

| Config | Jobs (case:variant) | Commit |
|---|---|---|
| `d99b_s_designed` (pilot) | designed: base, combo, combo_r40, b_price, b_centre, b_centre_r40 | run |
| `d99b_s_undersized` | undersized: the same six | run |
| `d99b_s_ac` | designed and undersized: base_ac, combo_r40_ac, b_centre_ac | run |
| `d99b_s_attacks` | designed: base, b_centre; attack_renege_full and attack_silent (B4) under base and b_centre | run |
| `d99b_s_parity` | designed: base; undersized: base | parity |

Variants (`bench/d99b_cloud.py` VARIANTS): `base` = D99 on main, 20 rounds; `combo` / `combo_r40` = d99-explore's
warm_day + shift x 0.5 + `price_rb_tau: 1.0`, 20 / 40 rounds; `b_price` = `zone_lp` with prices only; `b_centre` /
`b_centre_r40` = `zone_lp` with the LP schedule as prox centre, 20 / 40 rounds; `*_ac` = the same arm with zone rows
anchored on pandapower's AC loading of the battery-idle baseline (sensitivities DC).

**Disclosures fixed now:**
- The AC anchoring was chosen because d99-explore found AC about 90.5% with DC rows at their limit; it is declared
  here before any option (b) run and is not tuned (no margin on the limit).
- `combo_r40` was a post-hoc row in d99-explore; here it is pre-declared.
- The per-step price reference is bench.m0's LP in value mode without a peak cap (the agents' own bench constants:
  one-way efficiency 0.97 x sqrt(0.9), wear 10 $/MWh, perfect foresight over both days), with the job's rows. Whether
  its largest tA dual reproduces M2c's 30.7 $/MWh is reported, not assumed.
- Option (b)'s LP uses stand-ins (one-way 0.95, the run's wear), so its prices are the model's; the gap to the LP
  reference above is part of what is reported.

## Queues (launcher on the laptop; never detached; `--period-start 2026-12-05 --period-end 2027-01-05`)

1. Pilot (new run type): `--run configs/d99b/d99b_s_designed.yaml ../pearl-street/runs/m0_jan12 --module
   bench.d99b_cloud --pilot --budget 1 --concurrency 1 --commit <run commit> --queue-id d99b-pilot`.
2. Batch: undersized, ac, attacks at the run commit, `--measured-runtime-s` = the pilot's runtime from its metrics,
   `--budget 3 --concurrency 3 --queue-id d99b-batch`.
3. Synthetic parity: `d99b_s_parity` at `55afcb2`, the same measured runtime, `--budget 1 --queue-id d99b-par`.
4. Real-grid parity: `configs/parity_d110/h2h_c_jan12_h100_m0_max_pq1.yaml`, `h2h_c_feb02_h100_m5_pq1.yaml` and
   `h2h_c_apr16_h100_m5_pq1.yaml` (unchanged bytes; arm C, today's defaults), module `sim.run_m1`,
   `--measured-runtime-s 2400` (arm C parity precedent), `--budget 3 --concurrency 3`: first at main `4d51c24`
   (`--queue-id d99b-rmain`; outputs then moved to `runs/cloud/_par_main/`), then at the run commit
   (`--queue-id d99b-rbr`).

Budget: 8 sandboxes, worst case under $2 by the launcher's rule; expected a few cents.

## Judges and what they mean

- **Synthetic parity (flag off identical to main):** `python -m bench.d110_parity same runs/cloud runs/cloud
  alone=d99b_s_designed/alone:d99b_s_parity/alone designed_base=d99b_s_designed/designed_base:d99b_s_parity/designed_base
  undersized_base=d99b_s_undersized/undersized_base:d99b_s_parity/undersized_base`. PASS = every exchange trace
  identical (header and run_id set aside). FAIL means the branch changes D99's runs with every new flag absent.
- **Real-grid parity:** `python -m bench.d110_parity same runs/cloud runs/cloud/_par_main <name>=<name>:<name>` for the
  three configs. PASS = identical traces and quiet logs. FAIL means the branch changes a default run.
- Both judges exist and have passed on real saved traces before (D110 merge retest, Dec 9). No new check enters this
  pre-registration; every other number below is a report measure.

**Reported per job, as found:** AC max % and AC steps above 90% per element (M2c item 2's synthetic half as written,
`item2_synthetic_zero_violations`); DC steps over the exchange's limit (and over 100 kW, MWh over); rounds per gate,
converged or round limit; settled lambda per step against the LP reference per step (steps priced, mean and max
absolute difference, max per day); agents below acting alone (unrounded) and net harm; lambda never above the cap;
B4's gain against its honest twin (attacks); LP seconds per round and wall time.

**What would be read from them (no verdict):** option (b) "converges" if its gates reach the 1 kW zone tolerance or
its lambda stops moving between rounds; it "relieves" if DC steps over its limit go to zero; it "matches the LP" if
its per-step lambda sits close to the LP reference; M2c item 2 is met only where AC steps above 90% are zero.

## Addendum (post-hoc, Dec 10, 10:45 ET): declared after the pilot was seen, before these ran

**What the pilot showed** (`d99b_s_designed`, run commit `576003f`): `base`, `combo` and `combo_r40` reproduce the
Dec 9 numbers exactly (96.04%, 91.66%, 90.59% AC on tA; so D107, D109 and D110 did not move them), and the LP
reference's largest tA dual is 30.70 $/MWh (M2c's 30.7 reproduced). `b_price` and `b_centre` relieve nothing (tA
101.85%, l14 34 steps over); their tA lambda sits at 25.55 $/MWh every round; no member moves at the worst step;
`b_centre` leaves B1 $13.25 below acting alone. Reading (to be tested here): 25.55 vs 30.70 is the efficiency
stand-in (0.95 one-way against the batteries' 0.97 x sqrt(0.9) = 0.920), so the model's price is below the agents'
cost and they do not respond; and arm C's rho has fallen to about 1.6e-7 by gate 8, so the prox centre barely pulls.

**Post-hoc variants** (config `configs/d99b/d99b_s_posthoc.yaml`, module unchanged apart from the added rows):
`b_price_eta` and `b_centre_eta` (the LP with the agents' own efficiency, a model that matches them; not something
the exchange could know without a report), `b_centre_eta_rb` (plus `price_rb_tau: 1.0`, rho held at rho0 as in
combo), `b_centre_eta_rb_ac` (designed, AC-anchored rows). Designed and undersized. Queue `d99b-posthoc` at the commit
that adds this addendum, `--measured-runtime-s 135 --budget 1`. Reported as post-hoc rows, never as the
pre-registered arms.

## Addendum 2 (owner decisions, Dec 10 afternoon): declared before any of these ran

Plan: `docs/plans/d99b_offer_report_plan.md` (reviewed by a Plan agent, findings applied). Run commit: the commit that
adds this addendum. Configs in `configs/d99b/`; queue `d99b-add2`, three shards, `--measured-runtime-s 450
--budget 3`; then full pytest at the same commit (`bench.cloud_pytest`) and one real-grid parity run
(`h2h_c_jan12_h100_m0_max_pq1`, judged `same` against main's rerun in `runs/cloud/_par_main/`).

| Config | Jobs | What is read from it |
|---|---|---|
| `d99b_s_rep` | designed: base (flag-off parity with `d99b_s_parity`), b_centre_eta_rb, b_rep, b_rep_rb, b_rep_rb_ac, b_rep_noatt_rb, b_mis_eta, b_mis_eta_noatt; renege_full and silent by B4 under b_rep_rb | wiring check: b_rep_rb's prices equal b_centre_eta_rb's; true reports relieve as the matched model did; B1's 0.80 claim is refused with attestation and voided once the meter sees it without; thin-zone robustness |
| `d99b_s_thin` | thin (bus 4 peak 1.4x): b_rep_rb (honest twin), b_mis_cost25, b_mis_cost50, b_mis_cost200 (refused: above the 50 bound), base, combo_r40 | whether l14 binds below its cap with B4 pivotal (LP reference); B4's gain from a cost misreport against the honest twin, per agent |
| `d99b_s_new` | stress and grid2 (peak +15% on buses 1-3, 16:00-20:00): base_ac, combo_r40, combo_r40_ac, b_rep_rb_ac | whether combo + AC-anchored rows meets M2c item 2 as written on ground it has not seen |

Judges: `bench.d110_parity same` for the two parity checks (PASS = identical traces). Everything else is reported
as found; no gate.
