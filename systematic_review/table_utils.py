"""Shared helpers for table generation scripts."""
import re

EXTRA_CITES: dict[str, str] = {
    "BIB": "sankar_bayesian_2016",
}


def build_doi_map(bib_text: str) -> dict[str, str]:
    doi_map: dict[str, str] = {}
    entries = re.findall(r"@\w+\{([^,]+),(.*?)(?=\n@|\Z)", bib_text, re.DOTALL)
    for key, body in entries:
        m = re.search(r"doi\s*=\s*\{([^}]+)\}", body, re.IGNORECASE)
        if m:
            doi_map[m.group(1).strip().lower()] = key.strip()
    return doi_map


def tex_escape(s: str) -> str:
    for ch, rep in [("&", r"\&"), ("_", r"\_"), ("#", r"\#"), ("%", r"\%")]:
        s = s.replace(ch, rep)
    return s
