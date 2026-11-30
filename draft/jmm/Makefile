MAIN       = draft_jmm
SUPPL      = supplementary_jmm
BIBLIO     = ../../biblio
LATEX      = pdflatex
BIBTEX     = bibtex

# ".." so that \input{sections/...} inside the shared section files resolves
export TEXINPUTS := .:..:

.PHONY: all clean package

all: $(MAIN).pdf $(SUPPL).pdf

# supplementary first: draft_jmm's \externaldocument needs its .aux
$(SUPPL).aux: $(SUPPL).tex ../sections/*.tex $(BIBLIO).bib
	$(LATEX) $(SUPPL)

$(MAIN).pdf: $(MAIN).tex ../sections/*.tex $(BIBLIO).bib $(SUPPL).aux
	$(LATEX) $(MAIN)
	$(BIBTEX) $(MAIN)
	$(LATEX) $(MAIN)
	$(LATEX) $(MAIN)

$(SUPPL).pdf: $(SUPPL).tex ../sections/*.tex $(BIBLIO).bib $(MAIN).pdf
	$(LATEX) $(SUPPL)
	$(BIBTEX) $(SUPPL)
	$(LATEX) $(SUPPL)
	$(LATEX) $(SUPPL)

clean:
	rm -f *.aux *.bbl *.blg *.log *.out *.pdf *.spl

# self-contained .tex + Figure_N files for Editorial Manager (submission/jmm/source/)
package: $(MAIN).pdf $(SUPPL).pdf
	python3 make_source_package.py
