"""
Collect abstracts for all identified records and apply the first screening step.

PRISMA phases covered
---------------------
  Identification  — load OpenAlex JSON + PubMed NBIB + Manual NBIB,
                    deduplicate by DOI
  Screening       — reconstruct/fetch abstracts; auto-exclude records that
                    have neither a DOI nor an abstract (unidentifiable)

Outputs
-------
  results/abstracts.json
      All records after deduplication, including excluded ones.
      Each record carries a "screening_status" field:
        "included"      — passed both screening steps
        "excl_no_doi"   — excluded before abstract fetching (no DOI)
        "excl_no_abstr" — excluded after abstract fetching (no abstract)

  results/abstracts_by_year/<year>.json
      Included records only, split by publication year.
      results/abstracts_by_year/unknown.json for records without a year.

  results/screening_counts.json
      Machine-readable exclusion counts for prisma_flow.py.

Record schema
-------------
  {
    "doi":              str | null,
    "openalex_id":      str | null,
    "pmid":             str | null,
    "title":            str,
    "year":             int | null,
    "abstract":         str,          // empty string if unavailable
    "source":           "openalex" | "pubmed_nbib" | "manual_nbib"
                      | "pubmed_api" | "missing",
    "screening_status": "included" | "excl_no_doi" | "excl_no_abstr"
  }
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import requests

RESULTS_DIR    = Path(__file__).parent / "results"
PUBMED_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH  = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
DELAY          = 0.11                         # ~9 req/s

_secret = Path(__file__).parent / "secret.txt"
EMAIL: str = ""
if _secret.exists():
    for _line in _secret.read_text().splitlines():
        if _line.startswith("EMAIL="):
            EMAIL = _line.split("=", 1)[1].strip()
            break


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def normalize_doi(doi) -> str | None:
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def reconstruct_abstract(inverted_index: dict) -> str:
    """Reconstruct plain-text abstract from OpenAlex inverted index."""
    positions = sorted(
        (pos, word)
        for word, positions in inverted_index.items()
        for pos in positions
    )
    return " ".join(word for _, word in positions)


def _parse_nbib_record(raw: str) -> dict:
    rec: dict = {"pmid": None, "doi": None, "title": "", "year": None, "abstract": ""}
    current_tag = None
    current_val: list[str] = []

    def flush():
        if current_tag is None:
            return
        val = " ".join(current_val).strip()
        if current_tag == "PMID":
            rec["pmid"] = val
        elif current_tag == "TI":
            rec["title"] = val
        elif current_tag == "AB":
            rec["abstract"] = val
        elif current_tag == "DP":
            m = re.search(r'(\d{4})', val)
            if m:
                rec["year"] = int(m.group(1))
        elif current_tag == "AID":
            m = re.match(r'(10\.\S+)\s+\[doi\]', val)
            if m:
                rec["doi"] = normalize_doi(m.group(1))

    for line in raw.splitlines():
        if line.startswith("      ") and current_tag is not None:
            current_val.append(line.strip())
            continue
        m = re.match(r'^([A-Z0-9]{2,4})\s*-\s+(.*)', line)
        if m:
            flush()
            current_tag = m.group(1)
            current_val = [m.group(2).strip()]
        else:
            flush()
            current_tag = None
            current_val = []
    flush()
    return rec


def parse_nbib(path: Path, source_label: str) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    records = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block.startswith("PMID"):
            continue
        rec = _parse_nbib_record(block)
        rec["source"]      = source_label
        rec["openalex_id"] = None
        records.append(rec)
    return records


def pubmed_abstract_by_doi(doi: str) -> str | None:
    """Query the PubMed E-utilities API for an abstract given a DOI."""
    try:
        r = requests.get(PUBMED_ESEARCH, params={
            "db": "pubmed", "term": f"{doi}[doi]",
            "retmode": "json", "retmax": "1", "email": EMAIL,
        }, timeout=10)
        r.raise_for_status()
        ids = r.json().get("esearchresult", {}).get("idlist", [])
    except Exception:
        return None
    if not ids:
        return None

    time.sleep(DELAY)
    pmid = ids[0]
    try:
        r = requests.get(PUBMED_EFETCH, params={
            "db": "pubmed", "id": pmid,
            "retmode": "xml", "rettype": "abstract", "email": EMAIL,
        }, timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception:
        return None

    parts = [el.text or "" for el in root.iter("AbstractText") if el.text]
    return " ".join(parts) if parts else None


# ══════════════════════════════════════════════════════════════════════════════
# PRISMA — Identification
# ══════════════════════════════════════════════════════════════════════════════

def load_and_deduplicate() -> list[dict]:
    """
    Load all three sources and deduplicate by DOI.
    Priority: openalex > pubmed_nbib > manual_nbib.
    Records without a DOI are kept (cannot be deduplicated).
    Returns the list of unique records (without screening_status yet).
    """
    # OpenAlex
    json_files = sorted(RESULTS_DIR.glob("openalex_results_*.json"))
    if not json_files:
        raise FileNotFoundError("No openalex_results_*.json found. Run openalex_litt_search.py first.")
    with open(json_files[-1]) as f:
        oa_data = json.load(f)["results"]
    print(f"[Identification] OpenAlex records:    {len(oa_data)}")

    oa_with_abstract, oa_without = [], []
    for r in oa_data:
        doi = normalize_doi(r.get("doi", ""))
        rec = {
            "doi":         doi,
            "openalex_id": r.get("id") or None,
            "pmid":        None,
            "title":       r.get("display_name", ""),
            "year":        r.get("publication_year"),
            "abstract":    "",
            "source":      "missing",
        }
        inv = r.get("abstract_inverted_index")
        if inv:
            rec["abstract"] = reconstruct_abstract(inv)
            rec["source"]   = "openalex"
            oa_with_abstract.append(rec)
        else:
            oa_without.append(rec)

    # PubMed NBIB
    pubmed_path = RESULTS_DIR / "pubmed_search.txt"
    pubmed_records = parse_nbib(pubmed_path, "pubmed_nbib") if pubmed_path.exists() else []
    print(f"[Identification] PubMed NBIB records: {len(pubmed_records)}")

    # Manual NBIB
    manual_path = RESULTS_DIR / "legacy_manual_methods_litt.nbib"
    manual_records = parse_nbib(manual_path, "manual_nbib") if manual_path.exists() else []
    print(f"[Identification] Manual NBIB records: {len(manual_records)}")

    # Deduplicate: priority openalex > pubmed_nbib > manual_nbib
    seen_dois: set[str] = set()
    all_records: list[dict] = []

    def add(records):
        for rec in records:
            doi = rec.get("doi")
            if doi and doi in seen_dois:
                continue
            if doi:
                seen_dois.add(doi)
            else:
                # No DOI — mark immediately; still kept for completeness in abstracts.json
                rec["screening_status"] = "excl_no_doi"
            all_records.append(rec)

    add(oa_with_abstract)
    add(pubmed_records)
    add(manual_records)

    # OpenAlex records without abstract: drop if DOI already seen, else keep for API fallback
    # Also mark no-DOI OpenAlex records for early exclusion
    api_candidates = []
    no_doi_excl    = []
    for rec in oa_without:
        doi = rec["doi"]
        if doi and doi in seen_dois:
            continue
        if doi:
            seen_dois.add(doi)
            api_candidates.append(rec)   # has DOI, no abstract → try API
        else:
            rec["screening_status"] = "excl_no_doi"
            no_doi_excl.append(rec)      # no DOI → exclude immediately

    # Merge OA no-doi records into all_records before counting
    all_records.extend(no_doi_excl)

    n_excl_no_doi = sum(1 for r in all_records if r.get("screening_status") == "excl_no_doi")
    n_total = len(all_records) + len(api_candidates)
    n_dups  = (len(oa_data) + len(pubmed_records) + len(manual_records)) - n_total
    print(f"[Identification] After deduplication: {n_total} unique records "
          f"({n_dups} duplicates removed)")
    print(f"[Identification] Records without DOI (auto-excluded): {n_excl_no_doi}")

    return all_records, api_candidates


# ══════════════════════════════════════════════════════════════════════════════
# PRISMA — Screening
# ══════════════════════════════════════════════════════════════════════════════

def fetch_missing_abstracts(all_records: list[dict],
                            api_candidates: list[dict]) -> list[dict]:
    """
    For OpenAlex records without an abstract, attempt PubMed API retrieval.
    Skips any DOI that already has an abstract in the existing abstracts.json
    (idempotent: re-running never changes a previously resolved record).
    Appends results to all_records and returns the complete list.
    """
    # Load all previously attempted DOIs from abstracts.json to ensure
    # idempotency: re-running never changes a previously resolved record,
    # including ones that returned no abstract ("missing").
    existing_abstract: dict[str, str] = {}
    existing_source:   dict[str, str] = {}
    previously_tried:  set[str]       = set()
    _abs_path = RESULTS_DIR / "abstracts.json"
    if _abs_path.exists():
        import json as _json
        for r in _json.loads(_abs_path.read_text()):
            d = r.get("doi")
            if not d:
                continue
            src = r.get("source", "")
            if src in ("pubmed_api", "missing"):
                previously_tried.add(d)
            if r.get("abstract"):
                existing_abstract[d] = r["abstract"]
                existing_source[d]   = src

    n_cached  = sum(1 for rec in api_candidates if rec.get("doi") in previously_tried)
    n_fetch   = len(api_candidates) - n_cached
    print(f"\n[Screening] Step 2 — fetching abstracts via PubMed API "
          f"for {n_fetch} records ({n_cached} reused from previous run) ...")

    for i, rec in enumerate(api_candidates, 1):
        doi = rec["doi"]
        if doi and doi in previously_tried:
            if doi in existing_abstract:
                rec["abstract"] = existing_abstract[doi]
                rec["source"]   = existing_source.get(doi, "pubmed_api")
            else:
                rec["source"] = "missing"
            print(f"  [{i}/{len(api_candidates)}] {doi} ... cached ({rec['source']})")
        elif doi:
            print(f"  [{i}/{len(api_candidates)}] {doi}", end=" ... ", flush=True)
            abstract = pubmed_abstract_by_doi(doi)
            time.sleep(DELAY)
            if abstract:
                print("found")
                rec["abstract"] = abstract
                rec["source"]   = "pubmed_api"
            else:
                print("not found")
                rec["source"] = "missing"
        else:
            rec["source"] = "missing"
        all_records.append(rec)

    return all_records


def apply_screening(all_records: list[dict]) -> list[dict]:
    """
    Post-abstract-fetching exclusion: records that still have no abstract
    are excluded (they had a DOI but abstract is unavailable everywhere).
    Records already marked excl_no_doi are left unchanged.
    """
    n_no_abstr = 0
    for rec in all_records:
        if rec.get("screening_status") == "excl_no_doi":
            continue
        if not rec["abstract"]:
            rec["screening_status"] = "excl_no_abstr"
            n_no_abstr += 1
        else:
            rec["screening_status"] = "included"

    n_no_doi   = sum(1 for r in all_records if r.get("screening_status") == "excl_no_doi")
    n_included = len(all_records) - n_no_doi - n_no_abstr
    print(f"[Screening] Excluded (no abstract, has DOI):  {n_no_abstr} records")
    print(f"[Screening] Records passing all auto-steps:   {n_included}")
    return all_records


# ══════════════════════════════════════════════════════════════════════════════
# Output
# ══════════════════════════════════════════════════════════════════════════════

def save_outputs(all_records: list[dict]) -> None:
    total     = len(all_records)
    n_with    = sum(1 for r in all_records if r["abstract"])
    included   = [r for r in all_records if r["screening_status"] == "included"]
    n_no_doi   = sum(1 for r in all_records if r["screening_status"] == "excl_no_doi")
    n_no_abst  = sum(1 for r in all_records if r["screening_status"] == "excl_no_abstr")

    print(f"\n[Summary] Total unique records:       {total}")
    print(f"          With abstract:              {n_with} ({100*n_with/total:.1f}%)")
    for src in ("openalex", "pubmed_nbib", "manual_nbib", "pubmed_api", "missing"):
        n = sum(1 for r in all_records if r["source"] == src)
        print(f"            {src:<15} {n}")
    print(f"          Excluded (no DOI):          {n_no_doi}")
    print(f"          Excluded (no abstract):     {n_no_abst}")
    print(f"          Included (all auto-steps):  {len(included)}")

    # Flat JSON — all records
    out_flat = RESULTS_DIR / "abstracts.json"
    out_flat.write_text(
        json.dumps(all_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nSaved: {out_flat}")

    # Machine-readable counts for prisma_flow.py
    screening_counts = {
        "excluded_no_doi":      n_no_doi,
        "excluded_no_abstract": n_no_abst,
        "screened":             len(included),
    }
    counts_path = RESULTS_DIR / "screening_counts.json"
    counts_path.write_text(json.dumps(screening_counts, indent=2), encoding="utf-8")
    print(f"Saved: {counts_path}")

    # Per-year JSON — included records only
    by_year: dict[str, list] = defaultdict(list)
    for rec in included:
        key = str(rec["year"]) if rec["year"] is not None else "unknown"
        by_year[key].append(rec)

    year_dir = RESULTS_DIR / "abstracts_by_year"
    year_dir.mkdir(exist_ok=True)
    for old in year_dir.glob("*.json"):
        old.unlink()
    for year_key, recs in sorted(by_year.items()):
        (year_dir / f"{year_key}.json").write_text(
            json.dumps(recs, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(f"Saved {len(by_year)} year files → {year_dir}/  (included records only)")


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════

def main():
    # ── Identification ────────────────────────────────────────────────────────
    all_records, api_candidates = load_and_deduplicate()

    # ── Screening ─────────────────────────────────────────────────────────────
    all_records = fetch_missing_abstracts(all_records, api_candidates)
    all_records = apply_screening(all_records)

    # ── Output ────────────────────────────────────────────────────────────────
    save_outputs(all_records)


if __name__ == "__main__":
    main()
