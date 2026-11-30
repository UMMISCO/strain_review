# Strain-Level Analysis in Metagenomics: A Systematic Review of Methods, Challenges, and Perspectives

A systematic review (PRISMA 2020) of computational tools for **strain-level analysis in
metagenomics**. Combined searches of OpenAlex and PubMed, plus an expert corpus, were screened
down to **99 included tools**, surveyed by approach class (reference-based, de novo, hybrid) and
the genomic signal they exploit.

This repository contains both the **manuscript** and the **review pipeline**.

## Repository layout

| Path | Contents |
|---|---|
| `draft/sections/` | Section `.tex` files, shared by both builds |
| `draft/jmm/`, `draft/cbm/`, `draft/mdpi/` | Elsevier (Journal of Microbiological Methods; earlier Computers in Biology and Medicine) and MDPI builds, each with its own `Makefile` |
| `MDPI_microorganisms_template/` | MDPI class files and logos |
| `draft/figures/` | One indexed subfolder per figure, each with its generator script and output (`.pdf`/`.png`); `review_data.py` holds shared data/mappings |
| `systematic_review/` | Search and screening scripts, table/figure generators, and `results/` (screening decisions, extracted data, bibliometrics) |
| `biblio.bib` | Bibliography |

## Review pipeline

Three sources were searched and deduplicated by DOI:

- **OpenAlex** (`title`/`abstract` Boolean query, articles only): 924 records (6 May 2026) 
- **PubMed** (field-tagged Boolean query, NBIB export): 618 records (6 May 2026) 
- **Expert corpus** (prior domain knowledge + citation search): 43 records

Selection funnel (see PRISMA diagram, `systematic_review/results/prisma_flow.pdf`):

```
1,199 unique records (386 duplicates removed)
  → pre-screen: drop 80 without DOI, 59 without retrievable abstract  → 1,060
  → title/abstract screening (LLM agent then human review)            → 137
  → + 5 agent false-negatives reinstated via expert-corpus check      → 142
  → full-text eligibility (3 not retrieved, 40 excluded with reason)  → 99 included
```

Title/abstract screening used a large-language-model agent (Claude Sonnet 4.6) for sensitivity,
followed by single-reviewer human verification. A study was eligible only if it (1) used
metagenomic/shotgun data, (2) addressed strain-level/intraspecific variation, (3) introduced
or substantially modified a computational method, and (4) was published in peer-reviewed form by the
search cut-off (preprints excluded; a preprint or abstract duplicating an included article is
recorded as a duplicate). For each included tool, characteristics
(method category, approach, input, output, language, license, benchmarks) were extracted into
`systematic_review/results/fulltext_screening.json`.

## Build the manuscript

Requires LaTeX, plus `epstopdf`.

```bash
cd draft/jmm  && make   # draft_jmm.pdf, supplementary_jmm.pdf  (Elsevier, JMM)
cd draft/jmm  && make package   # flat .tex + Figure_N files in submission/jmm/source/
cd draft/cbm  && make   # draft_cbm.pdf, supplementary_cbm.pdf  (Elsevier, CBM)
cd draft/mdpi && make   # draft.pdf, supplementary.pdf          (MDPI)
make clean              # in either directory
cd submission/cbm && make   # submission files (needs pandoc)
```

## Reproduce figures, tables, and the flow diagram

Needs Python.

```bash
cd draft/figures && bash make_all_plots.sh                 # all manuscript/supplementary figures
cd systematic_review                                        # tables + PRISMA diagram
python3 generate_table_s1.py     # Table S1 (included studies)
python3 generate_table_s2.py     # Table S2 (excluded at full text, with reasons)
python3 generate_table_biblio.py # bibliometric table
python3 prisma_flow.py           # PRISMA flow diagram (counts read from results/)
```

All search results, screening decisions, extracted tool data, and bibliometrics live as
JSON/CSV under `systematic_review/results/`.
