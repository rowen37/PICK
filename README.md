# PICK — Pedestrian Access to Parcel Pickup in University City

**Authors:** Qiwen Bian, Manching Ho, Frankie Zheng  
**Study area:** University City District, Philadelphia (53,323 residents · 399 Census blocks)

Interactive web presentation and walking-access explorer comparing the observed Vinted Go / USPS parcel pickup networks against walking-optimized siting models (k-means, p-median, greedy max-coverage, and exact MILP) under real pedestrian network distances and opening-hours windows.

## GitHub Pages Structure

This repository is structured as a zero-build static site ready for **GitHub Pages** (Settings → Pages → Deploy from `main` branch `/ (root)`):

- `index.html` + `slides/` — 11-slide interactive HTML presentation (keyboard `←`/`→`/`Space`, slide overview `G`, fullscreen `F`). The **Let’s see** button on Slide 11 links directly to the interactive map (`./map/`).
- `map/` — Standalone interactive pickup access map (`index.html`, `styles.css`, `app.js`, and prebuilt `data/map-data.json` covering 1,536 scenarios and OSM basemap layers).
- `.nojekyll` — Serves static assets directly without Jekyll processing.

### Local Preview

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000/` for the presentation or `http://localhost:8000/map/` for the interactive map.

## Core Code (`code/`)

All non-plotting spatial analysis, network routing, siting optimization, and cost-accounting code lives under `code/`:

- `code/src/pick/` — Core pipeline modules (`study_area`, `network`, `sites`, `hours`, `demand`, `routing`, `access`, `metrics`, `locate`, `validate`, `costs`, `costs_final`, `platform_benefits`, `pipeline`).
- `code/scripts/` — CLI entrypoints (`run.py`, `build_map_data.py`, `costs_from_processed.py`, `run_costs_final.py`).
- `code/configs/` — Study area (`study_area.json`) and cost scenario (`cost_scenarios.json`) configurations.
- `code/data/sites/` — Tracked manual site schedules (`usps.csv`, `shop_hours.csv`).
- `code/tests/` — Unit test suite (102 `unittest` tests).

### Running Core Tests

```bash
PYTHONPATH=code/src python -m unittest discover -s code/tests -v
```
