"""Unified publication-grade visual style for all 5 PICK presentation figures.

Pure figure area only (no outer slide title, subtitle, or footer caption).
ALL typography (Calibri / Carlito), axes, ticks, lines (solid/dashed/dotted),
curves, markers/dots, arrows, and frames are strictly pure black (#000000).
Tonal greyscale fills are used for statistical bars/bands, with restrained
cartographic washes reserved strictly for spatial map layers.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

FIG_W = 12.0
FIG_H = 5.2
DPI = 300

ROOT = Path(__file__).resolve().parents[1]
BLACK = "#000000"

C = {
    "black": BLACK,
    "grid": "#E5E7EB",
    # Neutral tonal fills for bars, histograms, bands, and map polygons
    "fill_dark": "#2B2F36",
    "fill_mid": "#9CA3AF",
    "fill_light": "#D1D5DB",
    "fill_band": "#E5E7EB",
    "fill_card": "#F8FAFC",
    "fill_knee": "#F3F4F6",
    # Restrained cartographic fills / walkshed washes (maps only)
    "block_fill": "#F4F5F7",
    "block_edge": "#D1D5DB",
    "street": "#D8DEE6",
    "sidewalk": "#B8C2CE",
    "crossing": "#7C8794",
    "dorm_fill": "#FDE68A",
    "ws_vinted": "#C0392B",
    "ws_vinted_bg": "#FDECEC",
    "ws_model": "#1F4E79",
    "ws_model_bg": "#DBEAFE",
}


def _resolve_calibri_family() -> list[str]:
    existing = {f.name for f in fm.fontManager.ttflist}
    if "Calibri" in existing:
        return ["Calibri", "Carlito", "DejaVu Sans"]
    cache_dir = ROOT / "cache" / "fonts"
    if cache_dir.exists():
        for ttf in sorted(cache_dir.glob("Carlito*.ttf")):
            fm.fontManager.addfont(str(ttf))
    else:
        ttc = Path("/System/Library/PrivateFrameworks/FontServices.framework/Versions/A/Resources/Fonts/ApplicationSupport/Carlito.ttc")
        if ttc.exists():
            fm.fontManager.addfont(str(ttc))
    return ["Calibri", "Carlito", "DejaVu Sans"]


def apply_style() -> None:
    families = _resolve_calibri_family()
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": families,
        "font.size": 10.0,
        "text.color": BLACK,
        "axes.titlesize": 12.0,
        "axes.titleweight": "bold",
        "axes.titlecolor": BLACK,
        "axes.labelsize": 10.5,
        "axes.labelcolor": BLACK,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "xtick.color": BLACK,
        "ytick.color": BLACK,
        "axes.edgecolor": BLACK,
        "axes.linewidth": 0.6,
        "grid.color": C["grid"],
        "grid.linewidth": 0.55,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.dpi": DPI,
        "legend.frameon": False,
        "legend.fontsize": 9.0,
    })


def new_slide_figure(height: float = FIG_H) -> plt.Figure:
    apply_style()
    return plt.figure(figsize=(FIG_W, height), dpi=DPI)


def style_chart_ax(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(BLACK)
    ax.spines["bottom"].set_color(BLACK)
    ax.spines["left"].set_linewidth(0.6)
    ax.spines["bottom"].set_linewidth(0.6)
    ax.tick_params(length=3.2, width=0.6, color=BLACK, labelcolor=BLACK)
    if grid_axis:
        ax.grid(axis=grid_axis, color=C["grid"], linewidth=0.55, zorder=0)
        ax.set_axisbelow(True)


def style_map_ax(ax: plt.Axes) -> None:
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor(BLACK)
        sp.set_linewidth(0.75)
    ax.set_facecolor("#FAFBFD")


def add_scalebar(ax: plt.Axes, length_m: float = 500.0, loc: str = "lower right",
                 pad_x: float = 0.04, pad_y: float = 0.05) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    w, h = x1 - x0, y1 - y0
    if "right" in loc:
        bx1 = x1 - pad_x * w
        bx0 = bx1 - length_m
    else:
        bx0 = x0 + pad_x * w
        bx1 = bx0 + length_m
    by = y0 + pad_y * h
    bar_h = 0.012 * h
    ax.add_patch(Rectangle((bx0 - 0.015 * w, by - 0.018 * h), length_m + 0.03 * w, 0.072 * h,
                           facecolor="white", edgecolor="none", alpha=0.92, zorder=19))
    ax.add_patch(Rectangle((bx0, by), length_m, bar_h, facecolor=BLACK, edgecolor="none", zorder=20))
    label = f"{int(length_m)} m" if length_m < 1000 else f"{length_m / 1000:g} km"
    ax.text((bx0 + bx1) / 2, by + bar_h + 0.012 * h, label, ha="center", va="bottom",
            fontsize=8.8, fontweight="bold", color=BLACK, zorder=21)


def save_slide_figure(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
