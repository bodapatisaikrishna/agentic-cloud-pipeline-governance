# Build the manuscript with tectonic (self-contained; fetches its TeX bundle on first run).
.PHONY: paper scirep clean
paper:
	mkdir -p build
	tectonic -X compile main.tex --outdir build
	tectonic -X compile supplementary.tex --outdir build
scirep:  ## Scientific Reports version (scirep_main.tex + scirep/, scirep_si.tex)
	mkdir -p build_sr
	tectonic -X compile scirep_main.tex --outdir build_sr --keep-intermediates
	tectonic -X compile scirep_si.tex --outdir build_sr
clean:
	rm -rf build build_sr
