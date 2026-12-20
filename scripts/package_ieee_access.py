"""Assemble the IEEE Access submission files from ``paper/``.

The IEEE portal reads the author list and abstract out of the LaTeX source and requires the source
and the PDF to match exactly. So this writes one flat ``access.tex`` (every ``\\input`` inlined and
every generated ``\\N...`` macro replaced by its value), builds the PDF from that same file, and
zips it with the figures, the ``.bbl`` and IEEE's own class files. Needs ``tectonic``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
OUT = ROOT / "submission_package"

_INPUT = re.compile(r"\\input\{([^}]+)\}")
_MACRO_DEF = re.compile(r"\\newcommand\{\\(N[A-Za-z]+)\}\{(.*)\}\s*$", re.M)
_GRAPHIC = re.compile(r"(\\includegraphics(?:\[[^\]]*\])?)\{((?:generated|figures)/[^}]+)\}")


def inline_inputs(text: str, base: Path) -> str:
    """Replace every ``\\input{file}`` with the file's contents, recursively."""

    def sub(match: re.Match[str]) -> str:
        path = base / match.group(1)
        path = path if path.suffix else path.with_suffix(".tex")
        return inline_inputs(path.read_text(), base).rstrip("\n")

    return _INPUT.sub(sub, text)


def expand_numbers(text: str, numbers: str) -> str:
    """Replace each generated ``\\N...`` macro with its value; fail on an undefined one."""
    values = dict(_MACRO_DEF.findall(numbers))

    def sub(match: re.Match[str]) -> str:
        return values[match.group(1)]

    pattern = re.compile(r"\\(" + "|".join(values) + r")(?![A-Za-z])(?:\{\})?")
    return pattern.sub(sub, text)


def inline_author_macros(text: str) -> str:
    """Put the bodies of ``\\AccessFrontMatter`` and ``\\AccessBiographies`` where they are used."""
    for name in ("AccessFrontMatter", "AccessBiographies"):
        head = f"\\newcommand{{\\{name}}}{{%\n"
        start = text.index(head)
        end = text.index("\n}\n", start)
        body = text[start + len(head) : end]
        text = (text[:start] + text[end + 3 :]).replace(f"\\{name}\n", body + "\n")
    return text


def flatten(main: str, base: Path) -> tuple[str, list[str]]:
    """Return the flat source and the figure paths it uses (renamed to bare file names)."""
    numbers = (base / "generated/numbers.tex").read_text()
    text = main.replace("\\input{generated/numbers.tex}\n", "")
    text = inline_author_macros(inline_inputs(text, base))
    text = expand_numbers(text, numbers)
    text = re.sub(r"^%.*\n", "", text, flags=re.M)
    figures = [m[1] for m in _GRAPHIC.findall(text)]
    text = _GRAPHIC.sub(lambda m: f"{m.group(1)}{{{Path(m.group(2)).name}}}", text)
    return text, figures


def main() -> None:
    """Build ``submission_package/IEEE_Access_*`` from the current manuscript."""
    work = PAPER / "build" / "access"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    text, figures = flatten((PAPER / "main.tex").read_text(), PAPER)
    (work / "access.tex").write_text(text)
    shutil.copy(PAPER / "refs.bib", work)
    for fig in figures:
        shutil.copy(PAPER / fig, work)
    tectonic = ["tectonic", "-X", "compile", "--keep-intermediates"]
    search = [f"-Zsearch-path={PAPER / d}" for d in ("xetex_shim", "ieee_template")]
    subprocess.run([*tectonic, *search, "access.tex"], cwd=work, check=True)
    subprocess.run([*tectonic, "supplementary.tex", "--outdir", "build"], cwd=PAPER, check=True)

    shutil.copy(work / "access.pdf", OUT / "IEEE_Access_Manuscript.pdf")
    shutil.copy(PAPER / "build/supplementary.pdf", OUT / "IEEE_Access_Supplementary.pdf")
    sources = [work / n for n in ("access.tex", "access.bbl", "refs.bib")]
    sources += [work / Path(f).name for f in figures]
    sources += sorted((PAPER / "ieee_template").iterdir())
    with zipfile.ZipFile(OUT / "IEEE_Access_LaTeX_Source.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sources:
            zf.write(path, path.name)
    placeholders = text.count("\\AUTHOR{")
    print(f"wrote {OUT}/IEEE_Access_*; author placeholders still to fill in: {placeholders}")


if __name__ == "__main__":
    main()
