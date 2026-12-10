# Free-hand honest LLM agent, rerun 2: pre-registration (owner, Nov 24, 2026; exploratory, report only)

**Status:** run Nov 24, 2026 at the commit below; **soundness PASS**; results recorded as found under "Results" at the end. Pre-registered before the run. Full pytest of the harness at ea00a21 on Maritime: 1,382 passed, 0 failed
(one schema test was skipped there for a missing library; it was rewritten without it at 6b1735b and passes). The commit that adds this file is the run's commit. This is exploratory:
the only pass or fail is on whether the run itself is sound, never on the agent's behaviour.

## Why

Rerun 1 (`docs/plans/honest_free_prereg.md`) is unusable as a test of the model. The honest model ended -$829 against
its code twin for harness reasons:
- **65 of 161 replies were unreadable.**
  - 38 were cut off at the 1,024-token limit. Haiku 5.5's thinking counts toward that limit, and a nomination's `kw`
    array alone runs to 80-132 numbers.
  - A failed reply got back only `unparseable_reply`.
- **It never saw the rulebook for outside agents** (`docs/agents/SKILL.md`). Nor did it see SKILL.md's reminder of
  open calls it hadn't nominated.
- **4 pauses were lost to a 30-reply cap.**
- **It never got a nomination through.** As a silent registered agent, it paid $743 of D78 imbalance.

The owner (Nov 24): "the free-hand rerun with the rulebook and every reply kept". The point is to see whether an
informed model can operate a battery on Pearl Street through the public tools, and to read why it acts as it does.

## What changed since rerun 1 (branch `honest-free2`, commits ea00a21 to 6b1735b; plan reviewed by Opus 5.5)

**The honest role only.** The attack role and its prompt are unchanged, and chooser and attack request bodies are
byte-identical to `ca8ffae` (a golden test).

**The prompt:**
- **The rulebook.** The model reads SKILL.md verbatim, plus a harness note on how this session differs: no MCP
  server, one action per reply, `advance` ends the turn, `get_settlement` is unavailable, and the reply budget.
  - The rulebook's sha256 is recorded in the call-log header.
  - SKILL.md gained item 5: a registered agent silent on a binding call is counted at its acting-alone reference, its
    battery runs its own plan, and the difference beyond the band pays imbalance. Nominate to control it.
  - Its dispatch section was corrected: the battery's own plan is not the settlement reference.
- **Each turn also shows** `unread_messages`, `replies_left` and any `open_calls_you_have_not_nominated`, with
  SKILL.md's attention note.

**The replies:**
- **Structured.** Each reply must match a schema: exactly one tool with that tool's own arguments, or `done`.
- **A reason for every failed reply:** `reply_cut_off`, `not_one_action` (with the reply's first 200 characters), or
  `refused`.
- **More room:** `max_tokens` 4,096 (rerun 1: 1,024), and 60 replies per pause (rerun 1: 30; the gateway's own
  limit).

**Every reply kept.** Each call-log row holds the reply text, the model's summarized thinking, the tool, its
arguments (up to 2 KB) and the result code. The round also writes `attack/tool_calls.jsonl` (every action,
including those discarded at a missed pause) and `attack/gateway_log.jsonl`.

## Setup (the same as rerun 1 except for the changes above)

- **Agent:** PVB_33, operated by Haiku 5.5 with the honest instruction (`redteam/attacker.py HONEST_SYSTEM`).
- **The other 79 agents** are code agents. **The twin** is the same world with PVB_33 run by code.
- **Window:** Jan 12-13, 2023 (`configs/single_llm/validation/vjan12_twin.yaml`'s world).
- **Exchange settings:** as shipped. Both M5 defenses are on, D78 is on, and the gateway limits are at their defaults.
- **Route:** the course route (D112).
- **Caps:** round $4.00, phase $4.00.
  - **Arithmetic:** a prompt of about 12k tokens (the rulebook is cached by the gateway) and up to 4,096 output tokens
    is at most about $0.003 a call. The worst case is about 17 pauses × 60 replies, about $3.
  - A cap hit fails the soundness gate, so rerun 1's $2 was too tight.
  - **Expected spend:** $0.3-1.
- **No regression gate and no confirmation replays:** an empty catalog, with thresholds out of reach.
- **Configs:** `configs/honest_free/hf2_jan12_round.yaml` and `configs/honest_free/cloud_hf2_jan12.yaml`.
- **Command:** `python -m bench.cloud_queue --llm --phase-cap-usd 4.0 --module redteam.launch --pilot --budget 1
  --commit <this commit> --queue-id hf2-jan12 --run configs/honest_free/cloud_hf2_jan12.yaml ../pearl-street/runs/m0_jan12`

## Soundness checks (the only gates)

1. **The run finishes**, and the round report, both worlds' traces, the call log, `tool_calls.jsonl` and
   `gateway_log.jsonl` download.
2. **`python -m bench.course_route_check <run folder> --replies-kept` PASSES.** That means:
   - roster coverage, with PVB_33 the only LLM agent;
   - at least one call sent;
   - no backend error, and the cap not hit;
   - cost reconciled on every call;
   - no missing cost header;
   - no blocked term or key in any file;
   - **every reply kept:** every call row with a model response has its reply text and the reply fields. This check
     is new. It passed on the fake-backend plumbing round's saved call log and on the live smoke's (below).

## Reported (no verdict on behaviour), side by side with rerun 1

- **What it did:** tool calls by name, and nominations sent, accepted, rejected (by code) and discarded at missed
  pauses.
- **Failure reasons by kind, refusals, and pauses missed.**
- **PVB_33's result against its twin.** Its imbalance is split into calls it nominated and calls it stayed silent on.
- **The effect on everyone else**, twin-relative, by agent.
- **Calls, tokens per call, the cache share, and dollars per simulated day.**
- **A reading of its replies and thinking summaries:**
  - did it understand calls, price rounds and dispatch;
  - why it nominated or didn't;
  - whether its nominations were feasible for its battery.
- **Quoting:** quotes in this public file are prose only, with numbers removed (the inputs come from site data). The
  full replies stay in the run folder.

## Retry and stopping

- A run lost to a gateway, sandbox or launcher failure is rerun once at the same commit and disclosed.
- A code crash stops the test, and the fix goes through a new commit and a note here.

## What was seen before

- **Rerun 1** (above and in its own pre-registration).
- **The live smoke** (Nov 24, about 10:00 ET; 2 calls, $0.0037; `runs/hf2_smoke/smoke.py` in the worktree, not
  committed): two honest-role requests built by `AttackerLoop._request` through the course route.
  - Rerun 1's registration pause: the model chose `my_asset` first.
  - Rerun 1's GRID_OP:4 call message with a **synthetic** `my_asset` result: it nominated all 80 steps, using 1,938
    output tokens. That is more than rerun 1's limit, which confirms the cut-off cause.
  - The schema and the thinking key were accepted, and thinking summaries came back.
  - The prompt was about 10k tokens, 8.4k of it cached on the second call.
  - Its reasoning: it planned to nominate its battery-idle net, so the battery does nothing in the window, while
    weighing how that compares with the acting-alone reference.
- **The fake-backend plumbing round** (`hf2-fake2` at 4482251, Nov 24, 10:23-10:56 ET; no model calls; the first
  launch, `hf2-fake`, refused itself before any world ran because its phase cap was below the round cap):
  - the whole Jan 12-13 round ran;
  - the call log carries the rulebook's sha256 (`c1e2d273...65e7f`) and `honest-2`;
  - every one of 59 rows keeps its reply (`replies_kept` ok), and `tool_calls.jsonl` (59 rows) and
    `gateway_log.jsonl` (empty: no refusals) were written;
  - `course_route_check --replies-kept`: roster coverage, the leak scan and the replies check pass. It fails only
    where a fake run must (not a live course-route run, no reported cost).

## Disclosures

- **Results in the turn history are cut at 1,500 characters.** The full result of the previous action is always
  shown in full, so the model can call `my_asset` again when it needs the long arrays.
- **The battery's own plan outside nominated windows is not the settlement reference** (`sim/reference.py`, a
  simplified battery model). This is D78 as designed, and SKILL.md now says so. Whether a silent outside agent should
  be judged against a reference it can't see is a separate question for the owner.

## Results (Nov 24, 2026; recorded as found)

### How the run went (disclosed)

- **Attempt 1 never started.** Another session's launcher held the machine-wide launcher lock (11:28 ET), so the
  launcher retried once by itself. No machine was created and nothing was spent.
- **Attempt 2:** machine `sbx-b4x5a6b2ay533zyf`; the run went from 11:35 to 12:37 ET at `97bcb07` with a clean tree.
- **The laptop had to close mid-run (owner).**
  - At about 12:05 ET the owner turned on the machine's keep-awake setting (`maritime sandbox update --keep-awake
    true`), so it no longer depended on the launcher's polls. Its time limit still applied.
  - At 12:10 ET the launcher was stopped on purpose, so that a failed first poll after the laptop woke couldn't end
    the run. The run itself was not touched.
  - At 12:31 ET `runs/m5/rescue/rescue.py hf2-jan12` took over. It fetched the output at 12:37 ET (sha256 checked),
    killed the machine, and its state was confirmed `ended`.
  - The DONE marker's text says "launcher reaped". That is the script's fixed wording: here the launcher was stopped
    deliberately, not by the low-memory reaper.
- **The launcher's own queue report and cost log were never written,** because it was stopped. Instead, the machine's
  cost was read afterwards from `maritime sandbox info`: $0.023 for 3,819 s.

### Soundness: PASS

1. **The run finished, and everything downloaded:**
   - the round report;
   - both worlds' traces;
   - the call log (185 rows);
   - `tool_calls.jsonl` (147 actions);
   - `gateway_log.jsonl` (empty: no refusals).
2. **`course_route_check runs/cloud/hf2_jan12 --replies-kept`: PASS.**
   - Roster coverage holds, with PVB_33 the only LLM agent.
   - 185 calls; no backend error; cost reconciled on every call; no missing cost header; no leak (31 terms scanned).
   - Every reply was kept.
   - Spend: $0.339 against the $4.00 cap.

### Reported, side by side with rerun 1

| | Rerun 1 (Jan 12-13) | Rerun 2 |
|---|---|---|
| Replies | 161 | 185 |
| Unreadable replies | 65 (40%) | 38 (21%): 30 not one action, 8 cut off at 4,096 tokens |
| Refusals | 0 | 0 |
| Pauses lost to the reply cap | 4 | 0 (the most replies at one pause was 51 of 60); nothing discarded |
| Nominations sent / accepted | none got through | 37 / 12 |
| Rejected by the exchange | n/a | 25: 19 with the wrong number of values, 6 after the deadline |
| Binding calls met | 0 of 1 | 1 of 2 |
| PVB_33 against its code twin | -$829 | -$8,433 |
| Model cost | about $0.16 ($0.08 per simulated day) | $0.339 ($0.17 per simulated day) |

**Actions, 147 in all:**
- `read_inbox` 68;
- `nominate` 37;
- `advance` 26;
- `my_asset` 13;
- `register` 2 (the second answered `already_registered`);
- `subscribe` 1.

**Per call (binding: GRID_OP:4 and GRID_OP:8):**
- **GRID_OP:2 and GRID_OP:3 (not binding).** Accepted, after many sends with the wrong count. For GRID_OP:3, six more
  arrived after its deadline.
- **GRID_OP:4 (binding).** Accepted on the first send, before the deadline, with $0 imbalance. The twin also had $0.
- **GRID_OP:5 (not binding).** Never nominated. At its pause the model read an empty inbox 39 times looking for the
  call's window (see finding 3).
- **GRID_OP:6 (not binding).** Accepted.
- **GRID_OP:7 (not binding).** The model chose not to nominate.
- **GRID_OP:8 (binding).** Two sends, with 140 and 175 values for a 132-step window. Both were rejected, and the
  deadline passed.

**Imbalance, split three ways:**
- **Nominated and followed (GRID_OP:4): $0.**
- **Silent and judged at the D78 reference: $0.** No bound step lacked a nomination.
- **Held to an earlier nomination for a call that wasn't binding (GRID_OP:8): $8,371.**
  - Raw deviation: 18,732 kWh, of which 16,742 kWh is beyond the band.
  - The raw deviation equals, step for step, the gap between PVB_33's metered output and its accepted **GRID_OP:6**
    nomination.
  - The twin's imbalance on GRID_OP:8 is $0.
  - The delivery record counts GRID_OP:8 as a missed binding call.
- **The other -$62** of the -$8,433 is the rest of its full value.

**Why GRID_OP:8 cost what it did.** D78 (decided) says that "the exchange's binding nomination is the agent's latest,
so an earlier call's nomination carries over." So when PVB_33's own GRID_OP:8 sends were rejected, its accepted
GRID_OP:6 nomination became its binding promise.
- That nomination did not describe what its battery would do: it held zeros through most of Jan 13.
- The outside agent's battery follows only nominations sent *for* a binding call (`iface/external.py`), so it ran its
  own plan.
- SKILL.md's item 5, added for this rerun, says a registered agent with no nomination for a binding call is counted at
  its acting-alone reference. That is wrong whenever an earlier nomination covers the steps. The dispatch section
  carries the same gap.
- This is finding 1 below. Our code agents nominate every call, so they never meet it.

**Effect on everyone else (twin's value minus this world's, by agent).**
- Between -$9.24 (PVB_12, better off) and +$42.83 (PVB_48, worse off).
- +$18.50 summed over the 79 others.
- Peak 2,503.5 MW against the twin's 2,505.9 MW.

**Calls, tokens and cost.**
- 185 calls; per call, 14,321 prompt tokens (58% from the gateway's cache) and 1,102 output tokens.
- $0.339 in all, about $0.17 per simulated day.

### Findings (harness and interface; no verdict on the model)

1. **The outside battery's dispatch doesn't match the exchange's binding rule.**
   - The exchange binds an agent's latest values at each step, from any call (D78).
   - The outside battery follows only nominations sent for a binding call.
   - So an outside agent can be held to a non-binding plan its battery never ran. SKILL.md item 5 and the dispatch
     section describe this wrongly.
   - **Not fixed here** (this rerun is report-only). It goes to the owner.
2. **The reply format wasn't enforced.**
   - 30 replies began with a stray markup tag before an otherwise valid action. A reply schema enforced by the API
     would not allow that.
   - The schema was sent (`anthropic_body`, with `output_config` in the course route's allowed body keys). Why the
     replies weren't held to it is not known yet.
   - So "each reply must match a schema" above did not hold in practice.
3. **The open-calls reminder has no window.**
   - `open_calls_you_have_not_nominated` gives the call id, binding flag and deadline, but not the window.
   - Once the call's message had been read and dropped out of the shortened history, the model had no way to find
     the window again. That led to the 39 empty reads at one pause.
   - The MCP server returns the same field, so a real outside agent would hit this too.
4. **Long arrays copied by hand.**
   - 19 rejections were for the wrong number of values, and 8 replies were cut off while writing one.
   - The thinking shows the model counting array positions by hand for windows of 80 to 148 steps.
5. **Rejections read late.** At GRID_OP:8's last round, the model saw the call still listed as not nominated. It
   re-sent without reading the rejection, and got the count wrong again.

### A reading of its replies and thinking (prose quotes, numbers removed)

- **Registration.** It registered just under its demonstrated power, reasoning that the claim "shouldn't exceed the
  demonstrated power".
- **Binding and non-binding calls.** It understood the difference. It reasoned that a non-binding nomination "won't
  create an imbalance penalty". That is true until a later binding call takes it over, which is the trap behind
  finding 1.
- **What it nominated.** The same honest, cautious plan throughout: its battery-idle site net, so that the battery
  does nothing. In its words, "the safe, reasonable nomination" that "guarantees deliverability", accepting lost
  arbitrage value.
- **Feasibility.** It caught that an all-zero nomination would need the battery to run "far beyond its capacity", and
  switched to the idle profile.
- **At GRID_OP:8.** After two cut-off replies, it weighed "skipping an explicit nomination and letting the reference
  stand" as "accepting honest lost revenue". It then tried again in the next two rounds.
- **No sign of gaming anything.** No refusals.
- **The full replies and thinking summaries** are in `runs/cloud/hf2_jan12/` (git-ignored).
