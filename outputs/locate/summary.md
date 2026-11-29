# Observed networks against siting models

All numbers are shares of population under identical walking distances; k = 17 matches the active Vinted Go network.

## Population model: block

| Network | Sites | within 400 m | within 800 m | Median m |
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
| candidate_shops (wed_evening) | 67 | 79.4% | 99.7% | 303 |
| candidate_shops (sat_noon) | 68 | 79.4% | 99.7% | 303 |
| usps+vinted_go (any time) | 26 | 39.8% | 85.2% | 458 |
| usps+vinted_go (wed_noon) | 24 | 34.2% | 73.1% | 451 |
| usps+vinted_go (wed_evening) | 24 | 39.8% | 85.2% | 458 |
| usps+vinted_go (sat_noon) | 25 | 38.0% | 85.2% | 461 |
| usps+candidate_shops (any time) | 77 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (wed_noon) | 77 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (wed_evening) | 76 | 81.7% | 100.0% | 292 |
| usps+candidate_shops (sat_noon) | 77 | 81.7% | 100.0% | 292 |

## Population model: parcel

| Network | Sites | within 400 m | within 800 m | Median m |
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
| candidate_shops (wed_evening) | 67 | 78.9% | 100.0% | 289 |
| candidate_shops (sat_noon) | 68 | 78.9% | 100.0% | 289 |
| usps+vinted_go (any time) | 26 | 39.6% | 86.9% | 507 |
| usps+vinted_go (wed_noon) | 24 | 34.7% | 75.5% | 518 |
| usps+vinted_go (wed_evening) | 24 | 39.6% | 86.9% | 507 |
| usps+vinted_go (sat_noon) | 25 | 38.2% | 86.9% | 511 |
| usps+candidate_shops (any time) | 77 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (wed_noon) | 77 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (wed_evening) | 76 | 82.4% | 100.0% | 278 |
| usps+candidate_shops (sat_noon) | 77 | 82.4% | 100.0% | 278 |

## Same k (17 active Vinted Go points), any time

| Siting model | Population model | Sites | within 400 m | within 800 m |
| --- | --- | ---: |  ---: | ---: |
| vinted_go | block | 17 | 26.4% | 79.2% |
| kmeans_snapped | block | 17 | 70.0% | 99.5% |
| kmeans_ideal | block | 17 | 79.8% | 100.0% |
| vinted_go | parcel | 17 | 25.3% | 82.6% |
| kmeans_snapped | parcel | 17 | 67.4% | 99.7% |
| kmeans_ideal | parcel | 17 | 83.0% | 100.0% |
| max_coverage (chosen for 400 m) | block | 17 | 75.5% | 99.5% |
| max_coverage (chosen for 800 m) | block | 17 | 50.3% | 99.7% |
| max_coverage (chosen for 400 m) | parcel | 17 | 74.3% | 99.6% |
| max_coverage (chosen for 800 m) | parcel | 17 | 49.4% | 100.0% |

