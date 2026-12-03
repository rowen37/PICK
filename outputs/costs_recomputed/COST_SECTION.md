# Cost estimation and feasibility

> Platform update: see [the platform benefit section](../platform_benefits/COST_SECTION.md) for location-only savings, retained contribution, genuine order growth and transition costs. The resource account below remains separate.

We compare small-parcel doorstep delivery with shop-based collection using a rebuilt population-weighted walking-distance matrix for University City. Both population models represent the same 53,323 residents and are evaluated separately. The current locator contains 18 active Vinted points. Our main comparison uses 18 candidate shops selected by a walking-distance p-median heuristic; it is a geographic benchmark, not a globally optimal or cost-optimal deployment.

At 800 m, the residential-property model gives coverage of 87.8% for Vinted and 99.6% for the selected shops. Mean round-trip walks among covered residents are 13.84 and 8.58 minutes. We normalize costs to 100 hypothetical parcels and assume population-proportional demand, with doorstep service retained for uncovered residents and nonadopters.

The reference uses a verified 2023 Philadelphia carrier wage of $28.47/hour and an assumed resident time value of $16.32/hour. Two minutes of doorstep service, a five-minute pickup stop shared across ten parcels, $0.25 of shop labor per parcel, a $0.50 equivalent shop payment and two minutes of resident collection time are illustrative inputs. The actual Vinted fee and local service times remain unverified.

We distinguish provider expense from modeled resource cost. The provider account includes shop payment; the resource account replaces that transfer with shop labor and adds resident time. Under dedicated one-parcel collection, provider expense is $76.30 for Vinted and $73.81 for the selected shops, compared with $94.90 for all doorstep. Modeled resource costs are $432.65 and $335.58, so provider savings alone do not establish an overall resource saving.

If collection adds only 25% of a dedicated round trip and residents collect two parcels, resource costs fall to $119.55 and $105.07. In that scenario, break-even requires at least 2.59 and 2.22 avoided doorstep minutes per parcel. Pickup's feasibility therefore depends on avoidable service work, trip linking, parcel batching and handling arrangements. The estimates exclude vehicle routing, benefits, full storage costs and emissions; they are conditional cost comparisons rather than observed budgets or demand forecasts.

Sources: [BLS](https://www.bls.gov/oes/2023/may/oes_37980.htm), [Vinted partner information](https://vintedgo.com/en/become-a-partner?country=us&region=usa), and the rebuilt PICK spatial inputs. See RECOMPUTED_RESULTS.md and provenance.json for definitions, full assumptions and input hashes.
