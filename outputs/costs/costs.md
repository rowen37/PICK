# Costs: doorstep labour against pickup walking time

Parcels: 100 per run. Carrier wage: $28.47/h (BLS OES May 2023, Philadelphia MSA, Postal Service Mail Carriers). Resident walking time priced at $16.32/h (half the regional all-occupations mean wage; low $8.16, high $24.48), at a walking speed of 1.2 m/s, round trip, one parcel per trip.

Handoff at the door: Minutes per parcel at the door (park, walk, handoff). Placeholder scenarios pending the delivery-time study cited in the README; read it through the library and update the central value. Shop-side compensation (Vinted pays shops per parcel) is not public and is excluded from all cost rows.

## All-doorstep baseline

| scenario | min_per_parcel | labour_hours | cost_usd |
| --- | --- | --- | --- |
| low | 1.00 | 1.67 | 47.45 |
| central | 2.00 | 3.33 | 94.90 |
| high | 3.00 | 5.00 | 142.35 |

All-doorstep at the central scenario: **$94.90** labour per 100 parcels.

## Pickup scenarios (walking time + doorstep fallback for the rest)

| network | window | sites | parcel_share_walk | mean_walk_min_per_trip | doorstep_labour_cost_usd | walk_cost_usd_low | total_cost_usd_low | walk_cost_usd_central | total_cost_usd_central | walk_cost_usd_high | total_cost_usd_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| usps | any time | 9 | 0.46 | 13.10 | 51.36 | 81.50 | 132.86 | 163.01 | 214.37 | 244.51 | 295.87 |
| usps@wed_noon | wed_noon | 9 | 0.46 | 13.10 | 51.36 | 81.50 | 132.86 | 163.01 | 214.37 | 244.51 | 295.87 |
| usps@wed_evening | wed_evening | 9 | 0.46 | 13.10 | 51.36 | 81.50 | 132.86 | 163.01 | 214.37 | 244.51 | 295.87 |
| usps@sat_noon | sat_noon | 9 | 0.46 | 13.10 | 51.36 | 81.50 | 132.86 | 163.01 | 214.37 | 244.51 | 295.87 |
| vinted_go | any time | 17 | 0.83 | 13.90 | 16.54 | 156.04 | 172.58 | 312.08 | 328.62 | 468.12 | 484.66 |
| vinted_go@wed_noon | wed_noon | 15 | 0.70 | 14.10 | 28.42 | 134.41 | 162.83 | 268.82 | 297.24 | 403.23 | 431.65 |
| vinted_go@wed_evening | wed_evening | 15 | 0.80 | 13.80 | 19.06 | 149.70 | 168.76 | 299.41 | 318.47 | 449.11 | 468.17 |
| vinted_go@sat_noon | sat_noon | 16 | 0.82 | 14.10 | 17.12 | 157.13 | 174.25 | 314.25 | 331.37 | 471.38 | 488.50 |
| candidate_shops | any time | 68 | 1.00 | 7.90 | 0.04 | 107.74 | 107.78 | 215.49 | 215.53 | 323.23 | 323.27 |
| candidate_shops@wed_noon | wed_noon | 68 | 1.00 | 7.90 | 0.04 | 107.74 | 107.78 | 215.49 | 215.53 | 323.23 | 323.27 |
| candidate_shops@wed_evening | wed_evening | 67 | 1.00 | 7.90 | 0.04 | 107.74 | 107.78 | 215.49 | 215.53 | 323.23 | 323.27 |
| candidate_shops@sat_noon | sat_noon | 68 | 1.00 | 7.90 | 0.04 | 107.74 | 107.78 | 215.49 | 215.53 | 323.23 | 323.27 |
| usps+vinted_go | any time | 26 | 0.87 | 12.00 | 12.45 | 141.89 | 154.34 | 283.78 | 296.23 | 425.66 | 438.11 |
| kmeans_snapped_k_ref | any time | 17 | 1.00 | 9.30 | 0.28 | 125.82 | 126.10 | 251.65 | 251.93 | 377.47 | 377.75 |

Shop-side per-parcel compensation is excluded: the rate Vinted pays partner shops is not public.

