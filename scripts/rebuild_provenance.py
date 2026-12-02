"""Record source/output hashes and package the five compact processed artifacts."""
from pathlib import Path
import hashlib,json,zipfile,importlib.metadata
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]

def file_info(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return {'path':str(path.relative_to(ROOT)),'bytes':path.stat().st_size,'sha256':h.hexdigest()}

def read(path):return json.loads((ROOT/path).read_text())

cfg=read('configs/study_area.json')
osm_meta=read('data/raw/osm/study_area_buffer.json')
vinted_path=sorted((ROOT/'data/raw/vinted_go').glob('*.json'))[-1]
vinted=json.loads(vinted_path.read_text())
timings=[]
for p in sorted((ROOT/'logs').glob('timings_*.json')):timings.extend(json.loads(p.read_text()))
core=[ROOT/'data/processed'/name for name in ('distances.npz','distances_index.json','demand_points.csv','sites.csv','ideal_points.csv')]
versions={}
for name in ('geopandas','pandas','numpy','networkx','osmnx','pyogrio','requests','scikit-learn','scipy','shapely','matplotlib'):
    try:versions[name]=importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:versions[name]='unavailable in provenance process'
manifest={
    'created_at_utc':datetime.now(timezone.utc).isoformat(),
    'status':'study_area, network, sites, demand, locate, distances, validate and costs completed',
    'isolation':'PICK_rebuild; original PICK published snapshot untouched',
    'original_git_commit':'1662703caaed1dfdb66b0b0502790770ab524c74',
    'python_runtime':'/opt/miniconda3/envs/geospatial/bin/python (3.14.7)',
    'packages':versions,
    'dependency_change':'Only osmnx 2.2.0 added into workspace .deps with --no-deps; original conda environment unchanged',
    'source_modules_changed':False,
    'adapters':['scripts/rebuild_prepare.py downloads/caches the original boundary and blocks plus the official public PL archive','scripts/rebuild_run.py replaces keyed Census API fetching with same-variable official PL-file P1/P5 data, and archives OPA request/response bodies','scripts/rebuild_summaries.py computes weighted means directly from the full rebuilt matrix'],
    'census_fallback':{'api_response':'HTTP 200 HTML Missing Key; no key used','join':'Geographic summary level 750; geography LOGRECNO joins file01 P1_001 and file03 P5_001/P5_008; Philadelphia block GEOIDs','documentation':'https://www2.census.gov/programs-surveys/decennial/2020/technical-documentation/complete-tech-docs/summary-file/2020Census_PL94_171Redistricting_StatesTechDoc_English.pdf','population_validation':'399 selected blocks, zero TIGERweb POP100 vs PL P1 mismatches'},
    'sources':[
        {'name':'Study boundary','url':cfg['study_area']['source'],'query':{'where':"UPPER(organization) = UPPER('UNIVERSITY CITY DISTRICT')",'outFields':'*','f':'geojson'},'saved':'data/raw/census/boundary.geojson'},
        {'name':'2020 block geometries','url':'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Census2020/MapServer/10/query','query_scope':'2020 Census blocks intersecting the 800 m network buffer bounding box; state 42 county 101','saved':'data/raw/census/blocks.geojson'},
        {'name':'2020 P1/P5 population','url':'https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/Pennsylvania/pa2020.pl.zip','saved':'data/raw/census/pa2020.pl.zip'},
        {'name':'Streets and commercial POIs','url':osm_meta['api'],'fetched_at':osm_meta['fetched_at'],'attribution':osm_meta['attribution'],'successful_tile_bounds':osm_meta['tiles'],'saved':'data/raw/osm/study_area_buffer.osm'},
        {'name':'Residential properties','url':'https://phl.carto.com/api/v2/sql','method':'POST','requests':['data/raw/opa/properties_request.txt','data/raw/opa/count_request.txt'],'responses':['data/raw/opa/properties_response.json','data/raw/opa/count_response.json'],'repeat_identity_check':'logs/demand_archive_identity.json'},
        {'name':'Vinted Go public locator','url':cfg['vinted_go']['url'],'base_params':cfg['vinted_go']['params'],'query_scope':'bounds of the configured network area, followed by selected_point detail requests','selected_point_ids':[p['id'] for p in vinted['points']],'fetched_at':vinted['fetched_at'],'saved':str(vinted_path.relative_to(ROOT))},
        {'name':'USPS bootstrap baseline','source':'Original repository data/sites/usps.csv, copied unchanged','limitation':'Unverified baseline retaining two known UPS Store rows; no new manual service verification'},
    ],
    'facts':{key:read(f'data/processed/{key}_summary.json') for key in ('study_area','network','demand','distances')},
    'refreshed_spatial_summary':read('outputs/rebuild/summary.json'),
    'live_site_changes':read('logs/live_site_changes.json'),
    'validation':{'reference_pairs_reachable':110,'largest_absolute_difference_m_reported':0.0,'all_within_1cm':True,'cutoff_cases':20,'all_beyond_cutoff_agree':True,'report':'outputs/validation/report.md','limitations':'Sampled routing verification; not a census of all matrix cells'},
    'timings_seconds':timings,
    'raw_artifacts':[file_info(p) for p in sorted((ROOT/'data/raw').rglob('*')) if p.is_file()],
    'processed_core':[file_info(p) for p in core],
    'source_code_and_configuration':[file_info(p) for folder in ('src/pick','configs') for p in sorted((ROOT/folder).glob('*')) if p.suffix in ('.py','.json')],
    'rebuild_scripts':[file_info(p) for p in sorted((ROOT/'scripts').glob('rebuild_*.py'))],
    'evidence_files':[file_info(ROOT/p) for p in ('logs/supplied_source_comparison.json','logs/live_site_changes.json','logs/demand_archive_identity.json','docs/REBUILD_README.txt','outputs/rebuild/network_inputs_recomputed.csv','outputs/rebuild/historical_comparison.csv','outputs/validation/report.md','outputs/validation/reference_check.csv','outputs/costs/pickup_scenarios.csv')],
    'commands':['python scripts/rebuild_prepare.py','python scripts/rebuild_run.py study_area network sites demand locate distances validate costs','python scripts/rebuild_summaries.py','python scripts/rebuild_provenance.py'],
    'local_environment_prefix':'MPLCONFIGDIR="$PWD/.mpl-cache" XDG_CACHE_HOME="$PWD/.cache" PYTHONPATH="$PWD/.deps:$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1',
    'excluded':'No compare stage, no keys, no live-user account access, no changes to historical main outputs',
}
provenance=ROOT/'logs/rebuild_provenance.json'
provenance.write_text(json.dumps(manifest,indent=2)+'\n')
out=ROOT/'outputs/rebuild';out.mkdir(parents=True,exist_ok=True)
archive=out/'PICK_processed_rebuild.zip'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in [*core,ROOT/'docs/REBUILD_README.txt',provenance]:z.write(p,str(p.relative_to(ROOT)))
archive_info=file_info(archive)
archive_info['contains']='Five core processed files plus readme and full-source provenance; no raw downloads, graph, dependencies or secrets.'
(out/'bundle_manifest.json').write_text(json.dumps(archive_info,indent=2)+'\n')
print(json.dumps(archive_info,indent=2))
