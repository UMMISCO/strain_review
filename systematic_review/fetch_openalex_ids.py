"""Usage:
  python fetch_openalex_ids.py --doi <doi>   → print OpenAlex WID
  python fetch_openalex_ids.py --wid <wid>   → print DOI
"""
from __future__ import annotations

import json, sys, urllib.request
from pathlib import Path
from urllib.parse import quote

SECRET = Path(__file__).parent / "secret.txt"
api_key = ""
if SECRET.exists():
    for line in SECRET.read_text().splitlines():
        if line.startswith("OPENALEX_API="):
            api_key = line.split("=", 1)[1].strip()


def get(url):
    if api_key:
        url += f"&api_key={api_key}"
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.loads(r.read()).get("results", [])


def doi_to_wid(doi: str) -> str | None:
    """Return the OpenAlex W-ID for a DOI, or None if not found."""
    results = get(
        f"https://api.openalex.org/works?filter=doi:{quote(doi, safe=':/')}&select=id"
    )
    return results[0]["id"].split("/")[-1] if results else None


if __name__ == "__main__":
    if "--doi" in sys.argv:
        doi = sys.argv[sys.argv.index("--doi") + 1]
        wid = doi_to_wid(doi)
        if wid:
            print(wid)
        else:
            print("NOT FOUND", file=sys.stderr); sys.exit(1)

    elif "--wid" in sys.argv:
        wid = sys.argv[sys.argv.index("--wid") + 1]
        results = get(f"https://api.openalex.org/works?filter=openalex_id:{wid}&select=doi")
        if results and results[0].get("doi"):
            print(results[0]["doi"].removeprefix("https://doi.org/"))
        else:
            print("NOT FOUND", file=sys.stderr); sys.exit(1)

    else:
        print(__doc__, file=sys.stderr); sys.exit(1)
