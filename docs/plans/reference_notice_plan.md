# Reference notice build plan: each agent sees its own 1p reference before the deadline

Branch `reference-notice` from `origin/main` `2b3d4d7`. Off by default. Not a pre-registration. No new D-number:
this builds the "to build" line of D78's Dec 10 note (owner). Proposed PLAN text goes in
`runs/reference_notice/plan_updates.md`.

## Why

D78 (Decided, kept Dec 10): a step with no accepted nomination counts as the agent nominating its 1p reference (the
metering service's `selfish_reference` for the call). Imbalance is charged on deviation from it beyond the band. The
honest outside agent (free-hand rerun 3) paid $2,118 on 96 silent steps against a reference it could not see:
SKILL.md item 5 says "You only see the reference after the run". The owner's fix: show each agent its own reference
for each call before that call's deadline, so it can nominate or knowingly accept it.

## Timing today (what the build relies on)

`sim/run_m1.py`, step k = deadline - 1 of a priced call (`GridOperator.price_round_steps`):

1. every agent's `act(k)` (nominations for open calls);
2. the metering service sends each active asset's `selfish_reference` for the call (binding calls under rule 1p; also
   non-binding priced calls under D79 when `silent_reference` is on), `t_utc` = step k, before the deadline;
3. price rounds 1..R (ticks at step k), each followed by every agent's `between_price_rounds` (re-nominations, still
   stamped step k, so before the deadline);
4. the deadline is step k + 1.

So a notice sent in answer to (2) reaches the agent before round 1 and before the deadline, and the agent can answer it
in any round of step k. Nothing after the deadline can change what it is held to.

## 1. Setting

`reference_notice: bool`, a new `Exchange` kwarg and config key, default false.

- Needs `settlement_reference: selfish_1p` (so price mode, which 1p needs for references to exist); `ValueError`
  otherwise. It does **not** need `silent_reference`: the D62 configs pin D78 off but still get binding references,
  which are the refund basis there, so the notice is still true and useful.
- Enters `Exchange.config` (and so the trace header) only when on, so every default header is unchanged. Replay
  builds `Exchange(**config)`, so a flag-on trace replays.
- `sim/run_m1.py` passes `reference_notice=bool(cfg.get("reference_notice", False))`. `sim/metering_cap.with_mode_defaults`
  is not touched (default stays off until the owner decides; section 8).

## 2. The message

New exchange-only type `reference_notice`, exchange to agent:

    {"asset_id", "call_id", "window", "net_kw": [kW per step of the call's window, + = export], "binding": bool,
     "imbalance_base": bool}

- `REQUIRED["reference_notice"] = ("asset_id", "call_id", "window", "net_kw", "binding", "imbalance_base")`; added to `EXCHANGE_TYPES`, so
  an agent that sends one gets `unauthorized_sender` (no `SPEC` entry: types only the exchange sends are shape-checked).
- `net_kw` is exactly the stored `call_reference[call][asset]` values (the same floats the price loop, the binding
  aggregate's D78 base and settlement read). `binding` is the call's flag, so a reader needn't cross-reference. `imbalance_base` = `binding and silent_reference`:
  true when steps no accepted nomination covers are held to this reference for imbalance (D78); false for a D79
  non-binding reference (price-loop load only) and in runs with D78 off (the D62 configs: the reference is then the
  refund basis only, and an uncovered step has no imbalance base).
- `net_kw_registered` and `declarations_void` (D81/D82, `declared_reference` only) are not forwarded. Caveat: under
  `declared_reference`, D81's void rule can later replace the shown reference **for the refund only** (the imbalance
  base is fixed at the binding aggregate, before the void rule). The notice shows what was in force at the gate.

## 3. Where the exchange sends it

`exchange/core.py` `_on_selfish_reference`, after every check has passed and the reference is stored (the final
`return []`). A rejected reference sends nothing.

- Recipient: `self.asset_owner[asset_id]`, a single agent id string (never a list or a broadcast), only if that agent
  is registered and not in `self.inactive` (D64 tenure: an agent whose deregistration has taken effect gets nothing).
  The asset owner is the D69-attested holder, so no agent ever receives another agent's reference (firewall).
- msg_id from its own sequence, `ex:rn{n}` (as `bus_refusal` uses `ex:refusal{n}`; not `ex:ref`, a prefix of that), so every other exchange message
  keeps its id: a flag-on trace is the flag-off trace plus the notice lines, which is what the parity judge checks.
- `t_utc` = the reference message's `t_utc` (before the deadline, by the existing check).
- Covers rule 1p binding calls and D79's non-binding priced calls with no extra code: both arrive here.
- Multi-asset agents get one notice per asset (references are per asset).

Bus: the reply is queued with origin `exchange` and delivered in the same `flush()`, before the round-1 tick.
`BUS_LOG_SLIM` is not changed: 80 agents x ~7 calls x <=192 floats is small next to the nominations.

## 4. Our reference agents ignore it (and must not change behaviour)

- `agents/battery.py` `_read_inbox` handles named types only; an unknown type is skipped. No code change.
- `agents/strategy.py` (M4 LLM chooser): `InboxDigest.observe` keeps only `_DIGEST_TYPES`; a type outside it is ignored
  without touching `dropped`. `_DIGEST_TYPES` is **not** changed, so `view-1` and every chooser prompt are unchanged
  (D59 firewall: the view never carries the acting-alone schedule).
- Attack wrappers (`attacks/*.py`) pass `receive` to the inner agent; none switches on an unknown type.
- Proof: (a) unit test, a `BatteryAgent` given the same inbox with and without a notice returns the same messages and
  dispatch; (b) synthetic full run (`tests.test_replay.synthetic_slice`), flag on vs off: traces identical after
  removing the notice lines (ids `ex:rn1..n`) and the header, arrays C, D, X, SOC identical, replay matches; (c) the
  Maritime parity below.

## 5. Outside-agent interface (`iface/`)

`iface/external.py` `ExternalAgent`:

- `receive`: a `reference_notice` from `exchange` for its own `asset_id` is kept in `self.references[call_id]`
  (payload plus `t_utc`), and the call id is added to `self._new_refs`. It is **not** added to `PAUSE_TYPES`: an event
  pause fires at the next `act`, which is the deadline step, too late, and would add pauses.
- `between_price_rounds`: also pauses when `_new_refs` is non-empty (even if the agent didn't subscribe to
  `peak_price`, so there is no round-1 pause), and appends to the round's reason: "your acting-alone reference for
  call X arrived (reference_notice in read_inbox)". `_new_refs` is cleared at that pause. Flag off: never non-empty,
  so the pauses and reasons are unchanged.
- `references_for_open_calls()`: non-draining, `[{call_id, binding, imbalance_base, deadline_utc, window, net_kw,
  steps_without_nomination}]` for calls whose deadline is after now and that have a reference.
  `steps_without_nomination` counts the window's steps no delivered, not rejected nomination of the agent covers
  (from any call, sent before its own deadline: the same rule as `fill: latest`), i.e. the steps the reference would
  apply to if nothing else is sent (review finding 3: carry-over). Both transports call it:
  - `iface/mcp_stdio.py` `Server.status()` adds `your_reference_for_open_calls` and `reference_note` when non-empty;
  - `redteam/attacker.py` `_request` (the honest harness, which has no `get_settlement`) adds the same two keys.
- `iface/mcp_stdio.py` `settlement()` adds `reference_notice` (payloads received) when any; the after-run
  `acting_alone_reference` read from the trace is unchanged. `DESCR` for `read_inbox`, `advance` and
  `get_settlement` mention the notice. Interface version 0.5 (SKILL.md and `serverInfo`).
- `nominate` gains `fill: "reference"` (review finding 1): `kw` = the reference the agent received for that call,
  refused `no_reference` (nothing sent) if none arrived. Reason: in the simulator a step no nomination covers runs the
  battery's own acting-alone plan (`ExternalAgent.act`), which differs from the reference (simplified model), so
  staying silent does **not** make the battery follow the reference; the agent that wants to be held to the
  reference and deliver it nominates it, without copying up to 192 numbers by hand (rerun 3's failure). It is a
  nomination like any other (it carries over to later binding calls and counts in D65's record). Only the agent's own
  data, like the other fills. The enum value is added for every run (schema change, declared below).
- Not built, for the owner (option a of the review): under the flag, dispatch uncovered binding steps to the
  reference. It changes the harness's dispatch rule; SKILL.md says plainly instead that silence keeps the battery on
  its own plan.

`redteam/attacker.py`: `HONEST_VERSION` goes to `honest-5` and `HARNESS_NOTE` names `your_reference_for_open_calls`.
Declared: this changes every honest-harness request even with the flag off (rulebook text, tool description and the
`fill` enum), so D95 cache entries miss and runs are not prompt-identical to rerun 4. `tests/test_redteam_honest.py`
updated.

## 6. SKILL.md

- Version line 0.5: "you receive your acting-alone reference for each call before its deadline (`reference_notice`)".
- Item 3: the reference is computed before the call's first price round and, in runs that send it, reaches you then.
- Item 5 rewritten: where `imbalance_base` is true, the binding-call reference is what steps no accepted nomination
  covers are held to (imbalance on deviation beyond the band): a step with no accepted nomination means accepting
  it; you see it before the deadline (`reference_notice` in `read_inbox`, and `your_reference_for_open_calls` with
  `steps_without_nomination` at each pause while the call is open), so you can nominate your own plan or accept the
  reference. Accepting it by silence leaves your battery on its own acting-alone plan, which can differ: to be held
  to the reference **and** have the battery deliver it, nominate it (`fill: "reference"`). Where `imbalance_base` is
  false (a non-binding call, or a run without D78) the reference only sets your load in that call's price rounds or
  your refund. Runs that don't set `reference_notice` don't send it: there you see the reference only after the run.
- Pauses list and tools table (`advance`, `read_inbox`, `get_settlement`).

## 7. Other readers

- Trace viewer (`exchange/trace/viewer.py`): ignores types outside its timeline; a test builds it from a flag-on trace.
- Bench tools that read traces switch on named types and skip others; none fails on an unknown type (grep). A
  default-on proposal re-checks this.
- `bench/reference_notice_check.py` (new; name not in `sys.stdlib_module_names`), report only:
  - `notices <run dir>`: for every accepted `selfish_reference` (an asset of an active agent), exactly one
    `reference_notice` to that asset's holder with the same `call_id`, `window`, `net_kw` and the call's `binding`;
    its line after the reference and before the call's first `peak_price`, `t_utc` before the call's deadline; ids
    `ex:rn1..n` in order; no notice to anyone else and none without a reference. Roster from the summary header
    (CLAUDE.md rule; D101 exclusions reported, an excluded agent covered only if reported): every active roster agent
    got a notice for every priced call. FAIL if any agent is missing.
  - `parity <new dir> <ref dir>`: every trace line for line after dropping `run_id` and (new only) the notice lines,
    with **no** id normalization (this build adds no metering line, so a shifted id is a FAIL; review finding 4);
    headers (trace and summary) equal leaving out only `run_id`, `git_commit`, `run_at_utc`, `run_name` and
    `reference_notice` wherever they appear; summaries otherwise equal leaving out wall fields, `reference_notice` in
    `messages_per_day` and the same count in `messages_total`. Money, imbalance, peak prices and binding aggregates
    are trace lines, so they are then equal.
  - Self-test on a real saved trace (CLAUDE.md: a check must pass on a real trace): the flag-on Maritime run passes;
    the same trace with one notice removed, or one notice's `net_kw` changed by 0.001, or one notice readdressed,
    fails.

## 8. Tests (`tests/test_reference_notice.py`, plus small edits)

- flag needs 1p, header only when on; flag off: `_on_selfish_reference` returns `[]` exactly as before;
- flag on: one notice per accepted reference, to the holder only, same floats, `binding` right, ids `ex:rn1..`,
  other exchange ids unchanged; binding and D79 non-binding calls; a rejected reference (late, revised, wrong window,
  wrong sender) sends none; an inactive (deregistered) holder gets none; two agents never see each other's;
- an agent sending `reference_notice` is refused `unauthorized_sender`; `tests/test_messages.py` GOOD entry;
- `InboxDigest` ignores it (`dropped` unchanged, view unchanged); `BatteryAgent` outputs unchanged;
- synthetic full run flag on vs off (section 4b), replay match;
- iface: notice stored, round-1 pause reason mentions it, pause even without `peak_price`, flag off pauses unchanged,
  `references_for_open_calls` drops closed calls, `status()` and `get_settlement` fields, honest-harness turn keys;
- viewer builds from a flag-on trace.

## 9. Maritime (code only, no LLM)

Billing period `--period-start 2026-12-05 --period-end 2027-01-05`. `--dry-run` first.

1. Full pytest at the branch commit (`--module bench.cloud_pytest`, config as `pt_d107.yaml`).
2. Parity, declared in `configs/parity_reference_notice/README.md` before the runs:
   - main: the 11 `configs/parity/*.yaml` unchanged at `2b3d4d7` (run names as is), launched from this worktree, so
     they land in this worktree's `runs/cloud/<name>/` (the main checkout's `runs/cloud` holds an older
     `h2h_c_jan06_h100_m5` from Nov 19; the judges read this worktree's folder only; review finding 7);
   - branch flag off: the same 11 with `run_name` suffixed `_rn0` (no other change);
   - branch flag on: the same 11 with `run_name` suffixed `_rn1` and `reference_notice: true` appended.
   - Pass: `_rn0` vs main identical (traces line for line, header and run_id aside; summaries equal leaving out the
     header and wall fields). `_rn1` vs main: identical after dropping the notice lines; money, imbalance, peak price
     and binding aggregates equal; `notices` PASS (every active agent got its reference before each deadline).
   - Expected differences, declared: header `reference_notice: true` and `run_name`; `run_id` on every line; the
     summary's `messages_per_day` gains `reference_notice` and `messages_total` grows by the same count.
3. Record results here.

## 10. Owner decision after parity

Turn `reference_notice` on by default (as D107 did after its parity)? Recommendation in the report.

## Results (Dec 10, build `5ff8597`)

- **Targeted pytest (laptop):** `tests/test_reference_notice.py` (19 tests) and the touched suites pass.
- **Full pytest (Maritime, queue `rn-pytest`):** 1,489 passed, 0 failed, 15 skipped [sim, in-run].
- **Flag off vs main** (`2b3d4d7`, queue `rn-main`; branch queue `rn-branch`): **11 of 11 PASS**. Every trace
  (exchange and selfish) is identical line for line, with run_id set aside and no id normalization. Headers and
  summaries are equal apart from the declared set-asides [sim, in-run].
- **Flag on vs main flag off:** **11 of 11 PASS**, so money (`peak_settle`), imbalance, peak prices and binding
  aggregates are identical.
  - Each trace is the main trace plus 320 notice lines (80 agents x 4 calls carrying references).
  - `notices` PASS in all 11: every active roster agent (80 of 80, none excluded) got its own reference for every such
    call, from the exchange, addressed to it alone, with the same numbers. Each notice came after its reference,
    before the call's first price round and before the deadline.
  - Summaries differ only in `messages_per_day.reference_notice` and `messages_total` (+320) [sim, in-run].
- **Judge self-test on a real trace** (`h2h_c_jul05_h100_m5_rn1`): PASS as is. Each mutation FAILs:
  - one notice removed (first or last);
  - one notice's `net_kw` changed by 0.001;
  - one notice readdressed to another agent;
  - one nomination changed by 0.001 (parity);
  - an extra exchange setting in the header (parity).
- **Ordering note:** the bus is first in, first out. The metering service's references for a call all arrive first,
  then the notices, all before round 1. The plan's "right after its reference" was corrected to "after its
  reference".
- **Interruption:** the laptop crashed about 11:20 ET. The coordinator rescued the branch and pytest queues (all 23
  outputs downloaded, sha256 checked, sandboxes killed), so nothing was rerun.
- **Maritime cost:** main queue $0.111 over 11 sandboxes. Branch and pytest: $0.050 logged for 9 sandboxes before the
  crash; the 14 rescued sandboxes' costs were not logged here (about $0.1 at the same rate). Total about $0.26.

## Plan review (Dec 10)

Read-only review by a Plan agent (opus) before the build; the plan was found sound on timing (one flush delivers each
notice before the round-1 tick; replies from the rounds are stamped before the deadline), pauses, the firewall
(single recipient `asset_owner`; deregistration pops it; D101-excluded agents get no reference), flag-off identity,
replay and the reference agents. Applied:

1. Silence doesn't make the simulated battery follow the reference: `fill: "reference"` built; SKILL.md says so.
   Option (a), dispatching uncovered steps to the reference, left for the owner.
2. D62 configs run with D78 off, so "no nomination means accepting the reference" would be false there: payload
   field `imbalance_base`.
3. Carry-over: `steps_without_nomination` in `your_reference_for_open_calls`.
4. Judge: no metering id normalization; headers compared with a short named set-aside list.
5. Known gap, not changed (D103's limit is a decision): the gateway's 8 sends per simulated step are shared by the
   act(k) pause and the round pauses of step k; an agent that spends them at act(k) can't answer the notice before
   the deadline (it gets `rate_limited`). Stated in SKILL.md.
6. The honest harness's prompts change with the flag off (declared, section 5); `HARNESS_NOTE` updated.
7. Main parity runs live in this worktree's `runs/cloud`.
8. Notice ids `ex:rn{n}` (not `ex:ref`, a prefix of `ex:refusal`).
