# Competitors and comparable platforms (Dec 2026)

*Written Dec 10, 2026 from public web sources (links at the end, numbered [n]). Company figures are what each company
says about itself and are labelled "company figure"; they often disagree from page to page. Pearl Street figures are
copied from `docs/results.md` only. Nothing here was run.*

**Words used below**
- **Grid operator.** The buyer of flexibility. A *local grid company* (in Europe a DSO, distribution system operator)
  runs the wires to homes and businesses. A *national system operator* (a TSO; NESO in Great Britain) balances the whole
  system. A US *utility* often does both jobs for its area.
- **Aggregator or VPP (virtual power plant).** A company that signs up many small sites (batteries, chargers, thermostats,
  factories) and sells their combined flexibility. In US markets this role is called a curtailment service provider.
- **Availability payment.** Money for standing ready. **Utilisation payment.** Money for actually delivering when called.
- **Pay-as-bid.** Each winning seller gets its own offered price. **Pay-as-clear.** All winners get the same price, set by
  the last offer accepted.
- **Baseline.** The estimate of what a site *would have used* without the event. Delivery is baseline minus metered use.
  Most programs build it from the site's recent similar days (for example "10 of the last 10 weekdays").
- **Acting alone (Pearl Street).** What a battery would have earned by itself on the same prices with no exchange. Pearl
  Street's settlement rule "1p" computes this schedule itself from the battery's registered limits and the day's prices,
  and pays each agent against it.

---

## Summary

1. **The field is crowded, but almost nobody does what Pearl Street does.** Existing platforms are either procurement
   marketplaces (Piclo, NODES, EPEX Localflex, GOPACS), fixed-rate programs (NESO's Demand Flexibility Service,
   ConnectedSolutions, California's emergency programs), or aggregators that keep a share of market revenue (Voltus,
   CPower, Enel, Leap). All of them pay against a historical baseline, a baseline the seller declares, or a fixed rule,
   and none publishes attack test results.
2. **Pearl Street's real differences are four.** (a) It pays against a computed acting-alone schedule, not a history of
   past days, which removes the baseline-inflation tricks behind several US enforcement cases. (b) It coordinates with a
   posted price over several rounds while agents publish their plans, so the operator sees the herd before it forms.
   (c) It is built for outside software agents, including AI agents: limits are enforced in code and the interface is
   attack-tested. (d) Its settlement is designed so that it never itself pushes an honest participant below acting
   alone. This holds in simulation for our reference agents, within a small tolerance.
3. **Its gaps are just as clear.** The money in Europe is in *local* congestion, and Pearl Street's zone product has not
   passed its test. Posting a price is not new: US and Australian dynamic-pricing pilots do it, with mixed evidence on
   response (SCE's small first pilot saw little). And everything is simulated on semi-synthetic data, with 80 agents and
   no regulatory standing.
4. **Who would pay.** A utility or grid operator that runs a battery program, as a software licence. Sellers join free
   (Piclo's model).
5. **First step.** Run a shadow settlement alongside an existing pay-for-performance battery program for one summer: real
   meters, no money moving.

---

## 1. Comparison table

| Platform | What it is | Buyer | Seller | How the price is set | Baseline and settlement | Non-delivery and gaming | Scale (company figures unless noted) | Business model |
|---|---|---|---|---|---|---|---|---|
| **Piclo** (UK, EU, US, Australia) [1-6] | Independent marketplace: grid operators publish needs ("competitions"), sellers bid, Piclo runs auction, dispatch relay and settlement. Doesn't control devices | Local grid companies, NESO, US utilities (National Grid, Eversource, UI) | Aggregators, battery and EV operators (Octopus, Enel X, Sunrun) | Competitive auctions set by each buyer, often with ceiling or guide prices; availability and utilisation fees | Historical baselines in the UK; Connecticut uses 10 of 10 past days, adjusted 2 h before the event. Monthly run (second week, for the month before), with a dispute step | Buyer-specific penalties for under-delivery (e.g. NESO's Local Constraint Market) | 48+ GW and 600,000+ assets registered, 500+ sellers, $100M+ contracts, 3+ GW procured (figures vary by page). US: 1 GW, 350+ utility buyers in 6 months (Sep 2025) | Free for sellers; buyers pay a subscription to run markets |
| **GOPACS** (Netherlands) [7-10] | Joint platform of the Dutch grid operators. Not an exchange: it uses intraday orders already on ETPA, EPEX and Nord Pool | TenneT and Dutch local grid companies | Sites over 1 MW via a certified congestion service provider; smaller sites via capacity contracts | Pay-as-bid, continuous. The grid operator pays the *spread* between a sell order inside the congested area and a buy order outside, so the national balance holds | Settled through the trading platform after delivered MWh are checked. Day-ahead contracts (fixed windows or on call) add availability fees | Once matched, delivery is obligatory. Seller must avoid double activation. Literature flags "inc-dec gaming" (bidding to profit from predictable congestion) [11] | Public data portal of volumes and euros; totals not pulled for this note | Owned and funded by the grid operators |
| **NODES** (Norway, Sweden, UK pilots) [12-15] | Market platform for local flexibility, plus GridTools decision support for operators | Local grid companies (Glitre, Agder, Ellevio, Vattenfall), sometimes the TSO | Aggregators and direct sites: backup generators, bus-depot batteries, hospital boilers, home chargers | Continuous pay-as-bid for activation (ShortFlex); availability auctions (LongFlex); "MaxUsage", paid to keep use under a set level | Each bid carries its own baseline. Norflex: reserved 2 h ahead, checked and settled 2 h after delivery | Under-delivery cuts payment pro rata, no further penalty (Norflex) | 3.3 TWh reserved, 11 GWh activated, 35,000 automated trades. Euroflex: 8 grid companies, ~20 sellers, Dec 2025 volume ~7x Dec 2024 | Membership and platform fees from operators |
| **EPEX Localflex** (UK, NZ, link to GOPACS) [16-18] | Auction platform run by the European power exchange for UK Power Networks since Apr 2024 | UK Power Networks (London, South East, East) | Any site or portfolio of 10 kW or more | Day-ahead auction, pay-as-bid, gate at 12:00. Cleared at least total cost; offers above a maximum price rejected (UK Power Networks has offered up to £600/MWh) | Seller submits meter data after delivery for baseline calculation | Per the buyer's service terms | 300,000+ assets connected (Jun 2026) | Exchange fees and operating contract |
| **enera** (Germany, ended) [8, 19] | EPEX-run local flexibility market pilot, 2019-2020 | TenneT, Avacon, EWE NETZ | 6 marketers, 250 plants (wind, biogas, storage, power-to-gas) | Exchange order book | Partial delivery paid zero; penalties set to zero for the pilot | Operators said they need their own forecasts, not sellers' baseline claims | 360 MW, 4,000 orders, 130 trades | Grant-funded. Ended: Germany kept congestion relief regulated (Redispatch 2.0), and sellers saw a weak business case |
| **Equigy** (NL, DE, CH, AT, IT) [20] | Data platform owned by national system operators, giving aggregators one front door to balancing markets | National system operators | Aggregators of home batteries and EVs | The national market's own rules | Delivery checked with device makers' data (independent "validation data providers") | Validation by third-party device data | NL: 14 new sellers, 3 GW extra prequalified | Non-profit subsidiary of system operators |
| **NESO Demand Flexibility Service** (GB) [21-27] | National program: NESO posts a requirement within the day; providers bid | NESO | Suppliers and aggregators (Octopus "Saving Sessions", Axle, Hugo), down to 0.1 MW since Apr 2026 | Pay-as-bid, utilisation only. Guaranteed price and test events removed in 2024 | Baseline from the 10 most recent like-days (P376 method); self-nominated baseline allowed for businesses from Apr 2026. Weekly settlement files | Published performance curve: delivery 50-120% paid on what was delivered; 25-50% scaled down; under 25% paid nothing; over 120% capped. Negative delivery can owe NESO. £76.7k of penalties in winter 2024/25 | Winter 2024/25: 44 events, 5,421 MWh accepted, £944k paid, average £210/MWh (max £1,290). 2.46M sign-ups. Takes over constraint management from Piclo's Local Constraint Market from Oct 7, 2026 | Public service, cost passed to bill payers |
| **Voltus** (US, Canada) [28-32] | Aggregator in all nine North American wholesale markets | Grid operators, utilities, data-center operators | Businesses (and homes via partners) | The program's or market's price; Voltus keeps a share | The market's baseline (varies) | Customer pays nothing out of pocket for under-performance; Voltus carries the risk. $18M FERC settlement (Jan 2025) for registering sites without consent and offering capacity that would not perform [31] | 8.1 GW managed in 2025 (8.5 GW on another page), $240M to customers in 2025, 22,000+ sites | Revenue share. Raised a $225M Series D (Oct 2026, per a secondary source) |
| **CPower** (NRG, US) [33, 34] | Business demand-response and VPP aggregator. NRG bought it Jan 30, 2026 | Grid operators and utilities | Businesses | Market or program price | Market baselines | Market penalties (see PJM below) | ~6 GW (secondary source) | Revenue share, now inside a power retailer |
| **Enel North America and Leap** (US) [35] | Enel runs utility programs and aggregates; Leap is software-only access to programs | Utilities (Enel-run programs in WA, AZ, Tennessee Valley), CAISO, PJM | Device makers and installers (Leap: 100+ technology partners) | Program price | Program rules | Program rules | Leap: 400,000+ sites and devices | Leap: revenue share via partners |
| **Renew Home / OhmConnect** (US) [36, 37] | Residential VPP: Google Nest's energy team merged with OhmConnect (2024); since renamed Everyday Electric | Utilities (100+ programs), CAISO | Households with thermostats and devices | Program or market price | Market baselines | Program rules | ~3 GW controlled (2024); 237,000 CAISO-registered users | Revenue share, utility contracts |
| **Tesla and Sunrun VPPs** (US) [38-42] | Device makers and installers enrol their own fleets in utility programs | Utilities (ConnectedSolutions in New England, co-ops like GVEC), California's state program | Homeowners with Powerwalls or Sunrun systems | Fixed: ConnectedSolutions $275/kW per summer (raised to $400/kW in grid-constrained spots), rate locked 5 years | Paid on energy actually delivered in events (up to 60 per summer, 3 h each) | Customers may opt out of events; participation 95-99.8% | ConnectedSolutions ~350 MW region-wide; Tesla there ~8,300 Powerwalls (47 MW). Sunrun: 107,000 customers, 18 GWh dispatched in 2025, peak 429 MW | Installer is paid by the program and passes part to homeowners |
| **US wholesale and state programs** (reference) [43-47] | PJM capacity demand response; California's Emergency Load Reduction Program (ELRP) and Demand Side Grid Support (DSGS) | Grid operators, state agencies | Aggregators and sites | PJM: capacity auction. ELRP: fixed $2/kWh. DSGS batteries: monthly capacity price | PJM: customer baseline. DSGS batteries: zero or fixed "prescriptive" baseline, moving to 10-in-10 days from 2026 | PJM: failed tests cost $262/MW-day ($26.8M in 2025/26, 4% of revenue). ELRP: no penalty at all | PJM load management ~7.7 GW committed. DSGS: Option 1 suspended for 2026 as funds ran short | Public programs |
| **US dynamic-price pilots** (PG&E, SCE; Ausgrid in Australia) [48-51] | Utility posts day-ahead hourly prices; automation providers move devices | Utility | Customers via 18 automation service providers | Posted hourly price, with location-specific distribution parts | Shadow bill compared with the customer's normal rate | None. SCE's first pilot (40 customers) found no consistent, large response, likely because price gaps were small; building-control demos responded strongly [15] | PG&E: 338 MW, 2,352 sites. SCE: ~150 MW | Regulated pilot through 2027 |
| **AI and automated-trading startups** [52-61] | Seller-side software: Kraken and Axle (home device fleets), Synop (multi-agent site-to-settlement), sight-E, Gnist, Dagenta (AI battery trading), GridAIX (game-theory coordination of homes), LōD and Yes Energy (market data over the MCP agent protocol) | n/a (they sell *into* the markets above) | Their own or clients' assets | Existing markets | Existing markets | Their own risk controls; human approval for big changes (Synop) | Kraken: 270,000+ devices, 1.7 GW; Axle: 300,000 devices, 2 GW | Share of trading result, SaaS, or revenue share |
| **Pearl Street** (simulation) | Exchange: posts a peak price over a few rounds, agents re-plan, pays on metered delivery against acting alone | Grid operator (simulated) | Battery and data-center agents, our reference agents or outside agents through the interface | Posted peak price capped at the operator's avoided cost, updated over rounds (price mode) | Against acting alone, computed by the exchange (rule 1p); delivery record and proven capacity per asset | Rules in code. 40 judged attack cases: 35 pass, 5 attack never triggered, 0 fail; top attacker gain $0.00 | 80 agents, semi-synthetic data. 400 and 800 being tested | None yet |

---

## 2. Where Pearl Street is genuinely different, and where it isn't

### Genuinely different

**1. It pays against "what you would have done alone," computed, not guessed from history.** Every platform above
measures delivery against a baseline built from the site's past days, or against a fixed number. That is exactly what
gets gamed:
- A paper mill ran its own generator less during the baseline days so its grid use looked high, then "reduced" it
  (Rumford, ISO New England) [62].
- An aggregator told a customer to inflate use before events (Enerwise) [62].
- A participant filed small offers nearly every day so the operator had to switch to a looser baseline (MISO) [32].
- Voltus paid $18M over registered capacity that would not have performed [31].

Batteries are where history-based baselines work worst. Until 2026, California's program set a battery's baseline to zero
or a fixed fraction of its size, and it now uses a 10-in-10 day baseline [46]. Pearl Street's 1p reference is the battery's own best schedule on the day's prices,
given the limits it registered, so there is no past behaviour to inflate. No platform found does this. It has a cost: the
reference is a model, so the owner must trust it, and Pearl Street needs the battery's power, energy and efficiency to be
reported honestly. That is why it has demonstrated-power checks and a delivery record.

**2. Coordination by a posted price over rounds, with published plans.** Programs call events, so everyone responds in
the same window. In Pearl Street's simulation, agents reacting alone to the same prices herded and caused an 8 to 9 PM
rebound. That is our finding, not a cited measurement of real programs. Pearl Street posts a price, agents publish their
plans, and the price moves until the plans settle.

Piclo's own numbers on NESO's Local Constraint Market show that slow procurement is a real problem. In 2025, 35.4 GWh of
flexibility was offered and only 2.52 GWh accepted. 68% of bids were rejected because the need had changed after
procurement, and 70% of those expired before it came back [4]. Piclo's answer is buying closer to the need. Pearl
Street's re-planning loop points the same way, but it has not been tested against needs that change after procurement.

**3. Built for outside software agents, with rules that don't trust them.** The AI startups (Synop, sight-E, Gnist,
Dagenta, GridAIX) put agents on the *seller's* side. Pearl Street is the *venue*: the place whose rules make it safe to
let anyone's agent trade.
- Limits, double-selling, reserves and settlement are enforced in code. An LLM only picks a strategy label.
- Outside agents connect through one hardened interface.
- Scripted attacks were tested: 40 judged cases, 35 pass, 5 where the attack never triggered, 0 failures; top attacker
  gain $0.00.

No competitor publishes adversarial test results. The closest things to an agent interface elsewhere are data feeds over
the same MCP agent protocol (LōD, Yes Energy [58, 59]) and ordinary REST APIs (Piclo, Axle, NODES). None is a venue
designed for autonomous bidders.

**4. A settlement designed never to push an honest participant below acting alone.** Competitors protect sellers in
other ways: no out-of-pocket cost (Voltus), rate locks (ConnectedSolutions), no penalties (ELRP). None promises a seller
that the settlement itself won't leave it worse off than acting alone. In M2a, at a $5/MWh margin, settlement-caused harm
was $0 in all 23 windows for our reference agents.

The claim is narrower than "no one ends worse off":
- The M2a gate was restated after the results were seen, and this is disclosed.
- The original per-window harm check passed 15 of 23 windows.
- An agent can still end below acting alone through the gap between the day-ahead prices it plans on and the real-time
  prices it is settled at, with no settlement harm at all.

### Not different, or weaker

- **Posting a price is not new.** PG&E (338 MW) and SCE run day-ahead hourly prices with automation providers. TeMix ran
  SCE's first pilot, and Ausgrid is testing dynamic network prices [48-51]. The evidence on response is mixed:
  - SCE's 40-customer first pilot found no consistent, large response, likely because price gaps were small [49, 50].
  - Building-control demonstrations in California cut HVAC load 54-77% in the peak window [15].
  - Ausgrid found response "in specific contexts" [51].

  What *is* new is the rounds, the published plans, and settlement against acting alone.
- **Paying on metered delivery is standard.** Everyone does it.
- **Proven capacity is a version of prequalification.** PJM tests capacity and charges for failures. Piclo, NODES and
  Equigy qualify assets before they trade. Pearl Street's twist is that the trusted amount grows with the delivery record,
  per asset and per accountable owner.
- **Local congestion is the competitors' home turf, and Pearl Street hasn't shown it.** Piclo, GOPACS, NODES, Localflex
  and enera mainly buy relief for overloaded local wires. Pearl Street's passing result is the *system* peak. Its zone
  product (M2c) did not pass: on the synthetic test grid the transformer stayed above 90% on 38 steps. On Engie's grid,
  the load needing relief was 0.83 to 6.2 times what local agents could provide (M0b).
- **It is a simulation.** Semi-synthetic data, 80 agents, no real money, no regulatory approval. Honest agents plan on
  perfect forecasts of their own load and solar; a forecast-error test is being built. LLM agents have not yet earned their
  keep: the free-hand LLM agent's latest run lost $32 against its code twin and left its battery idle.
- **Running an exchange is usually someone else's job.** GOPACS is owned by the grid operators and Equigy by the system
  operators. In the US, market rules belong to grid operators and state regulators, and FERC Order 2222 (which opens
  wholesale markets to aggregations of small sites) arrives late: PJM in 2028, MISO in 2029, SPP in 2030 [47]. A startup
  sells software to the operator; it does not become the market.

---

## 3. Value proposition and who pays

**In plain words:** Pearl Street is software a utility can use to buy peak relief from batteries and other flexible sites,
whoever's software runs them, including AI agents. It posts a price and lets each site's agent re-plan until the peak
flattens, so batteries don't all pile into the same hour and cause a rebound. It pays only for metered relief, measured
against what each battery would have done on its own. That leaves no baseline to inflate, and the settlement is designed
never to push an honest participant below acting alone (shown in simulation, within a small tolerance).

**Who would pay.**
1. **Utilities and co-ops that already run battery programs** (ConnectedSolutions-style, Tesla or Sunrun VPP deals, US
   emergency programs). They pay a software licence, because they carry the peak cost and the baseline-fraud risk. Sellers
   join free, as on Piclo.
2. **Large VPP operators** (installers, aggregators) as a secondary customer. They could use the coordination and
   settlement layer to split money fairly across mixed fleets they don't fully control.
3. **Asset owners like Engie** are design partners rather than payers. They gain a settlement that can't leave them below
   their own arbitrage.

---

## 4. A realistic go-to-market path

**First customer.** A US utility or electric co-op that already pays batteries on delivered performance and wants a lower
system or feeder peak. The candidates are New England's ConnectedSolutions utilities (which already pay up to $400/kW in
constrained locations [41]), a Texas co-op running a Tesla VPP (GVEC [39]), or a California utility in the dynamic-rate
pilots [48]. Avoid leading with a wholesale-market route, since FERC Order 2222 dates run to 2028-2030 [47]. Avoid Europe's
local markets until the zone product passes.

**Pilot shape: shadow settlement, one summer.**
- Take 20 to 100 batteries already in the program.
- Run Pearl Street's price rounds and 1p settlement in parallel on real 15-minute meter data. No money moves.
- Report three things against the program's actual rules: the peak relief each design would have bought, what each battery
  would have been paid, and who would have ended below acting alone.
- SCE's dynamic-rate pilot used the same "shadow bill" idea [50].
- Phase 2 is live money on a capped budget, with a guarantee to pay each seller the better of the old rule and the new one.

**What must be true.**
1. Real batteries, through their makers' clouds, can receive a price and re-plan within the round timing. That means
   about 15-minute control and day-ahead rounds.
2. The buyer gets interval meter data on time. In 2026 FERC upheld part of a complaint that third-party aggregators in PJM
   couldn't get this data [63].
3. The acting-alone schedule tracks what real owners would do under forecast error. The $5 margin covers this today; it
   needs a forecast-error test.
4. The regulator and utility accept a computed reference in place of a historical baseline.
5. The buyer values system-peak relief enough to pay for it, through capacity cost. The design currently uses MISO's
   capacity price as the value.

**Biggest risks.**
1. **Uncertain response to prices.** The evidence is mixed: SCE's small first pilot saw little response to hourly
   prices [49, 50], while building-control demonstrations responded strongly [15]. Pearl Street's loop needs agents that act on
   the price, and the shadow pilot should measure this first.
2. **Device gatekeepers.** Tesla, Sunrun, Kraken and Axle control the batteries and already sell into programs. They may
   not let a third-party venue set prices for their fleets. They are partners to win, not bypass.
3. **"Good enough" fixed programs.** $275/kW with a 5-year lock is simple and popular (95-99.8% participation [38]).
   Pearl Street must show that a lower peak, or less rebound, is worth the added complexity.
4. **Program money comes and goes.** California suspended DSGS Option 1 for 2026 [45].
5. **The congestion gap.** Without a working local product, the European marketplaces' main use case is out of reach.

---

## 5. What Pearl Street could borrow

1. **A published performance curve** (NESO's Demand Flexibility Service [26, 27]). It is a simple table: 50-120% delivery
   paid on what was delivered, 25-50% scaled down, under 25% unpaid, over 120% capped. Pearl Street charges and refunds at
   one price. A cap on over-delivery pay and a stated band would make its rules easier to explain, and harder to farm by
   over-delivering.
2. **Settlement timing with a dispute window.**
   - Piclo settles monthly, in the second week, with a formal dispute step [3]. Norflex settles 2 hours after delivery [13].
   - Pearl Street's proposed scheduled statements (daily after a lag, or monthly) fit this pattern.
   - Piclo's dispute step is a ready model for the open question of appeals after technical failures.
3. **Rate locks and floors** (ConnectedSolutions' 5-year lock [38]). Sellers invest in batteries over years. A posted floor
   or term commitment would make Pearl Street easier to sign up for.
4. **An availability payment alongside delivery pay** (NODES LongFlex, GOPACS capacity contracts, UK local grid
   companies). Pearl Street pays only on delivery. A small payment for standing reserve would fund the urgent mode and its
   firm-when-called claim.
5. **Test events to build proven capacity fast** (PJM tests, NESO's retained test-event concept [43, 26]). Scheduled
   tests would let a new asset prove its power without waiting months for real calls.
6. **Statistical market monitoring** (academic proposals for local markets [64, 65]). Flag sellers whose declared limits
   or plans move with expected congestion or price. This fits beside the delivery record.
7. **Primacy and stacking rules** (NESO's primacy rules, GOPACS's rule that the seller prevents double activation
   [25, 8]). Once sellers also sit in other programs, the double-selling guard needs to see their outside commitments.
8. **Opt-out without penalty for events, priced in** (ConnectedSolutions, ELRP [38, 44]). Pearl Street has no daily
   opt-out. A posted opt-out cost might widen enrolment.
9. **Public market data** (Piclo's data hub, GOPACS's public spend data, NODES's market data [5, 10, 12]). Publishing
   prices and volumes helps new sellers price their offers, and liquidity follows.
10. **Recruit through aggregator APIs, not homeowners** (Axle's one-call enrolment, Leap's 100+ partners [53, 35]).
    Connect Pearl Street's interface to these fleets rather than signing up assets one by one.
11. **Combine small offers** (GOPACS's cross-platform matching [9]). Smaller bids are pooled to meet one need, which
    matters for thin zones.

---

## Sources

Company figures are self-reported. Sources marked *(secondary)* are third-party summaries, not the company itself.

1. Piclo, "Piclo Scales Nationwide in Six Months" (Sep 17, 2025): https://www.piclo.com/press-releases/piclo-scales-nationwide-in-six-months-unlocks-1gw-of-der-flexible-capacity-to-strengthen-u-s-grid
2. Piclo, About: https://www.piclo.energy/about
3. Piclo support, Settlement: https://support.piclo.com/article/253-settlement
4. Piclo, "The flexibility is there. The Local Constraint Market shows what needs to come next" (Oct 15, 2026): https://www.piclo.com/blog/lcm-what-needs-to-come-next
5. Piclo, Plans: https://www.piclo.com/plans ; Terms of service: https://picloflex.com/legal/serviceterms
6. List Solar, Piclo Flex review *(secondary)*: https://list.solar/apps/tools/piclo-flex ; Northern Powergrid tender specification on Piclo (ceiling prices): https://piclo-so-docs.s3.eu-west-2.amazonaws.com/Northern%20Powergrid%20/2026.11/Document%202%20-%20Scope%20and%20Specification.pdf
7. GOPACS, How does GOPACS work: https://www.gopacs.eu/en/how-does-gopacs-work ; About: https://en.gopacs.eu/about-gopacs
8. EU Joint Research Centre, Local Electricity Flexibility Markets in Europe (2022): https://publications.jrc.ec.europa.eu/repository/bitstream/JRC130070/JRC130070_01.pdf
9. GOPACS, Frequently asked questions: https://www.gopacs.eu/en/frequently-asked-questions ; Dutch FAQ (cross-platform matching): https://www.gopacs.eu/veelgestelde-vragen
10. GOPACS, Products: https://www.gopacs.eu/en/products ; Redispatch: https://www.gopacs.eu/en/products/redispatch ; Data: https://www.gopacs.eu/en/data
11. "Strategic behavior in market-based redispatch: International experience," The Electricity Journal (2022): https://sciencedirect.com/science/article/pii/S1040619022000215
12. NODES, Platform: https://nodesmarket.com/nodes-platform ; Automated flexibility trading: https://nodesmarket.com/use-cases/automated-flexibility-trading
13. Nordic Energy Research, Demand side flexibility in the Nordics, case studies (Norflex, Sthlmflex): https://pub.norden.org/nordicenergyresearch2025-03/in-depth-case-studies-of-flexibility-initiatives.html
14. Euroflex, "Stor økning i fleksibilitetsmarkedet" (2026; also the source for NODES's product list, including MaxUsage): https://www.euroflex.no/aktuelt/stor-okning-i-fleksibilitetsmarkedet
15. ACEEE, "From Dynamic Prices to Dispatchable Flexibility" (2026; CalFlexHub and PG&E building-control results): https://www.aceee.org/wp-content/uploads/2026/08/from-dynamic-prices-to-dispatchable-flexibility-demonstrated.pdf
16. EPEX SPOT, Localflex (UK site): https://www.localflex.co.uk/
17. EPEX SPOT, "Localflex achieves new scale milestone with over 300,000 assets" (Jun 11, 2026): https://www.epexspot.com/en/news/epex-spots-localflexc-solution-achieves-new-scale-milestone-over-300000-assets-uk-market
18. UK Power Networks, Participation Guidance v1.2: https://d1lf1oz5vvdb9r.cloudfront.net/app/uploads/2024/10/Participation-Guidance-V1.2.pdf ; Flexibility page: https://dso.ukpowernetworks.co.uk/flexibility
19. enera project magazine, final report: https://projekt-enera.de/wp-content/uploads/enera-project-magazine.pdf
20. Equigy, The Platform: https://equigy.com/the-platform/
21. NESO, Demand Flexibility Service page: https://www.neso.energy/industry-information/balancing-services/demand-flexibility-service-dfs
22. NESO, DFS winter 2024/25 report: https://www.neso.energy/document/363911/download
23. NESO, "Nearly 2 million households and businesses registered" (Jul 2025): https://www.neso.energy/news/nearly-2-million-households-and-businesses-registered-demand-flexibility-service-dfs-last-winter
24. NESO, "NESO announces shakeup to new look DFS" (Mar 25, 2026): https://www.neso.energy/neso-announces-shakeup-new-look-demand-flexibility-service
25. NESO, DFS Procurement Rules v4 (baselines): https://www.neso.energy/sites/neso.energy/files/documents/Demand%20Flexibility%20Service%20-%20Procurement%20Rules%20V4%28101221916.1%29.pdf
26. NESO, DFS Participation Guidance v19 (Dec 1, 2026): https://www.neso.energy/document/346011/download
27. NESO, DFS Service Terms (performance factor): https://www.neso.energy/document/379396/download ; "DFS expands" (Aug 2026): https://www.neso.energy/news/demand-flexibility-service-expands-open-new-opportunities-consumer-flexibility
28. Voltus, About: https://www.voltus.co/about
29. Voltus, What is demand response (business model, no out-of-pocket cost): https://www.voltus.co/demand-response
30. Voltus, "Voltus to Deliver $240 Million to Customers in Record 2025" (Dec 16, 2025): https://www.voltus.co/press/record-2025-customer-awards ; Blizzard Power, Voltus profile *(secondary)*: https://www.blizzardpower.com/company-profiles/voltus
31. FERC, Order Approving Stipulation and Consent Agreement, Voltus, Inc. and Gregg Dixon, 190 FERC ¶ 61,008 (Jan 6, 2025), as filed: https://efis.psc.mo.gov/Document/Display/818992
32. FERC, 192 FERC ¶ 61,060 (MISO demand-response tariff revisions, Jul 2025): https://cdn.misoenergy.org/2025-07-18_192%20FERC%20%C2%B6%2061,060_Docket%20No.%20ER25-1729-000709307.pdf
33. CPower, NRG + CPower FAQ: https://cpowerenergy.com/nrg-and-cpower-faq/
34. VPPdirectory, CPower profile *(secondary)*: https://vppdirectory.com/directory/cpower-energy-management
35. Leap, "Leap and Enel Partner to Accelerate Nationwide Growth of VPPs" (Dec 16, 2025): https://www.leap.energy/news/leap-and-enel-partner-to-accelerate-nationwide-growth-of-virtual-power-plants
36. Renew Home, merger press release (May 9, 2024): https://www.renewhome.com/press/press-release/googles-nest-renew-and-ohmconnect-combine-to-form-renew-home-the-nations-largest-residential-virtual-power-plant
37. Leap and OhmConnect, CPUC filing: https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M568/K348/568348212.PDF
38. Tesla, "ConnectedSolutions VPP Pay-for-Performance Model" (Aug 2025): https://www.tesla.com/learn/pay-for-performance-vpp-connectedsolutions
39. Tesla, Virtual Power Plant with GVEC: https://www.tesla.com/support/energy/virtual-power-plant/gvec
40. Massachusetts, Peak Energy Demand Reduction working group slides (Oct 21, 2026): https://www.mass.gov/doc/10-21-2026-peak-energy-demand-reduction-working-group-deep-dive-presentation-slides-on-utility-demand-management/download
41. Mass. EEAC, ConnectedSolutions update (Jul 2026): https://ma-eeac.org/wp-content/uploads/Connected-Solutions-Update-For-Posting-v25523139.pdf
42. Sunrun, "CalReady quadruples" (May 1, 2025): https://investors.sunrun.com/news-events/press-releases/detail/340/sunruns-distributed-power-plant-quadruples-in-size-to ; Sunrun grid services: https://www.sunrun.com/grid-services
43. PJM, Load Management Report 2025/2026: https://www.pjm.com/-/media/DotCom/markets-ops/dsr/2025-2026-dsr-activity-report.pdf
44. CPUC, Emergency Load Reduction Program: https://www.cpuc.ca.gov/industries-and-topics/electrical-energy/electric-costs/copy-of-demand-response-dr/emergency-load-reduction-program
45. California Energy Commission, DSGS guidelines item (Apr 2026, 2026 budget and suspensions): https://www.energy.ca.gov/filebrowser/download/9603?fid=9603 ; DSGS status report: https://efiling.energy.ca.gov/GetDocument.aspx?DocumentContentId=109808&tn=272132
46. California Energy Commission, DSGS Guidelines, Fifth Edition (battery baselines): https://efiling.energy.ca.gov/GetDocument.aspx?tn=269650
47. FERC Order 2222 tracker report (Jul 2026): https://cuswebsite.blob.core.windows.net/2222tracker/Tracker-Report-July-2026.pdf ; ERCOT ADER pilot update (Sep 30, 2026): https://www.ercot.com/files/docs/2026/09/30/ERCOT-ADER-Update-Senate-Business-and-Commerce-September-30-2026.pdf
48. PG&E, 2026 Load Management Standards compliance report (Hourly Flex Pricing enrolment): https://efiling.energy.ca.gov/GetDocument.aspx?DocumentContentId=107262&tn=270090 ; ACEEE, "Scaling Dynamic Pricing" (2026): https://www.aceee.org/wp-content/uploads/2026/08/scaling-dynamic-pricing-what-can-we-squeeze.pdf
49. Cal Advocates, Final Evaluation of SCE's Dynamic Rate Pilot: https://docs.cpuc.ca.gov/PublishedDocs/SupDoc/A2406014;A2412008/8881/596142963.pdf
50. SCE, Dynamic Pricing Pilots (ETCC, Sep 2025): https://www.etcc-ca.com/sites/default/files/2025-09/Molnar%20-%20SCE%20Dynamic%20Pricing%20Pilots.pdf
51. Ausgrid, Project Edith Stage 3 Insights Report: https://ausgrid.com.au/-/media/Documents/1-PDF/Project-Edith-Insights-Report-Dec-2025.pdf?rev=3bb7d571018547d79afd48f1c4375658 ; AEMO, Project EDGE final report: https://arena.gov.au/assets/2023/10/AEMO-Project-EDGE-Final-Report.pdf
52. Kraken, "Building the largest EV smart-charging VPP" (Mar 2025): https://engineering.kraken.tech/news/2025/03/27/building-the-largest-ev-vpp-in-the-world.html
53. Axle Energy: https://www.axle.energy/ ; Accel, investment note (Jul 2026): https://www.accel.com/news/our-investment-in-axle-energy-turning-everyday-energy-devices-into-grid-scale-flexibility
54. Synop, Agentic energy markets: http://www.synop.ai/energy-markets
55. sight-E: https://sight-e.app/
56. Gnist Markets AI: https://gnistenergi.com/gnist-markets
57. Dagenta, About: https://dagenta.com/about.html
58. LōD, MCP server for agents: https://lod.io/for-agents
59. Yes Energy, AI for power markets (MCP connection): https://www.yesenergy.com/solutions/yes-energy-ai
60. GridAIX: https://gridaix.com.au/
61. Others seen: Grid Singularity Asset API: https://gridsingularity.github.io/gsy-e/APIs-introduction ; Powerledger: https://powerledger.io/platform-features/xgrid ; NIST Transactive Energy Market federate: https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=962799 ; Chain4Energy multi-agent system: https://c4e.io/multi-agent-system
62. FERC staff white paper on anti-market manipulation enforcement (Rumford/DALRP, Enerwise): https://www.ferc.gov/sites/default/files/2020-05/marketmanipulationwhitepaper.pdf
63. FERC, 196 FERC ¶ 61,074 (PJM meter-data complaint, Jul 2026): https://www.pjm.com/-/media/DotCom/documents/ferc/orders/2026/20260729-el26-4-000.pdf
64. "Prevention of strategic behaviour in local flexibility markets using market monitoring," Energy Policy (2023): https://www.sciencedirect.com/science/article/abs/pii/S0301421523000125
65. Peter Cramton, "Local Flexibility Market" (2019): https://cramton.umd.edu/papers2015-2019/cramton-local-flexibility-market.pdf
