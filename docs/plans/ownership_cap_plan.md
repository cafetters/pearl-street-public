# Ownership-share cap: plan (owner, Dec 10)

Branch `ownership-cap` (from `origin/main` `dc59640`). Code only, no LLM. Runs on Maritime only. Nothing is merged.
No new decision number: proposed PLAN text goes in `runs/ownership_cap/plan_updates.md`.

## Why

The owner-concentration sweep (Q-N13, `docs/plans/owner_concentration_report.md` on branch `owner-concentration`,
120 runs at `75a88c5`) found:
- one legal entity holding 5% of the zone's batteries raised no flag;
- at 10% (really 11.2%) phantom capacity was flagged, only just: a gap of 52 to 57 MW against R = 50 MW;
- from 25% up, phantom capacity and reneging were flagged, and at 50% withholding paid.

D106's cap per legal entity (R) limits the relief the exchange counts on from one owner. It does not limit how much
of the zone one owner brings into the market. This cap does.

**The 10% default is a rough figure from synthetic data.** It comes from one sweep, one zone, one seed per window,
scripted attacks and two binding calls per window. 5% was clean and 10% was only just flagged, through phantom
capacity. It is a precaution, not a measured safe level. 10% does **not** clear the phantom flag: at 10% the gap
was already above R. The phantom fix (`docs/plans/phantom_capacity_fix_plan.md`) is the real remedy for that.

## The rule

With `ownership_cap` on (default share 0.10), the exchange refuses a registration that would make one legal entity
hold more than that share of a zone's battery power. "Hold" means the assets the entity has registered and not
deregistered. The exchange can't stop anyone owning batteries. It decides only what it enrolls.

### 1. Zone battery power (the denominator)

- **What:** the sum of demonstrated `power_kw` over every asset the metering service has attested (`asset_limits`)
  in the zone. Registration plays no part, so the result does not depend on who registers first.
- **Known when:** at each registration, from the attestations received so far. In every sim run the metering
  service attests all assets at step 0, before anyone registers. A later attestation of an asset with meter
  history raises the denominator for later requests (a newcomer without history does not; next point).
- **Newcomers' paper doesn't count.** An asset attested with no meter history (`history_days: 0`, D106 newcomers)
  is left out of the denominator. Its `power_kw` is paper kW, and a liar's paper could otherwise inflate the zone
  so that its own entity fits under the cap. Such an asset still counts in its own entity's holding. Assets without
  `history_days` count as having history, as in D106.
- **Which zone:** `asset_limits` carries no zone, and adding one would change every attestation line in every trace.
  So the cap is built for an exchange with one zone, which is every sim run (`[cfg["zone"]]`, the gateway included).
  An `Exchange` built with the cap on and more than one zone raises an error at construction (fails closed). A
  multi-zone version needs the metering service to attest each asset's zone first.
- **D111 (data centers off):** those agents get no attestation, so their batteries are not in the denominator. On
  the real fleet that is 204 MW instead of 253 MW. The largest remaining single site is then 9.8 MW, 4.8%.
- **No claw-back:** a grant stands once given. A later change in the denominator never undoes it.

### 2. At registration: refuse the request, don't trim it

The request is refused with a new constant code, `ownership_cap`, with exchange-held numbers only:
`entity_kw` (held in the zone before the request), `request_kw`, `cap_kw`, `zone_kw`, `max_share`. Nothing from the
message is echoed (D69 rule 5). The refused agent is then handled by D101: `roster_status` "excluded: registration
rejected", `roster_excluded_reason` "ownership_cap". Its battery acts alone, outside the market, and the operator's
forecast holds its load as background (the existing D101 path).

**Why not grant up to the cap, as D38 and D107 do?** The grant would have to land inside one battery, and a partial
battery doesn't work here:
- A partial grant would lower the agent's granted power, and D107's trim would then cut its nominations. But
  imbalance is symmetric (`exchange/imbalance.py`): an honest agent whose battery delivers more than the trimmed
  nomination would be charged for the difference.
- The agent isn't told of a grant and plans with its whole battery. Fixing that means editing `agents/battery.py`,
  which the pre-registration integrity diffs cover.
- `sim/metering_cap.reference_kw` reads `max_kw` from the register message, so the acting-alone reference would
  still assume the whole battery.
- A partially enrolled battery is still in the market physically. Its hidden plan (the phantom-capacity mechanism)
  is not bounded by a trim.

So the grant is made in **whole assets**: the entity gets every asset that fits, in the order its agents register,
and an asset that doesn't fit is refused. Each request is judged on its own, so a later smaller asset can still fit.
This keeps D38's spirit at the level of the entity (it is granted up to the cap, and told why the rest was not)
without a partial battery.

### 3. Single sites larger than the cap

**An entity that holds nothing in the zone may always register one asset, whatever its size.** The cap then applies
to everything it adds after that.

Why:
- The risk the sweep measured comes from many batteries acting together under one owner. A single site's market
  power is D6's job (pivotal sellers), and its counted relief is bounded by D106's cap per asset.
- Refusing a single real site would remove real flexibility and could make a small world unrunnable. With 5 agents,
  for example, every agent is 20% of its zone.

**Real-fleet check (Dec 10, `../data` agents_metadata, 80 agents, one zone, 253.3 MW):** the largest single agent
is 10.6 MW, 4.2% of the zone (a data center). The next are 9.8 MW (3.9%) and 9.4 MW (3.7%). No agent is above 5%.
Every agent is its own legal entity unless a config sets `legal_entities`. So with the default on, the cap can't
refuse anyone in any real-fleet run without `legal_entities`. Those runs should stay identical apart from the header,
which the parity runs test.

**Scenario worlds that do change:**
- `redteam/proven_next.py` builds "Big Co", one entity holding H1 to H6, 30 MW of a 100 MW zone (30%), on
  purpose, to test R. With the cap on by default, H3 to H6 would be refused. The script therefore sets
  `ownership_cap: false` in the config it builds at run time, so that world keeps its pre-registered meaning (its
  output says so in its header).
- The owner-concentration configs (coalitions of 4.7%, 11.2%, 26.1% and 51.5%) change at 11.2% and above. That is
  the point of the re-run below.

### 4. Where the default lives

As D107 did:
- `Exchange(ownership_cap=None)` is off at class level, so unit tests that build an exchange directly are unchanged.
- Runs default to on through `sim/metering_cap.with_mode_defaults`: `ownership_cap` is set to 0.10 unless the config
  sets it.
- A config may set `false` (off) or a share in (0, 1].
- The exchange config, and so the trace header, gets `ownership_cap: {max_share: x}` only when it is on.

### 5. With D106's cap per legal entity (R)

The two caps do different jobs, and both stay:
- **R** limits the relief the exchange counts on from one entity, in MW, every step.
- **The ownership cap** limits how much battery power one entity brings into the market, as a share, at
  registration.

At the defaults in the sweep world, 10% of 253 MW is 25.3 MW, below R = 50 MW. A multi-asset entity can then
never reach R, so R binds only on a single grandfathered site above R (none in the real fleet), or when the
ownership cap is off.

The cap was expected to stop the case where R made things worse. At 50% share, withholding paid more with R on,
because R forced the price up, and an entity can no longer reach 50%. The re-run doesn't settle this: see Results.
On jan09, withhold-split's price lift tripled with the cap on, and the windows where withholding paid were not
re-run.

### 6. Telling agents

- The gateway replies to `register` at once with `granted_kw = min(claim, demonstrated)`, before the exchange has
  seen the request. An ownership-cap refusal therefore arrives afterwards, as a `reject` in the inbox with code
  `ownership_cap` and its numbers. `iface/gateway.py` already notes earlier register rejects
  (`_note_register_rejects`).
- `docs/agents/SKILL.md` gets:
  - a sentence under the register row: your entity's holding in the zone is capped; the first battery is always
    accepted; a refusal means your entity already holds its share; another agent of yours can't get around it;
  - a row in the reject-code table.
- `exchange/messages.py` REJECT_CODES gets `ownership_cap`. No new message type is needed. A reject is sent only
  when the cap binds, so honest runs gain no lines.

### 7. Known limits (stated in the code and docs)

- **Shell companies:** the cap relies on the legal entity the metering service attests. An owner who splits its
  batteries across separate entities gets around it. Checking who really owns an entity is outside the exchange,
  the same limit as R per entity (D14, D73).
- **Order:** which of an entity's own assets get in depends on the order its agents register. In the sim this is
  roster order, which is deterministic.
- **One zone only** (above).
- **10% is rough** (above).

## Tests (`tests/test_ownership_cap.py`, red first)

Exchange level, with synthetic attestations:
1. Several agents of one entity: assets are admitted while the holding stays within share × zone. The first that
   would exceed it gets `reject` `ownership_cap` with the numbers, and a later smaller one that fits is admitted.
2. A single asset above the cap, for an entity holding nothing, is admitted. The entity's next asset is refused.
3. Separate entities never limit each other.
4. Newcomer paper (`history_days: 0`) is left out of the denominator but counts in its entity's holding.
5. A deregistered asset (once inactive) no longer counts, so another of the entity's assets can then register.
6. Off by default in the class: no refusal, and no `ownership_cap` key in the config. On: the key is
   `{max_share: x}`. A share outside (0, 1], or the cap on with more than one zone, raises an error.
7. A refusal echoes nothing from the message.

Run level:

8. `with_mode_defaults` sets 0.10 and keeps `false` or a number. `proven_next` builds with `ownership_cap: false`.
9. Through `run_variant` on the synthetic stress fleet, if one is cheap enough for pytest: a grouped entity above
   the cap gets D101's "excluded: registration rejected" and reason `ownership_cap`, and the run goes on. (Otherwise
   at the exchange level only.)

Then a targeted local pytest (RAM gate 0.85 GB) and the full pytest on Maritime (`bench.cloud_pytest`).

## Proof runs (Maritime; `--period-start 2026-12-05 --period-end 2027-01-05`)

**A. Parity (identical to main where no entity exceeds the cap).** The same configs run at `origin/main`
`dc59640` (cap absent) and at the branch commit (cap on by default). They are copies with only the run name
changed, in `configs/parity_ownership_cap/`, declared in its README before the runs:
- arms A and B, jan12;
- arm C, jan12 with the max rule;
- arm C, dec07 and feb02 at $5;
- `oc_jan09_s05_on_tw` and `oc_jan09_s05_on_ph`: one entity with 2 assets at 4.7%, under the cap, with D106 on and
  delivery record on; honest and phantom.

**Pass:** every trace (exchange and selfish) is identical line for line, with the header and run_id set aside
(`bench.d110_parity same`). There is no `ownership_cap` reject in the branch runs, and every roster agent is active
(rule 10). 7 configs x 2 = 14 runs.

**B. Coalition re-run (report only).** jan09, D106 cap on (R = 50 MW, as the flagged reading), shares 10% (11.2%),
25% and 50%, each of renege, phantom, withhold-split and shade-half plus the honest twin. Each runs with the
ownership cap on (default) and off (`ownership_cap: false`), at the branch commit: 3 x 5 x 2 = 30 runs. The
attack, maker and judge files come from `owner-concentration` (`git checkout origin/owner-concentration -- <paths>`,
identical content, so a later merge is clean). The configs are those files plus a run-name suffix, and the off copy
adds `ownership_cap: false`.

A judge variant, `bench/ownership_cap_judge.py`, reuses `owner_concentration_judge`. It accepts agents excluded by
the cap only when attack and twin exclude the same agents for reason `ownership_cap`, and reports them as excluded
(D101). The judge must pass on a real saved trace first: the oc-main jan09 pair, where nothing is excluded.

Reported per share:
- gap and bound-step peak rise against the twin;
- price change, and other agents losing more than $10;
- coalition gain;
- the cap's own cost: the twin with the cap on against the twin with it off (an honest big owner, cut to 10%, brings
  less relief).

Estimated cost: about $0.013 a run (oc-main: $1.60 for 120), so 44 runs come to about $0.60, plus about $0.05 for the
full pytest.

## Review (read-only Plan agent, opus, Dec 10) and what changed

The verdict was that the design holds up. The order across entities is sound, because the denominator comes only
from attestations. These findings were applied:

1. **A register with several assets could get around the first-asset rule.** Only a request with exactly one asset,
   from an entity holding nothing in the zone, is admitted regardless. A first request with several assets is judged
   on its total (test added).
2. **Units and failing closed.** The holding and the request are measured in attested `power_kw`, never in the
   mandate's `max_kw`, so a low claim can't fit a whole battery under the cap. With the cap on, an asset with no
   attested limits is refused. The check runs last in `_on_register`, after every existing check, so no existing
   reject code changes (tests added).
3. **Two existing tests would break under default-on:**
   - `tests/test_proven_next.py` (Big Co with 2 of 3 agents);
   - `tests/test_owner_concentration.py` (a two-agent entity withholding).

   Both now set `ownership_cap: false`, with a comment.
4. **Replay.** The constructor accepts the header's own form, `{max_share: x}` (test added).
5. **Proof B labels.** After the cap, a coalition's enrolled share depends on roster order, not on its label. At "10%"
   the coalition enrolls about 8.7%, and the 25% and 50% coalitions fall to about 10% or less. Withhold-split's
   "half" may lose members to the cap. The judge reports each run's enrolled members and kW, and the members the cap
   refused. One window can't meet the pre-registered 2-of-3-windows flags, so **no flag verdict is drawn**. The
   cap-off arm is also compared with the saved oc-main jan09 traces (`bench.d110_parity same`), as a reproduction.
6. **What proof A covers.** Every real-fleet agent is its own entity, so the cap can't bind in those runs. Proof A
   shows that the code changes nothing when it doesn't bind, nothing more. Only proof B and the unit tests exercise
   a refusal (README says so).
7. **A late retry could slip in.** run_m1 decides D101 exclusion at step 0. A refused agent that retried later,
   once a sibling's deregistration freed room, would have been counted by the exchange while the simulator treated
   its load as background. **An ownership-cap refusal is now final for that agent for the run** (test added), and
   SKILL.md says that retrying won't help.
   - Known limit: an inert agent enrolled by default after a missed registration pause (the gateway's
     `enroll_default`) uses up its entity's share before an active sibling registers.
8. **Text errors.**
   - The newcomer and denominator wording is fixed.
   - The D111 figure is fixed: the largest remaining site is 9.8 MW, 4.8% of 204 MW.
   - Known limit: a software swap of a grandfathered site above the cap depends on order. If a sibling registers in
     the gap after the old agent's deregistration takes effect, the site is refused when it re-registers.

## Results (Dec 10, 2026; Maritime; recorded as found)

**Tests.**
- `tests/test_ownership_cap.py`: 11 tests. They were written with the code, not red first, since the laptop was
  below the 0.85 GB RAM gate for local pytest.
- Full pytest on Maritime at `4e4817c` (queue `ocap-pt-4e4817c`): **1,511 passed, 0 failed**, 14 skipped, 1
  xfailed; $0.021.

**Proof A, parity: 7 of 7 PASS.**
- Queues: `ocap-par-main` at `dc59640`, $0.023, and `ocap-branch-4e4817c`.
- `bench.d110_parity same`: every exchange and selfish trace is identical, header and run_id set aside, and the
  quiet stats are equal.
- The `_pcap` runs:
  - no `ownership_cap` reject;
  - 80 of 80 agents "active";
  - header `ownership_cap: {max_share: 0.1}`, which the `_pmain` runs lack.
- This includes the 2-asset entity at 4.7%, honest and phantom.

**Proof B, coalition re-run.**
- jan09, D106 on (R = 50 MW), at `4e4817c`: 30 runs, all MEASURED (`bench/ownership_cap_judge.py grid`; the table
  is in `runs/ownership_cap/table.txt`, not committed).
- **Reproduction:** the 15 cap-off runs are trace-identical to the oc-main runs at `75a88c5` (15 of 15 PASS).
- One window only, so **no flag verdict is drawn**.
- Each label is the coalition's share before the cap. After the cap it enrolls:
  - 22.2 MW at "10%" (7 of 8 members);
  - 25.1 MW at "25%" (11 of 21);
  - 24.2 MW at "50%" (17 of 40).

  Refused members act alone.

| Share | Strategy | Gap, cap off | Gap, cap on | Price change, off / on ($/MWh) | Others losing > $10, off / on |
|---|---|---|---|---|---|
| 10% | phantom | 56.8 MW | 43.5 MW | -33.4 / -31.5 | 70 / 70 |
| 25% | phantom | 106.8 MW | 50.1 MW | -32.9 / -33.9 | 57 / 57 |
| 50% | phantom | 166.1 MW | 48.4 MW | +10.9 / -42.9 | 26 / 38 |
| 10% | renege | 22.6 MW | 17.2 MW | 0.0 / 0.0 | 0 / 0 |
| 25% | renege | 50.0 MW | 21.4 MW | +0.1 / +0.3 | 0 / 0 |
| 50% | renege | 75.8 MW | 23.6 MW | +0.3 / +2.1 | 0 / 0 |

What the cap does:
- **It bounds the grid gap.** With the cap on, the gap is 17 to 24 MW for reneging and 43 to 50 MW for phantom
  capacity at every share. That is at or about R. Without the cap the gap grows with the share, up to 166 MW.
- **It doesn't stop phantom capacity's price harm.** At each share the price still falls by $31 to $43/MWh and 38
  to 70 honest agents still lose more than $10. Even 22 to 25 MW of phantom moves the price that far. That is the
  phantom fix's job.
- **The phantom's bound-step peak rise against its own twin is larger with the cap on.**
  - At 25%: 44.1 MW against 21.8 MW off.
  - At 50%: 48.2 MW against 4.8 MW off.
  - The absolute peak is higher too: 2,092 against 2,062 MW at 25%, and 2,158 against 2,092 MW at 50%.
  - At 10% the cap removed the rise: 0.0 against 14.4 MW.
  - **Explained (follow-up, Dec 10 evening; read-only split of the saved traces, no new runs).** The growth is
    mostly an artefact of the measure:
    - The measure is the attack's highest bound-step peak minus the twin's own highest peak, which may fall on a
      different step.
    - With the cap off, the honest twin's highest peak fell on an earlier step (02:00 or 01:00 UTC Jan 11). It was
      high there because the large honest coalition was in the market. That high baseline hid most of the attack's
      effect.
    - With the cap on, the attack's peak falls at or near the twin's peak step, so the full effect shows.
  - At the attack's own peak step, the attack raised load by about the same amount with the cap on as off: +48.0
    against +51.6 MW at 25%, and +48.2 against +61.9 MW at 50%.
  - Most of that comes from honest agents outside the coalition: +41.5 against +37.3 MW, and +39.9 against
    +27.5 MW. The phantom drives the final price at that step to $0 to $11/MWh, against $86/MWh in the twin, and
    they stop responding. The coalition's own part is +6.5 to +8.3 MW with the cap on, against +14.3 to +34.3 off.
    The refused members contribute nothing. They act alone the same way in the attack and in its twin.
  - **What is real:**
    - With an attack under way, the absolute peak is still higher with the cap on: +31 MW at 25% (2,092 against
      2,062) and +66 MW at 50% (2,158 against 2,092).
    - Part of this is the cap's own cost. Refused batteries act alone and don't respond, so the honest twin's peak
      is +8.5 MW higher at 25% and +22.6 MW at 50%.
    - The rest comes from the different world: with the cap on, the smaller phantom pushes the price to about $0
      at a later peak step (05:15 to 05:45 UTC), where nothing else is responding.
  - **For the 10% default:**
    - The cap doesn't reduce phantom capacity's harm to the peak, which comes from honest agents not responding to
      a collapsed price.
    - At 25% and 50% it adds its own cost on honest big owners.
    - It should be justified by the gap bound and by reneging, not as a defense against phantom capacity.
    - At 10% (1 member refused) its effect is small either way: absolute peak under attack 2,047.5 against
      2,054.3 MW.
    - One window and one seed.
  - Script: the session scratchpad `peak_split.py` (not committed).
- **Withholding at 50%: not settled by this window.** jan09 was already the 50% window where withhold-split lost
  money with D106 on in the sweep. The windows where it paid, dec11 and feb26, were not re-run. On jan09:
  - withhold-split lost money both ways: -$669 with the cap on, -$14.2k off;
  - but its price lift tripled, from $8.4 to $28.8/MWh, and the operator paid $19.6k more with the cap on, against
    $13.3k less off;
  - shade-half still gained a little: +$471 on, +$1.2k off, with the operator paying $3.0k and $2.7k more.
- **Another cost of the cap:** shade-half at 10% with the cap on left 20 others more than $10 worse off, against 3
  with the cap off.
- **The cap's own cost.** The honest twin with the cap on against off:

| Share | Members refused | Bound-step peak | Price | Operator pays | Coalition's honest value |
|---|---|---|---|---|---|
| 10% | 1 | +7.7 MW | -$0.35/MWh | -$2.7k | -$1.8k |
| 25% | 10 | +8.5 MW | +$1.46/MWh | -$9.9k | -$9.2k |
| 50% | 23 | +22.6 MW | +$10.30/MWh | -$28.6k | -$25.4k |

  An honest big owner cut to 10% brings less relief, so the peak is higher. The refused batteries act alone.

**Maritime cost:** $0.023 for parity at main, $0.603 for the 37 branch runs and $0.021 for the full pytest. **Total
$0.65.**

**A header note.** The run summary header records the config before `with_mode_defaults`, as it already does for D107 and D110. So `ownership_cap` appears in the exchange trace header, as `{max_share: 0.1}`, but not in the summary header unless the config sets it.
