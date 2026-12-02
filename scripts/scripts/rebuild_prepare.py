"""Fetch original study boundary/blocks and cache them before P5 enrichment."""
from pathlib import Path
import sys,json,time,hashlib
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import geopandas as gpd
from pick import config,study_area
cfg=config.load_config();config.ensure_dirs(cfg)
session=config.make_session(cfg['user_agent'])
t=time.monotonic()
boundary=study_area.fetch_boundary(cfg,session)
area=gpd.GeoDataFrame({'name':[cfg['study_area']['name']]},geometry=[boundary.geometry.union_all().buffer(cfg['network_buffer_m'])],crs=cfg['crs'])
raw=cfg['paths']['raw']/'census';raw.mkdir(parents=True,exist_ok=True)
archive=raw/'pa2020.pl.zip'
if not archive.exists():
    url='https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/Pennsylvania/pa2020.pl.zip'
    started=time.monotonic()
    response=session.get(url,timeout=180)
    response.raise_for_status()
    temporary=archive.with_suffix('.zip.part')
    temporary.write_bytes(response.content);temporary.replace(archive)
    (raw/'download.json').write_text(json.dumps({'url':url,'bytes':archive.stat().st_size,'elapsed_seconds':time.monotonic()-started,'fetched_at_utc':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()},indent=2)+'\n')
boundary.to_file(raw/'boundary.geojson',driver='GeoJSON')
area.to_file(raw/'network_area.geojson',driver='GeoJSON')
blocks=study_area.fetch_blocks(cfg,session,area.to_crs(4326).total_bounds)
blocks.to_file(raw/'blocks.geojson',driver='GeoJSON')
partial=cfg['paths']['processed']/'study_area.gpkg'
boundary.to_file(partial,layer='boundary',driver='GPKG',engine='pyogrio')
area.to_file(partial,layer='network_area',driver='GPKG',engine='pyogrio')
meta={'elapsed_seconds':time.monotonic()-t,'blocks_downloaded':len(blocks),'status':'Boundary and network area ready; full study_area step awaits P5 enrichment.'}
(ROOT/'logs'/'prepare.json').write_text(json.dumps(meta,indent=2)+'\n')
print(json.dumps(meta,indent=2),flush=True)
