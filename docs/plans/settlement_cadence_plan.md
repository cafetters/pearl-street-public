# Settlement statement schedule (plan; owner, Dec 10)

**Status:** plan, before any code. Branch `settle-cadence` (worktree `../pearl-street-sc`). Proposed decision entry
D114 (Leaning) when built.

## Why

Today the exchange sends each agent one peak settlement (`peak_settle`) at the run's closing tick. During a 2- or
10-day run nothing tells the agent when money will be stated. The settings agent's prompt printed the missing
statement as `$none`, and Haiku read "not issued" as "payments unverified" (settings v3a/v3n). The owner (Dec 10)
asked for a configurable, published statement schedule, so agents know when to expect a statement, and for messages
only on statement days.

## How it is done today (checked Dec 10)

- Flexibility markets: monthly statements for the previous month on a published day, sent only for months with
  activity. NESO's Demand Flexibility Service sends a Monthly Statement on the 8th business day for each month in
  which the provider had an acceptance. Piclo Flex runs settlement in the second week of the month for the previous
  month. SP Energy Networks publishes the report on the 11th working day with 5 days to dispute, plus a per-event
  performance report after each event.
- US wholesale markets: a settlement statement for each operating day, after a lag, on a published calendar. MISO
  settles 7 calendar days after the operating day (re-settled at 14, 55 and 105 days); CAISO's initial statement is
  T+9 business days, recalculated at T+70B; PJM and CAISO invoice weekly.
- So: a published schedule, statements only when there is something to state, always after a lag, and early
  statements are provisional (later recalculation). Nothing here differs from the owner's design except the lag,
  which this plan makes a parameter.

## Design

1. **Setting** `settlement_cadence` (run config and an Exchange kwarg):
   - `{mode: end_of_run}` (the default, also when absent): exactly today's behaviour. No new message, header key,
     payload field or prompt text. Traces must be identical to main apart from the commit (parity below).
   - `{mode: daily, lag_days: 1, hour_local: 6}`: on each local day D at `hour_local` (the run's `slice_tz`), a
     statement for local day D - lag_days.
   - `{mode: monthly, day_of_month: 2, hour_local: 6}`: on that day of each month, a statement for the previous
     calendar month (local).
   - Validation fails closed on unknown keys/values (lag_days 0 to 31, day_of_month 1 to 28, hour_local 0 to 23).
2. **New message `peak_statement`** (exchange to one agent), only on statement days and only to an agent that held
   at least one priced step in the period (as DFS: a statement for a month with an acceptance). Payload:
   `period {start_utc, end_utc}`, `statement_no`, `steps`, `charge_usd`, `refund_usd`, `net_usd`,
   `provisional: true`, `next_statement_utc`. Arithmetic: exactly the closing settlement's (rule 1p and
   max_first_call), restricted to the priced steps in the period and the agent's tenure (D64).
3. **The closing `peak_settle` stays the run's final settlement**, unchanged in every mode, so the ~26 modules that
   read it (judges, summaries, interface, agents) are untouched. Statements are provisional, like CAISO's initial
   statements: anything only known at the close (D81 voids under `declared_reference`, D77 drops) can make the final
   differ. With cadence on, the run summary reports per agent the sum of statements, the final net and the
   difference (expected 0 without D81 voids).
4. **Refactor:** `_peak_settle` and `_peak_settle_max` each split into a pure "settle these steps for this agent"
   core and the closing wrapper (which sets `peak_done`, builds the window and sends `peak_settle`). The closing path
   must produce identical floats (same summation order).
5. **Publishing the schedule:** with cadence on, the exchange's reply to a registration carries
   `settlement_schedule` (mode, lag, day, hour, first statement time). SKILL.md gets a "Settlement statements"
   section (schedule, provisional, only periods with priced steps, final settlement at the end). The interface
   (`iface/mcp_stdio.py` get_settlement, `iface/external.py` pause types) includes `peak_statement`.
6. **Agent view:** `AgentView` gains the latest statement's net/refund and `next_statement_utc` (public schedule,
   own data only: D59 firewall). The T1 trigger (D97) uses the latest statement when cadence is on. The prompt
   change (a new version) is a separate step after this build (owner items 4-5): "Peak settlement statement: not
   issued yet; next statement <date>".
7. **Out of scope:** zone settlement (D99, off by default) stays at the close; re-statements (recalculation) are not
   modelled; imbalance and other closing messages are unchanged.
8. **Header:** `settlement_cadence` appears in the run header only when not end_of_run.

## Tests (tests/test_settlement_cadence.py)

- Default and explicit end_of_run: identical message log to a run without the key (unit-level replay).
- Daily lag 1: statements on the right ticks; periods partition the priced steps; per agent, sum of statement nets =
  closing net (to 1e-9) without D81; no statement for an agent with no priced steps in the period; `statement_no`
  increments; `next_statement_utc` correct; max_first_call variant; D64 tenure (an agent registered mid-run).
- Monthly day 2: a run crossing a month boundary gets one statement on the 2nd for the previous month; a run that
  does not cross gets none before the close.
- Validation errors; schedule in the registration reply only when on; header key only when on; AgentView reads the
  latest statement; firewall (an agent never gets another agent's statement).

## Checks before it can be used in a pre-registration (CLAUDE.md: a real saved trace)

- **Parity on Maritime:** the 15 `_pq1` configs of configs/parity_d110 at the new commit vs main's: identical traces
  apart from header commit/time (bench/parity_check.py).
- **One real run per mode on Maritime** (daily lag 1 on Jul 17-26; monthly is checked by a synthetic month boundary
  only, since no window crosses one... or a window that does, e.g. Jan 31 - Feb 2 if the data has it): the summary
  check "sum of statements = final" passes on the real trace.
- Full pytest on Maritime.

## Proposed D114 (Leaning)

Settlement statement schedule: the exchange states peak settlement on a published schedule
(`settlement_cadence`: end_of_run default, daily with a lag, or monthly on a set day), only for periods in which the
agent had priced steps; statements are provisional and the closing settlement is final. Research runs of 2 to 10 days
use daily with a 1-day lag; runs of 30 days or more may use monthly. Owner, Dec 10.

## As built (Dec 10)

- Daily (lag_days >= 1) and monthly (day_of_month 1 to 28, owner: day 2 for the previous month); the Opus review's changes applied: closing statement for periods not yet due, lag >= 1 so every step is metered and priced before it is stated, schedule published in `call_nominations` rules and SKILL.md (no registration reply), T1 unchanged, closing path bit-identical (test with float.hex), counters only at the close.
- Checks: Maritime full pytest 1,467/0 at `53a34f2`; parity 11/11 arm C windows identical to main `d19b670` apart from run times; real traces: Jul 17-26 daily (800 statements, 80 agents, sum = closing within 3e-12, money/imbalance/peak identical to the run without), Jan 12-13 max rule daily (160 statements, within 3e-13). Monthly: Jan 31 - Feb 2 run below.
