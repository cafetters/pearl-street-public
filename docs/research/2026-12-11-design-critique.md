# Design critique: do we still agree with the platform's key choices? (Dec 11, 2026)

*Written Dec 10-11 on branch `design-review`, from `origin/main` at `8449bf4`. Docs only. No simulation was run and
no LLM was called. The owner asked (Dec 10): "Don't be afraid to question key decisions we've already made. Maybe our
entire platform relies on something we actually don't agree with anymore."*

**How to read this.** Each section takes one key choice and asks five things: what we assumed, what the evidence now
says, what breaks if the assumption is wrong, how real markets do it, and a verdict (**keep**, **revisit** or **at
risk**). The ranked list of what to revisit is at the end. All dollar and MW figures are simulated, on Engie's
semi-synthetic dataset (or on our made-up synthetic grid where said), and each one names the file it comes from.
Facts about real markets are marked **[checked]** with a source when I read the source for this note, and
**[not checked]** when they come from memory.

## Glossary

| Term | Meaning |
|---|---|
| Arm C, price mode | Today's clearing (decision D53). Over up to 30 rounds before each deadline, the exchange publishes a peak price per 15-minute step. Agents re-plan against it and re-send their planned schedules ("nominations"). There are no offers or bids |
| Arm A | The earlier clearing: needs, offers with a price floor, awards. Lost the head-to-head to arm C on Oct 26-27 |
| 1p, rule 1p | The settlement reference (decision D56). The exchange computes a selfish battery schedule for each asset at each binding deadline. An agent is charged the peak price on its metered net load and refunded the same price on that reference. So it is paid only for what it did differently from acting alone |
| Acting alone | The same agent's result with no Pearl Street: our planner's selfish schedule against day-ahead prices |
| No net harm | Section 1 of the plan: no honest participant ends below acting alone (within the larger of 1% or $10), no bystander's bill rises, attackers don't harm honest agents |
| Imbalance | A charge on metered net load that deviates from the binding nomination by more than a free band of max(5% of battery power, 50 kW) per step (decision D33). Price: the config key `price_cap_usd_mwh`, 500 $/MWh in every arm C config, a placeholder |
| Peak price cap | A separate key, `peak_price_cap_usd_mwh`, 100 $/MWh (decision D54, a placeholder for the operator's avoided cost) |
| m, the margin | Our reference agents respond to the peak price only beyond m $/MWh. m = 0 means no margin; $5 is today's "normal" posture |
| Silent-agent rule | Decision D78 (kept by the owner Dec 10): a step with no accepted nomination counts as the agent nominating its 1p reference, for prices and for imbalance |
| Proven capacity | Decision D106: how much of an asset's promised relief the exchange counts on, learned from its delivery record. Built, off by default |
| Gap share | Share of the gap between selfish agents' peak and the perfect-foresight ceiling that a run closes |
| Firm when called | Share of promised (binding) energy the meter shows delivered within the free band |

---

## 1. Price mode with re-planning every round (arm C, decision D53)

**What we assumed.** A published price, updated over rounds, leads agents that each plan selfishly to the system
optimum (the textbook result that a price can decentralize a convex optimum, Appendix A of the plan). The loop
settles within 30 rounds. Non-binding rounds are harmless. And agents will re-plan smoothly every round.

**What the evidence says.**
- It works far better than the offer design it replaced: gap share 73.6% against 2.5% on Jan 2-3, and 96.8% against
  -0.9% on Jan 12-13, both at 100 MW of headroom (plan, M2a status and D53).
- It rarely settles. In the head-to-head only 3 of 8 feasible gates converged within 30 rounds (plan, M2a). At 80,
  400 and 800 agents **no gate met the stop rule**. The final dual residual grows from 3-14 to 21-126 $/MWh, and the
  final excess reaches 25.8 MW at 800 agents (`docs/plans/fleet_scale_report.md`). So the "settled price" is the
  round-30 value, not an equilibrium. The system result per agent hardly moves (gap share 96.1%, 96.1%, 95.8%), which
  is the good news.
- It has only been run with identical agents (our planner). Decision D63 lists this as a known gap; the fleet-scale
  runs copy the same 80 agents.
- Outside agents don't behave like our planner. The free-hand honest LLM agent left its battery idle through its whole
  fourth run, and earlier runs lost $829, $8,433 and $2,180 against their code twins (plan, M4 status). The daily
  settings agents leave "normal" after two losing days (`daily-settings` branch). A price loop that assumes everyone
  re-plans every round has not met an agent that doesn't.
- Non-binding rounds are a free signalling channel (decision D61 says so). Lying in rounds moved the peak at most
  0.14 MW (plan, M4 REP runs), which is reassuring for single liars. Each round pause also costs an outside LLM agent a
  turn (open question Q-N17).
- With unreachable targets the price runs to its cap, and the operator pays $477k to $585k at a 500 $/MWh cap (plan,
  M2a). The 100 $/MWh cap (D54) fixed the bill, not the loop.
- The zone version (decision D99) does not converge on the synthetic grid; three fixes together nearly do
  (`docs/research/2026-12-10-d99-option-b.md`, open question Q-N19).

**What breaks if it's wrong.** If real agents re-plan slowly, partly or not at all, the price is formed by the
silent-agent stand-ins and the most responsive agents. Convergence gets worse with heterogeneity, which we have
never tested. Run time grows with agents × rounds (0.07 s per agent-round; 2.1 h for an 800-agent window).

**How real markets do it.**
- US wholesale markets (PJM, CAISO, MISO) clear the day-ahead market once, on offers, with no rounds. Demand response
  bids into that market like supply [not checked].
- Iterative price discovery exists mainly in forward procurement: ISO-NE's Forward Capacity Auction used a descending
  clock with rounds [not checked]. That is one auction a year, not one per day.
- The European local flexibility platforms are offer-based and continuous. GOPACS takes location-tagged buy and sell
  orders on intraday platforms (ETPA, EPEX SPOT) and pays the spread of a matched pair; it is pay-as-bid
  [checked: JRC 2022, *Local Electricity Flexibility Markets in Europe*; gopacs.eu]. NODES runs an anonymous order
  book, with a continuous pay-as-bid short-term market and availability products [checked: NODES API docs; INESC TEC
  review 2024].
- Transactive-energy pilots that used prices also took bids, generated from each device's preferences [not checked].

**Verdict: revisit.** Keep price mode as the system-peak clearing for our reference agents; it is the best result
we have. But treat "agents re-plan every round" as a property of our agents, not of the platform. Report the
round-30 gap honestly. Test one alternative that removes rounds: agents send a response curve once and the exchange
clears it (section 10).

## 2. Settlement on an exchange-computed acting-alone schedule (rule 1p, decision D56)

**What we assumed.** Our planner's selfish schedule is each agent's counterfactual. Nothing the agent sends during
the run enters it, so it can't be gamed during the run. Settling against it pays only for relief.

**What the evidence says.**
- It does what it was chosen for: settlement-caused harm $0 in all 14 primary cells and the confirmation test; within
  $26 per agent of a selfish-run oracle in the selection cells (plan, D56). Every alternative tested was worse: the
  recorded schedule, the budget-balanced rules, relief-increment settlement and the frozen-reference reading
  (`docs/research/2026-11-06-literature-mapping.md`, section 1).
- It is not each agent's counterfactual. Its planner assumes 0.95 one-way efficiency where the synthetic batteries
  have 0.92 (Q-N19), and it plans like our LP. Decision D63 already says 1p is a true counterfactual "only if that
  agent plans like our LP".
- An agent can't see it unless told. The honest outside agent paid $2,118 on 96 silent steps against a reference it
  couldn't see (plan, D78). The reference notice (merged Dec 10, on by default) fixes the visibility.
- It needed a long tail of rules: declarations entering the reference, the void rule and its widening, feasibility
  checks on filing, late registration (decisions D77 and D80 to D87). The three misdeclaration gains in the first
  attack round (+$88, +$193, +$218) all came from the reference (plan, D87).
- **A hidden perfect-information assumption.** 1p is computed from the *recorded* site net without the battery
  (plan, D56; and `docs/plans/agent_forecast_error_plan.md` on the `agent-forecast-error` branch: "every metering and
  exchange input ... the 1p reference ... still comes from the recorded arrays"). Before the deadline, a real exchange
  can't know a site's load and solar for the coming day. For the refund after the fact that is defensible (an ex post
  baseline). But the silent-agent rule uses the same reference *inside* the price rounds, and the reference notice
  sends it to the agent *before* the deadline. (Inference, not checked in code.) Under the new forecast-error setting,
  the notice may tell an agent things about its own true load that its forecast doesn't, and the price loop counts
  quiet agents at a schedule built on load nobody could know yet.

**What breaks if it's wrong.** An outside agent with a different battery model, a different price view or different
costs is settled against a schedule it would never have run. It can be "harmed" by settlement even if it delivers
exactly what it nominated. The reference's inputs (state of charge at the start, usable energy farmed into metered
history) remain attack surfaces that have never been tested (see the dropped-items audit).

**How real markets do it.**
- US demand response uses statistical baselines from the site's own history. CAISO's default is "10 in 10": the
  average of the last 10 similar non-event days, with a same-day adjustment capped at ±20%. Behind-the-meter
  generation, storage included, can instead be measured by its own meter against a baseline of that meter (Meter
  Generator Output) [checked: CAISO BPM for Demand Response v10-v12].
- PJM refuses to settle reductions "that would have occurred without PJM dispatch" or that are "normal operations"
  [checked: PJM Manual 11, rev. 135]. That is 1p's purpose, achieved by rules and audit, not by a model.
- GB distribution flexibility (the ENA standard agreement) allows a **nominated baseline**. The provider submits a
  schedule day-ahead by noon. The DSO checks its accuracy against the meter in periods with no dispatch, and acts if
  accuracy is below 80% in a month [checked: ENA Flexibility Services Standard Framework Agreement v2.1].
- No market I found uses a baseline computed by optimizing the participant's asset with the operator's own model.

**Verdict: revisit (keep as the default for now).** 1p is the best rule we tested, and settlement-caused harm $0 is
a real result. But it rests on our model and, in the simulation, on perfect knowledge of load. Two checks are worth
doing. (1) Compute 1p from the same forecast information an exchange could have, and see what that does to
settlement-caused harm under forecast error. (2) Compare it offline with an ENA-style nominated baseline (the agent's
own first nomination, with an accuracy check) on saved traces.

## 3. Imbalance at a $500/MWh placeholder with a 5% band (decision D33, price from `price_cap_usd_mwh`)

**What we assumed.** The free band covers honest forecast error. A steep symmetric charge makes fake nominations
expensive. Honest agents rarely leave the band. The 500 is a placeholder until the avoided-cost question (Q-N1) is
answered.

**What the evidence says.** This is the result that changes the most.
- **Honest forecast error swamps everything.** With day-ahead error on each agent's own load and solar (Dec 10,
  40 runs, `agent_forecast_error_prereg.md` on the `agent-forecast-error` branch, results section):

  | Noise level | Firm when called, by count / by energy | Imbalance beyond band | Harmed agent-runs | Net harm |
  |---|---|---|---|---|
  | none | 1.000 / 1.000 | 0 | 0 of 320 | $0 |
  | low (best case) | 0.653 / 0.274 | 7,342 MWh ($3.67M) | 856 of 960 | $3.53M |
  | mid (good day-ahead) | 0.545 / 0.177 | 17,081 MWh ($8.54M) | 910 of 960 | $8.28M |
  | high (about typical) | 0.482 / 0.129 | 32,286 MWh ($16.14M) | 936 of 960 | $15.76M |

  The noisy rows are totals over 12 runs per level (4 windows × 3 seeds, 80 agents each, so 960 agent-runs); the
  no-noise row is 4 runs.

  Almost all of the harm is imbalance. Data-center sites reach only 0.14 by count even at the low level, because their
  band (5% of *battery* power) is a sliver of their site load. Peak relief barely moves (121 MW without noise, 117 to
  124 MW with it).

  Compare the money on offer. Per 80-agent window, the low (best-case) level gives about $306k of imbalance and about
  $294k of net harm ($3.67M and $3.53M over 12 runs). Operators paid about $4k to $15k per window in the 100 MW head-to-head
  cells (plan, M2a) and about $11k on Jan 12-13 in the fleet-scale run, all without noise. The agents that failed the
  horizon test earned only $0.36 to $0.50 per MWh shifted from responding (plan, D58's site diagnostic).
- **Most of our attack results lean on the same price.** In the owner-concentration sweep the coalitions lost $32k to
  $2.8M, "almost all of the loss is imbalance charged at $500/MWh" (`docs/plans/owner_concentration_report.md`). The
  sybils in the proven-capacity run lost about $10.3M "the same with proven capacity off": "the imbalance settlement
  already makes the lie expensive" (`docs/plans/proven_next_report.md`, finding 5).
- **It is symmetric.** The charge is on |metered minus nominated| beyond the band (`exchange/core.py`, the imbalance
  path), so an agent that delivers *more* relief than promised also pays $500/MWh.
- **The band is per agent.** max(5% × P, 50 kW) per agent means splitting one site into several agents multiplies its
  free band. The Nov 6 literature mapping recommended a test (its item 5); it was never run.
- **Attackers may not pay.** Owner, Dec 10 (Q-N6): an attacker out to harm the grid may leave before the charges are
  collected.
- The restated M2a gate (decision D75, set after the results and disclosed) says forecast-error harm is acceptable
  and settlement-caused harm is not. Imbalance on honest forecast error fits neither bucket, and the platform sets
  its price.

**What breaks if it's wrong.** The no-net-harm promise, firm when called, and the honest/attacker separation all
fail together once agents forecast like real sites. No honest fleet would accept about $300k of imbalance exposure per
window (best-case forecasts) for a pot of $4k to $15k. And if the price is lowered, every "the attack never paid" line has to be rechecked.

**How real markets do it.**
- US two-settlement markets settle deviations from the day-ahead schedule at the real-time price, not at a fixed
  penalty [not checked here; standard design]. Deviating in the helpful direction earns money.
- GB settles imbalance at a single cash-out price for both directions [not checked here].
- GB distribution flexibility does not charge for imbalance at all. Pay = utilisation fee × delivered energy (capped
  at the accepted capacity). Under-delivery beyond a 5% grace cuts the payment by 3% per 1% short, down to zero.
  **Over-delivery is not paid but not penalized.** Repeated delivery below 60% over two months is a service failure
  that can end the contract [checked: ENA Standard Agreement v3.0 and v2.1; NGED Procurement Statement 2026-27]. The
  worst outcome is losing the payment and the contract, not an open-ended charge.
- GB's Capacity Market handles unproven demand response with posted collateral: £6,500/MW for unproven demand-side
  response from 2026, released after a passed test [checked: Electricity Capacity (Amendment) Regulations 2026,
  explanatory memorandum]. NODES imposes penalties when offered and delivered flexibility differ [checked: INESC TEC
  review 2024; amounts not checked].

**Verdict: at risk.** This is the decision the owner may no longer agree with. A placeholder chosen in October to make
fake nominations costly now decides whether honest agents are harmed, whether attacks pay, and what "firm" means.
The `forecast-fix` branch (imbalance at the real-time price or a floor above it, plus a battery that follows its
nomination in real time) is built with 97 configs, **not yet run**. Part of the forecast-error result is an
agent-design gap (today's agent never follows its nomination in real time), and that branch tests exactly that.

## 4. Silent agents counted at their reference (decision D78, on by default since Dec 9)

**What we assumed.** A missing nomination must count as something, or one quiet agent freezes the zone's price
(decision D64, and the HW9 finding). Counting it as the 1p reference also stops "go silent, then deviate for free".

**What the evidence says.**
- The price-freeze fix is sound and needed. With it off, one silent agent froze the price and left two honest agents
  below their twins (plan, decision D105 on red-team configs and D109 on the default). Decision D110 extends the "always count something" rule to every sum.
- The *charge* part is harsher than it looks. A silent agent owes imbalance on any deviation beyond the band from a
  schedule it didn't choose, at $500/MWh. The honest outside agent's whole loss in its third run was this ($2,118 on
  96 silent steps; plan, M4). The reference notice (Dec 10) makes the schedule visible. It doesn't change the
  forecast-error exposure: an agent that is silent and misses its load forecast is charged against our planner's
  schedule built on its true load.
- The owner kept the rule on Dec 10 and logged an appeal idea (Q-N14) and the real-or-fake outage question (Q-N15).

**What breaks if it's wrong.** Technical failures (a lost connection, a malformed message, a missed pause deadline)
turn directly into imbalance bills. Outside agents with flaky connections become net-harmed participants.

**How real markets do it.** In US day-ahead markets, a resource with no bid gets no schedule. It is not assigned a
modelled one, and its real-time energy settles at the real-time price [not checked]. In GB distribution flexibility,
an unavailable unit gets no availability payment for that period, and missing notifications count toward service
failure [checked: ENA Standard Agreement v3.0, 5.3.6 and 8.5]. No market I found assigns a silent participant a
modelled schedule and charges it a penalty for deviating from it.

**Verdict: keep for the sums, revisit the charge.** Counting quiet agents in the price loop (decision D110) should
stay. Charging them $500/MWh against a model schedule should be revisited along with section 3. **The best
counter-argument:** decision D64 refused a daily opt-out because an agent could skip, after seeing the day's prices,
exactly the days its reference would cost it. That is adverse selection, and the operator pays. Any softer rule
must keep that door shut, for example by letting a silent agent forfeit the peak payment for the day without being
charged imbalance against the model.

## 5. Proven capacity (decision D106; built, off by default)

**What we assumed.** The risk from a false promise is reliance: the operator counts on relief that never arrives. So
the exchange should count each asset's relief at its demonstrated delivery rate, start newcomers small, and cap how
much it counts per owner (R) and per zone.

**What the evidence says.**
- No operating point has been chosen after two sweeps (`docs/plans/proven_capacity_experiment_report.md`,
  `docs/plans/proven_next_report.md`).
- The zone limit cut the sybils' undelivered energy by 88%, but made the in-call peak about 106 MW worse when ten
  honest 20 MW newcomers arrived (proven-next findings 2 and 4).
- Imbalance, not proven capacity, is what made the sybils lose money (finding 5).
- Forgiveness happens only by dilution. A newcomer that missed 4 of 22 calls never climbed back within 42 days
  (finding 6).
- Per owner: the cap held reneging to R, but phantom capacity left a gap of 2 to 3.5 times R. The reason is that a
  false nomination also hides the owner's real plan. At a 50% share, the cap made withholding pay *more*
  (`owner_concentration_report.md`). The ownership-share cap the owner then asked for is on an unmerged branch
  (`ownership-cap`). Its own re-run (jan09 only, per its commit messages) reports that the gap stays at about R
  (phantom 43-50 MW, renege 17-24 MW) at every share. Phantom capacity's price harm to others is unchanged, and
  withholding at 50% is recorded as unsettled.
- Each test window has about two binding calls, so "learning from the delivery record" barely gets a chance.
  Firm-when-called is 1.000 "by construction" in the sweeps (plan, D106).

**What breaks if it's wrong.** A slow-learning record is either too slow to stop a coordinated one-off attack or too
harsh on honest newcomers. We have evidence of both.

**How real markets do it.** They prove capacity *before* relying on it, by testing, and cover the risk with money.
GB's Capacity Market requires unproven demand response to post £6,500/MW of collateral until it passes a test. Every
capacity provider must show its obligation on three "Satisfactory Performance Days" each winter, or its payments are
suspended [checked: Capacity Market Rules 13.4; 2026 amendment regulations; Ofgem 2025-26 annual report]. GB
distribution flexibility prequalifies assets and cuts pay for under-delivery [checked: ENA agreement].

**Verdict: revisit.** Keep the "reliance, not missing MW" framing. But consider replacing the slow learning with what
markets use: a test at registration (one short scheduled delivery), collateral for untested promises (Q-N6), and the
ownership-share cap. Then use the record for derating, not for the first line of defense.

## 6. The LLM never writes numbers; a posture menu (decisions D12 and D59, values in D92)

**What we assumed.** An LLM adds value as a strategy picker inside code-set limits, and code writes every number, so
the LLM can't break a rule.

**What the evidence says.**
- The safety rule held: no LLM run broke an exchange rule.
- The value claim has not been shown (headline claim 2, "LLM earns its keep"). In the 10-day single-agent test, two of
  three models chose "normal" all 10 days, matching the fixed-rule control, and no model chose "bold" (plan, M4).
- The menu is in effect three margins ($0, $5, $10). The settings agent on `daily-settings` leaves "normal" right after
  two losing days in 9 of 9 runs. Haiku sat out most days because of one line of prompt wording, not because of
  market conditions (`daily-settings` and `ds-p3n` branches).
- When an LLM did write numbers through the public tools (the free-hand agent), it never beat its code twin; it lost
  $32 to $8,433.
- LLM cost is trivial: $0.053 for three 10-day runs (plan, M4).
- Open question Q-N7 predicted this: a good mechanism shrinks the edge of a clever bidder.

**What breaks if it's wrong.** Nothing in the platform. The risk is to the story: claim 2 may be a tie or a loss.

**How real markets do it.** Commercial battery bidding is algorithmic optimization, with humans setting risk
parameters [not checked]. That is our D59 design, with the human replaced by an LLM.

**Verdict: keep the rule, revisit the claim.** "Code writes the numbers" is sound and matches practice. Say plainly
that in a price-taking market the LLM adds little as a strategist. Its real role is the outside-agent interface: an
LLM reading SKILL.md and acting through the gateway, which is where our failures (silent steps, wrong array lengths)
actually came from.

## 7. The yardstick: no one worse off than acting alone

**What we assumed.** Each participant's acting-alone result is well defined. The platform can promise that no honest
participant ends below it, within max(1%, $10).

**What the evidence says.**
- The plain version has failed whenever forecasts weren't perfect. The day-ahead vs real-time gap left 13 agents
  harmed ($6,818) on Jan 12-13, and 16% of agents at every fleet size (`fleet_scale_report.md`). M2a passed only
  under a gate restated after the results (D75, disclosed). The sealed holdout failed in both halves, one agent each:
  $11.14 short under the max rule with no margin (dec09), and $11.83 short under 1p at $5 (nov11), against a $10
  tolerance (plan, change log Nov 5).
- With forecast error, 856 to 936 of 960 agent-runs are harmed (section 3).
- The Nov 6 literature mapping recommended stating the promise as interim, against the modelled plan (its item 2:
  "ex post individual rationality under forecast error can't be promised"). Plan sections 1 and 8, and
  `docs/results.md`, still state it without that qualifier.
- For an outside agent, "acting alone" is our planner's guess at its counterfactual (decision D63's known gap).

**What breaks if it's wrong.** The headline promise can't be met by any design once forecasts are real, so every
result has to be read through a restated gate. That invites the charge that gates are moved after results (decisions
D72, D75, D88 and D91 were all set after a result, each disclosed).

**How real markets do it.** No market promises that a participant ends no worse than acting alone. They promise
something narrower that they can keep:
- participation is voluntary and you are paid at least your own offer;
- if you follow the operator's instruction, you are made whole relative to your own bid costs. CAISO's bid cost
  recovery "ensure[s] that resources that are committed by the ISO or dispatched out-of-merit by the ISO do not incur
  losses as a result of following ISO commitment and dispatch instructions", and explicitly not losses from a derate
  or from dispatch consistent with the resource's own offers [checked: CAISO Market Surveillance Committee,
  *Storage Resource Bid Cost Recovery Rules*, Jul 30 2024; CAISO tariff section 11.8].

That make-whole promise needs offers (section 10).

**Verdict: revisit.** Split the promise in two, as decision D63 already flagged: (1) a **platform promise** the
exchange can keep for any agent ("settlement itself never puts you below acting alone"; "bystanders' bills don't
rise"; "one liar doesn't push you below acting alone"); and (2) a **reference-agent result**, reported, not promised,
that includes forecast error. Write it in the decision log before the next pre-registration.

## 8. Every result before Dec 10 used perfect own-load forecasts

**What we assumed.** Honest agents plan on load and solar forecasts equal to the recorded series. Decision D85 judged
the attacks across windows instead of seeds "until a forecast-noise model exists" (the simulation was deterministic).

**What the evidence says.** See section 3. The forecast-error model now exists, so D85's trigger has fired. Results
that were all computed at zero noise:
- M2a's pass;
- M3's pass (35 pass, 5 not exercised, 0 fail);
- M5's firm-when-called rate of 1.000;
- the owner-concentration sweep;
- both proven-capacity sweeps;
- the fleet-scale runs.

The M5 note on `m5-firm` already says 1.000 "is close to automatic".

**What breaks if it's wrong.** Already broken: every "honest agents are not harmed" line is conditional on perfect
forecasts. Attack results are probably more robust, because attacker gain is measured against an honest twin with
the same noise. That still has to be shown.

**How real markets do it.** Aggregators pool sites, update forecasts within the day, and use batteries to follow
their position. Markets give statistical resources looser terms: GB distribution flexibility uses a 5% grace and
payment reductions, not penalties [checked: ENA agreement]. Decision D36 (firmness levels for uncertain resources, a
band that scales with variability) proposed exactly this in October and was dropped when M2b was cut.

**Verdict: at risk (for the results, not the code).** Every headline needs a forecast-error row. Seeds have to come
back (D85's own condition).

## 9. A single-zone synthetic grid; congestion only on a made-up grid

**What we assumed.** Engie's grid can't be relieved by its own agents (decision D35: transformers need 0.83× to 6.2×
their agents' capacity). So the headline product is the system peak, and congestion is shown on a small synthetic
grid.

**What the evidence says.**
- The system-peak product works (section 1).
- The congestion product did not pass M2c. On the synthetic grid, the zone price leaves a transformer above 90% on 38
  steps (plan, M2c). Option (b), the exchange solving for zone prices, relieves nothing as designed, because the
  stand-in efficiency sets the price too low (Q-N19).
- There is no zones-on path for Engie's grid at all (`2026-12-10-d99-option-b.md`).
- When asked which markets would buy transformer headroom through a third party, Engie named Piclo Flex and GOPACS
  (plan, section 11, answered Nov 5). Both are **local congestion** markets, which is the product we haven't shown.
- The system-peak product's value was set at the MISO capacity price (decision D67), but that value was never wired
  in: M2b item (a) was cut, and the peak price cap is still the 100 $/MWh placeholder.

**What breaks if it's wrong.** The pitch ("trade peak relief and transformer headroom") promises the half we can't
show, to the buyers Engie named.

**How real markets do it.** Local flexibility markets are location-tagged and offer-based: GOPACS (orders with a
location tag, matched in pairs), NODES (grid-node order book), Piclo Flex and the ENA products (scheduled and
operational utilisation, with availability fees) [checked: sources in sections 1 and 3].

**Verdict: at risk (for the buyer story).** Either state the product honestly as a system-peak capacity product for a
US utility (and wire in D67's value with measured priced hours), or build a congestion case that passes on a second
grid. Don't keep both claims half-made.

## 10. No offers or bids in arm C

**What we assumed.** Offers expose private costs. They brought arm A's complexity (prep, rebound caps, referee
stops). And an exchange that schedules agents is central control (decision D45 refused the "energy pool" for this
reason). A price that agents respond to keeps them in charge.

**What the evidence says.**
- The head-to-head beat *one particular* offer design. Arm A's failures came from prep and rebound rules (decisions
  D34, D42, D46 and D47). Arm B never completed a run because of a gap in the agent's code (plan, M2a: "a gap in arm
  B's agent code, not evidence against published room as such").
- Without offers we needed a model baseline (1p, section 2), a silent-agent stand-in (section 4) and a margin for
  forecast risk (decision D58).
- The zone price needs each battery's true efficiency and cost, which is an offer in all but name. The D99 option (b)
  note calls this "offer curves" and has already built an optional offer report (`zone_offer`, merged off by default).
- Make-whole, the only harm promise real markets make, is defined relative to offers (section 7).

**What breaks if it's wrong.** We keep rebuilding offer information through side channels: declarations, a model
reference, offer reports. Each brings its own attack surface (the declaration rules D80 to D87 exist because of
this). Meanwhile every buyer Engie named runs an offer book.

**How real markets do it.** Every market and platform reviewed takes offers: PJM, CAISO and MISO day-ahead markets
[not checked], GOPACS, NODES, Piclo Flex and the ENA products (an accepted capacity at a utilisation fee)
[checked]. None runs an iterative price loop for daily operation.

**Verdict: revisit.** This is the most structural question. A middle path keeps the agents in charge: each agent
sends, once per gate, a simple response curve (relief it would give at each price, within its mandate), and the
exchange clears it in one shot. It removes rounds, gives make-whole a basis, gives the zone LP its cost data, and lets
an outside agent that doesn't re-plan still take part.

## Also worth a line

- **Gates set after results.** Decisions D72, D75, D88 and D91 restated pass rules after seeing results. Each is
  disclosed, and each was reasonable. The pattern is the risk: commit the next headline gate (with forecast error)
  before any run.
- **The 100 $/MWh peak price cap (decision D54)** is still a placeholder. Payout figures, and the "cut worth at least
  27× payout" line (D67), rest on it.
- **Value to participants.** The whole operator payout is about $4k to $15k per 80-agent window, so tens to a few
  hundred dollars per agent. The agents that failed the horizon test earned $0.36 to $0.50 per MWh shifted (D58's site
  diagnostic). The reward for joining is small against any imbalance risk. A real participant's decision to join may hinge on this more than on
  any rule.

## The 3-5 things most worth revisiting, ranked

Ranked by how much each could change what we claim, and by whether one test can settle it.

1. **Imbalance pricing under forecast error** (sections 3 and 8).
   - *Next step:* run `forecast-fix`'s 97 configs (imbalance at the real-time price or a floor, plus a real-time
     follower). Add one more arm with no imbalance charge, pay-for-delivered with an ENA-style performance factor.
     Judge all arms on honest harm at the mid noise level *and* on the attack rows (owner-concentration phantom
     capacity, sybils), at a committed gate.
   - *Best counter-argument:* a low or bounded charge makes phantom capacity and reneging cheap. Today's attack
     results depend on the $500 sting. Answer: test it rather than assume it. Physical defenses (trim, the ownership
     cap, proven capacity) and collateral are meant to carry that load, and an attacker who leaves never pays the
     sting anyway (Q-N6).
2. **The no-net-harm promise** (section 7).
   - *Next step:* a decision-log entry that splits it into a platform promise and a reference-agent result, as the
     Nov 6 mapping and D63 proposed. Update plan sections 1 and 8 and `docs/results.md`. Do it before the next
     pre-registration.
   - *Best counter-argument:* "no one is net harmed" is the project's identity (the All Winners framing). Narrowing it
     makes the pitch weaker. Answer: an unkeepable promise is weaker still, and the platform half is still distinctive.
3. **No offers, and the model baseline that replaces them** (sections 10 and 2).
   - *Next step:* a one-page design for an optional per-gate response curve. Plus an offline comparison on saved traces
     of 1p against a nominated baseline (the agent's first nomination, with an accuracy check), and of 1p computed from
     forecast information only.
   - *Best counter-argument:* arm A lost badly, and offers bring market power in thin zones (decision D6) and the need
     for accreditation. Answer: the curve is a response, not a dispatchable offer, and price mode stays the clearing
     for agents that only re-plan.
4. **Price-loop convergence and heterogeneous agents** (section 1).
   - *Next step:* run the price loop with a mixed fleet: some agents on their recorded schedule (the D59 robustness
     run, approved Oct 30, never started), some never re-planning, some LLM settings agents. Report the round-30 gap
     next to gap share.
   - *Best counter-argument:* the system result per agent didn't move from 80 to 800 agents, so non-convergence may not
     matter economically.
5. **Which product we are selling** (section 9).
   - *Next step:* the owner chooses. Either (a) a system-peak capacity product (wire D67's value, measure priced hours
     per season, drop "transformer headroom" from the one-line pitch until shown), or (b) congestion (take the
     d99-explore combination to a second synthetic grid and window, as Q-N19 suggests).
   - *Best counter-argument:* Engie's grid offers no congestion case, so (b) can only ever be synthetic. Answer: then
     say so, and lead with (a).
