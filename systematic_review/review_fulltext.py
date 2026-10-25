#!/usr/bin/env python3
"""
Interactive CLI for full-text eligibility assessment and data extraction.

For each of the 114 records that passed title/abstract screening, the reviewer:
  1. Reads the full text of the paper (open DOI URL provided)
  2. Decides include / exclude
  3. If excluded: chooses a reason + optional free-text notes
  4. If included: fills the tool characteristics (method category, approach, etc.)

Decisions are saved to results/fulltext_screening.json after every record.
The session is fully resumable (already-assessed DOIs are skipped).

Usage:
    python review_fulltext.py

Requires: pip install rich
"""
from __future__ import annotations

import json
import re
import sys
import webbrowser
from datetime import date
from pathlib import Path

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Confirm, Prompt
    from rich.rule import Rule
    from rich.table import Table
    from rich.text import Text
    from rich import box
except ImportError:
    print("ERROR: 'rich' is not installed.  Run: pip install rich")
    sys.exit(1)

RESULTS_DIR   = Path(__file__).parent / "results"
INPUT_PATH    = RESULTS_DIR / "human_screening.json"
OUTPUT_PATH   = RESULTS_DIR / "fulltext_screening.json"

ABSTRACT_PREVIEW_LEN = 600

# ── Controlled vocabularies ──────────────────────────────────────────────────

EXCLUSION_REASONS = [
    ("not_metagenomic",    "Not based on metagenomic / shotgun sequencing data"),
    ("no_strain_level",    "No strain-level resolution confirmed at full-text"),
    ("no_method",          "No computational method contribution at full-text"),
    ("application_only",   "Pure application study without method contribution"),
    ("review_or_commentary","Review, opinion, or perspective article"),
    ("non_microbial",      "Non-microbial system (viral, plant, etc.)"),
    ("tool_unavailable",   "Tool described but not released or accessible"),
    ("preprint",           "Preprint without a peer-reviewed version by the search cut-off"),
    ("duplicate",          "Preprint or abstract of an included peer-reviewed study"),
    ("other",              "Other reason (explain in notes)"),
]

METHOD_CATEGORIES = [
    ("snv_profiling",           "SNV profiling / whole-genome genotyping"),
    ("strain_tracking",         "Strain tracking / transmission inference"),
    ("abundance_estimation",    "Strain abundance estimation / deconvolution"),
    ("haplotype_reconstruction","Haplotype reconstruction"),
    ("population_genetics",     "Population genetics / microdiversity"),
    ("pangenome_based",         "Pangenome-based profiling"),
    ("de_novo_short",           "De-novo assembly (short reads)"),
    ("de_novo_long",            "De-novo assembly (long reads)"),
    ("hybrid_assembly",         "Hybrid assembly (short + long reads)"),
    ("downstream_analysis",     "Downstream analysis / post-assembly"),
    ("other",                   "Other"),
]

APPROACHES = [
    ("reference_based", "Reference-based"),
    ("de_novo",         "De-novo"),
    ("hybrid",          "Hybrid (reference + de-novo)"),
]

INPUT_TYPES = [
    "short_reads",
    "long_reads",
    "linked_reads",
]

PRIMARY_OUTPUTS = [
    "snvs",
    "haplotypes",
    "strain_proportions",
    "strain_tracking",
    "population_diversity",
    "assembled_genomes",
    "gene_content",
    "other",
]

MULTI_SAMPLE_OPTIONS = [
    ("no",         "No  — single-sample only"),
    ("beneficial", "Beneficial — works single-sample but improves with more"),
    ("required",   "Required  — algorithm needs multiple samples"),
]

LANGUAGES = [
    "Python", "R", "C++", "Rust", "Java", "Perl", "other",
]

console = Console()


# ── Helpers ──────────────────────────────────────────────────────────────────

def _norm_doi(doi) -> str | None:
    if not isinstance(doi, str):
        return None
    doi = doi.strip().lower()
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
    return doi if doi.startswith('10.') else None


def load_input() -> list[dict]:
    """Load human_screening.json and return records where human_decision == 'include'."""
    if not INPUT_PATH.exists():
        console.print(f"[bold red]ERROR:[/bold red] {INPUT_PATH} not found.")
        sys.exit(1)
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    included = [r for r in data if r.get("human_decision") == "include"]
    return included


def load_existing() -> dict[str, dict]:
    """Return normalised-DOI → assessment record for already-assessed entries."""
    if OUTPUT_PATH.exists():
        data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
        return {_norm_doi(r.get("doi")) or r.get("doi", ""): r for r in data}
    return {}


def save_results(results: dict) -> None:
    OUTPUT_PATH.write_text(
        json.dumps(list(results.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ── Menu helpers ─────────────────────────────────────────────────────────────

def _pick_one(prompt_text: str, options: list[tuple[str, str]]) -> str:
    """Present a numbered list and return the key of the chosen item."""
    for i, (key, label) in enumerate(options, 1):
        console.print(f"  [bold]{i:2d}[/bold]  {label}  [dim]({key})[/dim]")
    while True:
        raw = Prompt.ask(f"\n[bold]{prompt_text}[/bold]", default="").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        console.print(f"[red]Enter a number between 1 and {len(options)}[/red]")


def _pick_many(prompt_text: str, options: list[str]) -> list[str]:
    """Present a numbered list; user enters comma-separated numbers."""
    for i, opt in enumerate(options, 1):
        console.print(f"  [bold]{i:2d}[/bold]  {opt}")
    while True:
        raw = Prompt.ask(f"\n[bold]{prompt_text} (comma-separated numbers)[/bold]",
                         default="").strip()
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        indices = []
        valid = True
        for p in parts:
            if p.isdigit() and 1 <= int(p) <= len(options):
                indices.append(int(p) - 1)
            else:
                valid = False
                break
        if valid and indices:
            return [options[i] for i in indices]
        console.print(f"[red]Enter comma-separated numbers between 1 and {len(options)}[/red]")


# ── Display ──────────────────────────────────────────────────────────────────

def _signal_icon(val: bool) -> str:
    return "[green]✓[/green]" if val else "[red]✗[/red]"


def display_record(
    idx: int,
    total: int,
    rec: dict,
    show_full_abstract: bool,
) -> None:
    console.clear()

    console.print(Rule(
        f"[bold]Full-text assessment  {idx} / {total}[/bold]   "
        f"[dim]{OUTPUT_PATH.name}: {idx - 1} saved[/dim]",
        style="blue",
    ))

    # ── Metadata ──────────────────────────────────────────────────────────────
    meta = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    meta.add_column("Field", style="bold cyan", no_wrap=True)
    meta.add_column("Value")

    meta.add_row("Title",  Text(rec.get("title", "(no title)"), style="bold white"))
    meta.add_row("Year",   str(rec.get("year") or "—"))
    doi = rec.get("doi", "—")
    doi_url = f"https://doi.org/{doi}" if doi and doi != "—" else "—"
    meta.add_row("DOI",    f"{doi}  [dim]{doi_url}[/dim]")
    if rec.get("openalex_id"):
        meta.add_row("OpenAlex", rec["openalex_id"])
    if rec.get("pmid"):
        meta.add_row("PMID", str(rec["pmid"]))

    console.print(Panel(meta, title="[bold blue]Paper metadata[/bold blue]",
                        border_style="blue", padding=(0, 1)))

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = rec.get("abstract", "")
    if abstract:
        if show_full_abstract or len(abstract) <= ABSTRACT_PREVIEW_LEN:
            abstract_text = abstract
        else:
            abstract_text = abstract[:ABSTRACT_PREVIEW_LEN] + (
                f"\n[dim]… ({len(abstract) - ABSTRACT_PREVIEW_LEN} more chars"
                " — press [bold cyan]a[/bold cyan] to expand)[/dim]"
            )
    else:
        abstract_text = "[dim italic]No abstract available[/dim italic]"

    console.print(Panel(abstract_text, title="[bold blue]Abstract[/bold blue]",
                        border_style="dim blue", padding=(0, 1)))

    # ── Prescreen context ─────────────────────────────────────────────────────
    signals   = rec.get("agent_signals", {})
    sig_line = (
        f"Metagenomics: {_signal_icon(signals.get('metagenomic', False))}   "
        f"Strain-level: {_signal_icon(signals.get('strain_level', False))}   "
        f"Method: {_signal_icon(signals.get('method', False))}"
    )
    agent_reason = rec.get("agent_reason", "—")
    conf = rec.get("agent_confidence")
    conf_str = f"{float(conf):.2f}" if isinstance(conf, (int, float)) else "?"

    context = (
        f"Agent confidence: [bold]{conf_str}[/bold]   Signals: {sig_line}\n"
        f"Agent reason: [italic]{agent_reason}[/italic]"
    )
    console.print(Panel(context, title="[bold yellow]Prescreen context[/bold yellow]",
                        border_style="yellow", padding=(0, 1)))


def prompt_decision() -> tuple[str, str | None]:
    """Return (action, exclusion_reason). action ∈ {include, exclude, not_retrieved, skip, quit, open_doi, toggle_abstract}."""
    console.print(
        "\n[bold]Action:[/bold]  "
        "[green][i][/green] Include   "
        "[red][e][/red] Exclude   "
        "[magenta][r][/magenta] Full text not retrievable   "
        "[cyan][o][/cyan] Open DOI in browser   "
        "[dim][a][/dim] Toggle abstract   "
        "[dim][s][/dim] Skip   "
        "[dim][q][/dim] Quit & save\n"
    )
    while True:
        choice = Prompt.ask("[bold]>[/bold]", default="").strip().lower()

        if choice in ("i", "include"):
            return "include", None

        if choice in ("r", "not_retrieved"):
            return "not_retrieved", None

        if choice in ("o", "open"):
            return "open_doi", None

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

        console.print("[red]Please press i / e / r / o / a / s / q[/red]")


# ── Characteristics wizard ───────────────────────────────────────────────────

def collect_characteristics(rec: dict) -> dict:
    """Interactive wizard to fill the characteristics block for an included record."""
    console.clear()
    console.rule("[bold green]Tool characteristics[/bold green]")
    console.print(f"[dim]Paper:[/dim] [bold]{rec.get('title', '')}[/bold]\n")

    # tool_name
    console.print("[bold cyan]Tool name[/bold cyan]  (as used in the paper)")
    tool_name = Prompt.ask("[bold]>[/bold]", default="").strip()

    # year — pre-fill from metadata
    year_default = str(rec.get("year") or "")
    year_raw = Prompt.ask(
        "\n[bold cyan]Publication year[/bold cyan]",
        default=year_default,
    ).strip()
    year = int(year_raw) if year_raw.isdigit() else None

    # method_category
    console.print("\n[bold cyan]Method category[/bold cyan]")
    method_category = _pick_one("Number", METHOD_CATEGORIES)

    # approach
    console.print("\n[bold cyan]Overall approach[/bold cyan]")
    approach = _pick_one("Number", APPROACHES)

    # input_type
    console.print("\n[bold cyan]Input type(s)[/bold cyan]")
    input_type = _pick_many("Number(s)", INPUT_TYPES)

    # primary_output
    console.print("\n[bold cyan]Primary output(s)[/bold cyan]")
    primary_output = _pick_many("Number(s)", PRIMARY_OUTPUTS)

    # multi_sample
    console.print("\n[bold cyan]Multi-sample requirement[/bold cyan]")
    multi_sample = _pick_one("Number", MULTI_SAMPLE_OPTIONS)

    # language
    console.print("\n[bold cyan]Primary implementation language[/bold cyan]")
    for i, lang in enumerate(LANGUAGES, 1):
        console.print(f"  [bold]{i:2d}[/bold]  {lang}")
    while True:
        raw = Prompt.ask("\n[bold]Number[/bold]", default="").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(LANGUAGES):
            language = LANGUAGES[int(raw) - 1]
            break
        console.print(f"[red]Enter a number between 1 and {len(LANGUAGES)}[/red]")

    # availability
    console.print("\n[bold cyan]Availability[/bold cyan]  (URL or package name, or leave blank)")
    availability = Prompt.ask("[bold]>[/bold]", default="").strip() or None

    # license
    console.print("\n[bold cyan]License[/bold cyan]  (e.g. MIT, GPL-3.0, or leave blank)")
    license_raw = Prompt.ask("[bold]>[/bold]", default="").strip()
    license_val = license_raw if license_raw else None

    # real_data_benchmark
    real_data_benchmark = Confirm.ask(
        "\n[bold cyan]Benchmarked on real (non-simulated) metagenomic data?[/bold cyan]",
        default=False,
    )

    # benchmark_datasets
    benchmark_datasets: list[str] = []
    if real_data_benchmark:
        console.print(
            "\n[bold cyan]Benchmark datasets[/bold cyan]  "
            "(comma-separated names / accessions, e.g. HMP, CAMI2, PRJNA400072)"
        )
        raw = Prompt.ask("[bold]>[/bold]", default="").strip()
        benchmark_datasets = [s.strip() for s in raw.split(",") if s.strip()]

    # notes
    console.print("\n[bold cyan]Notes[/bold cyan]  (key innovation, caveats, links to draft — leave blank if none)")
    notes = Prompt.ask("[bold]>[/bold]", default="").strip()

    return {
        "tool_name":            tool_name,
        "year":                 year,
        "method_category":      method_category,
        "approach":             approach,
        "input_type":           input_type,
        "primary_output":       primary_output,
        "multi_sample":         multi_sample,
        "language":             language,
        "availability":         availability,
        "license":              license_val,
        "real_data_benchmark":  real_data_benchmark,
        "benchmark_datasets":   benchmark_datasets,
        "notes":                notes,
    }


# ── Summary stats ─────────────────────────────────────────────────────────────

def print_summary(results: dict) -> None:
    n_inc = sum(1 for r in results.values() if r["decision"] == "include")
    n_exc = sum(1 for r in results.values() if r["decision"] == "exclude")
    n_nrt = sum(1 for r in results.values() if r["decision"] == "not_retrieved")

    t = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    t.add_column("Label", style="bold")
    t.add_column("Count", justify="right")
    t.add_row("Assessed",  str(len(results)))
    t.add_row("[green]Included[/green]", str(n_inc))
    t.add_row("[red]Excluded[/red]", str(n_exc))
    t.add_row("[magenta]Full text not retrieved[/magenta]", str(n_nrt))

    console.print(Panel(t, title="[bold]Session summary[/bold]",
                        border_style="green", padding=(0, 1)))

    if n_exc:
        exc_reasons: dict[str, int] = {}
        for r in results.values():
            if r["decision"] == "exclude" and r.get("exclusion_reason"):
                exc_reasons[r["exclusion_reason"]] = exc_reasons.get(r["exclusion_reason"], 0) + 1
        console.print("[dim]Exclusion reasons:[/dim]")
        for reason, count in sorted(exc_reasons.items(), key=lambda x: -x[1]):
            console.print(f"  {reason}: {count}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    console.rule("[bold blue]Full-text Eligibility Assessment[/bold blue]")
    console.print(
        "\nFor each record: read the full paper, then decide [green]include[/green] / [red]exclude[/red].\n"
        "For included papers, fill in the tool characteristics.\n"
        "Progress is saved after every decision.  Run again to resume.\n"
    )

    # ── Load data ─────────────────────────────────────────────────────────────
    to_assess = load_input()
    existing  = load_existing()

    console.print(f"Records from title/abstract screening: [bold]{len(to_assess)}[/bold]")
    console.print(f"Already assessed: [bold]{len(existing)}[/bold]")

    pending = [
        r for r in to_assess
        if (_norm_doi(r.get("doi")) or r.get("doi", "")) not in existing
    ]

    if not pending:
        console.print("\n[bold green]All records have been assessed! ✓[/bold green]")
        print_summary(existing)
        console.print(f"\nResults: [cyan]{OUTPUT_PATH}[/cyan]")
        sys.exit(0)

    console.print(f"Pending:          [bold]{len(pending)}[/bold]\n")
    input("Press Enter to start …")

    # ── Assessment loop ───────────────────────────────────────────────────────
    results = dict(existing)
    total   = len(pending)
    show_full_abstract = False

    for idx, rec in enumerate(pending, 1):
        doi_raw = rec.get("doi", "")
        doi_key = _norm_doi(doi_raw) or doi_raw
        doi_url = f"https://doi.org/{doi_key}" if doi_key else None

        show_full_abstract = False

        while True:
            display_record(idx + len(existing), total + len(existing), rec, show_full_abstract)
            action, excl_reason = prompt_decision()

            if action == "toggle_abstract":
                show_full_abstract = not show_full_abstract
                continue

            if action == "open_doi":
                if doi_url:
                    webbrowser.open(doi_url)
                    console.print(f"[dim]Opened {doi_url} in browser[/dim]")
                else:
                    console.print("[red]No DOI available[/red]")
                continue

            if action == "quit":
                save_results(results)
                console.print(f"\n[green]Saved {len(results)} assessments → {OUTPUT_PATH}[/green]")
                console.print("[dim]Run again to continue where you left off.[/dim]")
                sys.exit(0)

            if action == "skip":
                console.print("[dim]Skipped — will appear again next session.[/dim]")
                break  # don't save

            if action == "not_retrieved":
                console.print(
                    "\n[dim]Optional:[/dim] note why the full text couldn't be obtained "
                    "(paywall, retracted, broken link … — press Enter to skip)"
                )
                raw = Prompt.ask("[bold]Notes[/bold]", default="").strip()
                results[doi_key] = {
                    "doi":              rec.get("doi") or doi_raw,
                    "decision":         "not_retrieved",
                    "exclusion_reason": None,
                    "exclusion_notes":  raw if raw else None,
                    "screened_by":      "human",
                    "screening_date":   date.today().isoformat(),
                    "characteristics":  None,
                }
                save_results(results)
                console.print(f"\n[magenta]NOT RETRIEVED[/magenta] — saved ({len(results)} total)")
                break


            if action == "exclude":
                excl_notes = None
                if excl_reason == "other":
                    excl_notes = Prompt.ask(
                        "[bold]Exclusion notes[/bold] (free text)", default=""
                    ).strip() or None
                else:
                    console.print(
                        "\n[dim]Optional:[/dim] free-text clarification "
                        "(press Enter to skip)"
                    )
                    raw = Prompt.ask("[bold]Notes[/bold]", default="").strip()
                    excl_notes = raw if raw else None

                results[doi_key] = {
                    "doi":              rec.get("doi") or doi_raw,
                    "decision":         "exclude",
                    "exclusion_reason": excl_reason,
                    "exclusion_notes":  excl_notes,
                    "screened_by":      "human",
                    "screening_date":   date.today().isoformat(),
                    "characteristics":  None,
                }
                save_results(results)
                console.print(f"\n[red]EXCLUDED[/red] ({excl_reason}) — saved ({len(results)} total)")
                break

            # ── Include ───────────────────────────────────────────────────────
            if action == "include":
                characteristics = collect_characteristics(rec)
                results[doi_key] = {
                    "doi":              rec.get("doi") or doi_raw,
                    "decision":         "include",
                    "exclusion_reason": None,
                    "exclusion_notes":  None,
                    "screened_by":      "human",
                    "screening_date":   date.today().isoformat(),
                    "characteristics":  characteristics,
                }
                save_results(results)
                tool = characteristics.get("tool_name") or "?"
                console.print(f"\n[green]INCLUDED[/green] ({tool}) — saved ({len(results)} total)")
                break

    # ── Done ──────────────────────────────────────────────────────────────────
    console.clear()
    console.rule("[bold green]Full-text assessment complete[/bold green]")
    print_summary(results)
    console.print(f"\nSaved → [cyan]{OUTPUT_PATH}[/cyan]")


if __name__ == "__main__":
    main()
