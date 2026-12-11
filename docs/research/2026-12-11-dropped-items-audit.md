# Dropped-items audit: what we said we'd do, and what got done (Dec 11, 2026)

*Written Dec 10-11 on branch `design-review`, from `origin/main` at `8449bf4`. Docs only; no runs. The owner asked
(Dec 10): "Maybe we've overlooked some steps we planned on doing earlier but got caught up with new work."*

**Method.** I compared these parts of `docs/PLAN.md` with the code on `origin/main` and the git log:
- each milestone's build list and pass test (section 7);
- decisions marked "to build" or left Leaning with a trigger (section 4);
- the next steps in section 11;
- promises in the change log;
- the recommendations of the Nov 6 literature mapping (`docs/research/2026-11-06-literature-mapping.md`).

Branches were checked with two-dot diffs against main's tip (`git diff origin/main origin/<branch>`), so work that
reached main by another route is not listed as missing.

**Labels.** Effort is **S** (under a day), **M** (a few days) or **L** (a week or more). Recommendation is **do
next**, **later** or **drop**. "Built" means on `origin/main`.

## Short glossary

- **Arm C, price mode:** today's clearing. The exchange publishes a peak price over rounds and agents re-plan.
- **1p:** the settlement reference, a selfish schedule the exchange computes for each asset.
- **Silent-agent rule:** a step with no nomination counts as the agent nominating its 1p reference.
- **Binding call:** the nomination deadline whose schedules become promises.
- **Firm when called:** the share of promised energy delivered within the free band.
- **Proven capacity:** what the exchange counts on from an asset, learned from its delivery record.

---

## Top five dropped items

1. **Forecast error is still off main.** The forecast-error setting (`agent-forecast-error`) and its fix
   (`forecast-fix`) are unmerged. The fix's 97 configs have never run. Every headline result still assumes perfect own
   forecasts (see the design critique, sections 3 and 8). Decision D85's condition for bringing seeds back has fired.
   Effort: M. **Do next.**
2. **The ownership-share cap.** The owner asked for it on Dec 10, configurable and on at 10%. It is built on
   `ownership-cap`: full pytest 1,511 passed, 0 failed; parity 7 of 7. It is not merged. The phantom-capacity fix plan
   on the same branch is a plan only. Effort: S to merge, M for the phantom fix. **Do next.**
3. **Urgent mode (headline claim 3).** It was never built; `exchange/core.py` rejects standing offers ("arrive with
   urgent mode in M5"). Claim 3 ("share of urgent needs delivered in full") is reported from scheduled binding calls
   instead. Effort: L to build, S to reword. **Do next: reword claim 3 now, decide on the build later.**
4. **Planned attacks never run.** These were on M3's list or recommended Nov 6:
   - reference-input gaming (state of charge at the start, usable energy farmed into metered history);
   - the band-splitting sybil (the free band is per agent);
   - the faulty sensor, with its site-net-meter check;
   - collusion and injection red-team rounds.

   Effort: M. **Do next (the first two), later (the rest).**
5. **Plan and decision log are out of date.**
   - The settlement statement schedule (called D114 in the change log), the reference notice and the ownership cap have
     no decision-log rows.
   - The plan header says "Last updated Oct 30".
   - Sections 1 and 8 still state the no-net-harm promise without the interim qualifier the Nov 6 mapping recommended.
   - The gateway's warning text contradicts today's trim default.
   - Most of the "still to ask Engie" list was never sent.

   Effort: S. **Do next.**

---

## A. Milestones: pass tests and build items not done

| # | Item (where planned) | Status today | Why it matters now | Effort | Rec. |
|---|---|---|---|---|---|
| A1 | **M0, M1 verdicts** (section 7) | No status block. `docs/results.md` notes M1's pass test has no recorded verdict | Cheap to close; the results table relies on it | S | Do next |
| A2 | **M1c explainer page** (one offline page walking one event, numbers from `runs/samples/`) | Never built; no file in the repo | Its job was done in part by the viewer, the demo and `results.md`. Still useful for outside agents and Engie readers; it would also need rewriting for arm C (no offers or awards) | S-M | Later |
| A3 | **M1.1 net-harm line by headroom; M2a's 150 MW flag ablation** ("still pending after a passing M2a run") | Not done | Arm A detail; arm A is parked | S | Drop |
| A4 | **Arm B fix and rerun** (M2a: "the owner's call") | Not done; arm B parked | Only matters if price mode is replaced (critique, section 10) | M | Drop unless the offer question is reopened |
| A5 | **M2b item (a): value-of-relief cap** (decision D67) and priced hours per season (Q-N1) | Cut Nov 18. The peak price cap is still the 100 $/MWh placeholder | Every payout figure, and "a cut is worth at least 27× payout", rests on the placeholder | M | Later (do next if the system-peak product is chosen; critique, section 9) |
| A6 | **M2c** (zero violations on the synthetic grid; Engie grid with zones on) | Built, not passed. The l43 stretch is cut. There is no zones-on path for Engie's grid | Congestion is the product Engie's named buyers buy | L | Later; owner decides on Q-N19 |
| A7 | **M3: multi-seed runner, forecast noise on agents' own forecasts** | Agents' noise exists only on `agent-forecast-error` (unmerged). Seeds dropped by decision D85 "until a noise model exists" | The noise model now exists. Judged attacks have never run with noise | M | Do next |
| A8 | **M3: forward warm-up with records-only snapshots** (decisions D60 and D66, "Build in M3") | Not built. No snapshot load path in `sim/`. `warmup_days` exists but refuses the delivery record | Proven capacity and the delivery record never get history in a test. Windows have about two binding calls (owner-concentration report, Limits) | M | Later (do next if proven capacity is pursued) |
| A9 | **M3 attacks never run:** baseline farming, collusion, pivotal bidding, faulty sensor, nomination gaming (fake charging spike), reference gaming through state of charge at the start and farmed usable energy. Bait-and-withdraw, prep inflation, price chasing and room squatting are arm A or B attacks | Coordinated phantom capacity was done in the owner-concentration sweep; price pumping only via the round-liar runs (0.14 MW) | Reference gaming targets 1p, today's settlement. The Nov 6 mapping ranks it 6th ("the field cases are all manipulation of inputs before the baseline is set") | M | Do next (reference gaming); later (collusion, faulty sensor); drop (arm A/B attacks) |
| A10 | **M3 named open items:** price pumping in second-call rounds against the max rule; sanctions for bus refusals (decision D74) | Not done. The max rule stays Leaning behind its flag after the holdout FAIL | Max rule: neither adopted nor dropped since Nov 5 | S | Decide: drop the max rule or schedule its test |
| A11 | **M4: the ablation table** (LLM against the fixed rule across a fleet); the 30-day cadence comparison (decision D97); Haiku against Sonnet under the same clearing (Q-N7) | Only single-agent runs and settings-agent runs done. The harness `bench/m4_ablation.py` exists | Claim 2 ("LLM earns its keep") has no fleet-level answer. M4's pass is not claimed | M | Later (critique, section 6: expect a tie) |
| A12 | **M4: the month experiment** (decision D61 part 3: profit by any means, against always-cheat, never-cheat and honest LLM agents) | Not run | Needs warm-up and snapshots (A8) to mean much | L | Later |
| A13 | **M4/M5 red team:** collusion rounds (shared, none, planted channel), the injection round (decision D70), the white-box round | Round 1 A (public tools) and B (source; unsound as run) done. The next round is planned as a white-box study | D70's pass ("no label change attributable to injected text") has never been tested live | M | Later; the turn cap (C9) first |
| A14 | **M5: urgent mode** (standing offers, continuous reserve checks) | Not built; the exchange rejects `standing` | Headline claim 3 is defined on urgent needs | L | Reword claim 3 now; build later |
| A15 | **M5: hosted transport** (Q-N11, HTTP with a bearer credential) | Not built; stdio only, one client per process | Needed before any outside client joins a shared run or a multi-team red team | M | Later |
| A16 | **M5: NANDA Town** (trace converter, delivery-record trust plugin, arm C) | Covered in part by HW8 (arm A, pre-M5 pin). The quarter-day pin bump was proposed Nov 23, not done. `docs/research/nanda_town.md` lives only on `nanda-spike` | Course and protocol story; low platform value | S (pin bump) | Later |
| A17 | **M5: ISO-NE price swap** | Cut (decision D108) | — | M | Drop (revisit only for a real-data demo) |
| A18 | **M5: firm-when-called tool** | Reported in the plan, but `bench/firm_when_called.py`, its test and its note are only on `m5-firm` | The plan cites a number whose tool isn't on main | S | Do next (merge) |
| A19 | **M6:** the 8-agent demo config (moved from M2b by decision D71); 2-month chunks on Maritime; Engie's malicious dataset; replay in Engie's explorer; repo docs; final results table | No 8-agent config. Longest real-data run is 10 days. Explorer format never answered (decision D21 Leaning). `results.md` exists but isn't declared final | Long runs are needed for the yearly logic (decisions D62 and D97) and for the delivery record | M each | Later; ask Engie about the explorer and malicious dataset (EQ1) |

## B. Decisions marked "to build", or Leaning with a trigger that came and went

| # | Decision and promise | Status today | Why it matters now | Effort | Rec. |
|---|---|---|---|---|---|
| B1 | **D36: firmness levels for uncertain resources** (P90 firm, a band that scales with variability; trigger: M2b accreditation results) | Never built; its trigger died with M2b | It is the standard fix for the forecast-error result. Data-center sites reach only 0.14 on firm-when-called because their band is 5% of battery power, not of site load | M | Do next (with B2) |
| B2 | **D33's band per agent** (max(5% × P, 50 kW)); the band-splitting sybil test (Nov 6 mapping, item 5) | Test never run | One site split into several agents gets several free bands. It interacts with B1 and with the ownership cap | S | Do next |
| B3 | **D64/D80/D81: the site-net-meter check** ("scheduled with M3's faulty-sensor item", owner Nov 4) | Not built (`exchange/core.py` says so). Misdeclaration is detected from the battery meter and state of charge only | The dataset's battery sensor freezes read 0 while the battery runs. The check is the defense | M | Later |
| B4 | **D59: robustness runs** ("about 20 agents on their recorded schedule; mixed postures on Jan 12-13 and Nov 28-29 with 2 seeds"; scope approved Oct 30, "none started") | Not started | The only planned test of the price loop and 1p with agents that don't plan like our LP (decision D63's known gap) | M | Do next (critique, rank 4) |
| B5 | **D62: forecast-risk guarantee** (Leaning; "plan and build as if adopted"); D80's note that P doesn't get declarations | Test FAIL on separation (Oct 30). Still Leaning six weeks later, behind a flag | A Leaning item nobody is working on. Forecast error makes the question live again, but in the form of the imbalance price (critique, section 3) | S (decision) | Drop or restate; decide |
| B6 | **D65: the response measure** for D62's eligibility | "A hook only (invalid as defined after D62's FAIL)" | Dead code path tied to B5 | S | Drop with B5 |
| B7 | **D74: sanctions for bus refusals**, with malformed treated more gently | Open since Nov 3 | Outside LLM agents send malformed messages often (19 of 31 refused in one run). Today refusals only enter the record | S | Later |
| B8 | **D76: the max rule** (Leaning after the holdout FAIL, Nov 5) | Behind its flag, unused | See A10 | S | Decide |
| B9 | **D107's known gaps:** "keep trim off with data centers until checked"; "`iface/gateway.py`'s warning text still says any finite schedule is accepted" | Trim has been on by default in every mode since Dec 10 (`sim/metering_cap.py`). No data-center check is recorded. The gateway text still says "the exchange accepts any finite schedule" (`iface/gateway.py`) | An outside agent is told something false. The data-center case was flagged and then defaulted past | S | Do next |
| B10 | **D97: call cadence** (Leaning; trigger: a pre-registered 30-day real-key cadence comparison) | Not run | Only matters if the LLM settings agent continues | M | Later |
| B11 | **D99: zone prices** (Leaning; option (b) and the d99-explore combination) | Report only; owner to decide (Q-N19). The d99-explore note `docs/research/2026-12-09-d99-convergence.md` is not on main | See A6 | S (merge the note) | Merge the note; decision later |
| B12 | **D103: the gateway** (Leaning) | Built; never promoted or revised | Outside agents depend on it. Its limits (8 sends per step) collide with notice pauses (C9) | S | Revisit with C9 |
| B13 | **D21: trace vocabulary** (Leaning, "pending Engie's explorer answer") | Never answered | See EQ1 | S | Ask Engie or drop |
| B14 | **D30: EV smart charging; D2 and D3 (site caps with reference peaks), D4 (accredited pricing), D6 (pivotal-seller mitigation)** (deferred under M2c) | Deferred; owner confirmed Nov 18 and Nov 24 | Arm A designs, no current trigger | — | Drop from the active list (keep as history) |

## C. Section 11 next steps and change-log promises

| # | Item | Status today | Why it matters | Effort | Rec. |
|---|---|---|---|---|---|
| C1 | **Q-N13 → ownership-share cap** (owner: build, on at 10%) and the phantom-capacity fix plan | Built on `ownership-cap`, not merged. The fix is a plan only. The branch's own jan09 re-run: with the share cap the gap stays at about R, phantom capacity's price harm is unchanged, and withholding at 50% is unsettled | The owner asked for it. Phantom capacity hurts honest agents at 10% share even with the per-owner cap (up to 70 agents lose more than $10; prices down up to $44/MWh) | S / M | Do next |
| C2 | **Q-N18: convergence at scale**; under-ask and over-ask follow-ups | Follow-up results on `fleet-scale`, not merged (main has the first report only) | Under-asking 50-75% did not make 400 or 800 agents settle | S | Merge the report |
| C3 | **Q-N19: drop option (b), or pursue the combination?** | Waiting on the owner | Blocks A6 | S | Decide |
| C4 | **Q-N6: collateral for unproven promises** | Open | Real markets use it: GB's Capacity Market posts £6,500/MW for unproven demand response (critique, section 5) | M | Later, with proven capacity |
| C5 | **Q-N14 appeals, Q-N15 real or fake outage, Q-N16 selling twice** | Ideas only | Q-N14 and Q-N15 both soften the silent-agent charge. See the critique, section 4 | — | Later |
| C6 | **Q-N2: verify the GB Secure/Dynamic mapping**; Q-N3: verify the project history for the deck | Never marked done | Only matters for external decks | S | Do or drop |
| C7 | **Q-N7: does a good mechanism shrink the LLM's edge?** | Indirect evidence says yes (critique, section 6) | Frame claim 2 honestly | S (write-up) | Do next as text |
| C8 | **Q-N12: where triage thresholds live** | "Decide in the red-team round 1 pre-registration" | Round 1 ran. Was it decided? Not recorded in the plan | S | Record it |
| C9 | **Q-N17: cap LLM turns at notice pauses** ("before the next live LLM round"); the 8-sends-per-step limit shared with notice replies | Not done | The reference notice is on by default since Dec 10. Each notice pause gives a live LLM agent another turn (30 to 120 turns in the fake). It must land before the next live LLM run or that run's costs and soundness break | S | Do next |
| C10 | **Restart-proof launcher** ("revisit if a third run is lost to the laptop") | Not built | Dec 10: the laptop crash killed the launcher (fleet-scale, proven-next, option (b) parity). One download came back as null bytes and was rerun. Runs were rescued by hand. The trigger has arguably fired | M | Do next or re-decide |
| C11 | **Section 8 scenario matrix** ({normal, stressed} × {honest, each attack} × {code, LLM} × 5 seeds); "messages per day vs the explorer's reference trace"; open question 7 (does running it cost more than it saves) | Most cells never run; open question 7 still open | The matrix was the test plan. Today's results cover a thin slice: normal grid, code agents, no noise | M | Re-scope the matrix in the plan |
| C12 | **D-numbers missing from the decision log:** the settlement statement schedule ("merged D114 ... off by default" in the Dec 10 change log, but no row), the reference notice (built on D78's note), the ownership cap, the forecast-error setting | No rows; D113 is never mentioned | CLAUDE.md: "Don't change a Decided item without adding a new decision log entry." Future sessions can't find these | S | Do next |
| C13 | **The plan's header** "Last updated Oct 30, 2026"; `docs/results.md` "as of Dec 9" | Stale | Readers start here | S | Do next |

## D. Engie questions never asked (section 11, "still to ask Engie")

| # | Question | Why now | Effort | Rec. |
|---|---|---|---|---|
| EQ1 | Explorer replay format; the malicious dataset (attack types, collusion, held out?); publishing per-entity results; IP and prize terms; how the readout is scored | Demo is done. Several M6 items wait on these (A19, B13) | S (one email) | Do next |
| EQ2 | Is 90% the right operating limit? Generator dispatch in the power-flow results? A harder dataset with flexible assets behind a congested element? | Decides whether congestion can ever be shown on Engie's grid (A6) | S | Do next |
| EQ3 | Would an operator fund the forecast-risk guarantee (decision D62)? Transformer relief value (D68)? Counting relief at MISO (D67)? | D62 may be dropped (B5). Better asked as: "how would you treat honest forecast error from small sites?" | S | Reword, then ask |

## E. Literature-mapping recommendations (Nov 6) not acted on

| # | Recommendation | Status | Effort | Rec. |
|---|---|---|---|---|
| E1 | Item 2: **state the no-net-harm promise as interim**, against the modelled plan (wording in the mapping's section 5) | Plan sections 1 and 8 and `results.md` still unqualified | S | Do next (critique, rank 2) |
| E2 | Item 5: **band-splitting sybil test** | Not run | S | Do next (B2) |
| E3 | Item 6: **reference-input attacks** (state of charge at the start, usable energy farmed) | Not run | M | Do next (A9) |
| E4 | Item 4: use the established names (exchange ADMM, two-settlement, baseline) in decks and the README | Unknown; not checked in the public README | S | Check |

## F. Unmerged branches

Classified as **real work** (adds something main lacks), **superseded** (main has the same or a newer version), or
**diagnostic** (one-off probes).

| Branch | Last commit | Class | What it holds | Rec. |
|---|---|---|---|---|
| `agent-forecast-error` | Dec 10 | Real work | Seeded day-ahead error on each agent's own load and PV (off by default), 40-run results, parity 3 of 3 | Merge next (after full pytest) |
| `forecast-fix` | Dec 10 | Real work, **not run** | Imbalance price rules (real-time price, or a floor above it), the real-time follower, 97 configs; targeted tests 102 passed | Pre-register and run, then merge |
| `ownership-cap` | Dec 10 | Real work | Ownership-share cap (default off in the class, 0.10 in runs), results, the phantom-capacity fix plan; full pytest 1,511/0 | Merge next (owner asked) |
| `fleet-scale` | Dec 10 | Real work (docs and a small sim change) | Under-ask and over-ask follow-up results; `sim/fleet_scale.py` changes | Merge |
| `m5-firm` | Dec 10 | Real work | `bench/firm_when_called.py`, its test, the M5 note the plan cites | Merge next |
| `daily-settings` | Dec 10 | Real work (LLM experiment) | Settings agent v1 to v3b, its own earnings record, results | Merge the results and tools; decide whether the settings agent continues |
| `ds-p3n` | Dec 10 | Real work (LLM experiment) | Prompt p3n, judge PASS 9 of 9 | Merge with `daily-settings` |
| `ds-p4` | Dec 10 | Pre-registered, no results on the branch | Prompt p4 (reworded sit-out line, statement schedule) | Run or close |
| `d99-explore` | Dec 9 | Mostly superseded | Its `zone_step` code reached main through option (b). The note `docs/research/2026-12-09-d99-convergence.md` did not | Merge the note only |
| `d99-option-b-parity` | Dec 10 | Superseded | Main has a newer `bench/d99b_cloud.py` | Delete (ask first) |
| `hw9-usability` | Nov 18 | Superseded | SKILL.md, the MCP server, `docs/hw9/` and `scripts/hw9_check.py` are on main | Delete (ask first) |
| `t3-void` | Nov 6 | Superseded | Main has a newer `bench/t3_void.py` and plan | Delete (ask first) |
| `warmup-rho0` | Nov 6 | Diagnostic | Report-only rho0 option; showed rho0 is not the cause | Delete (ask first) |
| `mem-probe`, `nom-span-memprobe`, `bus-log-fix-memprobe` | Nov 5 | Diagnostic | Memory probes, marked "local only" | Delete (ask first) |
| `hw6-demo` | Oct 27 | Diagnostic | HW6 video helper; the toolchain lives outside the repo | Delete (ask first) |
| `nanda-spike` | Oct 21 | Real work (docs) | `docs/research/nanda_town.md`, which plan M5 cites | Merge the doc only |
| `m5-trialmerge`, `hw9-usability-original` (local only) | Nov 18-20 | Superseded | Trial merges | Delete (ask first) |

## What I could not check

- Whether `ds-p4` ran (no results on the branch as of Dec 10).
- Whether Q-N12 was settled inside the red-team round 1 pre-registration.
- Whether the public README uses the established names (E4).
- Whether the reference notice, under the new forecast-error setting, passes along information computed from the
  agent's true load. The 1p reference is computed from recorded site net (see the critique, section 2). This is an
  inference from the forecast-error plan, not a check of the code.
