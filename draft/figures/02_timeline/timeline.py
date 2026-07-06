#!/usr/bin/env python3
"""
Timeline of strain-level metagenomics tools, annotated by method type.
Generates draft/figures/timeline.pdf and timeline.png.
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from collections import defaultdict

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
    ("Reference-based",  ["SNV profiling", "Population genetics", "Strain tracking",
                          "Abundance / deconvolution", "Pangenome-based"]),
    ("De novo",          ["SR assembly", "LR assembly / phasing",
                          "Hybrid assembly"]),
    ("Downstream",       ["Downstream analysis"]),
]

# ── Layout helpers ─────────────────────────────────────────────────────────────

cat_to_y = {cat: i for i, cat in enumerate(reversed(CATEGORIES))}

# Collect tools per (category, year) cell
groups: dict[tuple, list[str]] = defaultdict(list)
for name, year, cat in TOOLS:
    groups[(cat, year)].append(name)


# ── Figure ─────────────────────────────────────────────────────────────────────

fig, ax = plt.subplots(figsize=(30, 19))
fig.patch.set_facecolor("white")

YEAR_MIN, YEAR_MAX = 2005, 2027
ax.set_xlim(YEAR_MIN + 0.5, YEAR_MAX - 0.2)
ax.set_ylim(-0.7, len(CATEGORIES) - 0.05)

# ── Swimlane backgrounds ───────────────────────────────────────────────────────
for cat in CATEGORIES:
    y = cat_to_y[cat]
    color = COLORS[cat]
    ax.axhspan(y - 0.5, y + 0.5, alpha=0.08, color=color, zorder=0, linewidth=0)

# ── Vertical year grid ─────────────────────────────────────────────────────────
for yr in range(2006, 2027):
    ax.axvline(yr, color="#cccccc", linewidth=0.6, zorder=1)

# ── One aggregated point per (category, year) cell ────────────────────────────
# Tools sharing a category and publication year are gathered into a single point.
# Point size encodes how many tools that point represents; a small index links it
# to the numbered tool key printed below the plot.
cells = [(year, cat, sorted(names)) for (cat, year), names in groups.items()]
# index order = reading order of the key: by year, then top lane first
cells.sort(key=lambda c: (c[0], -cat_to_y[c[1]]))
cell_index = {(cat, year): n for n, (year, cat, _names) in enumerate(cells, start=1)}


def dot_size(n: int) -> float:
    """Marker area proportional to the number of tools in the cell."""
    return 120 * n


for year, cat, names in cells:
    y = cat_to_y[cat]
    ax.scatter(year, y, s=dot_size(len(names)), color=COLORS[cat],
               edgecolors="white", linewidths=1.0, zorder=6)
    ax.text(year + 0.13, y + 0.15, str(cell_index[(cat, year)]),
            ha="left", va="bottom", fontsize=15, fontweight="bold",
            color="#222222", zorder=8,
            path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])

# ── Y-axis: category labels ────────────────────────────────────────────────────
ax.set_yticks(list(cat_to_y.values()))
ax.set_yticklabels(list(cat_to_y.keys()), fontsize=26)
ax.tick_params(axis="y", length=0, pad=4)

# ── Group brackets on the right ───────────────────────────────────────────────
bracket_x = YEAR_MAX - 0.25
bracket_lw = 2.5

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
            ha="left", va="center", fontsize=24,
            fontstyle="italic", color="#333333",
            clip_on=False)

# ── X-axis ─────────────────────────────────────────────────────────────────────
ax.set_xticks(range(2006, 2027))
ax.set_xticklabels(range(2006, 2027), fontsize=20)
ax.set_xlabel("Year of publication", fontsize=26, labelpad=6)

# ── Spines ─────────────────────────────────────────────────────────────────────
for spine in ("top", "right", "left"):
    ax.spines[spine].set_visible(False)
ax.spines["bottom"].set_color("#888888")

# ── Legend ─────────────────────────────────────────────────────────────────────
method_handles = [
    mpatches.Patch(facecolor=COLORS[cat], label=cat, alpha=0.85)
    for cat in CATEGORIES
]
fig.legend(
    handles=method_handles,
    title="Method type",
    title_fontsize=20,
    fontsize=18,
    loc="upper left",
    bbox_to_anchor=(0.055, 0.265),
    framealpha=0.9,
    edgecolor="#cccccc",
    ncol=5,
)

# ── Point-size reference (marker area grows with the number of tools) ──────────
_counts = sorted({len(names) for _, _, names in cells} | {1})
size_reps = [_counts[0], _counts[len(_counts) // 2], _counts[-1]]
size_handles = [ax.scatter([], [], s=dot_size(c), color="#9e9e9e",
                           edgecolors="white", linewidths=1.0) for c in size_reps]
fig.legend(
    size_handles, [str(c) for c in size_reps],
    title="Methods per year",
    title_fontsize=20, fontsize=18,
    loc="upper left", bbox_to_anchor=(0.70, 0.265),
    framealpha=0.9, edgecolor="#cccccc",
    ncol=len(size_reps), labelspacing=1.4, handletextpad=0.8,
    columnspacing=2.2, borderpad=0.9,
)

# ── Numbered tool key (point index -> tool names) ──────────────────────────────
key_handles = [Line2D([], [], linestyle="none") for _ in cells]
key_labels = [f"{n}. " + ", ".join(names)
              for n, (year, cat, names) in enumerate(cells, start=1)]
fig.legend(
    key_handles, key_labels,
    title=r"Method key (point index $\rightarrow$ methods)",
    title_fontsize=18,
    loc="upper left", bbox_to_anchor=(0.055, 0.18),
    ncol=6, fontsize=12,
    handlelength=0, handletextpad=0.0,
    columnspacing=1.8, labelspacing=0.3,
    frameon=False,
)

plt.tight_layout(rect=[0, 0.30, 0.94, 1])

plt.savefig(FIGURES_DIR / "timeline.pdf", bbox_inches="tight")
plt.savefig(FIGURES_DIR / "timeline.png", dpi=200, bbox_inches="tight")
print("Saved timeline.pdf and timeline.png")
