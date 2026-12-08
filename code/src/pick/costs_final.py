"""Transparent pickup scenarios, normalized to a configurable parcel count.

The carrier boundary is stationary delivery work in both modes. Pickup stop
minutes are divided by parcels delivered per stop; neither mode estimates a
vehicle route. Shop compensation is a provider payment, whereas shop labor is
a resource cost. The two are never added to the same account.

Fixed daily costs describe an open network and are incurred even at zero
adoption. They are allocated using actual daily parcel volume, independently
of the normalization count (usually 100 parcels).
"""
from __future__ import annotations

from dataclasses import dataclass, fields
import math


def _number(name: str, value: float, *, minimum: float = 0.0,
            maximum: float | None = None, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if (positive and value <= minimum) or (not positive and value < minimum):
        relation = "greater than" if positive else "at least"
        raise ValueError(f"{name} must be {relation} {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")


@dataclass(frozen=True)
class Network:
    """Coverage and round-trip minutes conditional on eligible residents.

    ``coverage`` is a proportion, not a percentage. ``sites`` counts open
    pickup sites; zero sites describes a closed network with zero coverage.
    """

    network: str
    label: str
    sites: int
    coverage: float
    roundtrip_min: float
    window: str = "any time"
    coverage_400: float | None = None

    def __post_init__(self) -> None:
        for name in ("network", "label", "window"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f"{name} must be a nonempty string")
        if isinstance(self.sites, bool) or not isinstance(self.sites, int) or self.sites < 0:
            raise ValueError("sites must be a nonnegative integer")
        _number("coverage", self.coverage, maximum=1.0)
        _number("roundtrip_min", self.roundtrip_min)
        if self.sites == 0 and self.coverage > 0:
            raise ValueError("a network with no sites cannot have positive coverage")
        if self.coverage_400 is not None:
            _number("coverage_400", self.coverage_400, maximum=1.0)
            if self.coverage_400 > self.coverage + 1e-12:
                raise ValueError("coverage_400 cannot exceed overall coverage")


@dataclass(frozen=True)
class Parameters:
    """Scenario assumptions; wages and fees are dollars, times are minutes.

    ``walk_fraction`` is the remaining fraction of a dedicated round trip.
    ``collection_min`` is resident queue plus service time per collection
    trip. ``shop_handling_min`` is shop labor per parcel. Adoption is the
    participating share of eligible demand, assumed spatially uniform.
    """

    parcels: float = 100
    carrier_wage: float = 28.47
    doorstep_min: float = 2
    pickup_stop_min: float = 5
    carrier_batch: float = 10
    shop_wage: float = 20
    shop_handling_min: float = 0.75
    shop_fee: float = 0.5
    value_time: float = 16.32
    walk_fraction: float = 1
    resident_batch: float = 1
    collection_min: float = 2
    adoption: float = 1
    fixed_daily: float = 0
    daily_parcels: float = 1000

    def __post_init__(self) -> None:
        for field in fields(self):
            _number(field.name, getattr(self, field.name))
        for name in ("parcels", "carrier_wage", "daily_parcels"):
            _number(name, getattr(self, name), positive=True)
        for name in ("carrier_batch", "resident_batch"):
            _number(name, getattr(self, name), minimum=1.0)
        for name in ("walk_fraction", "adoption"):
            _number(name, getattr(self, name), maximum=1.0)


def evaluate(network: Network, parameters: Parameters = Parameters()) -> dict[str, float]:
    """Return unrounded dollar/time accounts for ``parameters.parcels``.

    Resident hours include marginal walking and collection time. Provider
    cost includes shop compensation; resource cost replaces that payment
    with shop labor and adds monetized resident time. Both include the same
    explicitly assumed fixed operating cost, if the network is open.
    """
    p = parameters
    pickup_share = network.coverage * p.adoption
    pickup_parcels = p.parcels * pickup_share
    fallback_parcels = p.parcels - pickup_parcels
    baseline = p.parcels * p.doorstep_min * p.carrier_wage / 60
    fallback_carrier_cost = fallback_parcels * p.doorstep_min * p.carrier_wage / 60
    pickup_carrier_cost = pickup_parcels * p.pickup_stop_min / p.carrier_batch * p.carrier_wage / 60
    carrier_cost = fallback_carrier_cost + pickup_carrier_cost
    resident_hours = pickup_parcels * (network.roundtrip_min * p.walk_fraction + p.collection_min) / p.resident_batch / 60
    resident_cost = resident_hours * p.value_time
    shop_resource = pickup_parcels * p.shop_handling_min * p.shop_wage / 60
    shop_compensation = pickup_parcels * p.shop_fee
    fixed_allocated = p.parcels * p.fixed_daily / p.daily_parcels if network.sites > 0 else 0.0
    provider_cost = carrier_cost + shop_compensation + fixed_allocated
    resource_cost = carrier_cost + shop_resource + resident_cost + fixed_allocated
    return {
        "baseline": baseline,
        "provider_cost": provider_cost,
        "resident_hours": resident_hours,
        "resident_cost": resident_cost,
        "resource_cost": resource_cost,
        "carrier_cost": carrier_cost,
        "shop_resource": shop_resource,
        "shop_compensation": shop_compensation,
        "fixed_allocated": fixed_allocated,
        "pickup_parcels": pickup_parcels,
        "fallback_parcels": fallback_parcels,
        "provider_savings": baseline - provider_cost,
        "resource_savings": baseline - resource_cost,
        "pickup_share": pickup_share,
        "pickup_carrier_cost": pickup_carrier_cost,
        "fallback_carrier_cost": fallback_carrier_cost,
    }


def break_even(network: Network, parameters: Parameters = Parameters()) -> dict[str, float | None]:
    """Analytical equality thresholds with all other assumptions held fixed.

    Walk-fraction and fee limits are raw: negative values mean that even
    zero walking/fee fails; a walk limit above one allows a dedicated trip.
    ``None`` means an undefined or unattainable threshold. When resident
    time has no walking component, its walk-fraction threshold is undefined.

    Minimum daily volume holds adoption fixed; minimum adoption holds daily
    volume fixed. They require positive variable savings per diverted
    parcel. With positive savings and no fixed cost, their threshold is zero.
    ``minimum_adoption_provider_raw`` preserves a threshold above 100%,
    while ``minimum_adoption_provider`` is None in that infeasible case.
    """
    p = parameters
    result = evaluate(network, p)
    count = result["pickup_parcels"]
    door = p.doorstep_min * p.carrier_wage / 60
    pickup = p.pickup_stop_min / p.carrier_batch * p.carrier_wage / 60
    shop = p.shop_handling_min * p.shop_wage / 60
    resident = (network.roundtrip_min * p.walk_fraction + p.collection_min) / p.resident_batch * p.value_time / 60
    fixed_daily = p.fixed_daily if network.sites > 0 else 0.0
    fixed_per_pickup = result["fixed_allocated"] / count if count > 0 else None
    required_door = max_walk = max_fee = None
    if fixed_per_pickup is not None:
        required_door = (pickup + shop + resident + fixed_per_pickup) * 60 / p.carrier_wage
        collection = p.collection_min / p.resident_batch * p.value_time / 60
        walking = network.roundtrip_min / p.resident_batch * p.value_time / 60
        if walking > 0:
            max_walk = (door - pickup - shop - collection - fixed_per_pickup) / walking
        max_fee = door - pickup - fixed_per_pickup

    variable_gain = door - pickup - p.shop_fee
    minimum_volume = minimum_adoption = raw_adoption = None
    if network.coverage > 0 and variable_gain > 0:
        raw_adoption = fixed_daily / (p.daily_parcels * network.coverage * variable_gain)
        if raw_adoption <= 1:
            minimum_adoption = raw_adoption
        if p.adoption > 0:
            minimum_volume = fixed_daily / (network.coverage * p.adoption * variable_gain)

    return {
        "required_doorstep_min_resource": required_door,
        "max_walk_fraction_resource": max_walk,
        "max_shop_fee_provider": max_fee,
        "minimum_daily_volume_provider": minimum_volume,
        "minimum_adoption_provider": minimum_adoption,
        "minimum_adoption_provider_raw": raw_adoption,
    }
