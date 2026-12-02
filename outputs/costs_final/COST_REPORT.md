# PICK: When does neighborhood pickup pay off?

**Historical 17-site cost benchmark** | University City, Philadelphia | Prepared 30 November 2026

The current 18-site direct-matrix report is in outputs/costs_recomputed. This companion preserves the published 17-site snapshot for comparison and detailed method explanation.

**Main finding.** Better siting reduces the average walk among covered residents, but access alone does not establish cost savings. Pickup can reduce a provider's modeled expense while imposing a larger time burden on residents. Linking collection to an existing errand and collecting multiple parcels are decisive assumptions.

| Published spatial result | Observed Vinted | Modeled shops |
| --- | --- | --- |
| Active / selected sites | 17 | 17 |
| Population within 800 m | 82.6% | 99.7% |
| Mean round-trip walk, covered residents | 13.9 min | 9.3 min |

### Computed scenario results per 100 parcels

| 2023 benchmark dollars | Observed 17 | Modeled 17 |
| --- | --- | --- |
| All-doorstep reference | $94.90 | $94.90 |
| Provider expense: dedicated pickup | $77.42 | $73.79 |
| Resources: dedicated, one parcel/trip | $413.77 | $354.75 |
| Resources: 25% extra walk, two parcels/trip | $118.24 | $107.44 |

Provider expense counts the illustrative shop payment. Modeled resources replace that transfer with shop labor and add resident time; the two accounts must not be added together. All figures retain doorstep service for people outside the coverage area.

**What this delivers:** transparent accounts, three collection patterns, opening-window comparisons, behavioral and supply-side sensitivity, break-even thresholds, a reproducible calculation, and an editable interactive calculator.

**Evidence boundary:** spatial inputs are recovered from the repository's published results. All pickup fees, handling times, collection behavior and adoption values are explicitly illustrative. This is a partial last-mile comparison, not a forecast of actual Vinted spending or full social benefits.


---

## 1 | Data and assumptions

The cost module uses the existing residential-property population model, called **parcel** in PICK. That word describes residential property points, not observed package orders. Demand is allocated in proportion to population. The reporting unit is 100 hypothetical small-parcel deliveries.

| Parameter | Reference | Basis / treatment |
| --- | --- | --- |
| Carrier direct wage | $28.47/hour | Verified BLS May 2023 metro mean [1,2] |
| Resident time value | $16.32/hour | Assumed half of $32.64 BLS mean; sensitivity $8.16-$32.64 [1,3] |
| Doorstep service | 2 min/parcel | Illustrative; test 1, 2, 3 and 5 minutes |
| Pickup carrier service | 5 min/stop; 10 parcels | Illustrative allocation = 0.5 min/parcel |
| Shop work | 0.75 min/parcel at $20/hour | Illustrative resource cost = $0.25/parcel |
| Shop payment | $0.50/pickup parcel | Illustrative equivalent; actual per-scan fee unverified [4] |
| Resident collection | 2 min/trip | Waiting plus collection; excludes walking |
| Walking | 1.2 m/s; 800 m cutoff | Inherited repository settings; round trip [9] |
| Extra walking share | 100%, or 25% | Dedicated trip or illustrative linked errand |
| Resident batch | 1 or 2 parcels/trip | Illustrative; distinct from carrier batch size |
| Adoption | 100% of covered demand | Illustrative ceiling; also test 25%-100% |
| Fixed overhead | Excluded in reference | Separate $30/network/day illustration |
| Daily volume | 1,000 parcels/day | Used only when fixed costs are included; not a forecast |

All monetary assumptions are expressed on a common **2023 benchmark-dollar basis**. No inflation adjustment to 2026 prices is claimed. Wages exclude employer benefits; vehicle, driving, storage, equipment and failed-delivery costs are not fully modeled.

The historical DOT guidance does not prescribe 50% of a regional mean wage for walking. Its income basis and walking/access treatment differ. The retained $16.32 is a project choice, and the time-value range is scenario sensitivity, not a confidence interval. [3]


---

## 2 | A transparent cost calculation

For network coverage **c** and adoption among eligible demand **a**, pickup share is **p = c x a**. The rest retain doorstep delivery. Adoption and collection behavior are assumed uniform within the covered population; the summaries cannot estimate distance-dependent adoption.

```text
D = carrier wage x doorstep minutes / 60
K = carrier wage x (pickup stop minutes / carrier batch) / 60
H = shop wage x shop minutes per parcel / 60
R = time value x (walk fraction x round-trip minutes + collection minutes)
    / (60 x resident parcels per trip)
```

```text
Provider expense = N[(1-p)D + p(K + shop fee)] + NF/Q
Resident time value = NpR
Modeled resource cost = N[(1-p)D + p(K + H + R)] + NF/Q
```

N is the reporting parcel count, F is an assumed daily fixed resource/operating cost for the whole network, and Q is **all study-area parcel demand per day before coverage/adoption**. NF/Q allocates overhead; N=100 is not itself a daily-volume assumption. An open network incurs overhead even when adoption is zero.

### Worked example: observed Vinted, dedicated collection

| Calculation | Per 100 parcels |
| --- | --- |
| Pickup / fallback parcels | 82.57 / 17.43 |
| Fallback doorstep + pickup carrier wages | $16.54 + $19.59 = $36.13 |
| Shop payment (provider account) | $41.28 |
| Shop labor (resource account) | $20.64 |
| Resident time, walking plus collection | 21.87 hours = $357.00 |
| Provider / resource totals | $77.42 / $413.77 |

A payment to a shop is a transfer between the provider and shop. Counting the entire payment and the same shop labor again would double count in a combined resource account. Shop labor and resident collection time can both count: they belong to different people.

Doorstep recipient time is set to zero in this partial comparison; it is not a measured absence of inconvenience or waiting.


---

## 3 | Who bears the cost?

![01_cost_accounts](figures/01_cost_accounts.png)

Figure 1. Dedicated round trips, one parcel per trip; full adoption among covered demand. The 68-shop case is a potential-access reference, not a same-size comparison.

At the two-minute doorstep reference, the provider account falls from $94.90 to $77.42 for observed Vinted and $73.79 for modeled shops. These apparent savings depend on a $0.50 shop fee, a 10-parcel carrier batch and no fixed overhead.

Including resident time and shop labor gives $413.77 and $354.75. Thus the provider saving does **not** establish a resource saving in this scenario. Resident time is an opportunity cost, not a cash invoice to the provider.

| Dedicated-trip scenario | Provider | Resident hours | Resources |
| --- | --- | --- | --- |
| Observed Vinted (17) | $77.42 | 21.87 | $413.77 |
| Modeled shops (17) | $73.79 | 18.74 | $354.75 |
| All candidates (68) | $73.73 | 16.54 | $318.61 |

The primary spatial comparison holds site count at 17. The modeled shops are k-means centers snapped to candidate shops; this is a geographic benchmark, **not a cost-optimal network**. Other siting models exist in the repository, but their population-weighted mean walking times cannot be recovered from the currently available cost outputs.

Carrier batch size is held at ten parcels per stop for every network and uptake level. The 68-site scenario is therefore a spatial reference under equal operating assumptions, not proof that a larger deployable network costs less.

Lower total walking cost alone can also reflect fewer people gaining access. Read cost together with coverage and walking time conditional on being covered. An unweighted median distance cannot replace the expected distance needed for costing.


---

## 4 | Linking errands and collecting together

![03_collection_behavior](figures/03_collection_behavior.png)

Figure 2. Extra walking is the additional time attributable to collection. A 25% share is an assumption, not a measured share of residents linking trips. Collection time remains even when extra walking is zero.

| Resource cost / 100 parcels | Observed 17 | Modeled 17 | Potential 68 |
| --- | --- | --- | --- |
| Dedicated trip / 1 parcel | $413.77 | $354.75 | $318.61 |
| 25% extra walking / 1 parcel | $179.71 | $166.01 | $156.99 |
| 25% extra walking / 2 parcels | $118.24 | $107.44 | $102.87 |

At the two-minute doorstep assumption, even the linked, two-parcel scenario remains above the all-doorstep resource reference. That is a conditional finding, not evidence that pickup cannot work.

If avoided doorstep service is instead **three minutes per parcel**, the doorstep reference is $142.35. For **25% extra walking and two parcels per trip**, resource costs become $126.52 and $107.57. The comparison reverses under that specific behavior scenario; it does not reverse for all trip patterns.

Carrier consolidation and resident batching are different mechanisms. Ten parcels delivered to one shop does not mean a resident collects ten parcels. The model keeps the two batch sizes separate.


---

## 5 | Break-even, not a single guessed answer

![02_break_even_frontier](figures/02_break_even_frontier.png)

Figure 3. Positive values indicate lower modeled resource cost than doorstep. Two parcels per resident trip; all remaining reference assumptions held fixed. White dots mark two doorstep minutes and 25% extra walking.

| Required avoided doorstep minutes / parcel | Observed 17 | Modeled 17 |
| --- | --- | --- |
| Dedicated trip / 1 parcel | 10.14 | 7.49 |
| 25% extra walking / 1 parcel | 4.16 | 3.50 |
| 25% extra walking / 2 parcels | 2.60 | 2.26 |

These thresholds answer an actionable question: how much doorstep service must actually be avoidable before pickup saves modeled resources? Above the threshold it saves resources; below it, it does not. Fixed overhead is excluded in this table.

At two doorstep minutes and two parcels per collection trip, extra walking must be no more than **10.0%** of the dedicated walk for observed Vinted, or **15.0%** for the modeled shops. Both correspond to about 1.40 extra walking minutes per collection trip; the shorter modeled walk makes that a larger percentage.

With one parcel per trip, the reference pickup-carrier work, shop labor and two minutes of collection already exceed the two-minute doorstep cost before walking. The negative walking threshold therefore means **no feasible nonnegative extra walk** under those inputs; it is not a negative walking-time prediction.


---

## 6 | Provider fees and operating scale

![05_provider_viability](figures/05_provider_viability.png)

Figure 4. Provider sensitivity, with pickup costs allocated consistently. Left: assumed $30 per entire network per day and full adoption. Right: no fixed overhead. The equal daily overhead is illustrative, not a cost estimate for networks of different sizes.

Before fixed overhead, the maximum equivalent shop fee compatible with provider break-even is **$0.71175 per pickup parcel**: ($28.47/60) x (2 - 5/10). This is an affordability ceiling within the model, **not a Vinted fee quote**. The official page describes fees per scan; a completed-parcel equivalent requires contractual information. [4]

| $30/network/day illustration | Break-even total daily volume | Adoption threshold at Q=1,000 |
| --- | --- | --- |
| Observed Vinted (17) | 172 parcels/day | 17.2% |
| Modeled shops (17) | 142 parcels/day | 14.2% |

Daily volume here includes all modeled study-area parcels before coverage and adoption; it is not pickup parcels alone. The volume threshold holds adoption at 100%. The adoption threshold instead holds total daily volume at 1,000. These are distinct experiments.

Without fixed costs, adoption simply scales the modeled gain or loss; there is no interior adoption break-even. With fixed costs, positive variable savings must cover the daily overhead. A nonpositive per-parcel gain gives no feasible scale threshold.

These are expense proxies, not profit or fleet-sizing results. Released service time does not automatically reduce paid shifts, vehicle miles or staffing. No emissions reduction is calculated.


---

## 7 | Hours, coverage and time valuation

![04_coverage_and_hours](figures/04_coverage_and_hours.png)

Figure 5. Left: observed Vinted availability. Right: 25% extra walking and two parcels per resident trip. Unknown schedules retain the original repository's unknown-hours-open assumption.

![06_value_of_time](figures/06_value_of_time.png)

Figure 6. Resident time values are alternative project assumptions, not DOT-calibrated rates or statistical confidence limits. Other reference parameters remain fixed.

Observed coverage drops from 82.6% in the any-time snapshot to 70.0% at Wednesday noon; it is 79.9% Wednesday evening and 82.0% Saturday noon. The model restores doorstep delivery for uncovered demand. A smaller cost total caused by fewer pickup participants should not be interpreted as a better access network.

The time-value sensitivity can change the resource comparison. Report physical resident hours alongside dollars so the result remains interpretable even when the preferred time valuation differs.


---

## 8 | What can be concluded and handed off

### Defensible final-project claims

1. The repository's modeled 17-shop configuration has broader 800 m coverage and a shorter conditional mean walk than the observed 17-point network. This is an accessibility finding from published results, not a new routing run.

2. Provider expense and combined resources can move in different directions. Pickup-carrier service, shop work and resident collection time materially change the earlier walking-plus-fallback calculation.

3. The cost conclusion is conditional on avoidable doorstep service, additional walking, collection batching, shop handling and compensation. The break-even values identify which field observations would most improve the decision.

### Highest-value next inputs

| Input to collect | What it would replace |
| --- | --- |
| Carrier stop duration and parcel counts, both delivery modes | Unverified two-minute doorstep allocation and five-minute/ten-parcel pickup allocation |
| Shop receiving + retrieval work; fee contract | Assumed 0.75-minute work and $0.50 payment; convert per-scan fees correctly |
| Resident extra detour, collection time and parcels/trip | Assumed 25% extra walking, two-minute collection and batching |
| Actual parcel throughput and participation | Population-proportional demand, adoption and overhead allocation |

### What the available files do not identify

The raw distance matrix and demand points are not in this repository snapshot. This version can rescale published walking moments and evaluate scalar assumptions, but cannot calculate exact costs for new sites, new thresholds, a different population model, or distance-dependent adoption. USPS-involving rows are preserved only as flagged references because the postal baseline includes unverified and mixed locations.

A 400 m appendix in network_inputs.csv gives **analytical bounds**, not new means: the covered 400-800 m population must have distances in that interval. For observed Vinted the resulting inner mean spans 0-400 m, so it is too weak to supply a point estimate. No headline 400 m cost is invented.

For downstream evaluation, use scenario_results.csv and its scenario ID, carry the same coverage/adoption definition, and keep provider expense separate from resource cost. Cost work and evaluation can proceed in parallel with provisional inputs; final comparative claims should use the agreed parameter set.


---

## 9 | Sources and reproducibility

External sources checked 29 November 2026. See docs/COST_EVIDENCE.md for source interpretation and configs/cost_scenarios.json for every numeric parameter's status.

**[1] [BLS, May 2023 Philadelphia metro OEWS](https://www.bls.gov/oes/2023/may/oes_37980.htm).** Verifies carrier mean $28.47/h and all-occupation mean $32.64/h. These are historical regional wage benchmarks, not a 2026 quote.

**[2] [BLS glossary: wages](https://www.bls.gov/bls/glossary.htm).** OEWS straight-time gross wages exclude supplementary employer benefits and certain other compensation. Wage cost is not fully loaded labor cost.

**[3] [U.S. DOT, 2016 travel-time guidance](https://www.transportation.gov/sites/dot.gov/files/docs/2016%20Revised%20Value%20of%20Travel%20Time%20Guidance.pdf).** Tables 1-3 distinguish general local personal travel from walking/access/waiting. PICK&#x27;s half-regional-wage assumption does not implement this guidance.

**[4] [Vinted Go, U.S. shop partner information](https://vintedgo.com/en/become-a-partner?country=us&region=usa).** Confirms scan-based shop compensation and scanning, storage and collection duties. No dollar commission or full handling-cycle time was verified on this page.

**[5] [Ranjbari et al. (2023), Seattle field study](https://www.urbanfreightlab.com/wp-content/uploads/2023/05/Do-Lockers-Reduce-Delivery-Dwell-Time-Evidence-from-Field_UrbanFreightLab.pdf).** Two residential buildings; 116 delivery observations. Stop/building dwell and in-building time support the consolidation mechanism, not a Philadelphia minutes-per-parcel value.

**[6] [Calderon et al. (2026), urban delivery service time](https://doi.org/10.1016/j.tra.2026.104974).** The original PICK reference. No numerical mean was verified from full methods/results, so it does not establish the assumed 1/2/3/5-minute inputs.

**[7] [MIT-CAVE, original routing-data dictionary](https://github.com/MIT-CAVE/rc-cli/blob/main/templates/data_structures.md).** planned_service_time_seconds is expected package-level serving duration, not a directly observed stopwatch measure; packages and stops are distinct units.

**[8] [Amazon Science, routing challenge dataset](https://www.amazon.science/publications/2021-amazon-last-mile-routing-research-challenge-data-set).** The 2021 challenge uses 9,184 routes from 2018 in five U.S. metros; Philadelphia is not one of them.

**[9] [PICK repository snapshot](https://github.com/rowen37/PICK/tree/1662703caaed1dfdb66b0b0502790770ab524c74).** Published spatial/cost outputs, parcel population model, 800 m routing cutoff. File-level hashes and all joins are recorded in input_provenance.json.

### Reproducible handoff

```text
python scripts/cost_final_inputs.py
python scripts/run_costs_final.py
python scripts/build_cost_report.py
python scripts/build_cost_explorer.py
PYTHONPATH=src python -m unittest discover -s tests -p test_costs_final.py
```

The accounting, input reconstruction and CSV tables use Python's standard library. Charts need numpy/matplotlib; the report needs reportlab. requirements-costs.txt lists the lightweight artifact dependencies. Use --tables-only to run_costs_final.py for a calculation without plotting dependencies.

The PDF narrative is reviewed for the reference assumptions and stops with an explicit error if those inputs change. The CSV analysis and calculator support new scenarios; the written interpretation must be reviewed before issuing a revised report.

Snapshot: 1662703caaed1dfdb66b0b0502790770ab524c74. The input bridge records source SHA-256 hashes, unique joins and the cent-rounding uncertainty in historical walking costs. The recovered walk moments reproduce the legacy values; original source outputs remain unchanged. Legacy costs are retained for reconciliation, not labeled complete system cost.
