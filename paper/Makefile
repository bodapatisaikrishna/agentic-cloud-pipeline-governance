# IEEE Access manuscript, built locally with tectonic. `template` fetches IEEE's official LaTeX files
# (not redistributed here: they include commercial fonts); `package` assembles the submission files.
TEMPLATE_URL := https://ieeeaccess.ieee.org/wp-content/uploads/2026/05/ACCESS_latex_template_20260513-1-1.zip
TEMPLATE_SHA := 60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67
TEX := tectonic -X compile --outdir build

.PHONY: paper template check package scirep clean
paper: template
	mkdir -p build
	$(TEX) -Z search-path=xetex_shim -Z search-path=ieee_template main.tex
	$(TEX) supplementary.tex

template: ieee_template/ieeeaccess.cls
ieee_template/ieeeaccess.cls:
	mkdir -p build ieee_template
	curl -sSfL -o build/template.zip $(TEMPLATE_URL)
	echo "$(TEMPLATE_SHA)  build/template.zip" | shasum -a 256 -c -
	unzip -qoj build/template.zip -d ieee_template -x '*/access.*' '*/author*' '*/fig*' '*/equation*'

# Fails while any author-supplied field is still a placeholder.
check:
	@! grep -n '\\AUTHOR{' authors.tex | grep -v '^1:' || { echo "Fill in authors.tex first."; exit 1; }

package: template
	python3 ../scripts/package_ieee_access.py

scirep:  ## Scientific Reports version (scirep_main.tex + scirep/, scirep_si.tex)
	mkdir -p build_sr
	tectonic -X compile scirep_main.tex --outdir build_sr --keep-intermediates
	tectonic -X compile scirep_si.tex --outdir build_sr

clean:
	rm -rf build build_sr
