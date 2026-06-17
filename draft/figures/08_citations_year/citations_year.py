#!/usr/bin/env python3
"""
Scatter plot: raw citation count (cited_by_count) by publication year.
Color = method category (same palette as fwci_year.py).
Marker shape = OpenAlex primary subfield.
Log y-axis; papers with 0 citations plotted at floor with dark outline.
Saves draft/figures/citations_year.pdf and citations_year.png.
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.lines as mlines
import numpy as np
from adjustText import adjust_text

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from review_data import (
    CAT_ORDER, CAT_COLORS,
    SUBFIELD_MARKERS, subfield_group,
    FIGURES_DIR,
    load_included,
)
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

data = load_included(with_fwci=True)

# ── Figure ────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(17, 11))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

CIT_FLOOR = 0.5
ax.set_yscale("log")
ax.set_ylim(0.3, 3000)

rng = np.random.default_rng(42)

n_null = sum(1 for d in data if d["cited_by_count"] is None)
n_zero = sum(1 for d in data if d["cited_by_count"] is not None and d["cited_by_count"] == 0)

dot_xs, dot_ys, texts = [], [], []

for d in data:
    if d["cited_by_count"] is None:
        continue
    x      = d["year"] + rng.uniform(-0.35, 0.35)
    y      = max(d["cited_by_count"], CIT_FLOOR)
    marker, size = SUBFIELD_MARKERS[subfield_group(d["subfield"])]
    ec = "#333333" if d["cited_by_count"] == 0 else "white"
    ew = 1.2       if d["cited_by_count"] == 0 else 0.5
    ax.scatter(x, y, color=d["cat_color"], marker=marker, s=size, zorder=4,
               edgecolors=ec, linewidths=ew, alpha=0.85)
    dot_xs.append(x)
    dot_ys.append(y)
    if d.get("tool_name"):
        t = ax.text(x, y, d["tool_name"],
                    ha="center", va="bottom",
                    fontsize=6.5, color="#333333", zorder=5)
        texts.append(t)

adjust_text(
    texts,
    x=dot_xs, y=dot_ys,
    ax=ax,
    arrowprops=dict(arrowstyle="-", color="#aaaaaa", lw=0.4),
    expand=(1.6, 2.2),
    force_text=(0.8, 0.8),
    force_static=(0.2, 0.2),
    force_explode=(0.5, 0.5),
    max_move=(200, 200),
    time_lim=30.0,
)

# ── Axes ──────────────────────────────────────────────────────────────────────
yticks = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]
ax.set_yticks(yticks)
ax.set_yticklabels([str(v) for v in yticks], fontsize=11)
ax.set_ylabel("Citation count (OpenAlex)", fontsize=12, labelpad=8)

years_present = sorted({d["year"] for d in data if d["year"]})
ax.set_xlim(min(years_present) - 0.7, max(years_present) + 0.7)
ax.set_xticks(years_present)
ax.set_xticklabels(years_present, fontsize=9, rotation=45, ha="right")
ax.set_xlabel("Publication year", fontsize=12, labelpad=6)

ax.yaxis.grid(True, which="both", color="#e0e0e0", linewidth=0.5, zorder=0)
ax.set_axisbelow(True)
for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)
ax.spines["left"].set_color("#aaaaaa")
ax.spines["bottom"].set_color("#aaaaaa")

parts = []
if n_null:
    parts.append(f"{n_null} papers without citation data (not shown)")
if n_zero:
    parts.append(f"{n_zero} with 0 citations plotted at {CIT_FLOOR} (dark outline)")
if parts:
    ax.text(0.01, 0.01, "  |  ".join(parts), transform=ax.transAxes,
            fontsize=8, color="#888888", va="bottom")

# ── Legends ───────────────────────────────────────────────────────────────────
active_cats = {d["cat"] for d in data if d["cited_by_count"] is not None}
cat_handles = [
    mpatches.Patch(facecolor=CAT_COLORS[cat], label=cat, alpha=0.85)
    for cat in CAT_ORDER if cat in active_cats
]

active_sfs = {subfield_group(d["subfield"]) for d in data if d["cited_by_count"] is not None}
sf_handles = [
    mlines.Line2D([], [], color="#555555", marker=m, linestyle="None",
                  markersize=7, label=sf)
    for sf, (m, _) in SUBFIELD_MARKERS.items() if sf in active_sfs
]

leg1 = ax.legend(handles=cat_handles,
                 title="Method category", title_fontsize=10,
                 fontsize=9, loc="upper left", framealpha=0.9,
                 edgecolor="#cccccc", bbox_to_anchor=(1.01, 1.0))
leg2 = ax.legend(handles=sf_handles,
                 title="Subfield (OpenAlex)", title_fontsize=10,
                 fontsize=9, loc="upper left", framealpha=0.9,
                 edgecolor="#cccccc", bbox_to_anchor=(1.01, 0.38))
ax.add_artist(leg1)

fig.subplots_adjust(left=0.07, right=0.78, top=0.96, bottom=0.10)
for ext in ("pdf", "png"):
    fig.savefig(FIGURES_DIR / f"citations_year.{ext}", dpi=200,
                bbox_inches="tight", facecolor="white")
print("Saved citations_year.pdf and citations_year.png")
