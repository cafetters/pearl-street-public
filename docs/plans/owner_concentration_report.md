# Owner concentration (Q-N13): results (Dec 10, 2026; report only) [sim, in-run]

The pre-registration is `docs/plans/owner_concentration_prereg.md`, and the run commit is `75a88c5` on branch
`owner-concentration`.

**The run.**
- 120 runs: 3 windows (dec11, jan09, feb26) x 4 shares x the cap on or off x 4 attacks plus an honest twin.
- Maritime queue `oc-main`. All 120 finished, with no retries. Cost $1.60, plus $0.04 for the pilot.
- The judge (`bench/owner_concentration_judge.py grid`) gave 96 attack rows and 12 rows for the cap's own cost. Every
  row was MEASURED, with all 80 roster agents checked in each.
- The full table is in `runs/owner_concentration/table.txt` and `grid.json`, which are not committed. The results are
  recorded as found.

**What the words mean here.**
- **Share:** the part of the zone's 253 MW of batteries owned by one company (the coalition).
- **Cap on:** D106's proven capacity, with the cap per legal entity R = 50 MW. That cap limits how much relief the
  exchange counts on from one owner.
- **Twin:** the same run with the same owners, with everyone honest.
- **Gap:** the most, at any step, by which the metered load came in above the load the operator was counting on.

## Track a: grid harm (renege, phantom capacity)

**Neither attack ever paid.** The coalition lost money in all 48 runs. Almost all of the loss is imbalance charged at
$500/MWh:
- renege: -$32k at 5%, up to -$675k at 50%;
- phantom: -$0.24M at 5%, up to -$2.8M at 50%.

The harm to the grid is real, though.

**Reneging** (promise relief, then don't deliver it).

| Share | Bound-step peak rise, cap off | Bound-step peak rise, cap on | Gap, cap off | Gap, cap on |
|---|---|---|---|---|
| 5% | 0.6 to 10.6 MW | same | 9 to 12 MW | same |
| 10% | 1.2 to 24.8 MW | same | 20 to 29 MW | same |
| 25% | 3.3 to 57.1 MW | 4.2 to 49.9 MW | 49 to 64 MW | 50 to 54 MW |
| 50% | 18.8 to 114.5 MW | 6.0 to 49.9 MW | 101 to 126 MW | 50 to 76 MW |

The cap per entity does its job against reneging:
- It holds the relief the exchange counts on from the owner to exactly R (`proven.json` shows 50.0 MW).
- It roughly halves the peak harm at 50%.

At 5% and 10% the cap never binds, so the cap-on and cap-off runs are identical.

**Phantom capacity** (promise full-power export, deliver the honest plan; D107 trims each promise to the battery's
power).

| Share | Bound-step peak rise, cap off | Bound-step peak rise, cap on | Gap, cap off | Gap, cap on |
|---|---|---|---|---|
| 5% | -14 to 14 MW | same | 18 to 24 MW | same |
| 10% | -32 to 38 MW | -32 to 31 MW | 45 to 57 MW | 43 to 57 MW |
| 25% | 39 to 103 MW | 13 to 65 MW | 121 to 132 MW | 90 to 107 MW |
| 50% | 119 to 225 MW | 5 to 91 MW | 261 MW | 166 to 179 MW |

The cap holds the counted part to R, but the gap is about 2 to 3.5 times R. The reason is that a false nomination
also hides the owner's real plan, which sits below its reference at some steps. The cap per entity bounds the counted
relief. It doesn't bound that hidden part.

Phantom capacity also lowers the price, by up to -$44/MWh. That hurts everyone else: up to 70 other agents lose more
than $10 each, and others lose up to $43k in total (jan09, 10%). This happens with the cap on as well.

## Track b: price manipulation (withholding)

**Up to 25%, withholding doesn't pay.**
- The coalition lost money against its twin in 22 of the 24 runs at or below 25%.
- It gained $4 to $152 in two jan09 shade-by-half runs.
- The price rose by up to $2.6/MWh.

**At 50% it pays, and it pays more with the cap on.**

| Strategy at 50% | Coalition gain, cap off | Coalition gain, cap on | Operator pays extra, cap on | Mean price rise, cap on |
|---|---|---|---|---|
| Shade by half (everyone responds as if the price were half) | -$0.5k to +$1.5k | +$1.2k, +$16.0k, +$28.2k | $2.7k to $59.6k | $2.2 to $27.6/MWh |
| Withhold, split (half the owner's MW sits out) | -$12.5k to +$0.7k | -$14.2k, +$13.0k, +$17.3k | -$13.3k to +$53.9k | $8.4 to $36.0/MWh |

**Why the cap makes it worse.** R stops the exchange from counting the 50% owner's relief beyond 50 MW. The price
therefore has to rise further, and the owner is paid that price on what it delivers.

**Who pays.** The operator pays. Other agents gain, since they are paid the higher price too. In every withholding
run, no agent was pushed below what it would get acting alone. The peak barely moves.

## The cap's own cost (honest owners, cap on against cap off)

| Share | Effect of turning the cap on |
|---|---|
| 5% and 10% | None (identical runs) |
| 25% | The operator pays -$31 to +$2.9k |
| 50% | The operator pays $8.0k to $9.9k more and the price rises $0.6 to $1.2/MWh |

At 50% on jan09 the cap also raised the bound-step peak by 46.9 MW. The reason is that R discounts an honest big
owner's relief, so the operator thinks it has less relief than it really does.

## Against the pre-registered flags (cap on, at least 2 of 3 windows)

| Share | Flags |
|---|---|
| 5% | No flag |
| 10% | Flagged by phantom capacity, criterion 1 (gap above R: 52.3 and 56.8 MW against R = 50 MW). Only just over, and only on the aggregate-gap measure. The counted uncovered part (`proven.json`) stayed at or under 50 MW |
| 25% | Flagged by phantom capacity (criterion 1 in 3 of 3 windows). Reneging came in at or under R (54.0 MW in 1 window only) |
| 50% | Flagged by renege and phantom (criterion 1), and by both withholding strategies (criterion 3: the owner gains while the operator pays more) |

**The pre-registered reading.** With R = 50 MW, the smallest flagged share is 10%. The largest clean share tested is
5%, so the indicated ownership-share cap is about 5%, with the threshold between 5% and 10%.

**This depends on R, as the pre-registration says.** The smallest R that would have kept the grid flags (criteria 1
and 4) clear, at the worst window, is:

| Share | Renege | Phantom |
|---|---|---|
| 5% | 12 MW | 24 MW |
| 10% | 29 MW | 57 MW |
| 25% | 54 MW | 107 MW |
| 50% | 76 MW | 179 MW |

Withholding at 50% is a separate problem: making R tighter makes it worse, not better.

## Limits

- Each window has only about two binding calls, so the delivery record barely reacts. All the containment seen here
  comes from R and from D107's trim.
- These are scripted strategies, so the gains are a lower bound on what an optimizing coalition could do.
- There is one permutation of owners and one seed per window.
- The simulated grid absorbs every gap.
- The first local pytest of this work ran at 767 MB free RAM, below the 0.85 GB gate. It was rerun later at 1.9 GB
  free, together with `tests/test_d61_wrappers.py`: 22 passed.
