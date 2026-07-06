"""
Shared data and mappings for all review figure scripts.

Usage:
    from review_data import (
        CAT_MAP, CAT_ORDER, CAT_COLORS,
        APPROACH_MAP, APPROACH_ORDER, APPROACH_COLORS,
        INPUT_ORDER, INPUT_COLORS,
        SUBFIELD_MARKERS, subfield_group,
        RESULTS_DIR, FIGURES_DIR,
        load_included,
    )
"""

import csv
import json
import re
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
FIGURES_DIR = Path(__file__).parent
RESULTS_DIR = FIGURES_DIR.parent.parent / "systematic_review" / "results"

# ── Query term group colours (shared by query_terms.py, cooccurrence_heatmap.py,
#    query_heatmap.py — keep in sync with query_term_analysis.py group names) ──
GROUP_COLORS = {
    "Strain/variation":    "#4E79A7",
    "Action / output":     "#59A14F",
    "Metagenomics domain": "#F28E2B",
    "Novelty / tool":      "#B07AA1",
}

# ── Method category ────────────────────────────────────────────────────────────
CAT_MAP = {
    "snv_profiling":            "SNV profiling",
    "population_genetics":      "Population genetics",
    "strain_tracking":          "Strain tracking",
    "abundance_estimation":     "Abundance / deconvolution",
    "pangenome_based":          "Pangenome-based",
    "de_novo_short":            "SR assembly",
    "de_novo_long":             "LR assembly / phasing",
    "hybrid_assembly":          "Hybrid assembly",
    "downstream_analysis":      "Downstream analysis",
    "haplotype_reconstruction": "SR assembly",
    "other":                    "Other",
}

CAT_ORDER = [
    "SNV profiling",
    "Population genetics",
    "Strain tracking",
    "Abundance / deconvolution",
    "Pangenome-based",
    "SR assembly",
    "LR assembly / phasing",
    "Hybrid assembly",
    "Downstream analysis",
    "Other",
]

CAT_COLORS = {
    "SNV profiling":             "#4E79A7",
    "Population genetics":       "#9C755F",
    "Strain tracking":           "#F28E2B",
    "Abundance / deconvolution": "#E15759",
    "Pangenome-based":           "#76B7B2",
    "SR assembly":               "#59A14F",
    "LR assembly / phasing":     "#B6992D",
    "Hybrid assembly":           "#B07AA1",
    "Downstream analysis":       "#FF9DA7",
    "Other":                     "#BAB0AC",
}

# ── Approach ───────────────────────────────────────────────────────────────────
APPROACH_MAP = {
    "reference_based": "Reference-based",
    "de_novo":         "De novo",
    "hybrid":          "Hybrid",
}

APPROACH_ORDER = ["Reference-based", "De novo", "Hybrid"]

APPROACH_COLORS = {
    "Reference-based": "#6baed6",
    "De novo":         "#fd8d3c",
    "Hybrid":          "#74c476",
}

# ── Input type ─────────────────────────────────────────────────────────────────
INPUT_ORDER = ["Short reads", "Both", "Long reads"]

INPUT_COLORS = {
    "Short reads": "#9ecae1",
    "Both":        "#a1d99b",
    "Long reads":  "#fdae6b",
}

# ── Subfield (OpenAlex) ────────────────────────────────────────────────────────
SUBFIELD_MARKERS = {
    "Molecular Biology":   ("o", 60),
    "Infectious Diseases": ("^", 65),
    "Ecology":             ("s", 60),
    "Other subfield":      ("D", 60),
}


def subfield_group(sf) -> str:
    return sf if sf in SUBFIELD_MARKERS else "Other subfield"


# ── Data loading ───────────────────────────────────────────────────────────────
def _norm_doi(doi):
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def _input_type(lst) -> str:
    if not lst:
        return "Short reads"
    if isinstance(lst, str):
        lst = [lst]
    s, l = "short_reads" in lst, "long_reads" in lst
    if s and l:
        return "Both"
    return "Long reads" if l else "Short reads"


def load_included(with_fwci: bool = False) -> list[dict]:
    """Return one dict per included study.

    Base fields (always present):
        doi, tool_name, year, method_category, approach, input_type,
        cat (display name), cat_color, approach_display, input_display

    Extra fields when with_fwci=True (None when unavailable):
        fwci, subfield, openalex_id, publication_type
    """
    with open(RESULTS_DIR / "fulltext_screening.json") as f:
        raw = [r for r in json.load(f) if r.get("decision") == "include"]

    fwci_lookup: dict[str, dict] = {}
    if with_fwci:
        with open(RESULTS_DIR / "fwci.csv") as f:
            fwci_lookup = {row["doi"]: row for row in csv.DictReader(f)}

    records = []
    for r in raw:
        c   = r.get("characteristics") or {}
        doi = _norm_doi(r.get("doi"))
        cat = CAT_MAP.get(c.get("method_category", ""), "Other")
        ap  = APPROACH_MAP.get(c.get("approach", ""), "Reference-based")
        inp = _input_type(c.get("input_type") or [])

        entry = {
            "doi":             doi,
            "tool_name":       c.get("tool_name"),
            "year":            c.get("year"),
            "method_category": c.get("method_category"),
            "approach":        c.get("approach"),
            "input_type":      c.get("input_type"),
            "cat":             cat,
            "cat_color":       CAT_COLORS.get(cat, "#BAB0AC"),
            "approach_display": ap,
            "input_display":   inp,
        }

        if with_fwci:
            fw = fwci_lookup.get(doi or "", {})
            raw_fwci = fw.get("fwci")
            raw_cbc  = fw.get("cited_by_count")
            entry.update({
                "fwci":             float(raw_fwci) if raw_fwci else None,
                "cited_by_count":   int(raw_cbc)    if raw_cbc is not None and raw_cbc != "" else None,
                "subfield":         fw.get("subfield") or None,
                "openalex_id":      fw.get("openalex_id") or None,
                "publication_type": fw.get("publication_type") or None,
            })

        records.append(entry)

    return records
