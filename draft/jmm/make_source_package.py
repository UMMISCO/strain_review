#!/usr/bin/env python3
"""Build the self-contained LaTeX source package that JMM's Editorial Manager
compiles (a PDF is not accepted as the source file).

Run after `make` (needs draft_jmm.bbl and supplementary_jmm.aux). Writes to
../../submission/jmm/source/:
  - manuscript.tex   one flat file: sections inlined, bibliography (.bbl) inlined,
                     references to supplementary labels replaced by their numbers
                     (xr cannot work in Editorial Manager), figures renamed
  - Figure_N.pdf     each figure as a separate file, numbered in order of appearance
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "submission" / "jmm" / "source"


def labels(aux: Path) -> dict:
    """label -> printed number, from \\newlabel{lab}{{num}{page}...}."""
    out = {}
    for m in re.finditer(r"\\newlabel\{([^}]*)\}\{\{([^}]*)\}", aux.read_text()):
        out[m.group(1)] = m.group(2)
    return out


def main() -> int:
    for f in ("draft_jmm.bbl", "draft_jmm.aux", "supplementary_jmm.aux"):
        if not (HERE / f).exists():
            sys.exit(f"missing {f}: run `make` first")

    flat = subprocess.run(
        ["latexpand", "--empty-comments", "--expand-bbl", "draft_jmm.bbl", "draft_jmm.tex"],
        cwd=HERE, check=True, capture_output=True, text=True,
    ).stdout

    # supplementary cross-references -> literal numbers
    main_labels = labels(HERE / "draft_jmm.aux")
    supp_labels = labels(HERE / "supplementary_jmm.aux")
    external = {k: v for k, v in supp_labels.items() if k not in main_labels}

    def resolve(m):
        lab = m.group(1)
        if lab in external:
            return external[lab]
        if lab not in main_labels:
            sys.exit(f"unresolved \\ref{{{lab}}}")
        return m.group(0)

    flat = re.sub(r"\\ref\{([^}]*)\}", resolve, flat)
    flat = re.sub(r"\\usepackage\{xr\}\s*\n", "", flat)
    flat = re.sub(r"\\externaldocument\{[^}]*\}\s*\n", "", flat)
    flat = re.sub(r"\\graphicspath\{\{[^}]*\}\}\s*\n", "", flat)

    # figures -> Figure_N.<ext>, in order of appearance
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    n = 0

    def fig(m):
        nonlocal n
        n += 1
        src = (HERE.parent / m.group(2)).resolve()
        if not src.exists():
            sys.exit(f"figure not found: {src}")
        dst = f"Figure_{n}{src.suffix}"
        shutil.copy(src, OUT / dst)
        return f"{m.group(1)}{{{dst}}}"

    flat = re.sub(r"(\\includegraphics(?:\[[^\]]*\])?)\{([^}]*)\}", fig, flat)

    (OUT / "manuscript.tex").write_text(flat)
    print(f"{OUT}: manuscript.tex, {n} figures, "
          f"{len(external)} supplementary labels resolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
