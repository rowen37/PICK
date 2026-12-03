#!/usr/bin/env python3
"""Evaluate platform scenarios using committed, matched spatial inputs."""
import csv,hashlib,json,sys
from dataclasses import asdict
from itertools import product
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from pick.costs_final import Network,Parameters
from pick.platform_benefits import provider_bridge,PlatformScenario,evaluate_platform

def main():
    out=ROOT/'outputs/platform_benefits';out.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((ROOT/'configs/platform_scenarios.json').read_text());p=cfg['parameters'];cmp=cfg['comparison']
    source=ROOT/cfg['source']['network_inputs'];rows=list(csv.DictReader(source.open()))
    costpath=ROOT/cfg['source']['cost_configuration'];cost=json.loads(costpath.read_text())
    params=Parameters(**{k:v['value'] for k,v in cost['parameters'].items()})
    bridges=[];scenarios=[];references=[]
    for cutoff in cmp['thresholds_m']:
        def get(name):
            rr=[r for r in rows if r['network']==name and r['model']==cmp['model'] and r['window']==cmp['window'] and r['hours_policy']==cmp['hours_policy'] and int(r['threshold_m'])==cutoff]
            if len(rr)!=1:raise ValueError(f'Expected one matched row for {name}/{cutoff}')
            r=rr[0];return r,Network(name,name,int(r['sites']),float(r['coverage']),float(r['roundtrip_min']),r['window'])
        ra,a=get(cmp['current_network']);rb,b=get(cmp['proposed_network'])
        if ra['population_total']!=rb['population_total']:raise ValueError('Population denominators differ')
        if a.sites!=cmp['expected_current_sites'] or b.sites!=cmp['expected_proposed_sites']:raise ValueError('Review comparison before changing site counts')
        bridge=provider_bridge(a,b,params)
        row=dict(threshold_m=cutoff,model=cmp['model'],window=cmp['window'],current_sites=a.sites,proposed_sites=b.sites,current_coverage=a.coverage,proposed_coverage=b.coverage,current_roundtrip_min=a.roundtrip_min,proposed_roundtrip_min=b.roundtrip_min,**bridge)
        bridges.append(row)
        common=dict(existing_parcels_per_day=p['existing_parcels_per_day']['value'],horizon_days=p['horizon_days']['value'])
        for alpha in p['alpha']['values']:
            s=PlatformScenario(**common,alpha=alpha)
            references.append(dict(threshold_m=cutoff,**asdict(s),**evaluate_platform(bridge['provider_saving_per_existing_parcel'],a.sites,b.sites,s)))
        for alpha,growth,margin,setup in product(p['alpha']['values'],p['growth_fraction']['values'],p['net_margin_per_new_order']['values'],cfg['setup_scenarios']):
            s=PlatformScenario(**common,alpha=alpha,new_orders_per_day=common['existing_parcels_per_day']*growth,net_margin_per_new_order=margin,**{k:setup[k] for k in ['site_fixed_per_day','incremental_central_fixed_per_day','transition_cost_total']})
            scenarios.append(dict(threshold_m=cutoff,growth_fraction=growth,cost_regime=setup['id'],**asdict(s),**evaluate_platform(bridge['provider_saving_per_existing_parcel'],a.sites,b.sites,s)))
    def write(name,rs):
        with (out/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    write('base_bridge.csv',bridges);write('platform_scenarios.csv',scenarios);write('retention_scenarios.csv',references)
    summary={'source_commit':'dd28059','spatial_snapshot':'2026-11-30','currency':cfg['currency_label'],'network_inputs_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'cost_configuration_sha256':hashlib.sha256(costpath.read_bytes()).hexdigest(),'platform_configuration_sha256':hashlib.sha256((ROOT/'configs/platform_scenarios.json').read_bytes()).hexdigest(),'base_bridge':bridges,'no_growth_reference':references,'scenario_rows':len(scenarios),'scope':cfg['boundaries']}
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    (out/'assumptions.json').write_text(json.dumps(cfg,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'scenario_rows':len(scenarios),'bridge':bridges},indent=2))
if __name__=='__main__':main()
