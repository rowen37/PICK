"""Access metrics beyond binary thresholds: choice, baseline deltas, decay, weekly open hours."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import access, hours


def choice_share(distances: access.Distances, site_ids, demand: pd.DataFrame, threshold: float, min_sites: int = 2) -> float:
    """Population share with at least `min_sites` sites within the walking threshold."""
    counts = distances.within(site_ids, demand["point_id"].tolist(), threshold)
    weight = demand["weight"].to_numpy()
    return float(weight[counts >= min_sites].sum() / weight.sum()) if weight.sum() else 0.0


def baseline_delta(distances: access.Distances, baseline_ids, network_ids, demand: pd.DataFrame, thresholds) -> dict:
    """Newly covered population and distance savings relative to a baseline network."""
    point_ids = demand["point_id"].tolist()
    weight = demand["weight"].to_numpy()
    d0 = distances.nearest(baseline_ids, point_ids)
    d1 = distances.nearest(network_ids, point_ids)
    out = {}
    for threshold in thresholds:
        newly = (d0 > threshold) & (d1 <= threshold)
        out[f"newly_covered_{threshold}"] = float(weight[newly].sum())
        saved = (d0 - d1)[(d0 <= threshold) & np.isfinite(d1)]
        out[f"median_saved_m_{threshold}"] = float(np.median(saved)) if len(saved) else float("nan")
    return out


def decay_access(distances: access.Distances, site_ids, demand: pd.DataFrame, beta: float) -> float:
    """Population-weighted gravity accessibility: sum of exp(-beta * walking distance) over the sites.

    A resident standing at an open site scores 1; the sum falls off with distance, so the
    measure rewards nearby sites and second choices instead of discarding everything past a cutoff.
    """
    matrix = distances.submatrix(site_ids, demand["point_id"].tolist())
    finite = np.isfinite(matrix)
    reached = np.where(finite, np.exp(-beta * np.where(finite, matrix, 0.0)), 0.0).sum(axis=0)
    weight = demand["weight"].to_numpy()
    return float(np.average(reached, weights=weight)) if weight.sum() else 0.0


def weekly_open_hours(distances: access.Distances, sites: pd.DataFrame, site_ids, demand: pd.DataFrame,
                      threshold: float, unknown_open: bool = False) -> np.ndarray:
    """Hours per week with at least one site within the threshold open, one value per demand point.

    Only parsed weekly schedules count in the base variant. With `unknown_open`, sites whose
    hours could not be parsed count as always open — the optimistic sensitivity variant.
    """
    point_ids = demand["point_id"].tolist()
    matrix = distances.submatrix(site_ids, point_ids)
    acc = np.zeros((len(point_ids), 7 * 1440), dtype=bool)
    for i, site_id in enumerate(site_ids):
        row = sites[sites["site_id"] == site_id]
        schedule = hours.from_json(row["hours_json"].iloc[0]) if len(row) else None
        mask = np.zeros((7, 1440), dtype=bool)
        if schedule:
            for day, spans in schedule.items():
                for start, end in spans:
                    mask[day, start:min(end, 1440)] = True
        elif unknown_open:
            mask[:] = True
        else:
            continue  # hours unknown: contributes nothing in the base variant
        acc[matrix[i] <= threshold] |= mask.reshape(-1)
    return acc.sum(axis=1) / 60.0


def weighted_median(values, weights) -> float:
    """Median of `values` under `weights`; half the weight lies at or below the result."""
    values, weights = np.asarray(values, dtype=float), np.asarray(weights, dtype=float)
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cumulative, cumulative[-1] / 2)])


def knee(values) -> int:
    """Knee of a monotone curve: the point with the largest distance to the chord joining both ends.

    Values are indexed by k = 1..n, so the return is a k, not a position.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n <= 2:
        return n
    x = np.arange(1, n + 1, dtype=float)
    (x1, y1), (x2, y2) = (x[0], values[0]), (x[-1], values[-1])
    distance = np.abs((y2 - y1) * x - (x2 - x1) * values + x2 * y1 - y2 * x1) / np.hypot(y2 - y1, x2 - x1)
    return int(np.argmax(distance) + 1)
