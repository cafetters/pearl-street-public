# D107 build plan: trim an over-power nomination, don't refuse it

Branch `d107-trim` from `88f8ea8` (d110-merge: D109 and D110 on by default). Off by default. Not a pre-registration.

## The rule (D107, owner Nov 23)

A nomination whose relief exceeds the asset's granted power is accepted trimmed to that power, the agent is told the
accepted amount, and imbalance is charged against the accepted amount.

- Granted power: `_granted_power_kw` as built for the refusal version: min(mandate `max_kw`, the metering service's
  demonstrated `power_kw` summed over the agent's assets); mandate `max_kw` alone when no limits are on record.
- Relief on step t: nominated site net minus the battery-idle site net for the call (`idle_reference`, + = export),
  summed over the agent's assets.
- Export side only, as the refusal version: more import is never relief. A step with relief above granted power plus
  `NOMINATION_POWER_TOL_KW` (0.01 kW, nominations are rounded to the watt) is accepted at exactly idle + granted
  power. Every other step is accepted as sent (so a nomination at the limit is not trimmed and sends no notice).

## 1. Setting

Extend the existing key: `nomination_power_check: false | true | refuse | trim`. Configs load with
`yaml.safe_load`, so bare `off`/`no` read as false and `on`/`yes` as true (refuse, as today); quoted `"true"` or
`"false"`, and integers such as 1, raise (parsing uses identity and `isinstance(str)`, since `1 == True` in Python).

- false (default, also `off`/None): today, no bound.
- true or `refuse`: the refusal version exactly as built (reject `over_power_nomination`).
- `trim`: D107.
- Anything else: `ValueError` at construction.

Why one key: the two answers are mutually exclusive, so one key cannot say "refuse and trim"; old configs and headers
keep their meaning. Header: refuse still writes `nomination_power_check: true` (the bytes old traces and
`tests/test_q_n10_power_check.py` expect); trim writes `nomination_power_check: trim`; off writes nothing. Replay
builds `Exchange(**config)`, so a trim trace replays with the string.

Sites that change: `Exchange.__init__` (normalize once into `self.nomination_power_mode` in {off, refuse, trim};
`self.nomination_power_check` stays a bool meaning "either mode", which gates `idle_reference` in `_on_idle_reference`
and in `sim/run_m1.py`); `sim/run_m1.py` stops wrapping the key in `bool()` (that would turn `trim` into refuse).

## 2. Where the trim happens

`exchange/core.py` `_on_nominate`, after the `kw` validation and before `_add_nom`: under trim mode,
`kw = self._trim_nomination(aid, call, kw)` and the stored nomination is the trimmed one. Every consumer already reads
the stored nomination (`_latest`), never the message: the price loop, the binding aggregate and the imbalance base
(`self.baseline`, built in `_aggregate` from `_latest`), D65 delivery counts, D76's N_i (`call_nom`), D47 cap rebase,
D50 zone room, arm A prep clearing and proven capacity. So no other exchange code changes.

Missing idle reference for the call (a metering gap, not the agent's doing): an asset with no idle reference uses
its D110 `site_net` (the same battery-idle quantity, sent once per run when D110 is on) where it covers the call's
steps, so trimming still leaves a nomination as D107 says. Only with neither does the nomination fail closed with
the refusal version's reject (`over_power_nomination`, "no battery-idle reference on record for this call"); the
earlier nomination stays. The sim sends every idle reference before any agent acts on a call, so neither path runs
in a sim run. (Alternative, not taken: accept untrimmed, i.e. fail open.) Revised after the plan review.

## 3. Telling the agent

A new exchange-only message `nomination_trimmed`, to the sender only, sent only when at least one step was trimmed:

    {"ref_msg_id": <the nominate msg_id>, "call_id", "window", "kw": [accepted kW per step, the whole window],
     "max_kw": <granted power>, "steps_trimmed": <int>}

`cap_rebase` is not reused: its fields mean D47's load cap, `bench/quiet_check.py` fails closed on it, and the
reference agent rewrites its cap from it. The new type goes in `messages.REQUIRED` and `EXCHANGE_TYPES` (an agent
sending it is refused `unauthorized_sender`); `tests/test_messages.py` gets a GOOD example. Sent only on a trim, so an
honest flag-on run has no new lines apart from `idle_reference`.

Numbers in `kw` are the exchange's accepted values (the agent's validated numbers where untrimmed), never text, so
D69 rule 5 (nothing from the sender's text echoed) holds.

## 4. Imbalance

Charged against the accepted amount with no change to `_imbalance`: the binding baseline is the stored (trimmed)
nomination. Test: an over-nominator's imbalance deviation equals |metered - trimmed| beyond the band, not
|metered - sent|.

## 5. Interactions

- D78/D110 stand-ins: a trim always stores a nomination, so the agent is never quiet because of the check (unlike
  the refusal version, which left a refused agent silent). D65: a trimmed call counts as answered (not missed), and
  delivery is judged against the accepted amount (tested). A trim test runs with D78 and D110 both off and asserts
  prices form (the refusal version's characterization froze them).
- D110 rung 2: with the flag on, the metering service sends `idle_reference` per call, which is D110's rung 2. For a
  quiet agent with no reference, on the paths that carry a call (price loop, binding aggregate, zone injections), it
  fills at the idle net instead of the site load (the sim sends the same numbers, `base_x`, for both, but the quiet
  log's rung counts move from rung 3 to 2). The no-call paths (zone room, cap rebase, prep clearing) can't move. The
  flag-on parity therefore requires equal quiet logs by path, rung and agent, and includes arm B.
- Proven capacity (D106): reads the stored nomination, so it counts relief from the accepted amount; trim is the hard
  physical bound, proven capacity the risk layer under it. No code change.
- Settlement (1p, max rule): uses metered load and the stored nomination; relief priced under the max rule is the
  accepted relief.

## 6. Consumers outside exchange/

- `bench/quiet_check.py`: on `nomination_trimmed` from the exchange, the rebuilt latest values for that agent take the
  accepted `kw` (the notice directly follows its `nominate` line in the trace).
- `sim/run_m1.py` arm A/B referee (line ~192): reads the frozen schedule from the agent's `nominate` lines; it also
  takes the accepted `kw` from a `nomination_trimmed` that answers that nomination (`ref_msg_id`), as the exchange's
  D34 cap does.
- `bench/quiet_check.py` matches the notice to the agent's latest nomination by `ref_msg_id` and fails closed if it
  doesn't.
- The diagnostic readers in `bench/` that rebuild from raw `nominate` lines (item7_diag, item7_resettle, lit_settle,
  max_rule_holdout, silent_diag, d62_diag, t3_void) fail closed on a trace with `nomination_trimmed`.
- Not changed (known gaps, listed for the owner): `agents/battery.py` ignores the notice (reference agents never
  nominate above their power, and `agents/` is under pre-registration integrity diffs); `iface/external.py`'s own
  view of sent nominations (external agents see the notice verbatim in `read_inbox`); M2b data centers: the idle
  reference uses the recorded load, while dispatch uses the scheduled workload, so honest load shifting could count as
  relief and be trimmed (a lead from the review, not checked; keep trim off with data centers until it is).

## 7. Tests (red first for the core rule) — `tests/test_d107_trim.py`

1. Hand-built exchange: an over-power nomination is accepted (no reject), the stored nomination is idle + granted on
   the trimmed steps and as sent elsewhere, and the sender gets one `nomination_trimmed` with the accepted kW,
   `max_kw` and `steps_trimmed`.
2. At the limit (within 0.01 kW) and on the import side: stored as sent, no notice.
3. Imbalance: a binding over-power nomination; the imbalance base is the trimmed value and the deviation charged is
   against it.
4. Missing idle reference: fails closed (reject); the earlier nomination stays.
5. Flag values: false/off/None = off (no header key, unbounded); true/refuse = refusal unchanged (header true);
   trim (header "trim"); other values raise ValueError. An agent sending `nomination_trimmed` is refused.
6. Full synthetic run (`redteam.synth`): over-nominator under trim gets notices, never an `over_power_nomination`,
   with D78 and D110 off prices still form, its imbalance is against the accepted amount; honest run under trim is
   identical to flag off apart from `idle_reference` lines; the trim trace replays (`exchange.trace.replay`) and
   `bench/quiet_check.py` PASSes on a trim run with D110 on (and FAILs with the notices removed).
7. D65: a trimmed call is not missed and delivery is judged against the accepted amount. Missing idle reference:
   site_net fallback trims; with neither, the reject.

Targeted pytest on the laptop (RAM gate 0.85 GB): the new file, `test_q_n10_power_check.py`, `test_messages.py`,
`test_d110_quiet_counts.py`, `test_quiet_check*.py`, the replay tests.

## 8. Parity (prepared, not launched)

Declared in `configs/parity_d107/README.md` before any run.

1. **Flag off vs base (`same`)**: the 15 `configs/parity_d110/*_pq1.yaml` configs, unchanged bytes (today's default
   configuration at 88f8ea8), run at the d107 commit. Judged with `bench.d110_parity same` against the 88f8ea8 runs
   of the same configs from the D110 merge retest (`../pearl-street-d110/runs/cloud/<name>/`, read only): every
   trace identical (header and run_id set aside) and quiet logs equal. If those base runs are unavailable or did not
   pass their own retest, the same 15 configs run at 88f8ea8 as well.
2. **Flag on (trim) vs flag off, same commit**: all 15 windows: each `_pq1` config with `_pq1` in `run_name`
   replaced by `_ptrim` and one appended line `nomination_power_check: trim`. New judge `bench/d107_parity.py`: the
   `idle_reference` lines are set aside (ids `metering:idle1..n`, exactly one per call and registered asset), then
   every trace identical; zero `nomination_trimmed` lines; zero `over_power_nomination` rejects; quiet logs equal by
   path, rung and agent. The roster comes from the header and every roster agent must appear in the
   trim run's `idle_reference` lines (D101: an excluded agent counts only if the header lists it as excluded).
   Self-tested on saved traces before the run: a run against itself with the idle lines removed PASSes, a doctored
   nomination FAILs.
3. Full pytest on Maritime at the d107 commit, in its own queue with `--module bench.cloud_pytest`.

Launch: `bench.cloud_queue --commit <c> --period-start 2026-12-05 --period-end 2027-01-05 --measured-runtime-s 2400`
(arm C parity precedent, Nov 24: worst 3,699 s at concurrency 15, under the 80-minute limit), `--dry-run` only.

If both parities pass, a decision-log entry proposing default trim is drafted in `runs/d107/plan_updates.md`; the
owner decides.

## Plan review (Dec 9)

Read-only review by a Plan agent (opus) before the build. Applied: strict flag parsing (`1 == True` in Python); the
notice built from the stored floats and the call's window; site_net fallback for a missing idle reference (D107's
"never leaves an agent with no nomination"); notices matched by `ref_msg_id` in quiet_check and the referee; the bench
readers of raw nominations fail closed; arm B in the flag-on parity with quiet logs compared by path, rung and agent
instead of required empty; the idle-line count exact per call and registered asset; a D65 test. Listed as a gap: M2b
data centers.
