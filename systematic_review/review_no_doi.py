#!/usr/bin/env python3
"""
Interactive CLI to review the ~80 records that were auto-excluded for lacking a DOI.

For each record the user can:
  [d]  Supply the correct DOI (looked up manually, e.g. on Google Scholar / CrossRef)
  [p]  Supply a PMID  (DOI + abstract will be fetched from PubMed automatically)
  [e]  Exclude the record with an exclusion reason
  [s]  Skip  (defer to the next session)
  [a]  Toggle full abstract view
  [q]  Quit & save progress

Records that receive a DOI are called **recovered**.
When the review is complete (or at [q] quit), recovered records are:
  1. Written into  results/abstracts_by_year/<year>.json  (so the agent can screen them
     without regenerating the full corpus)
  2. Updated in    results/abstracts.json  (screening_status → "included" or "excl_no_abstr")
  3. Reflected in  results/screening_counts.json  (excluded_no_doi count decremented)

The script then prints the list of recovered records so you can instruct the agent
to add them to  results/prescreen_auto.json  following  prompt_screening.md .

Progress is saved to  results/no_doi_review.json  after every decision (resume support).

Usage:
    python review_no_doi.py

Requires: pip install rich requests
"""
from __future__ import annotations

import json
import re
import sys
import time
import xml.etree.ElementTree as ET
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
    print("ERROR: 'rich' not installed. Run: pip install rich")
    sys.exit(1)

try:
    import requests
except ImportError:
    print("ERROR: 'requests' not installed. Run: pip install requests")
    sys.exit(1)

RESULTS_DIR       = Path(__file__).parent / "results"
ABSTRACTS_PATH    = RESULTS_DIR / "abstracts.json"
ABSTRACTS_YEAR_DIR = RESULTS_DIR / "abstracts_by_year"
COUNTS_PATH       = RESULTS_DIR / "screening_counts.json"
PROGRESS_PATH     = RESULTS_DIR / "no_doi_review.json"

PUBMED_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH  = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
DELAY          = 0.12

_secret = Path(__file__).parent / "secret.txt"
EMAIL: str = ""
if _secret.exists():
    for _line in _secret.read_text().splitlines():
        if _line.startswith("EMAIL="):
            EMAIL = _line.split("=", 1)[1].strip()
            break

ABSTRACT_PREVIEW_LEN = 600

EXCLUSION_REASONS = [
    ("not_metagenomic",      "Not based on metagenomic / shotgun sequencing data"),
    ("no_strain_level",      "No strain-level or intraspecies resolution"),
    ("no_method",            "No method / tool development"),
    ("application_only",     "Application study only, no novel method"),
    ("review_or_commentary", "Review, opinion, or perspective article"),
    ("non_microbial",        "Non-microbial subject"),
    ("irretrievable",        "Cannot find DOI / PMID after manual search"),
    ("other",                "Other reason"),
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
    """Extract short OpenAlex ID (w<digits>) from full URL or bare string."""
    m = re.search(r'(w\d+)$', (value or "").strip().lower())
    return m.group(1) if m else None


def _record_key(rec: dict) -> str:
    """Stable identifier used as the progress dictionary key."""
    oa = _extract_openalex_id(rec.get("openalex_id") or "")
    if oa:
        return oa
    if rec.get("pmid"):
        return f"pmid:{rec['pmid']}"
    # Fallback: hash of title
    return f"title:{rec.get('title','')[:80]}"


# ── PubMed API ────────────────────────────────────────────────────────────────

def _pubmed_fetch_by_pmid(pmid: str) -> dict:
    """Return {'doi': ..., 'abstract': ..., 'year': ...} or {} on failure."""
    try:
        r = requests.get(PUBMED_EFETCH, params={
            "db": "pubmed", "id": pmid,
            "retmode": "xml", "rettype": "abstract", "email": EMAIL,
        }, timeout=15)
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as exc:
        console.print(f"[red]PubMed fetch failed: {exc}[/red]")
        return {}

    result: dict = {"doi": None, "abstract": "", "year": None, "title": ""}

    # Title
    ti = root.find(".//ArticleTitle")
    if ti is not None and ti.text:
        result["title"] = ti.text.strip()

    # Abstract
    parts = [el.text or "" for el in root.iter("AbstractText") if el.text]
    result["abstract"] = " ".join(parts)

    # Year
    for tag in ("Year", "MedlineDate"):
        el = root.find(f".//{tag}")
        if el is not None and el.text:
            m = re.search(r"(\d{4})", el.text)
            if m:
                result["year"] = int(m.group(1))
                break

    # DOI from ELocationID
    for el in root.iter("ELocationID"):
        if el.get("EIdType") == "doi" and el.text:
            result["doi"] = _norm_doi(el.text)
            break
    # Fallback: ArticleId
    if not result["doi"]:
        for el in root.iter("ArticleId"):
            if el.get("IdType") == "doi" and el.text:
                result["doi"] = _norm_doi(el.text)
                break

    return result


def _pubmed_search_doi(doi: str) -> str | None:
    """Search PubMed for a DOI; return PMID string or None."""
    try:
        r = requests.get(PUBMED_ESEARCH, params={
            "db": "pubmed", "term": f"{doi}[doi]",
            "retmode": "json", "retmax": "1", "email": EMAIL,
        }, timeout=10)
        r.raise_for_status()
        ids = r.json().get("esearchresult", {}).get("idlist", [])
        return ids[0] if ids else None
    except Exception:
        return None


def _pubmed_fetch_abstract_by_doi(doi: str) -> str | None:
    """Return abstract text for a DOI via PubMed API, or None."""
    pmid = _pubmed_search_doi(doi)
    if not pmid:
        return None
    time.sleep(DELAY)
    info = _pubmed_fetch_by_pmid(pmid)
    return info.get("abstract") or None


# ── Persistence ───────────────────────────────────────────────────────────────

def load_progress() -> dict:
    if PROGRESS_PATH.exists():
        return json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
    return {}


def save_progress(progress: dict) -> None:
    PROGRESS_PATH.write_text(
        json.dumps(progress, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# ── Display ───────────────────────────────────────────────────────────────────

def display_record(
    idx: int,
    total: int,
    rec: dict,
    show_full_abstract: bool,
) -> None:
    console.clear()
    console.print(Rule(
        f"[bold]No-DOI record {idx} / {total}[/bold]   "
        f"[dim]progress saved after each decision[/dim]",
        style="magenta",
    ))

    # ── Metadata ──────────────────────────────────────────────────────────────
    meta = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    meta.add_column("Field", style="bold cyan", no_wrap=True)
    meta.add_column("Value")

    meta.add_row("Title",     Text(rec.get("title", "(no title)"), style="bold white"))
    meta.add_row("Year",      str(rec.get("year") or "—"))
    meta.add_row("Source",    rec.get("source") or "—")
    if rec.get("openalex_id"):
        oa_id = rec["openalex_id"]
        meta.add_row("OpenAlex", f"{oa_id}  → [link]https://openalex.org/{_extract_openalex_id(oa_id) or ''}[/link]")
    if rec.get("pmid"):
        meta.add_row("PMID",  f"{rec['pmid']}  → https://pubmed.ncbi.nlm.nih.gov/{rec['pmid']}/")

    console.print(Panel(
        meta,
        title="[bold magenta]Paper metadata (no DOI in database)[/bold magenta]",
        border_style="magenta", padding=(0, 1),
    ))

    # ── Abstract ──────────────────────────────────────────────────────────────
    abstract = rec.get("abstract", "")
    if abstract:
        if show_full_abstract or len(abstract) <= ABSTRACT_PREVIEW_LEN:
            abstract_text = abstract
        else:
            abstract_text = abstract[:ABSTRACT_PREVIEW_LEN] + (
                f"\n[dim]... ({len(abstract) - ABSTRACT_PREVIEW_LEN} more chars "
                f"— press [a] to expand)[/dim]"
            )
    else:
        abstract_text = "[dim italic]No abstract available[/dim italic]"

    console.print(Panel(
        abstract_text,
        title="[bold magenta]Abstract[/bold magenta]",
        border_style="dim magenta", padding=(0, 1),
    ))

    # ── Instructions ──────────────────────────────────────────────────────────
    console.print(
        "\n[bold]Action:[/bold]  "
        "[cyan][d][/cyan] Enter DOI   "
        "[blue][p][/blue] Enter PMID (auto-fetches DOI)   "
        "[red][e][/red] Exclude   "
        "[dim][s][/dim] Skip   "
        "[cyan][a][/cyan] Toggle abstract   "
        "[dim][q][/dim] Quit & apply\n"
    )


# ── Action prompts ────────────────────────────────────────────────────────────

def prompt_action() -> tuple[str, str | None]:
    """Return (action, value).  action ∈ {doi, pmid, exclude, skip, quit, toggle}."""
    while True:
        choice = Prompt.ask("[bold]>[/bold]", default="").strip().lower()

        if choice in ("a",):
            return "toggle", None
        if choice in ("s", "skip"):
            return "skip", None
        if choice in ("q", "quit"):
            return "quit", None

        if choice in ("d", "doi"):
            raw = Prompt.ask("[cyan]DOI[/cyan] (e.g. 10.1093/bioinformatics/btab123)").strip()
            doi = _norm_doi(raw)
            if not doi:
                console.print("[red]Not a valid DOI (must start with 10.). Try again.[/red]")
                continue
            return "doi", doi

        if choice in ("p", "pmid"):
            raw = Prompt.ask("[blue]PMID[/blue] (digits only)").strip()
            if not raw.isdigit():
                console.print("[red]PMID must be digits only. Try again.[/red]")
                continue
            return "pmid", raw

        if choice in ("e", "exclude"):
            console.print("\n[bold red]Exclusion reason:[/bold red]")
            for i, (key, label) in enumerate(EXCLUSION_REASONS, 1):
                console.print(f"  [bold]{i}[/bold]  {label}")
            while True:
                num = Prompt.ask("\n[bold]Number[/bold]", default="").strip()
                if num.isdigit() and 1 <= int(num) <= len(EXCLUSION_REASONS):
                    return "exclude", EXCLUSION_REASONS[int(num) - 1][0]
                console.print(f"[red]Enter 1–{len(EXCLUSION_REASONS)}[/red]")

        console.print("[red]Press d / p / e / s / a / q[/red]")


# ── Corpus injection ──────────────────────────────────────────────────────────

def inject_recovered(progress: dict) -> list[dict]:
    """
    After the review session: update abstracts.json + abstracts_by_year/ for
    recovered records (those where status == 'recovered').
    Returns the list of recovered records for downstream reporting.
    """
    recovered = [v for v in progress.values() if v.get("status") == "recovered"]
    if not recovered:
        return []

    # Load corpus
    all_records = json.loads(ABSTRACTS_PATH.read_text(encoding="utf-8"))
    existing_dois = {_norm_doi(r.get("doi")) for r in all_records if r.get("doi")}

    injected = []
    for entry in recovered:
        doi = _norm_doi(entry.get("doi"))
        if not doi:
            continue
        if doi in existing_dois:
            console.print(f"[yellow]⚠  DOI {doi} already in corpus — skipping duplicate[/yellow]")
            continue

        # Build a proper record to add
        orig = entry["original"]
        new_rec = {
            "doi":              doi,
            "openalex_id":      orig.get("openalex_id"),
            "pmid":             entry.get("pmid") or orig.get("pmid"),
            "title":            entry.get("title") or orig.get("title", ""),
            "year":             entry.get("year") or orig.get("year"),
            "abstract":         entry.get("abstract") or orig.get("abstract", ""),
            "source":           orig.get("source", "missing"),
            "screening_status": "included" if (entry.get("abstract") or orig.get("abstract", "")) else "excl_no_abstr",
        }

        # Update the original record in the corpus (change its status + add doi)
        updated = False
        for rec in all_records:
            if _record_key(rec) == entry["key"]:
                rec["doi"]              = doi
                rec["pmid"]             = new_rec["pmid"]
                rec["abstract"]         = new_rec["abstract"]
                rec["screening_status"] = new_rec["screening_status"]
                updated = True
                break
        if not updated:
            all_records.append(new_rec)

        existing_dois.add(doi)
        injected.append(new_rec)

    if not injected:
        return []

    # Save updated abstracts.json
    ABSTRACTS_PATH.write_text(
        json.dumps(all_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Inject into abstracts_by_year/
    ABSTRACTS_YEAR_DIR.mkdir(exist_ok=True)
    for rec in injected:
        if rec["screening_status"] != "included":
            continue
        year_key = str(rec["year"]) if rec["year"] else "unknown"
        year_file = ABSTRACTS_YEAR_DIR / f"{year_key}.json"
        if year_file.exists():
            year_recs = json.loads(year_file.read_text(encoding="utf-8"))
        else:
            year_recs = []
        # Avoid duplicates in year file
        existing_year_dois = {_norm_doi(r.get("doi")) for r in year_recs}
        if _norm_doi(rec["doi"]) not in existing_year_dois:
            year_recs.append(rec)
            year_file.write_text(
                json.dumps(year_recs, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    # Update screening_counts.json
    if COUNTS_PATH.exists():
        counts = json.loads(COUNTS_PATH.read_text(encoding="utf-8"))
        n_recovered_included = sum(1 for r in injected if r["screening_status"] == "included")
        n_recovered_no_abstr = sum(1 for r in injected if r["screening_status"] == "excl_no_abstr")
        counts["excluded_no_doi"]      = max(0, counts.get("excluded_no_doi", 0) - len(injected))
        counts["excluded_no_abstract"] = counts.get("excluded_no_abstract", 0) + n_recovered_no_abstr
        counts["screened"]             = counts.get("screened", 0) + n_recovered_included
        COUNTS_PATH.write_text(json.dumps(counts, indent=2), encoding="utf-8")

    return injected


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    console.rule("[bold magenta]No-DOI Record Review[/bold magenta]")
    console.print(
        "\nThis tool lets you manually look up DOIs/PMIDs for records that were\n"
        "auto-excluded because they had no DOI in the database.\n"
        "Recovered records will be injected into abstracts_by_year/ for agent screening.\n"
    )

    # Load no-DOI records from corpus
    all_records = json.loads(ABSTRACTS_PATH.read_text(encoding="utf-8"))
    no_doi_recs = [r for r in all_records if r.get("screening_status") == "excl_no_doi"]
    console.print(f"Records with no DOI in corpus: [bold]{len(no_doi_recs)}[/bold]")

    # Load existing progress
    progress = load_progress()
    reviewed_keys = set(progress.keys())

    # Build pending list (skip already decided, but keep "skip"ped ones)
    pending = []
    for rec in no_doi_recs:
        key = _record_key(rec)
        existing = progress.get(key, {})
        if existing.get("status") in ("recovered", "excluded"):
            continue  # already decided
        pending.append(rec)

    done    = len(no_doi_recs) - len(pending)
    console.print(f"Already decided: [bold]{done}[/bold]   Pending: [bold]{len(pending)}[/bold]\n")

    if not pending:
        console.print("[bold green]All no-DOI records have been reviewed.[/bold green]")
        _finish(progress)
        return

    # Check for existing dois in corpus (for dedup warning)
    corpus_dois = {_norm_doi(r.get("doi")) for r in all_records if r.get("doi")}

    input("Press Enter to start …")

    total = len(pending)
    show_full_abstract = False

    for idx, rec in enumerate(pending, 1):
        key = _record_key(rec)
        show_full_abstract = False

        while True:
            display_record(idx, total, rec, show_full_abstract)
            action, value = prompt_action()

            if action == "toggle":
                show_full_abstract = not show_full_abstract
                continue

            if action == "skip":
                console.print("[dim]Skipped — will appear next session.[/dim]")
                break

            if action == "quit":
                save_progress(progress)
                console.print(f"\n[green]Progress saved → {PROGRESS_PATH}[/green]")
                _finish(progress)
                sys.exit(0)

            if action == "exclude":
                progress[key] = {
                    "key":              key,
                    "status":           "excluded",
                    "exclusion_reason": value,
                    "original":         rec,
                    "reviewed_at":      datetime.now(timezone.utc).isoformat(),
                }
                save_progress(progress)
                console.print(f"[red]EXCLUDED[/red] ({value}) — saved")
                break

            if action == "doi":
                doi = value  # already normalised
                if doi in corpus_dois:
                    console.print(
                        f"[yellow]⚠  DOI {doi} already exists in corpus "
                        f"— this record is a duplicate. Exclude it as 'other'?[/yellow]"
                    )
                    confirm = Prompt.ask("Exclude as duplicate? [y/n]", default="y").strip().lower()
                    if confirm == "y":
                        progress[key] = {
                            "key":              key,
                            "status":           "excluded",
                            "exclusion_reason": "other",
                            "note":             f"duplicate of {doi}",
                            "original":         rec,
                            "reviewed_at":      datetime.now(timezone.utc).isoformat(),
                        }
                        save_progress(progress)
                        console.print("[red]EXCLUDED[/red] (duplicate) — saved")
                        break
                    continue

                # Try to fetch abstract from PubMed
                abstract = rec.get("abstract", "")
                pmid = rec.get("pmid")
                year = rec.get("year")
                title = rec.get("title", "")

                if not abstract:
                    console.print(f"[dim]Looking up abstract via PubMed for DOI {doi} …[/dim]")
                    pmid_found = _pubmed_search_doi(doi)
                    if pmid_found:
                        time.sleep(DELAY)
                        info = _pubmed_fetch_by_pmid(pmid_found)
                        abstract = info.get("abstract", "")
                        pmid = pmid or pmid_found
                        year = year or info.get("year")
                        title = title or info.get("title", "")
                        if abstract:
                            console.print(f"[green]Abstract found via PubMed PMID {pmid_found}[/green]")
                        else:
                            console.print("[yellow]PubMed found the record but no abstract.[/yellow]")
                    else:
                        console.print("[yellow]DOI not found in PubMed — no abstract fetched.[/yellow]")

                corpus_dois.add(doi)
                progress[key] = {
                    "key":         key,
                    "status":      "recovered",
                    "doi":         doi,
                    "pmid":        pmid,
                    "abstract":    abstract,
                    "year":        year,
                    "title":       title,
                    "original":    rec,
                    "reviewed_at": datetime.now(timezone.utc).isoformat(),
                }
                save_progress(progress)
                label = "[green]RECOVERED[/green]" if abstract else "[yellow]RECOVERED (no abstract)[/yellow]"
                console.print(f"{label} — DOI: {doi}")
                break

            if action == "pmid":
                pmid_input = value
                console.print(f"[dim]Fetching record from PubMed PMID {pmid_input} …[/dim]")
                time.sleep(DELAY)
                info = _pubmed_fetch_by_pmid(pmid_input)
                if not info:
                    console.print("[red]PubMed fetch failed. Check the PMID and try again.[/red]")
                    continue

                doi = info.get("doi")
                abstract = info.get("abstract", "") or rec.get("abstract", "")
                year = info.get("year") or rec.get("year")
                title = info.get("title") or rec.get("title", "")

                console.print(f"  DOI found: [bold]{doi or '—'}[/bold]")
                console.print(f"  Title:     {title[:70]}")
                console.print(f"  Abstract:  {'yes' if abstract else 'no'}")

                if not doi:
                    console.print(
                        "[yellow]PubMed did not return a DOI for this PMID.\n"
                        "You can still accept the record with just the PMID, or try entering a DOI.[/yellow]"
                    )
                    accept = Prompt.ask("Accept without DOI? [y/n]", default="n").strip().lower()
                    if accept != "y":
                        continue
                    # Accept with PMID only — store under a fake doi-style key so validator
                    # and prescreen can skip it; we'll store pmid in the record.
                    # Actually: no DOI means we can't inject into prescreen. Note this.
                    progress[key] = {
                        "key":         key,
                        "status":      "recovered_pmid_only",
                        "doi":         None,
                        "pmid":        pmid_input,
                        "abstract":    abstract,
                        "year":        year,
                        "title":       title,
                        "original":    rec,
                        "reviewed_at": datetime.now(timezone.utc).isoformat(),
                    }
                    save_progress(progress)
                    console.print("[yellow]Saved as PMID-only (no DOI — will NOT be injected into prescreen)[/yellow]")
                    break
                else:
                    if doi in corpus_dois:
                        console.print(f"[yellow]⚠  DOI {doi} already in corpus — duplicate.[/yellow]")
                        confirm = Prompt.ask("Exclude as duplicate? [y/n]", default="y").strip().lower()
                        if confirm == "y":
                            progress[key] = {
                                "key":              key,
                                "status":           "excluded",
                                "exclusion_reason": "other",
                                "note":             f"duplicate of {doi}",
                                "original":         rec,
                                "reviewed_at":      datetime.now(timezone.utc).isoformat(),
                            }
                            save_progress(progress)
                            console.print("[red]EXCLUDED[/red] (duplicate)")
                            break
                        continue

                    corpus_dois.add(doi)
                    progress[key] = {
                        "key":         key,
                        "status":      "recovered",
                        "doi":         doi,
                        "pmid":        pmid_input,
                        "abstract":    abstract,
                        "year":        year,
                        "title":       title,
                        "original":    rec,
                        "reviewed_at": datetime.now(timezone.utc).isoformat(),
                    }
                    save_progress(progress)
                    label = "[green]RECOVERED[/green]" if abstract else "[yellow]RECOVERED (no abstract)[/yellow]"
                    console.print(f"{label} — DOI: {doi}  PMID: {pmid_input}")
                    break

    save_progress(progress)
    _finish(progress)


def _finish(progress: dict) -> None:
    """Inject recovered records into corpus, update counts, print report."""
    console.rule("[bold green]Applying results[/bold green]")

    # Stats
    n_recovered        = sum(1 for v in progress.values() if v.get("status") == "recovered")
    n_recovered_pmid   = sum(1 for v in progress.values() if v.get("status") == "recovered_pmid_only")
    n_excluded         = sum(1 for v in progress.values() if v.get("status") == "excluded")
    n_skipped          = sum(1 for v in progress.values() if v.get("status") not in
                             ("recovered", "recovered_pmid_only", "excluded"))
    console.print(f"\n[bold]Review summary:[/bold]")
    console.print(f"  [green]Recovered (with DOI):[/green]  {n_recovered}")
    console.print(f"  [yellow]Recovered (PMID only):[/yellow] {n_recovered_pmid}")
    console.print(f"  [red]Excluded:[/red]              {n_excluded}")
    console.print(f"  [dim]Skipped (pending):[/dim]    {n_skipped}")

    injected = inject_recovered(progress)

    if injected:
        console.print(
            f"\n[bold green]{len(injected)} record(s) injected into corpus.[/bold green]"
        )
        console.print(f"  Updated: [cyan]{ABSTRACTS_PATH.name}[/cyan]")
        console.print(f"  Updated: [cyan]abstracts_by_year/<year>.json[/cyan]")
        console.print(f"  Updated: [cyan]{COUNTS_PATH.name}[/cyan]")

        console.rule("[bold yellow]Recovered records — send to agent for screening[/bold yellow]")
        console.print(
            "\nRun the following prompt to have the agent add these to prescreen_auto.json:\n"
        )
        console.print(
            "[bold]\"Please screen the following records following prompt_screening.md "
            "and append the results to results/prescreen_auto.json. "
            "For each record, read its full abstract from results/abstracts_by_year/<year>.json.[/bold]\"\n"
        )
        console.print("[bold]Records to screen:[/bold]")
        for rec in injected:
            if rec["screening_status"] == "included":
                console.print(
                    f"  [green]•[/green] {rec.get('doi')}   "
                    f"({rec.get('year') or '?'})   "
                    f"{rec.get('title','')[:65]}"
                )
            else:
                console.print(
                    f"  [yellow]•[/yellow] {rec.get('doi')}   "
                    f"({rec.get('year') or '?'})   "
                    f"[dim]no abstract[/dim]   "
                    f"{rec.get('title','')[:55]}"
                )
    else:
        console.print("\n[dim]No new records injected into corpus.[/dim]")

    console.print(f"\nProgress file: [cyan]{PROGRESS_PATH}[/cyan]")


if __name__ == "__main__":
    main()
