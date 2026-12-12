from __future__ import annotations

import hashlib
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from scientific_figure_data import pipeline


class _FakePage:
    size = (100.0, 80.0)
    rotation_degrees = 0

    def render(self, scale: float = 1.5):
        image_module = pytest.importorskip("PIL.Image")
        return image_module.new(
            "RGB",
            (max(1, round(self.size[0] * scale)), max(1, round(self.size[1] * scale))),
            "white",
        )


class _FakeDocument:
    def __init__(self, backend):
        self.backend = backend

    def __len__(self):
        return self.backend.page_count

    @contextmanager
    def page(self, page_number: int):
        self.backend.page_calls.append(page_number)
        if page_number < 1 or page_number > len(self):
            raise IndexError("fake page out of range")
        yield _FakePage()


class _FakePdfiumBackend:
    def __init__(self, page_count: int = 1):
        self.page_count = page_count
        self.opened: list[Path] = []
        self.page_calls: list[int] = []

    @contextmanager
    def open(self, path: Path):
        self.opened.append(Path(path).resolve())
        yield _FakeDocument(self)


class _FakeContext:
    fingerprint = "t64-test-context"


def _install_process_stubs(monkeypatch, backend: _FakePdfiumBackend):
    monkeypatch.setattr(
        pipeline,
        "processing_stage_state",
        lambda *args, **kwargs: {
            "overrides": {},
            "qc_thresholds": {"status": "OK"},
            "stage_fingerprint": "t64-stage",
            "algorithm_implementation_fingerprint": "t64-algorithm",
            "profile_config_fingerprint": "t64-profiles",
        },
    )
    monkeypatch.setattr(
        pipeline.PaperContextIndex,
        "build",
        lambda *args, **kwargs: _FakeContext(),
    )
    monkeypatch.setattr(
        pipeline, "build_semantic_pass1", lambda *args, **kwargs: {}
    )
    monkeypatch.setattr(
        pipeline,
        "build_semantic_package",
        lambda *args, **kwargs: {"cross_validation": {"status": "NOT_EVALUATED"}},
    )
    monkeypatch.setattr(
        pipeline,
        "_check_memory_budget",
        lambda *args, **kwargs: {"rss_bytes": 0, "soft_limit_exceeded": False},
    )
    backend.source_pdf_hashes = []
    monkeypatch.setattr(
        pipeline,
        "_extract_panel",
        lambda *args, **kwargs: (backend.source_pdf_hashes.append(args[11]) or []),
    )
    monkeypatch.setattr(
        pipeline, "build_panel_comparison_sheet", lambda *args, **kwargs: {"status": "CREATED"}
    )
    monkeypatch.setattr(
        pipeline,
        "write_paper_artifacts",
        lambda output_root, *args, **kwargs: {
            "paper_root": str(Path(output_root) / "papers" / "paper")
        },
    )
    monkeypatch.setattr(pipeline, "PdfiumBackend", lambda: backend)
    monkeypatch.setitem(
        sys.modules,
        "scientific_figure_data.ocr",
        SimpleNamespace(run_ocr=lambda _path: []),
    )


def _make_package(tmp_path: Path, *, page: int = 1, explicit_si_pdf: str | None = None):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    figure = {
        "figure_id": "Figure-S1",
        "doc_type": "SI",
        "page": page,
        "panels": [
            {
                "panel_id": "A",
                "bbox": [10, 10, 90, 70],
            }
        ],
    }
    if explicit_si_pdf is not None:
        figure["si_pdf_path"] = explicit_si_pdf
    inventory = {"figures": [figure]}
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps(inventory), encoding="utf-8"
    )
    return input_root, paper_dir


def _run(input_root: Path, tmp_path: Path, monkeypatch, backend: _FakePdfiumBackend):
    _install_process_stubs(monkeypatch, backend)
    return pipeline.process_paper(
        input_root,
        Path("paper"),
        tmp_path / "output",
        options={
            "ocr": True,
            "temp_disk_limit_mb": 64,
            "memory_soft_limit_mb": 0,
            "memory_hard_limit_mb": 0,
        },
    )


def test_si_pdf_in_supplementary_package_renders_missing_panel_crop(
    tmp_path, monkeypatch
):
    pytest.importorskip("PIL.Image")
    input_root, paper_dir = _make_package(
        tmp_path, explicit_si_pdf="supplementary/supporting-information.pdf"
    )
    si_directory = paper_dir / "supplementary"
    si_directory.mkdir()
    si_pdf = si_directory / "supporting-information.pdf"
    si_pdf.write_bytes(b"%PDF-1.4 fake SI")
    backend = _FakePdfiumBackend()

    result = _run(input_root, tmp_path, monkeypatch, backend)

    assert backend.opened == [si_pdf.resolve()]
    assert backend.page_calls == [1]
    assert backend.source_pdf_hashes == [hashlib.sha256(b"%PDF-1.4 fake SI").hexdigest()]
    assert result["panels"][0]["evidence_image_path"]
    crop_path = (
        tmp_path / "output" / "papers" / "paper"
        / result["panels"][0]["evidence_image_path"]
    )
    assert crop_path.is_file()
    assert result["panels"][0]["ocr_status"].get("reason") != "NO_SAVED_PANEL_IMAGE"


def test_si_without_its_own_pdf_never_renders_the_main_pdf(
    tmp_path, monkeypatch
):
    input_root, paper_dir = _make_package(tmp_path)
    main_pdf = paper_dir / "main-paper.pdf"
    main_pdf.write_bytes(b"%PDF-1.4 fake MAIN")
    backend = _FakePdfiumBackend()

    result = _run(input_root, tmp_path, monkeypatch, backend)

    assert backend.opened == []
    assert backend.page_calls == []
    assert backend.source_pdf_hashes == [None]
    assert result["panels"][0]["evidence_image_path"] is None
    assert result["panels"][0]["ocr_status"]["reason"] == "NO_SAVED_PANEL_IMAGE"


def test_si_page_out_of_range_fails_closed_without_crashing(tmp_path, monkeypatch):
    input_root, paper_dir = _make_package(tmp_path, page=2)
    si_directory = paper_dir / "si"
    si_directory.mkdir()
    (si_directory / "supporting.pdf").write_bytes(b"%PDF-1.4 fake SI")
    backend = _FakePdfiumBackend(page_count=1)

    result = _run(input_root, tmp_path, monkeypatch, backend)

    assert len(backend.opened) == 1
    assert backend.page_calls == []
    assert result["panels"][0]["evidence_image_path"] is None
    assert result["panels"][0]["ocr_status"]["reason"] == "NO_SAVED_PANEL_IMAGE"


def test_si_pdf_path_outside_input_root_fails_closed(tmp_path, monkeypatch):
    input_root, _paper_dir = _make_package(
        tmp_path, explicit_si_pdf="../../outside.pdf"
    )
    outside_pdf = tmp_path / "outside.pdf"
    outside_pdf.write_bytes(b"%PDF-1.4 fake escaped SI")
    backend = _FakePdfiumBackend()

    result = _run(input_root, tmp_path, monkeypatch, backend)

    assert backend.opened == []
    assert backend.page_calls == []
    assert result["panels"][0]["evidence_image_path"] is None
    assert result["panels"][0]["ocr_status"]["reason"] == "NO_SAVED_PANEL_IMAGE"
