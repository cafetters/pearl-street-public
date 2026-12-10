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

## Open items and status (as of Dec 10, 2026, 10:15 ET)

From `docs/PLAN.md` (the decision log, section 7, section 11 and the Dec 10 change-log entries). Demo day (Dec 3)
is done; the project is post-demo.

1. **Quiet agents always count (decisions D109 and D110).** Merged into main on Dec 9 and on by default. An agent
   that sends nothing is counted at its reference schedule, so it can't stop a price from forming. Retest: 1,392
   tests passed, 0 failed, and 15 of 15 runs matched Nov 24's. The owner kept D78 on Dec 10; each agent is to see its
   reference before each deadline (being built), and an appeal process for technical failures is an open question.
2. **Trim over-sized nominations to the asset's power (decision D107).** On by default since Dec 10 (`d19b670`;
   full test suite 1,457 passed, 0 failed). SKILL.md now tells outside agents the difference between a trim (a
   warning: they asked for more than the battery can do) and proven capacity (keep nominating the true plan).
3. **LLM agents.** The free-hand honest agent's fourth run (Dec 10, interface 0.4 with a format check before
   sending and a `fill` option, merged) lost $32 against its code twin (third run: $2,180), with every nomination
   accepted first time; it left its battery idle throughout. The once-a-day settings agent (branch `daily-settings`,
   not merged): with its own earnings record, every model (Haiku, Sonnet, Opus) leaves "normal" right after two losing rows
   (9 of 9 record runs, same day); without the record, Haiku sits out most days because of the sit-out line.
   A reworded prompt is next.
4. **Zone prices on the grid (decision D99).** Still Leaning, on the post-demo roadmap. Three fixes together nearly
   converge but still miss M2c's test; a direct per-round solve (option (b)) is being explored, report only.
5. **Proven capacity (decision D106).** Merged Dec 10, everything off by default (full test suite 1,456 passed, 0
   failed). The zone limit on unproven capacity cuts fake identities' undelivered energy by 88% but makes the in-call
   peak about 106 MW worse when 200 MW of honest newcomers arrive. The owner chose to count skipped charging like
   discharging (up to trusted amount plus growth); its 5 runs are in progress.
6. **LLM red team, round 1.** Round A (public tools): no gain; known exploits stay blocked. Round B (source code):
   unsound as run (the attacker re-read code every pause and hit its budget). Next round: a white-box study by a
   fresh helper on the owner's Claude plan, with attack scripts run as code. The price table now bills Sonnet and
   Opus cache reads at the gateway's half rate.
7. **M5's pass test.** Firm-when-called rate reported (honest 1.000, attacker 0.888), which meets the written
   item; caveat: honest agents plan on perfect forecasts of their own load and solar, so a forecast-error test is
   being built.
8. **Settlement statements on a schedule (D114, proposed).** Built on a branch: daily statements after a lag or
   monthly on a set day, only to agents with something to state, with a closing statement; the final settlement is
   unchanged (11 of 11 old windows identical; on a real 10-day run, 800 statements add up to the final settlement).
9. **New open questions (Dec 10):** one owner holding a large share of a zone (a sweep at 5 to 50% is running,
   code only); a real outage vs a faked one; selling the same flexibility twice (relevant if peer-to-peer trading is
   ever added); scale to 400 and 800 agents (being tested).
10. **Day-ahead vs. real-time price gap (decision D58).** Still Leaning. The $5 margin is the interim answer.

## Sources

1. `docs/PLAN.md`: section 7 milestone blocks, the decision log (section 4), section 11 open items, and the change
   log (Oct 21 to Dec 9).
2. `docs/plans/m1b_report.md`
3. `docs/overnight/2026-11-03.md` (item 3, the restated gate table)
4. `docs/overnight/2026-11-20-m2b-round2.md`
5. `docs/overnight/2026-11-18-m2c.md`
6. `docs/overnight/2026-11-11.md`
7. `docs/plans/proven_capacity_experiment_report.md`
