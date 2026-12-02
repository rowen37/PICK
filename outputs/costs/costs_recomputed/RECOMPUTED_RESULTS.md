# PICK: Independently recomputed cost analysis

**Current-data report | 30 November 2026 | University City, Philadelphia**

The public-data pipeline has now been rerun from Census, OSM, Philadelphia property records and the live Vinted locator. Costs below use **point-level population weights and walking distances directly**, rather than recovering walking means from rounded historical costs.

| Rebuilt input | Result |
| --- | --- |
| Census study blocks / population | 399 blocks / 53,323 residents |
| Residential property points / demand points | 6,451 / 6,966 across two separate population models |
| Walking graph | 12,086 nodes; 698.79 km retained streets |
| Distance matrix | 522 site rows x 6,966 demand columns; 800 m cutoff |
| Route check | 110 reachable samples match reference within 1 cm; 20 cutoff checks agree |
| Live pickup network | 18 active Vinted points; historical snapshot had 17 |

One previously inactive Vinted point is now active. The historical 17-point analysis remains available in outputs/costs_final; this refreshed result is stored separately. The Census population, residential allocation and retained street-network totals reproduce the repository foundation.

### Main cost result: provider savings are not resource savings

| Per 100 hypothetical parcels | Observed 18 | Distance-selected 18 |
| --- | --- | --- |
| All-doorstep reference | $94.90 | $94.90 |
| Provider expense | $76.30 | $73.81 |
| Resources: dedicated collection | $432.65 | $335.58 |
| Resources: 25% extra walk, 2 parcels/trip | $119.55 | $105.07 |

All money uses a 2023 wage-benchmark basis. Coverage is modeled access, and 100% adoption among covered demand is an illustrative scenario. Handling times, shop payment and collection behavior remain assumptions; rerunning spatial data does not turn them into observed operating costs.


---

## 1 | Compare actual site counts and walking access

![01_recomputed_access](figures/01_recomputed_access.png)

Figure 1. Direct population-weighted calculations, residential-property population model, any-time site set. The one-way cutoff determines eligibility; the chart reports round-trip walking among eligible residents.

| Network | Actual sites | 400 m coverage | 800 m coverage | 800 m mean trip |
| --- | --- | --- | --- | --- |
| Observed Vinted | 18 | 26.9% | 87.8% | 13.84 min |
| Walking-distance shops | 18 | 75.3% | 99.6% | 8.58 min |
| Snapped k-means | 16 | 68.4% | 99.7% | 9.17 min |
| All candidate shops | 68 | 78.9% | 100.0% | 7.93 min |

The primary comparison now holds the number of actual shops at **18**: observed Vinted versus a walking-distance p-median heuristic. The heuristic chooses candidate shops using population-weighted distances; it uses a 1,600 m penalty for pairs outside the stored 800 m routing cutoff. It is **not a globally optimal or cost-optimal network**.

The refreshed k-means run requests 18 centers but snaps them to only **16 distinct shops**. Reporting those as 18 shops would be misleading. It is retained as a reference, alongside all 68 candidate shops, while the equal-count comparison uses the p-median heuristic.

Site subsets are selected once for each population model, then filtered for opening hours. They are not relocated for each time window. Shops are hypothetical pickup partners; participation, access, entrances and operating capacity would still require verification.


---

## 2 | Collection behavior and cost break-even

![02_recomputed_behavior](figures/02_recomputed_behavior.png)

Figure 2. Additional walking attributable to pickup, with two minutes of collection time per trip. Carrier batches remain ten parcels per shop stop. Neither parameter is an observed local behavior estimate.

| Resource cost / 100 parcels | Observed 18 | Distance-selected 18 |
| --- | --- | --- |
| Dedicated pickup trip | $432.65 | $335.58 |
| Pickup linked to another errand | $184.75 | $161.21 |
| Linked errand with two parcels per trip | $119.55 | $105.07 |

Under 25% extra walking and two parcels per collection trip, resource break-even requires avoided doorstep service of **2.59 minutes per parcel** for observed Vinted and **2.22** for the distance-selected network. These thresholds hold all other assumptions fixed.

At a three-minute doorstep scenario, the all-doorstep reference rises to $142.35; resource costs for the same linked-and-batched pattern are $125.33 and $105.26. This illustrates why a defensible conclusion is conditional on actual avoidable service time.

Provider break-even allows an illustrative equivalent shop fee up to $0.71175 per pickup parcel before fixed costs, under the two-minute doorstep and five-minute/ten-parcel pickup assumptions. This is a modeled ceiling, not a Vinted commission quote. Fixed-cost and supply-side sensitivity are supplied in the companion calculation package.


---

## 3 | Exact cutoffs, opening hours and population models

| Network / cutoff | Pickup share | Mean trip | Resources: linked + 2 parcels |
| --- | --- | --- | --- |
| Observed Vinted / 400 m | 26.9% | 7.52 min | $96.67 |
| Observed Vinted / 800 m | 87.8% | 13.84 min | $119.55 |
| Walking-distance shops / 400 m | 75.3% | 6.67 min | $97.69 |
| Walking-distance shops / 800 m | 99.6% | 8.58 min | $105.07 |

A 400 m cutoff now has an exact modeled mean from the rebuilt matrix. It may lower pickup cost by serving fewer people; the rest receive doorstep delivery. Compare coverage alongside cost, rather than choosing a cutoff solely because its total is smaller.

### Availability at 800 m: unknown schedules matter

| Window | Observed Vinted | Selected: unknown open | Selected: confirmed only |
| --- | --- | --- | --- |
| Wednesday noon | 77.2% (16 sites) | 99.6% (18 sites) | 85.6% (6 sites) |
| Wednesday 6 pm | 79.9% (15 sites) | 99.6% (18 sites) | 85.6% (6 sites) |
| Saturday noon | 87.2% (17 sites) | 99.6% (18 sites) | 85.6% (6 sites) |

Confirmed-only is a stricter information scenario, not a finding that every shop with missing hours is closed. The unknown-open scenario may overstate usable availability. Neither implies that a shop's full business hours are guaranteed pickup-service hours.

### Population allocation check

| 800 m, any time | Block-point coverage | Residential-property coverage |
| --- | --- | --- |
| Observed Vinted | 84.0% | 87.8% |
| Walking-distance shops | 99.5% | 99.6% |

Both population models sum to 53,323 residents and are evaluated separately. They are alternative placements of the same residents and must never be added together. For the selected-shop network, each model also has its own selected subset, so its cross-model difference combines population placement and selection changes.


---

## 4 | Evidence, accounting and reproducible handoff

| Input | Reference assumption / source |
| --- | --- |
| Carrier wage / resident time value | $28.47/h verified BLS wage; $16.32/h is an assumed half-regional-wage value |
| Doorstep / pickup service | 2 min/parcel; 5 min/shop stop divided across 10 parcels (illustrative) |
| Shop work / payment | 0.75 min/parcel at $20/h; $0.50 equivalent payment/parcel (illustrative) |
| Resident collection / walking | 2 min/trip plus extra walking; 1.2 m/s; 1 or 2 parcels/trip |
| Demand / adoption / fixed cost | Population-proportional parcel allocation; full eligible uptake; fixed overhead excluded |

**Provider expense** = fallback doorstep wages + pickup delivery wages + shop payment. **Modeled resources** = fallback wages + pickup delivery wages + shop labor + resident time. Shop payment is a transfer and is excluded from the resource account. No benefits, vehicle routing, full storage cost, emissions, failed-delivery effects or wage-bill realization are estimated.

Doorstep recipient time is set to zero as a modeling boundary. Carrier parcels per shop stop remain fixed across networks and uptake levels; actual batch sizes and visit frequency would need operational data.

The accessible material from the delivery paper did not verify the assumed service minutes; stop times and package times must not be substituted. DOT's walking-time guidance differs from half a regional mean wage, so the time-value parameter remains a project sensitivity choice. The official Vinted partner page confirms payment per scan but provides no verified dollar rate or per-completed-parcel conversion.

### Primary evidence and computation

<a href='https://www.bls.gov/oes/2023/may/oes_37980.htm' color='#087f8c'>BLS Philadelphia May 2023 wages</a>; <a href='https://www.transportation.gov/sites/dot.gov/files/docs/2016%20Revised%20Value%20of%20Travel%20Time%20Guidance.pdf' color='#087f8c'>DOT 2016 travel-time guidance</a>; <a href='https://vintedgo.com/en/become-a-partner?country=us&amp;region=usa' color='#087f8c'>Vinted U.S. partner information</a>. Full interpretation and delivery-study links: docs/COST_EVIDENCE.md.

Rebuild inputs: official Pennsylvania Census PL94 tables (P1/P5) and TIGER block geometry; University City District boundary and Philadelphia OPA assessments; OSM street/shop data; Vinted public locator. The official downloadable Census archive supplied the same population tables when the API required a key. The data adapter, source URLs, hashes, timings and validation evidence are included in the rebuild provenance package.

This cost run produces **112 spatial comparisons** and **336 cost rows**, covering two population models, 400/800 m, four network alternatives, three collection patterns and opening-hours assumptions. These are scenario combinations, not independent observations.

**Read first:** this report and RECOMPUTED_RESULTS.md. **For the group report:** COST_SECTION.md. **For calculations:** network_inputs.csv, scenario_results.csv and provenance.json. **For current-data interactive exploration:** Cost_Explorer.html in this folder. The outputs/costs_final folder separately preserves the historical 17-site analysis and detailed methods.

To repeat the exact-input costs: python scripts/costs_from_processed.py --processed data/processed, then python scripts/build_recomputed_report.py. The compact data bundle contains the five required processed files. No Census key or new download is required to rerun this cost step.
