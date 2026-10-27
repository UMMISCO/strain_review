MAIN       = draft_cbm
SUPPL      = supplementary_cbm
BIBLIO     = ../../biblio
LATEX      = pdflatex
BIBTEX     = bibtex

# ".." so that \input{sections/...} inside the shared section files resolves
export TEXINPUTS := .:..:

.PHONY: all clean

all: $(MAIN).pdf $(SUPPL).pdf

# supplementary first: draft_cbm's \externaldocument needs its .aux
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
