# Fleet scaling: does arm C still converge, and how long does it take, at 400 and 800 agents?

> **Plan (owner request, Dec 10).** Branch `fleet-scale`, from `origin/main` `2b3d4d7`. Code only, no LLM. No new
> decision numbers; nothing merged. Runs go to Maritime only. Each sandbox's time limit stays at or under 240 min.
> Total Maritime spend for this work stays under $5.

## Question

Every run so far has had 80 agents. Does arm C (price mode, rule 1p, today's defaults) still converge with 400 and
800 agents? Does a run finish in reasonable time?

## What gets built (off by default)

A config key, `fleet_scale`, absent by default. Without it, nothing changes: the code path and output are
byte-identical to main.

```yaml
fleet_scale:
  k: 5          # 5 x 80 = 400 agents
  seed: 11      # replica jitter seed (default 1)
```

`sim/fleet_scale.py` takes the loaded slice and returns one with k x 80 sites:

- **Copy 0** is the 80 recorded sites, unchanged.
- **Copies 1 to k-1** are each recorded site with small seeded changes. Each copy-site draws its own:
  - a load factor, uniform 0.90 to 1.10, applied to `load` (and the metadata `peak_kw`);
  - a PV factor, uniform 0.90 to 1.10, applied to `pv` and the recorded curtailment `curt` together;
  - a battery factor, uniform 0.85 to 1.15, applied to rated power, rated energy and the recorded battery power
    together. So the recorded SOC path (in %) stays feasible, and SOC % and state of health are unchanged;
  - a phase shift of -2 to +2 steps (up to 30 min), applied to load, PV and curtailment. It is a circular shift; the
    slice must start at local midnight and hold whole days, so the wrap joins midnight to midnight;
  - an export limit (POI) that is never tighter than the original's: POI x max(1, PV factor, battery factor).
  - Recorded site net (`pnet`) is recomputed from the parts: pv - curt + bess - load. That formula reproduces the
    dataset's own `pnet` to within 0.004 kW on Jan 12-13.
- **Ids.** A copy's id is `<id>_R<rr>`, for example `PVB_12_R03`. Asset id, legal entity and the metering service's
  attestation (`asset_limits` owner and agent id) all derive from the agent id. So every copy has its own, and the
  tests check that they are unique.
- **The system around the fleet is scaled too, as k copies of the region.** `system_load` is grid demand including
  the agents (dataset README). The scaled system load is k x (recorded system load - the 80 agents' recorded load)
  plus every site's load (copies included). `net_load_dispatched` is updated the same way. Prices stay as recorded:
  they are exogenous, as in every run. Disclosed: a real region 10 times larger would not have the same prices.
- **The operator scales with the system.** Target = forecast day peak - headroom. With fleet_scale, the headroom (and
  arm A's `layer_mw`) is k x the configured value. So at k = 10, the run's 100 MW config asks for a 1,000 MW cut. Why
  k: the background is exactly k x and the fleet is k x on average, so the forecast peak is about k x. The
  registered-power ratio (sum of copy power over sum of original power, about k) is recorded next to it. The header
  records both the configured and the effective values (`fleet_scale_effective`).
- **Kept as configured (today's defaults):**
  - convergence at max excess <= 1 MW and dual residual <= 6 $/MWh for 3 rounds in a row;
  - 30 rounds per gate, the 100 $/MWh peak-price cap, and every other price-mode setting;
  - D107 trim, D109 and D110 defaults.

  The price step is already alpha = rho / N, so it scales with N. Disclosed: 1 MW is about 10 x tighter relative to
  an 800-agent fleet. So each gate's final max excess is also reported against k MW.
- **Fails closed** with settings that copy-sites would break or that need per-agent data the copies don't have:
  `warmup_days`, data-center deferral (`data_centers: deferral`, `dc_deferral`, `dc_joint`), `daily_energy`,
  `llm_strategy`, `attackers`, `newcomers`, `legal_entities`, `proven_capacity`, `pf_check`, and `agents` other than
  `all`.
- **M0 ceiling.** `bench/m0.py` applies the same transform, so a ceiling can be built at scale. `sim/run_m1.py` uses
  a ceiling only if its agent count equals the run's. Otherwise it records "no ceiling at this fleet size" and leaves
  share of ceiling and gap share out. It never compares a scaled run with the 80-agent ceiling.
  `bench/m0_fleet.py` builds a scaled ceiling as a launcher run.

## The time problem (measured, before any scaled run)

The Dec 9 re-check run of Jan 12-13 (`h2h_c_jan12_h100_m5_rc1`, 80 agents, Maritime Small) took 4,370 s, with 404 MB
peak memory.

- All 4 gates hit the 30-round cap: 120 rounds at 35.6 s mean.
- A round is one LP per agent, one agent after another. Gates 1 to 3, with about 180 steps left in the horizon, ran
  about 40 s per round. Gate 4 (the Jan 13 binding call, 132 steps left) ran about 18 s per round.
- If time grows in proportion to N, the full 2-day window takes about 6 h at 400 agents and about 12 h at 800.

Neither fits a 240-min sandbox, even before the PLAN's 2 x time-limit margin. A 1-day window needs a 1-day M0 folder,
which the launcher requires and which doesn't exist. Building one takes a 24 h pilot sandbox.

**Shortening, chosen by measurement and pre-registered before the main runs:**

- The window stays Jan 12-13 (M0 `runs/m0_jan12`).
- `call_dates: [2023-01-13]` puts calls only on Jan 13, the day that holds the peak at 80 agents (selfish 2,500 MW
  on Jan 13 vs 2,101 MW on Jan 12). It is an existing operator option, off by default.
- So the price loop runs at one gate, the Jan 13 binding call. That is the gate that sets Jan 13's settled prices.
  Jan 12's batteries act alone.
- Everything else is today's defaults, at 80, 400 and 800 agents.
- At 800 agents this projects to about 110 min.

**Probe first (not a result).** One queue, about 25 min at 800:

- the same configs at k = 5 and k = 10, with `price_rounds_per_gate: 2`, which follows the Oct 26 timing check;
- it measures seconds per round, the time outside rounds, and peak memory (Small has 4 GB).

The main queue's time limit comes from those numbers.

The full 2-day, all-gates runtime at 400 and 800 is then reported as a projection from the measured seconds per
agent-round. It is not run.

## Parity (flag off = main)

Two configs run on Maritime at main's commit (`2b3d4d7`) and at the branch commit. `bench/parity_check.py` compares
each pair (trace text after the header, telemetry, payout, summary):

1. the 80-agent Jan 13-calls control (no `fleet_scale`);
2. the full Jan 12-13 arm C config with today's defaults (copy of `h2h_c_jan12_h100_m5_rc1`).

The main queue also runs `fleet_scale: {k: 1}`. It should give the control's trace exactly, apart from the header.

## Order

plan -> module and synthetic-slice tests -> push -> queue 1 (branch: parity configs, probe, scaled M0 builds) ->
queue 2 (main: parity configs) -> pre-registration committed and pushed -> queue 3 (main runs: k = 1, 5, 10) ->
judge (`bench/fleet_scale_report.py`, roster from each run header; checked first on the real rc1 run) -> results
recorded as found in `docs/plans/fleet_scale_report.md`.
