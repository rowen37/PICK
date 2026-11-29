# Route validation

## 1. Network

- 12,086 nodes and 698.79 km of walkable streets after keeping the largest connected piece.
- 90 disconnected pieces dropped (255 nodes, 6.18 km).
- 14 indoor edges (corridors, elevators) removed.

Length by kind:

| kind | km |
| --- | --- |
| footway:- | 53.68 |
| footway:access_aisle | 0.42 |
| footway:alley | 0.07 |
| footway:crossing | 12.06 |
| footway:link | 0.19 |
| footway:sidewalk | 325.32 |
| footway:traffic_island | 0.32 |
| path:- | 1.42 |
| path:crossing | 0.01 |
| path:sidewalk | 0.41 |
| pedestrian:- | 5.67 |
| pedestrian:crossing | 0.07 |
| pedestrian:sidewalk | 0.04 |
| primary:- | 25.71 |
| primary_link:- | 0.90 |
| residential:- | 140.21 |
| secondary:- | 10.24 |
| secondary_link:- | 0.02 |
| service:- | 87.27 |
| steps:- | 4.92 |
| steps:access_aisle | 0.01 |
| steps:crossing | 0.07 |
| steps:link | 0.01 |
| steps:sidewalk | 0.46 |
| tertiary:- | 23.96 |
| tertiary_link:- | 0.07 |
| track:- | 1.29 |
| unclassified:- | 3.96 |

Dropped pieces by kind:

| kind | edges | meters |
| --- | --- | --- |
| footway:- | 91 | 3117 |
| footway:crossing | 6 | 64 |
| footway:sidewalk | 9 | 313 |
| path:- | 11 | 446 |
| pedestrian:- | 1 | 31 |
| primary:- | 7 | 135 |
| primary_link:- | 1 | 21 |
| residential:- | 5 | 121 |
| secondary:- | 1 | 10 |
| secondary_link:- | 1 | 10 |
| service:- | 23 | 1465 |
| steps:- | 13 | 422 |
| steps:sidewalk | 1 | 22 |

Bridges and tunnels in the network:

| name | edges | meters |
| --- | --- | --- |
| 29th Street Footpath | 1 | 69 |
| Arch Street | 2 | 119 |
| Arch Street; North 30th Street | 1 | 80 |
| Arch Street; Schuylkill Avenue | 1 | 91 |
| Chester Avenue | 1 | 89 |
| Commerce Street | 2 | 181 |
| Fisher Hassenfeld Gate | 1 | 27 |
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
| South 49th Street; Grays Avenue | 1 | 118 |
| South 52nd Street | 2 | 102 |
| South 54th Street | 1 | 126 |
| Spring Garden Street | 1 | 207 |
| Stone Arch Bridge; Central Cliffside Path | 1 | 80 |
| Walnut Street | 2 | 318 |
| Walnut Street; Schuylkill Avenue | 1 | 28 |
| Wharton Street | 1 | 82 |
| Woodland Avenue | 1 | 119 |
|  | 351 | 20102 |

Bridges and tunnels dropped:

| name | highway | meters |
| --- | --- | --- |
| Fairmount Water Works Boardwalk | footway | 94 |
| None | footway | 2 |
| None | footway | 17 |
| None | footway | 16 |
| None | footway | 9 |
| None | footway | 13 |
| None | footway | 21 |
| Fairmount Water Works Boardwalk | footway | 61 |
| None | footway | 7 |
| None | steps | 123 |
| None | footway | 45 |
| None | footway | 30 |
| None | footway | 17 |
| None | footway | 47 |
| None | footway | 2 |
| None | footway | 78 |
| None | footway | 19 |
| None | footway | 127 |
| None | service | 105 |
| None | footway | 6 |
| None | footway | 16 |
| None | footway | 14 |
| None | footway | 58 |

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

| network | model | sites | median_m | within 400 m | within 800 m |
| --- | --- | --- | --- | --- | --- |
| usps | block | 9 | 556 | 16.8% | 44.8% |
| vinted_go | block | 17 | 510 | 26.4% | 79.2% |
| candidate_shops | block | 68 | 303 | 79.4% | 99.7% |
| usps+vinted_go | block | 26 | 458 | 39.8% | 85.2% |
| usps+candidate_shops | block | 77 | 292 | 81.7% | 100.0% |
| usps | parcel | 9 | 560 | 18.9% | 45.9% |
| vinted_go | parcel | 17 | 563 | 25.3% | 82.6% |
| candidate_shops | parcel | 68 | 289 | 78.9% | 100.0% |
| usps+vinted_go | parcel | 26 | 507 | 39.6% | 86.9% |
| usps+candidate_shops | parcel | 77 | 278 | 82.4% | 100.0% |

