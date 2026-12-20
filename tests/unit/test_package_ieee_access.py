"""The IEEE Access packager: flat source, real numbers, authors where the portal can read them."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def pkg() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "package_ieee_access", ROOT / "scripts" / "package_ieee_access.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_expand_numbers_matches_whole_macro_names(pkg: ModuleType) -> None:
    numbers = "\\newcommand{\\NFull}{80}\n\\newcommand{\\NFullCorrect}{34}\n"
    assert pkg.expand_numbers("\\NFullCorrect{} of \\NFull{} runs", numbers) == "34 of 80 runs"


def test_flatten_real_manuscript(pkg: ModuleType) -> None:
    text, figures = pkg.flatten((ROOT / "paper/main.tex").read_text(), ROOT / "paper")
    assert "\\input{" not in text
    assert "\\AccessFrontMatter" not in text
    assert text.index("\\author{") < text.index("\\begin{abstract}")
    assert text.index("\\bibliography{refs}") < text.index("\\begin{IEEEbiography")
    assert "Over 560 runs" in text
    assert "generated/" not in text
    assert len(figures) == 5
    assert all((ROOT / "paper" / f).is_file() for f in figures)
