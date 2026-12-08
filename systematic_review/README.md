# systematic_review/

Scripts and data behind the PRISMA pipeline. The selection funnel and eligibility criteria are
summarised in the root `README.md` and described in the manuscript (Methods); this file only says
which script produces which file, in which order.

## Pipeline

Steps 1–8 were run once and their outputs are frozen in `results/`. Step 9 can be re-run at any
time.

```bash
python openalex_litt_search.py     # 1. OpenAlex search (query_openalex.txt) → openalex_*_<timestamp>.*
                                   #    PubMed (query_pubmed.txt) was exported by hand → pubmed_search.txt
python fetch_abstracts.py          # 2. merge 3 sources, dedup by DOI, fetch abstracts → abstracts.json, screening_counts.json
python review_no_doi.py            # 3. CLI: manual check of the 80 DOI-less records → no_doi_review.json
                                   # 4. LLM agent screens title/abstract (prompt_screening.md) → prescreen_auto.json
python validate_prescreen.py       #    schema/coverage check of the agent output
python review_prescreen.py         # 5. CLI: human review of agent include/unsure → human_screening.json
python recover_false_negatives.py  # 6. reinstate the 5 agent false negatives found with the expert corpus
python review_fulltext.py          # 7. CLI: full-text eligibility + data extraction → fulltext_screening.json
python fetch_fwci.py               # 8. FWCI and citation counts from OpenAlex (29 October 2026) → fwci.csv

python prisma_flow.py              # 9. PRISMA diagram → prisma_flow.pdf/png
python generate_table_s1.py        #    Table S1 (included), S2 (excluded), bibliometric table
python generate_table_s2.py        #    (written to draft/sections/)
python generate_table_biblio.py
```

Step 4 has no script: the screening agent (Claude Sonnet 4.6) was run in Claude Code, with
`prompt_screening.md` as its instructions. The prompt itself tells the agent which files to read
(`results/abstracts_by_year/`) and where to write its decisions (`results/prescreen_auto.json`),
and it resumes from that file across sessions, so no record is screened twice.

`secret.txt` holds the OpenAlex API key (`OPENALEX_API=...`) and the contact email sent to NCBI
E-utilities (`EMAIL=...`, read by `fetch_abstracts.py` and `review_no_doi.py`), and is not tracked.

## `results/fulltext_screening.json`

The source of truth for the review: one object per record assessed at full text.

- `decision`: `include`, `exclude` or `not_retrieved`
- `exclusion_reason`: `application_only`, `not_metagenomic`, `no_strain_level`, `no_method`,
  `review_or_commentary`, `non_microbial`, `tool_unavailable`, `preprint` (no peer-reviewed
  version by 6 May 2026), `duplicate` (preprint/abstract of an included article), `other`;
  details in `exclusion_notes`
- `screened_by`: always `human` at this stage; the five false negatives reinstated at step 6 are
  flagged `human_override` in `human_screening.json`
- `characteristics` (included records only): `tool_name`, `year`, `method_category`, `approach`
  (`reference_based` / `de_novo` / `mixed`, the last combining a reference step with de novo
  reconstruction), `input_type`,
  `input_combined` (`true` when short and long reads are both required, absent when either
  suffices), `primary_output`, `multi_sample`
  (`no` / `beneficial` / `required`), `language`, `availability`, `license`,
  `real_data_benchmark`, `benchmark_datasets`, `notes`

`method_category` takes one of `snv_profiling`, `population_genetics`, `strain_tracking`,
`abundance_estimation`, `pangenome_based`, `de_novo_short`, `de_novo_long`, `hybrid_assembly`,
`haplotype_reconstruction`, `downstream_analysis`, `other`.

## Other files in `results/`

| File | Contents |
|---|---|
| `openalex_results_*.json`, `openalex_summary_*.csv` | Raw OpenAlex response and one-row-per-record summary |
| `pubmed_search.txt`, `legacy_manual_methods_litt.nbib` | PubMed export and expert corpus (NBIB) |
| `abstracts.json`, `abstracts_by_year/` | Deduplicated records with abstract and pre-screening status |
| `screening_counts.json` | Pre-screening exclusion counts read by `prisma_flow.py` |
| `prescreen_auto.json`, `human_screening.json` | Agent and human title/abstract decisions |
| `fwci.csv` | FWCI, citations, subfield per included study |
| `query_term_analysis.csv`, `query_cooccurrence.csv` | Query-term statistics (`query_term_analysis.py`) |
