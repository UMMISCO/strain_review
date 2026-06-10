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


# Inline HTML tags occasionally embedded in record titles (e.g., from JATS/CrossRef
# metadata), mapped to their LaTeX equivalents.
HTML_TAG_MAP = {
    "i":      "textit",
    "em":     "textit",
    "b":      "textbf",
    "strong": "textbf",
    "sub":    "textsubscript",
    "sup":    "textsuperscript",
}


def _convert_html_tags(s: str) -> str:
    for tag, cmd in HTML_TAG_MAP.items():
        s = re.sub(rf"<{tag}>", rf"\\{cmd}{{", s, flags=re.IGNORECASE)
        s = re.sub(rf"</{tag}>", "}", s, flags=re.IGNORECASE)
    return s


# Common non-ASCII characters that appear in record titles, mapped to safe
# LaTeX-compatible equivalents.
UNICODE_MAP = {
    " ": " ",   # four-per-em space
    " ": " ",   # en space
    " ": " ",   # em space
    " ": "~",   # non-breaking space
    "‘": "`",   # left single quote
    "’": "'",   # right single quote
    "“": "``",  # left double quote
    "”": "''",  # right double quote
    "–": "--",  # en dash
    "—": "---", # em dash
    "−": "-",   # minus sign
}


def tex_escape(s: str) -> str:
    s = _convert_html_tags(s)
    for ch, rep in UNICODE_MAP.items():
        s = s.replace(ch, rep)
    for ch, rep in [("&", r"\&"), ("_", r"\_"), ("#", r"\#"), ("%", r"\%")]:
        s = s.replace(ch, rep)
    return s
