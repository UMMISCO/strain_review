"""
Generates a PRISMA-style flow diagram for the systematic review process.
Outputs: results/prisma_flow.pdf and results/prisma_flow.png

Uses the Graphviz Python package for automatic layout and arrow routing.
Requires: pip install graphviz  +  brew install graphviz (or apt/choco)

Update the COUNTS dict below as the review progresses.
"""

import re as _re
from pathlib import Path

import pandas as pd
import graphviz

# ── Counts — update as the review progresses ──────────────────────────────────

# Auto-load from latest results CSV (OpenAlex)
results_dir = Path(__file__).parent / "results"
csv_files = sorted(results_dir.glob("openalex_summary_*.csv"))
n_openalex = len(pd.read_csv(csv_files[-1])) if csv_files else 0

# Auto-load PubMed count from NBIB file
pubmed_nbib = results_dir / "pubmed_search.txt"
if pubmed_nbib.exists():
    _txt = pubmed_nbib.read_text(encoding="utf-8")
    n_pubmed = len([b for b in _txt.split("\n\n") if b.strip().startswith("PMID")])
else:
    n_pubmed = 0

# Auto-load expert corpus count from NBIB file
manual_nbib = results_dir / "legacy_manual_methods_litt.nbib"
if manual_nbib.exists():
    _txt_m = manual_nbib.read_text(encoding="utf-8")
    n_manual_nbib = len([b for b in _txt_m.split("\n\n") if b.strip().startswith("PMID")])
else:
    n_manual_nbib = 0

# Deduplication: DOI overlap across all three sources
def _norm_doi(doi):
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = _re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None

_openalex_dois = set()
if csv_files:
    _df = pd.read_csv(csv_files[-1])
    _openalex_dois = {_norm_doi(d) for d in _df['DOI'].dropna()} - {None}

_pubmed_dois = set()
if pubmed_nbib.exists():
    for m in _re.finditer(r'^AID - (10\.\S+) \[doi\]',
                          pubmed_nbib.read_text(encoding="utf-8"), _re.MULTILINE):
        doi = _norm_doi(m.group(1))
        if doi:
            _pubmed_dois.add(doi)

_manual_dois = set()
if manual_nbib.exists():
    for m in _re.finditer(r'^AID - (10\.\S+) \[doi\]',
                          manual_nbib.read_text(encoding="utf-8"), _re.MULTILINE):
        doi = _norm_doi(m.group(1))
        if doi:
            _manual_dois.add(doi)

# Auto-load ground-truth dedup counts from abstracts.json (built by fetch_abstracts.py)
_abstracts_path = results_dir / "abstracts.json"
if _abstracts_path.exists():
    import json as _json_pre
    _all_abs = _json_pre.loads(_abstracts_path.read_text())
    n_after_dedup = len(_all_abs)
    # Duplicates = total raw records across all three sources minus unique records
    n_duplicates = (n_openalex + n_pubmed + n_manual_nbib) - n_after_dedup
else:
    _all_unique = _openalex_dois | _pubmed_dois | _manual_dois
    _n_no_doi = (
        (n_openalex    - len(_openalex_dois)) +
        (n_pubmed      - len(_pubmed_dois))   +
        (n_manual_nbib - len(_manual_dois))
    )
    n_after_dedup = len(_all_unique) + _n_no_doi
    n_duplicates = (len(_openalex_dois) + len(_pubmed_dois) + len(_manual_dois)) - len(_all_unique)

n_total = n_after_dedup

COUNTS = {
    # Identification
    "openalex_retrieved":  n_openalex,    # from openalex_litt_search.py
    "pubmed_retrieved":    n_pubmed,      # from PubMed NBIB export
    "expert_corpus":       n_manual_nbib, # from legacy_manual_methods_litt.nbib
    "duplicates_removed":  n_duplicates,  # across all three sources

    # Screening — auto-loaded from results/screening_counts.json if available
    "excluded_no_doi":      None,
    "excluded_no_abstract": None,
    "screened":             None,
    "excluded_screening":   None,  # agent + human title/abstract exclusions
    "reinstated":           None,  # agent exclusions overturned by the sensitivity check

    # Eligibility
    "full_text_sought":         None,  # = human-included records advancing to full-text
    "full_text_not_retrieved":  None,  # full text inaccessible (PRISMA 2020 mandatory)
    "full_text_assessed":       None,  # = sought - not retrieved
    "excluded_full_text":       None,  # excluded at full-text for scientific reasons

    # Included
    "included":            None,
}

# Auto-load screening counts from fetch_abstracts.py output
import json as _json
_sc_path = results_dir / "screening_counts.json"
if _sc_path.exists():
    _sc = _json.loads(_sc_path.read_text())
    COUNTS["excluded_no_doi"]      = _sc.get("excluded_no_doi")
    COUNTS["excluded_no_abstract"] = _sc.get("excluded_no_abstract")
    COUNTS["screened"]             = _sc.get("screened")

# Auto-load human screening results
_hs_path = results_dir / "human_screening.json"
_pre_path = results_dir / "prescreen_auto.json"
if _hs_path.exists() and _pre_path.exists():
    _hs = _json.loads(_hs_path.read_text())
    _pre = _json.loads(_pre_path.read_text())
    _agent_excluded = sum(1 for r in _pre if r.get("decision") == "exclude")
    _human_excluded = sum(1 for r in _hs if r.get("human_decision") == "exclude")
    _human_included = sum(1 for r in _hs if r.get("human_decision") == "include")
    COUNTS["excluded_screening"] = _agent_excluded + _human_excluded
    COUNTS["reinstated"] = sum(1 for r in _hs if r.get("agent_decision") == "exclude"
                               and r.get("human_decision") == "include")
    COUNTS["full_text_sought"] = _human_included

# Auto-load full-text screening results
_ft_path = results_dir / "fulltext_screening.json"
if _ft_path.exists():
    _ft = _json.loads(_ft_path.read_text())
    _ft_included     = sum(1 for r in _ft if r.get("decision") == "include")
    _ft_excluded     = sum(1 for r in _ft if r.get("decision") == "exclude")
    _ft_not_retrieved = sum(1 for r in _ft if r.get("decision") == "not_retrieved")
    # Build exclusion-reason breakdown for the diagram label
    _ft_excl_reasons: dict[str, int] = {}
    for r in _ft:
        if r.get("decision") == "exclude" and r.get("exclusion_reason"):
            k = r["exclusion_reason"]
            _ft_excl_reasons[k] = _ft_excl_reasons.get(k, 0) + 1
    COUNTS["full_text_not_retrieved"] = _ft_not_retrieved
    if COUNTS["full_text_sought"] is not None:
        COUNTS["full_text_assessed"] = COUNTS["full_text_sought"] - _ft_not_retrieved
    COUNTS["excluded_full_text"]      = _ft_excluded
    COUNTS["included"]                = _ft_included
else:
    _ft_excl_reasons = {}

n_combined = n_openalex + n_pubmed + n_manual_nbib


REASON_LABELS = {
    "application_only":     "Application only",
    "not_metagenomic":      "Not metagenomic",
    "no_strain_level":      "No strain-level resolution",
    "no_method":            "No method contribution",
    "review_or_commentary": "Review / commentary",
    "non_microbial":        "Non-microbial system",
    "tool_unavailable":     "Tool unavailable",
    "preprint":             "Preprint",
    "duplicate":            "Duplicate of included study",
    "other":                "Other",
}


def fmt(n):
    return str(n) if n is not None else "— (pending)"


# ── Graphviz diagram ──────────────────────────────────────────────────────────

# Node style helpers
def main_node(label, color="#dce8f5"):
    return dict(
        shape="box", style="rounded,filled", fillcolor=color,
        color="#555555", penwidth="1.2", fontname="Helvetica",
        fontsize="11", margin="0.2,0.12", label=label,
    )

def side_node(label, color="#fce8d5"):
    return dict(
        shape="box", style="rounded,filled", fillcolor=color,
        color="#888888", penwidth="0.9", fontname="Helvetica",
        fontsize="10", margin="0.18,0.1", label=label,
    )

def src_node(label, color="#dce8f5"):
    return dict(
        shape="box", style="rounded,filled", fillcolor=color,
        color="#555555", penwidth="1.0", fontname="Helvetica",
        fontsize="10", margin="0.18,0.1", label=label,
    )


g = graphviz.Digraph(
    "PRISMA",
    graph_attr=dict(
        rankdir="TB", splines="ortho", nodesep="0.5", ranksep="0.55",
        fontname="Helvetica", bgcolor="white",
        label="Flow diagram",
        labelloc="t", fontsize="14", fontcolor="#222222",
    ),
    edge_attr=dict(color="#444444", arrowsize="0.8"),
)

# ── Phase subgraphs (for rank alignment) ─────────────────────────────────────

# Identification — three source nodes side by side
with g.subgraph(name="cluster_ident") as s:
    s.attr(label="Identification", fontsize="11", fontcolor="#555555",
           style="filled", fillcolor="#f5f5f5", color="#cccccc",
           fontname="Helvetica Bold")
    with s.subgraph() as src:
        src.attr(rank="same")
        src.node("openalex", **src_node(
            f"Records from OpenAlex\n(title & abstract search)\nn = {fmt(COUNTS['openalex_retrieved'])}"))
        src.node("pubmed", **src_node(
            f"Records from PubMed\n(title & abstract search)\nn = {fmt(COUNTS['pubmed_retrieved'])}"))
        src.node("manual", **src_node(
            f"Expert corpus\nn = {fmt(COUNTS['expert_corpus'])}",
            color="#e8dff5"))
    # Invisible ordering edges between sources
    g.edge("openalex", "pubmed", style="invis")
    g.edge("pubmed", "manual", style="invis")

    s.node("dedup", **main_node(
        f"Records after deduplication\nn = {fmt(n_total)}"))

    s.node("dup_removed", **side_node(
        f"Duplicates removed\n(across all sources)\nn = {fmt(COUNTS['duplicates_removed'])}"))

# Screening
with g.subgraph(name="cluster_screen") as s:
    s.attr(label="Screening", fontsize="11", fontcolor="#555555",
           style="filled", fillcolor="#f5f5f5", color="#cccccc",
           fontname="Helvetica Bold")
    s.node("pre_screen", **main_node(
        f"Records after deduplication\nn = {fmt(n_total)}"))
    s.node("excl_pre", **side_node(
        f"Excluded before screening\nno DOI: n = {fmt(COUNTS['excluded_no_doi'])}\n"
        f"no abstract: n = {fmt(COUNTS['excluded_no_abstract'])}"))
    s.node("screened", **main_node(
        f"Records screened\n(title & abstract)\nn = {fmt(COUNTS['screened'])}"))
    s.node("excl_screen", **side_node(
        f"Excluded at title/abstract\nscreening (agent + human)\nn = {fmt(COUNTS['excluded_screening'])}"))
    s.node("reinstated", **side_node(
        f"Reinstated after sensitivity\ncheck (expert corpus)\nn = {fmt(COUNTS['reinstated'])}",
        color="#e8dff5"))
    # Reinstated box sits left of "Records screened" so its arrow to
    # "Reports sought" does not cross the exclusion arrow on the right
    with s.subgraph() as row:
        row.attr(rank="same")
        row.node("reinstated")
        row.node("screened")
    g.edge("reinstated", "screened", style="invis")

# Eligibility
with g.subgraph(name="cluster_elig") as s:
    s.attr(label="Eligibility", fontsize="11", fontcolor="#555555",
           style="filled", fillcolor="#f5f5f5", color="#cccccc",
           fontname="Helvetica Bold")
    s.node("sought", **main_node(
        f"Reports sought for retrieval\nn = {fmt(COUNTS['full_text_sought'])}"))
    s.node("excl_not_retrieved", **side_node(
        f"Reports not retrieved\nn = {fmt(COUNTS['full_text_not_retrieved'])}",
        color="#f5e8f5"))
    s.node("fulltext", **main_node(
        f"Reports assessed for eligibility\nn = {fmt(COUNTS['full_text_assessed'])}"))
    # Build exclusion reasons label (HTML label for mixed font sizes)
    if _ft_excl_reasons:
        _total_excl = sum(_ft_excl_reasons.values())
        _reason_rows = "\n".join(
            '<TR><TD ALIGN="LEFT">'
            f'<FONT POINT-SIZE="8" FACE="Helvetica">'
            f'  {REASON_LABELS.get(k, k)}: {v} ({v / _total_excl:.0%})'
            f'</FONT></TD></TR>'
            for k, v in sorted(_ft_excl_reasons.items(), key=lambda x: -x[1])
        )
        excl_full_label = (
            '<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1">'
            '<TR><TD ALIGN="CENTER">'
            f'<FONT POINT-SIZE="10" FACE="Helvetica">Excluded at full-text review</FONT>'
            '</TD></TR>'
            '<TR><TD ALIGN="CENTER">'
            f'<FONT POINT-SIZE="10" FACE="Helvetica">n = {fmt(COUNTS["excluded_full_text"])}</FONT>'
            '</TD></TR>'
            '<TR><TD ALIGN="LEFT">'
            '<FONT POINT-SIZE="8" FACE="Helvetica">Reasons for exclusion:</FONT>'
            '</TD></TR>'
            f'{_reason_rows}'
            '</TABLE>>'
        )
    else:
        excl_full_label = f"Excluded at full-text review\nn = {fmt(COUNTS['excluded_full_text'])}"
    s.node("excl_full", **side_node(excl_full_label))

# Included
with g.subgraph(name="cluster_incl") as s:
    s.attr(label="Included", fontsize="11", fontcolor="#555555",
           style="filled", fillcolor="#f5f5f5", color="#cccccc",
           fontname="Helvetica Bold", labeljust="l")
    s.node("included", **main_node(
        f"Studies included\nn = {fmt(COUNTS['included'])}", color="#d5ecd5"))

# ── Edges — main flow ─────────────────────────────────────────────────────────
# All three sources → dedup
g.edge("openalex", "dedup")
g.edge("pubmed",   "dedup")
g.edge("manual",   "dedup")

# Side arrow: duplicates removed
g.edge("dedup",    "dup_removed", color="#888888", arrowsize="0.7",
       style="dashed", constraint="false")

# Main flow
g.edge("dedup",      "pre_screen")
g.edge("pre_screen", "excl_pre",  color="#888888", arrowsize="0.7",
       style="dashed", constraint="false")
g.edge("pre_screen", "screened")
g.edge("screened",   "excl_screen",   color="#888888", arrowsize="0.7",
       style="dashed", constraint="false")

g.edge("screened",   "sought")
g.edge("reinstated", "sought", color="#888888", arrowsize="0.7")
g.edge("sought",     "excl_not_retrieved", color="#888888", arrowsize="0.7",
       style="dashed", constraint="false")
g.edge("sought",     "fulltext")
g.edge("fulltext",  "excl_full", color="#888888", arrowsize="0.7",
       style="dashed", constraint="false")

g.edge("fulltext",  "included")

# ── Render ────────────────────────────────────────────────────────────────────
out_dir = results_dir
out_dir.mkdir(exist_ok=True)

for fmt_ext in ("pdf", "png"):
    out_path = out_dir / f"prisma_flow.{fmt_ext}"
    g.render(filename="prisma_flow", directory=str(out_dir),
             format=fmt_ext, cleanup=True)
    print(f"Saved: {out_path}")
