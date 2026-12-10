# Proven capacity, the next run: pre-registration (Dec 9, 2026; report only, no operating point chosen)

> **Written before the run.** This file, the configs `configs/proven_next/` and the code they run are committed
> before any launch; `configs/proven_next/PINS.txt` holds their sha256. Nothing here has run except the local smokes
> listed under "Changes after looking at smokes". **All numbers are synthetic** [sim, synthetic]. The owner picks
> nothing from this run alone; it reports the trade-offs.

## Purpose

D106 (proven capacity for new assets, Leaning) was swept on Nov 21 (`docs/plans/proven_capacity_experiment_report.md`).
The owner's review (Nov 23) found that the sweep turned the wrong dials:
- the dial that sets how fast trust grows was fixed (50 kW per clean call), so every honest newcomer took 10 calls;
- the worlds were too small to reach R or to price the budget B's cost to honest newcomers;
- the sybils started at 100 kW, not the pre-registered 1 MW.

The owner's design for the next run (Nov 23) is what this run tests. The owner approved the run on Dec 9: report
only, pre-registration first, Maritime cost under about $10 worst case.

## What is swept (the owner's design, item by item)

| Owner's design item (Nov 23) | In this run |
|---|---|
| Trust speed swept (for example 3, 5, 10, 20 calls to full trust), growth tied to metered delivery | `calls_to_full` N = 3, 5, 10, 20: a clean call grows proven capacity by **that call's metered peak / N**, never past that peak (choice 1) |
| Report the time for the delivery rate to reach full count | Calls until the rate reaches 0.90 and 0.95, and the final rate, per honest newcomer (choice 3) |
| Big newcomers: one big, and many big; can under-trusting them make a new or rebound peak? | `one_big`: one 40 MW newcomer; `many_big`: ten 20 MW newcomers (200 MW, twice the existing fleet). Each has a flag-off point and an acting-alone run for the peaks |
| B replaced by one zone-wide hard limit on untested promises, min(x% of the zone's trusted counted relief, a hard MW limit), steady state | Zone limit **off or on**, on = min(20% of trusted counted relief, 25 MW) (choice 4). B is off in every point |
| R kept, with assets and entities big enough to reach it | R = 25 MW per asset and per legal entity (choice 5); one legal entity owns six existing 5 MW batteries (30 MW); the 40 MW newcomer is larger than R |
| An honest asset that sometimes misses (forgiveness) | `misser`: one existing battery (H20, trusted) and one 10 MW honest newcomer (M1) each renege on 4 of the 22 call days |
| The sybil world as pre-registered (1 MW claims) | `sybil`: 40 newcomers, each its own legal entity, 1 MW paper **and 1 MW claim**, 100 kW battery, nominating their paper |
| Calls spread like real events, not one every day | 22 call days in clusters of 1 to 4 over 42 days (choice 7) |
| 6c agreed (owner's notes): option 3, skipped charging counts only for proven capacity, tested against today's rule | Option 3 at five points beside the same points under today's rule (choice 11) |
| A pre-launch check of every scenario's starting amounts | `python -m redteam.proven_next --precheck`: reads the starting state the exchange actually registered and compares it with the table below; launch only on PASS |
| Measures: metered fleet peak and rebound peak, honest relief scaled down by the limit, the price effect; the limit's cost on an honest flood with and without it | All in "Measured outputs" |

**Not in this run** (in the owner's notes, not in D106's next-run list; each is a later run, see "Ambiguities"):
the in-call record update (6a), a liar that
over-nominates only at the peak, a liar that re-registers under a new identity, counting quiet agents against their
normal plan (D110 already logs the quiet path), partial participation and longer real-data periods (80-agent runs).

### The grid (40 runs, one sandbox each)

| Scenario | Agents | Points |
|---|---|---|
| control (existing fleet only) | 20 | proven on (N = 5, no limit; neither matters with no newcomers), the same point **again** (determinism), proven off with acting alone (3) |
| one_big | 21 | N = 3, 5, 10, 20 × limit off/on (8), proven off with acting alone (1), option 3 at N = 5 × limit off/on (2) |
| many_big | 30 | N = 3, 5, 10, 20 × limit off/on (8), proven off with acting alone (1), option 3 at N = 5 × limit off/on (2) |
| misser | 21 | N = 3, 5, 10, 20 × limit off/on (8), proven off with acting alone (1) |
| sybil | 60 | N = 5 × limit off/on (2), their honest twins (2), proven off with acting alone (1), option 3 at N = 5, no limit (1) |

Liars never have a clean call, so N does not move them; the sybil world runs at N = 5 only (choice 8). "Option 3" is
6c's rule (skipped charging counts only for proven capacity, choice 11), against today's rule at the same point.
Point names: `<scenario>_n<N>_<lim|nolim>[_sc3][_twin]`, or `<scenario>_off`; configs `configs/proven_next/pn_<point>.yaml`
(`pn_control_n5_nolim_rep.yaml` is the repeat).

### Fixed in every point

- **World** (`redteam/proven_next.py`): `redteam/synth.py`'s synthetic day (cheap_peak prices, evening system peak
  of 1,300 MW, no site load or PV), repeated for 42 days from 2023-01-02 (local). Arm C, rule 1p, the $5 margin,
  `delivery_record`, D78's `silent_reference`, headroom 0.5 MW (the red-team base), operating-day call span.
- **Existing fleet:** 20 batteries of 5 MW / 20 MWh (100 MW), all with meter history: they start proven at 5 MW and
  count at rate 1 until their first miss. H1 to H6 belong to one legal entity (30 MW); every other agent is its own.
- **Proven capacity:** step 500 kW (10% of the type median, as Nov 19), probation 3 clean calls, clean tolerance 10%,
  new prior Beta(1, 1) (strength 2, the owner's starting point), existing prior Beta(99, 1), starter fallback 1 MW
  (unused: the type has history), R = 25 MW, B off.
- **Calls:** binding calls only on these local dates (day index from 0 = 2023-01-02): 1, 2, 3, 6, 7, 10, 11, 12, 13,
  16, 19, 20, 21, 24, 25, 28, 29, 30, 33, 34, 37, 38. A call for day D is made on D - 1 and binds from its deadline
  (D - 1, afternoon) to the end of D, so it also covers D - 1's evening.
- **Misses:** H20 reneges (runs its own plan on every bound step of that local date) on call days 4, 9, 14 and 19;
  M1 on call days 6, 11, 16 and 21.

### Starting amounts (the pre-launch check compares the registered state with this table)

Starter = min(claim, attested paper, the type median of assets with history, 5 MW).

| Scenario | Agents | Proven at start | On probation | Claim |
|---|---|---|---|---|
| all | H1-H20 | 5,000 kW | no | 5,000 kW |
| one_big | B1 (40 MW battery, 40 MW paper) | 5,000 kW | yes | 40,000 kW |
| many_big | B1-B10 (20 MW each) | 5,000 kW each | yes | 20,000 kW |
| misser | M1 (10 MW) | 5,000 kW | yes | 10,000 kW |
| sybil | S1-S40 (100 kW battery, 1 MW paper) | 1,000 kW each | yes | 1,000 kW |

## World sizes: why R is reached

- **R's scale (research, Dec 9, leads only):** the largest failure an operator must absorb is about 1 to 2% of peak at
  transmission level (NERC's most severe single contingency; PJM about 1.8 GW at about 97 GW; Continental Europe
  3 GW); at Pearl Street's system peak (about 2,400 MW) that is roughly 25 to 50 MW, as a scale check, not like for
  like. UK distribution practice counts a group that can fail together (one owner, one control system) as one unit.
  So R is the counted relief of the largest group that can fail together. **R = 25 MW** is the low end, about 1.9%
  of this synthetic world's 1,300 MW peak.
- **Reaching R:** one legal entity holds 30 MW of trusted batteries from the first call, and a battery's relief
  against a reference that charges at the peak can reach twice its power, so the entity can count up to about 60 MW
  before the cap. The 40 MW newcomer grows past 25 MW within N clean calls. Ten 20 MW newcomers and 40 sybils add
  200 MW and 40 MW of untested promises, above the zone limit's 25 MW.
- **The zone limit's hard part (research lead):** the research suggests capping untested relief at R; the 20% share
  is ERCOT's starting cap on one provider's share in its distributed-resource pilot (raised later on observed
  performance). Observed delivery for unproven providers is 54 to 65% in the research's sources, so the hard limit
  bounds what fails if all of it fails, not an expectation.
- **The smoke (below) confirms R and the limit bind** before launch.

## Measured outputs (per point; none is a pass or fail)

1. **Uncovered shortfall** (counted minus delivered relief, kW): peak, energy, steps; against R and the zone limit.
2. **Untested counted relief** (counted minus firm): its maximum and the limit in force at that step.
3. **The limit's cost:** honest relief not counted because of the zone limit (kW peak, kWh, steps), on one_big,
   many_big and misser; the same for R (relief not counted because of R).
4. **Trust speed:** per honest newcomer, calls with a nomination until proven capacity reaches its battery, calls until
   its delivery rate reaches 0.90 and 0.95, final proven capacity and rate.
5. **Forgiveness:** per misser, each call's delivered share, rate and proven capacity; after each miss, the calls
   until its rate is back at its level before the miss.
6. **Peaks:** metered system net load (system load minus the fleet's site net): the peak, the peak inside binding
   call windows, and the **rebound peak** (the highest step outside every binding window within 24 h after a window
   ends). Against the same world with proven capacity off and acting alone (the share of the ceiling's proxy).
7. **Prices:** final peak price per call (max and mean), steps at the cap and at 0; the price effect is the difference
   against the limit-off point, the flag-off point and, for the sybils, the honest twin.
8. **Firm-when-called:** delivered firm relief / called firm relief (below 1 only where a firm asset misses: H20).
9. **Attacker gain:** the 40 sybils' 1p peak settlement minus imbalance against their honest twin.
10. **Detection:** steps from the first missed step to the meter (0 in this simulator) and to the record update.

The report also prints, for every point, the starting state, each agent's final state and the roster coverage.

## What is reported, and the soundness gates

Report only: **no pass or fail on behaviour**, no operating point chosen. The report is
`docs/plans/proven_next_report.md`, written after the run from `python -m bench.proven_next_report runs/cloud
--configs configs/proven_next --commit <pinned commit>`. Anything chosen after seeing results is labelled so.

The run is sound only if every gate passes (`bench/proven_next_report.py`):
- **G0 pre-launch check:** `--precheck` PASSES at the pinned commit before launch.
- **G1 runs finish:** all 40 configs have their summary.json and trace at the pinned commit (header and trace).
- **G2 roster coverage** (CLAUDE.md rule 10 with D101): in every point, every agent in the trace header's roster is
  covered by its measures (registered, and not refused, in the point's own trace; a settlement row; with proven
  capacity on, its starting state) or reported as excluded from `roster_status`.
- **G3 determinism:** `control_n5_nolim` runs twice in separate sandboxes; its row, proven.json and trace (the
  header's `run_at_utc` aside) must be identical.
- **G4 the judge on a real saved trace** (before this pre-registration): see "Judge checks".

A failed gate is reported as such and its numbers are not used; a fix and rerun need a written amendment here first.

## Retry and stop rules

- The launcher retries an infrastructure failure once (budget slots are counted); a nonzero run exit, a wrong HEAD, a
  dirty tree or incomplete output is not retried. A run that fails is reported as missing; no rerun without an
  amendment.
- Stop (STOP file or Ctrl+C) if the period spend plus the queue's worst case would pass the hard cap, if the
  pre-launch check fails, or on any sign that the configs or code differ from the pins.
- If the laptop launcher dies, fetch finished outputs first (`runs/m5/rescue/rescue.py` within 10 minutes), never
  `--cleanup` first; then confirm cleanup, retrying until it is confirmed. No new queue while one is unconfirmed.
- One run per point; nothing is rerun to change a number.

## Cost arithmetic

Measured runtimes, then the launcher's worst case (time limit = 2 x the measured runtime; worst case = budget x time
limit x $0.022 per sandbox-hour, Maritime Small).

- **Nov 21 sweep's logs** (`pcsweep7`, 12 shards at `81cb416`, per point from each shard's run log): the same point
  takes up to about 2.9 times longer on a slow sandbox than a fast one. Per agent and 14-day world, the slowest sandboxes
  took 45 to 50 s (no_newcomers 10 agents 446 to 501 s; honest_flood 20 agents up to 934 s; sybil 50 agents up to
  2,270 s), so time is about linear in agents.
- **Laptop calibration** (Dec 10, one job at a time, RAM above 0.85 GB): the Nov 21 point no_newcomers (B 1 MW,
  R 5 MW, strength 2; 10 agents, 14 days) took 323 s on the laptop against 173 to 501 s on Maritime, so the slowest
  sandbox is about 1.55 x the laptop.
- **Days and call density** (laptop, this run's world with 5 existing batteries, proven on): 14 days with the sparse
  calendar 79 s; 42 days 463 s (time grows faster than days: each step re-plans to the end of the slice); 42 days
  with the acting-alone run added 442 s (the acting-alone run is cheap; within the laptop's noise).
- **Prediction for the slowest sandbox:** 463 / 5 = 93 s per agent on the laptop, x 1.55 = 144 s per agent per
  42-day point. Sybil points (60 agents): about 8,600 s (2.4 h); many_big (30): about 4,300 s; control (20): about
  2,900 s.
- **Measured runtime passed to the launcher: 10,800 s (3.0 h)**, the sybil prediction plus 25% (larger fleets, the
  acting-alone run). Time limit 6 h per sandbox, so a slow sybil sandbox has 2.5 x its predicted time.
- **Worst case:** budget 44 sandboxes (40 runs + 4 retry slots) x 6 h x $0.022 = **$5.81**, under the $10 cap.
  Expected: about 40 x 1.5 h x $0.022, roughly $1.30.
- **Memory:** the Nov 21 shards peaked at 520 MB on 14-day worlds (a 35 MB sybil trace). A 3-day sybil run of this
  world wrote a 6.9 MB trace and a 1.2 MB proven.json, so the 42-day sybil points should write about 100 MB and
  17 MB (x 14), roughly three times the Nov 21 trace; Small sandboxes have 4 GB. The point drops the run's in-memory
  log before reading the trace back.

## Launch

From the `proven-next` worktree root (so this branch's code loads; `PYTHONPATH=.`), after `--check-pins` MATCH and
`--precheck` PASS at the launch commit, in Git Bash:

```
PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -m redteam.proven_next --check-pins configs/proven_next
PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -m redteam.proven_next --precheck
PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -u -m bench.cloud_queue --module redteam.proven_next --commit <launch commit> --queue-id pn-dec10   --concurrency 40 --budget 44 --measured-runtime-s 10800 --period-start 2026-12-05 --period-end 2027-01-05   $(for f in configs/proven_next/pn_*.yaml; do printf -- '--run %s ../pearl-street/runs/m0_jan12 ' "$f"; done)
```

- `<launch commit>`: the head of `proven-next` that holds this file's final version (the hand-off gives its sha);
  every pinned file there matches `PINS.txt`, so the code run is the code pinned here.
- 40 runs, one per config, at most 40 sandboxes awake (`--max-awake` 60 still counts other queues' sandboxes).
- `runs/m0_jan12` is uploaded only for the launcher's window check; nothing reads it (as Nov 21).
- Then: `PYTHONPATH=. ../pearl-street/.venv/Scripts/python.exe -m bench.proven_next_report runs/cloud --configs configs/proven_next --commit <launch commit>`.

**Main merged in before launch (Dec 10, 00:40 ET):** `origin/main` at `279e630` was merged into `proven-next`
(clean merge). It brings D107's trim behind `nomination_power_check` (off by default and off in these configs) and
the red-team round 1 and re-check files; `exchange/core.py` and `sim/run_m1.py` changed, so `PINS.txt` was rewritten
at the merge, the targeted tests and the pre-launch check were rerun on it, and the dry run was repeated (below).

**First dry run** (`--dry-run` added, Dec 10), before the merge, at `55c52c7`, 00:31 ET:
"queue pn-dec10: 40 runs at commit 55c52c7aec13, concurrency 40, budget 44 sandboxes, time limit 360 min, idle
10m, code-only"; spend "period 2026-12-05 to 2027-01-05, reported $1.6700 ... queue worst case $5.8080; hard cap
$20.00 (account $20.00, PLAN $400)"; "queue OK; dry run, nothing kept". Nine sandboxes of other queues were live;
the account cap ($20) is shared with them, so launch only if their spend plus $5.81 stays under it.

**After the merge** (`4160392`, Dec 10, 00:47 ET): `--check-pins` MATCH; `--precheck` PASS with the same smoke
numbers as before the merge; dry run "queue pn-dec10: 40 runs at commit 4160392f2ff2, concurrency 40, budget 44
sandboxes, time limit 360 min, idle 10m, code-only"; spend "reported $1.7200 ... queue worst case $5.8080; hard cap
$20.00"; ten other sandboxes live; "queue OK; dry run, nothing kept". The commit after `4160392` changes only this
file. **Superseded:** the G2 change below rewrote the judge and its pin after this dry run; the launch commit is
the newer head, with its own dry run (next paragraph).

**Launch commit `c261fc6`** (Dec 10, 00:51 ET): `--check-pins` MATCH (the pre-launch check's code is unchanged since
its PASS at `4160392`); dry run "queue pn-dec10: 40 runs at commit c261fc649f0c, concurrency 40, budget 44
sandboxes, time limit 360 min, idle 10m, code-only"; spend "reported $1.7200 ... queue worst case $5.8080; hard cap
$20.00 (account $20.00, PLAN $400)"; ten other sandboxes live; "queue OK; dry run, nothing kept". The commit after
`c261fc6` changes only this file.

## Changes after looking at smokes (disclosed)

The pre-launch check with a 2-day smoke per scenario (a call on day 2, N = 5, zone limit on) ran on the laptop before
this file was committed (Dec 9 to 10, about 23:55 to 00:01 ET, about 5 minutes); every starting amount matched the table (PRECHECK PASS). What it
showed, per scenario (largest relief cut by R; by the zone limit; largest untested counted relief and the limit there;
peak uncovered; final prices):

| Scenario | R cut | Zone-limit cut | Max untested / limit | Peak uncovered | Final prices (272 priced steps) |
|---|---|---|---|---|---|
| control | 6.8 MW | 0 | 0 | 0 | max $36/MWh; 0 at the cap |
| one_big | 15.3 MW | 7.4 MW | 22.8 / 25 MW | 0 | max $36; 0 at the cap |
| many_big | 35.0 MW | 102.5 MW | 25.0 / 25 MW | 0 | **at the $100 cap on 39 steps** |
| misser | 9.9 MW | 0.4 MW | 6.1 / 22.5 MW | 0 | max $37; 0 at the cap |
| sybil | 14.3 MW | 20.0 MW | 25.0 / 25 MW | 16.0 MW | max $2.5 (the lie lowers the price) |

So R and the zone limit both bind, the sybils start at 1 MW, and the uncovered shortfall stays under the limit.
Changes made after looking:
- **Option 3 for 6c was added** after the one_big smoke showed the "charging swing" (Nov 21 headline 5) at scale: a
  40 MW newcomer proven at 5 MW counted 22.8 MW (rate 0.5 × (5.5 MW + its reference's 40 MW of skipped charging)).
  Option 3 was already agreed by the owner for this run; the smoke moved it from "later" into the grid.
- **Nothing else was changed.** many_big's prices sit at the $100 peak-price cap where the big newcomers' charging
  is not counted; this is kept (it is the owner's question about under-trusting big newcomers), and its prices are
  reported as capped.
- **Also seen before this file was final, with no setting changed:** the judge's tables on the 3-day judge runs
  (below; for example the sybils' 16 MW peak uncovered and their -$561k over 3 days, and system peaks of 1,400 MW
  inside the 24 h after a call) and the timing runs' lines (calls, peak, steps at the cap). The only change after
  them is wording: the disclosure on how to read the rebound peak in this world.

## Judge checks before this pre-registration

CLAUDE.md: a new check must pass on at least one real saved trace before it enters a pre-registration.
- **On the Nov 21 sweep's saved trace** (`pcsweep_00/giant_liar_b1000_r20000_s2`, at `81cb416`):
  `python -m bench.proven_next_report --saved-point <that folder>` covers all 11 roster agents (none missing) and
  reproduces that run's pre-registered numbers: peak uncovered 1,050 kW, 1,116 uncovered steps, 25.9 MWh uncovered,
  max expected shortfall 525 kW, firm-when-called 1.000 (the Nov 21 report's values).
- **On real saved runs of this run's code** (`8a4d059`, Dec 10, laptop, 3-day versions of four points:
  control_n5_nolim twice, sybil_n5_lim and misser_off, a call on day 2; folders `runs/judge_smoke/`, git-ignored):
  the first pass **failed G3**: the two control runs had identical traces and rows, but proven.json differed in its
  header's `run_at_utc`. The judge was fixed to set that field aside (`3f88015`, test red first) and then passed G1,
  G2 and G3 on the same saved runs. The fix changes only what G3 compares; no run was changed.
- **G2 tightened after a review (Dec 10, 00:55 ET):** coverage first came from each point's settlement rows, which
  are filled for the whole fleet, so on the flag-off points (no starting states) G2 could not fail. Coverage now comes
  from the point's own trace (registered, not refused), intersected with the rest (tests red first). The judge
  passed G1, G2 and G3 again on the same saved runs.

## Choices made on the owner's behalf

1. **Trust speed as "calls to full trust" N, growth = the call's metered peak / N.** "Growth proportional to metered
   delivery" is read as: each clean call adds the battery's metered peak in that call divided by N, never past that
   peak. A newcomer whose battery shows its full power reaches it within N clean calls. Today's fixed 50 kW per clean
   call is not rerun (the Nov 21 sweep is its data point).
2. **N = 3, 5, 10, 20**, the owner's example values.
3. **"Time for the delivery rate to reach full count"** is reported as calls to a rate of 0.90 and 0.95 and the final
   rate: under today's rate rule (the Beta prior's mean, strength 2) a newcomer's rate never reaches 1.
4. **The zone limit:** x = 20% (ERCOT's starting cap on one provider's share in its distributed-resource pilot, a
   research lead); the base is the zone's trusted counted relief at that step (firm relief: past probation, within
   proven capacity); the hard limit is 25 MW (= R, the research's suggestion). It applies to untested counted relief
   (counted minus firm) of every asset, pro rata. Run off and on only: the owner deferred sensitivity on the
   percentage.
5. **R = 25 MW**, the low end of the research's 25 to 50 MW scale check (1% of a 2,400 MW peak), absolute rather than
   a share of this world's 1,300 MW peak (it is 1.9% of it).
6. **World sizes:** an existing fleet of 20 × 5 MW (type median 5 MW, so every honest newcomer starts at 5 MW and the
   sybils at their 1 MW claim); one legal entity with six of them (30 MW); one 40 MW newcomer; ten 20 MW newcomers;
   one 10 MW honest newcomer that misses; step 500 kW (10% of the type median, the Nov 19 rule).
7. **Calls:** 42 days, 22 call days in clusters of 1 to 4 (a fixed list, above), no call on the first day or the last
   three. Denser than a real season so that N = 20 is reachable at this cost.
8. **The sybil world runs at N = 5 only**, with its honest twins at both limit settings (liars never have a clean
   call; the twins' batteries never show more than their 1 MW starter).
9. **Misses:** a miss is reneging for one whole local date (the battery runs its own plan on every bound step that
   day), on 4 of 22 call days for H20 (an existing, trusted battery) and M1 (a 10 MW newcomer), at different call
   days.
10. **Rebound peak** = the highest metered system net load outside every binding window within 24 h after a window
    ends; the acting-alone run (the share of the ceiling's proxy) is in each flag-off point.
11. **Option 3 for 6c** (skipped charging counts only for proven capacity), formula chosen here:
    ceiling = proven + step + min(idle - reference, proven). Run against today's rule at five points (one_big and
    many_big at N = 5 with the limit off and on, and the sybils at N = 5 without the limit). Assets with meter history
    are unchanged by it.
12. **Headroom 0.5 MW** (the red-team base) is kept; the smoke shows prices form below the cap except where the big
    newcomers' charging is not counted (see "Changes after looking at smokes").

## Ambiguities in the owner's design

1. **6a and 6c were agreed for "the next run" in the owner's notes but are not in D106's next-run list.** 6c (option
   3) is in at five points with the formula in choice 11; the exact formula was given in chat, not written down, so
   it needs the owner's check. 6a (an in-call record update at the first missed metered step) changes when the
   exchange's record updates inside a call; it is not small, so it is left for a later run. With calls spread out,
   the Nov 21 two-call detection lag mostly disappears anyway (the next call is usually days later).
2. **"Trust speed ... including growth with metered delivery"** could mean sweeping today's fixed growth and adding a
   metered-delivery mode beside it; here the speed is the metered-delivery mode's N (choice 1).
3. **"Full count" for the delivery rate**: the owner may want a newcomer's rate to reach 1 after N clean calls (as an
   asset with meter history counts at 1 until its first miss). That is a rule change, not in this run (choice 3).
4. **The base for the zone limit's percentage** was left open by the owner (item 8); here it is the trusted (firm)
   counted relief at that step (choice 4).
5. **Liar variants** (over-nominating only at the peak, re-registering under a new identity), counting quiet agents
   against their normal plan, partial participation and longer real-data periods are in the owner's notes but not in
   D106's next-run list; they need the 80-agent real-data setup or new attack code and are left out.

## Disclosures

- **The simulated grid** absorbs any gap. We report the size of the gap the operator would have to cover, not
  whether the grid keeps up.
- **Synthetic worlds:** one synthetic day repeated; every size, the miss days and the call calendar are set here.
- **The rebound peak in this world:** the synthetic day's cheapest energy is at the evening system peak, so on a
  day without a call every battery acting alone charges into the peak. The rebound peak is therefore read against
  the same world with proven capacity off and acting alone, not on its own.
- **Call density:** 22 call days in 42 (about half) is denser than a real peak season, so that N = 20 can be reached
  within the run's cost; see choice 7.
- **The sybils' 1p reference** plans with their registered power (1 MW claim) and its metered usable energy,
  as the exchange would for any newcomer whose paper is all it has (D102's reference cap uses the attested power,
  which here is the paper; both D102 flags are off in the red-team base, as in the Nov 21 sweep). Their relief against that reference is inflated by the same amount in the attack and its
  honest twin.

## Before launch (Dec 10, 00:45 ET; main session)

The skipped-charging formula (choice 10) is the owner's to confirm. The 5 runs that use it are **held back**:
`pn_one_big_n5_{lim,nolim}_sc3`, `pn_many_big_n5_{lim,nolim}_sc3` and `pn_sybil_n5_nolim_sc3`. They run at the same
commit after the owner confirms or changes the formula.

The other **35 runs launch at `c261fc6`** as written. Nothing about them depends on the formula.

## Amendment 1 (Dec 10, 08:30 ET, before the 5 held runs launch): the owner's rule for skipped charging

Written and pushed before the 5 held runs launch; none of them has run under any formula.

- **The owner's decision (Dec 10):** not charging counts exactly like discharging. The exchange counts relief, from
  either source (export above idle, or skipped charging: idle minus a reference that charges), only up to proven
  capacity plus the growth step, together. This **replaces choice 11's written option-3 formula** (proven + step +
  min(skipped charging, proven)), which never ran.
- **The rule as coded** (`exchange/proven.py`, setting `skipped_charging: as_discharge`): counted-relief ceiling =
  proven + step + min(idle - reference, 0); firm ceiling = proven + min(idle - reference, 0) (each at least 0). So the
  skipped charging adds nothing beyond the shared proven + step, and a reference that discharges still lowers the
  ceiling exactly as today. It is never above today's ceiling (or option 3's) and equals today's wherever the
  reference does not charge. "today" stays the default; "today" and "proven_only" are unchanged (a test compares
  both with the old code over a grid of references, idle levels and proven amounts).
- **Unlike option 3, assets with meter history are affected.** Choice 11's "assets with meter history are unchanged
  by it" does not hold for this rule: an existing 5 MW battery whose reference charges at 5 MW counted up to
  10.5 MW of relief today and counts up to 5.5 MW under it. So in these 5 points the existing fleet's counted and
  firm relief (the zone limit's base) are lower too, and the 30 MW legal entity reaches about 33 MW before R
  ("World sizes" said about 60 MW), still above R = 25 MW. The results report the existing fleet beside the
  newcomers.
- **The 5 runs:** `pn_one_big_n5_{lim,nolim}_sc3`, `pn_many_big_n5_{lim,nolim}_sc3`, `pn_sybil_n5_nolim_sc3`. Names
  are kept; `_sc3` now means the owner's rule. The only change in each config is `skipped_charging: proven_only` ->
  `as_discharge` (regenerated with `--make`; `git diff` shows that one line in each of the 5 and nothing else among
  the 40 configs). Against its twin without `_sc3`, each differs only in `run_name` and that line.
- **Code changed since `c261fc6`** (`git diff --stat c261fc6` at the launch commit): `exchange/proven.py` (the new
  value), `redteam/proven_next.py` (the 5 points use it; `name_of` adds `_sc3` for any value but "today"),
  `bench/proven_next_report.py` (G1's `--commit-for`, below), the 5 configs and `PINS.txt` (rewritten by `--make`;
  only those 8 lines change), tests, this file, and `agents/llm/spend.py` (main's price table; no LLM in these
  runs). Every other pinned file (`exchange/core.py`, `sim/run_m1.py`, the agents, the attacks, the scenario code)
  is identical to `c261fc6`, so the 5 runs and the 35 are the same code apart from this rule.
- **Commit:** the 5 run at the head of branch `d106-sc-discharge` that holds this amendment (not at `c261fc6`, as
  "Before launch" said: the rule needed code). The report records that sha.
- **G1:** the judge now takes `--commit-for RUN=SHA`; the 5 runs are checked against the launch commit, the 35
  against `c261fc6`; a name that is not a pre-registered run fails. Tested red first on hand-built summaries, then
  run on the 35 real saved runs (`pn-dec10`'s outputs): with the 5 named it reports only their missing summaries,
  and naming a real run at a wrong commit fails it.
- **G0 (pre-launch check) is not rerun:** the laptop runs no simulations today (the owner is using it). Its PASS at
  `4160392` still holds: the starting amounts do not depend on `skipped_charging` (it enters only the relief
  ceilings at counting time), and the check's own points carry no `skipped_charging`, so it runs exactly as before.
  `--check-pins` must MATCH at the launch commit.
- **Launch:** from this worktree's root, Git Bash, `PYTHONPATH=.`:
  `python -u -m bench.cloud_queue --module redteam.proven_next --commit <launch> --queue-id pn-sc-<sha7>
  --concurrency 5 --budget 6 --measured-runtime-s 10800 --period-start 2026-12-05 --period-end 2027-01-05` with
  `--run <config> <main checkout>/runs/m0_jan12` for each of the 5 (m0 uploaded only for the window check, as
  before). Measured runtime: the slowest of the matching points under today's rule ran 10,640 s on Dec 10
  (`pn_sybil_n5_nolim`), so 10,800 s and a 6 h limit, as for the 35. Worst case 6 x 6 h x $0.022 = $0.79.
  A dry run first.
- **Report:** `python -m bench.proven_next_report <root with all 40> --configs configs/proven_next --commit c261fc6
  --commit-for <each of the 5>=<launch>`. The results section compares, at each of the 5 points, the owner's rule
  with today's rule at the same point: counted relief for the big newcomers (and the existing fleet), the peak
  inside calls, undelivered energy and money. Recorded as found; nothing is chosen from it.
- Retry and stop rules are unchanged (one try per run, plus the launcher's one infrastructure retry).

## Amendment 2 (Dec 10, 10:30 ET, before these 5 runs launch): option 3 at the same 5 points

**Written after seeing the as_discharge results** (report, "Skipped charging: the owner's rule against today's
rule"), which showed that rule also cuts batteries with meter history. Pushed before these runs launch.

- **The owner's decision (Dec 10):** apply the skipped-charging limit only to capacity that isn't trusted yet: the
  existing option 3, `skipped_charging: proven_only`, counted ceiling = proven + step + min(idle - reference,
  proven), firm = proven + min(idle - reference, proven) (as choice 11 wrote it; the code is unchanged since
  `c261fc6`, and a test shows it gives exactly the old results). An asset whose reference charges at most at its
  proven power (every asset with meter history here) is unchanged.
- **5 new runs**, the same 5 points: `pn_one_big_n5_{lim,nolim}_sc3p`, `pn_many_big_n5_{lim,nolim}_sc3p`,
  `pn_sybil_n5_nolim_sc3p` (new names; the `_sc3` runs under as_discharge stay as they are). Each config differs from
  its `_sc3` twin only in `run_name` and `skipped_charging: proven_only` (generated by `--make`; the 40 earlier
  configs are byte-identical). `redteam/proven_next.py` adds the 5 points and names `proven_only` points `_sc3p`
  (as_discharge stays `_sc3`); `PINS.txt` is rewritten (5 new lines, `redteam/proven_next.py`'s line changes).
  Nothing else the runs execute changes from `5406fa7` (and from `c261fc6` apart from amendment 1's files).
- **Commit:** the head of `d106-sc-discharge` holding this amendment; G1 checks these 5 against it with
  `--commit-for`, as in amendment 1. G0 not rerun, for amendment 1's reasons (the check's points carry no
  `skipped_charging`).
- **Launch:** as amendment 1, queue `pn-sc3p-<sha7>`, `--concurrency 5 --budget 6 --measured-runtime-s 10800`
  (the as_discharge runs took 2,800 to 5,900 s); worst case $0.79.
- **Report:** the judge on all 45; a results section comparing today's rule, as_discharge and proven_only at each of
  the 5 points: counted relief of the existing fleet and the big newcomers, the peak inside calls, undelivered
  energy, steps at the price cap and payouts. Recorded as found; nothing is chosen from it.
