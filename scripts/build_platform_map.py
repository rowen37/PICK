#!/usr/bin/env python3
"""Draw the exact matched current/proposed site sets. Requires original GIS inputs."""
import argparse,csv,hashlib,json
from pathlib import Path
import geopandas as gpd
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
ROOT=Path(__file__).resolve().parents[1]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--processed',type=Path,default=ROOT/'data/processed');ap.add_argument('--out',type=Path,default=ROOT/'outputs/platform_benefits');args=ap.parse_args()
    out=args.out;figs=out/'figures';figs.mkdir(parents=True,exist_ok=True)
    inp=ROOT/'outputs/costs_recomputed/network_inputs.csv';rs=list(csv.DictReader(inp.open()))
    chosen=[next(r for r in rs if r['network']==n and r['model']=='parcel' and r['window']=='any time' and r['hours_policy']=='not_applied' and int(r['threshold_m'])==800) for n in ['vinted_go','p_median_k_ref']]
    sites=pd.read_csv(args.processed/'sites.csv').set_index('site_id');area=gpd.read_file(args.processed/'study_area.gpkg',layer='boundary').to_crs(26918)
    roads=gpd.read_file(args.processed/'network_walk.gpkg',layer='edges').to_crs(26918)
    sets=[];selected=[]
    for r in chosen:
        ids=json.loads(r['selected_sites'])
        if len(ids)!=18 or len(set(ids))!=18:raise ValueError('Expected 18 unique sites')
        frame=sites.loc[ids].copy()
        g=gpd.GeoDataFrame(frame,geometry=gpd.points_from_xy(frame.x,frame.y),crs=26918)
        sets.append(g)
        selected.extend({'network':r['network'],'site_id':idx,'lon':row['lon'],'lat':row['lat'],'name':str(row.get('name',''))} for idx,row in frame.iterrows())
    union=gpd.GeoSeries(list(area.geometry)+[g.geometry.union_all() for g in sets],crs=26918)
    x0,y0,x1,y1=union.total_bounds;pad=200
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11})
    fig,axs=plt.subplots(1,2,figsize=(14,5.1),layout='constrained',facecolor='#F6F8F9')
    for ax,g,title,col in zip(axs,sets,['Existing Vinted network (18)','Distance-selected shops (18)'],['#B96A36','#087F8C']):
        ax.set_facecolor('#F6F8F9');area.plot(ax=ax,color='#E4EDF0',edgecolor='#183444',linewidth=1.0,zorder=1)
        roads.plot(ax=ax,color='#C7D2D8',linewidth=.22,zorder=2)
        g.plot(ax=ax,color=col,edgecolor='white',linewidth=.65,markersize=40,zorder=4)
        ax.set_xlim(x0-pad,x1+pad);ax.set_ylim(y0-pad,y1+pad);ax.set_aspect('equal');ax.set_axis_off();ax.set_title(title,loc='left',fontweight='bold',fontsize=15,color='#183444',pad=12)
        sx=x0+80;sy=y0-80
        ax.plot([sx,sx+500],[sy,sy],color='#183444',lw=2);ax.text(sx+250,sy+70,'500 m',ha='center',fontsize=8,color='#183444')
        ax.annotate('N',xy=(.96,.94),xytext=(.96,.81),xycoords='axes fraction',ha='center',fontsize=10,arrowprops={'arrowstyle':'->','color':'#183444'},color='#183444')
    fig.legend(handles=[Line2D([0],[0],color='#183444',lw=1,label='University City study boundary'),Line2D([0],[0],color='#C7D2D8',lw=2,label='OSM walk network'),Line2D([0],[0],marker='o',color='none',markerfacecolor='#087F8C',markeredgecolor='white',label='Pickup location')],loc='outside lower center',ncols=3,frameon=False,fontsize=9)
    fig.savefig(figs/'01_network_map.png',dpi=200,bbox_inches='tight');plt.close(fig)
    pd.DataFrame(selected).to_csv(out/'map_sites.csv',index=False)
    def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    provenance={'crs':'EPSG:26918','snapshot':'2026-11-30','selection_input':str(inp.relative_to(ROOT)),'selection_sha256':digest(inp),'population_model':'parcel','window':'any time','threshold_m':800,'counts':[len(g) for g in sets],'sources':{p.name:digest(p) for p in [args.processed/'sites.csv',args.processed/'study_area.gpkg',args.processed/'network_walk.gpkg']},'note':'Map shows exact point sets, not coverage polygons. Same extent in both panels. Source inputs: Census, Philadelphia OPA, University City boundary, OpenStreetMap contributors and archived public Vinted locator.'}
    (out/'map_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n');print('Map: '+str(figs/'01_network_map.png'))
if __name__=='__main__':main()
