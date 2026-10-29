#!/usr/bin/env python3
"""
Generate draft/sections/table_biblio.tex from fulltext_screening.json and fwci.csv.
Run from the repository root: python3 systematic_review/generate_table_biblio.py
"""
import json
import csv
import statistics
from collections import defaultdict
from pathlib import Path
from table_utils import build_doi_map, tex_escape, EXTRA_CITES

ROOT      = Path(__file__).parent.parent
SCREENING = ROOT / "systematic_review/results/fulltext_screening.json"
FWCI_CSV  = ROOT / "systematic_review/results/fwci.csv"
BIB       = ROOT / "biblio.bib"
OUT       = ROOT / "draft/sections/table_biblio.tex"

CAT_ORDER = [
    "snv_profiling", "population_genetics", "strain_tracking",
    "abundance_estimation", "pangenome_based", "haplotype_reconstruction",
    "de_novo_short", "de_novo_long", "hybrid_assembly", "other",
    "downstream_analysis",
]
CAT_LABELS = {
    "snv_profiling":            "SNV profiling",
    "population_genetics":      "Population genetics",
    "strain_tracking":          "Strain tracking",
    "abundance_estimation":     "Abundance estimation",
    "pangenome_based":          "Pangenome-based",
    "haplotype_reconstruction": "Haplotype reconstruction",
    "de_novo_short":            "De novo (short-read)",
    "de_novo_long":             "De novo (long-read)",
    "hybrid_assembly":          "Hybrid assembly",
    "other":                    "Other",
    "downstream_analysis":      "Downstream analysis",
}
APPROACH_LABELS = {
    "reference_based": "ref-based",
    "de_novo":         "de~novo",
    "hybrid":          "hybrid",
}


def fmt_meansd(values: list[float], decimals: int = 2) -> str:
    """Return 'mean ± SD' string, or '--' if no values, or just mean if only one."""
    if not values:
        return "--"
    mean = statistics.mean(values)
    if len(values) == 1:
        return f"{mean:.{decimals}f}"
    sd = statistics.stdev(values)
    return f"{mean:.{decimals}f}\\,\\textpm\\,{sd:.{decimals}f}"


def summary_row(cat_rows: list[dict]) -> str:
    """Build a footnotesize italic summary row with mean ± SD for FWCI and citations."""
    fwci_vals = [float(m["fwci"]) for m in cat_rows if m["fwci"]]
    cite_vals = [float(m["cited"]) for m in cat_rows if m["cited"]]
    n_total   = len(cat_rows)
    n_fwci    = len(fwci_vals)

    fwci_str  = fmt_meansd(fwci_vals, decimals=2)
    cite_str  = fmt_meansd(cite_vals, decimals=0)

    # Annotate when some tools lack an FWCI score
    n_label = (
        f"$n$\\,=\\,{n_fwci}/{n_total}"
        if n_fwci < n_total
        else f"$n$\\,=\\,{n_total}"
    )

    return (
        r"\multicolumn{3}{r}{\footnotesize\textit{mean\,\textpm\,SD\;("
        + n_label
        + r"):}}"
        + r" & \footnotesize "
        + fwci_str
        + r" & \footnotesize "
        + cite_str
        + r" \\"
    )


def main():
    # Load included tools
    data     = json.loads(SCREENING.read_text())
    included = {t["doi"]: t for t in data if t.get("decision") == "include"}

    # Load FWCI / citation data
    fwci_map: dict[str, dict] = {}
    with FWCI_CSV.open() as f:
        for row in csv.DictReader(f):
            fwci_map[row["doi"]] = row

    # Build DOI -> cite_key map
    doi_map = build_doi_map(BIB.read_text())

    # Merge
    rows = []
    for doi, tool in included.items():
        c  = tool["characteristics"]
        fr = fwci_map.get(doi, {})
        rows.append({
            "doi":      doi,
            "tool":     c.get("tool_name", ""),
            "year":     c.get("year") or 9999,
            "category": c.get("method_category", ""),
            "approach": c.get("approach", ""),
            "fwci":     fr.get("fwci", ""),
            "cited":    fr.get("cited_by_count", ""),
        })

    # Group by category, preserve year order within each group
    cat_groups: dict[str, list] = defaultdict(list)
    for m in rows:
        cat_groups[m["category"]].append(m)
    for grp in cat_groups.values():
        grp.sort(key=lambda x: x["year"])

    # Build table body
    HEADER = (
        r"\toprule" "\n"
        r"\textbf{Tool} & \textbf{Year} & \textbf{Approach}"
        r" & \textbf{FWCI} & \textbf{Citations} \\" "\n"
        r"\midrule"
    )

    body_lines: list[str] = []
    first_cat = True
    for cat in CAT_ORDER:
        cat_rows = cat_groups.get(cat, [])
        if not cat_rows:
            continue

        if not first_cat:
            body_lines.append(r"\midrule")
        first_cat = False

        label = CAT_LABELS.get(cat, cat)
        body_lines.append(rf"\multicolumn{{5}}{{l}}{{\textbf{{{label}}}}} \\")
        body_lines.append(r"\midrule")

        # Data rows
        for m in cat_rows:
            tool_name = tex_escape(m["tool"])
            cite_key  = doi_map.get(m["doi"].lower(), "")
            extra     = EXTRA_CITES.get(m["tool"], "")
            cite_str  = f"{cite_key},{extra}" if extra else cite_key
            tool      = f"{tool_name}~\\cite{{{cite_str}}}" if cite_str else tool_name
            fwci_val  = "{:.2f}".format(float(m["fwci"])) if m["fwci"] else "--"
            cited     = m["cited"] if m["cited"] else "--"
            approach  = APPROACH_LABELS.get(m["approach"], m["approach"])
            year      = str(m["year"]) if m["year"] != 9999 else "--"
            body_lines.append(f"{tool} & {year} & {approach} & {fwci_val} & {cited} \\\\")

        # Summary row
        body_lines.append(summary_row(cat_rows))

    body = "\n".join(body_lines)

    table = rf"""\begin{{longtable}}{{p{{3.2cm}}p{{0.9cm}}p{{2.5cm}}p{{1.8cm}}p{{2.5cm}}}}
\caption{{Bibliometric characteristics of the {len(included)} included studies, grouped by method
category and sorted by publication year within each group.
FWCI (field-weighted citation impact) is normalised so that FWCI\,=\,1 corresponds
to the field average; tools published in 2025--2026 may lack a score in OpenAlex
(shown as --).
The mean\,\textpm\,SD row at the bottom of each category is computed over tools
with available values; $n$ indicates the number of tools used when fewer than the
category total have an FWCI score.
Citation counts and FWCI retrieved from OpenAlex on 29~October~2026.}}
\label{{tab:biblio}}\\
{HEADER}
\endfirsthead
\multicolumn{{5}}{{l}}{{\tablename~\thetable{{}} \textit{{(continued)}}}} \\[2pt]
{HEADER}
\endhead
\midrule
\multicolumn{{5}}{{r}}{{\textit{{Continued on next page}}}} \\
\endfoot
\bottomrule
\endlastfoot
{body}
\end{{longtable}}
"""

    OUT.write_text(table)

    n_tools   = sum(1 for grp in cat_groups.values() for _ in grp)
    n_missing = sum(1 for m in rows if not m["fwci"])
    print(f"Written {OUT}")
    print(f"  {n_tools} tools across {len(cat_groups)} categories, {n_missing} without FWCI")


if __name__ == "__main__":
    main()
