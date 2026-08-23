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
from review_data import CAT_ORDER, APPROACH_ORDER, APPROACH_COLORS, FIGURES_DIR, load_included
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

# ── Tool data (derived from the systematic review JSON) ───────────────────────
# Category (row) reflects the tool's functional objective; color reflects its
# approach (reference-based / de novo / hybrid). These two axes are not fully
# aligned in the underlying data -- a handful of tools solve a "reference-based
# flavoured" problem (e.g. SNV profiling) without a reference, or vice versa --
# so approach is encoded per point rather than assumed from the row.
TOOLS = [(r["tool_name"], r["year"], r["cat"], r["approach_display"]) for r in load_included()
         if r["tool_name"] and r["year"]]

CATEGORIES = CAT_ORDER

# Small fixed vertical offset per approach within a category lane, so that
# points of different approaches sharing the same (category, year) don't fully
# overlap. Categories dominated by one approach show a single, tidy sub-row;
# categories with mixed approaches visibly split into sub-rows.
APPROACH_OFFSET = {"Reference-based": -0.15, "De novo": 0.0, "Hybrid": 0.15}

# ── Layout helpers ─────────────────────────────────────────────────────────────

cat_to_y = {cat: i for i, cat in enumerate(reversed(CATEGORIES))}

# Collect tools per (category, year, approach) cell
groups: dict[tuple, list[str]] = defaultdict(list)
for name, year, cat, approach in TOOLS:
    groups[(cat, year, approach)].append(name)


# ── Figure ─────────────────────────────────────────────────────────────────────

fig, ax = plt.subplots(figsize=(30, 19))
fig.patch.set_facecolor("white")

YEAR_MIN, YEAR_MAX = 2005, 2027
ax.set_xlim(YEAR_MIN + 0.5, YEAR_MAX - 0.2)
ax.set_ylim(-0.7, len(CATEGORIES) - 0.05)

# ── Swimlane backgrounds (neutral, alternating for scan-line separation only;
#    color is reserved for the approach encoding below) ───────────────────────
for i, cat in enumerate(CATEGORIES):
    y = cat_to_y[cat]
    if i % 2 == 0:
        ax.axhspan(y - 0.5, y + 0.5, color="#000000", alpha=0.035, zorder=0, linewidth=0)

# ── Vertical year grid ─────────────────────────────────────────────────────────
for yr in range(2006, 2027):
    ax.axvline(yr, color="#cccccc", linewidth=0.6, zorder=1)

# ── One aggregated point per (category, year, approach) cell ──────────────────
# Tools sharing a category, publication year, and approach are gathered into a
# single point. Point size encodes how many tools that point represents; color
# encodes approach; a small index links each point to the numbered tool key
# printed below the plot.
cells = [(year, cat, ap, sorted(names)) for (cat, year, ap), names in groups.items()]
# index order = reading order of the key: by year, then top lane first, then approach
cells.sort(key=lambda c: (c[0], -cat_to_y[c[1]], APPROACH_ORDER.index(c[2])))
cell_index = {(cat, year, ap): n for n, (year, cat, ap, _names) in enumerate(cells, start=1)}


def dot_size(n: int) -> float:
    """Marker area proportional to the number of tools in the cell."""
    return 120 * n


for year, cat, ap, names in cells:
    y = cat_to_y[cat] + APPROACH_OFFSET[ap]
    ax.scatter(year, y, s=dot_size(len(names)), color=APPROACH_COLORS[ap],
               edgecolors="white", linewidths=1.0, zorder=6)
    ax.text(year + 0.13, y + 0.10, str(cell_index[(cat, year, ap)]),
            ha="left", va="bottom", fontsize=13, fontweight="bold",
            color="#222222", zorder=8,
            path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])

# ── Y-axis: category labels ────────────────────────────────────────────────────
ax.set_yticks(list(cat_to_y.values()))
ax.set_yticklabels(list(cat_to_y.keys()), fontsize=26)
ax.tick_params(axis="y", length=0, pad=4)

# ── X-axis ─────────────────────────────────────────────────────────────────────
ax.set_xticks(range(2006, 2027))
ax.set_xticklabels(range(2006, 2027), fontsize=20)
ax.set_xlabel("Year of publication", fontsize=26, labelpad=6)

# ── Spines ─────────────────────────────────────────────────────────────────────
for spine in ("top", "right", "left"):
    ax.spines[spine].set_visible(False)
ax.spines["bottom"].set_color("#888888")

# ── Legend: Approach (replaces the former per-category legend and the lateral
#    reference-based / de novo / downstream brackets: category is already
#    conveyed by the row: this legend instead conveys the axis that can differ
#    within a row) ────────────────────────────────────────────────────────────
approach_handles = [
    mpatches.Patch(facecolor=APPROACH_COLORS[ap], label=ap, alpha=0.9)
    for ap in APPROACH_ORDER
]
fig.legend(
    handles=approach_handles,
    title="Approach",
    title_fontsize=20,
    fontsize=18,
    loc="upper left",
    bbox_to_anchor=(0.055, 0.265),
    framealpha=0.9,
    edgecolor="#cccccc",
    ncol=3,
)

# ── Point-size reference (marker area grows with the number of tools) ──────────
_counts = sorted({len(names) for _, _, _, names in cells} | {1})
size_reps = [_counts[0], _counts[len(_counts) // 2], _counts[-1]]
size_handles = [ax.scatter([], [], s=dot_size(c), color="#9e9e9e",
                           edgecolors="white", linewidths=1.0) for c in size_reps]
fig.legend(
    size_handles, [str(c) for c in size_reps],
    title="Methods per year",
    title_fontsize=20, fontsize=18,
    loc="upper left", bbox_to_anchor=(0.55, 0.265),
    framealpha=0.9, edgecolor="#cccccc",
    ncol=len(size_reps), labelspacing=1.4, handletextpad=0.8,
    columnspacing=2.2, borderpad=0.9,
)

# ── Numbered tool key (point index -> tool names) ───────────────────────────────
# Category is not repeated here: a reader looks up an index after already seeing
# the point in its row, so the category is already known from context.
key_handles = [Line2D([], [], linestyle="none") for _ in cells]
key_labels = [f"{n}. " + ", ".join(names)
              for n, (year, cat, ap, names) in enumerate(cells, start=1)]
fig.legend(
    key_handles, key_labels,
    title=r"Method key (point index $\rightarrow$ methods)",
    title_fontsize=18,
    loc="upper left", bbox_to_anchor=(0.055, 0.18),
    ncol=8, fontsize=11,
    handlelength=0, handletextpad=0.0,
    columnspacing=1.8, labelspacing=0.3,
    frameon=False,
)

plt.tight_layout(rect=[0, 0.30, 0.94, 1])

plt.savefig(FIGURES_DIR / "timeline.pdf", bbox_inches="tight")
plt.savefig(FIGURES_DIR / "timeline.png", dpi=200, bbox_inches="tight")
print("Saved timeline.pdf and timeline.png")
