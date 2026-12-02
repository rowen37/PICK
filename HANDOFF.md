# PICK handoff: what is built, and who does what next

**Qiwen Bian — siting foundation and models.** This document covers the part I own — the
"first half" of study steps 1–3 (data foundation, walk network, demand, verified routing, and
the siting models) — and hands two pieces of work to the rest of the team with a starting
point rather than a blank page.

| Step (README) | Owner | Status |
| --- | --- | --- |
| 1. Existing-service baseline (walking side) | Qiwen | Done |
| 2. Population placement (both demand models) | Qiwen | Done |
| 3. Candidate shop layer + siting models | Qiwen | Done |
| 3 (second half). Comparison with the real Vinted Go siting | **Frankie** | Starting point ready, this doc §3 |
| 4 + cost side. Labour estimate, cost of pickup, linked charts | **Manching** | Draft implementation exists, this doc §4 |

Everything below runs from one command per step, is parameterized by the study-area polygon
in `configs/study_area.json`, and has 83 unit tests (`PYTHONPATH=src python -m unittest discover -s tests`).

---

## 1. What I did

### 1.1 Study area and population (study_area step)

- University City District boundary from OpenDataPhilly, projected to EPSG:26918, buffered
  by 800 m for the network area (residents near the edge may walk out for pickup).
- 2020 Census blocks via the TIGERweb spatial query (no 409 MB state file needed);
  a block belongs to the study when its internal point falls inside the boundary:
  **399 blocks, 53,323 residents, 10,549 in group quarters** (mostly Penn/Drexel housing).
- Group-quarters counts come from the P5 table (student housing = `P5_008N`), one Census API
  call per tract; the key lives in `.env` (gitignored) — register your own at
  <https://api.census.gov/data/key_signup.html> if missing.
- Edge effects documented: 24 blocks cross the boundary but fall outside (2,761 residents).

### 1.2 Walk network (network step)

- Built from OSM. Overpass was down, so raw data comes from the main OSM API downloaded in
  tiles (auto-split when the 50k-element limit is hit) and merged — one cached XML,
  re-usable, attribution in its sidecar `.json`.
- The OSMnx "walk" filter is applied to the raw tags locally, so the filter is documented
  and tweakable in `src/pick/network.py` (`is_walkable`).
- Result: **12,086 nodes, 698.8 km** of walkable streets (325 km separately mapped
  sidewalks, 12 km crossings). 90 disconnected pieces (255 nodes, 6.18 km) are dropped and
  saved to `network_dropped.gpkg` for review; 14 indoor edges removed.
- Everything is reproducible: `scripts/run.py network` (uses the cache unless `--force`).

### 1.3 Site layers (sites step)

Three layers, one unified table `data/processed/sites.csv` (+ GeoPackage):

| Layer | Count | Notes |
| --- | --- | --- |
| Vinted Go (observed) | 20 points, **17 active (7 inside the boundary, 10 outside)**; 1 inactive point is also inside | Scraped from the public locator: name, address, coordinates, operational status, **full weekly business hours** — no manual verification needed. OSM matching by name/address decides whether the routing location is a mapped building entrance. |
| Candidate shops (OSM) | 68 active (35 convenience, 16 supermarket, 11 pharmacy, 6 chemist) | Routed through the building entrance when one is mapped. Hours parsed from OSM `opening_hours` where possible: 29 parsed, 5 unparsed, rest missing. |
| USPS (baseline) | 9 sites | **Needs manual verification** — see §5. The bootstrap table includes two OSM-mis-tagged UPS Stores. |

### 1.4 Demand models (demand step)

- OPA residential properties (categories 1/2/3/14), dissolved to buildings:
  **6,451 property points**; household population allocated by livable area, group quarters
  kept at block points, 25 blocks (1,604 residents) fall back to block points.
- Both models reconcile exactly to 53,323. **Every result table reports both**, so
  conclusions can be checked against the population assumption.

### 1.5 Routing engine and its validation (distances + validate steps)

- Points snap to the **nearest walkable edge interior** (not to a node); a site and a
  resident standing on the same edge meet along the edge itself.
- One Dijkstra per site with a virtual node; all scenario work afterwards is table lookups
  on the stored matrix `distances.npz` (522 sites × 6,966 demand points).
- **Validation** (`outputs/validation/report.md`): against an independent split-edge
  implementation — 110 sampled pairs, max difference **0.000 m**; all engine-unreachable
  pairs confirmed beyond the 800 m cutoff. Detour ratio median 1.33; the longest detours
  cross the river/rail corridor near Aldi (straight 109 m vs network 518 m).

### 1.6 Siting models and richer metrics (locate/compare steps)

Four siting models, all choosing from the same 68 existing shops, all evaluated on the
same distance matrix. Headline numbers at the observed network's size (**k = 17**, parcel
model, any time, share within 400 m walking):

| Siting | within 400 m | within 800 m |
| --- | ---: | ---: |
| **Vinted Go (observed)** | **25.3%** | 82.6% |
| 17 random shops (mean ± sd, 300 draws) | 40.7% ± 6.4% | — |
| k-means snapped to shops | 67.4% | 99.7% |
| p-median on walking distance | 74.5% | 99.6% |
| Greedy max-coverage | 74.3% | 99.6% |
| **Exact optimum (MILP, HiGHS)** | **74.75%** | — |

Greedy is within 0.4 percentage points of the exact optimum — the heuristic is fine for
curves; solve exactly only where a certificate matters.

Richer metrics are in `outputs/locate/network_metrics.csv`: choice (≥2 sites within
threshold), gravity-decay access, newly covered vs the USPS baseline, weekly open-hours
exposure (confirmed schedules vs unknown-hours-open). Two findings worth knowing before
you build on them:

- **The observed network sits *below* the random band** (25.3% vs 40.7% ± 6.4%): Vinted's
  merchant self-selection puts shops on commercial corridors, 10 of 17 outside the boundary
  — spatially spread shops would cover more.
- The k-means-snapped 17 shops and the real 17 shops are **completely disjoint**
  (`share_of_nearest_kept` = 0 in `vinted_points_vs_model.csv`).

### 1.7 Onboarding: how to use the toolbox

```python
import pandas as pd
from pathlib import Path
from pick import access, metrics   # PYTHONPATH=src

processed = Path("data/processed")
distances = access.Distances.load(processed)          # the walking-distance matrix
sites = pd.read_csv(processed / "sites.csv")          # all site layers + open_<window> flags
demand = pd.read_csv(processed / "demand_points.csv")  # block + parcel models, weights sum to population

ids = access.available_sites(sites, "vinted")          # active Vinted sites, any time
ids = access.available_sites(sites, "shop", "wed_noon")  # candidate shops open Wednesday noon
stats = access.coverage(distances, ids, demand[demand.model == "parcel"], [400, 800])
share2 = metrics.choice_share(distances, ids, points, 400)
```

No scenario ever needs to touch the graph again — threshold changes, time windows,
population models, and site subsets are all matrix operations.

---

## 2. Output status

| Output | State |
| --- | --- |
| `data/processed/*` (all steps) | Final; regenerate per step with `scripts/run.py <step>`. |
| `outputs/validation/*` (report, 5 figures) | Final. |
| `outputs/costs/*` | Final from the draft cost module (Manching owns it now, §4). |
| `outputs/locate/observed_networks.csv`, `network_metrics.csv`, `random_null.csv`, `siting_models.csv`, `coverage_curves.csv`, `vinted_points_vs_model.csv`, `summary.md`, figures | Complete for the siting models (an interrupted extended run left duplicated exact rows; these are deduplicated, and the loop bug that caused it is fixed in code). |
| `outputs/locate/k_selection.csv`, `stability.csv`, `block_coverage.csv`, `fig_block_change.png` | **Not yet generated** — produced by the last section of `scripts/run.py compare`. A full rerun now takes roughly 10 minutes (the exact-MILP loop bug that made it 40+ is fixed). |

---

## 3. Frankie — the comparison with the real Vinted Go siting

**Scope first, so it doesn't drift:** the observed layer is the Vinted Go network, because it
is the only real instance of *merchant-hosted* pickup in the study area — the thing our
research question is about (a layer of neighborhood pickup **shops**). Amazon Hub Lockers
(self-deployed machines, e.g. the Penn Locker+), and UPS/FedEx retail points are **context,
not layers**: a single dedicated point has no spatial *distribution* to study, so it gets one
sentence in the write-up, not a model. USPS stays, but only as the existing-service baseline
that stage 1 and all "newly covered" deltas are measured against. Two data notes: remove the
two UPS Stores from the USPS baseline during manual verification (§5); Alrayyan Food Market
and Old Nelson Food Company sit in both the Vinted layer and the candidate-shop layer, so
deduplicate them if you ever evaluate the union of the two.

The question to answer: **the observed network underperforms every siting model and even a
random spread — why, and what does that say about shop-based pickup as a policy?**

Ready inputs: `sites.csv` (all Vinted points with hours, operational status, OSM match
quality), `vinted_points_vs_model.csv` (per-point: population served, distance to the
model's nearest shop), `network_metrics.csv`, the distance matrix.

Ideas to take further:

1. **Explain the gap, don't just report it.** Regress the per-point
   `population_served` on distance to the commercial corridor, shop type, and whether the
   point is inside the boundary. My bet from the data: Vinted recruits where foot traffic
   already is (Walnut/Chestnut, and outside-boundary points near Rittenhouse), not where
   residents are — the gap is an *incentive* story, not a map error.
2. **The disjointness finding is your headline.** None of the 17 model shops coincide with
   any of the 17 real ones. Test how many k-means shops the real network would need to
   match (sweep k on the observed side too, not just the model side).
3. **Robustness is already wired — use it.** The same comparison across the block model,
   the three time windows, and the unknown-hours-open variant: does the observed network
   ever climb above the random band? (Wednesday noon, when several Vinted shops are
   closed, is the interesting case.)
4. **Per-block map** of who the Vinted layer adds over USPS (`_block_outputs` in
   `src/pick/locate.py` produces it on rerun; the 400 m USPS-vs-Vinted delta table is in
   `network_metrics.csv`: newly covered 11,046 residents, but the median *already-covered*
   resident is 355 m *farther* — the layer adds coverage, it does not shorten existing
   trips. Worth verifying and framing explicitly.)

Pitfalls: compare like-for-like (same k, same population denominator, same threshold);
remember 10 of 17 observed points are outside the study boundary (report in-boundary and
full-network variants); `share_of_nearest_kept` is undefined when a point serves no one.

## 4. Manching — the cost side

A working draft exists (`scripts/run.py costs`, `src/pick/costs.py`,
`outputs/costs/costs.md`). It computes, per 100 parcels:

| Scenario | Walk share | Mean walk / trip | Carrier labour | Resident walking (central) | Total (central) |
| --- | ---: | ---: | ---: | ---: | ---: |
| All doorstep (central 2 min/parcel) | 0% | — | $94.90 | — | $94.90 |
| USPS pickup | 46% | 13.1 min | $51.36 | $163.01 | $214.37 |
| Vinted Go pickup | 83% | 13.9 min | $16.54 | $312.08 | $328.62 |
| All candidate shops | 100% | 7.9 min | $0.04 | $215.49 | $215.53 |
| k-means snapped shops | 100% | 9.3 min | $0.28 | $251.65 | $251.93 |

The tradeoff identity in the draft: **total cost = walking time of the covered share
(2 × distance / speed, priced at a value of time) + doorstep labour of the residual
share**. Wages are real BLS OES May 2023 Philadelphia MSA values; the resident value of
time is half the regional mean wage (±50% sensitivity).

What to own and improve:

1. **Replace the handoff placeholder.** The 1/2/3 minutes per parcel are *scenarios*, not
   findings — the delivery-time study in the README is paywalled; read it through the
   library and update `doorstep_min_per_parcel` in the config. Per-stop times in dense
   US cities (park, walk from the vehicle, handoff) are commonly several minutes; the
   central value drives the whole comparison, so this is your most important number.
2. **Interrogate the framing, not just the arithmetic.** At the central scenario, pickup
   costs *more* than doorstep ($215–329 vs $95) because resident walking time is priced
   and doorstep labour is short. Consider: (a) errand chaining — a pickup shop on an
   existing trip has near-zero marginal walking time (the draft prices every trip as
   dedicated); (b) multi-parcel trips; (c) density — carriers' per-stop time rises with
   stop density, which a fixed 2-min scenario hides.
3. **Equity weights are a natural extension**: the draft prices everyone's time the same;
   weighting by block income (ACS) would show who actually bears the walking cost.
4. Known exclusions, state them in the write-up: Vinted's per-parcel shop compensation is
   not public (excluded from every row); residential parcels are allocated by population,
   not by observed e-commerce intensity.

## 5. Manual tasks and caveats (everyone)

- **USPS verification is still manual** (`data/sites/usps.csv`): addresses,
  Hold-for-Pickup eligibility, and hours on the USPS locator. Two bootstrap rows are
  OSM-mis-tagged UPS Stores (3720 Spruce St; 120 S 21st St) — remove or re-mark them.
- The Vinted locator is a scrape of a public page, not an API — re-run `scripts/run.py
  sites --force` to refresh, and keep the raw JSON (it is dated and cached).
- `.env` (Census key) is gitignored; never commit it.

## 6. Reproduce

```bash
# one-time: put CENSUS_API_KEY in .env (see §1.1)
scripts/run.py all          # or any subset of: study_area network sites demand locate distances validate costs compare
scripts/run.py network --force   # re-download raw OSM
PYTHONPATH=src python -m unittest discover -s tests   # 83 tests
```

Runtime on this machine: every step is seconds except `compare` (≈10 min: exact MILP
sweep + k-means stability experiment).

**The shared data archive beats rerunning.** A dated bundle (pipeline run of 2026-11-29,
distances matrix included) is attached to the repo release
[v0.1-data-snapshot-2026-11-29](https://github.com/rowen37/PICK/releases/tag/v0.1-data-snapshot-2026-11-29)
— download `PICK_shared_data_2026-11-30.tar.gz` (10 MB), unpack at the repo root so it
creates/overwrites `data/`, and use it for analysis rather than regenerating. Rerunning is
fully possible — every step is documented above and the only secret is the Census key in
your own `.env` — but two sources move with time: the Vinted locator (shops join and leave)
and OSM itself, so a rerun produces a *slightly different* snapshot than the one these
numbers came from. For comparable results across the team, freeze on the shared bundle;
treat the network's churn as a discussion point, not as three people's three answers.
