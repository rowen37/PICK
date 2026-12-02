#!/usr/bin/env python3
"""Create the final English PDF and editable Markdown from computed costs."""
from __future__ import annotations
import csv
from dataclasses import replace
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from pick.costs_final import Parameters, evaluate, break_even
from run_costs_final import read_inputs, KEYS, NAMES, SCENARIOS

OUT = ROOT / "outputs/costs_final"
SOURCES = [
    ("BLS, May 2023 Philadelphia metro OEWS", "https://www.bls.gov/oes/2023/may/oes_37980.htm", "Verifies carrier mean $28.47/h and all-occupation mean $32.64/h. These are historical regional wage benchmarks, not a 2026 quote."),
    ("BLS glossary: wages", "https://www.bls.gov/bls/glossary.htm", "OEWS straight-time gross wages exclude supplementary employer benefits and certain other compensation. Wage cost is not fully loaded labor cost."),
    ("U.S. DOT, 2016 travel-time guidance", "https://www.transportation.gov/sites/dot.gov/files/docs/2016%20Revised%20Value%20of%20Travel%20Time%20Guidance.pdf", "Tables 1-3 distinguish general local personal travel from walking/access/waiting. PICK's half-regional-wage assumption does not implement this guidance."),
    ("Vinted Go, U.S. shop partner information", "https://vintedgo.com/en/become-a-partner?country=us&region=usa", "Confirms scan-based shop compensation and scanning, storage and collection duties. No dollar commission or full handling-cycle time was verified on this page."),
    ("Ranjbari et al. (2023), Seattle field study", "https://www.urbanfreightlab.com/wp-content/uploads/2023/05/Do-Lockers-Reduce-Delivery-Dwell-Time-Evidence-from-Field_UrbanFreightLab.pdf", "Two residential buildings; 116 delivery observations. Stop/building dwell and in-building time support the consolidation mechanism, not a Philadelphia minutes-per-parcel value."),
    ("Calderon et al. (2026), urban delivery service time", "https://doi.org/10.1016/j.tra.2026.104974", "The original PICK reference. No numerical mean was verified from full methods/results, so it does not establish the assumed 1/2/3/5-minute inputs."),
    ("MIT-CAVE, original routing-data dictionary", "https://github.com/MIT-CAVE/rc-cli/blob/main/templates/data_structures.md", "planned_service_time_seconds is expected package-level serving duration, not a directly observed stopwatch measure; packages and stops are distinct units."),
    ("Amazon Science, routing challenge dataset", "https://www.amazon.science/publications/2021-amazon-last-mile-routing-research-challenge-data-set", "The 2021 challenge uses 9,184 routes from 2018 in five U.S. metros; Philadelphia is not one of them."),
    ("PICK repository snapshot", "https://github.com/rowen37/PICK/tree/1662703caaed1dfdb66b0b0502790770ab524c74", "Published spatial/cost outputs, parcel population model, 800 m routing cutoff. File-level hashes and all joins are recorded in input_provenance.json."),
]


def main():
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
    nets, inputs = read_inputs()
    config = json.loads((ROOT / "configs/cost_scenarios.json").read_text())
    p0 = Parameters(**{k:v["value"] for k,v in config["parameters"].items()})
    # Narrative is a reviewed final-project reference, not auto-generated prose
    # for arbitrary future inputs. Fail explicitly rather than print stale claims.
    if p0 != Parameters() or config["base_year"] != 2023:
        raise ValueError("This report narrative is validated for the published reference parameters. "
                         "The CSV analysis and Explorer support new values; update/review this report's "
                         "assumptions and interpretation before rendering a changed reference.")
    trip_scenarios = {s["id"]: s for s in config["scenarios"]}
    for sid, _, expected in SCENARIOS:
        if trip_scenarios[sid]["overrides"] != expected:
            raise ValueError("Review report narrative after changing the named trip-pattern scenarios")
    ns = {n.network:n for n in nets}
    mainnets = [ns[k] for k in KEYS]
    def result(k, sid="dedicated", **kw):
        overrides = trip_scenarios[sid]["overrides"]
        return evaluate(ns[k], replace(p0, **(overrides | kw)))
    def be(k,sid="dedicated",**kw):
        overrides = trip_scenarios[sid]["overrides"]
        return break_even(ns[k], replace(p0, **(overrides | kw)))
    def usd(v): return f"${v:,.2f}"
    baseline = result(KEYS[0])["baseline"]
    story=[]; md=[]
    navy=colors.HexColor("#173547"); teal=colors.HexColor("#087f8c"); gray=colors.HexColor("#526977")
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TitleX",fontName="Helvetica-Bold",fontSize=27,leading=31,textColor=navy,spaceAfter=16))
    styles.add(ParagraphStyle(name="H1X",fontName="Helvetica-Bold",fontSize=20,leading=24,textColor=navy,spaceAfter=13))
    styles.add(ParagraphStyle(name="H2X",fontName="Helvetica-Bold",fontSize=12,leading=16,textColor=teal,spaceBefore=10,spaceAfter=6))
    styles.add(ParagraphStyle(name="BodyX",fontName="Helvetica",fontSize=10.2,leading=14.6,textColor=navy,spaceAfter=9))
    styles.add(ParagraphStyle(name="SmallX",fontName="Helvetica",fontSize=8.4,leading=11.4,textColor=gray,spaceAfter=7))
    styles.add(ParagraphStyle(name="CellX",fontName="Helvetica",fontSize=8.7,leading=11.7,textColor=navy))
    styles.add(ParagraphStyle(name="HeadCellX",fontName="Helvetica-Bold",fontSize=8.7,leading=11.7,textColor=colors.white))
    styles.add(ParagraphStyle(name="EquationX",fontName="Courier",fontSize=9,leading=12.8,textColor=navy,backColor=colors.HexColor("#eef5f6"),borderPadding=9,spaceBefore=5,spaceAfter=12))
    width=524
    def plain(s): return re.sub(r"<[^>]+>","",s).replace("&amp;","&")
    def p(s,small=False):
        story.append(Paragraph(s,styles["SmallX" if small else "BodyX"]))
        md.append(s.replace("<b>","**").replace("</b>","**")+"\n")
    def h(s,level=1):
        story.append(Paragraph(s,styles["H1X" if level==1 else "H2X"]))
        md.append("#"*(level+1)+" "+s+"\n")
    def new(s): story.append(PageBreak()); md.append("\n---\n"); h(s)
    def table(headers,rows,widths=None):
        data=[[Paragraph(html.escape(str(x)),styles["HeadCellX"]) for x in headers]]
        data += [[Paragraph(html.escape(str(x)),styles["CellX"]) for x in row] for row in rows]
        t=Table(data,colWidths=widths or [width/len(headers)]*len(headers),repeatRows=1,hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),("VALIGN",(0,0),(-1,-1),"TOP"),
            ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),7),
            ("BOTTOMPADDING",(0,0),(-1,-1),7),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#f0f5f7"),colors.white]),
            ("LINEBELOW",(0,-1),(-1,-1),.5,colors.HexColor("#cad6de"))]))
        story.append(t);story.append(Spacer(1,10))
        md.append("| "+" | ".join(headers)+" |\n| "+" | ".join(["---"]*len(headers))+" |")
        md.extend("| "+" | ".join(plain(str(x)).replace("\n"," ") for x in row)+" |" for row in rows);md.append("")
    def fig(stem,caption,maxheight=245):
        f=OUT/"figures"/(stem+".png")
        iw,ih=ImageReader(str(f)).getSize(); scale=min(width/iw,maxheight/ih)
        story.append(Image(str(f),iw*scale,ih*scale,hAlign="LEFT"))
        story.append(Spacer(1,7));p(caption,True)
        md.insert(len(md)-1,f"![{stem}](figures/{stem}.png)\n")
    def equation(s):
        story.append(Paragraph(html.escape(s).replace("\n","<br/>"),styles["EquationX"]))
        md.append("```text\n"+s+"\n```\n")

    story.append(Paragraph("PICK | COST &amp; FEASIBILITY",styles["H2X"]))
    story.append(Paragraph("When does neighborhood<br/>pickup pay off?",styles["TitleX"]))
    md.append("# PICK: When does neighborhood pickup pay off?\n")
    p("<b>Historical 17-site cost benchmark</b> | University City, Philadelphia | Prepared 30 November 2026")
    p("The current 18-site direct-matrix report is in outputs/costs_recomputed. This companion preserves the published 17-site snapshot for comparison and detailed method explanation.",True)
    p("<b>Main finding.</b> Better siting reduces the average walk among covered residents, but access alone does not establish cost savings. Pickup can reduce a provider's modeled expense while imposing a larger time burden on residents. Linking collection to an existing errand and collecting multiple parcels are decisive assumptions.")
    table(["Published spatial result", "Observed Vinted", "Modeled shops"],[
        ["Active / selected sites","17","17"],
        ["Population within 800 m",f"{ns[KEYS[0]].coverage:.1%}",f"{ns[KEYS[1]].coverage:.1%}"],
        ["Mean round-trip walk, covered residents",f"{ns[KEYS[0]].roundtrip_min:.1f} min",f"{ns[KEYS[1]].roundtrip_min:.1f} min"]
    ],[240,142,142])
    h("Computed scenario results per 100 parcels",2)
    table(["2023 benchmark dollars", "Observed 17", "Modeled 17"],[
        ["All-doorstep reference",usd(baseline),usd(baseline)],
        ["Provider expense: dedicated pickup",usd(result(KEYS[0])["provider_cost"]),usd(result(KEYS[1])["provider_cost"])],
        ["Resources: dedicated, one parcel/trip",usd(result(KEYS[0])["resource_cost"]),usd(result(KEYS[1])["resource_cost"])],
        ["Resources: 25% extra walk, two parcels/trip",usd(result(KEYS[0],"linked_batched")["resource_cost"]),usd(result(KEYS[1],"linked_batched")["resource_cost"])]
    ],[240,142,142])
    p("Provider expense counts the illustrative shop payment. Modeled resources replace that transfer with shop labor and add resident time; the two accounts must not be added together. All figures retain doorstep service for people outside the coverage area.",True)
    p("<b>What this delivers:</b> transparent accounts, three collection patterns, opening-window comparisons, behavioral and supply-side sensitivity, break-even thresholds, a reproducible calculation, and an editable interactive calculator.")
    p("<b>Evidence boundary:</b> spatial inputs are recovered from the repository's published results. All pickup fees, handling times, collection behavior and adoption values are explicitly illustrative. This is a partial last-mile comparison, not a forecast of actual Vinted spending or full social benefits.",True)

    new("1 | Data and assumptions")
    p("The cost module uses the existing residential-property population model, called <b>parcel</b> in PICK. That word describes residential property points, not observed package orders. Demand is allocated in proportion to population. The reporting unit is 100 hypothetical small-parcel deliveries.")
    table(["Parameter", "Reference", "Basis / treatment"],[
        ["Carrier direct wage", "$28.47/hour", "Verified BLS May 2023 metro mean [1,2]"],
        ["Resident time value", "$16.32/hour", "Assumed half of $32.64 BLS mean; sensitivity $8.16-$32.64 [1,3]"],
        ["Doorstep service", "2 min/parcel", "Illustrative; test 1, 2, 3 and 5 minutes"],
        ["Pickup carrier service", "5 min/stop; 10 parcels", "Illustrative allocation = 0.5 min/parcel"],
        ["Shop work", "0.75 min/parcel at $20/hour", "Illustrative resource cost = $0.25/parcel"],
        ["Shop payment", "$0.50/pickup parcel", "Illustrative equivalent; actual per-scan fee unverified [4]"],
        ["Resident collection", "2 min/trip", "Waiting plus collection; excludes walking"],
        ["Walking", "1.2 m/s; 800 m cutoff", "Inherited repository settings; round trip [9]"],
        ["Extra walking share", "100%, or 25%", "Dedicated trip or illustrative linked errand"],
        ["Resident batch", "1 or 2 parcels/trip", "Illustrative; distinct from carrier batch size"],
        ["Adoption", "100% of covered demand", "Illustrative ceiling; also test 25%-100%"],
        ["Fixed overhead", "Excluded in reference", "Separate $30/network/day illustration"],
        ["Daily volume", "1,000 parcels/day", "Used only when fixed costs are included; not a forecast"]
    ],[138,136,250])
    p("All monetary assumptions are expressed on a common <b>2023 benchmark-dollar basis</b>. No inflation adjustment to 2026 prices is claimed. Wages exclude employer benefits; vehicle, driving, storage, equipment and failed-delivery costs are not fully modeled.",True)
    p("The historical DOT guidance does not prescribe 50% of a regional mean wage for walking. Its income basis and walking/access treatment differ. The retained $16.32 is a project choice, and the time-value range is scenario sensitivity, not a confidence interval. [3]",True)

    new("2 | A transparent cost calculation")
    p("For network coverage <b>c</b> and adoption among eligible demand <b>a</b>, pickup share is <b>p = c x a</b>. The rest retain doorstep delivery. Adoption and collection behavior are assumed uniform within the covered population; the summaries cannot estimate distance-dependent adoption.")
    equation("D = carrier wage x doorstep minutes / 60\nK = carrier wage x (pickup stop minutes / carrier batch) / 60\nH = shop wage x shop minutes per parcel / 60\nR = time value x (walk fraction x round-trip minutes + collection minutes)\n    / (60 x resident parcels per trip)")
    equation("Provider expense = N[(1-p)D + p(K + shop fee)] + NF/Q\nResident time value = NpR\nModeled resource cost = N[(1-p)D + p(K + H + R)] + NF/Q")
    p("N is the reporting parcel count, F is an assumed daily fixed resource/operating cost for the whole network, and Q is <b>all study-area parcel demand per day before coverage/adoption</b>. NF/Q allocates overhead; N=100 is not itself a daily-volume assumption. An open network incurs overhead even when adoption is zero.",True)
    h("Worked example: observed Vinted, dedicated collection",2)
    r=result("vinted_go")
    table(["Calculation", "Per 100 parcels"],[
        ["Pickup / fallback parcels",f"{r['pickup_parcels']:.2f} / {r['fallback_parcels']:.2f}"],
        ["Fallback doorstep + pickup carrier wages",f"{usd(r['fallback_carrier_cost'])} + {usd(r['pickup_carrier_cost'])} = {usd(r['carrier_cost'])}"],
        ["Shop payment (provider account)",usd(r["shop_compensation"])],
        ["Shop labor (resource account)",usd(r["shop_resource"])],
        ["Resident time, walking plus collection",f"{r['resident_hours']:.2f} hours = {usd(r['resident_cost'])}"],
        ["Provider / resource totals",f"{usd(r['provider_cost'])} / {usd(r['resource_cost'])}"]
    ],[318,206])
    p("A payment to a shop is a transfer between the provider and shop. Counting the entire payment and the same shop labor again would double count in a combined resource account. Shop labor and resident collection time can both count: they belong to different people.",True)
    p("Doorstep recipient time is set to zero in this partial comparison; it is not a measured absence of inconvenience or waiting.",True)

    new("3 | Who bears the cost?")
    fig("01_cost_accounts","Figure 1. Dedicated round trips, one parcel per trip; full adoption among covered demand. The 68-shop case is a potential-access reference, not a same-size comparison.")
    p(f"At the two-minute doorstep reference, the provider account falls from {usd(baseline)} to {usd(result('vinted_go')['provider_cost'])} for observed Vinted and {usd(result('kmeans_snapped_k_ref')['provider_cost'])} for modeled shops. These apparent savings depend on a $0.50 shop fee, a 10-parcel carrier batch and no fixed overhead.")
    p(f"Including resident time and shop labor gives {usd(result('vinted_go')['resource_cost'])} and {usd(result('kmeans_snapped_k_ref')['resource_cost'])}. Thus the provider saving does <b>not</b> establish a resource saving in this scenario. Resident time is an opportunity cost, not a cash invoice to the provider.")
    table(["Dedicated-trip scenario", "Provider", "Resident hours", "Resources"],[[NAMES[k],usd(result(k)["provider_cost"]),f"{result(k)['resident_hours']:.2f}",usd(result(k)["resource_cost"])] for k in KEYS],[194,105,110,115])
    p("The primary spatial comparison holds site count at 17. The modeled shops are k-means centers snapped to candidate shops; this is a geographic benchmark, <b>not a cost-optimal network</b>. Other siting models exist in the repository, but their population-weighted mean walking times cannot be recovered from the currently available cost outputs.")
    p("Carrier batch size is held at ten parcels per stop for every network and uptake level. The 68-site scenario is therefore a spatial reference under equal operating assumptions, not proof that a larger deployable network costs less.",True)
    p("Lower total walking cost alone can also reflect fewer people gaining access. Read cost together with coverage and walking time conditional on being covered. An unweighted median distance cannot replace the expected distance needed for costing.",True)

    new("4 | Linking errands and collecting together")
    fig("03_collection_behavior","Figure 2. Extra walking is the additional time attributable to collection. A 25% share is an assumption, not a measured share of residents linking trips. Collection time remains even when extra walking is zero.")
    table(["Resource cost / 100 parcels", "Observed 17", "Modeled 17", "Potential 68"],[[label]+[usd(result(k,sid)["resource_cost"]) for k in KEYS] for sid,label,_ in SCENARIOS],[209,105,105,105])
    p("At the two-minute doorstep assumption, even the linked, two-parcel scenario remains above the all-doorstep resource reference. That is a conditional finding, not evidence that pickup cannot work.")
    p(f"If avoided doorstep service is instead <b>three minutes per parcel</b>, the doorstep reference is $142.35. For <b>25% extra walking and two parcels per trip</b>, resource costs become {usd(result('vinted_go','linked_batched',doorstep_min=3)['resource_cost'])} and {usd(result('kmeans_snapped_k_ref','linked_batched',doorstep_min=3)['resource_cost'])}. The comparison reverses under that specific behavior scenario; it does not reverse for all trip patterns.")
    p("Carrier consolidation and resident batching are different mechanisms. Ten parcels delivered to one shop does not mean a resident collects ten parcels. The model keeps the two batch sizes separate.",True)

    new("5 | Break-even, not a single guessed answer")
    fig("02_break_even_frontier","Figure 3. Positive values indicate lower modeled resource cost than doorstep. Two parcels per resident trip; all remaining reference assumptions held fixed. White dots mark two doorstep minutes and 25% extra walking.")
    table(["Required avoided doorstep minutes / parcel", "Observed 17", "Modeled 17"],[[label]+[f"{be(k,sid)['required_doorstep_min_resource']:.2f}" for k in KEYS[:2]] for sid,label,_ in SCENARIOS],[296,114,114])
    p("These thresholds answer an actionable question: how much doorstep service must actually be avoidable before pickup saves modeled resources? Above the threshold it saves resources; below it, it does not. Fixed overhead is excluded in this table.")
    p(f"At two doorstep minutes and two parcels per collection trip, extra walking must be no more than <b>{be('vinted_go','linked_batched')['max_walk_fraction_resource']:.1%}</b> of the dedicated walk for observed Vinted, or <b>{be('kmeans_snapped_k_ref','linked_batched')['max_walk_fraction_resource']:.1%}</b> for the modeled shops. Both correspond to about 1.40 extra walking minutes per collection trip; the shorter modeled walk makes that a larger percentage.")
    p("With one parcel per trip, the reference pickup-carrier work, shop labor and two minutes of collection already exceed the two-minute doorstep cost before walking. The negative walking threshold therefore means <b>no feasible nonnegative extra walk</b> under those inputs; it is not a negative walking-time prediction.",True)

    new("6 | Provider fees and operating scale")
    fig("05_provider_viability","Figure 4. Provider sensitivity, with pickup costs allocated consistently. Left: assumed $30 per entire network per day and full adoption. Right: no fixed overhead. The equal daily overhead is illustrative, not a cost estimate for networks of different sizes.")
    p("Before fixed overhead, the maximum equivalent shop fee compatible with provider break-even is <b>$0.71175 per pickup parcel</b>: ($28.47/60) x (2 - 5/10). This is an affordability ceiling within the model, <b>not a Vinted fee quote</b>. The official page describes fees per scan; a completed-parcel equivalent requires contractual information. [4]")
    rows=[]
    for k in KEYS[:2]:
        b=be(k,fixed_daily=30)
        rows.append([NAMES[k],f"{b['minimum_daily_volume_provider']:.0f} parcels/day",f"{b['minimum_adoption_provider']:.1%}"])
    table(["$30/network/day illustration", "Break-even total daily volume", "Adoption threshold at Q=1,000"],rows,[188,168,168])
    p("Daily volume here includes all modeled study-area parcels before coverage and adoption; it is not pickup parcels alone. The volume threshold holds adoption at 100%. The adoption threshold instead holds total daily volume at 1,000. These are distinct experiments.")
    p("Without fixed costs, adoption simply scales the modeled gain or loss; there is no interior adoption break-even. With fixed costs, positive variable savings must cover the daily overhead. A nonpositive per-parcel gain gives no feasible scale threshold.",True)
    p("These are expense proxies, not profit or fleet-sizing results. Released service time does not automatically reduce paid shifts, vehicle miles or staffing. No emissions reduction is calculated.",True)

    new("7 | Hours, coverage and time valuation")
    fig("04_coverage_and_hours","Figure 5. Left: observed Vinted availability. Right: 25% extra walking and two parcels per resident trip. Unknown schedules retain the original repository's unknown-hours-open assumption.",maxheight=215)
    fig("06_value_of_time","Figure 6. Resident time values are alternative project assumptions, not DOT-calibrated rates or statistical confidence limits. Other reference parameters remain fixed.",maxheight=215)
    p("Observed coverage drops from 82.6% in the any-time snapshot to 70.0% at Wednesday noon; it is 79.9% Wednesday evening and 82.0% Saturday noon. The model restores doorstep delivery for uncovered demand. A smaller cost total caused by fewer pickup participants should not be interpreted as a better access network.",True)
    p("The time-value sensitivity can change the resource comparison. Report physical resident hours alongside dollars so the result remains interpretable even when the preferred time valuation differs.",True)

    new("8 | What can be concluded and handed off")
    h("Defensible final-project claims",2)
    p("1. The repository's modeled 17-shop configuration has broader 800 m coverage and a shorter conditional mean walk than the observed 17-point network. This is an accessibility finding from published results, not a new routing run.")
    p("2. Provider expense and combined resources can move in different directions. Pickup-carrier service, shop work and resident collection time materially change the earlier walking-plus-fallback calculation.")
    p("3. The cost conclusion is conditional on avoidable doorstep service, additional walking, collection batching, shop handling and compensation. The break-even values identify which field observations would most improve the decision.")
    h("Highest-value next inputs",2)
    table(["Input to collect", "What it would replace"],[
        ["Carrier stop duration and parcel counts, both delivery modes", "Unverified two-minute doorstep allocation and five-minute/ten-parcel pickup allocation"],
        ["Shop receiving + retrieval work; fee contract", "Assumed 0.75-minute work and $0.50 payment; convert per-scan fees correctly"],
        ["Resident extra detour, collection time and parcels/trip", "Assumed 25% extra walking, two-minute collection and batching"],
        ["Actual parcel throughput and participation", "Population-proportional demand, adoption and overhead allocation"]
    ],[238,286])
    h("What the available files do not identify",2)
    p("The raw distance matrix and demand points are not in this repository snapshot. This version can rescale published walking moments and evaluate scalar assumptions, but cannot calculate exact costs for new sites, new thresholds, a different population model, or distance-dependent adoption. USPS-involving rows are preserved only as flagged references because the postal baseline includes unverified and mixed locations.")
    p("A 400 m appendix in network_inputs.csv gives <b>analytical bounds</b>, not new means: the covered 400-800 m population must have distances in that interval. For observed Vinted the resulting inner mean spans 0-400 m, so it is too weak to supply a point estimate. No headline 400 m cost is invented.",True)
    p("For downstream evaluation, use scenario_results.csv and its scenario ID, carry the same coverage/adoption definition, and keep provider expense separate from resource cost. Cost work and evaluation can proceed in parallel with provisional inputs; final comparative claims should use the agreed parameter set.",True)

    new("9 | Sources and reproducibility")
    p("External sources checked 29 November 2026. See docs/COST_EVIDENCE.md for source interpretation and configs/cost_scenarios.json for every numeric parameter's status.",True)
    for i,(title,url,desc) in enumerate(SOURCES,1):
        p(f"<b>[{i}] <a href='{html.escape(url,quote=True)}' color='#087f8c'>{html.escape(title)}</a>.</b> {html.escape(desc)}",True)
    h("Reproducible handoff",2)
    equation("python scripts/cost_final_inputs.py\npython scripts/run_costs_final.py\npython scripts/build_cost_report.py\npython scripts/build_cost_explorer.py\nPYTHONPATH=src python -m unittest discover -s tests -p test_costs_final.py")
    p("The accounting, input reconstruction and CSV tables use Python's standard library. Charts need numpy/matplotlib; the report needs reportlab. requirements-costs.txt lists the lightweight artifact dependencies. Use --tables-only to run_costs_final.py for a calculation without plotting dependencies.",True)
    p("The PDF narrative is reviewed for the reference assumptions and stops with an explicit error if those inputs change. The CSV analysis and calculator support new scenarios; the written interpretation must be reviewed before issuing a revised report.",True)
    p("Snapshot: 1662703caaed1dfdb66b0b0502790770ab524c74. The input bridge records source SHA-256 hashes, unique joins and the cent-rounding uncertainty in historical walking costs. The recovered walk moments reproduce the legacy values; original source outputs remain unchanged. Legacy costs are retained for reconciliation, not labeled complete system cost.",True)

    def furniture(canvas,doc):
        canvas.saveState(); canvas.setStrokeColor(colors.HexColor("#cfdae0"));canvas.setLineWidth(.5)
        canvas.line(44,754,568,754);canvas.setFont("Helvetica",8);canvas.setFillColor(gray)
        canvas.drawString(44,764,"PICK / UNIVERSITY CITY / FINAL COST ANALYSIS")
        canvas.drawString(44,26,"2023 benchmark USD  |  Explicit scenarios, not observed contract costs")
        canvas.drawRightString(568,26,str(doc.page));canvas.restoreState()
    doc=SimpleDocTemplate(str(OUT/"PICK_Cost_Final_Report.pdf"),pagesize=(612,792),rightMargin=44,leftMargin=44,topMargin=53,bottomMargin=48,
                          title="PICK - Cost and Feasibility",author="PICK project team")
    doc.build(story,onFirstPage=furniture,onLaterPages=furniture)
    markdown="\n".join(md)
    # Convert PDF-friendly reference links into Markdown in the editable report.
    markdown=re.sub(r"<a href='([^']+)' color='[^']+'>(.*?)</a>",r"[\2](\1)",markdown)
    markdown=markdown.replace("&amp;","&")
    (OUT/"COST_REPORT.md").write_text(markdown)
    print(OUT/"PICK_Cost_Final_Report.pdf")


if __name__ == "__main__": main()
