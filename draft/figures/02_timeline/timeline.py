#!/usr/bin/env python3
"""
Timeline of strain-level metagenomics tools, annotated by method type.
Generates draft/figures/timeline.pdf and timeline.png.
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from collections import defaultdict
from adjustText import adjust_text

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from review_data import CAT_ORDER, CAT_COLORS, FIGURES_DIR, load_included
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

# ── Tool data (derived from the systematic review JSON) ───────────────────────
TOOLS = [(r["tool_name"], r["year"], r["cat"]) for r in load_included()
         if r["tool_name"] and r["year"]]

CATEGORIES = CAT_ORDER
COLORS      = CAT_COLORS

# Broad method group brackets drawn on the right
GROUPS = [
    ("Reference-based",  ["SNV profiling", "Strain tracking",
                          "Abundance / deconvolution", "Pangenome-based"]),
    ("De novo",          ["SR assembly", "LR assembly / phasing",
                          "Hybrid assembly"]),
    ("Downstream",       ["Downstream analysis"]),
]

# ── Layout helpers ─────────────────────────────────────────────────────────────

cat_to_y = {cat: i for i, cat in enumerate(reversed(CATEGORIES))}

# Collect tools per (category, year) to compute vertical offsets
groups: dict[tuple, list[str]] = defaultdict(list)
for name, year, cat in TOOLS:
    groups[(cat, year)].append(name)


def stagger_offsets(n: int, band: float = 0.65) -> list[float]:
    if n == 1:
        return [0.0]
    return list(np.linspace(-band / 2, band / 2, n))


# ── Figure ─────────────────────────────────────────────────────────────────────

fig, ax = plt.subplots(figsize=(22, 20))
fig.patch.set_facecolor("white")

YEAR_MIN, YEAR_MAX = 2005, 2027
ax.set_xlim(YEAR_MIN + 0.5, YEAR_MAX - 0.2)
ax.set_ylim(-0.7, len(CATEGORIES) - 0.3)

# ── Swimlane backgrounds ───────────────────────────────────────────────────────
for cat in CATEGORIES:
    y = cat_to_y[cat]
    color = COLORS[cat]
    ax.axhspan(y - 0.5, y + 0.5, alpha=0.08, color=color, zorder=0, linewidth=0)

# ── Vertical year grid ─────────────────────────────────────────────────────────
for yr in range(2006, 2027):
    ax.axvline(yr, color="#cccccc", linewidth=0.6, zorder=1)

# ── Plot tools ─────────────────────────────────────────────────────────────────
dot_xs, dot_ys, texts = [], [], []

for (cat, year), names in groups.items():
    base_y = cat_to_y[cat]
    color = COLORS[cat]
    offsets = stagger_offsets(len(names))

    for name, offset in zip(names, offsets):
        y = base_y + offset
        ax.scatter(year, y, color=color, s=50, zorder=6,
                   edgecolors="white", linewidths=0.6)
        dot_xs.append(year)
        dot_ys.append(y)
        t = ax.text(year, y + 0.06, name,
                    ha="center", va="bottom",
                    fontsize=10, color="#222222",
                    fontfamily="DejaVu Sans",
                    zorder=7)
        texts.append(t)

adjust_text(
    texts,
    x=dot_xs, y=dot_ys,
    target_x=dot_xs, target_y=dot_ys,
    ax=ax,
    arrowprops=dict(arrowstyle="-", color="#aaaaaa", lw=0.5),
    expand=(1.6, 2.2),
    force_text=(0.8, 0.6),
    force_static=(0.2, 0.2),
    force_pull=(0.01, 0.03),
    force_explode=(0.5, 0.5),
    max_move=(300, 100),
    time_lim=30.0,
)

# ── Y-axis: category labels ────────────────────────────────────────────────────
ax.set_yticks(list(cat_to_y.values()))
ax.set_yticklabels(list(cat_to_y.keys()), fontsize=13)
ax.tick_params(axis="y", length=0, pad=4)

# ── Group brackets on the right ───────────────────────────────────────────────
bracket_x = YEAR_MAX - 0.25
bracket_lw = 1.8

for group_label, member_cats in GROUPS:
    ys = [cat_to_y[c] for c in member_cats]
    y_lo, y_hi = min(ys) - 0.45, max(ys) + 0.45
    y_mid = (y_lo + y_hi) / 2

    ax.plot([bracket_x, bracket_x], [y_lo, y_hi],
            color="#555555", lw=bracket_lw,
            clip_on=False, transform=ax.transData, zorder=8)
    for y_tick in (y_lo, y_hi):
        ax.plot([bracket_x, bracket_x + 0.08], [y_tick, y_tick],
                color="#555555", lw=bracket_lw,
                clip_on=False, transform=ax.transData, zorder=8)
    ax.text(bracket_x + 0.18, y_mid, group_label,
            ha="left", va="center", fontsize=13,
            fontstyle="italic", color="#333333",
            clip_on=False)

# ── X-axis ─────────────────────────────────────────────────────────────────────
ax.set_xticks(range(2006, 2027))
ax.set_xticklabels(range(2006, 2027), fontsize=11)
ax.set_xlabel("Year of first publication", fontsize=13, labelpad=6)

# ── Spines ─────────────────────────────────────────────────────────────────────
for spine in ("top", "right", "left"):
    ax.spines[spine].set_visible(False)
ax.spines["bottom"].set_color("#888888")

# ── Legend ─────────────────────────────────────────────────────────────────────
legend_handles = [
    mpatches.Patch(facecolor=COLORS[cat], label=cat, alpha=0.85)
    for cat in CATEGORIES
]
fig.legend(
    handles=legend_handles,
    title="Method type",
    title_fontsize=13,
    fontsize=12,
    loc="lower center",
    bbox_to_anchor=(0.46, -0.04),
    framealpha=0.9,
    edgecolor="#cccccc",
    ncol=3,
)

plt.tight_layout(rect=[0, 0.08, 0.93, 1])

plt.savefig(FIGURES_DIR / "timeline.pdf", bbox_inches="tight")
plt.savefig(FIGURES_DIR / "timeline.png", dpi=200, bbox_inches="tight")
print("Saved timeline.pdf and timeline.png")
