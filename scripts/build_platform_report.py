#!/usr/bin/env python3
"""Build a two-page platform-benefit brief, prose and a standalone calculator."""
from __future__ import annotations
import csv, html, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from pick.costs_final import Network,Parameters
from pick.platform_benefits import provider_bridge,PlatformScenario,evaluate_platform
OUT=ROOT/'outputs/platform_benefits'

def inputs():
    rows=list(csv.DictReader((ROOT/'outputs/costs_recomputed/network_inputs.csv').open()))
    config=json.loads((ROOT/'configs/cost_scenarios.json').read_text())
    params=Parameters(**{k:v['value'] for k,v in config['parameters'].items()})
    pairs={}
    for cutoff in [400,800]:
        def choose(name):
            r=[r for r in rows if r['network']==name and r['model']=='parcel' and r['window']=='any time' and r['hours_policy']=='not_applied' and int(r['threshold_m'])==cutoff]
            if len(r)!=1:raise ValueError('Expected one comparable network row')
            r=r[0]
            return Network(name,name,int(r['sites']),float(r['coverage']),float(r['roundtrip_min']))
        a,b=choose('vinted_go'),choose('p_median_k_ref')
        pairs[cutoff]={'a':a,'b':b,'bridge':provider_bridge(a,b,params)}
    return pairs

def money(x):return f'${x:,.2f}'
def main():
    OUT.mkdir(exist_ok=True,parents=True)
    pairs=inputs();z=pairs[800];bridge=z['bridge'];a,b=z['a'],z['b']
    def calc(alpha=.5,new=0,margin=0,fixed=0,setup=0):
        return evaluate_platform(bridge['provider_saving_per_existing_parcel'],a.sites,b.sites,PlatformScenario(alpha=alpha,new_orders_per_day=new,net_margin_per_new_order=margin,incremental_central_fixed_per_day=fixed,transition_cost_total=setup))
    half=calc();full=calc(1);growth=calc(.5,50,.5);net=calc(.5,50,.5,0,10000)
    diff=bridge['provider_saving_per_100'];pct=100*diff/bridge['current_provider_cost_per_100']
    table='\n'.join(f"| {c} m | {r['a'].coverage:.1%} | {r['b'].coverage:.1%} | {money(r['bridge']['current_provider_cost_per_100'])} | {money(r['bridge']['proposed_provider_cost_per_100'])} | {money(r['bridge']['provider_saving_per_100'])} |" for c,r in pairs.items())
    report=f'''# Platform benefits of better pickup locations

Updated 2 December 2026. Spatial snapshot: 30 November 2026. Money: 2023 benchmark USD.

## What changes in this update

The earlier report distinguishes provider expense from resident time and resource costs. This extension asks a separate business question: **how much of the benefit from replacing the existing layout with a different layout can the platform retain, after new costs?** It keeps current parcel demand separate from genuinely new platform orders.

## 1. Same number of sites, different locations

![Existing and proposed networks](figures/01_network_map.png)

The comparison uses {a.sites} observed Vinted points and {b.sites} candidate shops selected using population-weighted walking distances. At 800 m, coverage is {a.coverage:.1%} versus {b.coverage:.1%}. Mean round-trip walking among the separately covered populations is {a.roundtrip_min:.2f} versus {b.roundtrip_min:.2f} minutes. These means do not measure a before/after saving for the same residents. Shops remain hypothetical partners; capacity and willingness are unverified. Selection improves a walking-access objective, not a platform-profit objective.

## 2. Isolate the gain from siting

The monetary comparison holds 100 hypothetical existing parcels fixed, assigns demand in proportion to population, and assumes all eligible demand adopts pickup. Uncovered demand retains doorstep delivery. The baseline is the **existing pickup network**, not all-doorstep delivery.

| One-way cutoff | Existing coverage | Proposed coverage | Existing provider cost / 100 | Proposed provider cost / 100 | Additional siting saving / 100 |
|---|---:|---:|---:|---:|---:|
{table}

At 800 m, siting alone saves {money(diff)} per 100 existing parcels, or {pct:.1f}% of modeled provider expense. The separate all-doorstep benchmark is $94.90 per 100: its difference from $73.81 is the combined effect of delivery mode and location, not the siting effect alone. A lower 400 m cutoff serves fewer parcels by pickup, so its larger incremental improvement should not be read as a universally better cutoff.

Provider expense combines carrier service labor and partner-shop payments. It is not Vinted's audited operating cost. Resident time savings are not platform revenue. Driving routes, failures, storage capacity and actual contract rates remain outside this estimate.

## 3. Platform contribution after new costs

For an evaluation period T, the extension calculates:

**Incremental platform benefit = retained savings on existing parcels + contribution from genuinely new orders - incremental recurring costs - one-time transition cost.**

- Retained savings = existing parcels/day x saving per existing parcel x retained share x T.
- New-order contribution = genuinely additional orders/day x net contribution per new order x T. The contribution already deducts all variable costs of those new orders, including delivery and shop fees. The existing-parcel saving is not applied again to those orders.
- Incremental recurring costs = [(proposed sites - existing sites) x assumed per-site daily fixed cost + added central daily overhead] x T.
- Transition cost = explicit total spending on opening, equipment, relocation, exit and changeover. Existing sunk costs are not charged again. Equal site counts do not imply a cost-free transition.

Retained share is the portion of modeled service savings that reaches the platform through its contracts and actual cost realization. It is not inferred from walking distance. The 0%, 50% and 100% cases describe possible ownership of savings; none is an estimate of Vinted's share.

### Illustrative annual scale, without order growth

Existing volume = 1,000 parcels/day, period = 365 operating days, 800 m cutoff. Fixed overhead and transition spending are excluded in this table, not asserted absent.

| Retained share | Additional platform contribution before new fixed/transition costs |
|---|---:|
| 0% | $0.00 |
| 50% | {money(half['operating_headroom_total'])} |
| 100% | {money(full['operating_headroom_total'])} |

The 50% case can fund at most {money(half['operating_headroom_total'])} of total additional costs over that illustrative year before the incremental result becomes negative. It is a budget ceiling, not a forecast of annual profit. The annualization assumes savings scale linearly, with constant service times and carrier batches; it does not establish additional operational capacity.

### Optional growth and transition illustration

Assume 50 genuinely new orders/day, each contributing $0.50 after all per-order costs. Those are illustrative choices, not estimated adoption or a public Vinted fee. With a 50% retained share, annual operating headroom becomes {money(growth['operating_headroom_total'])}. If total one-time transition cost is $10,000 and added recurring overhead is zero, first-year incremental benefit is {money(net['net_incremental_benefit_total'])}. Change these values in Platform_Explorer.html or configs/platform_scenarios.json.

Do not count parcels shifted from doorstep to pickup as new orders. Do not equate newly covered residents with new customers. The same 18-site comparison has no automatic saving from operating fewer sites; historical 17-site reverse-k results are not mixed into it.

## 4. Data and implementation

- Spatial inputs: outputs/costs_recomputed/network_inputs.csv. The map uses the exact selected_sites identifiers for the parcel population model, any-time network and 800 m cutoff. Sources are the archived public Vinted locator, OSM, Census and Philadelphia OPA inputs; map_provenance.json records files and hashes.
- Service assumptions: configs/cost_scenarios.json. Carrier wage: BLS Philadelphia May 2023, $28.47/hour. Doorstep service: 2 minutes/parcel; pickup stop: 5 minutes shared across 10 parcels; shop payment: $0.50 per parcel equivalent. Service minutes, batch size and payment are illustrative.
- Business assumptions: configs/platform_scenarios.json. Order volume, retained share, contribution margin, transition cost and overhead are scenarios, not observations. All monetary inputs must use a consistent price basis.
- Calculations: src/pick/platform_benefits.py and scripts/run_platform_benefits.py. CSVs and summary.json preserve exact values; the PDF uses rounded display values.
- This extension adds an evaluation account. It does not re-optimize locations for profit, forecast demand, solve driving routes or estimate a discounted NPV/IRR.

## Sources

[Original cost computation](https://github.com/rowen37/PICK/blob/dd28059/src/pick/costs_final.py) and [recomputed spatial inputs](https://github.com/rowen37/PICK/blob/dd28059/outputs/costs_recomputed/network_inputs.csv).
[BLS wage benchmark](https://www.bls.gov/oes/2023/may/oes_37980.htm).
[Vinted Go U.S. partner terms](https://vintedgo.com/en/become-a-partner?country=us&region=usa) describe per-scan compensation, supplied equipment, capacity and volume-dependent driver visits. They do not verify the model's assumed $0.50 per completed parcel or the platform's margin.
'''
    (OUT/'PLATFORM_REPORT.md').write_text(report)
    section=f'''# Platform benefits of siting optimization

We extend the cost analysis to distinguish service-provider savings from incremental platform benefit. The current comparison holds the number of locations at 18 and compares the observed Vinted network with candidate shops selected by population-weighted walking distances. At an 800 m one-way cutoff, coverage increases from {a.coverage:.1%} to {b.coverage:.1%}. Under full eligible uptake and the reference service assumptions, provider expense declines from {money(bridge['current_provider_cost_per_100'])} to {money(bridge['proposed_provider_cost_per_100'])} per 100 existing parcels. The incremental saving attributable to the location change is therefore {money(diff)} per 100 parcels ({pct:.1f}%), rather than the full difference relative to all-doorstep delivery.

Platform benefit depends on who retains those service savings. We model retained savings on existing parcels plus the net contribution of genuinely additional platform orders, less incremental site/network overhead and one-time transition costs. New-order contribution already deducts the variable costs of those new orders, preventing double counting. Resident time savings and parcels shifted from doorstep to pickup are not new platform revenue.

For illustration only, 1,000 existing parcels per day over 365 operating days generate {money(half['operating_headroom_total'])} of annual platform contribution if the platform retains 50% of the modeled service saving, before new fixed or transition costs and with no order growth. Retention of 0% and 100% gives $0 and {money(full['operating_headroom_total'])}. This is a conditional budget for additional costs, not a profit forecast. Volume, adoption, contract pass-through, margins and transition spending require operational evidence. The analysis keeps the spatial snapshot, price basis and service assumptions consistent, and does not infer vehicle-route savings or recommend closing sites that serve residents outside the study area.
'''
    (OUT/'COST_SECTION.md').write_text(section)
    build_pdf(pairs,half,full,growth,net)
    build_html(pairs)
    print('Built platform report, 2-page PDF, cost section and calculator')

def build_pdf(pairs,half,full,growth,net):
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph
    from reportlab.lib.utils import ImageReader
    out=OUT/'PICK_Platform_Benefits_2pages.pdf'
    c=canvas.Canvas(str(out),pagesize=(960,540));c.setTitle('PICK: Platform Benefits of Siting Optimization')
    navy='#183444';teal='#087F8C';orange='#B96A36';gray='#546773';paper='#F6F8F9'
    def text(t,x,y,size=13,color=navy,bold=False):
        c.setFillColor(HexColor(color));c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.drawString(x,y,t)
    def para(t,x,top,w,size=12,color=gray,leading=None):
        p=Paragraph(t,ParagraphStyle('p',fontName='Helvetica',fontSize=size,leading=leading or size*1.35,textColor=HexColor(color)))
        _,h=p.wrap(w,500);p.drawOn(c,x,top-h);return h
    def base(title,num,sub):
        c.setFillColor(HexColor(paper));c.rect(0,0,960,540,fill=1,stroke=0)
        text('PICK  /  UNIVERSITY CITY',36,513,10,teal,True);text(f'{num:02}',904,513,10,teal,True)
        text(title,36,474,29,navy,True);text(sub,36,448,12,gray)
    z=pairs[800];a,b=z['a'],z['b'];br=z['bridge']
    base('Same 18 sites, better walking access',1,'Existing pickup network and candidate-shop layout using the same residential population model')
    m=OUT/'figures/01_network_map.png'
    if not m.exists():raise FileNotFoundError('Generate map before rendering report')
    c.drawImage(ImageReader(str(m)),34,115,width=892,height=322,preserveAspectRatio=True,anchor='c',mask='auto')
    text(f'800 m coverage: {a.coverage:.1%} to {b.coverage:.1%}',38,82,21,teal,True)
    text(f'Mean round trip: {a.roundtrip_min:.2f} to {b.roundtrip_min:.2f} min',490,82,21,teal,True)
    para('The walking means describe each network\'s covered residents, not the same people before and after. Candidate shops are hypothetical partners. Map points do not represent circular walking service areas.',38,61,885,10)
    text('Sources: archived Vinted locator, OSM, Census and Philadelphia OPA. Snapshot: 30 Nov 2026. Details in PLATFORM_REPORT.md.',38,17,8,gray)
    c.showPage()
    base('What can the platform gain?',2,'Separate the benefit of better locations from the benefit of switching delivery mode')
    text('SERVICE COST / 100 EXISTING PARCELS',38,408,11,teal,True)
    values=[('All doorstep',94.9,gray),('Existing 18',br['current_provider_cost_per_100'],orange),('Selected 18',br['proposed_provider_cost_per_100'],teal)]
    for i,(label,v,color) in enumerate(values):
        y=373-i*53;text(label,38,y,13,navy,True)
        c.setFillColor(HexColor(color));c.rect(165,y-6,250*v/100,23,fill=1,stroke=0)
        text(money(v),425,y,14,navy,True)
    text(f"Siting benefit: {money(br['provider_saving_per_100'])} / 100",38,232,21,teal,True)
    para('800 m cutoff, full eligible uptake. This is modeled provider expense, not verified platform profit.',38,210,435,11)
    text('PLATFORM RETENTION SCENARIOS',527,408,11,teal,True)
    para('Illustrative scale: 1,000 existing parcels/day for 365 days. No order growth or new fixed/transition costs.',527,388,390,12)
    for i,(label,value) in enumerate([('0% retained',0),('50% retained',half['operating_headroom_total']),('100% retained',full['operating_headroom_total'])]):
        y=325-i*39;text(label,527,y,14,navy);text(money(value),753,y,19,teal,True)
    para('Annual contribution before additional costs. The 50% case supports at most '+money(half['operating_headroom_total'])+' of extra spending before the gain disappears.',527,211,390,11)
    c.setStrokeColor(HexColor('#C9D5DC'));c.line(38,159,920,159)
    text('Incremental platform benefit',38,136,16,navy,True)
    para('Retained savings on existing parcels + net contribution from genuinely new orders<br/>- added recurring costs - one-time opening or relocation costs',38,122,873,13,navy)
    para('Example only: 50 new orders/day at $0.50 net contribution, 50% retained savings, and $10,000 one-time transition spending gives '+money(net['net_incremental_benefit_total'])+' first-year gain, with no added recurring overhead. These inputs are scenarios, not Vinted measurements.',38,77,880,10)
    text('2023 benchmark USD. Residents\' time is not platform revenue. No driving-route savings or discounted investment returns are estimated.',38,17,8,gray)
    c.save()

def build_html(pairs):
    payload={str(k):{'saving':v['bridge']['provider_saving_per_existing_parcel'],'current':v['bridge']['current_provider_cost_per_100'],'proposed':v['bridge']['proposed_provider_cost_per_100'],'coverage0':v['a'].coverage,'coverage1':v['b'].coverage} for k,v in pairs.items()}
    template=(ROOT/'scripts/platform_explorer_template.html').read_text()
    (OUT/'Platform_Explorer.html').write_text(template.replace('__NETWORK_DATA__',json.dumps(payload)))

if __name__=='__main__':main()
