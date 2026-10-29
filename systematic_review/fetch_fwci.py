"""
Retrieves Field-Weighted Citation Impact (FWCI) from OpenAlex for all included studies.
Output: results/fwci.csv  (columns: doi, openalex_id, fwci, cited_by_count, subfield, publication_type)

FWCI normalises citation counts by document type, subfield, and publication year,
so values above 1.0 indicate above-average citation impact for the field.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_openalex_ids import doi_to_wid

OPENALEX_ENDPOINT = "https://api.openalex.org/works"
BATCH_SIZE = 50   # safe maximum for the doi filter pipe-list
RESULTS_DIR = Path(__file__).parent / "results"

# ── API key ────────────────────────────────────────────────
secret_file = Path(__file__).parent / "secret.txt"
OPENALEX_API = None
with open(secret_file) as f:
    for line in f:
        if line.startswith("OPENALEX_API="):
            OPENALEX_API = line.split("=", 1)[1].strip()
            break


def normalize_doi(doi) -> str | None:
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


SELECT_FIELDS = "id,doi,fwci,cited_by_count,primary_topic,type"


def fetch_fwci_batch(dois: list[str]) -> list[dict]:
    """Query OpenAlex for up to BATCH_SIZE DOIs; return list of work objects."""
    params = {
        "filter":   "doi:" + "|".join(dois),
        "select":   SELECT_FIELDS,
        "per_page": len(dois)
    }
    if OPENALEX_API:
        params["api_key"] = OPENALEX_API
    resp = requests.get(OPENALEX_ENDPOINT, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json().get("results", [])


def extract_fields(work: dict) -> dict:
    """Extract doi, openalex_id, fwci, and subfield from a work object."""
    subfield = None
    pt = work.get("primary_topic") or {}
    sf = pt.get("subfield") or {}
    subfield = sf.get("display_name")
    return {
        "openalex_id":       work.get("id"),
        "fwci":              work.get("fwci"),
        "cited_by_count":    work.get("cited_by_count"),
        "subfield":          subfield,
        "publication_type":  work.get("type"),
    }



# ── Load included studies ──────────────────────────────────────────────────────
ft_path = RESULTS_DIR / "fulltext_screening.json"
with open(ft_path) as f:
    records = json.load(f)

included = [r for r in records if r.get("decision") == "include"]
print(f"Included studies: {len(included)}")

# Separate studies with and without DOI
doi_to_record: dict[str, dict] = {}
no_doi_records: list[dict] = []
for r in included:
    doi = normalize_doi(r.get("doi"))
    if doi:
        doi_to_record[doi] = r
    else:
        no_doi_records.append(r)

print(f"  With DOI:    {len(doi_to_record)}")
print(f"  Without DOI: {len(no_doi_records)}")

# OpenAlex W-IDs recorded at search time; OpenAlex sometimes returns several
# works for one DOI (e.g. a misattributed record), so these break the tie
expected_wid: dict[str, str] = {}
for r in json.loads((RESULTS_DIR / "abstracts.json").read_text()):
    doi = normalize_doi(r.get("doi"))
    if doi and r.get("openalex_id"):
        expected_wid[doi] = r["openalex_id"].split("/")[-1]

# ── Query OpenAlex in batches ──────────────────────────────────────────────────
doi_list = list(doi_to_record.keys())
oa_by_doi: dict[str, dict] = {}   # normalized_doi → {openalex_id, fwci}


def keep(doi: str, fields: dict) -> bool:
    """True if this work should replace the one already stored for doi."""
    old = oa_by_doi.get(doi)
    if old is None:
        return True
    print(f"  [WARN] Several OpenAlex works for {doi}: {old['openalex_id']}, {fields['openalex_id']}")
    want = expected_wid.get(doi)
    if want:
        return fields["openalex_id"].endswith("/" + want)
    return (fields["cited_by_count"] or 0) > (old["cited_by_count"] or 0)

for i in range(0, len(doi_list), BATCH_SIZE):
    batch = doi_list[i : i + BATCH_SIZE]
    batch_num = i // BATCH_SIZE + 1
    total_batches = -(-len(doi_list) // BATCH_SIZE)
    print(f"Fetching batch {batch_num}/{total_batches} ({len(batch)} DOIs)...")
    works = fetch_fwci_batch(batch)
    for work in works:
        doi = normalize_doi(work.get("doi"))
        if doi:
            fields = extract_fields(work)
            if keep(doi, fields):
                oa_by_doi[doi] = fields
    if i + BATCH_SIZE < len(doi_list):
        time.sleep(0.15)   # stay within rate limits

found     = len(oa_by_doi)
not_found = len(doi_list) - found
print(f"\nFound in OpenAlex: {found}")
print(f"Not found:         {not_found}")

# ── Fallback: use doi_to_wid for any DOI missed by the batch filter ───────────
if not_found:
    missed = [d for d in doi_list if d not in oa_by_doi]
    print(f"Retrying {len(missed)} DOI(s) via doi_to_wid...")
    for doi in missed:
        wid = doi_to_wid(doi)
        if wid:
            params = {"select": SELECT_FIELDS}
            if OPENALEX_API:
                params["api_key"] = OPENALEX_API
            resp = requests.get(f"{OPENALEX_ENDPOINT}/{wid}", params=params, timeout=30)
            resp.raise_for_status()
            oa_by_doi[doi] = extract_fields(resp.json())
            print(f"  Recovered: {doi}  (WID: {wid})")
        else:
            print(f"  Still not found: {doi}")
        time.sleep(0.15)

# ── Build CSV rows (one per included study, same order as fulltext_screening) ──
rows = []
for r in included:
    doi = normalize_doi(r.get("doi"))
    entry = oa_by_doi.get(doi) if doi else None
    rows.append({
        "doi":              doi or "",
        "openalex_id":      entry["openalex_id"]      if entry else None,
        "fwci":             entry["fwci"]             if entry else None,
        "cited_by_count":   entry["cited_by_count"]   if entry else None,
        "subfield":         entry["subfield"]         if entry else None,
        "publication_type": entry["publication_type"] if entry else None,
    })

# ── Save ───────────────────────────────────────────────────────────────────────
out_path = RESULTS_DIR / "fwci.csv"
with open(out_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["doi", "openalex_id", "fwci", "cited_by_count", "subfield", "publication_type"])
    writer.writeheader()
    writer.writerows(rows)

n_fwci = sum(1 for r in rows if r["fwci"] is not None)
print(f"\nSaved: {out_path}")
print(f"FWCI available: {n_fwci}/{len(rows)}")
if n_fwci:
    values = [r["fwci"] for r in rows if r["fwci"] is not None]
    print(f"FWCI range: {min(values):.3f} – {max(values):.3f}  "
          f"(median {sorted(values)[len(values)//2]:.3f})")
