#!/bin/bash
set -e
cd "$(dirname "$0")"

python3 01_query_heatmap/query_heatmap.py
python3 02_timeline/timeline.py
python3 03_alluvial/alluvial.py
python3 04_venn_sources/venn_sources.py
python3 05_query_terms/query_terms.py
python3 06_cooccurrence_heatmap/cooccurrence_heatmap.py
python3 07_fwci_year/fwci_year.py
python3 08_citations_year/citations_year.py
