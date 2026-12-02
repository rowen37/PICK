"""Run original PICK stages with cached public Census PL-file input in place of its keyed API.

The original spatial/allocation code is unchanged. The official 2020 PL file
contains the same P1/P5 values, joined through LOGRECNO and block GEOID.
"""
from pathlib import Path
import csv,json,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import geopandas as gpd
import pandas as pd
from pick import config,pipeline,study_area


def public_pl_counts():
    target=ROOT/'data/raw/census/group_quarters.csv'
    if target.exists():return pd.read_csv(target,dtype={'GEOID':str})
    mapping={}; records={}
    with zipfile.ZipFile(ROOT/'data/raw/census/pa2020.pl.zip') as z:
        with z.open('pageo2020.pl') as f:
            for line in f:
                row=line.decode().rstrip('\n').split('|')
                if row[2]=='750' and row[9].startswith('42101'):
                    mapping[row[7]]=row[9]
        for filename in ('pa000012020.pl','pa000032020.pl'):
            with z.open(filename) as f:
                for line in f:
                    row=line.decode().rstrip('\n').split('|')
                    if row[4] not in mapping:continue
                    geoid=mapping[row[4]]
                    record=records.setdefault(geoid,{'GEOID':geoid})
                    if filename=='pa000012020.pl':record['population_check']=int(row[5])
                    else:
                        record['group_quarters']=int(row[5])
                        record['student_housing']=int(row[12])
    frame=pd.DataFrame(records.values()).sort_values('GEOID')
    assert not frame.isna().any().any()
    assert (frame['student_housing']<=frame['group_quarters']).all()
    assert (frame['group_quarters']<=frame['population_check']).all()
    frame.to_csv(target,index=False)
    config.note(f'Public PL P1/P5 table: {len(frame)} Philadelphia blocks; population {frame.population_check.sum()}')
    return frame


def counts_adapter(cfg,session,geoids):
    frame=public_pl_counts()
    tracts={g[5:11] for g in geoids}
    return frame[frame['GEOID'].str.slice(5,11).isin(tracts)].copy()


cfg=config.load_config();config.ensure_dirs(cfg)
session=config.make_session(cfg['user_agent'])
def archive_opa_response(response,*args,**kwargs):
    if response.request.url.startswith('https://phl.carto.com/api/v2/sql'):
        folder=ROOT/'data/raw/opa';folder.mkdir(parents=True,exist_ok=True)
        body=response.request.body
        body=body.decode() if isinstance(body,bytes) else str(body or '')
        kind='properties' if 'GeoJSON' in body else 'count'
        (folder/(kind+'_response.json')).write_bytes(response.content)
        (folder/(kind+'_request.txt')).write_text(body)
    return response
session.hooks['response'].append(archive_opa_response)
steps=sys.argv[1:]
if not steps:raise SystemExit('Specify pipeline stages')
if 'study_area' in steps:
    study_area.fetch_boundary=lambda cfg,session:gpd.read_file(ROOT/'data/raw/census/boundary.geojson').to_crs(cfg['crs'])
    study_area.fetch_blocks=lambda cfg,session,bounds:gpd.read_file(ROOT/'data/raw/census/blocks.geojson')
    study_area.fetch_group_quarters=counts_adapter
timings=[]
for step in steps:
    started=time.time()
    try:
        pipeline.run_step(step,cfg,session,False)
    except Exception:
        timings.append({'stage':step,'started_unix':started,'elapsed_seconds':time.time()-started,'status':'failed'})
        (ROOT/'logs'/('timings_'+'_'.join(steps)+'.json')).write_text(json.dumps(timings,indent=2)+'\n')
        raise
    timings.append({'stage':step,'started_unix':started,'elapsed_seconds':time.time()-started,'status':'complete'})
    (ROOT/'logs'/('timings_'+'_'.join(steps)+'.json')).write_text(json.dumps(timings,indent=2)+'\n')
