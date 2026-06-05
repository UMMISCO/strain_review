"""
For each term in query_openalex.txt, count how many articles contain it
in their title or abstract (mirroring OpenAlex: title.search + abstract.search):
  - n_all      : all 924 OpenAlex-retrieved articles
  - n_included : the 100 final included articles (any source)
  - n_unique   : included articles where this term is the *only* match
                 in its query group (= unique recovery contribution)

Also computes pairwise Jaccard co-occurrence across included articles
(NOT-group terms excluded) and saves the result as a wide matrix.

Outputs:
  results/query_term_analysis.csv   — per-term counts
  results/query_cooccurrence.csv    — Jaccard similarity matrix (wide, NaN diagonal)
"""

import csv
import json
import re
import numpy as np
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"

# ── Query term definitions ─────────────────────────────────────────────────────
# Each term: (display_label, regex_pattern, group_name)
# Wildcards (*) → \w+  ;  phrases → exact match (case-insensitive)

def _t(label, pattern, group):
    return {"label": label, "pattern": re.compile(pattern, re.IGNORECASE), "group": group}

def _w(label, stem, group):
    """Wildcard term: stem* → stem\w*"""
    return _t(label, rf'\b{re.escape(stem)}\w*', group)

def _e(label, group):
    """Exact word term."""
    return _t(label, rf'\b{re.escape(label)}\b', group)

def _p(label, group):
    """Exact phrase term."""
    return _t(label, re.escape(label), group)

TERMS = [
    # ── Group 1: strain / variation ───────────────────────────────────────────
    _e("strain",         "Strain/variation"),
    _e("SNV",            "Strain/variation"),
    _e("SNP",            "Strain/variation"),
    _w("polymorph*",  "polymorph",  "Strain/variation"),
    _p("within-species", "Strain/variation"),
    _e("subspecies",     "Strain/variation"),
    _w("metagenotyp*", "metagenotyp", "Strain/variation"),
    _e("intraspecific",  "Strain/variation"),

    # ── Group 2: action verbs / outputs ───────────────────────────────────────
    _w("estim*",       "estim",       "Action / output"),
    _w("assign*",      "assign",      "Action / output"),
    _w("detect*",      "detect",      "Action / output"),
    _w("infer*",       "infer",       "Action / output"),
    _w("reconstruct*", "reconstruct", "Action / output"),
    _w("deconvol*",    "deconvol",    "Action / output"),
    _w("profil*",      "profil",      "Action / output"),
    _w("identif*",     "identif",     "Action / output"),
    _w("quantif*",     "quantif",     "Action / output"),
    _w("genotyp*",     "genotyp",     "Action / output"),
    _w("haplotyp*",    "haplotyp",    "Action / output"),
    _w("classif*",     "classif",     "Action / output"),
    _w("predict*",     "predict",     "Action / output"),
    _w("assembl*",     "assembl",     "Action / output"),
    _e("composition",  "Action / output"),
    _e("abundance",    "Action / output"),
    _e("analysis",     "Action / output"),
    _e("approach",     "Action / output"),

    # ── Group 3: metagenomics domain ──────────────────────────────────────────
    _w("metagenomic*", "metagenomic", "Metagenomics domain"),
    _p("shotgun sequencing",          "Metagenomics domain"),
    _e("metagenome",                  "Metagenomics domain"),

    # ── Group 4: novelty / tool ───────────────────────────────────────────────
    _p("we describe",    "Novelty / tool"),
    _p("we implement",   "Novelty / tool"),
    _p("we implemented", "Novelty / tool"),
    _p("we introduce",   "Novelty / tool"),
    _p("we introduced",  "Novelty / tool"),
    _p("we present",     "Novelty / tool"),
    _p("we developed",   "Novelty / tool"),
    _p("we propose",     "Novelty / tool"),
    _p("novel method",   "Novelty / tool"),
    _p("new method",     "Novelty / tool"),
    _p("new tool",       "Novelty / tool"),
    _p("new framework",  "Novelty / tool"),
    _p("new pipeline",   "Novelty / tool"),
    _e("package",        "Novelty / tool"),
    _e("toolkit",        "Novelty / tool"),
    _e("library",        "Novelty / tool"),

    # ── NOT group ─────────────────────────────────────────────────────────────
    _e("viral",  "NOT (exclusion)"),
    _e("virus",  "NOT (exclusion)"),
]

GROUP_ORDER = [
    "Strain/variation",
    "Action / output",
    "Metagenomics domain",
    "Novelty / tool",
    "NOT (exclusion)",
]

# ── Helpers ────────────────────────────────────────────────────────────────────
def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pairs = [(pos, word) for word, positions in inv.items() for pos in positions]
    pairs.sort()
    return " ".join(w for _, w in pairs)


def text_of(record: dict) -> str:
    title    = record.get("title") or record.get("display_name") or ""
    abstract = record.get("abstract") or reconstruct_abstract(
        record.get("abstract_inverted_index")
    )
    return f"{title} {abstract}"


def matches(term: dict, text: str) -> bool:
    return bool(term["pattern"].search(text))


# ── Load data ──────────────────────────────────────────────────────────────────
with open(RESULTS_DIR / "openalex_results_20260506_150203.json") as f:
    oa_records = json.load(f)["results"]

with open(RESULTS_DIR / "abstracts.json") as f:
    abs_by_doi = {r["doi"]: r for r in json.load(f) if r.get("doi")}

with open(RESULTS_DIR / "fulltext_screening.json") as f:
    included_dois = {
        r["doi"] for r in json.load(f)
        if r.get("decision") == "include" and r.get("doi")
    }

included_records = [abs_by_doi[doi] for doi in included_dois if doi in abs_by_doi]
print(f"OpenAlex articles : {len(oa_records)}")
print(f"Included articles : {len(included_dois)}  ({len(included_records)} with abstract)")

# ── Pre-compute texts ──────────────────────────────────────────────────────────
oa_texts  = [text_of(r) for r in oa_records]
inc_texts = [text_of(r) for r in included_records]

# ── Per-term counts ────────────────────────────────────────────────────────────
# n_all, n_included
for t in TERMS:
    t["n_all"]      = sum(1 for tx in oa_texts  if matches(t, tx))
    t["n_included"] = sum(1 for tx in inc_texts if matches(t, tx))

# ── Unique-recovery within each group ─────────────────────────────────────────
# For each included article, find which terms from each group match.
# A term gets +1 unique credit if it is the sole match for its group in that article.
for t in TERMS:
    t["n_unique"] = 0

group_terms: dict[str, list] = {g: [] for g in GROUP_ORDER}
for t in TERMS:
    group_terms[t["group"]].append(t)

for tx in inc_texts:
    for group, gterms in group_terms.items():
        hits = [t for t in gterms if matches(t, tx)]
        if len(hits) == 1:
            hits[0]["n_unique"] += 1

# ── Save CSV ───────────────────────────────────────────────────────────────────
out_path = RESULTS_DIR / "query_term_analysis.csv"
fieldnames = ["group", "label", "n_all", "n_included", "n_unique"]

rows = []
for g in GROUP_ORDER:
    for t in group_terms[g]:
        rows.append({
            "group":      t["group"],
            "label":      t["label"],
            "n_all":      t["n_all"],
            "n_included": t["n_included"],
            "n_unique":   t["n_unique"],
        })

with open(out_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print(f"\nSaved: {out_path}")
print(f"\n{'Group':<25} {'Term':<20} {'n_all':>6} {'n_inc':>6} {'n_uniq':>7}")
print("-" * 70)
for row in rows:
    print(f"{row['group']:<25} {row['label']:<20} {row['n_all']:>6} "
          f"{row['n_included']:>6} {row['n_unique']:>7}")

# ── Jaccard co-occurrence matrix (included texts, NOT group excluded) ──────────
main_terms = [t for t in TERMS if t["group"] != "NOT (exclusion)"]
labels_coo  = [t["label"] for t in main_terms]

# Binary presence matrix: shape (n_terms, n_included_texts)
binary = np.array(
    [[1 if matches(t, tx) else 0 for tx in inc_texts] for t in main_terms],
    dtype=float,
)

n = len(main_terms)
jaccard = np.full((n, n), np.nan)
for i in range(n):
    for j in range(n):
        if i == j:
            continue   # keep NaN on diagonal
        inter = np.dot(binary[i], binary[j])
        union = np.sum(np.clip(binary[i] + binary[j], 0, 1))
        jaccard[i, j] = inter / union if union > 0 else 0.0

# Save as wide CSV: first column is "label", then one column per term
coo_path = RESULTS_DIR / "query_cooccurrence.csv"
with open(coo_path, "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["label"] + labels_coo)
    for i, lbl in enumerate(labels_coo):
        row_vals = [
            "" if np.isnan(jaccard[i, j]) else f"{jaccard[i, j]:.6f}"
            for j in range(n)
        ]
        writer.writerow([lbl] + row_vals)

print(f"\nSaved: {coo_path}  ({n}×{n} Jaccard matrix, {len(inc_texts)} included texts)")
