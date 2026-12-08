"""Scenario evaluation on the distance matrix: which sites count, and who is covered."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


class Distances:
    """Dense walking-distance matrix (sites x demand points), infinite beyond the cutoff."""

    def __init__(self, matrix: np.ndarray, sites: list[str], demand: list[str]) -> None:
        self.matrix = matrix
        self.site_index = {site: i for i, site in enumerate(sites)}
        self.demand_index = {point: i for i, point in enumerate(demand)}

    @classmethod
    def load(cls, processed: Path) -> "Distances":
        with np.load(processed / "distances.npz") as data:
            matrix = data["matrix"]
        index = json.loads((processed / "distances_index.json").read_text(encoding="utf-8"))
        return cls(matrix, index["sites"], index["demand"])

    def _rows(self, site_ids, point_ids) -> np.ndarray:
        rows = [self.site_index[site] for site in site_ids]
        columns = [self.demand_index[point] for point in point_ids]
        return self.matrix[np.ix_(rows, columns)] if rows else np.full((0, len(columns)), np.inf)

    def submatrix(self, site_ids, point_ids) -> np.ndarray:
        """Rows for these sites and columns for these demand points, in the given order."""
        return self._rows(site_ids, point_ids)

    def nearest(self, site_ids, point_ids) -> np.ndarray:
        """Distance from each demand point to its nearest of the sites (infinite when there is none)."""
        if not site_ids:
            return np.full(len(point_ids), np.inf)
        return self._rows(site_ids, point_ids).min(axis=0)

    def nearest_site(self, site_ids, point_ids) -> list:
        """For each demand point, which of the sites is nearest (None when none is within reach)."""
        if not site_ids:
            return [None] * len(point_ids)
        rows = self._rows(site_ids, point_ids)
        best = rows.argmin(axis=0)
        return [site_ids[i] if np.isfinite(rows[best[j], j]) else None for j, i in enumerate(best)]

    def within(self, site_ids, point_ids, threshold: float) -> np.ndarray:
        """Number of the sites within a walking threshold of each demand point."""
        if not site_ids:
            return np.zeros(len(point_ids), dtype=int)
        return (self._rows(site_ids, point_ids) <= threshold).sum(axis=0)


def available_sites(sites: pd.DataFrame, source: str, window: str | None = None, unknown_open: bool = True) -> list[str]:
    """Active sites of one source, optionally restricted to those open at a time window.

    Hours that could not be parsed count as open unless `unknown_open` is False.
    """
    mask = sites["active"].astype(bool) & (sites["source"] == source)
    if window:
        open_flag = sites[f"open_{window}"]
        mask &= open_flag.where(open_flag.notna(), unknown_open).astype(bool).to_numpy()
    return sites.loc[mask, "site_id"].tolist()


def coverage(distances: Distances, site_ids: list[str], demand: pd.DataFrame, thresholds) -> dict:
    """Reach and coverage of one demand model: nearest-distance stats and population within each threshold."""
    nearest = distances.nearest(site_ids, demand["point_id"])
    weight = demand["weight"].to_numpy()
    total = weight.sum()
    reached = np.isfinite(nearest)
    return {
        "sites": len(site_ids),
        "reached_share": float(weight[reached].sum() / total),
        "median_m": float(np.median(nearest[reached])) if reached.any() else float("nan"),
        **{f"covered_{t}": float(weight[nearest <= t].sum() / total) for t in thresholds},
    }


def network_table(distances: Distances, sites: pd.DataFrame, demand: pd.DataFrame, networks: dict, thresholds, windows) -> pd.DataFrame:
    """Coverage of every named network (site ids by time window) for every demand model and threshold.

    `networks` maps a name to {window_id_or_None: [site ids]}; `demand` holds both models.
    """
    rows = []
    for model, points in demand.groupby("model"):
        point_ids = points["point_id"].tolist()
        for name, by_window in networks.items():
            for window, site_ids in by_window.items():
                stats = coverage(distances, site_ids, points, thresholds)
                rows.append({"network": name, "model": model, "window": window or "any time", **stats})
    return pd.DataFrame(rows)


def windows_for(sites: pd.DataFrame, source: str, cfg: dict, unknown_open: bool = True) -> dict[str | None, list[str]]:
    """Site ids of one source for "any time" and for each configured time window."""
    return {None: available_sites(sites, source, None, unknown_open),
            **{window["id"]: available_sites(sites, source, window["id"], unknown_open) for window in cfg["time_windows"]}}
