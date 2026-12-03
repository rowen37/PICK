# Presentation Chart Data (`outputs/ppt_data/`)

Generated from real processed PICK data by `scripts/prepare_ppt_chart_data.py`.
All GeoJSON / GeoPackage files are exported in WGS84 (`EPSG:4326`); CSV point files include both `EPSG:26918` (`x`, `y`) and WGS84 (`lon`, `lat`).

| Figure (Speaking Order) | Files | What It Plots |
| --- | --- | --- |
| **Fig 1 — Demand Placement Map** | `fig1_blocks.geojson`, `fig1_demand_points.csv`, `fig1_model_comparison.csv`, `fig1_demand_summary.json` | 399 Census blocks vs. 6,451 OPA residential buildings (77.2% on parcels, 19.8% dorms isolated, total 53,323) + block vs. parcel coverage check |
| **Fig 2 — Study Area Base Map** | `fig2_boundaries.geojson`, `fig2_walk_edges.gpkg`, `fig2_sites.csv`, `fig2_network_summary.json` | UCD boundary & 800 m buffer, 698.8 km walk network (sidewalks, crossings, streets), 17 active Vinted points & 68 OSM candidate shops |
| **Fig 3 — Routing Check & Detours** | `fig3_reference_check.csv`, `fig3_detour_distribution.csv`, `fig3_aldi_detour_route.geojson` | 110-pair 0.000 m split-edge validation, ~19.5k real detour ratios (median 1.33x), and the Aldi 109 m vs. 518 m (4.74x) actual path |
| **Fig 4 — Siting Coverage Curve** | `fig4_curves.csv`, `fig4_random_band_999.csv`, `fig4_same_k_benchmarks.csv`, `fig4_knees.csv`, `fig4_stability.csv` | k=1..20 curves for 4 siting models, 999-draw random band (mean, sd, p05/p95), full k=17 & in-boundary k=7 benchmarks, knees (k*=10–12), seeds 41/42/43 stability |
| **Fig 5 — Observed vs. Optimized Map** | `fig5_sites_comparison.csv`, `fig5_block_comparison.geojson`, `fig5_service_streets_400m.geojson` | 17 active Vinted Go points vs. 17 model-picked shops (0/17 overlap), per-block 400 m coverage gain map, and true 400 m street walksheds |
