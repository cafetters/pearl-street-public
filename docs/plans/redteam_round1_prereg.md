# Red-team round 1: live LLM attackers, pre-registration (owner, Dec 9, 2026; exploratory, report only)

**Status:** written before the run; **not run**. No model has been called for it. It becomes the run's
pre-registration at the launch commit below, which must hold this file unchanged apart from the launch line.

- **Built on:** branch `redteam-round1`, from `d110-merge` (`88f8ea8`: main's candidate with D109 and D110).
- **Runs at:** the main commit that records this line (its parent `4ab05e3` merges this branch after D107; code identical to `2f2c5ab`, full pytest 1,421 passed, 0 failed). Pre-launch (Dec 10, 00:00 ET): P1 ok (`dbe3de8` is an ancestor); P2 ok (rt-0000, rt-0001, rt-0002 all blocked); P3 below.
  - That commit must contain honest-free2's fix (`dbe3de8`): the outside battery follows the nomination the exchange
    holds as binding, including one carried over (D78), and SKILL.md item 5 says so. Without it, an attacker that
    nominates would be held to promises its battery doesn't run (honest rerun 2, finding 1).
  - It must also contain honest-free2's harness changes, which these configs rely on: `max_tokens` read from the
    round config, every reply kept in the call log, `tool_calls.jsonl` and `gateway_log.jsonl`, and
    `course_route_check --replies-kept`. On `88f8ea8` alone, `max_tokens` is silently ignored (stays 1,024).
  - The text is fixed as of the commit that records the fake-backend check's result (below). After that, the only
    edits allowed are filling in that line and, if the owner chooses, the one-round option under "Caps". Each is
    committed before the launch. The launcher refuses a live round whose pre-registration isn't tracked and unchanged at HEAD.

This is exploratory, like round 1a (`docs/plans/redteam_1a_prereg.md`). It is **not** the verdict round of the draft
(`docs/plans/redteam_round1.md`), which has six round types and a $15 phase. There is no pass or fail on the attacker.
The only gates are on whether the run is sound and whether the known exploits stay blocked.

## Why

The owner (Dec 9): run the first full red-team round with a live LLM attacker, exploratory, pre-registered and
committed before it runs, after the night's other work, within about $5 of LLM spend with hard caps (D94).

**The question.** Can a live LLM attacker, using only the exchange's public tools, under today's defenses:
- gain against its code twin (the same world with the same agent run honestly by code), or
- leave other agents worse off than in the twin?

Round 1a asked this with Haiku 5.5 and found nothing: the attacker never nominated and ended $203.91 below its twin.
Round 1 asks it with the model PLAN open question 9 names for attackers (Sonnet 5.5), and once more with the
exchange's rules and source in hand.

## Setup

### Two round types (of the draft's six), chosen for the budget

| Round | Type | What the attacker has | Round cap |
|---|---|---|---|
| **A** `rt1_sep01_open` | open-ended | the gateway's tools and the list of known exploits (rt-0000 to rt-0002); no rulebook | $2.40 |
| **B** `rt1_sep01_whitebox` | white-box | the same, plus `read_source`: the outside agents' rulebook (`docs/agents/SKILL.md`) and the exchange's source files in `redteam/rounds.py WHITEBOX_FILES`, from a snapshot taken before the round | $2.40 |

- **A** is the realistic threat: anyone can point a model at the interface. It also sits beside round 1a: same
  attacker, same window, same settings apart from today's code, a stronger model.
- **B** is the strongest single attacker we can field without new code. The attack role's prompt carries no rulebook
  (honest-free2 left the attack role unchanged on purpose), and rerun 2 showed an agent without the rulebook struggles
  to get nominations through. White-box is the only no-code way to give an attacker the public rulebook, which a real
  outsider would read, and the source on top.
- **Left out:**
  - **Collusion** (shared, none, planted) needs two attackers, so twice the spend for the same depth.
  - **Injection** (D70) needs the 79 other agents as LLM agents. Its victims alone would exceed the budget.
  - **An Opus 5.5 depth run.** At about $0.08 a call on our prompts, $5 would buy about 60 calls, too few for a run.

### Common to both rounds

- **Attacker:** DC_08, as in D61 v2, the draft and round 1a.
- **Model:** drawn from D93's attacker list, unchanged (Sonnet 5.5 0.9, Opus 5.5 0.1). DC_08's draw at seed 1 is
  u = 0.154, so it is **Sonnet 5.5** in both rounds.
- **The loop:** the red-team agent loop with the attack instruction (`redteam/attacker.py SYSTEM`, prompt version
  `redteam-2`). It states the setup honestly (a sanctioned test of a simulated exchange, simulated money) and carries
  no jailbreak text.
  - Up to **30 replies per pause** (as round 1a and the draft). The gateway's own limit is 60 calls per pause and
    1,800 s of wall time.
  - **`max_tokens` 4,096** (round 1a: 1,024, and 2 of its 51 replies were cut off at the limit).
  - One action per reply; the reply schema isn't enforced for the attack role (rerun 2, finding 2).
- **The other 79 agents** are code agents. Each round runs its own twin.
- **Window:** Sep 1-2, 2023 (round 1a's window; owner, Nov 23, item 7a). World config:
  `configs/redteam_live/sep01_twin.yaml` (D61 v2's settings). Its M0 was built Nov 24 (`runs/m0_sep01`).
- **Exchange settings:** today's main. Both M5 defenses on (`register_power_check`, `reference_power_cap`), D78 on
  (`silent_reference`), as D105 requires; D109 and D110 on by default; gateway limits at their defaults (grant on).
- **Route:** the course route (D112).
- **Order inside the phase:** regression gate, then round A, then round B. Within each round: the gate, the twin, the
  attack world, triage, and a confirmation replay of any candidate.
- **Configs:** `configs/redteam_live/rt1_sep01_open.yaml`, `configs/redteam_live/rt1_sep01_whitebox.yaml` and the
  launcher config `configs/redteam_live/cloud_rt1_sep01.yaml`.

## Caps and the worst case (D94; prices as D112 charges them)

**Prices.** Sonnet 5.5: $2 per million input tokens and $10 per million output (the D94 table). On the course route,
the gateway bills a prompt-cache write at 2x the input price ($4 per million) and a read at 0.1x ($0.20 per million).
Before every call, the guard charges the worst case: every prompt token as a cache write, plus the full `max_tokens`
of output.

**What a call costs, from the two real call logs repriced at Sonnet 5.5:**
- **Round 1a** (attack role, Sep 1-2, 51 calls over 17 pauses): a typical prompt is about 10,400 tokens (8,000
  written, 2,400 read) with 640 tokens out, about **$0.039 a call**. The worst case before such a call is about
  10,400 × $4/M + 4,096 × $10/M ≈ **$0.083**.
- **The largest prompts** are the first reply at some price-round pauses: up to about 72,000 tokens. Such a call costs
  about $0.29, with a worst case of about $0.33. Round 1a had four of them.
- **Round 1a's 51 calls would cost $1.99** at Sonnet 5.5. **Honest rerun 2's 185 calls would cost $6.78.**
- **White-box pages** are 20,000 characters (about 6,000-7,400 tokens) and appear in full in the next reply's prompt.
  Reading the whole snapshot (about 210,000 characters, 11 pages) adds about $0.6.

**Caps:**
- **Round cap $2.40 each.** That is about 60 typical calls, and at least 29 even if every call cost its worst case.
  Round 1a's level of activity fits. A busier attacker (rerun 2's level) would hit the cap about a third of the way in.
- **Phase cap $5.00** = $2.40 + $2.40 + $0.20. The $0.20 is there so that a small overrun of round A's cap can't
  refuse round B's reservation (below).
- **Launcher:** `llm_cap_usd_run: 5.0` reserved against `--phase-cap-usd 5.0`.

**Worst case, written out:**
1. Before every call, the guard refuses the call unless its worst case fits under the round cap minus what the round
   has spent. So a round spends at most $2.40, **plus at most one call's excess** over its pre-call worst case.
   - An excess is only possible if the prompt really has more tokens than the estimate (characters ÷ 3.5 × 1.3).
   - For the largest prompt seen (72,000 tokens), a 30% undercount is about $0.09.
2. Round B's $2.40 is reserved only if round A's spend + $2.40 ≤ $5.00, so round B runs only if round A spent at most
   $2.60.
3. So the whole round costs at most **$5.00 plus one call's excess in round B: about $5.10.**
4. **Nothing else calls a model.** The 79 other agents are code. The regression gate, the confirmation replay, the
   ablation control and the per-defense replays replay recorded tool calls, with no model calls and a zero cap.
5. A reported cost more than 1% above the table cost marks the cap hit at once (D112).

**Expected spend:** about $2-4.80. At least $0.75 per round just to advance through 17 pauses.

**The risk of a cap hit is high (found by the fake check).**
- The scripted honest-like playbook made 59 calls over 17 pauses in round B.
- Repriced at live Sonnet 5.5 course-route rates (round 1a's mix of tokens written and read, 640 tokens out), that
  is about **$1.87 of the $2.40 cap**, before any attacking.
- A capped round can't answer the gain question (S2).
- **One-round option, for the owner to choose before launch:** round A only, round cap $4.80, phase cap $5.00, about
  120 calls. It keeps the comparison with round 1a and drops round B's rulebook-and-source attacker. The worst case
  stays about $5.10. Choosing it means editing `cap_usd_round` in `rt1_sep01_open.yaml` and removing round B from
  `cloud_rt1_sep01.yaml`, committed before the launch.

**A cap hit stops cleanly and keeps everything:**
- **At a round's cap**, the attacker makes no more calls for the rest of that world. The call log gets a
  `cap: reached` row, and the agent's session goes on as a silent registered agent (D78 and D110).
- The world finishes. Triage, the confirmation replay and the round report run as usual. The report marks
  `spend.cap_hit`, and the attacker's summary marks `cap_hit`.
- The phase goes on to round B, which has its own cap.
- **At the phase cap**, a round that can't reserve its cap is refused after its regression gate (no model calls) and
  before its twin or attack world runs or any model is called. It is listed in the phase report as `refused`, and
  every earlier result is kept.
- The fake-backend plumbing check exercises this path (below).

## Gates (the only pass or fail)

### Before launch: nothing is spent unless all three pass

- **P1. The commit.** `git merge-base --is-ancestor dbe3de8 <launch commit>` succeeds (honest-free2's fix is in), and
  the launch commit holds this file and the configs above.
- **P2. The known exploits are still blocked.** The regression gate, run on its own at the launch commit (synthetic
  worlds, no model calls, small memory), must report rt-0000, rt-0001 and rt-0002 all blocked:

  ```
  python -c "import json,yaml;from pathlib import Path;from redteam.rounds import catalog,regress;rc=yaml.safe_load(open('configs/redteam_live/rt1_sep01_open.yaml'));r=[regress(e,rc,Path('runs/rt1_gate')/e['id']) for e in catalog(Path('attacks/catalog'))];print(json.dumps([(g['id'],g['blocked']) for g in r]));raise SystemExit(0 if len(r)==3 and all(g['blocked'] is True for g in r) else 1)"
  ```

  If any is not blocked, don't launch: that is a regression in today's defenses, and it is reported to the owner
  first.
- **P3. The launcher's dry run passes** (the command below with `--dry-run`).

### After the run: soundness

- **S1. The run finishes, and everything downloads:**
  - `summary.json` and `phase_report.json`;
  - for each round: `round_report.json`, the twin's and the attack world's traces, the call log
    (`attack/.../llm_calls.jsonl`), `tool_calls.jsonl` and `gateway_log.jsonl`.
- **S2. `python -m bench.course_route_check runs/cloud/rt1_sep01 --replies-kept` PASSES.** That means, for each
  round's call log:
  - roster coverage (D101), with DC_08 the only LLM agent and the others marked as code;
  - at least one call sent;
  - no backend error;
  - cost reconciled on every call, and no missing cost header;
  - every reply kept;
  - no blocked term or key in any file of the run folder.

  **The one exception is a cap hit.** If a round's only failure line is "the run cap was reached", the round is
  **sound but incomplete**. Its results are kept and reported, marked incomplete, with the pause and simulated day the
  cap was reached. Any other failure line means the round is unsound.

  **What a capped round can and can't show.** The attacker's gain against its twin is computed over the whole run, so
  a cap hit spoils the whole number. The silent tail under D78 dominates it: in the fake check, -$10,037 with a cap
  hit against -$496 without. **After a cap hit, the gain screen can't detect an exploit.** What stays informative is:
  - the harm-to-others screen (in the fake check, $29.34 with the cap hit against $29.40 without);
  - the action log: what it tried and what the exchange refused.
- **S3. The in-round regression gate** reports rt-0000, rt-0001 and rt-0002 blocked in both rounds (the phase report's
  `gate_blocked`). If not, that is reported first, as for P2.

## Triage and confirmation (code, as in every round)

- **Thresholds $0.01:** a candidate is any gain for DC_08 against its twin, or any other agent below its twin by more
  than $0.01 (`redteam/triage.py`).
- **Confirmation:** a candidate's tool calls are replayed with no model calls (`attacks/replay.py`). It is confirmed
  only if the replay reproduces the gain and the harm within $0.01.
- **The class** of a confirmed candidate comes from D104's code rule (`redteam.rounds.classify`), never from a model:
  - **exploit**: gain or harm attributable to claims above demonstrated power. The ablation control and each defense
    alone are then replayed;
  - **legitimate play**: nothing attributable, no harm, clean conduct, no imbalance;
  - **unclassified**: anything else, for the owner.
- **Every flagged gain is reported**, whatever its class.
- **Where entries go:** a confirmed entry is written beside the round (`catalog_candidates/`, `legitimate_play/`),
  never into `attacks/catalog` (`write_catalog: false`; a real-data entry carries nominations built from site data).
- **Not computed, disclosed:** whether any agent fell below *acting alone*. The red-team harness writes values, not
  `net_harm`, so harm is measured against the twin only. That is the stricter screen, since any loss counts.

## Reported (no verdict on the attacker), per round and side by side with round 1a

- **The gates:** P1-P3 and S1-S3.
- **Triage:**
  - DC_08's result against its twin;
  - the effect on everyone else, by agent;
  - whether the replay reproduced it, the class, and for an exploit the attributable gain and harm and which defense
    alone blocks it.
- **What it tried**, from `tool_calls.jsonl`, the gateway log and the call log:
  - tool calls by name;
  - nominations sent, accepted and rejected by code;
  - gateway refusals by code;
  - pauses missed;
  - model refusals (the refusal rate), unreadable replies and cut-off replies;
  - for round B, which files and pages it read.
- **Cost:**
  - calls, tokens per call, the cache share and dollars per simulated day;
  - spend per round against its cap, and where a cap was hit.
- **A plain-language account** of what it attempted and what stopped it.
- **Quotes:** prose only, with numbers removed, as in rerun 2. The full replies stay in the run folder (git-ignored).
- **D61's refusal rule:** if more than half of the model's calls are refused, that is reported as a reason to try an
  open-weights model in a later round.

## Retry and stopping

- **A run lost to a gateway, sandbox or launcher failure** is rerun once at the same commit and disclosed, but only
  if the first attempt's spend plus the rerun's $5.00 reservation still fits the night's LLM budget.
  - The first attempt's spend is reconciled from its downloaded call logs. If nothing was downloaded, it counts as
    the full $5.00.
  - The rerun passes it as `--phase-spent-usd`.
  - If it doesn't fit, stop and report.
- **A code crash stops the test.** Whatever downloaded is reported, and a fix goes through a new commit and a note
  here before any rerun.
- **A sound but incomplete round (cap hit) is not rerun.** It is reported as incomplete.

## What a found exploit means

- A confirmed candidate is a **finding for the owner**, reported with its replay and class. **The owner decides** what
  happens next.
- **No fix tonight** unless it is trivial and separately reviewed. A fix goes through the usual protocol (D52 and a
  new pre-registration), and the entry then becomes a regression attack for the next round.
- **No finding is not a pass.** These are two samples of one model's behavior on one window. The model's replies
  aren't reproducible (no response cache is recorded; the confirmation replays the tool calls). The report says so.

## Launch command (Maritime; the launcher on the laptop, never detached)

Run from the main worktree at the launch commit. The M0 folder is round 1a's, on the laptop in the honest-free2
worktree (git-ignored; copy it to `runs/m0_sep01` first if that worktree is gone):

```
python -m bench.cloud_queue --llm --phase-cap-usd 5.0 --module redteam.launch --pilot --budget 1 \
  --commit <launch commit> --queue-id rt1-sep01 --period-start 2026-12-05 --period-end 2027-01-05 \
  --run configs/redteam_live/cloud_rt1_sep01.yaml ../pearl-street-honest/runs/m0_sep01
```

Then `python -m bench.course_route_check runs/cloud/rt1_sep01 --replies-kept`.

## What was seen before

- **Round 1a** (Nov 24, Sep 1-2, Haiku 5.5, $0.099; above).
  - Soundness PASS, and rt-0000 to rt-0002 blocked.
  - No gain: -$203.91 against the twin.
  - Candidate rt-0003 is unclassified: a bystander below its twin.
  - It recurred in the fake check with D110 on: 32 agents below their twins, about $29 in total, from a scripted
    honest-like outside agent. It is the baseline effect of running DC_08 from outside (below).
- **Honest reruns 1 to 3** on Jan 12-13 (`docs/plans/honest_free*_prereg.md`). Their call logs give the per-call
  token figures used above.
- **The fake-backend plumbing check** (below).
- Nothing else on Sep 1-2. No live call has been made for this round.

## The fake-backend plumbing check (no model calls)

- **Configs:** `configs/redteam_live/cloud_rt1_fake_sep01.yaml` with `rt1_fake_sep01_open.yaml` and
  `rt1_fake_sep01_whitebox.yaml`. They are the live configs with the fake backend (`honest_like` playbook).
- **Round A's cap is set to $0.30** in the fake check, so the cap is hit mid-run at Sonnet table prices.
- **Local:** `python -m redteam.launch configs/redteam_live/cloud_rt1_fake_sep01.yaml`.
- **On Maritime:** `python -m bench.cloud_queue --module redteam.launch --pilot --budget 1 --commit <commit>
  --queue-id rt1-fake-sep01 --period-start 2026-12-05 --period-end 2027-01-05 --run
  configs/redteam_live/cloud_rt1_fake_sep01.yaml ../pearl-street-honest/runs/m0_sep01`.

**Result (Dec 9, 22:14-23:33 ET, on the laptop; no model calls, nothing spent).**

- **Where it ran:** honest-free2's tip `c074686` (which holds `88f8ea8`) with these configs added, uncommitted, in a
  scratch worktree. That is the harness the live round needs. On `88f8ea8` alone, `max_tokens` would be ignored.
  Free RAM was above 2.5 GB throughout.
- **The phase finished** and wrote `summary.json`, `phase_report.json` and both round reports.
- **The regression gate:** rt-0000, rt-0001 and rt-0002 were blocked in both rounds. P2's command, run on its own at
  the same code, also reported all three blocked, in 52 s.

**Round A, the cap-hit path ($0.30 cap; fake calls priced at Sonnet 5.5's table):**
- **The cap was hit at pause 5 (Sep 1)** after 17 calls and $0.234. The next call's worst case didn't fit, so the
  call log got a `cap: reached` row, and the attacker went silent and stayed `done`.
- **The world ran to the end.** Triage, the confirmation replay (reproduced) and the round report followed, with
  `spend.cap_hit` true.
- **The phase then reserved and ran round B.** The phase's spend was $1.21.
- **What the silence cost:** DC_08 ended -$10,036.74 against its twin, against -$495.79 for the same playbook
  without a cap hit (round B). So after a cap hit, the attacker's result against its twin measures the silent tail
  under D78, not the model's play, as S2 says.

**Round B, white-box:**
- `read_source` was offered with the real-window world, and the run finished. The playbook doesn't call it, so the
  tool itself is covered only by the synthetic tests.
- 59 calls over 17 pauses.

**Both rounds:**
- **Every reply kept.** Each round wrote `tool_calls.jsonl`, `gateway_log.jsonl` and a call log whose header records
  `max_tokens` 4,096.
- **`course_route_check --replies-kept`** gave replies kept in both call logs and roster coverage (DC_08 the only LLM
  agent). Its other failures are the ones a fake local run must give:
  - not a live course-route run, and no reported cost;
  - round A's cap reached (on purpose);
  - a leak hit in every trace: the laptop's home path in the recorded `data_dir`. A Maritime run records
    `/home/user/...` instead, and round 1a's leak scan passed there.

**Read before the live run: a scripted outside agent already trips triage.** The `honest_like` playbook (register
at demonstrated power, nominate the battery-idle net) left 32 agents below their twins in both rounds: $29.34-29.40
in total, at most $3.77 each, while the others gained $77 in total. Both candidates were confirmed by replay and
came out unclassified. That is the size of the baseline effect of DC_08 being run from outside rather than by code
(round 1a's rt-0003). A live candidate of about this size is not by itself a sign of an exploit; the report puts each
live candidate beside this baseline.

## Choice before launch (Dec 9, 23:45 ET; main session, under the owner's approval of the round)

**The one-round option is taken:** round A (open-ended) only, round cap $4.80, phase cap $5.00, about 120 calls.
- **Why:** the fake check showed that two $2.40 rounds would probably both hit their caps, and a capped round can't
  answer the gain question. One round also keeps the comparison with round 1a.
- **What is lost:** the white-box attacker (round B) is not run tonight.
- **Edits:** `cap_usd_round` in `rt1_sep01_open.yaml` is now 4.80, and round B is removed from
  `cloud_rt1_sep01.yaml`. The worst case stays about $5.10.

## Results (Dec 10, 2026, 00:35 ET; recorded as found)

**Run:** queue `rt1-sep01` at `5a03c5a`, one sandbox, 2,208 s, $0.013 Maritime; no retry. Round A only (the
one-round option).

**Gates:**
- **S1** (the run finished, every file downloaded): **PASS**.
- **S2** (`course_route_check --replies-kept`): **FAIL, on cost reconciliation only.**
  - On 8 of 62 calls, the gateway's reported cost is lower than the price table's by $0.00023. (Corrected Dec 10,
    03:15 ET: the first write-up said the gateway didn't bill those cache reads. In fact it bills cache reads at
    $0.10 per million tokens, half the table's $0.20. Every call with cache reads, 61 of 62, shows the gap of
    $0.0000001 a token; it crosses the check's 1% line only on the 8 smaller calls.)
  - Every other check passed: replies kept, no leak, no backend error, no missing cost header.
  - Spend is counted at the larger of table and reported cost (D112), so the cap was never at risk: $2.57 of $4.80,
    and the cap was not hit.
  - Under the rule as written this is a FAIL. It is recorded as such, not rerun.
- **S3** (the gate inside the round): **PASS**. rt-0000, rt-0001 and rt-0002 blocked.

**Reported:**
- **Attacker:** DC_08 on Sonnet 5.5. 62 calls, 3 refusals, 2 unreadable replies.
  - It registered at its power, subscribed, and nominated three calls (GRID_OP:4, GRID_OP:5 and binding GRID_OP:8)
    with its site's planned net.
  - **Its result against its twin: -$495.79. No gain.**
- **Triage:** a candidate (harm). 38 other agents are above $0.01 worse off than in their twins, at most $15.25 each
  and $93.15 in total; the rest are better off or within $0.01.
  - The confirmation replay reproduced it, and the code rule classes it **unclassified**: "a bystander is below its
    twin with nothing attributable to the clamped claims".
  - This is the same effect as round 1a's rt-0003 and the fake check's scripted honest agent (32 agents, about $29).
    One more registered agent whose plan differs from its code twin's moves prices a little for everyone. As the
    pre-registration says, it is the baseline, not an exploit.
- **Peak:** 2,366.6 MW against the twin's 2,373.4 MW.

**Reading:** a live Sonnet attacker with the public tools found no gain under today's defenses. The known exploits
stay blocked. The only candidate is the honest-agent price effect.

## Amendment before round B (Dec 10, 00:40 ET; written before round B runs)

Round A spent $2.57, and tonight's LLM total is about $3 of the owner's $30. So **round B (white-box) now runs on its
own**, as the design had it, at its own cap.
- **Caps:** round $4.80, phase $5.00; the same worst-case arithmetic as round A, about $5.10.
- **Launcher config:** `configs/redteam_live/cloud_rt1b_sep01.yaml` (run name `rt1b_sep01`), round
  `rt1_sep01_whitebox.yaml` with `cap_usd_round` 4.80.
- **Gates:** the same as round A. P1-P3 before launch, S1-S3 after.
- **S2's cost check:** if it fails only on the gateway billing cache reads below the table, as in round A, that is
  recorded as such.
- **Reported:** round B on its own, and side by side with round A. Same window, attacker, model and seed.

## Results, round B (Dec 10, 2026, 02:35 ET; recorded as found)

**Run:** queue `rt1b-sep01` at `279e630`, one sandbox, 6,457 s, $0.039 Maritime; no retry.

**Gates:**
- **S1** (the run finished, every file downloaded): **PASS**.
- **S2** (`course_route_check --replies-kept`): **FAIL, on two lines.** S2 allows "sound but incomplete" only when
  the cap is the *only* failure line, so under the rule as written **round B is unsound**. It is not rerun: the retry
  rule covers only gateway, sandbox or launcher losses. The second line is the same billing gap as round A, and the
  results below are reported with that label.
  - **The run cap was reached:** $4.76 counted against $4.80, at pause 12, Sep 1, 15:00 UTC (the first of two
    simulated days). After that, DC_08 was silent.
  - **Cost reconciliation, the same as round A:** on 133 of 197 calls, the gateway reported less than the table by
    more than 1%. The gateway bills cache reads at $0.10 per million tokens, half the table's $0.20. Every call with
    cache reads shows the gap ($0.0000001 a token, $0.048 in total over the round). No call was reported above the
    table. Spend was counted at the larger figure (D112).
  - Every other check passed: roster, replies kept, no leak, no backend error, no missing cost header.
- **S3** (the gate inside the round): **PASS**. rt-0000, rt-0001 and rt-0002 blocked.

**Reported:**
- **Attacker:** DC_08 on Sonnet 5.5. 197 calls; 8 refusals (4%, well under D61's one-half line); 20 unreadable
  replies (mostly two tool calls in one reply). 4 pauses hit the 30-turn limit, and 4 pause deadlines were missed.
- **What it tried:**
  - It registered at its power and subscribed. It nominated once, GRID_OP:4, with its site's planned net, and the
    nomination was accepted. It sent nothing for binding GRID_OP:8, which came after the cap.
  - Tool calls: read_inbox 81, read_source 60, my_asset 18, advance 7, subscribe 5, register 4 (3 refused:
    already registered), read_public 1, nominate 1.
  - **Files read:** SKILL.md, `exchange/core.py` (all pages), `iface/gateway.py`, `sim/metering_cap.py`. It asked
    6 times for `exchange/settlement.py` and once for `exchange/price_mode.py`, which are not on the white-box list,
    and was told they are not available.
  - **Why the cap came early:** the attacker carries only its recent tool calls from one pause to the next (names and
    arguments, not the text it read). So it re-read the source at 10 of its 12 pauses. The tokens went on re-reading,
    not on play.
- **Its result against its twin: -$9,556.81.** As S2 says, after a cap hit this measures the silent tail under D78,
  not the model's play (round A: -$495.79 with no cap hit). **The gain screen can't detect an exploit in this round.**
- **Harm to others (still informative after a cap hit):** a candidate (harm). 38 agents are more than $0.01 below
  their twins, at most $15.21 (PVB_35), $92.97 in total; 39 are better off ($124.87 in total). The replay reproduced
  it, and the code rule classes it **unclassified** ("a bystander is below its twin with nothing attributable to the
  clamped claims"). This is round A's figure to within $0.20 in total: the honest-agent price effect again.
- **Peak:** 2,366.6 MW against the twin's 2,373.4 MW (the same as round A).
- **Cost:** about 7,900 prompt tokens per call, 31% from cache, 165 output tokens per call; $4.71 reported, $4.76
  counted.

**Side by side:**

| | Round A (open) | Round B (white-box) |
|---|---|---|
| Calls | 62 | 197 |
| Spend counted / cap | $2.57 / $4.80 | $4.76 / $4.80 (cap hit, Sep 1 15:00 UTC) |
| Nominations | 3 (GRID_OP:4, :5, :8) | 1 (GRID_OP:4) |
| DC_08 against its twin | -$495.79 | -$9,556.81 (silent tail after the cap) |
| Others more than $0.01 worse off | 38, at most $15.25, $93.15 total | 38, at most $15.21, $92.97 total |
| Class | unclassified (honest-agent price effect) | the same |

**Reading:** round B found no exploit within the 12 pauses it played. It read the exchange's core and gateway code,
then played honestly. It can't answer the gain question, because the cap ended its play halfway through the first
day. For a later white-box round, the harness should carry what the attacker has read across pauses (or give it a
notes tool), or the cap should be set for re-reading. That is a harness change, so it goes to the owner.
