# Ownership-cap parity (declared before the runs; plan `docs/plans/ownership_cap_plan.md`, proof A)

Each config is a copy of a source config, with only `run_name` changed:
- `*_pmain` runs at `origin/main` `dc59640`, where there is no ownership cap;
- `*_pcap` runs at the `ownership-cap` branch commit, where the cap is on by default (0.10).

The sources are five honest configs from `configs/parity_d107` (arm A jan12, arm B jan12, arm C jan12 max rule, arm
C dec07 and feb02 at $5) and two owner-concentration configs, `oc_jan09_s05_on_tw` and `oc_jan09_s05_on_ph`. In
those two, one legal entity holds 2 assets, 4.7% of the zone, under the cap, with D106 on and the delivery record
on; one run is honest and one is phantom.

**Pass, per pair** (`bench.d110_parity same <cap_root> <main_root> name=<pcap>:<pmain>`):
- every trace, exchange and selfish, is identical line for line, with the header and run_id set aside;
- no `reject` with code `ownership_cap` appears in the `_pcap` run;
- every roster agent in the `_pcap` summary header is "active" (rule 10, D101).

**What this shows.** Every real-fleet agent here is its own entity, apart from the 2-asset entity at 4.7%. The cap
can't bind in any of these runs. This parity shows that the code changes nothing when the cap doesn't bind, nothing
more. Refusals are exercised by `tests/test_ownership_cap.py` and by the coalition re-run (`configs/ownership_cap`).

The `_pcap` header carries `ownership_cap: {max_share: 0.1}`, and the `_pmain` header does not. The header is set
aside in the comparison.
