# Where Pearl Street stands

*As of Dec 9, 2026. Every number below is copied from the file named in its source column (list at the end). No
simulation was run for this page. All dollar and agent figures come from Engie's semi-synthetic dataset.*

## What Pearl Street is

Pearl Street is a simulated flexibility exchange. Software agents that run grid assets, such as batteries and data
centers, sell peak relief to a grid operator through it, and every promise is checked against the meter. The exchange
is the product. Our battery agents are reference agents: one way to take part, not the only one. Every result is
measured against a perfect-foresight ceiling on the same days and the same grid. The design that passed is "arm C":
the exchange publishes a peak price over a few rounds and agents re-plan against it (price mode). Each agent is paid
against a selfish battery schedule the exchange computes itself ("1p" settlement). Our agents keep a $5/MWh margin
before they respond to that price, to cover forecast error. The guiding rule is that no one is net harmed: no honest
participant ends below what it would earn acting alone (within the larger of 1% or $10), and no bystander's bill rises.

## Milestones

| Milestone | What it set out to show | Pass test | Status | Headline result | Source |
|---|---|---|---|---|---|
| M0: data and ceiling | Load Engie's data and compute the best possible result | 2-day ceiling and its price saved; adapter tests pass | Passed, Oct 21 (inferred; no status block in the plan) [a] | Peak, Jan 2-3: 2,436.8 MW at the ceiling vs 2,626.1 MW for selfish agents. Jan 12-13 (run Oct 26): 2,314.1 vs 2,500.3 MW | 1 |
| M0b: stressed grid | Whether local agents can relieve Engie's two congested transformers | Engie's results reproduced; sweeps saved | Passed, Oct 21 | No tested load growth works: needed relief is 0.83 to 6.2 times local capacity, against a 0.70 limit. Headline results use the system peak instead | 1 |
| M1: first loop | One end-to-end run with 80 battery agents | 2-day run; trace replays; peak below selfish | Not stated (ran Oct 21; no verdict in the plan) [a] | None recorded; the run led to M1.1 | 1 |
| M1.1: operator sees the herd | Agents share planned schedules so the operator sees the herd | Peak below selfish at 100 and 150 MW headroom | Partly: closed with findings, Oct 21 | Forecast error on the herd 0.0 MW; honest imbalance $27.6k to $0. Passes at 150 MW, fails at 100, 200 and 250 MW. Net harm about $35.4k vs acting alone | 1 |
| M1b: run viewer | One offline HTML page per run | Viewer opens offline and matches the run summary | Passed; merged Oct 21 [b] | All four viewers match their summaries exactly | 1, 2 |
| M1c: explainer page | A page that walks through one event | Opens offline; numbers match a sample run | Not run [c] | None | 1 |
| M2a: no net harm on the system peak | The price-mode exchange cuts the peak without harming anyone | No one net harmed; peak below selfish | Passed Nov 3, for our reference agents, under a gate restated after the results were seen (disclosed) [d] | At $5, 23 windows at 100 MW: settlement-caused harm $0 in all 23; peak below selfish in all 16 judged windows. The original per-window harm check passes 15 of 23. With no margin it fails; $10 passes | 1, 3 |
| M2b: data-center workload deferral | Data centers postpone work through the exchange | Daily energy unchanged; ceilings side by side | Cut, Nov 20 | Revised round 2 failed: harm check in 11 of 19 windows; peak check (no more than 6 MW above the target or the deferral-off run) in 4. Finding: acting alone, deferral raises the peak 129 to 154 MW in 9 of 19 windows. Code kept as a demo-only setting (Nov 23) | 1, 4 |
| M2c: grid congestion | Zone prices relieve overloaded lines and transformers | Zero violations; network ceiling solves; earlier results hold | Not passed, Nov 18 (built and merged) | Engie's grid: 0 violations in 23 of 23 runs. Synthetic test grid: transformer cut from 101.85% to 96.04% loading, still above 90% on 38 steps; the zone price does not settle within 20 rounds | 1, 5 |
| M3: attacks | Scripted cheating agents gain nothing | Attacker gain at or below $0; no one net harmed | Passed, Nov 11 | 40 judged cases at $5: 35 pass, 5 attack never triggered, 0 fail. Highest attacker gain $0.00 | 1, 6 |
| M4: LLM layer | An LLM picks strategy inside code-set limits | Ablation and shared-price tables exist; LLM calls and cost logged | Partly: built Nov 12, real-key runs Nov 24; pass not claimed [e] | 10-day single-LLM-agent test passed: no other agent pushed below acting alone; $0.053 of LLM calls. Shared-price runs with lying agents: peak moved at most 0.14 MW | 1 |
| M5: firmness and reach | Firm when called; outside agents can join | Firm-when-called rate with and without attackers | Partly; pass test not run [f] | Hardened interface for outside agents merged Nov 19. Proven capacity built (off); its 162-point sweep cost about $0.65 and no setting was chosen. Price swap to another market cut | 1, 7 |
| M6: scale and polish | Final results and a rehearsed demo | Results table final; demo rehearsed twice under 3 minutes | Not passed (no status in the plan); this page is its results-table item | None yet | 1 |

**Notes**
- [a] The plan has no status block for M0 or M1. Only its change log records that they ran (Oct 21). M0's "passed"
  rests on that line and on its ceilings being used later; M1's pass test has no recorded verdict.
- [b] `docs/plans/m1b_report.md` says "not merged". The plan says it was merged at `a6a44a8` after the owner
  confirmed. The plan is used here.
- [c] The plan gives M1c no status, and no explainer file is in the repo.
- [d] The restated gate is decision D75 (Nov 3). It checks four things: settlement-caused harm is $0 in every window;
  each agent's result summed over all 23 windows stays within tolerance of acting alone; the peak is below selfish in feasible
  windows; and the roster is complete.
- [e] The owner ruled that M4's pass is claimed only on real-key runs. The plan's last status still reads "built,
  not passed". The Nov 24 results are listed under M4 but no pass is stated.
- [f] The plan says M5's pass test is not run. The proven-capacity sweep reports firm-when-called at 1.000 in all
  162 runs, but that sweep is not M5's with-and-without-attackers test.

## Open items and status (as of Dec 11, 2026, 00:05 ET)

From `docs/PLAN.md` (the decision log, section 7, section 11 and the change log). Demo day (Dec 3) is done; the
project is post-demo.

1. **A pricing hole found by the white-box red team (Q-N20, new).** A binding call settles at the last price
   broadcast in the rounds, which comes from what agents said in the rounds; the binding nomination is a separate
   answer sent afterwards. An agent can claim a huge import in the rounds and then nominate honestly, paying no
   imbalance. Against honest twins: one agent raised the operator's peak payout from $11,049 to $148,408 in a 2-day
   January window (attacker +$5,121); a flat version added 98 MW to the system peak. Fix candidates are being tested
   on a branch, behind flags.
2. **Quiet agents always count (D109, D110), trim (D107), reference notice (D115), statements (D114), ownership cap
   (D116).** All on main and on by default (D114 needs a schedule set). Full test suite 1,615 passed, 0 failed at the
   ownership-cap merge.
3. **Once-a-day settings agent (branch `daily-settings` and `ds-p4`, not merged).** Prompt p4 removed sitting out
   (0 of 60 agent-days) and models returned to normal once the earnings total turned positive; judge 9 of 9 gates.
   A sign-wording flaw in the statement line misled Haiku (cost $153.61); p5 (net amount only) is running.
4. **Forecast error (branch `forecast-fix`, not merged).** Charging misses at the real-time price (never below $0)
   instead of a flat $500/MWh cuts sites worse off than acting alone from 787 to 521 of 840, with peak relief
   unchanged (54.5 MW). A battery that follows the meter cuts it to 370 but costs about 8 MW of peak relief. The one
   lie tested never paid. Follow-up (a battery that keeps a reserve for the peak; smarter cheaters) is running.
5. **Phantom capacity (Q-N13).** The ownership cap bounds it but is not a fix; the energy-feasibility check and
   company-wide demotion from the fix plan are being built and tested, flags off.
6. **Scale (Q-N18).** At 400 and 800 agents the gap share holds (96%) but price rounds don't converge; a study of
   the cause and up to three fixes is running.
7. **Zone prices on the grid (D99).** Still Leaning, post-demo. Option (b) is merged behind a flag, off. Owner
   decision pending on dropping (b) or pursuing the combined fix.
8. **Proven capacity (D106).** Merged; the owner chose to limit only untrusted capacity (existing batteries count as
   trusted).
9. **LLM harness.** A turn cap at reference-notice pauses (Q-N17) is built for the next live LLM round.
10. **M5's pass test.** Recorded as reported, with the perfect-forecast caveat (item 4 addresses it).
11. **Day-ahead vs. real-time price gap (D58).** Still Leaning. The $5 margin is the interim answer.

## Sources

1. `docs/PLAN.md`: section 7 milestone blocks, the decision log (section 4), section 11 open items, and the change
   log (Oct 21 to Dec 9).
2. `docs/plans/m1b_report.md`
3. `docs/overnight/2026-11-03.md` (item 3, the restated gate table)
4. `docs/overnight/2026-11-20-m2b-round2.md`
5. `docs/overnight/2026-11-18-m2c.md`
6. `docs/overnight/2026-11-11.md`
7. `docs/plans/proven_capacity_experiment_report.md`
