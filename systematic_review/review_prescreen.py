#!/usr/bin/env python3
"""
Interactive CLI for human review of auto-prescreened records.

Steps:
  1. Validates prescreen_auto.json (fails on any error or warning)
  2. Loads "include" and "unsure" records from prescreen_auto.json
  3. Enriches each with full metadata from abstracts_by_year/
  4. Presents each record for human include/exclude decision
  5. Saves decisions to results/human_screening.json (auto-saved after each)

Resume: already-reviewed DOIs are skipped automatically.

Usage:
    python review_prescreen.py

Requires: pip install rich
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Prompt
    from rich.rule import Rule
    from rich.table import Table
    from rich.text import Text
    from rich import box
except ImportError:
    print("ERROR: 'rich' is not installed. Run: pip install rich")
    sys.exit(1)

# Import validator from same directory
sys.path.insert(0, str(Path(__file__).parent))
from validate_prescreen import validate as _validate_prescreen, PRESCREEN_PATH

RESULTS_DIR       = Path(__file__).parent / "results"
ABSTRACTS_YEAR_DIR = RESULTS_DIR / "abstracts_by_year"
OUTPUT_PATH       = RESULTS_DIR / "human_screening.json"

ABSTRACT_PREVIEW_LEN = 500  # characters shown by default

EXCLUSION_REASONS = [
    ("not_metagenomic",     "Not based on metagenomic / shotgun sequencing data"),
    ("no_strain_level",     "No strain-level or intraspecies resolution"),
    ("no_method",           "No method / tool development"),
    ("application_only",    "Application study only, no novel method"),
    ("review_or_commentary","Review, opinion, or perspective article"),
    ("non_microbial",       "Non-microbial subject"),
    ("other",               "Other reason"),
]

console = Console()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _norm_doi(doi) -> str | None:
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def _extract_openalex_id(value: str) -> str | None:
    m = re.search(r'(w\d+)$', (value or "").strip().lower())
    return m.group(1) if m else None


def load_abstracts_index() -> tuple[dict, dict]:
    """Return (doi → record, openalex_id → record) from all abstracts_by_year files."""
    doi_idx: dict[str, dict] = {}
    oa_idx:  dict[str, dict] = {}
    for f in ABSTRACTS_YEAR_DIR.glob("*.json"):
        for rec in json.loads(f.read_text(encoding="utf-8")):
            d = _norm_doi(rec.get("doi"))
            if d:
                doi_idx[d] = rec
            oa = _extract_openalex_id(rec.get("openalex_id") or "")
            if oa:
                oa_idx[oa] = rec
    return doi_idx, oa_idx


def load_existing_reviews() -> dict[str, dict]:
    """Return normalised-DOI → review record for already-reviewed entries."""
    if OUTPUT_PATH.exists():
        data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
        return {_norm_doi(r.get("doi")) or r.get("doi", ""): r for r in data}
    return {}


def save_reviews(reviews: dict) -> None:
    OUTPUT_PATH.write_text(
        json.dumps(list(reviews.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ── Display ───────────────────────────────────────────────────────────────────

def _signal_icon(val: bool) -> str:
    return "[green]✓[/green]" if val else "[red]✗[/red]"


def display_record(
    idx: int,
    total: int,
    abstract_rec: dict,
    prescreen_rec: dict,
    show_full_abstract: bool,
) -> None:
    console.clear()

    # ── Header ────────────────────────────────────────────────────────────────
    console.print(Rule(
        f"[bold]Record {idx} / {total}[/bold]   "
        f"[dim]human_screening.json: {idx - 1} saved[/dim]",
        style="blue"
    ))

    # ── Metadata table ────────────────────────────────────────────────────────
    meta = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    meta.add_column("Field", style="bold cyan", no_wrap=True)
    meta.add_column("Value")

    title = abstract_rec.get("title", "(no title)")
    meta.add_row("Title",  Text(title, style="bold white"))
    meta.add_row("Year",   str(abstract_rec.get("year") or "—"))
    meta.add_row("DOI",    abstract_rec.get("doi") or "—")
    meta.add_row("Source", abstract_rec.get("source") or "—")
    if abstract_rec.get("openalex_id"):
        meta.add_row("OpenAlex", abstract_rec["openalex_id"])
    if abstract_rec.get("pmid"):
        meta.add_row("PMID", abstract_rec["pmid"])

    console.print(Panel(meta, title="[bold blue]Paper metadata[/bold blue]",
                        border_style="blue", padding=(0, 1)))

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = abstract_rec.get("abstract", "")
    if abstract:
        if show_full_abstract or len(abstract) <= ABSTRACT_PREVIEW_LEN:
            abstract_text = abstract
        else:
            abstract_text = abstract[:ABSTRACT_PREVIEW_LEN] + (
                f"\n[dim]... ({len(abstract) - ABSTRACT_PREVIEW_LEN} more chars — press [a] to expand)[/dim]"
            )
    else:
        abstract_text = "[dim italic]No abstract available[/dim italic]"

    console.print(Panel(abstract_text, title="[bold blue]Abstract[/bold blue]",
                        border_style="dim blue", padding=(0, 1)))

    # ── Agent decision ────────────────────────────────────────────────────────
    decision  = prescreen_rec.get("decision", "?")
    conf      = prescreen_rec.get("confidence", "?")
    reason    = prescreen_rec.get("reason", "")
    excl      = prescreen_rec.get("exclusion_reason")
    signals   = prescreen_rec.get("signals", {})

    dec_color = {"include": "green", "unsure": "yellow", "exclude": "red"}.get(decision, "white")
    dec_label = f"[bold {dec_color}]{decision.upper()}[/bold {dec_color}]"
    conf_str  = f"{float(conf):.2f}" if isinstance(conf, (int, float)) else str(conf)

    agent_info = (
        f"Decision:   {dec_label}   Confidence: [bold]{conf_str}[/bold]\n"
        f"Reason:     {reason}"
    )
    if excl:
        agent_info += f"\nExclusion:  [italic]{excl}[/italic]"

    sig_line = (
        f"Metagenomic: {_signal_icon(signals.get('metagenomic', False))}   "
        f"Strain-level: {_signal_icon(signals.get('strain_level', False))}   "
        f"Method: {_signal_icon(signals.get('method', False))}"
    )
    agent_info += f"\nSignals:    {sig_line}"

    console.print(Panel(agent_info, title="[bold yellow]Agent screening decision[/bold yellow]",
                        border_style="yellow", padding=(0, 1)))


def prompt_decision() -> tuple[str, str | None]:
    """
    Ask the user for their decision. Returns (decision, exclusion_reason).
    decision is one of: "include", "exclude", "skip", "quit", "toggle_abstract".
    """
    console.print(
        "\n[bold]Your decision:[/bold]  "
        "[green][i][/green] Include   "
        "[red][e][/red] Exclude   "
        "[dim][s][/dim] Skip (review later)   "
        "[cyan][a][/cyan] Toggle full abstract   "
        "[dim][q][/dim] Quit & save\n"
    )

    while True:
        choice = Prompt.ask("[bold]>[/bold]", default="").strip().lower()

        if choice in ("i", "include"):
            return "include", None

        if choice in ("a", "abstract"):
            return "toggle_abstract", None

        if choice in ("s", "skip"):
            return "skip", None

        if choice in ("q", "quit"):
            return "quit", None

        if choice in ("e", "exclude"):
            console.print("\n[bold red]Exclusion reason:[/bold red]")
            for i, (key, label) in enumerate(EXCLUSION_REASONS, 1):
                console.print(f"  [bold]{i}[/bold]  {label}")
            while True:
                num = Prompt.ask("\n[bold]Number[/bold]", default="").strip()
                if num.isdigit() and 1 <= int(num) <= len(EXCLUSION_REASONS):
                    return "exclude", EXCLUSION_REASONS[int(num) - 1][0]
                console.print(f"[red]Enter a number between 1 and {len(EXCLUSION_REASONS)}[/red]")

        console.print("[red]Please press i / e / s / a / q[/red]")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    console.rule("[bold blue]Human Screening Review[/bold blue]")

    # ── Step 1: Validate prescreen ────────────────────────────────────────────
    console.print(f"\nValidating [cyan]{PRESCREEN_PATH}[/cyan] …")
    errors, warnings = _validate_prescreen(PRESCREEN_PATH)

    if warnings:
        console.print(f"\n[yellow]⚠  {len(warnings)} warning(s):[/yellow]")
        for w in warnings:
            console.print(f"  [yellow]{w}[/yellow]")

    if errors:
        console.print(f"\n[bold red]✗  {len(errors)} error(s) — cannot proceed:[/bold red]")
        for e in errors:
            console.print(f"  [red]{e}[/red]")
        sys.exit(1)

    if warnings:
        console.print(
            "\n[bold yellow]Warnings found. Fix the issues above before reviewing.[/bold yellow]"
        )
        sys.exit(1)

    console.print("[green]✓ Validation passed[/green]")

    # ── Step 2: Load data ─────────────────────────────────────────────────────
    prescreen_all = json.loads(PRESCREEN_PATH.read_text(encoding="utf-8"))
    to_review = [r for r in prescreen_all if r.get("decision") in ("include", "unsure")]
    console.print(f"\nRecords from prescreen: [bold]{len(prescreen_all)}[/bold] total, "
                  f"[bold]{len(to_review)}[/bold] to review (include + unsure)")

    doi_idx, oa_idx = load_abstracts_index()
    existing = load_existing_reviews()
    console.print(f"Already reviewed: [bold]{len(existing)}[/bold]")

    # Filter out already-reviewed
    pending = []
    for rec in to_review:
        key = _norm_doi(rec.get("doi")) or _extract_openalex_id(rec.get("doi") or "")
        if key and key not in existing:
            pending.append(rec)

    if not pending:
        console.print("\n[bold green]All records have been reviewed! ✓[/bold green]")
        console.print(f"Results: [cyan]{OUTPUT_PATH}[/cyan]")
        sys.exit(0)

    console.print(f"Pending:          [bold]{len(pending)}[/bold]\n")
    input("Press Enter to start reviewing …")

    # ── Step 3: Review loop ───────────────────────────────────────────────────
    reviews = dict(existing)  # copy so we can update incrementally
    total = len(pending)
    show_full_abstract = False

    for idx, prescreen_rec in enumerate(pending, 1):
        doi_raw = prescreen_rec.get("doi", "")
        doi_key = _norm_doi(doi_raw) or _extract_openalex_id(doi_raw) or doi_raw

        # Find matching abstract record
        abstract_rec = doi_idx.get(_norm_doi(doi_raw) or "")
        if abstract_rec is None:
            abstract_rec = oa_idx.get(_extract_openalex_id(doi_raw) or "")
        if abstract_rec is None:
            # Fallback: use what's available in the prescreen record itself
            abstract_rec = {
                "doi": doi_raw,
                "title": "(metadata not found in abstracts_by_year)",
                "year": None,
                "abstract": "",
                "source": "unknown",
            }

        show_full_abstract = False

        while True:
            display_record(
                idx + len(existing),   # account for already-reviewed offset
                total + len(existing),
                abstract_rec,
                prescreen_rec,
                show_full_abstract,
            )
            decision, excl_reason = prompt_decision()

            if decision == "toggle_abstract":
                show_full_abstract = not show_full_abstract
                continue

            if decision == "quit":
                save_reviews(reviews)
                console.print(f"\n[green]Saved {len(reviews)} reviews → {OUTPUT_PATH}[/green]")
                console.print("[dim]Run again to continue where you left off.[/dim]")
                sys.exit(0)

            if decision == "skip":
                console.print("[dim]Skipped — will appear again next session.[/dim]")
                break  # don't save, loop to next

            # Save the review
            reviews[doi_key] = {
                "doi":                   abstract_rec.get("doi") or doi_raw,
                "title":                 abstract_rec.get("title", ""),
                "year":                  abstract_rec.get("year"),
                "abstract":              abstract_rec.get("abstract", ""),
                "openalex_id":           abstract_rec.get("openalex_id"),
                "pmid":                  abstract_rec.get("pmid"),
                "source":                abstract_rec.get("source", ""),
                "agent_decision":        prescreen_rec.get("decision"),
                "agent_confidence":      prescreen_rec.get("confidence"),
                "agent_reason":          prescreen_rec.get("reason", ""),
                "agent_signals":         prescreen_rec.get("signals", {}),
                "agent_exclusion_reason":prescreen_rec.get("exclusion_reason"),
                "human_decision":        decision,
                "human_exclusion_reason":excl_reason,
                "reviewed_at":           datetime.now(timezone.utc).isoformat(),
            }
            save_reviews(reviews)

            label = "[green]INCLUDED[/green]" if decision == "include" else "[red]EXCLUDED[/red]"
            console.print(f"\n{label} — saved ({len(reviews)} total)")
            break

    # ── Done ──────────────────────────────────────────────────────────────────
    console.clear()
    console.rule("[bold green]Review complete[/bold green]")

    n_inc = sum(1 for r in reviews.values() if r["human_decision"] == "include")
    n_exc = sum(1 for r in reviews.values() if r["human_decision"] == "exclude")
    console.print(f"\n[bold]Total reviewed:[/bold] {len(reviews)}")
    console.print(f"  [green]Included:[/green] {n_inc}")
    console.print(f"  [red]Excluded:[/red] {n_exc}")
    console.print(f"\nSaved → [cyan]{OUTPUT_PATH}[/cyan]")


if __name__ == "__main__":
    main()
