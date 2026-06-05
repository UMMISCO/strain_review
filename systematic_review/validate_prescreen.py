"""
Validate results/prescreen_auto.json against the schema defined in prompt_screening.md.

Schema checks per record:
  - Required fields present: doi, decision, confidence, reason, signals, exclusion_reason
  - doi: non-empty string
  - decision: one of "include", "exclude", "unsure"
  - confidence: float in [0.0, 1.0]
  - reason: non-empty string
  - signals: dict with exactly the three boolean keys (metagenomic, strain_level, method)
  - exclusion_reason: null when decision == "include";
                      one of the allowed values when decision == "exclude";
                      null or one of the allowed values when decision == "unsure"
  - No duplicate DOIs within the file

Coverage checks against abstracts.json / abstracts_by_year/:
  - Every record with screening_status == "included" in abstracts.json appears in prescreen
  - No record with a non-included screening_status appears in prescreen
  - No DOI in prescreen is unknown (not in abstracts.json at all)
  - Records that were screened but not yet processed are listed as warnings

Exits with code 0 if valid (warnings are printed but do not fail), 1 if any errors found.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS_DIR    = Path(__file__).parent / "results"
PRESCREEN_PATH = RESULTS_DIR / "prescreen_auto.json"
ABSTRACTS_PATH = RESULTS_DIR / "abstracts.json"

VALID_DECISIONS = {"include", "exclude", "unsure"}
VALID_EXCLUSION_REASONS = {
    "not_metagenomic",
    "no_strain_level",
    "no_method",
    "application_only",
    "review_or_commentary",
    "non_microbial",
    "other",
}
REQUIRED_SIGNAL_KEYS = {"metagenomic", "strain_level", "method"}
REQUIRED_FIELDS = {"doi", "decision", "confidence", "reason", "signals", "exclusion_reason"}


def _norm_doi(doi) -> str | None:
    import re
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def _extract_openalex_id(value: str) -> str | None:
    """Return normalised OpenAlex work ID (e.g. 'w1234567890') if value looks like one."""
    import re
    m = re.search(r'(w\d+)$', value.strip().lower())
    return m.group(1) if m else None


def validate(path: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). errors are fatal; warnings are informational."""
    errors: list[str] = []
    warnings: list[str] = []

    # ── Load prescreen file ───────────────────────────────────────────────────
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return [f"File not found: {path}"], []

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return [f"Invalid JSON: {e}"], []

    if not isinstance(data, list):
        return [f"Top-level value must be a JSON array, got {type(data).__name__}"], []

    if len(data) == 0:
        errors.append("Array is empty — no records to validate.")
        return errors, warnings

    # ── Load abstracts.json early so we can use it during per-record checks ──
    known_dois:      set[str] = set()  # normalised DOIs
    known_oa_ids:    set[str] = set()  # normalised OpenAlex IDs (e.g. 'w1234567890')
    eligible_dois:   set[str] = set()
    non_eligible_dois: set[str] = set()
    abstracts_loaded = False

    if ABSTRACTS_PATH.exists():
        try:
            abstracts = json.loads(ABSTRACTS_PATH.read_text(encoding="utf-8"))
            for rec in abstracts:
                d = _norm_doi(rec.get("doi"))
                oa = _extract_openalex_id(rec.get("openalex_id") or "")
                if d:
                    known_dois.add(d)
                if oa:
                    known_oa_ids.add(oa)
                if d or oa:
                    key = d or oa
                    if rec.get("screening_status") == "included":
                        eligible_dois.add(key)
                    else:
                        non_eligible_dois.add(key)
            abstracts_loaded = True
        except json.JSONDecodeError as e:
            warnings.append(f"Cannot check coverage: abstracts.json is not valid JSON: {e}")
    else:
        warnings.append(
            f"Cannot check coverage: {ABSTRACTS_PATH} not found. Run fetch_abstracts.py first."
        )

    # ── Per-record schema validation ──────────────────────────────────────────
    seen_dois: dict[str, int] = {}

    for i, rec in enumerate(data):
        prefix = f"Record #{i}"

        if not isinstance(rec, dict):
            errors.append(f"{prefix}: expected object, got {type(rec).__name__}")
            continue

        # Required fields present
        missing = REQUIRED_FIELDS - rec.keys()
        if missing:
            errors.append(f"{prefix}: missing fields: {sorted(missing)}")

        # doi — may be a real DOI or an OpenAlex URL used as fallback identifier
        doi = rec.get("doi")
        if not isinstance(doi, str) or not doi.strip():
            errors.append(f"{prefix}: 'doi' must be a non-empty string (got {doi!r})")
        else:
            norm = _norm_doi(doi)
            oa_id = _extract_openalex_id(doi) if norm is None else None

            if norm is None and oa_id is None:
                errors.append(
                    f"{prefix}: 'doi' value '{doi}' is neither a valid DOI "
                    f"nor a recognised OpenAlex URL/ID"
                )

            if norm is None and oa_id is not None:
                # Agent used an OpenAlex URL — validate it exists in our corpus
                if abstracts_loaded and oa_id not in known_oa_ids:
                    errors.append(
                        f"{prefix}: 'doi' looks like an OpenAlex ID ('{doi}') "
                        f"but '{oa_id}' is not in abstracts.json"
                    )
                else:
                    warnings.append(
                        f"{prefix}: 'doi' is an OpenAlex URL ('{doi}') — "
                        f"the agent should have used the DOI instead"
                    )

            key = norm or oa_id or doi.strip().lower()
            if key in seen_dois:
                errors.append(
                    f"{prefix}: duplicate identifier '{doi}' — also at record #{seen_dois[key]}"
                )
            else:
                seen_dois[key] = i
            prefix = f"Record #{i} ({doi})"

        # decision
        decision = rec.get("decision")
        if decision not in VALID_DECISIONS:
            errors.append(
                f"{prefix}: 'decision' must be one of {sorted(VALID_DECISIONS)}, got {decision!r}"
            )

        # confidence
        confidence = rec.get("confidence")
        if not isinstance(confidence, (int, float)):
            errors.append(f"{prefix}: 'confidence' must be a number, got {type(confidence).__name__}")
        elif not (0.0 <= float(confidence) <= 1.0):
            errors.append(f"{prefix}: 'confidence' must be in [0.0, 1.0], got {confidence}")

        # reason
        reason = rec.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{prefix}: 'reason' must be a non-empty string")

        # signals
        signals = rec.get("signals")
        if not isinstance(signals, dict):
            errors.append(f"{prefix}: 'signals' must be an object, got {type(signals).__name__}")
        else:
            extra = set(signals.keys()) - REQUIRED_SIGNAL_KEYS
            missing_sig = REQUIRED_SIGNAL_KEYS - set(signals.keys())
            if missing_sig:
                errors.append(f"{prefix}: 'signals' missing keys: {sorted(missing_sig)}")
            if extra:
                errors.append(f"{prefix}: 'signals' has unexpected keys: {sorted(extra)}")
            for key in REQUIRED_SIGNAL_KEYS & set(signals.keys()):
                if not isinstance(signals[key], bool):
                    errors.append(
                        f"{prefix}: 'signals.{key}' must be boolean, got {type(signals[key]).__name__}"
                    )

        # exclusion_reason
        excl = rec.get("exclusion_reason")
        if decision == "include":
            if excl is not None:
                errors.append(
                    f"{prefix}: 'exclusion_reason' must be null when decision='include', got {excl!r}"
                )
        elif decision == "exclude":
            if excl not in VALID_EXCLUSION_REASONS:
                errors.append(
                    f"{prefix}: 'exclusion_reason' must be one of "
                    f"{sorted(VALID_EXCLUSION_REASONS)} when decision='exclude', got {excl!r}"
                )
        elif decision == "unsure":
            if excl is not None and excl not in VALID_EXCLUSION_REASONS:
                errors.append(
                    f"{prefix}: 'exclusion_reason' must be null or one of "
                    f"{sorted(VALID_EXCLUSION_REASONS)} when decision='unsure', got {excl!r}"
                )

    # ── Coverage check against abstracts.json ─────────────────────────────────
    if not abstracts_loaded:
        return errors, warnings

    # Rebuild the prescreen key set consistently with the per-record logic above
    prescreen_keys: set[str] = set(seen_dois.keys())

    all_known_keys = known_dois | known_oa_ids

    # 1. Keys in prescreen that are completely unknown in abstracts.json
    unknown = prescreen_keys - all_known_keys
    for key in sorted(unknown):
        errors.append(f"Identifier '{key}' in prescreen is not present in abstracts.json")

    # 2. Keys in prescreen that belong to non-eligible records
    wrongly_processed = prescreen_keys & non_eligible_dois
    for key in sorted(wrongly_processed):
        # Find the status for a clearer message
        status = next(
            (
                r.get("screening_status") for r in abstracts
                if _norm_doi(r.get("doi")) == key
                or _extract_openalex_id(r.get("openalex_id") or "") == key
            ),
            "unknown"
        )
        errors.append(
            f"Identifier '{key}' was screened but has screening_status='{status}' in abstracts.json "
            f"(should not have been sent for screening)"
        )

    # 3. Eligible records not yet processed (warning, not error)
    unprocessed = eligible_dois - prescreen_keys
    if unprocessed:
        warnings.append(
            f"{len(unprocessed)} eligible record(s) not yet processed "
            f"({len(eligible_dois)} eligible total, {len(prescreen_keys)} in prescreen):"
        )
        for key in sorted(unprocessed)[:20]:
            warnings.append(f"  missing: {key}")
        if len(unprocessed) > 20:
            warnings.append(f"  ... and {len(unprocessed) - 20} more")

    return errors, warnings


def main():
    path = PRESCREEN_PATH
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])

    print(f"Validating: {path}")
    errors, warnings = validate(path)

    if warnings:
        print(f"\n{len(warnings)} warning(s):\n")
        for w in warnings:
            print(f"  ⚠  {w}")

    if errors:
        print(f"\n{len(errors)} error(s) found:\n")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        decisions = [r.get("decision") for r in data]
        n_eligible = len(json.loads(ABSTRACTS_PATH.read_text())
                         if ABSTRACTS_PATH.exists() else [])
        print(f"\nAll {len(data)} records are schema-valid, no coverage errors.")
        print(f"  include: {decisions.count('include')}")
        print(f"  exclude: {decisions.count('exclude')}")
        print(f"  unsure:  {decisions.count('unsure')}")
        sys.exit(0)


if __name__ == "__main__":
    main()
