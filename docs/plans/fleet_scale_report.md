# Fleet scaling at 80, 400 and 800 agents: results (report only, recorded as found)

**Setup.** Pre-registration `docs/plans/fleet_scale_prereg.md`, run commit `49f0eb4` (queue `fs-q3-49f0eb4`, Maritime
Small, Dec 10). The 80-agent rows come from queue 1a at `788328a`, which has the same code. Arm C means price mode,
rule 1p and today's defaults, on Jan 12-13 at 100 MW x k. The table comes from `bench/fleet_scale_report.py`, and every
roster check passed (80/80, 400/400, 800/800).

**Launcher crash.** The owner's laptop crashed about 11:20 ET, killing the launcher. The coordinator then fetched
queue 3's four scaled runs with the rescue tool: sha256 ok, `DONE` marked "rescued", sandboxes killed. `d13_k1` had
already downloaded normally. Nothing was rerun.

## Parity (flag off = main) and k1 identity

| check | result |
|---|---|
| `fs_c_jan12_h100_m5_d13`, branch `788328a` vs main `2b3d4d7` | `bench/parity_check.py` PASS. Selfish and exchange traces identical line for line after the header |
| `fs_c_jan12_h100_m5_full`, the same commits | PASS. Both traces identical |
| `fleet_scale: {k: 1}` vs the control without the key | traces identical after the header once the run name is replaced (15,360 and 21,846 lines); same peak, harm and payout |

## Results

| run | agents | wall | peak memory | s per agent-round | gate rounds | final max excess, MW (band k MW) | final dual residual, $/MWh | settled max / mean, $/MWh | peak vs selfish | gap share (own-size ceiling) | harmed | net harm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| full, 80 | 80 | 11.8 min | 414 MB | 0.071 | 4 x 30 (cap) | 1.88, 0.83, 1.88, 2.37 (1) | 14.1, 7.1, 3.2, 10.0 | 24.1 / 13.6 | -179.0 MW | 96.1% | 13 | $6,818 |
| full, k5 | 400 | 61.1 min | 1,181 MB | 0.075 | 4 x 30 (cap) | 0.05, 0.40, 8.50, 13.03 (5) | 45.4, 31.6, 27.1, 43.9 | 24.9 / 13.8 | -903.1 MW | 96.1% | 65 | $33,968 |
| full, k10 | 800 | 127.6 min | 2,137 MB | 0.078 | 4 x 30 (cap) | 4.80, 0.82, 25.77, 16.57 (10) | 66.1, 47.3, 21.0, 60.9 | 24.7 / 13.8 | -1,804.1 MW | 95.8% | 130 | $68,045 |
| Jan 13 calls, k1 | 80 | 4.6 min | 323 MB | 0.055 | 2 x 30 (cap) | 1.88, 1.98 (1) | 16.8, 8.5 | 23.1 / 13.3 | -179.4 MW | 96.3% | 13 | $6,910 |
| Jan 13 calls, k5 | 400 | 27.8 min | 717 MB | 0.067 | 2 x 30 (cap) | 2.65, 3.24 (5) | 86.8, 29.0 | 23.8 / 15.2 | -906.5 MW | 96.5% | 65 | $35,075 |
| Jan 13 calls, k10 | 800 | 52.6 min | 1,212 MB | 0.064 | 2 x 30 (cap) | 4.80, 5.52 (10) | 126.4, 62.6 | 22.8 / 13.7 | -1,815.2 MW | 96.4% | 130 | $66,696 |

No run had a step at the price cap. Peaks against each fleet size's own M0 ceiling:

| fleet | exchange peak | ceiling | above the ceiling | ceiling relief from the recorded peak |
|---|---|---|---|---|
| 80 | 2,321.4 MW | 2,314.1 MW | 7.3 MW | 127.1 MW |
| 400 | 11,603.0 MW | 11,566.8 MW | 36.2 MW | 651.7 MW |
| 800 | 23,195.5 MW | 23,116.4 MW | 79.1 MW | 1,303.9 MW |

Operator net payout: $11,058, $56,317 and $111,586 for the full runs at 80, 400 and 800.

## In plain words

- **Convergence.** No gate met the stop rule at any size. Every gate ran to the 30-round cap, as every gate already
  did at 80 agents. Against the band scaled with the fleet (k MW), the pre-registered categories are:
  - **Jan 13 calls runs:** both gates in category (b) at 400 and at 800.
  - **Full runs:** gates 1 and 2 in (b). Gates 3 and 4 in (c): over the band at 400 (8.5 and 13.0 MW against 5) and at
    800 (25.8 and 16.6 MW against 10).

  The final dual residual grows with N: about 3 to 14 $/MWh at 80, 27 to 45 at 400, 21 to 126 at 800. In plain words,
  the price loop ends further from settled at scale. Even so, the system result per unit of fleet hardly changes:
  - gap share 96.1%, 96.1% and 95.8%;
  - peak above the ceiling 7.3, 7.2 and 7.9 MW per 80 agents;
  - the same settled prices;
  - harm in exact proportion (16% of agents harmed at every size, about $85 per agent).
- **Time.** Run time grows in proportion to N (0.071 to 0.078 s per agent-round). The full window takes about 1 h at
  400 and about 2.1 h at 800. That is under the 240-min cap, but over the PLAN's 2 x time-limit margin at 800.
  - On Dec 9 the same 80-agent run took 6 x longer on Maritime (4,370 s against 705 s, same results).
  - At that speed the 800-agent full window would take about 13 h.
  - So run time at scale depends on Maritime's speed, which varies.
- **Memory.** 414 MB, then 1.2 GB, then 2.1 GB: about 2.6 MB per agent. That is half of Small's 4 GB at 800. About
  1,500 agents would reach the limit.
- **Failures.** None. Every scaled agent registered under its own identity, with no rejects, and every roster check
  passed.
- **Cost.** Queues 1a, 1b and 2: $0.022 together. Queue 3 has no launcher cost log because of the crash. Its upper
  bound is 5 sandboxes x 3.2 h x $0.022/h = $0.35. The total for this work is at most about $0.37.
