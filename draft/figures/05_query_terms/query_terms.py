#!/usr/bin/env python3
"""
Horizontal bar chart showing, for each OpenAlex query term:
  - light gray bar  : % of all 924 retrieved articles containing the term
  - colored bar     : % of 99 included articles containing the term
  - diamond marker  : n_unique (included articles where this is the sole
                      matching term in its group — unique recovery contribution)

Terms grouped by query group, sorted by n_included descending within each group.
Saves draft/figures/query_terms.pdf and query_terms.png.
"""

import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from review_data import FIGURES_DIR, RESULTS_DIR, GROUP_COLORS as _GROUP_COLORS, load_included
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

# ── Data ──────────────────────────────────────────────────────────────────────
N_ALL      = 924
N_INCLUDED = len(load_included())

rows = []
with open(RESULTS_DIR / "query_term_analysis.csv") as f:
    for row in csv.DictReader(f):
        rows.append({
            "group":      row["group"],
            "label":      row["label"],
            "n_all":      int(row["n_all"]),
            "n_included": int(row["n_included"]),
            "n_unique":   int(row["n_unique"]),
            "pct_all":    int(row["n_all"])      / N_ALL      * 100,
            "pct_inc":    int(row["n_included"]) / N_INCLUDED * 100,
        })

GROUP_ORDER = [
    "Strain/variation",
    "Action / output",
    "Metagenomics domain",
    "Novelty / tool",
    "NOT (exclusion)",
]

GROUP_COLORS = {**_GROUP_COLORS, "NOT (exclusion)": "#BAB0AC",
}

# Sort within each group by n_all descending
by_group: dict[str, list] = {g: [] for g in GROUP_ORDER}
for r in rows:
    by_group[r["group"]].append(r)
for g in GROUP_ORDER:
    by_group[g].sort(key=lambda r: r["n_included"], reverse=True)

# Build flat ordered list (bottom-to-top for horizontal bar chart)
ordered = []
for g in reversed(GROUP_ORDER):
    ordered.extend(reversed(by_group[g]))

labels    = [r["label"]    for r in ordered]
pct_all   = [r["pct_all"]  for r in ordered]
pct_inc   = [r["pct_inc"]  for r in ordered]
n_unique  = [r["n_unique"] for r in ordered]
colors    = [GROUP_COLORS[r["group"]] for r in ordered]
n         = len(ordered)
ys        = np.arange(n)

# ── Figure ────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(11, 13))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

BAR_H = 0.6

# Gray background bars (% of all retrieved)
ax.barh(ys, pct_all, height=BAR_H, color="#dddddd", zorder=2, label="% of 924 retrieved")

# Colored foreground bars (% of included)
ax.barh(ys, pct_inc, height=BAR_H, color=colors, alpha=0.88, zorder=3,
        label="% of 99 included")

# Diamond markers for n_unique > 0
for i, (y, nu, pi) in enumerate(zip(ys, n_unique, pct_inc)):
    if nu > 0:
        ax.scatter(pi + 0.8, y, marker="D", s=28, color=colors[i],
                   edgecolors="white", linewidths=0.5, zorder=5)
        ax.text(pi + 1.6, y, str(nu), va="center", fontsize=6.5,
                color="#555555")

# ── Group separators and labels ───────────────────────────────────────────────
cumulative = 0
for g in reversed(GROUP_ORDER):
    size = len(by_group[g])
    y_lo = cumulative - 0.5
    y_hi = cumulative + size - 0.5
    y_mid = (y_lo + y_hi) / 2
    ax.axhspan(y_lo, y_hi, alpha=0.04, color=GROUP_COLORS[g], zorder=1)
    ax.axhline(y_hi, color="#cccccc", linewidth=0.6, zorder=1)
    ax.text(-2, y_mid, g, ha="right", va="center", fontsize=8,
            color=GROUP_COLORS[g], fontweight="bold", clip_on=False)
    cumulative += size

# ── Axes ──────────────────────────────────────────────────────────────────────
ax.set_yticks(ys)
ax.set_yticklabels(labels, fontsize=7.5, fontfamily="monospace")
ax.set_xlim(0, 105)
ax.set_xlabel("Articles containing term (%)", fontsize=11)
ax.xaxis.grid(True, color="#e8e8e8", linewidth=0.5, zorder=0)
ax.set_axisbelow(True)
for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)
ax.spines["left"].set_color("#aaaaaa")
ax.spines["bottom"].set_color("#aaaaaa")

# ── Legend ────────────────────────────────────────────────────────────────────
handles = [
    mpatches.Patch(facecolor="#dddddd", label="Retrieved (n = 924)"),
    mpatches.Patch(facecolor="#888888", alpha=0.88, label="Included (n = 99)"),
    plt.scatter([], [], marker="D", s=28, color="#555555",
                edgecolors="white", linewidths=0.5,
                label="Unique recovery (n)"),
]
ax.legend(handles=handles, fontsize=8, loc="lower right",
          framealpha=0.9, edgecolor="#cccccc")

fig.subplots_adjust(left=0.22, right=0.97, top=0.97, bottom=0.07)
for ext in ("pdf", "png"):
    fig.savefig(FIGURES_DIR / f"query_terms.{ext}", dpi=200,
                bbox_inches="tight", facecolor="white")
print("Saved query_terms.pdf and query_terms.png")
