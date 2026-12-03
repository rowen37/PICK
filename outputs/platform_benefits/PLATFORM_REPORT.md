# Platform benefits of better pickup locations

Updated 2 December 2026. Spatial snapshot: 30 November 2026. Money: 2023 benchmark USD.

## What changes in this update

The earlier report distinguishes provider expense from resident time and resource costs. This extension asks a separate business question: **how much of the benefit from replacing the existing layout with a different layout can the platform retain, after new costs?** It keeps current parcel demand separate from genuinely new platform orders.

## 1. Same number of sites, different locations

![Existing and proposed networks](figures/01_network_map.png)

The comparison uses 18 observed Vinted points and 18 candidate shops selected using population-weighted walking distances. At 800 m, coverage is 87.8% versus 99.6%. Mean round-trip walking among the separately covered populations is 13.84 versus 8.58 minutes. These means do not measure a before/after saving for the same residents. Shops remain hypothetical partners; capacity and willingness are unverified. Selection improves a walking-access objective, not a platform-profit objective.

## 2. Isolate the gain from siting

The monetary comparison holds 100 hypothetical existing parcels fixed, assigns demand in proportion to population, and assumes all eligible demand adopts pickup. Uncovered demand retains doorstep delivery. The baseline is the **existing pickup network**, not all-doorstep delivery.

| One-way cutoff | Existing coverage | Proposed coverage | Existing provider cost / 100 | Proposed provider cost / 100 | Additional siting saving / 100 |
|---|---:|---:|---:|---:|---:|
| 400 m | 26.9% | 75.3% | $89.21 | $78.96 | $10.25 |
| 800 m | 87.8% | 99.6% | $76.30 | $73.81 | $2.49 |

At 800 m, siting alone saves $2.49 per 100 existing parcels, or 3.3% of modeled provider expense. The separate all-doorstep benchmark is $94.90 per 100: its difference from $73.81 is the combined effect of delivery mode and location, not the siting effect alone. A lower 400 m cutoff serves fewer parcels by pickup, so its larger incremental improvement should not be read as a universally better cutoff.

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
| 50% | $4,547.55 |
| 100% | $9,095.11 |

The 50% case can fund at most $4,547.55 of total additional costs over that illustrative year before the incremental result becomes negative. It is a budget ceiling, not a forecast of annual profit. The annualization assumes savings scale linearly, with constant service times and carrier batches; it does not establish additional operational capacity.

### Optional growth and transition illustration

Assume 50 genuinely new orders/day, each contributing $0.50 after all per-order costs. Those are illustrative choices, not estimated adoption or a public Vinted fee. With a 50% retained share, annual operating headroom becomes $13,672.55. If total one-time transition cost is $10,000 and added recurring overhead is zero, first-year incremental benefit is $3,672.55. Change these values in Platform_Explorer.html or configs/platform_scenarios.json.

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
