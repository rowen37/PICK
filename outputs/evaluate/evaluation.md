---
title: "PICK — Evaluation"
subtitle: "How good is the pickup network that already exists, and which gains hold up?"
format:
  html:
    toc: true
    number-sections: true
---

## Summary

This section evaluates pedestrian access to parcel pickup in University City: what the observed Vinted Go network delivers, how it compares with siting models and random placement, and which gains over USPS survive every population model, time window and hours assumption. Unless stated otherwise, the population model is parcels and coverage is the share of the study area's 53,323 residents within a one-way walk of an open point.

1. **Judge the network at its own scale.** Vinted Go is a citywide network: 10 of its 17 active points lie outside the boundary and add 0.2 percentage points at 400 m. All of the 25.3% comes from the seven points inside.
2. **Weak, not broken.** Against 17 random shops the layer falls below the 5th percentile at 200–400 m in every window; its in-boundary core sits at the 13th–28th percentile against in-boundary alternatives, and does the work of three or four well-placed shops.
3. **Hours cost about as much as distance.** Two Wednesday-noon closures remove 6.7 of its 25.3 percentage points at 400 m, and 27% of covered residents have under 60 hours a week of reachable service.
4. **The gain over USPS is real but conditional.** Vinted adds 400 m access for 12,252 residents, and for 7,534 of them it holds in all 16 scenarios. Candidate shops could reach 33,852, but two-fifths of that depends on unverified hours. Keeping the seven real shops and siting ten more well reaches 70.2%, against 74.3% fully planned — a placement problem, not a supply one.

## What we evaluate and how

### Questions

- **E1. Measurement.** Are the distances and population weights the evaluation rests on trustworthy?
- **E2. Placement.** How does the observed Vinted Go network compare with siting models and with random placement of the same number of shops?
- **E3. Hours.** How much do real opening hours change access?
- **E4. Persistence.** Which gains over the USPS baseline hold across population models, time windows and hours assumptions? Which depend on one of them? This is the question stage 4 of the project poses.

### Inputs

All results come from the project pipeline (`scripts/run.py`):

- the walkable OSM network (12,086 nodes, 698.8 km);
- two demand models that both reconcile to the 2020 Census total of 53,323 residents: block points, and residential parcels weighted by livable floor area;
- three site layers: 9 USPS points, 20 Vinted Go points (17 active), and 68 OSM candidate shops (supermarkets, convenience stores, pharmacies);
- a walking-distance matrix of 522 sites × 6,966 demand points, with an 800 m cutoff.

### Scenarios

| dimension | values |
|---|---|
| walking threshold | 200 m, 400 m, 800 m (800 m ≈ a 10-minute walk) |
| population model | block points; residential parcels |
| time window | any time; Wednesday 12:00; Wednesday 18:00; Saturday 12:00 |
| unknown opening hours | counted as open; counted as closed |

### Null model

To ask whether a network is "better than random", we draw k shops at random from the candidate shops that are open in the same window. Here k is the number of observed points open in that window, and we take 2,000 draws per cell. We report the observed network's percentile within that distribution. The band is bounded and skewed near 0% and 100%, so a percentile is more honest than a z-score.

Two nulls appear in this section and they are not the same test:

- the **repository band** in `outputs/locate/random_null.csv`: 300 draws from all 68 candidate shops, whatever their hours. It is kept so the tables can be read against the earlier modelling section, and it is what the first table of the "same size" section uses;
- the **scenario null** computed here: 2,000 draws from the shops open in the window (68 in any-time, 15–27 once hours are applied), and a separate pool of the 41 in-boundary shops for the in-boundary comparison. Every percentile quoted below comes from this null.

`configs/study_area.json` still records `random_null_draws: 300`, which applies to the repository band only. `scripts/evaluate.py` sets its own draw count.

### Reproducibility

`python scripts/evaluate.py` regenerates every table and figure in this section in a few seconds, writing to `outputs/evaluate/`; the script and that folder are committed with the repository. The file list is in the appendix.

## Is the measurement trustworthy?

Before judging any network, we checked the instruments.

- **Routing.** Engine distances match an independent split-edge shortest-path implementation exactly: 110 sampled pairs, maximum difference 0.000 m. Every pair the engine leaves unreachable is confirmed to lie beyond the 800 m cutoff. Network distance is a median 1.33 times the straight-line distance (99th percentile 2.11). The longest detours cross the river and rail corridor near Aldi, which is exactly where straight-line buffers would mislead.
- **Snapping.** Demand points sit a median of 15.9 m from the walkable edge they snap to (99th percentile 35.3 m). Sites sit a median of 8.9 m away (99th percentile 41.6 m). A few outliers, up to 209 m for demand and 695 m for sites, are listed in the validation report.
- **Population.** Both demand models sum to 53,323. In the parcel model, 25 blocks (1,604 residents) fall back to block points for lack of property data. Every result below is reported or checked on both models.
- **Optimisation.** Greedy max-coverage comes within 0.4 percentage points of the exact MILP optimum at k = 17 (74.3% vs 74.75% at 400 m, parcel model), and matches it on the block model. Greedy curves are therefore safe to read across all k.
- **Reproduction.** Recomputing the observed-network coverage from the stored matrix reproduces `outputs/locate/` to within 10⁻¹⁶.

## The observed network at the same size

At k = 17 the comparison looks direct: the observed layer has 17 active shops, and so do the models.

| network | covered within 400 m | covered within 800 m |
|---|---:|---:|
| Vinted Go (observed, 17) | 25.3% | 82.6% |
| random 17 shops (300 draws from all 68; mean ± 1 sd) | 40.7 ± 6.4% | 89.6 ± 6.0% |
| k-means centres snapped to shops | 67.4% | 99.7% |
| p-median | 74.5% | 99.6% |
| max-coverage (greedy) | 74.3% | 99.6% |
| max-coverage (exact optimum) | 74.75% | — |
| k-means, unconstrained centres | 83.0% | 99.99% |

![Seventeen sites, same walking distances.](fig_same_k.png)

This comparison is not like-for-like. The models and the random draws place all 17 shops among candidates within 800 m of the study area, 41 of them inside the boundary. Vinted Go places only 7 inside. Splitting the observed layer by location, and comparing it at its own in-boundary size, gives a fairer picture:

| network (parcel model) | sites | within 400 m | within 800 m |
|---|---:|---:|---:|
| Vinted Go, in-boundary points only | 7 | 25.1% | 75.6% |
| Vinted Go, outside-boundary points only | 10 | 0.2% | 10.3% |
| random 7 in-boundary shops (mean of 2,000) | 7 | 30.3% | 78.0% |
| best 7 in-boundary shops (greedy, 400 m) | 7 | 47.4% | 87.9% |
| real in-boundary 7 + 10 planner-chosen shops | 17 | 70.2% | 99.6% |

The ten outside points add 0.2 percentage points at 400 m (and nothing on the block model). The seven inside points sit a little below seven random in-boundary shops, and reach about half of what the best seven would. The last row is the constructive result. If we keep the real in-boundary core and choose the other ten sites well, coverage reaches 70.2%, against 74.3% for a fully planned network. **The existing core is worth building on, not replacing.**

The shortfall is concentrated at short distances. At 800 m most residents are covered whichever network is used. At 400 m the observed layer reaches a quarter of the population.

## Running the comparison backwards

Instead of fixing k, we fix the coverage and ask how many shops each method needs to match it.

| population model | threshold | Vinted Go | greedy max-coverage | p-median | k-means snapped | random shops (mean) |
|---|---:|---:|---:|---:|---:|---:|
| parcel | 400 m | 25.3% | 3 | 4 | 4 | 9 |
| parcel | 800 m | 82.6% | 4 | 4 | 4 | 14 |
| block | 400 m | 26.4% | 3 | 4 | 4 | 10 |
| block | 800 m | 79.2% | 4 | 4 | 4 | 12 |

![How many shops the observed coverage buys. The random band here draws from all 68 candidate shops, so it lies below the in-boundary comparison in the previous section.](fig_reverse_k.png)

The 17 listed shops deliver roughly what 3–4 well-placed shops would, or what 9–14 randomly chosen ones would. Because only 7 of the 17 contribute, a sharper statement is that **seven real shops inside University City do the work of three or four well-placed ones.** Counting the ten outside points makes the network look more than twice as inefficient as its in-boundary core really is (17 shops instead of 7 for the same coverage).

## Is it worse than random?

**Full network** (parcel model; 17, 15, 15 and 16 Vinted Go points open in the four windows). Percentiles here use the 2,000-draw scenario null, whose pool excludes shops closed in that window, so the random means differ slightly from the 300-draw repository band above:

| window | threshold | observed | random mean | random 5th pct | observed percentile |
|---|---:|---:|---:|---:|---:|
| any time | 200 m | 4.5% | 9.8% | 6.1% | 0.4 |
| any time | 400 m | 25.3% | 40.5% | 28.7% | 1.8 |
| any time | 800 m | 82.6% | 89.2% | 77.6% | 11.8 |
| Wed 12:00 | 400 m | 18.6% | 37.1% | 26.1% | 0.2 |
| Wed 12:00 | 800 m | 70.0% | 86.7% | 72.0% | 3.6 |
| Wed 18:00 | 400 m | 25.3% | 38.0% | 26.7% | 2.8 |
| Sat 12:00 | 400 m | 22.1% | 38.9% | 27.9% | 0.7 |

There are 48 full-network cells: 2 population models × 4 windows × 2 hours rules × 3 thresholds. The observed layer is below the random mean in every one of them. At 200 m and 400 m it is below the 5th percentile in every window, on both population models. At 800 m the picture softens: on parcels the layer sits at the 12th–16th percentile, inside the band except at Wednesday noon (3.7); on blocks it sits at the 9th–11th percentile, still inside the 5–95 band but in its lower tail.

**In-boundary only** (Vinted points inside the boundary against the same number of random in-boundary shops, 400 m):

| window | Vinted points open | observed | random mean | percentile (parcel) | percentile (block) |
|---|---:|---:|---:|---:|---:|
| any time | 7 | 25.1% | 30.1% | 15 | 27 |
| Wed 12:00 | 5 | 18.5% | 23.2% | 13 | 22 |
| Wed 18:00 | 7 | 25.1% | 30.2% | 15 | 28 |
| Sat 12:00 | 6 | 22.0% | 26.8% | 15 | 25 |

![Observed network against random networks of the same size, for the full list and for in-boundary points only.](fig_robustness.png)

With the boundary held fixed, the observed layer is no longer an outlier. It sits at the 13th–28th percentile at 400 m, and at the 25th–49th percentile at 800 m (parcel model). "Worse than random" fairly describes the listed network as a whole. It does not fairly describe the shops that actually serve University City, which are better described as *roughly random, on the weak side*.

One caveat on the null model: the random pool is everyday retail (supermarkets, convenience stores, pharmacies), while Vinted's hosts are mostly restaurants, salons and service shops. The test asks how the same number of hosts would have performed if they had been recruited from everyday retail, not how Vinted's own recruitment would perform if it were spatially random.

## Where the points sit

### Who each point serves

The table assigns each resident to their nearest active Vinted Go point. Residents with no active point within the 800 m routing cutoff (9,296 on the parcel model) are not assigned.

| in study area | points | residents for whom this is the nearest point | median distance to nearest k-means centre |
|---|---:|---|---:|
| yes | 7 | 39,496 (median 6,673) | 263 m |
| no | 10 | 4,531 (median 0; six of them zero) | 939 m |

Six of the seven in-boundary points are each the nearest point for 5,400–6,700 residents. The seventh, Tea Do, gets 784. It sits between Philly Cuts and Thai Singha House, and only 32 residents have Tea Do and no other Vinted point within 400 m. Of the ten outside points, six are nobody's nearest point, and the other four are the nearest point for 49 to 1,830 residents at the edge of the study area.

### Redundancy

Summed over the seven in-boundary points, the 400 m catchments come to 18,240 residents, but they cover only 13,410 distinct residents: an overlap ratio of 1.36. The points form one east–west band across the middle of the area. The residential blocks to the north and south stay outside 400 m (see the map in the next-but-one section).

### Commerce or residents?

One explanation for the shortfall is that a merchant-hosted network recruits where foot traffic and commerce already are, not where people live. We tested this directly. For every active site we counted OSM commercial points of interest within 300 m and residents within a 400 m walk.

| comparison | measure | Vinted median | candidate shops median | Mann–Whitney p |
|---|---|---:|---:|---:|
| all 17 vs all 68 | residents within 400 m | 0 | 1,997 | 0.078 |
| all 17 vs all 68 | commercial POIs within 300 m | 28 | 24 | 0.445 |
| 7 vs 41, in boundary | residents within 400 m | 2,367 | 2,883 | 0.422 |
| 7 vs 41, in boundary | commercial POIs within 300 m | 31 | 33 | 0.792 |

![Residents and commerce around each site.](fig_people_vs_commerce.png)

Inside the boundary, Vinted's hosts sit in places with about the same commercial density and about the same number of nearby residents as an ordinary candidate shop. The data do not support a shop-level "commerce-chasing" explanation. The shortfall comes from *where the network was drawn* (most points are elsewhere in the city) and from *redundancy* (the in-boundary points cluster), not from systematically non-residential host locations. With 7 and 17 points these tests have little power, so they show no evidence of a difference rather than proof that none exists.

A regression of residents served on distance to the nearest k-means centre, boundary status and OSM match fits well (R² = 0.79, 17 points), but its coefficients cannot be interpreted separately. Distance to a centre and being inside the boundary are strongly correlated (r = −0.78), and boundary status alone gives R² = 0.77. We therefore report the boundary split rather than a per-metre slope.

## Opening hours

### The observed layer

Every Vinted Go point has verified weekly hours from the locator, so the unknown-hours rule never changes the observed layer.

| window | points open | covered 400 m | change | covered 800 m | change |
|---|---:|---:|---:|---:|---:|
| any time | 17 | 25.3% | — | 82.6% | — |
| Wed 12:00 | 15 | 18.6% | −6.7 pp | 70.0% | −12.5 pp |
| Wed 18:00 | 15 | 25.3% | 0.0 pp | 79.9% | −2.7 pp |
| Sat 12:00 | 16 | 22.1% | −3.2 pp | 82.0% | −0.6 pp |

![Vinted Go coverage by time window.](fig_window_effect.png)

Two shops decide most of this. Thai Singha House (nearest point for 6,732 residents) and the West African Community Center (6,727) are both closed at Wednesday noon. Together they are the nearest point for a quarter of the study population, and closing them removes 6.7 of the layer's 25.3 percentage points at 400 m: **about a quarter of its walkable reach every Wednesday lunchtime.** On the block model the drop is 7.2 percentage points.

The three test windows understate the issue. Among residents with at least one Vinted point within 400 m, the median number of hours per week with some reachable point open is 74 (91 at 800 m). For 27% of covered residents, the reachable points are open less than 60 hours a week in total, which leaves no reliable evening or weekend pickup.

### The candidate-shop layer

The hours problem is larger for the candidate shops, because hours are known for only 27 of the 68 (36 missing, 5 unparseable). Every shop with known hours is open in all three windows, apart from one closed on Wednesday evening. So the candidate layer looks insensitive to time of day only because most shops are *assumed* open. When unknown hours count as closed, the population newly covered within 400 m beyond USPS falls from 33,852 to 19,479 on the parcel model (34,582 to 19,764 on blocks), a loss of 42%. This is the largest source of uncertainty in the candidate-shop results that we can quantify, and verifying those 41 schedules is the most useful data task we have left.

## What new layers add over USPS

| layer | population model | covered 400 m | covered 800 m | 2+ choices within 400 m |
|---|---|---:|---:|---:|
| USPS alone | block | 16.8% | 44.8% | 4.8% |
| USPS + Vinted Go | block | 39.8% | 85.2% | 15.9% |
| USPS alone | parcel | 18.9% | 45.9% | 5.2% |
| USPS + Vinted Go | parcel | 39.6% | 86.9% | 16.3% |

Adding Vinted Go newly covers 12,252 residents within 400 m (11,046 on parcels) and 21,543 within 800 m (21,860). That roughly doubles the USPS footprint and triples the share of residents with a choice of two or more points.

**Existing USPS users rarely get a shorter trip.** The `median_saved_m` of −355 m in `network_metrics.csv` compares each USPS-covered resident's USPS distance with their distance to the *Vinted layer on its own*, not before and after adding the layer. Adding a layer cannot make anyone's nearest point farther. Split up, the comparison is:

| residents within 400 m of USPS | parcel | block |
|---|---:|---:|
| total | 10,095 | 8,981 |
| a Vinted point is closer than their USPS site | 1,002 (median 99 m closer) | 391 (median 256 m closer) |
| the nearest Vinted point is farther | 8,678 | 8,309 |
| no Vinted point within 800 m | 414 | 281 |

For residents who already live near a post office, Vinted Go offers a second option with different hours, not a closer one.

![What the Vinted Go layer adds over USPS at 400 m (block model).](fig_block_change.png)

The new coverage forms a band across the middle of the study area, plus one cluster in the southwest that USPS leaves out. Whole blocks in the north, east and south stay outside 400 m of both networks: 271 of 399 blocks and 32,090 residents, or 60.2% of the population. The two layers rarely overlap at 400 m. Only 1,803 residents (3.4%, block model) have both a USPS and a Vinted point within reach.

## Which gains persist?

This is the question stage 4 of the project poses: which gains hold everywhere, and which depend on a cutoff, a schedule or a population model? For each block and each of 16 scenarios (2 population models × 4 time windows × 2 unknown-hours rules), we ask whether at least half of the block's residents gain access within the threshold beyond what USPS already provides. A block's gain is **robust** if it holds in all 16 scenarios and **conditional** if it holds in only some.

| layer added to USPS | threshold | robust gain: blocks (residents) | conditional gain: blocks (residents) | newly covered residents, range across scenarios |
|---|---:|---|---|---|
| Vinted Go | 200 m | 8 (1,050) | 9 (2,138) | 1,787 – 2,589 |
| Vinted Go | 400 m | 42 (7,534) | 26 (5,029) | 8,384 – 12,252 |
| Vinted Go | 800 m | 82 (13,871) | 58 (9,487) | 15,077 – 21,860 |
| candidate shops | 200 m | 27 (4,674) | 64 (13,169) | 5,847 – 15,833 |
| candidate shops | 400 m | 90 (18,396) | 126 (17,713) | 19,479 – 34,582 |
| candidate shops | 800 m | 155 (25,667) | 39 (4,777) | 26,979 – 29,424 |

![Blocks newly within 400 m of a pickup point beyond USPS, by how many of the 16 scenarios the gain holds in.](fig_robust_gain.png)

Three patterns stand out:

- **Vinted Go's gains depend on the hours of a few shops.** The 7,534 residents with a robust 400 m gain lie in the central band. The conditional blocks are mostly the edges of that band and the southwest cluster, which lose access when individual shops close at Wednesday noon or Saturday noon.
- **The candidate-shop layer's robust gain is about two and a half times Vinted's**, and it reaches the southwest and a cluster in the northeast that Vinted misses. Its conditional gain is as large as its robust gain, and almost all of that conditional gain comes from the unknown-hours rule, not from the time window or the population model.
- **The threshold changes the story more than the population model does.** At 200 m neither layer adds much robust access. At 800 m the candidate shops' gains become robust almost everywhere they occur. Choosing between the two population models moves the totals by under 10% in most cells, and by at most 14%.

## Implications

1. **Evaluate merchant-hosted networks within the area they serve.** A citywide network clipped to a study area will always look worse than models confined to that area. Comparing in-boundary points against in-boundary alternatives is the fair test.
2. **Inside University City, the problem is clustering, not commerce.** The seven real points are as residential as typical candidate shops, but they overlap along one corridor. Recruiting hosts in the residential north and south would add far more than recruiting more along the existing central corridor.
3. **Build on the existing core.** Keeping the seven real points and siting ten more well reaches 70.2% at 400 m, about 4 percentage points short of a fully planned network.
4. **Treat hours as a siting constraint.** Two lunchtime closures remove a quarter of the observed layer's reach. For the candidate layer, unknown hours put roughly 14,000 residents' access in question.
5. **USPS and Vinted Go complement each other on coverage and choice, not on trip length.** Combined, they give 16.3% of residents two or more points within 400 m. Existing USPS users seldom get a shorter walk.
6. **Supply is not the constraint.** The 41 candidate shops inside the boundary alone reach 75.6% at 400 m (all 68 reach 78.9%). What separates the observed layer from what the area can support is placement and verified hours.

## Limitations and next steps

- **Small samples.** The per-point analysis has 17 active points, 7 of them in the boundary. The tests and the regression are descriptive.
- **Random pool.** The null model draws from OSM everyday-retail shops, not from the kinds of businesses Vinted recruits.
- **Unverified hours.** 41 of 68 candidate shops have unknown or unparseable hours. Gains from the candidate layer should be quoted as a range until these are checked.
- **USPS baseline.** It is still the unverified OSM bootstrap and includes two UPS Stores mis-tagged as post offices (3720 Spruce St; 120 S 21st St). Every "over USPS" figure should be rerun after the manual verification.
- **Demand as headcount.** Residents stand in for parcel demand. E-commerce intensity, and with it the value of access, varies across blocks (stage 5).
- **Snapshot.** Vinted Go points and hours come from the 29 November 2026 locator scrape. The network changes as shops join and leave.
- **Cost side.** Walking time is priced separately in the cost analysis. This evaluation reports access only.

## Appendix

### Corrections to earlier outputs

- `HANDOFF.md` says 9 of the 17 active Vinted Go points lie outside the boundary. The data show 10 (7 inside).
- `outputs/locate/vinted_points_vs_model.csv` attributes 3,363 residents to Er Latino, which is closed. The attribution above uses active points only (`g_attribution_active.csv`). Coverage shares never counted closed shops and are unaffected.
- The `median_saved_m` columns in `network_metrics.csv` compare USPS with the new layer alone. They should not be read as savings from adding the layer (see the section on what new layers add over USPS).
- The `weekly_hours` medians in `network_metrics.csv` are taken over all residents, 74.7% of whom are outside 400 m, so the median is zero. The figures in the opening-hours section are taken over covered residents only.
- The catchment overlap quoted earlier (18,321 summed / 13,491 distinct) included Ekz Wireless, which lies outside the boundary and contributes 81 residents. Over the seven in-boundary points the values are 18,240 / 13,410; the ratio is unchanged at 1.36.

### Files

Generated by `python scripts/evaluate.py` into `outputs/evaluate/`:

| file | contents |
|---|---|
| `a_reproduction.csv` | observed-network coverage recomputed and compared with `outputs/locate/` |
| `b_site_context.csv` | residents and commercial POIs around every active site |
| `c_gap_decomposition.csv`, `c_vinted_points.csv` | in/out-of-boundary split, planner counterfactuals, per-point overlap |
| `d_reverse_k.csv` | shops needed by each method to match the observed coverage |
| `e_robustness.csv` | observed vs random percentile, 96 cells (full network and in-boundary) |
| `f_block_categories.csv`, `block_change.csv` | what Vinted adds over USPS, per block |
| `g_metric_fixes.csv`, `g_attribution_active.csv`, `g_regression_check.csv` | corrected USPS split, weekly hours, attribution, collinearity check |
| `h_newly_covered_by_scenario.csv`, `h_block_persistence.csv`, `h_persistence_summary.csv` | robust vs conditional gains |
| `fig_*.png` | the seven figures above |
