#!/usr/bin/env python3
from __future__ import annotations
"""
Recover specific records into human_screening.json as human-override inclusions.

Use this for false negatives: papers that are in the corpus (abstracts.json)
but were incorrectly excluded by the automated screener and therefore never
reached the human review step.

Usage:
    python recover_false_negatives.py

Edit the RECOVER list below to add or remove DOIs.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"
ABSTRACTS_PATH = RESULTS_DIR / "abstracts.json"
PRESCREEN_PATH = RESULTS_DIR / "prescreen_auto.json"
OUTPUT_PATH    = RESULTS_DIR / "human_screening.json"

# ── List of DOIs to recover ───────────────────────────────────────────────────
# Add (doi, override_reason) tuples here.
# override_reason should briefly explain why the agent was wrong.

RECOVER: list[tuple[str, str]] = [
    (
        "10.1038/s41587-023-01688-w",
        "Agent false negative: StrainPhlAn4 / MetaPhlAn4 update; extends "
        "marker-gene SNV profiling — clearly a method paper.",
    ),
    (
        "10.1093/bioinformatics/btae047",
        "Agent false negative: YACHT introduces a statistical k-mer test for "
        "strain-level detection from metagenomes.",
    ),
    (
        "10.1186/s12859-024-05768-9",
        "Agent false negative: Mora is a computational post-processing tool "
        "for correcting abundance estimates in metagenomic strain profiling.",
    ),
    (
        "10.1038/s41587-026-03053-z",
        "Agent false negative: myloasm introduces a SNPmer-based string-graph "
        "assembler for strain-resolved metagenome assembly.",
    ),
    (
        "10.1101/gr.280510.125",
        "Agent false negative: devider introduces a positional de Bruijn graph "
        "approach for haplotype-level reconstruction from long reads.",
    ),
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def norm(doi) -> str | None:
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    return doi if doi.startswith("10.") else None


def load_json(path: Path) -> list:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save_json(path: Path, data: list) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 70)
    print("Recovering agent false negatives into human_screening.json")
    print("=" * 70)

    abstracts  = load_json(ABSTRACTS_PATH)
    prescreen  = load_json(PRESCREEN_PATH)
    hs_records = load_json(OUTPUT_PATH)

    abstr_idx = {norm(r["doi"]): r for r in abstracts if norm(r.get("doi"))}
    pre_idx   = {norm(r["doi"]): r for r in prescreen if norm(r.get("doi"))}
    hs_idx    = {norm(r["doi"]): r for r in hs_records if norm(r.get("doi"))}

    added   = 0
    skipped = 0

    for doi_raw, override_reason in RECOVER:
        doi = norm(doi_raw)
        if not doi:
            print(f"  [WARN] Invalid DOI: {doi_raw!r}")
            continue

        if doi in hs_idx:
            existing_dec = hs_idx[doi].get("human_decision")
            print(f"  [SKIP] Already in human_screening ({existing_dec}): {doi}")
            skipped += 1
            continue

        a = abstr_idx.get(doi)
        if not a:
            print(f"  [WARN] DOI not found in abstracts.json — skipping: {doi}")
            continue

        p = pre_idx.get(doi)

        record = {
            "doi":                    a.get("doi") or doi_raw,
            "title":                  a.get("title", ""),
            "year":                   a.get("year"),
            "abstract":               a.get("abstract", ""),
            "openalex_id":            a.get("openalex_id"),
            "pmid":                   a.get("pmid"),
            "source":                 a.get("source", ""),
            # Agent fields (preserved for transparency)
            "agent_decision":         p.get("decision") if p else "exclude",
            "agent_confidence":       p.get("confidence") if p else None,
            "agent_reason":           p.get("reason", "") if p else "",
            "agent_signals":          p.get("signals", {}) if p else {},
            "agent_exclusion_reason": p.get("exclusion_reason") if p else None,
            # Human override
            "human_decision":         "include",
            "human_exclusion_reason": None,
            "human_override_reason":  override_reason,
            "reviewed_at":            datetime.now(timezone.utc).isoformat(),
            "screened_by":            "human_override",
        }

        hs_records.append(record)
        hs_idx[doi] = record
        print(f"  [ADD]  {a['title'][:60]}")
        print(f"         {doi}")
        added += 1

    save_json(OUTPUT_PATH, hs_records)

    print(f"\n{'─' * 70}")
    print(f"Added:   {added}")
    print(f"Skipped: {skipped}  (already present)")
    print(f"Saved  → {OUTPUT_PATH}")

    if added:
        print(
            f"\nNext step: run  python seed_fulltext.py  to pre-populate the "
            f"fulltext characteristics for any of the recovered papers that "
            f"are described in the draft tables."
        )


if __name__ == "__main__":
    main()
