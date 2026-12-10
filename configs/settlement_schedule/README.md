# Settlement statement schedule (D114, proposed): parity and first real traces

Declared Dec 10 before any of these runs. Report only; not a pre-registration.

- `ss_<base>_main` (run at main `d19b670`) and `ss_<base>_new` (run at the `settle-cadence` commit): byte copies of
  the 11 arm C parity configs in `configs/parity/` with `run_name` changed. No schedule key, so the default path.
  **Pass:** every trace identical apart from the header's commit and time (`bench/parity_check.py`), and identical
  summaries.
- `ss_jul17_off` / `ss_jul17_daily`: `configs/single_llm/s10_jul17_twin.yaml` (Jul 17-26, rule chooser), the second
  with `settlement_schedule: {mode: daily, lag_days: 1, hour_local: 6}`. **Check:** the summary's
  `price.statements` reports, per agent, statements adding up to the closing `peak_settle` (no D81 in this config);
  every agent's money and the peak identical to `_off` (statements are information only). msg_ids after the first
  statement shift, so traces are compared on outcomes, not bytes.
- `ss_jan12_max_daily`: the max-rule parity window (`h2h_c_jan12_h100_m0_max`) with the daily schedule: the same
  statement check under settlement_rule max_first_call.
- `ss_jan31_monthly` / `ss_jan31_off` (added Dec 10, before these runs): `configs/h2h/h2h_c_jan31_h100_1p.yaml` (Jan 31 - Feb 1, a month boundary), the first with `settlement_schedule: {mode: monthly, day_of_month: 1, hour_local: 6}` (day 1, not the owner's day 2, so January's statement falls inside the 2-day window). **Check:** one monthly statement per agent with priced January steps on Feb 1 06:00 local, one closing statement for Feb 1; statements add up to `peak_settle`; money, imbalance and peak identical to `_off`.
