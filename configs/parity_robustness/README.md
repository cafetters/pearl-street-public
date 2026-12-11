# Robustness-fix parity (declared Dec 11, before the runs)

The robustness fix (branch `robustness-fix`) closes four bugs the white-box red team's pass 2 found. It must not change
an honest run. Each config here is a copy of a source config with one comment line added and only `run_name` changed:

- `*_rbm` runs at `origin/main` `e3ca549`;
- `*_rbf` runs at the `robustness-fix` branch commit.

Sources (seven configs, varied modes):

| config | what it covers |
|---|---|
| `configs/parity/h2h_c_apr16_h100_m5` | arm C, $5 margin, D62 guarantee on (the D62 reference path) |
| `configs/parity/h2h_c_jan16_h100_m5` | arm C, $5 margin, D62 off (D79 references for every priced call) |
| `configs/parity/h2h_c_jan12_h100_m0_max` | arm C, D76 max rule |
| `configs/parity_ownership_cap/h2h_a_jan12_h100_pmain` | arm A, no price rounds |
| `configs/parity_ownership_cap/h2h_b_jan12_h100_ptrim_rc_pmain` | arm B |
| `wb2_jun29_twin` (origin/redteam-whitebox2) | arm C with delivery_record, declared_reference (D82 check) and the daily settlement schedule |
| `configs/d61/h2h_c_d61_feb02_outage_run_m5` | a scripted declarer: `declare_outage` over the run (the new date bound on a real filing) |

**Pass, per pair** (`python -m bench.d110_parity same runs/cloud runs/cloud <name>=<name>_rbf:<name>_rbm ...`):

- every trace, exchange and selfish, identical line for line with the header and `run_id` set aside (the usual
  normalization), and the quiet logs equal;
- `summary.json` equal leaving out only wall-time fields, `run_name`, `git_commit`, `run_at_utc` and `run_id`, so money,
  imbalance and peak are identical;
- the `_rbf` run log has no "curtailment requests clipped" line, no "D101: registered at" line and no
  `internal_error` warning.

What this shows: the fix changes nothing in these runs. The bugs themselves are exercised by
`tests/test_robustness_fix.py`.
