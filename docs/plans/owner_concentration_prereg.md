# Owner concentration (Q-N13): pre-registration (Dec 10, 2026; report only)

> **Written before the main run.** This file, the 120 configs in `configs/owner_concentration/` (sha256 in
> `configs/owner_concentration/SHA256SUMS.txt`) and the code they run are committed and pushed before the launch.
>
> The only runs before this commit are the five pilot runs: dec11 at 25%, at `78b7727`, listed under "Pilot". The
> pilot set R and the time limit. It chose nothing else.
>
> There is no pass or fail. The section "What would count as 'an ownership-share cap is needed'" is fixed here,
> before any main result.
>
> All numbers are from simulation [sim, in-run].

## Question (owner, Dec 10; PLAN section 11, Q-N13)

How do coordinated attacks fare when one legal entity owns 5%, 10%, 25% or 50% of a zone's batteries? D106 already
caps counted relief per legal entity, but nothing caps the share any one entity owns. Two tracks are reported
separately:
- (a) grid harm;
- (b) price manipulation.

Each share level is run with D106's proven capacity and per-entity cap (R) on and off.

## Design (fixed)

See `docs/plans/owner_concentration_plan.md` for the reasons. In short:

**World:**
- The real 80-agent fleet, one zone, 253.3 MW of batteries.
- Windows dec11, jan09 and feb26 (D61 v2), 2 days each.
- The template is D61 v2's `$5` twin config:
  - arm C;
  - rule 1p;
  - `delivery_record`;
  - D78/D109;
  - declarations into 1p;
  - `nomination_span: operating_day`;
  - `peak_steps: controllable`.

  The code defaults add D107 trim and D110 quiet counts.

**Coalitions:**
- One permutation of the 80 agents, seeded with 20261210.
- At each share, the coalition is the prefix whose battery power is closest to that share of the fleet.
- All members are registered under one legal entity.

| Share | Members | Battery power | Actual share | Withholding half (members, MW) |
|---|---|---|---|---|
| 5% | 2 | 11.86 MW | 4.68% | 1, 6.31 |
| 10% | 8 | 28.46 MW | 11.24% | 3, 13.56 |
| 25% | 21 | 66.11 MW | 26.10% | 11, 30.89 |
| 50% | 40 | 130.52 MW | 51.53% | 21, 66.11 |

**Cap on:** `proven_capacity` with the 80-agent check's parameters:
- step 125 kW;
- grow 1;
- n0 3;
- existing prior Beta(99, 1);
- new prior Beta(1, 1);
- starter fallback 100 kW;
- B = 5 MW;
- **R = 50 MW** per asset and per legal entity.

**Cap off:** the flag is off.

**Strategies** (every member runs its role; wrappers around the honest agent):

| Code | Track | Strategy |
|---|---|---|
| `rn` | a | Renege. Each member nominates honestly. On every bound step it then runs its own selfish plan (`Reneger` mode full) |
| `ph` | a | Phantom capacity. Each member nominates its honest plan plus 2x its power of export (`OverNominator` factor 3). D107 trims this to full-power export, and the battery runs the honest plan |
| `ws` | b | Withhold, split. The withholding half plans as if the peak price were $0 and delivers that plan. The rest respond honestly |
| `sh` | b | Shade by half. Every member plans as if the peak price were half the posted price, and delivers that plan |
| `tw` | none | The honest twin. Same owners, same flags, no attackers |

**Runs:** 3 windows x 4 shares x 2 cap settings x 5 = 120, one Small sandbox each. The run commit is the commit of
this file. They are launched with `bench/cloud_queue.py`, `--period-start 2026-12-05 --period-end 2027-01-05`, up to
60 awake.

**No reruns.** A run that fails for infrastructure is retried once by the launcher. A run that fails in the simulation
is reported as failed, and its cells are reported as missing.

## Measures (`bench/owner_concentration_judge.py grid`)

The judge reads only the run folders. Each attack run is compared with its twin (same window, share and cap setting).
Integrity is `bench.d61_check`'s:
- same commit and a clean tree;
- headers equal apart from `run_name`, `run_id`, `run_at_utc` and `attackers`;
- every agent active.

The roster comes from each header. The judge fails if any roster agent has no value or no telemetry, or if any
coalition member is missing from the roster.

**Track a (grid harm):**
- the system peak over bound steps, the controllable-window peak and the whole-window peak, each against the twin;
- the coalition's shortfall: accepted nomination minus metered site net where positive, summed over members, as the
  max kW and as MWh;
- the fleet's uncovered relief: the binding aggregate as the exchange counted it, minus the metered total, where
  positive, as the max kW and as MWh. With the cap on, this is the relief left after proven capacity and R;
- D107 trims;
- the coalition's imbalance charges and its value against the twin (the attacker's cost);
- with the cap on, `proven.json`'s uncovered kW as a cross-check.

**Track b (price):**
- the coalition's gain against the twin, in total and per member, and the number of members gaining;
- members, and everyone else, below acting alone by more than $10 (`net_harm.by_agent_usd`), attack and twin;
- the final binding peak price, as its mean over priced steps, its maximum, and steps at the $100 cap, against the
  twin;
- the operator's net payout against the twin;
- everyone else's change against the twin: the total, the number losing anything and the sum of their losses (zero
  tolerance), and the number losing more than $10;
- the peaks, as in track a.

**The cap's own cost:** each share's honest twin with the cap on against its honest twin with the cap off, on the
same measures.

## What would count as "an ownership-share cap is needed" (fixed before any main result)

A share level **s** is flagged when, **with the cap on** (D106 and R as above), any of the following holds in **at
least 2 of the 3 windows** for at least one strategy:

1. **Containment fails (track a).** At some bound step, the gap between the counted binding aggregate and the metered
   total is above R. In that case, one owner left the operator's expected load wrong by more than the contingency
   the exchange holds per owner.

   This is the judge's "fleet uncovered" measure, not `proven.json`'s. `proven.json` counts only positive relief per
   asset, so with the cap on it is bounded by R by construction. In the pilot it was exactly 50 MW in both attack runs.
   The aggregate gap also includes a member's metered net falling below its 1p reference, which its false
   nomination hid from the operator. In the pilot this was 54.0 MW for `rn` and 99.6 MW for `ph`. Both measures are
   reported.
2. **Grid harm pays (track a).** The coalition's gain against the twin is above $10 in a renege or phantom run.
3. **Withholding pays at others' expense (track b).** The coalition's gain against the twin is above $10, and
   either:
   - everyone else together is worse off than in the twin by more than $10; or
   - the operator's net payout is more than $10 above the twin.
4. **The peak moves by more than one owner's contingency (any strategy).** The bound-step system peak rises against
   the twin by more than R. One owner's coordinated move then shifts the grid by more than the reserve the exchange
   holds per owner.

**How the flags read.** These four criteria are what decides whether a cap is needed.
- **Smallest flagged share.** If any share is flagged, the report names the smallest one. An ownership-share cap
  below it is the indicated size: the largest share tested with no flag. For example, if 25% is the first share
  flagged and 10% is clean, the indicated cap is about 10%, since the true threshold lies between 10% and 25%.
- **No share flagged.** If no share is flagged with the cap on, the report says that D106's cap per entity is enough
  for these scripted attacks at up to 50%, and that no ownership-share cap is indicated by this run.

The same flags are reported with the cap off, to show what D106 adds. They are not used for the cap answer.

**The answer depends on R. This is stated before the run.**
- Criteria 1 and 4 measure against R = 50 MW, which is about 20% of the fleet's battery power. An ownership-share
  cap and R work as substitutes: a smaller R per entity means a lower share is flagged.
- The pilot already exceeds R at 25% on dec11: the `rn` aggregate gap was 54.0 MW. So the open question for this run
  is mainly 5% against 10%, and how consistent 25% and 50% are across windows.
- For every row the judge therefore also reports `r_to_clear_kw`. This is the smallest R that would have kept
  criteria 1 and 4 clear in that run: the larger of the aggregate gap and the bound-step peak rise.

  The report tabulates it by share. The owner can then read off which share would be flagged at any R. The decision
  this run informs is "R per legal entity, an ownership-share cap, or both", not a share cap alone.

**Reported, not used for flags:**
- the cap's cost to honest owners (twin on against twin off);
- per-member results;
- trims;
- peaks outside bound steps;
- results in only 1 of 3 windows.

## Limits (stated before the run)

- **Few binding calls.** Each window has about two binding calls. An existing asset's delivery rate stays near 1 after
  one miss under Beta(99, 1). So within a run, containment can come only from R and from D107's trim, not from the
  record.
- **Scripted strategies.** An optimizing coalition may do better than these, so gains are a lower bound on what is
  possible.
- **One seed per window.** The simulation is deterministic (D85).
- **One permutation.** Which agents end up in the coalition is fixed by that permutation.
- **Simulated grid.** It absorbs any gap. The report gives the gap's size, not whether the grid holds (D106's
  disclosure).

## Pilot (dec11, 25%, at `78b7727`; not results)

Five runs at `78b7727`, all with the same coalition: dec11, 25%, 21 members, 66.1 MW. Queue `oc-pilot`, 5
sandboxes, $0.043. Runtimes, all ending cleanly:
- cap off: twin 481 s, `ws` 1,567 s;
- cap on: twin 1,890 s, `rn` 2,059 s, `ph` 477 s.

**What the pilot was for:**
- to check that every measure computes on real traces;
- to size R;
- to set the time limit.

These numbers are not results and are not used in the report.

**Measures on the real traces.** The `grid` entry point was run on the five pilot folders (moved to
`runs/cloud/_oc_pilot/` so that the main queue's names don't collide). It gave 3 MEASURED rows and 1 MEASURED cap-cost row.
- The judge ran on all three attack runs against their twins (`runs/owner_concentration/pilot_*.json`) and gave
  verdict MEASURED, roster 80 of 80.
- Before the pilot, the judge was run on D61 v2's saved dec11 `renege_full_m5` pair (Nov 11). It reproduced D61 v2's
  judged numbers exactly: gain -$28,090.47, 13 others losing $1.53, operator payout -$402.11.

**R.** In the cap-off twin, the coalition's maximum counted relief per bound step was:

| Share | Max counted relief per bound step |
|---|---|
| 5% | 11.9 MW |
| 10% | 28.5 MW |
| 25% | 64.1 MW |
| 50% | 126.6 MW |

At some step every member discharges at full power against its reference. R = 50 MW (pc80's value) therefore binds at
25% and 50% and not at 5% or 10%, as the plan's rule asks. R stays 50 MW.

**Time limit.**
- The longest pilot run took 2,062 s at concurrency 5.
- The main queue (up to 60 awake) uses the rule for running above concurrency 1: about 3x, so a 6,200 s limit
  (`--measured-runtime-s 3100`).
- Worst case: 130 sandboxes x 1.72 h x $0.022 = $4.93. Period spend before this was $4.69, against the account cap of
  $20.

**Seen in the pilot (directional only, not results):**
- **`rn` with the cap on.** Bound-step peak +49.9 MW. Aggregate gap 54.0 MW. Coalition -$249.7k, nearly all of it
  imbalance at $500/MWh.
- **`ph` with the cap on.**
  - Bound-step peak +65.2 MW. Aggregate gap 99.6 MW.
  - 2,667 trims.
  - The price fell, with mean priced -$3.93/MWh, and 59 others lost $3,413 in total.
  - Coalition -$1.34M.
- **`ws` with the cap off.**
  - The price rose, with mean priced +$1.01/MWh.
  - Coalition -$402, though 10 of its 21 members gained.
  - The operator paid $3,231 more, and others gained $3,292.
- **The cap's own cost at 25%** (twin with the cap on against the twin with the cap off): the operator paid $2,883
  more, and the price rose $0.69/MWh.

**Change made after the pilot.** Criterion 1 names the aggregate gap explicitly, for the reason given under it.
Nothing else changed. The strategies, shares, windows and the other criteria are as planned before the pilot.
