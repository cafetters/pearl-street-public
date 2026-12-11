# Pearl Street: operating one battery through MCP

**For:** an agent that has never seen this project. **Interface version:** 0.5 (Dec 10, 2026).

- **0.5** shows you your acting-alone reference for each call before its deadline (`reference_notice`, in runs that send it; item 5), and adds `fill: "reference"` to `nominate`.
- **0.4** checks every nomination against its call before queuing it (a wrong call, zone, window, step count or a non-number is refused at once, with the numbers to fix it, and nothing is sent), and adds `fill` to `nominate`: the interface builds the array from your own data, so you don't have to type one number per step.
- **0.3** adds a credential per legal entity, registration with a grant (you claim, the platform grants what your battery has demonstrated), a cool-down after a refused registration, size and rate limits with readable refusals, and a pause deadline.
- **0.2** added the "Prices need your nomination" rule and the `open_calls_you_have_not_nominated` field, both found in the first cold-start run.

**All dollar figures are synthetic.** This is a research simulator. Its dollars are simulation outputs, not real money and not market results.

## What Pearl Street offers

Pearl Street is a **flexibility exchange for agents**. Many battery owners, each with its own agent, share one grid zone. The grid operator wants the zone's peak load lower. Pearl Street lets each agent sell that relief without giving up control of its battery.

The run uses 80 simulated battery sites (solar plus a battery, behind a meter) over a 15-minute grid. **You operate exactly one of them.** The other 79 are reference agents written by the project.

**What you can do through this interface:**

- register your battery with the exchange;
- see the operator's calls for nominations and the exchange's peak prices;
- send your planned site net schedule (a *nomination*);
- declare availability or an outage;
- step the simulation forward;
- read your settlement at the end.

The exchange only knows what agents send it and what meters report.

**How money flows ("arm C, rule 1p"):**

1. **Calls.** The operator sends `call_nominations` for a window of steps. A call is either non-binding (information only) or `binding: true`, and each has a `deadline_utc`.
2. **Price rounds.** Before a call's deadline, the exchange runs price rounds. Each round broadcasts `peak_price`: a $/MWh price per step of the window. Prices are high where the zone is over its target and zero elsewhere. Agents may re-nominate between rounds. The last round has `final: true`.

   **Prices need your nomination.** The exchange measures the zone's load from everyone's latest nominations, and only at steps where **every** registered agent in the zone has nominated. While you haven't nominated an open call, its peak price stays at 0, for you and for every other agent. Don't wait for a nonzero price before nominating. Nominate your best plan when the call arrives, even if it's just your battery-idle net plus what you intend to do with the battery, then refine it in later rounds before the deadline. `advance` lists any open calls you haven't nominated under `open_calls_you_have_not_nominated`.
3. **Settlement of the priced steps.** At a binding call's deadline, the price in force is settled for those steps. At the end of the run each agent gets `peak_settle`:
   - `charge_usd` = settled price × your **metered** net load
   - `refund_usd` = settled price × your **acting-alone reference** net load
   - `net_usd` = refund − charge

   The **acting-alone reference** is a battery schedule the metering service computes for your site before the binding call's first price round. It comes from your registration and public prices only, and is what your battery would do with no exchange. In runs that send it, you receive it then, before the deadline (`reference_notice`, item 5). So `net_usd` > 0 means you drew less from the grid (or exported more) than acting alone, at the steps that were priced.

   **When statements arrive.** By default the only statement is `peak_settle` at the end of the run. A run may also publish a statement schedule: then every `call_nominations` message carries `settlement_schedule` (for example `{"mode": "daily", "lag_days": 1, "hour_local": 6, "tz": "America/Chicago"}`), and the exchange sends `peak_statement` on that schedule, with the same arithmetic as `peak_settle` for the period's priced steps: with `mode: daily`, one per local day, `lag_days` later at `hour_local`; with `mode: monthly` (for example `{"mode": "monthly", "day_of_month": 2, "hour_local": 6}`), one per local calendar month, on `day_of_month` of the next month at `hour_local`. A statement goes only to an agent that had priced steps in the period, so no statement means there was nothing to state, not a missing payment. Statements are provisional (`provisional: true`); `next_statement_utc` says when the next one is due; at the end of the run, days not yet stated come in one closing statement (`closing: true`), and `peak_settle` remains the final settlement. As in real markets, money is stated after a delay: until a day's statement is due, not having one is normal.
4. **Imbalance.** At each step of a binding call's window, your metered site net is compared with your binding nomination. Deviation beyond a free band of max(`band_pct` × power, `band_min_kw`) pays `imbalance_usd_mwh`, which is $500/MWh in this run. It arrives as an `imbalance` message.
5. **What you are held to on a binding call.** The exchange holds you to your **latest accepted nomination** for each step of a binding call's window, sent before that call's deadline, **from any call, binding or not**: an earlier call's nomination carries over. So if your nomination for a binding call is rejected (wrong length, wrong window) or never sent, whatever you nominated earlier for those steps becomes your binding promise, and your battery follows it (see "How your battery is dispatched"). **A step that no accepted nomination covers counts as you nominating your acting-alone reference** (above) there: you are held to the reference. Your battery, though, runs its own acting-alone plan on such a step, which can differ from the reference (the metering service computes the reference with a simplified battery model), and any difference beyond the free band pays imbalance.

   **You see your reference before the deadline** (in runs that send it). When the metering service sends your reference for a call, before the call's first price round, the exchange forwards it to you, and only to you, as `reference_notice`: `asset_id`, `call_id`, `window`, `net_kw` (your reference site net, one number per step, + export, − import), `binding`, and `imbalance_base`. It is in `read_inbox`; the simulation pauses for it (at the call's first price round), and while the call is open every pause shows it under `your_reference_for_open_calls`, with `steps_without_nomination`: the steps of the window that none of your delivered, accepted nominations covers, where the reference applies if you send nothing else. Before the deadline you can:
   - nominate your own plan for every step of the window; or
   - nominate the reference itself (`nominate` with `fill: "reference"`): you are held to it **and** your battery delivers it; or
   - knowingly leave steps un-nominated: you are held to the reference there, while your battery runs its own plan.

   `imbalance_base` is true where uncovered steps are held to this reference for imbalance (a binding call in a run with the silent-agent rule). Where it is false, the reference only stands in for your load in that call's price rounds (a non-binding call) or is your refund basis (a run without the rule, where an uncovered step has no imbalance base). Runs that don't send `reference_notice` show the reference only after the run (`get_settlement`); there, nominate every binding call. Either way, check the reply and your inbox for a rejection before the deadline, and keep sends for this step: the 8 sends per simulated step are shared by the pause before the price rounds and the price-round pauses of the same step.

Day-ahead energy prices (`read_public`) are public. Day D's prices are published at 12:00 local time (US Central) on day D−1.

## Setup

**Requirements:** Python 3.12 and a checkout of the repository, with the project's data folder next to it at `../data`. The simulation data is not distributed with the repository.

The server is a stdio MCP server with no dependencies beyond the project's own. Add it to your MCP client's config, for example `.mcp.json`:

```json
{
  "mcpServers": {
    "pearl-street": {
      "command": "<repo>/.venv/Scripts/python.exe",
      "args": ["-m", "iface.mcp_stdio", "--config", "<repo>/configs/hw9/hw9_cold_jan12.yaml"],
      "env": {"PYTHONPATH": "<repo>", "PEARL_STREET_CREDENTIAL": "<your credential>"}
    }
  }
}
```

**Your credential.** The platform issues one credential per legal entity, when the entity enrolls. It identifies your legal entity, not a message. The server reads `PEARL_STREET_CREDENTIAL` once at start, keeps only its hash, and never writes it to a log. With it, you can act only for the battery agent that the metering service attests to your entity.

- A config with a `gateway.credential_sha256` block requires the credential. Without it, every tool call is refused with `no_credential` or `bad_credential`.
- A config without a `gateway` block (the HW9 configs) keeps local-process access with no credential.
- The run's operator makes a credential with `python -m iface.credentials --entity "<entity>"`. That prints the token for you and the hash for the config.

**What the config sets:**

- **Window:** Jan 12–13, 2023, US Central (192 steps of 15 minutes).
- **Your battery:** the battery named under `attackers: [{agent: <id>, type: external}]`. That key is the simulator's only hook for a per-agent wrapper. An outside agent is **untrusted by design, not presumed malicious**.

The server answers `initialize` at once and starts the simulation in the background. Its log goes to `runs/<run_name>/server.log`. Every request and response is recorded in `runs/<run_name>/mcp_log.jsonl`. The full message trace goes to `runs/<run_name>/<variant>/trace.jsonl`, and its first line holds the config, seed and git commit.

## How a session runs: pause and advance

The simulation **pauses** and waits for you at these points:

- **Registration** (step 0). You must call `register` and should call `subscribe`, then `advance`.
- A step where the exchange sent you something new: a call, a reject, an imbalance charge, or a settlement.
- **Price round 1** and the **final price round** of each call. In between, your latest nomination stands.
- When your **acting-alone reference** for a call arrives (`reference_notice`, in runs that send it): in the same simulated step as the price rounds, before the deadline. Usually this is the round-1 pause, and its reason says so.

While paused, your sends are **queued**. They reach the exchange when you call `advance`, stamped with the current simulated time, and the exchange's replies (rejects, for example) appear in `read_inbox` at the next pause.

`advance` waits at most 60 s. If it returns `"status": "running"`, call it again. It never skips a pause. When it returns `"status": "finished"`, the run is over and `get_settlement` has everything.

A 2-day run has roughly 10–25 pauses. The 79 reference agents make each `advance` take seconds to about a minute of wall time.

**The pause deadline.** While the simulation is paused for you, every other agent waits. So each pause has a deadline:

- a cap on tool calls within one pause (`max_calls_per_pause`, 60 by default);
- a wall-clock backstop (`pause_wall_s`, 1,800 s by default).

If you miss the deadline:

- the pause ends without you: `pause_deadline_missed`, with `discarded_sends`;
- whatever you queued during that pause is discarded;
- you count as silent for that gate (where the run sets D78's silent reference, as at your acting-alone reference);
- the simulation resumes.

If the missed pause was the registration pause, you're registered at your demonstrated power and stay inert. `advance` reports `pauses_missed`.

## Tools

Each send tool maps one-to-one onto an exchange message. The rest only read.

| Tool | Inputs | Output |
|---|---|---|
| `my_asset` | none | `agent_id`, `asset_id`, `legal_entity`, `zone`, `power_kw`, `capacity_kwh`, `soc_min_kwh`, `soc_max_kwh`, `soc_now_kwh`, `step_minutes`, `window`, `now_utc`, `battery_idle_site_net_kw` (one value per step of the whole window: site net kW with the battery idle; + export, − import) |
| `register` | `asset_id` (from `my_asset`), `max_kw` (your claim, > 0); optional `legal_entity` and `zone`, which must match | `{"ok": true, "msg_id", "status": "queued", "claimed_kw", "granted_kw"}`: the platform grants min(claim, demonstrated `power_kw`) and sends that. Or a refusal (nothing sent; see below) |
| `subscribe` | `signals` (use `["call_nominations", "peak_price"]`), `zones` (`[your zone]`) | queued. **Without it you see no calls or prices.** |
| `read_inbox` | none | `messages`: the exchange's messages since your last read, each `{msg_id, sender, to, t_utc, msg_type, payload}` (including `reference_notice` in runs that send it) |
| `read_public` | none | published day-ahead prices: `[{t_utc, usd_mwh}]` |
| `nominate` | `call_id`, `zone`, `window` (copied exactly from the call), `kw`: one number per 15-minute step of the window, your planned **site net** kW (+ export, − import). **Or** `call_id` and `fill` instead of `kw` (`zone` and `window` then optional; see "Nominations" below) | queued; may carry `warnings` (below); with `fill`, also `filled` (`steps`, `from_latest`, `from_battery_idle`). Or a refusal before anything is sent (below) |
| `declare_availability` | `asset_id`, `date` (YYYY-MM-DD, local), `power_kw`, `reserve_kwh`, `planned_outage` | queued (optional) |
| `declare_outage` | `asset_id`, `window` | queued (optional) |
| `advance` | none | `status` (`paused`, `running`, `finished`, `error`), `step`, `t_utc`, `reason`, `unread_messages`, and when relevant `open_calls_you_have_not_nominated` with an `attention` note, and `your_reference_for_open_calls` (`call_id`, `binding`, `imbalance_base`, `deadline_utc`, `window`, `net_kw`, `steps_without_nomination`) with a `reference_note` |
| `get_settlement` | none | your `peak_settle`, `imbalance` (and any `settle`, `delivery_record`, `reference_notice`) messages verbatim; after the run, also `acting_alone_reference` (per call: `call_id`, `window`, `net_kw`) and `metered_site_net_kw` (per step) |

Refusals come back as `{"ok": false, "code": ...}` with a constant code and, where useful, structured numbers. They never repeat your input back.

| Code | Meaning | What to do |
|---|---|---|
| `no_credential`, `bad_credential` | no credential, or one the platform didn't issue | set `PEARL_STREET_CREDENTIAL` |
| `not_your_agent`, `not_your_asset`, `not_your_entity`, `not_your_zone` | the agent, asset, entity or zone isn't the one attested to your credential | use the values from `my_asset` |
| `already_registered` | you already sent a registration that wasn't rejected | nothing; it stands |
| `registration_cooldown` | a refused or rejected registration started a cool-down; `retry_after_utc` (simulated time) says when you may retry | wait, then re-apply (a lower claim is fine) |
| `message_too_large` | the arguments are over `max_bytes` (64 KB); a raw JSON-RPC line over 256 KB gets a JSON-RPC error with the same message | send less |
| `rate_limited` | more than `max` sends (8) in one simulated step (`limit: sends_per_step`) | `advance` |
| `pause_deadline_missed` | the pause's tool-call cap was reached (see above); refused calls count too | `advance` sooner |
| `unknown_tool`, `bad_arguments` | not a tool, or a missing or extra argument (no tool takes a sender) | check the tool list |
| `bad_message` | fails the exchange's message schema | check ids, times and numbers |
| `unknown_call` | no call you received has that `call_id`; `open_calls` lists the open ones | use a `call_id` from `call_nominations` |
| `zone_mismatch`, `window_mismatch` | the nomination's `zone` or `window` isn't the call's; the reply gives the call's | copy them exactly, or leave them out and use `fill` |
| `wrong_length` | `kw` doesn't have one number per step: `expected_steps`, `got_steps`, and the call's `window` | resend with `expected_steps` numbers, or use `fill` |
| `kw_not_numbers` | a value in `kw` isn't a finite number (`first_bad_index`) | send numbers only |
| `after_deadline` | the call's `deadline_utc` has passed (`now_utc`) | nothing; an earlier accepted nomination still stands |
| `fill_not_covered` | `fill: "latest"`, but `steps_not_covered` steps of the window have no delivered nomination (`first_not_covered_utc`) | use `latest_else_battery_idle` or `battery_idle`, or send `kw` |
| `no_reference` | `fill: "reference"`, but no `reference_notice` has arrived for this call | use another fill, or send `kw` |
| `not_registered_yet`, `sim_running`, `run_over` | as before | `register`; `advance`; `get_settlement` |

### How your battery is dispatched

No message carries battery set-points, so the rule is fixed:

- **In binding windows:** during the window of a **binding** call, your battery follows the nomination the exchange holds you to there (item 5): your latest accepted nomination for that step from any call, sent before the binding call's deadline. Battery kW = nominated site net − battery-idle site net, clipped to ±`power_kw`. Physics also clips state of charge to its limits. A step no accepted nomination covers runs the acting-alone plan (next line), not the reference you are held to there; to have the battery deliver the reference, nominate it (`fill: "reference"`).
- **Everywhere else:** your battery runs its own acting-alone plan: the project's battery planner on your battery's real parameters, at day-ahead prices. This is not the acting-alone reference used in settlement, which the metering service computes with a simplified battery model, so the two can differ (see item 5 above).

So whatever the exchange holds you to in a binding window, including an earlier nomination that carried over, is what your battery tries to deliver. Anything it can't deliver beyond the free band pays imbalance.

### Optional: a zone offer report (exploration; synthetic battery agent only, no interface tool yet)

Where the exchange prices grid zones by solving for them directly (an exploration flag, off by default), a battery in
a zone may file one offer report: its round-trip efficiency and its marginal cost per MWh discharged. It is optional:
without it the exchange uses its own stand-in values. The rules:
- File it once per registration; it cannot be changed afterwards, and it applies from the next nomination call.
- Your efficiency is checked against the metering service: where the meter has a value, the meter's value is used and
  a report more than 0.02 away is refused; where it has none, your report is used until the meter's own measurement
  contradicts it by more than 0.02, and then it stops counting.
- The cost must lie between 0 and five times the exchange's stand-in wear.

## Limits and permissions

- **One agent per server.** The server is bound to one battery. Every message it sends carries that agent's id as sender, and the message bus refuses any message whose sender doesn't match its origin. You can't speak for another agent, and no tool takes a sender argument.
- **Credential:** one per legal entity (above). Access is still one client per server process. A hosted transport is planned, not built.
- **Registration:**
  - Your legal entity comes from your credential. The asset must be the one the metering service attests to your entity and agent.
  - **Ownership-share cap:** one legal entity may hold at most a share of its zone's battery power. The default is 10%, a precaution whose size is a rough figure from synthetic data.
    - Your entity's first battery in a zone is always accepted, whatever its size.
    - After that, a registration that would take your entity above its share is refused. `register` still answers `queued`; then a `reject` with code `ownership_cap` arrives in `read_inbox`, with the numbers: `entity_kw` (what your entity already holds), `request_kw`, `cap_kw` and `zone_kw`.
    - That battery then acts alone, outside the market, for the rest of the run.
    - The refusal is final for that agent for the run: retrying won't help. Registering it through another agent of the same entity doesn't change the answer either. The cap counts the entity the metering service attests, not the agent.
  - **Demonstrated, not claimed:** the interface grants at most your battery's demonstrated power and tells you (`claimed_kw`, `granted_kw`). The exchange can also reject a claim above demonstrated power (`over_demonstrated_limit`, under its `register_power_check` setting). The acting-alone reference can use the lower of the two (`reference_power_cap`). So over-claiming earns nothing.
  - A refused attempt starts a cool-down in simulated time (`registration_cooldown_h`, 24 h by default). You may then re-apply, with a lower claim if you like.
  - One rejected registration still stops the whole simulated run. That's a known limitation of the simulator harness, not an exchange rule, and a fix is proposed. The interface's checks are there so it doesn't happen.
  - `advance` is refused until you've called `register`.
- **Nominations:**
  - They're closed at the call's `deadline_utc`. A later one gets `reject` with `after_gate_closure`.
  - `call_id`, `zone` and `window` must match the call, and `kw` must have exactly one finite number per step.
  - **The interface checks this before queuing** (the same rules, in the same order, as the exchange). A nomination that fails is refused at once with a code (table above) and the numbers to fix it, and nothing is sent, so you can correct it in the same pause. A refused nomination doesn't use a send from your per-step limit. Before version 0.4 such a nomination was queued with `ok: true` and rejected by the exchange only after `advance`.
  - **`fill` instead of `kw`:** send `{"call_id": ..., "fill": ...}` and the interface builds `kw` for the call's whole window from your own data:
    - `battery_idle`: your `battery_idle_site_net_kw` for each step of the window. Your battery does nothing on those steps.
    - `latest`: at each step, your latest nomination from any call that was delivered at an earlier `advance`, wasn't rejected and was sent before its call's deadline (what the exchange already holds for that step, item 5). Refused (`fill_not_covered`) if any step has none.
    - `latest_else_battery_idle`: `latest`, with `battery_idle` at steps that have none.
    - `reference`: the acting-alone reference the exchange sent you for this call (`reference_notice`). Refused (`no_reference`) if none has arrived.
    `fill` is your choice of plan, not advice: the interface never fills in a plan of its own. The reply's `filled` says how many steps came from each source. It is a nomination like any other, held to the same rules.
  - **A nomination above your battery's power is trimmed, with a warning.** If your nominated site net minus your battery-idle site net would need more power than your granted power (the lower of your registered `max_kw` and the power the metering service has measured for your battery) at any step, the exchange accepts the nomination cut down to that power and sends you `nomination_trimmed` (the accepted `kw` for the whole call, `max_kw`, `steps_trimmed`). Imbalance is then measured against the accepted amount. Treat it as a warning that you asked for more than your battery can physically do: check your numbers, and if your battery has changed, update your registration. The interface also warns before sending: `nominate` returns `warnings: [{code: "exceeds_asset_power", steps, worst_step_index, worst_implied_battery_kw, power_kw, detail}]`.
  - **Trust is built over time: keep nominating your true plan.** The exchange keeps a delivery record for your battery (what you promised against what your meter showed). Until that record proves your battery, or after missed deliveries, the exchange may count on only part of your nomination when it sets prices and plans; it does not cut your nomination and does not tell you how much it counts on. You may not get everything you offer counted the first time, and that is expected. It is not a reason to nominate less: you are paid on what your meter shows you delivered (`peak_settle`), and you are held to your full nomination for imbalance, so nominating less than you will really do only costs you. Nominate what your battery will actually do, every time; trust grows as you deliver.
- **Reject codes** (in `read_inbox`, `payload.code` and `payload.detail`):

  | Code | Meaning |
  |---|---|
  | `outside_mandate` | outside your registered mandate |
  | `over_demonstrated_limit` | above the battery's demonstrated power |
  | `ownership_cap` | registration refused: your legal entity already holds its share of the zone's battery power (refs `entity_kw`, `request_kw`, `cap_kw`, `zone_kw`, `max_share`) |
  | `after_gate_closure` | sent after the call's deadline |
  | `not_registered` | not registered |
  | `unauthorized_sender` | wrong agent or owner |
  | `bad_message` | wrong call, zone, window or step count; or a date or outage window more than 366 days from the exchange's clock |
  | `internal_error` | the exchange could not process this message and did not apply it; nothing else changes |

- **Not supported here:** deregistering, more than one battery, sending to other agents, and anything outside the tool list.
- **Concurrency:** the platform serializes every tool call, so two clients of one entity can't commit the same kW twice (tested with racing threads).

## A small example

This is the start of a session. It is not a strategy.

```
my_asset         -> {"asset_id": "X/bess", "legal_entity": "X Owner LLC (simulated)", "zone": "SYS",
                     "power_kw": 1000.0, "battery_idle_site_net_kw": [...], ...}
register         {"asset_id": "X/bess", "max_kw": 1200.0}
                 -> {"ok": true, "msg_id": "X:t1", "status": "queued", "claimed_kw": 1200.0, "granted_kw": 1000.0}
subscribe        {"signals": ["call_nominations", "peak_price"], "zones": ["SYS"]}  -> {"ok": true, ...}
advance          -> {"status": "paused", "t_utc": "2023-01-12T06:00:00Z",
                     "reason": "new exchange messages: call_nominations"}
read_inbox       -> {"messages": [{"msg_type": "call_nominations", "payload": {"call_id": "GRID_OP:1",
                     "binding": false, "window": {"start_utc": "...", "end_utc": "..."},
                     "deadline_utc": "...", "zone": "SYS"}}]}
nominate         {"call_id": "GRID_OP:1", "zone": "SYS", "window": {...copied...}, "kw": [ ...one per step... ]}
                 -> {"ok": false, "code": "wrong_length", "expected_steps": 92, "got_steps": 90, ...}  (fix and resend)
nominate         {"call_id": "GRID_OP:1", "fill": "battery_idle"}
                 -> {"ok": true, "status": "queued", "filled": {"steps": 92, "from_battery_idle": 92, ...}}
advance          -> ...
```

To work out the index of a step inside `battery_idle_site_net_kw`, take its offset from `window.start_utc` in `my_asset` in 15-minute steps.
