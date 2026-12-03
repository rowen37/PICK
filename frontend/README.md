# PICK interactive map

This is a dependency-free interactive frontend generated from the repository's real study outputs.

```bash
python3 frontend/build_map_data.py
python3 -m http.server 4173 --directory frontend
```

Open <http://127.0.0.1:4173>. The explorer supports scenario, population model, walking threshold, opening-window, and site-count controls; drag/scroll map navigation; linked metrics; block/site tooltips; and a grouped Layers panel.

The selectable analysis layers are coverage, active pickup sites, demand points, and the study boundary. Selectable context layers contain the complete OSM street/path network, building footprints, and classified land-use polygons within the study-area buffer.

The generated `frontend/data/map-data.json` is derived from `data/raw/osm/study_area_buffer.osm`, `data/processed/`, `outputs/locate/`, and the precomputed distance matrix. It is clipped to the University City study area plus a 900 m buffer, rather than all of Philadelphia. Re-run the builder after regenerating pipeline outputs.
