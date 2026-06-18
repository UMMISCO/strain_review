#!/usr/bin/env python3
"""
Alluvial (Sankey) diagram: Year → Approach → Method category → Input type
for the 100 studies included in the systematic review.
Saves draft/figures/alluvial.pdf and alluvial.png.
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path
from collections import defaultdict

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from review_data import (
    CAT_ORDER, CAT_COLORS,
    APPROACH_ORDER, APPROACH_COLORS,
    INPUT_ORDER, INPUT_COLORS,
    FIGURES_DIR,
    load_included,
)
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

# ── Load & aggregate ──────────────────────────────────────────────────────────
records = load_included()

flow_ya = defaultdict(int)
flow_ac = defaultdict(int)
flow_ci = defaultdict(int)
year_cnt = defaultdict(int)
ap_cnt   = defaultdict(int)
cat_cnt  = defaultdict(int)
inp_cnt  = defaultdict(int)

for p in records:
    yr  = p["year"]
    ap  = p["approach_display"]
    cat = p["cat"]
    inp = p["input_display"]
    if yr is None:
        continue
    flow_ya[(yr, ap)]   += 1
    flow_ac[(ap, cat)]  += 1
    flow_ci[(cat, inp)] += 1
    year_cnt[yr] += 1
    ap_cnt[ap]   += 1
    cat_cnt[cat] += 1
    inp_cnt[inp] += 1

TOTAL = sum(ap_cnt.values())

YEAR_ORDER = sorted(year_cnt.keys())
YEAR_COLOR = "#b0c4de"

# ── Geometry ──────────────────────────────────────────────────────────────────
N_MAX_GAPS = len(YEAR_ORDER) - 1
GAP  = 0.012
UNIT = (1.0 - N_MAX_GAPS * GAP) / TOTAL

NODE_W = 0.12
COL_X  = [0.5, 2.0, 3.5, 5.8]
NODE_L = [x - NODE_W / 2 for x in COL_X]
NODE_R = [x + NODE_W / 2 for x in COL_X]


# Every column spans the same total height: the inter-node gap is sized per column
# so that (sum of node heights) + (gaps) == 1.0 regardless of the number of nodes.
# Node heights stay comparable across columns (all use the same UNIT); only the
# spacing between blocks differs, so e.g. the 3-block Approach column is no longer
# shorter than the 18-block Year column.
GAP_BUDGET = N_MAX_GAPS * GAP   # total inter-node space (== 1.0 - TOTAL * UNIT)


def stack(order, counts):
    n_nodes = sum(1 for k in order if counts.get(k, 0))
    gap = GAP_BUDGET / (n_nodes - 1) if n_nodes > 1 else 0.0
    pos, y = {}, 0.0
    for node in order:
        cnt = counts.get(node, 0)
        if not cnt:
            continue
        h = cnt * UNIT
        pos[node] = (y, y + h)
        y += h + gap
    return pos


year_pos = stack(YEAR_ORDER,     year_cnt)
ap_pos   = stack(APPROACH_ORDER, ap_cnt)
cat_pos  = stack(CAT_ORDER,      cat_cnt)
inp_pos  = stack(INPUT_ORDER,    inp_cnt)

year_r = {k: v[0] for k, v in year_pos.items()}
ap_l   = {k: v[0] for k, v in ap_pos.items()}
ap_r   = {k: v[0] for k, v in ap_pos.items()}
cat_l  = {k: v[0] for k, v in cat_pos.items()}
cat_r  = {k: v[0] for k, v in cat_pos.items()}
inp_l  = {k: v[0] for k, v in inp_pos.items()}

# ── Bezier ribbon ─────────────────────────────────────────────────────────────
def ribbon(ax, x0, x1, y0b, y0t, y1b, y1t, color, alpha=0.38):
    mx = (x0 + x1) / 2
    verts = [
        (x0, y0b), (mx, y0b), (mx, y1b), (x1, y1b),
        (x1, y1t), (mx, y1t), (mx, y0t), (x0, y0t),
        (x0, y0b),
    ]
    codes = [
        Path.MOVETO,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
        Path.LINETO,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
        Path.CLOSEPOLY,
    ]
    ax.add_patch(PathPatch(Path(verts, codes),
                           facecolor=color, edgecolor="none",
                           alpha=alpha, zorder=2))

# ── Figure ────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(15, 14.5))
fig.patch.set_facecolor("white")

for ap in APPROACH_ORDER:
    for yr in YEAR_ORDER:
        cnt = flow_ya.get((yr, ap), 0)
        if not cnt:
            continue
        fh = cnt * UNIT
        y0b, y0t = year_r[yr], year_r[yr] + fh;  year_r[yr] = y0t
        y1b, y1t = ap_l[ap],  ap_l[ap]  + fh;  ap_l[ap]  = y1t
        ribbon(ax, NODE_R[0], NODE_L[1], y0b, y0t, y1b, y1t, APPROACH_COLORS[ap])

for cat in CAT_ORDER:
    for ap in APPROACH_ORDER:
        cnt = flow_ac.get((ap, cat), 0)
        if not cnt:
            continue
        fh = cnt * UNIT
        y0b, y0t = ap_r[ap],  ap_r[ap]  + fh;  ap_r[ap]  = y0t
        y1b, y1t = cat_l[cat], cat_l[cat] + fh; cat_l[cat] = y1t
        ribbon(ax, NODE_R[1], NODE_L[2], y0b, y0t, y1b, y1t, CAT_COLORS[cat])

for inp in INPUT_ORDER:
    for cat in CAT_ORDER:
        cnt = flow_ci.get((cat, inp), 0)
        if not cnt:
            continue
        fh = cnt * UNIT
        y0b, y0t = cat_r[cat], cat_r[cat] + fh; cat_r[cat] = y0t
        y1b, y1t = inp_l[inp], inp_l[inp] + fh; inp_l[inp] = y1t
        ribbon(ax, NODE_R[2], NODE_L[3], y0b, y0t, y1b, y1t, CAT_COLORS[cat])

for yr, (yb, yt) in year_pos.items():
    ax.add_patch(plt.Rectangle(
        (NODE_L[0], yb), NODE_W, yt - yb,
        facecolor=YEAR_COLOR, edgecolor="white", lw=0.8, zorder=4))
    ax.text(NODE_L[0] - 0.07, (yb + yt) / 2,
            f"{yr} (n = {year_cnt[yr]})",
            ha="right", va="center", fontsize=17, color="#222222")

for ap, (yb, yt) in ap_pos.items():
    ax.add_patch(plt.Rectangle(
        (NODE_L[1], yb), NODE_W, yt - yb,
        facecolor=APPROACH_COLORS[ap], edgecolor="white", lw=0.8, zorder=4))
    ax.text(NODE_L[1] - 0.07, (yb + yt) / 2,
            f"{ap}\n(n = {ap_cnt[ap]})",
            ha="right", va="center", fontsize=20, color="#222222")

for cat, (yb, yt) in cat_pos.items():
    ax.add_patch(plt.Rectangle(
        (NODE_L[2], yb), NODE_W, yt - yb,
        facecolor=CAT_COLORS[cat], edgecolor="white", lw=0.8, zorder=4))
    ax.text(NODE_R[2] + 0.07, (yb + yt) / 2,
            f"{cat}\n(n = {cat_cnt[cat]})",
            ha="left", va="center", fontsize=18, color="#222222")

for inp, (yb, yt) in inp_pos.items():
    ax.add_patch(plt.Rectangle(
        (NODE_L[3], yb), NODE_W, yt - yb,
        facecolor=INPUT_COLORS[inp], edgecolor="white", lw=0.8, zorder=4))
    ax.text(NODE_R[3] + 0.07, (yb + yt) / 2,
            f"{inp}\n(n = {inp_cnt[inp]})",
            ha="left", va="center", fontsize=20, color="#222222")

for label, x in zip(["Year", "Approach", "Method category", "Input type"], COL_X):
    ax.text(x, 1.07, label, ha="center", va="bottom",
            fontsize=24, fontweight="bold", color="#333333")

ax.set_xlim(-0.15, 6.5)
ax.set_ylim(-0.03, 1.12)
ax.axis("off")
ax.patch.set_visible(False)

plt.tight_layout()
plt.savefig(FIGURES_DIR / "alluvial.pdf", bbox_inches="tight")
plt.savefig(FIGURES_DIR / "alluvial.png", dpi=200, bbox_inches="tight")
print("Saved alluvial.pdf and alluvial.png")
