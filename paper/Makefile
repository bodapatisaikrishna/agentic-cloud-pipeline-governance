# Build the manuscript with tectonic (self-contained; fetches its TeX bundle on first run).
.PHONY: paper clean
paper:
	mkdir -p build
	tectonic -X compile main.tex --outdir build
	tectonic -X compile supplementary.tex --outdir build
clean:
	rm -rf build
