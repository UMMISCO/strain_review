LATEX  = pdflatex
PANDOC = pandoc

.PHONY: all clean

all: cover_letter.pdf abstract.pdf ethics_statement.docx highlights.docx

cover_letter.pdf: cover_letter.tex
	$(LATEX) cover_letter

# the abstract text is the manuscript's own (draft/sections/abstract.tex)
abstract.pdf: abstract.tex ../../draft/sections/abstract.tex
	$(LATEX) abstract

# Editorial Manager only accepts the Ethics Statement item as a Word file
ethics_statement.docx: ethics_statement.tex
	$(PANDOC) -f latex -o $@ $<

# highlights as a Word file: highlights.txt is the source
# (title line, blank line, one highlight per line) turned into a bullet list
highlights.docx: highlights.txt
	{ printf '**%s**\n\n' "$$(head -n 1 $<)"; tail -n +2 $< | sed '/^$$/d; s/^/- /'; } \
		| $(PANDOC) -f markdown -o $@

clean:
	rm -f *.aux *.log *.out
