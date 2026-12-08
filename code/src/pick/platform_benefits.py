"""Incremental platform benefit from a like-for-like network comparison.

The inherited provider account is a composite carrier/shop-payment account,
not observed platform revenue. Only an assumed share ``alpha`` is retained
by the platform. New-order margin must already subtract every incremental
variable cost, including delivery and shop compensation. Moving an existing
doorstep parcel to pickup never creates a new order in this model.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

from pick.costs_final import Network, Parameters, evaluate


def _finite(name: str, value: float, *, minimum: float | None = None) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


@dataclass(frozen=True)
class PlatformScenario:
    """Constant daily flows, one horizon, and one total upfront cost.

    Values are illustrative 2023-benchmark USD. ``site_fixed_per_day`` is a
    common per-site rate: equal site counts cancel even if this rate is
    positive. Central fixed cost is the signed proposed-minus-current change.
    ``transition_cost_total`` includes all specified setup/transition costs
    over the horizon and is charged once. No discounting, ramp-up or tax is
    modeled; ``payback_days`` additionally assumes this total is paid upfront.
    """

    existing_parcels_per_day: float = 1000
    horizon_days: float = 365
    alpha: float = 0.5
    new_orders_per_day: float = 0
    net_margin_per_new_order: float = 0
    site_fixed_per_day: float = 0
    incremental_central_fixed_per_day: float = 0
    transition_cost_total: float = 0

    def __post_init__(self) -> None:
        signed = {"net_margin_per_new_order", "incremental_central_fixed_per_day"}
        for field in fields(self):
            _finite(field.name, getattr(self, field.name),
                    minimum=None if field.name in signed else 0)
        if self.horizon_days <= 0:
            raise ValueError("horizon_days must be positive")
        if self.alpha > 1:
            raise ValueError("alpha must be at most 1")


def provider_bridge(current: Network, proposed: Network,
                    parameters: Parameters = Parameters()) -> dict[str, float]:
    """Compare variable provider costs for the same 100 existing parcels.

    Callers must match population, threshold and hours policy in source rows.
    Fixed network overhead is stripped from both inherited evaluations and
    represented explicitly in ``evaluate_platform``. Resident time and shop
    resource labor are not platform cash flows. Shop payments are included
    once inside the inherited provider account.
    """
    if current.window != proposed.window:
        raise ValueError("network windows must match")
    variable = replace(parameters, parcels=100, fixed_daily=0)
    old = evaluate(current, variable)
    new = evaluate(proposed, variable)
    saving = old["provider_cost"] - new["provider_cost"]
    return {
        "current_provider_cost_per_100": old["provider_cost"],
        "proposed_provider_cost_per_100": new["provider_cost"],
        "provider_saving_per_100": saving,
        "provider_saving_per_existing_parcel": saving / 100,
        "current_pickup_share": old["pickup_share"],
        "proposed_pickup_share": new["pickup_share"],
        "extra_eligible_migration_share": new["pickup_share"] - old["pickup_share"],
    }


def evaluate_platform(provider_saving_per_existing_parcel: float,
                      current_sites: int, proposed_sites: int,
                      scenario: PlatformScenario = PlatformScenario()) -> dict[str, float | None]:
    """Return unrounded incremental flows; a negative benefit is a loss.

    Net benefit = T * (N * provider_saving * alpha + new_orders * net_margin
                      - ((proposed_sites-current_sites) * site_fixed
                         + incremental_central_fixed)) - transition_total.

    Break-even new orders/day includes recovery of transition_total within
    T, holding all other inputs fixed. It is zero if no new orders are needed
    and None when a deficit cannot be closed with nonpositive new-order
    margin. Maximum affordable transition cost is None if even zero setup
    cost cannot break even. Simple payback is None for nonpositive operating
    flow; otherwise it may exceed T and does not assert payback within T.
    """
    _finite("provider_saving_per_existing_parcel", provider_saving_per_existing_parcel)
    for name, value in (("current_sites", current_sites), ("proposed_sites", proposed_sites)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    s = scenario
    provider_saving = s.existing_parcels_per_day * provider_saving_per_existing_parcel
    retained = provider_saving * s.alpha
    growth = s.new_orders_per_day * s.net_margin_per_new_order
    site_fixed = (proposed_sites - current_sites) * s.site_fixed_per_day
    fixed = site_fixed + s.incremental_central_fixed_per_day
    flow = retained + growth - fixed
    headroom = flow * s.horizon_days
    required_growth_contribution = fixed + s.transition_cost_total / s.horizon_days - retained
    if required_growth_contribution <= 0:
        break_even_orders = 0.0
    elif s.net_margin_per_new_order > 0:
        break_even_orders = required_growth_contribution / s.net_margin_per_new_order
    else:
        break_even_orders = None
    return {
        "provider_saving_per_day": provider_saving,
        "retained_saving_per_day": retained,
        "new_order_contribution_per_day": growth,
        "incremental_site_fixed_per_day": site_fixed,
        "incremental_fixed_per_day": fixed,
        "operating_flow_per_day": flow,
        "operating_headroom_total": headroom,
        "net_incremental_benefit_total": headroom - s.transition_cost_total,
        "break_even_new_orders_per_day": break_even_orders,
        "max_affordable_transition_cost": headroom if headroom >= 0 else None,
        "payback_days": s.transition_cost_total / flow if flow > 0 else None,
    }
