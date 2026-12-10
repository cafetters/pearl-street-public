# D99 option (b): the exchange solves for the zone prices (plan, Dec 10; report only)

Branch `d99-option-b`, from main `2b3d4d7`. Owner request (Dec 10): explore PLAN section 11's "D99 option (b)": each
gate, the exchange solves a network-constrained relief LP on the agents' nominations and publishes its duals as
`lambda_k`, instead of D99's dual-ascent step. Report only: no D-number, no change to M2c's status, nothing merged.

## 1. What already exists

- D99 (main): `exchange/zones.py` steps `lambda_k` by projected dual ascent each price round; agents re-plan against
  peak price + zone component with a prox centre moved by a per-element shift (`zone_price.shift_kw`).
- `d99-explore` (not merged): three mechanisms stop the ascent; "combo" (warm_day + shift x 0.5 + rho frozen) reaches
  30.7 $/MWh in 40 rounds but leaves tA at about 90.5% AC (DC rows at their limit). Its code (`zone_step` block, off
  by default) is cherry-picked onto this branch (commits `70f4a9f`, `332c212`, `d87b535`) so both arms run at one commit.
  Its Dec 9 numbers were taken on `80cbfd1`, before D107, D109 and D110 went on by default, so they are not this
  note's comparison arm: base and combo are rerun here.

## 2. Design (behind `zone_lp`, absent = unchanged)

An LP needs a supply model: with nominations held fixed there is nothing to choose and no meaningful dual. Arm C has no
offers, so the minimum that asks agents for nothing new is the model D56's rule 1p already uses, fed only by data the
exchange holds or that `sim/` relays as public data:

| Input | Source | New? |
|---|---|---|
| power `P` | mandate `max_kw` (min with metered `asset_limits.power_kw` when present) | no |
| energy band | metered `asset_limits.usable_kwh`, 1p convention (capacity = usable / 0.8, 10-90%) | no |
| energy at window start | metered `telemetry.soc_kwh` (stored under the flag only), moved by the nominated step(s) before the window | stored under flag |
| site base (battery idle) | `idle_reference` (D107, on by default), else D110's `site_net`, else fail closed | no |
| nominations | latest nominations (D78/D110 stand-ins included), as the zone injections today | no |
| value of energy | public day-ahead price per step + the current system peak price | DA relayed by `sim/` in the `zone_lp` constructor input; used only once published (D53's publish hour), persistence (same step a day earlier) before |
| efficiency, wear | stand-ins: one-way 0.95 (1p's constant), wear = the run's `wear_usd_mwh` (as 1p) | stand-ins |

**The LP (exchange/zone_lp.py, scipy imported only when the flag is on; `zones.py`'s "plain Python" note does not
hold for this module, disclosed).** Per gate round, over the call's steps, for the zone members only:
- variables per member and step: charge, discharge in [0, P], energy in the band, the deviation from the nominated
  battery net (for a tiny tie-break toward nominations, 0.01 $/MWh), a terminal shortfall below the energy the
  nominated plan ends with (soft, priced at the horizon's highest value / 0.95);
- per element and step, two rows (flow <= limit, -flow <= limit) with a nonnegative slack priced at the element's cap
  `c_k`, so the dual saturates at `c_k` in an undersized case (M2c item 1's expectation, built in);
- objective: minus the value of the members' net export (DA + peak price) + wear on discharge + tie-break + slacks.
- `lambda_k,t` = the row's dual in $/MWh (capped by construction at `c_k`); direction = the binding row's side.

**Re-solved every round** on the latest nominations and the current peak price (decided before any run). Settlement,
protection and the round-limit rule are D99's, unchanged (1p on each component; a reference schedule settles $0).

**What is published.** Two variants, fixed before any run:
- `b_price`: `zone_price` carries the LP's `lambda_k` and direction, `shift_kw` all zero (prices only).
- `b_centre`: the same, plus a new per-asset message `zone_centre` (to the asset's holder only) whose `shift_kw` moves
  that member's prox centre to the LP's schedule for it. At the LP's prices a member is indifferent at the margin, so
  prices alone may land on a corner (all or nothing); the centre says which point of the tie the network needs.
  Agents change only by reading `zone_centre` when it arrives (never sent with the flag off).

## 3. Runs (Maritime only; laptop runs the launcher, targeted pytest and trace judges)

A wrapper module `bench/d99b_cloud.py` (not a stdlib name) runs a list of (case, variant) jobs on the synthetic grid
and writes `runs/<run_name>/summary.json`, a header trace (config, seed, commit) and each job's exchange traces.
Configs follow the `proven_sweep` precedent (`data_dir: ../data`, Jan 12-13, `m0_dir: runs/m0_jan12`, uploaded for the
launcher's checks only). Pilot first (new run type), then the batch with the measured runtime.

- **Cases:** M2c's synthetic `designed` and `undersized` (2 days), and the thin-zone attacks (`renege_full`, `silent`
  by B4 against the designed honest twin, report only).
- **Arms:** `base` (D99 as on main, 20 rounds), `combo` and `combo_r40` (d99-explore), `b_price`, `b_centre` (20),
  `b_centre_r40`. **AC-anchored rows** (pre-declared, not tuned): the same arms' zone rows anchored on pandapower's AC
  loading of the battery-idle baseline (as `bench.m0.network_rows_ac` anchors the real grid), sensitivities still
  DC: `base_ac`, `combo_r40_ac`, `b_centre_ac`.
- **Prices vs the LP, per step:** inside each job, the M2c network LP (`bench.m0.solve`, value mode, rows DC or AC as
  the job) solved on the same slice; its per-step tA (designed) and l14 (undersized) duals against the settled
  `lambda` per step. Replaces the weak max-against-max comparison.
- **Measured:** AC max % and steps above 90% (M2c item 2's synthetic half as written: unrounded, 1e-6 MW guard); DC
  steps over the exchange's limit; rounds per gate and converged/limit; settled lambda per step and day; agents below
  acting alone (unrounded); zone settlement within the cap bound; LP seconds per round and wall time per job.

**Parity (flag off identical to main):**
1. Synthetic: `base` designed and undersized at a parity commit (main `4d51c24` + the wrapper file only) and at the
   branch commit: every exchange trace identical, header aside (`bench.d110_parity same`).
2. Real grid: three of `configs/parity_d110/*_pq1.yaml` (arm C, today's defaults), run at main `4d51c24` and at the branch
   commit, `bench.d110_parity same`.
3. Engie-grid M2c (item 2's Engie half, item 4) runs with zones off by definition (D35), so flag-off parity covers it.
   There is no zones-on path for the real grid in the code (only `bench/m2c_synth.py` passes `grid_zones`); none is
   built here. Said plainly in the note.

**Tests (targeted pytest on the laptop, RAM gate):** LP unit tests (duals equal the hand-computed relief cost on a
one-battery case; cap saturation in an undersized case; sign-aware direction; two-sided rows; the energy band and
terminal hold; slack reported); exchange tests (flag absent writes no new config key and sends no `zone_centre`;
flag on sets lambda from the LP, sends `zone_centre` to holders only; `zone_lp` with `zone_step` refused; missing
inputs fail closed); agent test (`zone_centre` moves the prox centre); message schema; a 1-day synthetic run with the
flag on replays from its trace and lowers the worst overload against acting alone.

## 4. Pre-registration

`docs/plans/d99_option_b_prereg.md`, committed and pushed before the pilot: the job list above, the judges, and what
each result would mean. Report only: no pass/fail gate is set for option (b); M2c item 2 is reported as written.

## 5. Risks to report (not to solve here)

- **Firewall (D12/D59).** The exchange holds a model of each member's private state (power, energy, SOC, stand-in
  efficiency and wear) and computes its schedule. That is a dispatch, not a price signal: it weakens "agents plan, the
  exchange only prices". It is the same model class 1p already uses for settlement, now used for clearing.
- **Gaming.** A member moves `lambda` through what feeds the model: registered power, usable energy, SOC, and its
  nominations (the LP re-solves on them). The thin-zone attacks are run to see what the model-based price does.
- **Non-battery assets** (data centers, EVs, flexible load) have no model: option (b) would need agent-reported offer
  curves or a model per asset type. Said plainly.
- **Model mismatch.** The LP's stand-ins are not the agent's own constants, so `lambda` is the model's price, not the
  agents'. Reported through agents below acting alone and the per-step price comparison.
