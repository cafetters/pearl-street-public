# D99 option (b): an optional offer report, and the combo + AC rows on new cases (plan, Dec 10; report only)

Owner decisions (Dec 10) on `docs/research/2026-12-10-d99-option-b.md`. Option (b) stays behind `zone_lp`, off by
default. Branch `d99-option-b`. No D-number; nothing merged; Maritime only; no LLM; under $3 in all.

## 1. The offer report (optional, battery members of a zone, `zone_lp` only)

**Why.** Option (b)'s price came out at 25.55 $/MWh against the batteries' 30.70 because the LP used 1p's stand-in
efficiency (0.95 one way). With the true value its prices equal the network LP's step for step.

**Message `zone_offer`** (agent -> exchange): `asset_id`, `rt_efficiency` (round trip, in (0, 1]), `cost_usd_mwh`
(marginal cost per MWh discharged, >= 0). A "simple offer curve" is not built: two numbers are the minimum the LP
needs, and a curve is a later step if the owner wants it.

**Exchange rules (code, tested):**
- Accepted only with `zone_lp` on, only from the asset's registered holder, only for an asset in a zone.
- **Efficiency is checked against the metering service.** The metering service may attest a round-trip efficiency in
  `asset_limits` (new optional field `rt_efficiency`, from metered history; the simulator sends the battery's true
  value only when a run sets `zone_offer`, so every other trace is unchanged). A report more than 0.02 from the
  attested value is refused (`bad_message`, reason and both values). With no attestation, the reported efficiency is
  not used (unverifiable; the stand-in stays) and the exchange says so in the reply-free log; the cost still is.
- **Cost is bounded, not verifiable:** 0 <= cost <= the highest zone cap among the asset's elements (a reported cost
  above what the operator would ever pay cannot move a price that is capped there anyway). Its gaming path is
  reported by the misreport run, not hidden.
- **Frozen within a call:** the values in force for a call are snapshotted at its first price round; a report filed
  after that applies from the next call. A report can be replaced between calls, never withdrawn into a gap: the
  latest accepted one stays until replaced.
- **Fallback:** an asset with no accepted report uses today's stand-ins (0.95 one way, the run's wear).
- The LP takes per-member efficiency and wear (`exchange/zone_lp.py`: member keys `eta`, `wear`, defaulting to the
  call's stand-ins).

**Agents.** `BatteryAgent(zone_offer=...)`: if given, it sends `zone_offer` once, on receiving its `zone_rows`.
`sim/run_m1.py` builds it from the config block `zone_offer: {report: true, misreport: {agent: {rt_efficiency,
cost_usd_mwh}}}`: true values are the battery's own (eta_inverter^2 x eta_battery_rt, the run's wear); a misreport
overrides. Absent: no message, no attestation field.

**SKILL.md** (outside agents): a short subsection: what to report, that efficiency is checked against the meter,
that it is frozen per call, and that it is optional.

**Tests:** schema; accepted and used by the LP; refused when off the attested value, from a non-holder, with the flag
off, or out of range; unattested efficiency not used but cost used; frozen within a call and applied at the next;
per-member eta and wear in the LP change the dual as computed by hand; agent sends it once; flag-off traces unchanged
(the existing parity tests and a no-key test).

## 2. Runs (pre-registered before launch, `docs/plans/d99_option_b_prereg.md`, addendum 2)

- Designed case, `zone_lp` with centre, rho held at rho0 (the only option (b) form that relieved): `b_rep_rb` (every
  battery reports its true values), `b_rep_rb_ac` (AC-anchored rows), `b_rep` (rho not held, for the record).
- Misreports, designed: `b_mis_eta` (B1 reports 0.70 round trip: expected refused, fallback to the stand-in) and
  `b_mis_cost` (B4, alone on l14, reports 200 $/MWh).
- Thin-zone attacks under `b_rep_rb`: `renege_full` and `silent` by B4 against the `b_rep_rb` designed twin.

## 3. Combo + AC-anchored rows on new cases (Q2a)

Two cases not run before, declared before launch: `stress` (M2c's cheap-evening prices: acting alone the batteries
charge into the congestion) and `grid2` (the synthetic grid with the evening peak added 15% higher on buses 1-3 and
moved an hour earlier, 16:00-20:00; feasibility read from the network LP's slack, reported). Arms: `base_ac`,
`combo_r40`, `combo_r40_ac`, `b_rep_rb_ac`. Reported as found against M2c item 2 as written.

## 4. The cents-level harm (Q2b), from the saved traces

In `combo_r40_ac` B1 is paid $295.09 in zone settlement and its energy, wear and end-SOC value fall by $295.19
(end SOC equal to acting alone; no peak or imbalance money; its 1p reference is idle, as is its acting-alone plan).
So the -$0.11 is not rounding: B1 relieves at about break-even and ends 0.04% short. The note explains where the
last cents come from (the prox pull at a held rho, and the final round's price against the rounds it planned on).

## Review (Plan agent, opus, Dec 10) and what changed

Seven findings, three blocking; applied as follows (the owner's ask is kept: the report stays optional and checked):
1. **Attested efficiency wins.** A member's efficiency is the metering service's attested value when there is one,
   whether or not the agent reports (so not reporting never pays); a report more than 0.02 off it is refused, one
   within it changes nothing. With no attestation, a reported efficiency is used provisionally and re-checked at each
   gate against the efficiency the exchange observes from metered SOC and meter energy (once at least one hour at
   power has been seen each way); a report more than 0.02 off is then voided and the stand-in returns.
2. **Cost:** an honest report equals the run's wear here, so `b_rep*` test efficiency only (said so). Cost is bounded
   to [0, 5 x the stand-in wear] and fixed with the report.
3. **Misreport runs redesigned:** a declared `thin` case (bus 4's evening peak 1.4x, so l14 needs about 1 MW of B4's
   1.5 MW: l14 should bind below its cap with B4 pivotal; read from the LP reference, reported as found). B4's cost
   sweep 30, 100, 200 $/MWh against the honest `thin` twin, compared per variant; l14 recorded. `b_mis_eta` (B1
   claims 0.80) runs both with attestation (refused) and without (provisional, then voided once observed).
4. **Freeze:** one report per registration, immutable once accepted, applied from the next gate created (snapshot when
   a call's gate opens), cleared when the asset is released. No replacement, so no re-tuning after seeing prices.
5. Per-member efficiency reaches the SOC projection, the dynamics, the end-energy target and its cost. Round trip to
   one way by square root (exact for `sim/physics.py`). Wiring check: `b_rep_rb` must reproduce `b_centre_eta_rb`.
6. No new Exchange constructor key; the attestation field is sent only when a run sets `zone_offer`. Parity: designed
   base (synthetic) and one real-grid arm C config, `bench.d110_parity same`.
7. Attack runs are labelled thin-zone robustness under `b_rep_rb`, in the same shard as their twin. SKILL.md gets a
   short note marked "synthetic battery agent only; no interface tool yet".
