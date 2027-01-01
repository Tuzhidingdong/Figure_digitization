from __future__ import annotations

from pathlib import Path

import pytest

from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.context_index import PaperContextIndex


def _fitz_module():
    try:
        import fitz
    except ImportError:
        pytest.skip("PyMuPDF is required for PDF context-index regressions")
    return fitz


def _write_pdf(path: Path, lines: list[str]) -> None:
    fitz = _fitz_module()
    document = fitz.open()
    try:
        page = document.new_page()
        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 22), line)
        document.save(path)
    finally:
        document.close()


def test_pdf_only_paper_directory_is_indexed_cached_and_used_for_paper_scope(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    paper_dir = tmp_path / "paper"
    output_dir = tmp_path / "context"
    paper_dir.mkdir()

    _write_pdf(
        paper_dir / "main_paper.pdf",
        [
            "Temperature: 315 K.",
            "Observed range: 1.5 - 3.0 units.",
        ],
    )

    index = PaperContextIndex.build(paper_dir, output_dir, memory_budget_bytes=100)
    rows = index.search("statement", limit=50)

    assert rows
    assert any("Temperature: 315 K." in row["value"] for row in rows)
    assert any("Observed range: 1.5 - 3.0 units." in row["value"] for row in rows)
    assert rows[0]["source_path"] == "main_paper.pdf"
    assert index.fingerprint

    paper_text = "\n".join(row["value"] for row in rows)
    slots = [
        {
            "name": "temperature",
            "regex": (
                r"Temperature\s*:\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>K)\b"
            ),
            "inheritance_scope": "paper",
        },
        {
            "name": "observed_range",
            "regex": (
                r"Observed range\s*:\s*"
                r"(?P<value>\d+(?:\.\d+)?\s*-\s*"
                r"\d+(?:\.\d+)?)\s*(?P<unit>units)\b"
            ),
            "inheritance_scope": "paper",
        },
    ]
    bound = bind_conditions(slots, {
        "PAPER": paper_text,
        "FIGURE": "",
        "PANEL": "",
        "SERIES": "",
    })

    assert bound["temperature"]["status"] == "REPORTED"
    assert bound["temperature"]["value"] == 315
    assert bound["temperature"]["source_level"] == "PAPER"
    assert bound["observed_range"]["status"] == "REPORTED"
    assert bound["observed_range"]["value"] == "1.5 - 3.0"
    assert bound["observed_range"]["source_level"] == "PAPER"

    fingerprint = index.fingerprint
    fitz = _fitz_module()

    def unexpected_pdf_open(*_args, **_kwargs):
        pytest.fail("A valid fingerprinted PDF context index should be reused from cache")

    monkeypatch.setattr(fitz, "open", unexpected_pdf_open)
    cached = PaperContextIndex.build(paper_dir, output_dir)

    assert cached.fingerprint == fingerprint
    assert cached.search("statement", limit=50) == rows



def test_primary_pdf_is_indexed_before_si_when_si_filename_sorts_first(
    tmp_path: Path,
):
    paper_dir = tmp_path / "paper"
    output_dir = tmp_path / "context"
    paper_dir.mkdir()
    (paper_dir / "000_corrupt.pdf").write_bytes(b"not a valid PDF")
    _write_pdf(paper_dir / "aaa_SI.pdf", ["Supplementary note: 99 units."])
    _write_pdf(paper_dir / "zzz_main.pdf", ["Primary article statement."])

    index = PaperContextIndex.build(
        paper_dir, output_dir, memory_budget_bytes=100
    )
    rows = index.search("statement", limit=20)

    assert rows
    assert rows[0]["source_path"] == "zzz_main.pdf"
