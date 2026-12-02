#!/usr/bin/env python3
"""Publish the independently recomputed cost results, separate from the old snapshot."""
from __future__ import annotations
import csv
from dataclasses import replace
import html
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from pick.costs_final import Network, Parameters, evaluate, break_even
OUT=ROOT/"outputs/costs_recomputed"
KEYS=["vinted_go","p_median_k_ref","kmeans_snapped_k_ref","candidate_shops"]
SHORT={"vinted_go":"Observed Vinted","p_median_k_ref":"Walking-distance shops","kmeans_snapped_k_ref":"Snapped k-means","candidate_shops":"All candidate shops"}

def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
    with (OUT/"network_inputs.csv").open() as f: rows=list(csv.DictReader(f))
    prov=json.loads((OUT/"provenance.json").read_text())
    config=json.loads((ROOT/"configs/cost_scenarios.json").read_text())
    p0=Parameters(**{k:v["value"] for k,v in config["parameters"].items()})
    if p0 != Parameters():
        raise ValueError("Review refreshed-report narrative after changing reference operating assumptions")
    scenario={x["id"]:x for x in config["scenarios"]}
    for sid,expected in {"dedicated":{"walk_fraction":1,"resident_batch":1},"linked":{"walk_fraction":.25,"resident_batch":1},"linked_batched":{"walk_fraction":.25,"resident_batch":2}}.items():
        if scenario[sid]["overrides"] != expected:
            raise ValueError("Review report interpretation after changing the named trip patterns")
    def row(k,t=800,model="parcel",window="any time",policy="not_applied"):
        found=[r for r in rows if r["network"]==k and float(r["threshold_m"])==t and r["model"]==model and r["window"]==window and r["hours_policy"]==policy]
        if len(found)!=1: raise ValueError(f"Expected one {k}/{t}/{model}/{window}/{policy} row")
        return found[0]
    def net(k,t=800,**kw):
        r=row(k,t,**kw)
        return Network(k,SHORT[k],int(r["sites"]),float(r["coverage"]),float(r["roundtrip_min"]),window=r["window"])
    def params(sid="dedicated",**kw): return replace(p0,**(scenario[sid]["overrides"]|kw))
    def result(k,sid="dedicated",t=800,**kw):return evaluate(net(k,t),params(sid,**kw))
    def usd(v):return f"${v:,.2f}"
    baseline=result(KEYS[0])["baseline"]
    kref=prov["nominal_reference_k"]
    if int(row("p_median_k_ref")["sites"]) != kref:
        raise ValueError("Walking-distance comparison must have the observed number of actual sites")
    labels=[f"{SHORT[k]}\n({row(k)['sites']} sites)" for k in KEYS]
    figdir=OUT/"figures";figdir.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.titlesize":12,
        "axes.spines.top":False,"axes.spines.right":False,"axes.spines.left":False,
        "axes.edgecolor":"#cbd5de","grid.color":"#e4e9ed","text.color":"#183444","axes.labelcolor":"#183444"})
    def save(fig,stem):
        for ext in ["png","svg","pdf"]:fig.savefig(figdir/f"{stem}.{ext}",dpi=190,bbox_inches="tight")
        plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(11.8,4.5),layout="constrained")
    x=np.arange(4); bw=.35
    for t,c,off in [(400,"#94c4c6",-.175),(800,"#087f8c",.175)]:
        cov=[float(row(k,t)["coverage"])*100 for k in KEYS]
        mean=[float(row(k,t)["roundtrip_min"]) for k in KEYS]
        a=axes[0].bar(x+off,cov,width=bw,color=c,label=f"{t} m")
        axes[0].bar_label(a,labels=[f"{v:.0f}%" for v in cov],fontsize=8,padding=3)
        a=axes[1].bar(x+off,mean,width=bw,color=c)
        axes[1].bar_label(a,labels=[f"{v:.1f}" for v in mean],fontsize=8,padding=3)
    for ax in axes:
        ax.set_xticks(x,labels,fontsize=8.5);ax.grid(axis="y");ax.set_axisbelow(True)
    axes[0].set_ylim(0,115);axes[0].set_ylabel("Population within one-way walking threshold (%)")
    axes[0].set_title("Exact weighted coverage",loc="left");axes[0].legend(frameon=False,ncols=2)
    axes[1].set_ylim(0,max(float(row(k)["roundtrip_min"]) for k in KEYS)*1.2)
    axes[1].set_ylabel("Round-trip walking minutes, covered population")
    axes[1].set_title("Exact conditional walking means",loc="left")
    save(fig,"01_recomputed_access")

    fig,axes=plt.subplots(1,2,figsize=(11.6,4.6),layout="constrained")
    for ax,k in zip(axes,KEYS[:2]):
        x=np.linspace(0,1,101)
        for b,c in [(1,"#253e65"),(2,"#087f8c")]:
            y=[evaluate(net(k),replace(p0,walk_fraction=float(a),resident_batch=b))["resource_cost"] for a in x]
            ax.plot(x*100,y,color=c,lw=2.4,label=f"{b} parcel{'s' if b>1 else ''}/trip")
        ax.axhline(baseline,color="#b26a42",ls="--",lw=1.3,label=f"Doorstep {usd(baseline)}")
        ax.axvline(25,color="#9cabb4",ls=":",lw=1)
        ax.set_title(f"{SHORT[k]} ({row(k)['sites']} sites)",loc="left")
        ax.set_xlabel("Extra walking / dedicated round-trip walking (%)")
        ax.set_ylabel("Resource cost (2023 USD / 100 parcels)");ax.grid(axis="y")
    axes[0].legend(frameon=False,fontsize=9)
    save(fig,"02_recomputed_behavior")

    styles=getSampleStyleSheet(); navy=colors.HexColor("#173547");teal=colors.HexColor("#087f8c");gray=colors.HexColor("#536976")
    for name,size,leading,font in [("T",25,29,"Helvetica-Bold"),("H",19,23,"Helvetica-Bold"),("H2",12,16,"Helvetica-Bold"),("B",10.1,14.5,"Helvetica"),("S",8.4,11.4,"Helvetica"),("C",8.4,11.4,"Helvetica")]:
        styles.add(ParagraphStyle(name="R"+name,fontName=font,fontSize=size,leading=leading,textColor=teal if name=="H2" else (gray if name=="S" else navy),spaceAfter=8))
    styles.add(ParagraphStyle(name="RCW",parent=styles["RC"],textColor=colors.white,fontName="Helvetica-Bold"))
    story=[];md=[];width=524
    def p(s,small=False):
        story.append(Paragraph(s,styles["RS" if small else "RB"]));md.append(s.replace("<b>","**").replace("</b>","**")+"\n")
    def h(s,small=False):
        story.append(Paragraph(s,styles["RH2" if small else "RH"]));md.append(("### " if small else "## ")+s+"\n")
    def new(s):story.append(PageBreak());md.append("\n---\n");h(s)
    def table(headers,data,widths):
        cells=[[Paragraph(html.escape(str(v)),styles["RCW"]) for v in headers]]+[[Paragraph(html.escape(str(v)),styles["RC"]) for v in r] for r in data]
        t=Table(cells,colWidths=widths,repeatRows=1,hAlign="LEFT");t.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),navy),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#eff5f6"),colors.white]),
            ("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),("RIGHTPADDING",(0,0),(-1,-1),7),
            ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
        story.extend([t,Spacer(1,10)]);md.append("| "+" | ".join(headers)+" |\n| "+" | ".join(["---"]*len(headers))+" |")
        md.extend("| "+" | ".join(map(str,r))+" |" for r in data);md.append("")
    def picture(stem,caption,maxheight=215):
        path=figdir/(stem+".png");iw,ih=ImageReader(str(path)).getSize();scale=min(width/iw,maxheight/ih)
        story.extend([Image(str(path),iw*scale,ih*scale,hAlign="LEFT"),Spacer(1,7)])
        md.append(f"![{stem}](figures/{stem}.png)\n");p(caption,True)
    def href(label,url):return f"<a href='{html.escape(url,quote=True)}' color='#087f8c'>{html.escape(label)}</a>"

    story.append(Paragraph("PICK / INDEPENDENTLY RECOMPUTED",styles["RH2"]))
    story.append(Paragraph("Cost, access and the<br/>conditions for pickup",styles["RT"]))
    md.append("# PICK: Independently recomputed cost analysis\n")
    p("<b>Current-data report | 30 November 2026 | University City, Philadelphia</b>")
    p("The public-data pipeline has now been rerun from Census, OSM, Philadelphia property records and the live Vinted locator. Costs below use <b>point-level population weights and walking distances directly</b>, rather than recovering walking means from rounded historical costs.")
    table(["Rebuilt input", "Result"],[
        ["Census study blocks / population","399 blocks / 53,323 residents"],
        ["Residential property points / demand points","6,451 / 6,966 across two separate population models"],
        ["Walking graph","12,086 nodes; 698.79 km retained streets"],
        ["Distance matrix","522 site rows x 6,966 demand columns; 800 m cutoff"],
        ["Route check","110 reachable samples match reference within 1 cm; 20 cutoff checks agree"],
        ["Live pickup network",f"{kref} active Vinted points; historical snapshot had 17"]
    ],[257,267])
    p("One previously inactive Vinted point is now active. The historical 17-point analysis remains available in outputs/costs_final; this refreshed result is stored separately. The Census population, residential allocation and retained street-network totals reproduce the repository foundation.",True)
    h("Main cost result: provider savings are not resource savings",True)
    table(["Per 100 hypothetical parcels",f"Observed {row(KEYS[0])['sites']}",f"Distance-selected {row(KEYS[1])['sites']}"],[
        ["All-doorstep reference",usd(baseline),usd(baseline)],
        ["Provider expense",usd(result(KEYS[0])["provider_cost"]),usd(result(KEYS[1])["provider_cost"])],
        ["Resources: dedicated collection",usd(result(KEYS[0])["resource_cost"]),usd(result(KEYS[1])["resource_cost"])],
        ["Resources: 25% extra walk, 2 parcels/trip",usd(result(KEYS[0],"linked_batched")["resource_cost"]),usd(result(KEYS[1],"linked_batched")["resource_cost"])]
    ],[280,122,122])
    p("All money uses a 2023 wage-benchmark basis. Coverage is modeled access, and 100% adoption among covered demand is an illustrative scenario. Handling times, shop payment and collection behavior remain assumptions; rerunning spatial data does not turn them into observed operating costs.",True)

    new("1 | Compare actual site counts and walking access")
    picture("01_recomputed_access","Figure 1. Direct population-weighted calculations, residential-property population model, any-time site set. The one-way cutoff determines eligibility; the chart reports round-trip walking among eligible residents.")
    table(["Network", "Actual sites", "400 m coverage", "800 m coverage", "800 m mean trip"],[[SHORT[k],row(k)["sites"],f"{float(row(k,400)['coverage']):.1%}",f"{float(row(k)['coverage']):.1%}",f"{float(row(k)['roundtrip_min']):.2f} min"] for k in KEYS],[176,62,93,93,100])
    p(f"The primary comparison now holds the number of actual shops at <b>{kref}</b>: observed Vinted versus a walking-distance p-median heuristic. The heuristic chooses candidate shops using population-weighted distances; it uses a 1,600 m penalty for pairs outside the stored 800 m routing cutoff. It is <b>not a globally optimal or cost-optimal network</b>.")
    p(f"The refreshed k-means run requests {kref} centers but snaps them to only <b>{row('kmeans_snapped_k_ref')['sites']} distinct shops</b>. Reporting those as {kref} shops would be misleading. It is retained as a reference, alongside all 68 candidate shops, while the equal-count comparison uses the p-median heuristic.")
    p("Site subsets are selected once for each population model, then filtered for opening hours. They are not relocated for each time window. Shops are hypothetical pickup partners; participation, access, entrances and operating capacity would still require verification.",True)

    new("2 | Collection behavior and cost break-even")
    picture("02_recomputed_behavior","Figure 2. Additional walking attributable to pickup, with two minutes of collection time per trip. Carrier batches remain ten parcels per shop stop. Neither parameter is an observed local behavior estimate.")
    table(["Resource cost / 100 parcels",f"Observed {kref}",f"Distance-selected {kref}"],[[scenario[sid]["label"].replace(" (illustrative reference)","").replace(" (illustrative)",""),usd(result(KEYS[0],sid)["resource_cost"]),usd(result(KEYS[1],sid)["resource_cost"])] for sid in ["dedicated","linked","linked_batched"]],[280,122,122])
    bs=[break_even(net(k),params("linked_batched")) for k in KEYS[:2]]
    p(f"Under 25% extra walking and two parcels per collection trip, resource break-even requires avoided doorstep service of <b>{bs[0]['required_doorstep_min_resource']:.2f} minutes per parcel</b> for observed Vinted and <b>{bs[1]['required_doorstep_min_resource']:.2f}</b> for the distance-selected network. These thresholds hold all other assumptions fixed.")
    p(f"At a three-minute doorstep scenario, the all-doorstep reference rises to $142.35; resource costs for the same linked-and-batched pattern are {usd(result(KEYS[0],'linked_batched',doorstep_min=3)['resource_cost'])} and {usd(result(KEYS[1],'linked_batched',doorstep_min=3)['resource_cost'])}. This illustrates why a defensible conclusion is conditional on actual avoidable service time.")
    p("Provider break-even allows an illustrative equivalent shop fee up to $0.71175 per pickup parcel before fixed costs, under the two-minute doorstep and five-minute/ten-parcel pickup assumptions. This is a modeled ceiling, not a Vinted commission quote. Fixed-cost and supply-side sensitivity are supplied in the companion calculation package.",True)

    new("3 | Exact cutoffs, opening hours and population models")
    table(["Network / cutoff", "Pickup share", "Mean trip", "Resources: linked + 2 parcels"],[[f"{SHORT[k]} / {t} m",f"{float(row(k,t)['coverage']):.1%}",f"{float(row(k,t)['roundtrip_min']):.2f} min",usd(result(k,"linked_batched",t)["resource_cost"])] for k in KEYS[:2] for t in [400,800]],[197,84,94,149])
    p("A 400 m cutoff now has an exact modeled mean from the rebuilt matrix. It may lower pickup cost by serving fewer people; the rest receive doorstep delivery. Compare coverage alongside cost, rather than choosing a cutoff solely because its total is smaller.")
    h("Availability at 800 m: unknown schedules matter",True)
    hw=[]
    for w,label in [("wed_noon","Wednesday noon"),("wed_evening","Wednesday 6 pm"),("sat_noon","Saturday noon")]:
        hw.append([label]+[f"{float(row(k,window=w,policy=policy)['coverage']):.1%} ({row(k,window=w,policy=policy)['sites']} sites)" for k,policy in [("vinted_go","unknown_hours_open"),("p_median_k_ref","unknown_hours_open"),("p_median_k_ref","confirmed_only")]])
    table(["Window", "Observed Vinted", "Selected: unknown open", "Selected: confirmed only"],hw,[121,126,140,137])
    p("Confirmed-only is a stricter information scenario, not a finding that every shop with missing hours is closed. The unknown-open scenario may overstate usable availability. Neither implies that a shop's full business hours are guaranteed pickup-service hours.",True)
    h("Population allocation check",True)
    table(["800 m, any time", "Block-point coverage", "Residential-property coverage"],[[SHORT[k],f"{float(row(k,model='block')['coverage']):.1%}",f"{float(row(k)['coverage']):.1%}"] for k in KEYS[:2]],[210,157,157])
    p("Both population models sum to 53,323 residents and are evaluated separately. They are alternative placements of the same residents and must never be added together. For the selected-shop network, each model also has its own selected subset, so its cross-model difference combines population placement and selection changes.",True)

    new("4 | Evidence, accounting and reproducible handoff")
    table(["Input", "Reference assumption / source"],[
        ["Carrier wage / resident time value", "$28.47/h verified BLS wage; $16.32/h is an assumed half-regional-wage value"],
        ["Doorstep / pickup service", "2 min/parcel; 5 min/shop stop divided across 10 parcels (illustrative)"],
        ["Shop work / payment", "0.75 min/parcel at $20/h; $0.50 equivalent payment/parcel (illustrative)"],
        ["Resident collection / walking", "2 min/trip plus extra walking; 1.2 m/s; 1 or 2 parcels/trip"],
        ["Demand / adoption / fixed cost", "Population-proportional parcel allocation; full eligible uptake; fixed overhead excluded"]
    ],[170,354])
    p("<b>Provider expense</b> = fallback doorstep wages + pickup delivery wages + shop payment. <b>Modeled resources</b> = fallback wages + pickup delivery wages + shop labor + resident time. Shop payment is a transfer and is excluded from the resource account. No benefits, vehicle routing, full storage cost, emissions, failed-delivery effects or wage-bill realization are estimated.")
    p("Doorstep recipient time is set to zero as a modeling boundary. Carrier parcels per shop stop remain fixed across networks and uptake levels; actual batch sizes and visit frequency would need operational data.",True)
    p("The accessible material from the delivery paper did not verify the assumed service minutes; stop times and package times must not be substituted. DOT's walking-time guidance differs from half a regional mean wage, so the time-value parameter remains a project sensitivity choice. The official Vinted partner page confirms payment per scan but provides no verified dollar rate or per-completed-parcel conversion.",True)
    h("Primary evidence and computation",True)
    p(href("BLS Philadelphia May 2023 wages","https://www.bls.gov/oes/2023/may/oes_37980.htm")+"; "+href("DOT 2016 travel-time guidance","https://www.transportation.gov/sites/dot.gov/files/docs/2016%20Revised%20Value%20of%20Travel%20Time%20Guidance.pdf")+"; "+href("Vinted U.S. partner information","https://vintedgo.com/en/become-a-partner?country=us&region=usa")+". Full interpretation and delivery-study links: docs/COST_EVIDENCE.md.",True)
    p("Rebuild inputs: official Pennsylvania Census PL94 tables (P1/P5) and TIGER block geometry; University City District boundary and Philadelphia OPA assessments; OSM street/shop data; Vinted public locator. The official downloadable Census archive supplied the same population tables when the API required a key. The data adapter, source URLs, hashes, timings and validation evidence are included in the rebuild provenance package.",True)
    p(f"This cost run produces <b>{prov['network_input_rows']} spatial comparisons</b> and <b>{prov['scenario_rows']} cost rows</b>, covering two population models, 400/800 m, four network alternatives, three collection patterns and opening-hours assumptions. These are scenario combinations, not independent observations.",True)
    p("<b>Read first:</b> this report and RECOMPUTED_RESULTS.md. <b>For the group report:</b> COST_SECTION.md. <b>For calculations:</b> network_inputs.csv, scenario_results.csv and provenance.json. <b>For current-data interactive exploration:</b> Cost_Explorer.html in this folder. The outputs/costs_final folder separately preserves the historical 17-site analysis and detailed methods.",True)
    p("To repeat the exact-input costs: python scripts/costs_from_processed.py --processed data/processed, then python scripts/build_recomputed_report.py. The compact data bundle contains the five required processed files. No Census key or new download is required to rerun this cost step.",True)

    def furniture(c,d):
        c.saveState();c.setStrokeColor(colors.HexColor("#ced9df"));c.line(44,754,568,754);c.setFont("Helvetica",8);c.setFillColor(gray)
        c.drawString(44,764,"PICK / RECOMPUTED DATA / COST FINAL");c.drawString(44,26,"Current spatial inputs; illustrative operating costs in 2023 benchmark USD");c.drawRightString(568,26,str(d.page));c.restoreState()
    doc=SimpleDocTemplate(str(OUT/"PICK_Cost_Recomputed_Report.pdf"),pagesize=(612,792),leftMargin=44,rightMargin=44,topMargin=53,bottomMargin=48,title="PICK - Recomputed Cost Final",author="PICK project team")
    doc.build(story,onFirstPage=furniture,onLaterPages=furniture)
    (OUT/"RECOMPUTED_RESULTS.md").write_text("\n".join(md))
    a,b=KEYS[:2]
    section=f"""# Cost estimation and feasibility\n\nWe compare small-parcel doorstep delivery with shop-based collection using a rebuilt population-weighted walking-distance matrix for University City. Both population models represent the same 53,323 residents and are evaluated separately. The current locator contains {kref} active Vinted points. Our main comparison uses {kref} candidate shops selected by a walking-distance p-median heuristic; it is a geographic benchmark, not a globally optimal or cost-optimal deployment.\n\nAt 800 m, the residential-property model gives coverage of {float(row(a)['coverage']):.1%} for Vinted and {float(row(b)['coverage']):.1%} for the selected shops. Mean round-trip walks among covered residents are {float(row(a)['roundtrip_min']):.2f} and {float(row(b)['roundtrip_min']):.2f} minutes. We normalize costs to 100 hypothetical parcels and assume population-proportional demand, with doorstep service retained for uncovered residents and nonadopters.\n\nThe reference uses a verified 2023 Philadelphia carrier wage of $28.47/hour and an assumed resident time value of $16.32/hour. Two minutes of doorstep service, a five-minute pickup stop shared across ten parcels, $0.25 of shop labor per parcel, a $0.50 equivalent shop payment and two minutes of resident collection time are illustrative inputs. The actual Vinted fee and local service times remain unverified.\n\nWe distinguish provider expense from modeled resource cost. The provider account includes shop payment; the resource account replaces that transfer with shop labor and adds resident time. Under dedicated one-parcel collection, provider expense is {usd(result(a)['provider_cost'])} for Vinted and {usd(result(b)['provider_cost'])} for the selected shops, compared with {usd(baseline)} for all doorstep. Modeled resource costs are {usd(result(a)['resource_cost'])} and {usd(result(b)['resource_cost'])}, so provider savings alone do not establish an overall resource saving.\n\nIf collection adds only 25% of a dedicated round trip and residents collect two parcels, resource costs fall to {usd(result(a,'linked_batched')['resource_cost'])} and {usd(result(b,'linked_batched')['resource_cost'])}. In that scenario, break-even requires at least {bs[0]['required_doorstep_min_resource']:.2f} and {bs[1]['required_doorstep_min_resource']:.2f} avoided doorstep minutes per parcel. Pickup's feasibility therefore depends on avoidable service work, trip linking, parcel batching and handling arrangements. The estimates exclude vehicle routing, benefits, full storage costs and emissions; they are conditional cost comparisons rather than observed budgets or demand forecasts.\n\nSources: [BLS](https://www.bls.gov/oes/2023/may/oes_37980.htm), [Vinted partner information](https://vintedgo.com/en/become-a-partner?country=us&region=usa), and the rebuilt PICK spatial inputs. See RECOMPUTED_RESULTS.md and provenance.json for definitions, full assumptions and input hashes.\n"""
    (OUT/"COST_SECTION.md").write_text(section)
    print(json.dumps({"report":str(OUT/"PICK_Cost_Recomputed_Report.pdf"),"vinted_sites":kref,"main_results":{k:result(k) for k in KEYS[:2]}},indent=2))

if __name__=="__main__":main()
