LATEX = pdflatex

.PHONY: all clean

all: cover_letter.pdf

cover_letter.pdf: cover_letter.tex
	$(LATEX) cover_letter

clean:
	rm -f *.aux *.log *.out
