#!/usr/bin/env python3
from __future__ import annotations
"""
Heatmap visualization of the OpenAlex query text.
Each keyword is highlighted with a color proportional to the number of
articles containing the term — generated for two populations:
  - "included" : final included articles  → query_heatmap_included.pdf/png
  - "all"      : 924 OpenAlex retrieved articles → query_heatmap_all.pdf/png

Operators, parentheses and logical connectors are rendered in gray.
Token widths use renderer-calibrated monospace character width (one draw,
then len * CHAR_W — exact for monospace fonts).
"""

import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.colors as mcolors

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from review_data import FIGURES_DIR, RESULTS_DIR, load_included
import pathlib
FIGURES_DIR = pathlib.Path(__file__).resolve().parent  # write outputs into this figure's own subfolder

# ── Load term counts ───────────────────────────────────────────────────────────
counts_included: dict[str, int] = {}
counts_all:      dict[str, int] = {}
with open(RESULTS_DIR / "query_term_analysis.csv") as f:
    for row in csv.DictReader(f):
        counts_included[row["label"]] = int(row["n_included"])
        counts_all     [row["label"]] = int(row["n_all"])

# ── Query token structure ──────────────────────────────────────────────────────
# Each token: (display_text, kind, lookup_key)
# lookup_key is None for non-keywords or when identical to display_text.
# kind: "kw" = keyword, "op" = OR, "logic" = AND/NOT, "paren" = ( )

KW  = "kw"
OP  = "op"
LG  = "logic"
PAR = "paren"

def kw(display, lookup=None):
    return (display, KW, lookup or display)

QUERY_LINES = [
    # Group 1: strain / variation
    [("((", PAR, None),
     kw("strain"), (" OR ", OP, None),
     kw("SNV"), (" OR ", OP, None),
     kw("SNP"), (" OR ", OP, None),
     kw("polymorph*"), (" OR ", OP, None),
     kw('"within-species"', "within-species"), (" OR ", OP, None),
     kw("subspecies"), (" OR ", OP, None),
     kw("metagenotyp*"), (" OR ", OP, None),
     kw("intraspecific"),
     (")", PAR, None)],
    [("AND", LG, None)],
    # Group 2: action / output
    [("(", PAR, None),
     kw("estim*"), (" OR ", OP, None), kw("assign*"), (" OR ", OP, None),
     kw("detect*"), (" OR ", OP, None), kw("infer*"), (" OR ", OP, None),
     kw("reconstruct*"), (" OR ", OP, None), kw("deconvol*"), (" OR ", OP, None),
     kw("profil*"), (" OR ", OP, None), kw("identif*"), (" OR ", OP, None),
     kw("quantif*"), (" OR ", OP, None), kw("genotyp*"), (" OR ", OP, None),
     kw("haplotyp*"), (" OR ", OP, None), kw("classif*"), (" OR ", OP, None),
     kw("predict*"), (" OR ", OP, None), kw("assembl*"), (" OR ", OP, None),
     kw("composition"), (" OR ", OP, None), kw("abundance"), (" OR ", OP, None),
     kw("analysis"), (" OR ", OP, None), kw("approach"),
     ("))", PAR, None)],
    [("AND", LG, None)],
    # Group 3: metagenomics domain
    [("(", PAR, None),
     kw("metagenomic*"), (" OR ", OP, None),
     kw('"shotgun sequencing"', "shotgun sequencing"), (" OR ", OP, None),
     kw("metagenome"),
     (")", PAR, None)],
    [("AND", LG, None)],
    # Group 4: novelty / tool
    [("(", PAR, None),
     kw('"we describe"',    "we describe"),    (" OR ", OP, None),
     kw('"we implement"',   "we implement"),   (" OR ", OP, None),
     kw('"we implemented"', "we implemented"), (" OR ", OP, None),
     kw('"we introduce"',   "we introduce"),   (" OR ", OP, None),
     kw('"we introduced"',  "we introduced"),  (" OR ", OP, None),
     kw('"we present"',     "we present"),     (" OR ", OP, None),
     kw('"we developed"',   "we developed"),   (" OR ", OP, None),
     kw('"we propose"',     "we propose"),     (" OR ", OP, None),
     kw('"novel method"',   "novel method"),   (" OR ", OP, None),
     kw('"new method"',     "new method"),     (" OR ", OP, None),
     kw('"new tool"',       "new tool"),       (" OR ", OP, None),
     kw('"new framework"',  "new framework"),  (" OR ", OP, None),
     kw('"new pipeline"',   "new pipeline"),   (" OR ", OP, None),
     kw("package"), (" OR ", OP, None), kw("toolkit"), (" OR ", OP, None),
     kw("library"),
     (")", PAR, None)],
    [("NOT", LG, None)],
    # NOT group
    [("(", PAR, None),
     kw("viral"), (" OR ", OP, None), kw("virus"),
     (")", PAR, None)],
]

# ── Figure constants ───────────────────────────────────────────────────────────
FIGW, FIGH  = 15, 9
FONTSIZE    = 9.5
FONT_FAMILY = "monospace"
LEFT_M      = 0.03
MAX_X       = 0.97
TOP_Y       = 0.96
LINE_H      = 0.072
INDENT_W_CH = 2      # continuation-line indent in character widths
CMAP        = matplotlib.colormaps["viridis"]
PAD_X_CH    = 0.35   # horizontal box padding in character widths
PAD_Y_BOT   = 0.012
TOKEN_H     = LINE_H * 0.72


def make_figure(counts: dict[str, int], cbar_label: str, suffix: str):
    max_count = max(counts.values())
    norm = mcolors.Normalize(vmin=1, vmax=max_count)

    ZERO_COLOR = (0.88, 0.88, 0.88, 1.0)  # light gray for absent terms

    def bg(key):
        c = counts.get(key, 0)
        return ZERO_COLOR if c == 0 else CMAP(norm(c))
    def fg(key):
        c = bg(key)
        lum = 0.2126*c[0] + 0.7152*c[1] + 0.0722*c[2]
        return "#111111" if lum > 0.45 else "#f5f5f5"

    fig, ax = plt.subplots(figsize=(FIGW, FIGH))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    # Calibrate monospace character width with a single renderer draw
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax_px_w  = ax.get_window_extent(renderer).width
    ref = ax.text(0, -5, "M", fontsize=FONTSIZE, fontfamily=FONT_FAMILY,
                  transform=ax.transAxes, ha="left", va="baseline")
    fig.canvas.draw()
    CHAR_W = ref.get_window_extent(renderer).width / ax_px_w
    ref.remove()

    PAD_X    = CHAR_W * PAD_X_CH
    INDENT_W = CHAR_W * INDENT_W_CH
    SPACE    = CHAR_W * 0.3

    def token_w(text: str) -> float:
        return len(text) * CHAR_W

    def draw_token(x: float, y: float, display: str, kind: str, lookup: str | None):
        w = token_w(display)
        if kind == KW:
            key = lookup or display
            ax.add_patch(mpatches.Rectangle(
                (x - PAD_X, y - PAD_Y_BOT), w + 2*PAD_X, TOKEN_H,
                facecolor=bg(key), edgecolor="none",
                transform=ax.transAxes, zorder=2, clip_on=False,
            ))
            col = fg(key)
        elif kind == LG:
            col = "#555555"
        elif kind == OP:
            col = "#aaaaaa"
        else:
            col = "#888888"
        ax.text(x, y, display, fontsize=FONTSIZE, fontfamily=FONT_FAMILY,
                color=col, transform=ax.transAxes,
                ha="left", va="baseline", zorder=3, clip_on=False)
        return w

    # ── Render ────────────────────────────────────────────────────────────────
    y = TOP_Y
    for line_tokens in QUERY_LINES:
        # Centered AND / NOT lines
        if len(line_tokens) == 1 and line_tokens[0][1] == LG:
            display, kind, lookup = line_tokens[0]
            cx = 0.5 - token_w(display) / 2
            draw_token(cx, y, display, kind, lookup)
            y -= LINE_H
            continue

        x, first = LEFT_M, True
        for display, kind, lookup in line_tokens:
            w = token_w(display) + SPACE
            if not first and x + w > MAX_X:
                y -= LINE_H
                x  = LEFT_M + INDENT_W
            draw_token(x, y, display, kind, lookup)
            x += w
            first = False
        y -= LINE_H * 1.15

    # ── Colorbar ──────────────────────────────────────────────────────────────
    sm = plt.cm.ScalarMappable(cmap=CMAP, norm=norm)
    sm.set_array([])
    cbar_ax = fig.add_axes((0.30, 0.01, 0.40, 0.022))
    cb = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
    cb.set_label(cbar_label, fontsize=9, labelpad=4)
    cb.ax.tick_params(labelsize=8)

    # Gray "absent" swatch to the left of the colorbar
    swatch_ax = fig.add_axes((0.22, 0.01, 0.055, 0.022))
    swatch_ax.set_facecolor(ZERO_COLOR[:3])
    swatch_ax.set_xticks([])
    swatch_ax.set_yticks([])
    for spine in swatch_ax.spines.values():
        spine.set_edgecolor("#aaaaaa")
        spine.set_linewidth(0.6)
    swatch_ax.text(0.5, -0.6, "0 (absent)", ha="center", va="top",
                   fontsize=8, transform=swatch_ax.transAxes, color="#444444")

    for ext in ("pdf", "png"):
        fig.savefig(FIGURES_DIR / f"query_heatmap_{suffix}.{ext}", dpi=200,
                    bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved query_heatmap_{suffix}.pdf and query_heatmap_{suffix}.png")


make_figure(counts_included, f"Included articles containing term (out of {len(load_included())})", "included")
make_figure(counts_all,      "Retrieved articles containing term (out of 924)", "all")
