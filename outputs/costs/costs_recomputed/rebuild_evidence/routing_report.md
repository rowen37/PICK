# Route validation

## 1. Network

- 12,086 nodes and 698.79 km of walkable streets after keeping the largest connected piece.
- 90 disconnected pieces dropped (255 nodes, 6.18 km).
- 14 indoor edges (corridors, elevators) removed.

Length by kind:

| kind | km |
| --- | --- |
| footway:- | 52.71 |
| footway:access_aisle | 0.28 |
| footway:alley | 0.07 |
| footway:crossing | 85.74 |
| footway:link | 0.19 |
| footway:sidewalk | 251.95 |
| footway:traffic_island | 0.05 |
| path:- | 1.13 |
| pedestrian:- | 5.61 |
| primary:- | 25.77 |
| primary_link:- | 0.79 |
| residential:- | 141.87 |
| residential:access_aisle | 0.12 |
| residential:sidewalk | 0.05 |
| secondary:- | 9.92 |
| service:- | 88.06 |
| service:crossing | 0.39 |
| service:sidewalk | 0.07 |
| steps:- | 4.79 |
| steps:access_aisle | 0.01 |
| steps:crossing | 0.07 |
| steps:link | 0.01 |
| steps:sidewalk | 0.46 |
| tertiary:- | 23.52 |
| tertiary_link:- | 0.07 |
| track:- | 1.29 |
| unclassified:- | 3.78 |

Dropped pieces by kind:

| kind | edges | meters |
| --- | --- | --- |
| footway:- | 90 | 3080 |
| footway:crossing | 8 | 166 |
| footway:sidewalk | 7 | 211 |
| path:- | 11 | 446 |
| pedestrian:- | 1 | 31 |
| primary:- | 7 | 135 |
| primary_link:- | 1 | 21 |
| residential:- | 5 | 121 |
| secondary:- | 1 | 10 |
| secondary_link:- | 1 | 10 |
| service:- | 24 | 1502 |
| steps:- | 13 | 422 |
| steps:sidewalk | 1 | 22 |

Bridges and tunnels in the network:

| name | edges | meters |
| --- | --- | --- |
| 29th Street Footpath | 1 | 69 |
| Arch Street | 2 | 119 |
| Arch Street; North 30th Street | 1 | 80 |
| Arch Street; Schuylkill Avenue | 1 | 91 |
| Central Cliffside Path; Stone Arch Bridge | 1 | 80 |
| Chester Avenue | 1 | 89 |
| Commerce Street | 2 | 181 |
| Fisher Hassenfeld Gate | 1 | 27 |
| Grays Avenue; South 49th Street | 1 | 118 |
| Grays Ferry Avenue | 2 | 1125 |
| John F. Kennedy Boulevard | 10 | 1461 |
| Kingsessing Avenue | 1 | 128 |
| Locust Walk | 1 | 123 |
| Lower South 30th Street | 3 | 670 |
| Market Street | 7 | 321 |
| North 20th Street | 1 | 46 |
| North 21st Street | 1 | 80 |
| North 22nd Street | 1 | 61 |
| North 30th Street | 8 | 243 |
| North 34th Street | 1 | 145 |
| Paley Bridge | 2 | 122 |
| Pentridge Street | 2 | 124 |
| Portal North Bridge train reroutes (monodirectional routes); Martin Luther King Junior Drive | 1 | 493 |
| Saint James Street | 1 | 68 |
| Schuylkill Avenue | 16 | 954 |
| Schuylkill River Connector Trail | 4 | 214 |
| South 30th Street | 4 | 171 |
| South 34th Street | 1 | 245 |
| South 47th Street | 1 | 65 |
| South 49th Street | 1 | 67 |
| South 52nd Street | 2 | 102 |
| South 54th Street | 1 | 126 |
| Spring Garden Street | 1 | 207 |
| Walnut Street | 2 | 318 |
| Walnut Street; Schuylkill Avenue | 1 | 28 |
| Wharton Street | 1 | 82 |
| Woodland Avenue | 1 | 119 |
|  | 351 | 20102 |

Bridges and tunnels dropped:

| name | highway | meters |
| --- | --- | --- |
| Fairmount Water Works Boardwalk | footway | 94 |
|  | footway | 2 |
|  | footway | 17 |
|  | footway | 16 |
|  | footway | 9 |
|  | footway | 13 |
|  | footway | 21 |
| Fairmount Water Works Boardwalk | footway | 61 |
|  | footway | 7 |
|  | steps | 123 |
|  | footway | 45 |
|  | footway | 30 |
|  | footway | 17 |
|  | footway | 47 |
|  | footway | 2 |
|  | footway | 78 |
|  | footway | 19 |
|  | footway | 127 |
|  | service | 105 |
|  | footway | 6 |
|  | footway | 16 |
|  | footway | 14 |
|  | footway | 58 |

## 2. Snapping

- Demand points: median gap 15.9 m, 90th percentile 22.5 m, max 209.0 m.
- Sites: median gap 10.4 m, 90th percentile 22.8 m, max 695.4 m.
- Sites more than 30 m from the network (6, of which 6 lie outside the study boundary):

| name | source | in_study | offset_m | edge |
| --- | --- | --- | --- | --- |
| Chopper’s Hatchet House | vinted | False | 695.4 | footway |
| Federal Deli Market Corp | vinted | False | 578.8 | footway |
| Sweet Fingers American - African Restaurant Llc | vinted | False | 354.9 | residential |
| Haraz Coffee House Rittenhouse | vinted | False | 60.3 | footway |
| Bao Nine | vinted | False | 42.6 | footway |
| P&g Customs | vinted | False | 37.6 | residential |

## 3. Engine distances against the split-edge reference

- 110 sampled pairs are reachable by both methods; largest absolute difference 0.000 m; identical within 1 cm: **True**.
- Pairs the engine reports beyond the 800 m cutoff: 20; the reference agrees the walk is longer than the cutoff: **True**.
- Sampled pairs that stand on the same edge (they meet along the edge): 31.

## 4. Detours

- 19,480 sampled pairs at least 100 m apart: network / straight-line ratio median 1.33, 90th percentile 1.58, 99th percentile 2.11.
- 279 pairs (1.4%) exceed 2.0; the five longest are drawn in `fig_detours.png`.

| site | point | network_m | straight_m | ratio |
| --- | --- | --- | --- | --- |
| Aldi | par:881214900 | 518.00 | 109.00 | 4.74 |
| Aldi | par:601077400 | 615.00 | 142.00 | 4.33 |
| Aldi | par:601077500 | 620.00 | 146.00 | 4.23 |
| Aldi | par:601077600 | 624.00 | 151.00 | 4.14 |
| Aldi | par:601077800 | 634.00 | 159.00 | 3.98 |
| Aldi | par:601075100 | 551.00 | 142.00 | 3.89 |
| Aldi | par:601075300 | 560.00 | 151.00 | 3.71 |
| Makkah Market | par:272021600 | 388.00 | 106.00 | 3.65 |
| Aldi | par:601078400 | 673.00 | 198.00 | 3.39 |
| Old Nelson Food Company | blk:421019800032004 | 602.00 | 181.00 | 3.32 |

## 5. Baseline coverage of the observed networks

Share of population within a walking threshold, any time. Time windows are in `baseline_coverage.csv`.

| network | model | sites | median_m | within 200 m | within 400 m | within 800 m |
| --- | --- | --- | --- | --- | --- | --- |
| usps | block | 9 | 556 | 3.3% | 16.8% | 44.8% |
| vinted_go | block | 18 | 514 | 4.9% | 27.6% | 84.0% |
| candidate_shops | block | 68 | 303 | 28.6% | 79.4% | 99.7% |
| usps+vinted_go | block | 27 | 462 | 8.1% | 41.1% | 90.0% |
| usps+candidate_shops | block | 77 | 292 | 31.8% | 81.7% | 100.0% |
| usps | parcel | 9 | 560 | 3.8% | 18.9% | 45.9% |
| vinted_go | parcel | 18 | 548 | 4.7% | 26.9% | 87.8% |
| candidate_shops | parcel | 68 | 289 | 29.8% | 78.9% | 100.0% |
| usps+vinted_go | parcel | 27 | 495 | 8.5% | 41.2% | 92.1% |
| usps+candidate_shops | parcel | 77 | 278 | 33.5% | 82.4% | 100.0% |

