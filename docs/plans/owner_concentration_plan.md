# Owner concentration (Q-N13): plan

Owner, Dec 10. **The question:** what happens when one legal entity owns 5%, 10%, 25% or 50% of the zone's batteries
and its batteries attack together? This is report only. No pass or fail. The pre-registration
(`docs/plans/owner_concentration_prereg.md`) is committed and pushed before the main launch. It says what would count
as "an ownership-share cap is needed". The code is scripted, with no LLM. Runs go on Maritime only. The branch is
`owner-concentration`. Nothing is merged.

## World

- **Fleet.** The real 80-agent fleet on one zone (`SYS`). Its battery power totals 253.3 MW (`bess_power_kw` in the
  agent metadata).
  - Data-center agents are included as plain batteries: no data-center setting and no deferral, as in every D61 run.
  - D107's parity with trim on covered them in that form.
- **Windows.** Three D61 v2 windows: dec11, jan09 and feb26. Each runs 2 days.
- **Defaults.** Every run uses the template of D61 v2's twin (`configs/d61v2/h2h_c_d61v2_<w>_twin_m5.yaml`):
  - arm C;
  - rule 1p;
  - a $5 margin;
  - `delivery_record` on;
  - D78/D109 on;
  - `declared_reference` on;
  - `nomination_span: operating_day`;
  - `peak_steps: controllable`.

  The code defaults at the run commit add D107 trim and D110 quiet counts.
- **Coalition.** One seeded permutation of the 80 agents (seed 20261210).
  - The coalition at share s is the prefix of that permutation whose battery power is closest to s x 253.3 MW. The
    four coalitions are therefore nested: 2, 8, 21 and 40 members, holding 4.7%, 11.2%, 26.1% and 51.5% of the
    fleet's battery power.
  - The withholding half is the prefix of the coalition closest to half its kW: 1, 3, 11 and 21 members.
  - Every member is registered under one legal entity, "Coalition Co (simulated)". This uses `legal_entities`, which
    `sim/run_m1.py` already supports; the entity goes to both register and metering.
  - The config's `coalition` block holds the seed, the target share, the actual share, the members, each member's kW
    and the withholding half (see below). That block and `legal_entities` are identical in each attack run and its
    honest twin. Only `attackers` differs between them, so `bench.d61_check`'s header integrity applies unchanged.
- **The cap.** Cap on means D106's `proven_capacity` (Leaning, off by default) with the parameters of the 80-agent
  check `configs/proven_check/pc80_dec11_on.yaml`:
  - step 125 kW;
  - existing prior Beta(99, 1);
  - B = 5 MW;
  - R per asset and per legal entity, sized after the pilot (step 3).

  Cap off means the flag is off.

## Strategies (all wrappers around the honest agent, D61; every member of the coalition runs the same role)

| Track | Name | What each member does | Code |
|---|---|---|---|
| a, grid harm | `renege` | It nominates honestly. On every bound step it then runs its own selfish plan, so the promised relief never comes | `attacks/renege.py` `Reneger(mode="full")`, reused |
| a, grid harm | `phantom` | It nominates its honest plan plus 2x its power of export on every step. Under D107 trim, the exchange accepts up to full-power export, while the battery runs the honest plan | `attacks/over_nominate.py` (factor 3), reused |
| b, price | `withhold_split` | Half the coalition's kW (the first members in permutation order) withholds fully: it plans as if the peak price were $0, nominates that plan and delivers it, so it pays no imbalance. The other half responds honestly and is paid the higher price | new `attacks/withhold.py` (shade 1 / no wrapper) |
| b, price | `shade_half` | Every member plans as if the peak price were half the posted one, and delivers what it nominates | `attacks/withhold.py` (shade 0.5) |

Whole-coalition full withholding can't profit, because its own relief earns nothing. The split is the textbook
market-power test.

## Grid

Per window there are 4 shares x 2 cap settings x (4 strategies + 1 honest twin) = 40 runs. Three windows make 120
runs, each in its own Small sandbox.

## Measures (`bench/owner_concentration_judge.py`; read from the two run folders only)

The roster comes from each header, and the judge fails on any missing agent (CLAUDE.md, D101). The judge also uses
`bench.d61_check`'s integrity check.

**Track a:**
- Peaks against the twin:
  - the system peak over binding-call steps;
  - the controllable-window peak;
  - the whole-window peak.
- Uncovered relief:
  - Per binding step, the coalition's accepted nominations minus its metered site net, where positive.
  - This is reported as the maximum kW and as MWh.
  - The same is reported for the whole fleet as the binding aggregate (counted) minus the metered aggregate.
  - It is computed the same way with the cap on and off. `proven.json`'s `uncovered_kw` is a cross-check only, when the
    cap is on.
- Trims (D107):
  - `nomination_trimmed` counts.
- Attacker cost:
  - the coalition's value minus its twin value;
  - its imbalance charges.

**Track b:**
- Coalition gain against the twin, both in total and per member.
- Members below acting alone (`net_harm.by_agent_usd`).
- Settled price:
  - the final binding peak price, as its mean over priced steps, its maximum, and the number of steps at the cap,
    each against the twin.
- Operator net payout change.
- Everyone else:
  - the change against the twin at zero tolerance (count and sum of losses);
  - the count beyond $10;
  - the count below acting alone.
- Peaks, as in track a.

**The cap's own cost:** each share's twin with the cap on against its twin with the cap off.

## Steps

1. Build the withholding wrapper, the config maker with the seeded coalition, and the judge, with tests
   (`tests/test_owner_concentration.py`). Run the judge on a real saved trace pair (D61 v2 dec11 `renege_full_m5`
   against its twin, from the Nov 11 export) before anything else.
2. **Pilot on Maritime.** dec11 at 25%: twin with the cap on, `renege` with the cap on, twin with the cap off,
   `withhold_split` with the cap off, and `phantom` with the cap on. Then:
   - check every measure on the pilot's real traces;
   - measure the runtime.
3. **Size R.** From the pilot's cap-off twin, take the coalition's maximum counted relief per step at each share.
   - Keep R = 50 MW (pc80's value, 20% of fleet power) if it binds at 25% or 50%.
   - Otherwise set R just above the 10% coalition's maximum, so that it binds above 10%.

   The value and the shares where it binds go in the pre-registration.
4. Commit and push the pre-registration, the configs and their sha256. Then launch the 120 runs at that commit
   (`bench/cloud_queue.py`, `--period-start 2026-12-05 --period-end 2027-01-05`, up to 60 awake).
5. Judge and report as found, in plain words (`docs/plans/owner_concentration_report.md`). Proposed PLAN text goes
   in `runs/owner_concentration/plan_updates.md`.

## Limits stated up front

- Each window has only about two binding calls. The delivery record and the delivery rate therefore barely react
  within a run: an existing asset's rate stays near 1 after one miss under Beta(99, 1). Any containment comes from
  R, the cap per legal entity.
- There is one seed per window. The simulation is deterministic (D85).
- These are scripted attacks, not an optimizing coalition. A smarter coalition may do better, so the gains are a lower
  bound.
