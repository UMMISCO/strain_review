#!/usr/bin/env python3
"""
Venn diagram of record sources (OpenAlex, PubMed, Expert corpus).
Computes DOI-based set intersections from raw search results.
Generates draft/figures/venn_sources.pdf and venn_sources.png.
"""

import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib_venn import venn3, venn3_circles

RESULTS_DIR = Path(__file__).parent.parent.parent.parent / "systematic_review" / "results"


def normalize_doi(doi):
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def load_openalex_dois() -> set[str]:
    csv_files = sorted(RESULTS_DIR.glob("openalex_results_*.json"))
    if not csv_files:
        return set()
    with open(csv_files[-1]) as f:
        data = json.load(f)["results"]
    dois = set()
    for r in data:
        doi = normalize_doi(r.get("doi", ""))
        if doi:
            dois.add(doi)
    return dois


def load_nbib_dois(path: Path) -> set[str]:
    if not path.exists():
        return set()
    text = path.read_text(encoding="utf-8")
    dois = set()
    for m in re.finditer(r'^AID - (10\.\S+) \[doi\]', text, re.MULTILINE):
        doi = normalize_doi(m.group(1))
        if doi:
            dois.add(doi)
    return dois


def main():
    oa  = load_openalex_dois()
    pm  = load_nbib_dois(RESULTS_DIR / "pubmed_search.txt")
    man = load_nbib_dois(RESULTS_DIR / "legacy_manual_methods_litt.nbib")

    # Subsets for venn3: (Abc, aBc, ABc, abC, AbC, aBC, ABC)
    # A=OpenAlex, B=PubMed, C=Expert corpus
    only_oa  = len(oa  - pm - man)
    only_pm  = len(pm  - oa - man)
    only_man = len(man - oa - pm)
    oa_pm    = len((oa & pm)  - man)
    oa_man   = len((oa & man) - pm)
    pm_man   = len((pm & man) - oa)
    all_3    = len(oa & pm & man)

    subsets = (only_oa, only_pm, oa_pm, only_man, oa_man, pm_man, all_3)
    total_union = only_oa + only_pm + only_man + oa_pm + oa_man + pm_man + all_3

    print(f"OpenAlex only: {only_oa}")
    print(f"PubMed only:   {only_pm}")
    print(f"Expert corpus only: {only_man}")
    print(f"OA ∩ PM:       {oa_pm}")
    print(f"OA ∩ MAN:      {oa_man}")
    print(f"PM ∩ MAN:      {pm_man}")
    print(f"All three:     {all_3}")
    print(f"Union:         {total_union}")

    # ── Figure ────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(7, 5.5))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Tableau-inspired colors (lighter for fill, matching timeline.py palette)
    colors = ("#4E79A7", "#F28E2B", "#59A14F")

    v = venn3(
        subsets=subsets,
        set_labels=("OpenAlex", "PubMed", "Expert\ncorpus"),
        set_colors=colors,
        alpha=0.45,
        ax=ax,
    )

    # Outline circles
    c = venn3_circles(subsets=subsets, linewidth=1.0, color="#444444", ax=ax)

    # Bold, readable subset labels
    for patch_id in ("100", "010", "001", "110", "101", "011", "111"):
        lbl = v.get_label_by_id(patch_id)
        if lbl:
            lbl.set_fontsize(11)
            lbl.set_fontfamily("sans-serif")

    # Set labels styling
    for lbl in v.set_labels:
        if lbl:
            lbl.set_fontsize(12)
            lbl.set_fontfamily("sans-serif")
            lbl.set_fontweight("bold")

    ax.set_title(
        "Search source overlap by DOI",
        fontsize=11, fontfamily="sans-serif", pad=14, color="#222222",
    )

    plt.tight_layout()

    out_dir = Path(__file__).parent
    for ext in ("pdf", "png"):
        out_path = out_dir / f"venn_sources.{ext}"
        fig.savefig(out_path, dpi=200, bbox_inches="tight", facecolor="white")
        print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
