"""Export current population-weighted spatial cost inputs directly from rebuilt distances."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import numpy as np
import pandas as pd
from pick import access,config,locate
cfg=config.load_config();processed=cfg['paths']['processed']
sites=pd.read_csv(processed/'sites.csv')
demand=pd.read_csv(processed/'demand_points.csv')
points=demand[demand.model=='parcel']
matrix=access.Distances.load(processed)
ideal=pd.read_csv(processed/'ideal_points.csv')
networks={};windows={}
labels={'usps':'USPS/UPS bootstrap baseline (unverified)','vinted_go':'Refreshed observed Vinted Go','candidate_shops':'All candidate shops','usps+vinted_go':'USPS/UPS bootstrap + refreshed Vinted Go (baseline unverified)','kmeans_snapped_k_ref':'K-means shops at refreshed observed network size'}
for name,source in [('usps','usps'),('vinted_go','vinted'),('candidate_shops','shop')]:
    networks[name]=access.available_sites(sites,source);windows[name]='any time'
    for w in cfg['time_windows']:
        key=f'{name}@{w["id"]}'
        networks[key]=access.available_sites(sites,source,w['id']);windows[key]=w['id']
networks['usps+vinted_go']=networks['usps']+networks['vinted_go'];windows['usps+vinted_go']='any time'
k=len(networks['vinted_go'])
networks['kmeans_snapped_k_ref']=locate.snapped_shops(ideal,'parcel',k);windows['kmeans_snapped_k_ref']='any time'
rows=[];weights=points.weight.to_numpy();total=float(weights.sum())
for name,ids in networks.items():
    nearest=matrix.nearest(ids,points.point_id.tolist())
    row={'network':name,'label':f'{labels[name.split("@")[0]]} ({len(ids)} sites)','sites':len(ids),'window':windows[name],'population_model':'parcel','population_total':total}
    if name=='kmeans_snapped_k_ref':
        row['label']=f'K-means ({k} centers, {len(ids)} distinct shops)'
        row['nominal_k']=k
    for threshold in (200,400,800):
        mask=np.isfinite(nearest)&(nearest<=threshold)
        row['coverage' if threshold==800 else f'coverage_{threshold}']=float(weights[mask].sum()/total)
        row['roundtrip_min' if threshold==800 else f'roundtrip_min_{threshold}']=float(np.average(2*nearest[mask]/(1.2*60),weights=weights[mask])) if mask.any() else None
    row['source_quality']='recomputed_from_full_distance_matrix'
    if 'usps' in name:row['source_quality']+=';unverified_mixed_baseline'
    rows.append(row)
out=ROOT/'outputs/rebuild';out.mkdir(parents=True,exist_ok=True)
pd.DataFrame(rows).to_csv(out/'network_inputs_recomputed.csv',index=False)
historical=ROOT.parent/'PICK/outputs/costs_final/network_inputs.csv'
if historical.exists():
    old=pd.read_csv(historical)
    comparison=pd.DataFrame(rows).merge(old[['network','sites','coverage','roundtrip_min']],on='network',suffixes=('_refreshed','_historical'))
    comparison['coverage_change_pp']=100*(comparison['coverage_refreshed']-comparison['coverage_historical'])
    comparison['roundtrip_change_min']=comparison['roundtrip_min_refreshed']-comparison['roundtrip_min_historical']
    comparison.to_csv(out/'historical_comparison.csv',index=False)
summary={'refreshed_vinted_active':len(networks['vinted_go']),'refreshed_kmeans_k_ref':k,'refreshed_kmeans_distinct_shops':len(networks['kmeans_snapped_k_ref']),'rows':len(rows),'matrix_shape':list(matrix.matrix.shape),'cutoff_m':json.loads((processed/'distances_index.json').read_text())['cutoff_m'],'population_total':total,'historical_comparison_note':'Historical inputs are a different site-status snapshot. Refreshed k_ref follows 18 active Vinted sites, rather than the historical 17; snapping 18 centers yields 16 distinct shops. Do not present this as an equal-site-count comparison.'}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
