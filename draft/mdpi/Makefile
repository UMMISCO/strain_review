MAIN       = draft
SUPPL      = supplementary
BIBLIO     = ../../biblio
LATEX      = pdflatex
BIBTEX     = bibtex
TEMPLATE   = ../../MDPI_microorganisms_template

# Make Definitions/ and .bst available relative to the draft directory.
# The document requests \bibliographystyle{Definitions/mdpi}, so BSTINPUTS must
# contain the directory that *holds* Definitions/, not Definitions/ itself.
export TEXINPUTS := $(TEMPLATE):.:..:
export BSTINPUTS := $(TEMPLATE):.:

# mdpi.cls includes two EPS logos. Under restricted \write18 pdflatex cannot
# convert them in place (they live outside the build directory), so convert
# them up front.
LOGOS = $(TEMPLATE)/Definitions/logo-mdpi-eps-converted-to.pdf \
        $(TEMPLATE)/Definitions/logo-updates-eps-converted-to.pdf

.PHONY: all clean

all: $(MAIN).pdf $(SUPPL).pdf

%-eps-converted-to.pdf: %.eps
	epstopdf --outfile=$@ $<

# One-pass compile of supplementary to produce supplementary.aux (cross-refs
# to draft show as ?? here, but draft.pdf only needs the label definitions).
$(SUPPL).aux: $(SUPPL).tex ../sections/*.tex $(BIBLIO).bib $(LOGOS)
	$(LATEX) $(SUPPL)

# Build main document; supplementary.aux must exist first so \xr labels resolve.
$(MAIN).pdf: $(MAIN).tex ../sections/*.tex $(BIBLIO).bib $(SUPPL).aux $(LOGOS)
	$(LATEX) $(MAIN)
	$(BIBTEX) $(MAIN)
	$(LATEX) $(MAIN)
	$(LATEX) $(MAIN)

# Full supplementary build runs after draft.pdf so draft.aux is complete,
# allowing supplementary's \externaldocument{draft} cross-refs to resolve.
$(SUPPL).pdf: $(SUPPL).tex ../sections/*.tex $(BIBLIO).bib $(MAIN).pdf $(LOGOS)
	$(LATEX) $(SUPPL)
	$(BIBTEX) $(SUPPL)
	$(LATEX) $(SUPPL)
	$(LATEX) $(SUPPL)

clean:
	rm -f $(MAIN).pdf $(MAIN).aux $(MAIN).bbl $(MAIN).blg \
	       $(MAIN).log $(MAIN).out $(MAIN).toc $(MAIN).lof \
	       $(MAIN).lot $(MAIN).fls $(MAIN).fdb_latexmk \
	       $(SUPPL).pdf $(SUPPL).aux $(SUPPL).bbl $(SUPPL).blg \
	       $(SUPPL).log $(SUPPL).out $(SUPPL).toc $(SUPPL).lof \
	       $(SUPPL).lot $(SUPPL).fls $(SUPPL).fdb_latexmk
