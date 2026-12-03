# Observed networks against siting models

All numbers are population shares under identical walking distances. k = 17 matches the active Vinted Go network for like-for-like comparison; knees on the coverage curves (`k_selection.csv`) answer how many sites the coverage objective itself would ask for.

## 1. Observed networks

### Population model: block

| Network (window) | Sites | within 400 m | within 800 m | Median m |
| --- | ---: |  ---: | ---: | ---: |
| usps (any time) | 9 | 16.8% | 44.8% | 556 |
| usps (wed_noon) | 9 | 16.8% | 44.8% | 556 |
| usps (wed_evening) | 9 | 16.8% | 44.8% | 556 |
| usps (sat_noon) | 9 | 16.8% | 44.8% | 556 |
| vinted_go (any time) | 17 | 26.4% | 79.2% | 510 |
| vinted_go (wed_noon) | 15 | 19.1% | 66.3% | 519 |
| vinted_go (wed_evening) | 15 | 26.4% | 77.4% | 502 |
| vinted_go (sat_noon) | 16 | 22.9% | 78.5% | 521 |
| candidate_shops (any time) | 68 | 79.4% | 99.7% | 303 |
| candidate_shops (wed_noon) | 68 | 79.4% | 99.7% | 303 |
| candidate_shops (wed_evening) | 66 | 79.4% | 99.7% | 303 |
| candidate_shops (sat_noon) | 68 | 79.4% | 99.7% | 303 |
| usps+vinted_go (any time) | 26 | 39.8% | 85.2% | 458 |
| usps+vinted_go (wed_noon) | 24 | 34.2% | 73.1% | 451 |
| usps+vinted_go (wed_evening) | 24 | 39.8% | 85.2% | 458 |
| usps+vinted_go (sat_noon) | 25 | 38.0% | 85.2% | 461 |
| usps+candidate_shops (any time) | 77 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (wed_noon) | 77 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (wed_evening) | 75 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (sat_noon) | 77 | 81.7% | 100.0% | 292 |

### Population model: parcel

| Network (window) | Sites | within 400 m | within 800 m | Median m |
| --- | ---: |  ---: | ---: | ---: |
| usps (any time) | 9 | 18.9% | 45.9% | 560 |
| usps (wed_noon) | 9 | 18.9% | 45.9% | 560 |
| usps (wed_evening) | 9 | 18.9% | 45.9% | 560 |
| usps (sat_noon) | 9 | 18.9% | 45.9% | 560 |
| vinted_go (any time) | 17 | 25.3% | 82.6% | 563 |
| vinted_go (wed_noon) | 15 | 18.6% | 70.0% | 590 |
| vinted_go (wed_evening) | 15 | 25.3% | 79.9% | 555 |
| vinted_go (sat_noon) | 16 | 22.1% | 82.0% | 565 |
| candidate_shops (any time) | 68 | 78.9% | 100.0% | 289 |
| candidate_shops (wed_noon) | 68 | 78.9% | 100.0% | 289 |
| candidate_shops (wed_evening) | 66 | 78.9% | 100.0% | 289 |
| candidate_shops (sat_noon) | 68 | 78.9% | 100.0% | 289 |
| usps+vinted_go (any time) | 26 | 39.6% | 86.9% | 507 |
| usps+vinted_go (wed_noon) | 24 | 34.7% | 75.5% | 518 |
| usps+vinted_go (wed_evening) | 24 | 39.6% | 86.9% | 507 |
| usps+vinted_go (sat_noon) | 25 | 38.2% | 86.9% | 511 |
| usps+candidate_shops (any time) | 77 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (wed_noon) | 77 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (wed_evening) | 75 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (sat_noon) | 77 | 82.4% | 100.0% | 278 |

## 2. Same k, any time: four siting models against the observed network

| Siting model | Population model | Sites | within 400 m | within 800 m |
| --- | --- | ---: |  ---: | ---: |
| vinted_go | block | 17 | 26.4% | 79.2% |
| kmeans_snapped | block | 17 | 70.0% | 99.5% |
| kmeans_ideal | block | 17 | 79.8% | 100.0% |
| p_median | block | 17 | 72.0% | 99.5% |
| max_coverage (objective 400 m) | block | 17 | 75.5% | 99.5% |
| exact_max_coverage (objective 400 m) | block | 17 | 75.5% | 99.5% |
| max_coverage (objective 800 m) | block | 17 | 50.3% | 99.7% |
| exact_max_coverage (objective 800 m) | block | 17 | 58.2% | 99.7% |
| random selection (999 draws) | block | 17 | 40.0% ± 7.3% | 88.6% ± 6.0% |
| vinted_go | parcel | 17 | 25.3% | 82.6% |
| kmeans_snapped | parcel | 17 | 67.4% | 99.7% |
| kmeans_ideal | parcel | 17 | 83.0% | 100.0% |
| p_median | parcel | 17 | 74.5% | 99.6% |
| max_coverage (objective 400 m) | parcel | 17 | 74.3% | 99.6% |
| exact_max_coverage (objective 400 m) | parcel | 17 | 74.8% | 99.6% |
| max_coverage (objective 800 m) | parcel | 17 | 49.4% | 100.0% |
| exact_max_coverage (objective 800 m) | parcel | 17 | 49.6% | 100.0% |
| random selection (999 draws) | parcel | 17 | 40.8% ± 6.7% | 88.9% ± 6.6% |

## 3. Same k, re-solved for each time window

The siting models pick their k = 17 shops again from the candidates open at that moment (opening hours completed from official store pages and public listings; OSM hours stay authoritative where they parse), so the network can move to different shops when closing times bite. The observed networks keep their own hours, and the `candidate_shops` row of section 1 shows how many shops stay open in each window. Shops whose hours could not be verified still count as open.

### Population model: block

| Window | Candidate shops open | Vinted Go (observed) | k-means | p-median | max coverage 400 m | exact optimum 400 m | random selection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| any time | 68 | 26.4% | 70.0% | 72.0% | 75.5% | 75.5% | 40.0% ± 7.3% |
| Wednesday noon | 68 | 19.1% | 70.0% | 72.0% | 75.5% | 75.5% | 39.4% ± 6.8% |
| Wednesday 6 p.m. | 66 | 26.4% | 70.0% | 72.0% | 75.5% | 75.5% | 40.5% ± 6.9% |
| Saturday noon | 68 | 22.9% | 70.0% | 72.0% | 75.5% | 75.5% | 40.0% ± 6.8% |

### Population model: parcel

| Window | Candidate shops open | Vinted Go (observed) | k-means | p-median | max coverage 400 m | exact optimum 400 m | random selection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| any time | 68 | 25.3% | 67.4% | 74.5% | 74.3% | 74.8% | 40.8% ± 6.7% |
| Wednesday noon | 68 | 18.6% | 67.4% | 74.5% | 74.3% | 74.8% | 40.8% ± 6.5% |
| Wednesday 6 p.m. | 66 | 25.3% | 67.4% | 74.5% | 74.3% | 74.8% | 41.0% ± 7.0% |
| Saturday noon | 68 | 22.1% | 67.4% | 74.5% | 74.3% | 74.8% | 40.6% ± 6.9% |

## 4. How many sites would the coverage objective ask for (knees on the k-sweep)

### Population model: block

| Siting model | k* at 400 m | k* at 800 m |
| --- |  ---: | ---: |
| kmeans_snapped | 12 | 4 |
| p_median | 12 | 4 |
| max_coverage | 9 | 4 |

### Population model: parcel

| Siting model | k* at 400 m | k* at 800 m |
| --- |  ---: | ---: |
| kmeans_snapped | 12 | 6 |
| p_median | 12 | 4 |
| max_coverage | 10 | 5 |

## 5. k-means parameter evidence

Coverage of the snapped k-means siting across initialization seeds (41, 42, 43; fixed n_init = 50), and across n_init values (same seeds). If the spread is small, the reported k-means numbers are not an initialization artifact.

| Population model | k | effective sites | within 400 m | within 800 m |
| --- | ---: | ---: | --- | --- |
| block | 10 | 10.0 | 52.0% ± 0.4% | 98.9% ± 0.6% |
| block | 17 | 17.0 | 70.2% ± 1.3% | 99.5% ± 0.0% |
| parcel | 10 | 10.0 | 50.5% ± 0.3% | 99.6% ± 0.0% |
| parcel | 17 | 17.0 | 71.1% ± 0.2% | 99.7% ± 0.0% |

Mean within-400 m coverage at k = 17 by n_init (seeds 41, 42, 43): block: 69.8%–70.2%; parcel: 66.9%–71.1%.

## 6. Richer network metrics (parcel model, any time)

Choice is the share with at least two sites in range; newly covered is relative to the USPS baseline; weekly hours count how long per week an open site stands within range (parsed schedules only, and with unknown hours assumed open in brackets).

| Network | Choice 400 m | Newly covered 400 m | Median saved m | Weekly open hours 400 m | Decay access |
| --- | ---: | ---: | ---: | ---: | ---: |
| usps | 5.2% | 0 | 0 | 0 (0) | 0.23 |
| vinted_go | 8.8% | 11046 | -355 | 0 (0) | 0.46 |
| candidate_shops | 54.2% | 33852 | -139 | 0 (168) | 2.73 |
| usps+vinted_go | 16.3% | 11046 | 0 | 0 (0) | 0.69 |
| usps+candidate_shops | 63.8% | 33852 | 0 | 0 (168) | 2.96 |

