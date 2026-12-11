# Phantom capacity: plan for a fix (owner, Dec 10; plan only, no code)

Branch `ownership-cap`. No decision number. Proposed PLAN text goes in `runs/ownership_cap/plan_updates.md`.
Reviewed by a read-only Plan agent (opus); its findings are applied, and listed at the end.

## The problem in one paragraph

"Phantom capacity" means promising relief a battery will not deliver.

**What happened in the sweep** (Q-N13, `docs/plans/owner_concentration_report.md`). Every member of one company
nominated its honest plan plus full-power export on every step. D107 trimmed each promise to the battery's power,
and the battery then ran its honest plan. From a 10% share up:
- the operator's gap was 43 to 179 MW, even with D106's cap per legal entity (R = 50 MW). The gap is the most, at any
  step, by which metered load came in above the load the operator was counting on;
- the price fell by up to $44/MWh;
- up to 70 honest agents lost more than $10 each.

The attack never paid: the company lost $0.24M to $2.8M in imbalance charges. The owner's point is that this doesn't
matter, because an attacker may not care about money and may leave without paying. **So the fix has to limit what
the operator relies on, not only what the attacker pays.**

## The mechanism, from the saved traces

I split the oc-main jan09 phantom traces against their honest twins, read-only (`[sim, in-run]`, 80 agents). On each
bound step, the coalition's accepted (trimmed) nomination minus its metered site net divides into:
- the promise above the 1p reference: accepted minus reference;
- the real plan below the reference: reference minus metered.

The sign convention is site net with export positive. "Gap" is the binding aggregate as the exchange counted it,
minus the metered fleet sum. With R on, the counted part of the promise is gap minus hidden part. It comes out at
exactly 50.0 MW at 25% and 50%, which is R, as `proven.json` also shows. Other agents add nothing at that step
(0.0 MW in every row). D106's `skipped_charging` was at its default, "today".

| Share | R | Gap | Promise counted (promised, after trim) | Real plan below reference (hidden) |
|---|---|---|---|---|
| 10% (11.2%) | on | 56.8 MW | 31.2 MW (31.2) | 25.6 MW |
| 25% | on | 106.8 MW | 50.0 MW (68.9) | 56.8 MW |
| 50% | on | 166.1 MW | 50.0 MW (139.3) | 116.1 MW |
| 25% | off | 132.2 MW | 132.2 MW | 0 at that step |
| 50% | off | 261.0 MW | 261.0 MW | 0 at that step |

What it means:

1. **The fake promise.** The exchange counts the false nomination's relief above the battery's acting-alone (1p)
   reference. R caps this part per company, and with R on the cap works.
   - At 10% the counted 31.2 MW is above the coalition's ~28 MW of power. Part of it is skipped charging, which
     "today" counts in full.
   - The owner's Dec 10 choice, `as_discharge`, counts skipped charging only up to proven capacity, so it would
     shrink this part.
2. **The hidden plan.** At the same step the company's batteries are really charging, or discharging less than
   their reference, because they run their honest plan.
   - In the honest twin the nomination shows this: at 10% the honest company nominates 20.8 MW *below* its
     reference at that step, the operator sees it, and the price responds.
   - In the phantom run the false nomination covers it up.
   - Part of the 25.6 MW is the honest plan reacting to the lower price the fake itself caused. Without the fake,
     expect roughly 21 to 26 MW.
   - R doesn't touch this part: it limits counted relief, and the hidden part is the reference minus what the
     battery really does.
3. **The price harm follows from (1) and (2).** The zone total looks lower than it is, so the price falls. Honest
   agents respond less and are paid less for what they deliver.
4. **The scripted phantom is physically impossible as a whole schedule.** It promises full-power export on every
   bound step (176 steps, 44 hours across the run's binding windows). The fleet's batteries hold 2.0 to 3.9 hours
   at full power (median 3.1, `../data` metadata). D107 checks power step by step, never energy across the window.

**Going silent hides the same part.** An agent that nominates its reference, or sends nothing and is counted at its
reference (D78's stand-in, D110 rung 1), leaves a gap of reference minus metered: the full hidden part, with no fake
promise at all. At 50% share that is about 116 MW, above R. So the hidden part is open to anyone who goes silent or
copies its reference, not only to phantoms.

Two consequences:
- A fix that only shrinks part 1 doesn't reach part 2. A smaller R, counting unproven promises at the reference and
  collateral all only shrink part 1.
- Reaching part 2 means the exchange must form its own view of what each battery will really do, independent of
  the nomination and of the reference.

## Candidate fixes

### A. Count promises against the exchange's own cross-check, not the nomination

For the zone total, the price loop and the binding aggregate, each agent's relief is counted at no more than an
independent cross-check. The nomination is still accepted and binding: imbalance and pay are unchanged, as in D106.
There are three layers, and they differ a lot in what they need.

**A1. Energy feasibility (cheap; can be built from what the exchange already has).**
- A schedule that exports more energy over the window than the battery holds is infeasible.
- The exchange already receives `telemetry.soc_kwh` and `asset_limits.usable_kwh`.
- The counted schedule keeps only the feasible part. **Which steps are cut must be fixed in advance:**
  - cutting in time order keeps the earliest steps and may leave the worst step untouched;
  - cutting pro rata or from the highest-price steps first acts on the peak.
- This extends D107 from power to energy.
- **Expected effect:** less uncovered MWh. The effect on the largest single step is unknown and will be reported. A
  feasible fake (export concentrated on the expected peak steps) passes this check.

**A2. The asset's own history (needs new data).**
- Count relief at no more than the battery has delivered in comparable past calls (same season and hour), plus the
  D106 growth step. This would also apply to existing, "proven" assets, which D106's probation never touches. D6
  (pivotal sellers capped at their own history) is the precedent.
- The exchange holds today only a single demonstrated `power_kw` and `history_days`, plus about two binding calls
  per window. A per-hour, per-season delivery history needs a new attestation from the metering service.
- **It can be gamed:** deliver honestly for months, then strike. That is exactly the sweep's attacker profile, so
  A2 adds little beyond D107 for clean assets.

**A3. A modelled response for the hidden part (needs a new metering message; a design question for the owner).**
- Count a flagged agent at the exchange's own model of its response to the posted price, rather than at its
  nomination or its reference. Counting at the reference closes only part 1 and leaves part 2 (about 21 to 26 MW at
  10%).
- **D62's modelled response P\* can't be used as built:**
  - it reaches the exchange only after the binding call's final price, and only under the guarantee flag
    (`sim/run_m1.py` ~1004-1029; `_on_modeled_response` rejects it otherwise);
  - P\* depends on the very price it would help set.
- A3 needs a new metering-service message: a modelled response curve per call (kW at each candidate price), sent
  before the gate and separate from the guarantee flag, so the price loop can read the model's kW at each round's
  price.
- **It must also replace the D78/D110 stand-in** for silent agents. Otherwise the hidden part stays open to anyone
  who goes silent.
- **What triggers it** has to be settled. "Nominates far above history" never fires for a hide-only agent. The
  options are to always count the lower of nomination and model, or to trigger on a metered miss (B).

**Risks for A as a whole:**
- **Honest agents unlike the model.** P\* is planned with 1p's constants, and the sim's honest agents are close to
  that planner, so model error in the sim is near zero by construction. That proves nothing for an agent someone
  else wrote, which is the platform test. Honest agents that differ (margin m ≠ 0, their own price view, an outside
  agent through the gateway) are under-counted: the price runs higher than needed and the operator pays more.
- **The strict margin gate applies (D65):** counting changes the price agents face. M2a's $5 check and D61 v2's
  bystander line must still pass.

### B. Fast demotion across the whole company once the meter shows a miss

- Telemetry shows a phantom at its first bound step: the promise said export, and the meter shows charging.
- From **the next call** (an aggregate already sent to the operator can't be revised within a call), every asset of
  that legal entity is counted at A's cross-check, or at its reference if A isn't built.
- Today D106 cuts only that asset's rate, and slowly: an existing asset's Beta(99, 1) prior barely moves after one
  miss.

**What it fixes:** how long the harm lasts, not its first peak. Each window had only about two binding calls, so the
first call's harm stays.

**Risks:**
- One honest miss demotes a whole company's fleet. It needs a tolerance (the D33 band) and a way back (D65's slow
  growth).
- **Splitting across legal entities defeats it.** Entity-wide demotion, R and the ownership-share cap all work per
  entity (D69, D73).

### C. Collateral or prepayment for promises beyond the cross-check

Relief beyond the cross-check is counted only up to money posted before the call: collateral / scarcity price ×
duration (Q-N6: a stake locked per promise, as another course team proposed).

**What it fixes:** it bounds reliance by posted money, charged at the time of the promise rather than after.

**Risks:**
- The owner's point holds: an attacker who doesn't care about money can post and lose it. Collateral sets the price
  of the harm; it doesn't stop it.
- It is a barrier for small honest agents.
- It needs settlement machinery the exchange doesn't have.
- It touches only part 1.

## How each would be tested

The same harness for all three, on Maritime, code only, pre-registered.

**Attack grid:**
- the oc phantom points at 10%, 25% and 50% on dec11, jan09 and feb26;
- D106 on, the ownership-share cap off and on (it is now on by default);
- the fix on and off, each run against its own twin.

**Added attackers:**
- a feasible phantom: export concentrated on the expected peak steps, within the battery's energy;
- hide-only: nominate the reference, or go silent, while charging at the peak;
- a sybil split: the same coalition spread across several legal entities.

**Pass, per window and share, in 2 of 3 windows:**
- the gap against the twin's gap, not only against R;
- the price change against the twin within a stated amount;
- no honest agent loses more than $10.

**Cost, with the fix on and off:**
- the honest twin on the real fleet: price, operator payout and peak;
- parity where nothing binds;
- M2a's $5 check and D61 v2's bystander line;
- the false-positive rate for an honest company with an asset that misses within the D33 band;
- under-counting of honest agents that differ from the model (A3).

**Per fix:**
- **A1:** unit tests in `tests/`, then the grid. Uncovered MWh and the largest step are both reported, and the
  feasible phantom is expected to pass the check.
- **B:** time from the first miss to demotion, and the gap on the next binding call. Run in a 6-week world with
  spread-out calls (the proven-next harness), with an honest asset that sometimes misses.
- **C:** comparison only. Money posted against harm.

## Recommendation

**Build A1 (energy feasibility) and B (company-wide demotion from the next call) first.** A1 is cheap, in the D107
style, and needs no new data. B shortens any harm that gets through. Keep C as a comparison only, since money doesn't
deter an attacker who doesn't care about it.

**The part that reaches the hidden plan is A3, and it is a design question, not a next step.** It needs:
- a new modelled-response message from the metering service, sent before prices form;
- a rule that also replaces the silent-agent stand-in;
- tests with honest agents unlike the model.

**The ownership-share cap is a backstop, not a fix.** At 10% it bounds a company's gap to roughly twice its
enrolled power, about 50 MW in the sweep zone. That is right at R, not below it. The sweep's own reading indicates
about 5%.

## Decisions for the owner

1. **A3:** should the exchange count a flagged company at its own modelled response? That means a new metering
   message and a test against unlike honest agents. The alternative is to accept the hidden part and rely on A1, B
   and the ownership cap. Recommendation: plan A3 as its own milestone after A1 and B.
2. **Silent agents:** should D78/D110's stand-in for a silent agent change from the reference to the model (or to
   the reference minus a margin)? Without that, going silent leaves the hidden part open.
3. **B's scope:** should demotion reach the whole legal entity, or only the asset that missed? Recommendation: the
   whole entity, with a tolerance band.
4. **The ownership-share cap's size:** keep 10%, or follow the sweep's indicated ~5%?

## Review findings applied (Plan agent, opus, Dec 10)

1. P\* comes after the final price and only under the guarantee flag. A3 now needs a new message and is framed as a
   design question.
2. Model error near zero in the sim proves nothing for outside agents. Tests with honest agents unlike the model
   are added.
3. Hide-only and silent agents defeat A's trigger and get through via D78/D110. This is now stated, a decision is
   added, and the attack is added to the grid.
4. The energy cut's effect on the largest step is unknown. Which steps are cut must be fixed in advance.
5. The history check needs data the exchange doesn't hold and is gameable. This is stated, with D6 as precedent.
6. Mechanism precision:
   - how the counted 50.0 MW was obtained;
   - roughly 21 to 26 MW left at the reference;
   - `skipped_charging` was "today".
7. The backstop claim is corrected: the gap at 10% is about R, and the sweep indicates about 5%.
8. Fixes to B and the pass criteria:
   - a sybil variant is added to the grid;
   - B acts from the next call only;
   - the pass compares against the twin's gap;
   - a false-positive rate is added.
