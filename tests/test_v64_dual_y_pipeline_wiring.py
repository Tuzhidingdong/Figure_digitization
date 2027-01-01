from __future__ import annotations

import json
from pathlib import Path

import pytest

from scientific_figure_data.models import InputArtifact, PaperSnapshot
from scientific_figure_data import pipeline, scheduler, vector_axis_scan
from scientific_figure_data.profiles import match_panel_ocr_evidence


def _profile(*, allow_override: bool = True) -> dict:
    target = r"(?i)\bSelectivity\s*\(\s*%\s*\)"
    exclusion = r"(?i)\bTOF\s*\(\s*s-1\s*\)"
    return {
        "profile_id": "generic-dual-y-profile",
        "version": "1",
        "target_selection": {
            "caption_include_patterns": [target],
            "caption_exclude_patterns": [r"(?i)\bSEM\b"],
            "x_axis_patterns": [],
            "y_axis_patterns": [target],
            "y_axis_title_patterns": [target],
            "panel_exclude_y_axis_patterns": [exclusion],
            "require_caption_match": True,
            "allow_axis_title_override": allow_override,
        },
        "chart_morphology": {
            "continuous_line": True,
            "marker_line": True,
            "scatter": True,
            "dual_y_allowed": True,
        },
        "condition_slots": [],
    }


def _write_vector_pdf(path: Path, right_label: str = "Selectivity (%)") -> None:
    fitz = pytest.importorskip("fitz")
    path.parent.mkdir(parents=True, exist_ok=True)
    document = fitz.open()
    page = document.new_page(width=600, height=500)
    page.draw_rect(fitz.Rect(100, 100, 500, 400), color=(0, 0, 0), width=1)
    page.insert_text((120, 260), "TOF (s-1)", fontsize=11, rotate=90)
    page.insert_text((480, 260), right_label, fontsize=11, rotate=90)
    document.save(path)
    document.close()


def _write_inventory(paper_dir: Path, figures: list[dict]) -> Path:
    inventory = paper_dir / "figure_inventory.json"
    inventory.write_text(json.dumps({"figures": figures}, ensure_ascii=False), encoding="utf-8")
    return inventory


def _snapshot(input_root: Path, paper_dir: Path, pdfs: list[tuple[Path, str]]) -> PaperSnapshot:
    inventory = paper_dir / "figure_inventory.json"
    files = [(inventory, "figure_inventory"), *pdfs]
    artifacts = [
        InputArtifact(
            path=path.relative_to(input_root).as_posix(),
            role=role,
            size_bytes=path.stat().st_size,
            mtime_ns=path.stat().st_mtime_ns,
            sha256="",
        )
        for path, role in files
    ]
    return PaperSnapshot(
        paper_id="paper-1",
        source_dir=paper_dir.relative_to(input_root).as_posix(),
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-12-17T00:00:00+00:00",
        artifacts=artifacts,
        input_fingerprint="test-fingerprint",
        resolved_main_pdf=next((path for path, role in pdfs if role == "main_pdf"), None),
    )


def _figure(figure_id: str) -> dict:
    return {
        "figure_id": figure_id,
        "caption": "SEM morphology overview",
        "page": 1,
        "bbox": [100.0, 100.0, 500.0, 400.0],
    }


def test_scheduler_vector_override_records_right_side_and_scans_each_pdf_once(
    tmp_path, monkeypatch
):
    fitz = pytest.importorskip("fitz")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    pdf_path = paper_dir / "main.pdf"
    _write_vector_pdf(pdf_path)
    _write_inventory(paper_dir, [_figure("Figure1"), _figure("Figure2")])
    snapshot = _snapshot(input_root, paper_dir, [(pdf_path, "main_pdf")])

    scanner_calls = []
    open_calls = []
    real_scan = vector_axis_scan.scan_pdf_vector_axes_by_page
    real_open = fitz.open

    def counted_scan(path, *args, **kwargs):
        scanner_calls.append(Path(path).resolve())
        return real_scan(path, *args, **kwargs)

    def counted_open(*args, **kwargs):
        open_calls.append(args[0] if args else None)
        return real_open(*args, **kwargs)

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", counted_scan)
    monkeypatch.setattr(fitz, "open", counted_open)

    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root, "paper", snapshot, _profile(allow_override=True),
    )

    assert audit["status"] == "MATCHED"
    assert len(audit["matched_figures"]) == 2
    assert all(item["profile_match_reason"] == "VECTOR_AXIS_TITLE_MATCH" for item in audit["matched_figures"])
    assert all(item["target_y_axis_side"] == "RIGHT" for item in audit["matched_figures"])
    assert all(item["vector_axis_scan_used"] is True for item in audit["matched_figures"])
    assert len(scanner_calls) == 1
    assert scanner_calls == [pdf_path.resolve()]
    assert len(open_calls) == 1

    payload = json.loads((overlay_root / "paper" / "figure_inventory.json").read_text(encoding="utf-8"))
    assert all(item["target_y_axis_side"] == "RIGHT" for item in payload["figures"])
    assert all(item["profile_match_reason"] == "VECTOR_AXIS_TITLE_MATCH" for item in payload["figures"])
    assert all(item["axis_hints"]["vector_y_right"] for item in payload["figures"])


def test_scheduler_keeps_legacy_skip_when_axis_title_override_is_disabled(
    tmp_path, monkeypatch
):
    pytest.importorskip("fitz")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    pdf_path = paper_dir / "main.pdf"
    _write_vector_pdf(pdf_path)
    _write_inventory(paper_dir, [_figure("Figure1")])
    snapshot = _snapshot(input_root, paper_dir, [(pdf_path, "main_pdf")])

    def unexpected_scan(*args, **kwargs):
        pytest.fail("vector scanning must stay disabled for profiles without explicit opt-in")

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", unexpected_scan)
    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root, "paper", snapshot, _profile(allow_override=False),
    )

    assert overlay_root == Path()
    assert audit["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert audit["summary"]["matched_figures"] == 0
    assert audit["skipped_figures"][0]["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"


def test_pipeline_budget_selection_uses_vector_match_and_suppresses_zero_match_fallback(
    tmp_path, monkeypatch
):
    pytest.importorskip("fitz")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    pdf_path = paper_dir / "main.pdf"
    _write_vector_pdf(pdf_path)
    figures = [_figure("Figure1")]
    _write_inventory(paper_dir, figures)
    snapshot = _snapshot(input_root, paper_dir, [(pdf_path, "main_pdf")])

    monkeypatch.setattr(pipeline, "_source_figure_image_path", lambda *args, **kwargs: pdf_path)
    monkeypatch.setattr(pipeline, "_should_assess_semantic_figure", lambda *args, **kwargs: True)

    matches, eligible, selected = pipeline._semantic_figure_budget_selection(
        figures,
        _profile(allow_override=True),
        paper_dir,
        None,
        4,
        fallback_policy="zero-match-only",
        snapshot=snapshot,
        input_root=input_root,
    )

    assert matches[1]["status"] == "MATCHED"
    assert matches[1]["reason"] == "VECTOR_AXIS_TITLE_MATCH"
    assert matches[1]["target_y_axis_side"] == "RIGHT"
    assert figures[0]["profile_layout_decision"] == "DETERMINISTIC_PROFILE_MATCH"
    assert figures[0]["profile_match_reason"] == "VECTOR_AXIS_TITLE_MATCH"
    assert figures[0]["vector_axis_scan_used"] is True
    assert eligible == {1}
    assert selected == set()


def test_si_figure_uses_si_pdf_not_main_pdf_for_vector_scan(tmp_path, monkeypatch):
    pytest.importorskip("fitz")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    main_pdf = paper_dir / "main.pdf"
    si_pdf = paper_dir / "supplementary" / "supporting.pdf"
    _write_vector_pdf(main_pdf, right_label="Main document axis")
    _write_vector_pdf(si_pdf, right_label="Selectivity (%)")
    _write_inventory(paper_dir, [])
    snapshot = _snapshot(
        input_root, paper_dir,
        [(main_pdf, "main_pdf"), (si_pdf, "si_pdf")],
    )
    source_figure = {
        "figure_id": "SI_FIG_01",
        "document_role": "SI",
        "page_number": 1,
        "bbox": [100.0, 100.0, 500.0, 400.0],
    }

    scanned = []
    real_scan = vector_axis_scan.scan_pdf_vector_axes_by_page

    def record_path(path, *args, **kwargs):
        scanned.append(Path(path).resolve())
        return real_scan(path, *args, **kwargs)

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", record_path)
    resolved = pipeline._profile_vector_pdf_path(
        paper_dir, input_root, snapshot, source_figure, main_pdf,
    )
    hints, used = pipeline._profile_vector_axis_hints(resolved, source_figure, {})

    assert resolved == si_pdf.resolve()
    assert used is True
    assert scanned == [si_pdf.resolve()]
    assert any("Selectivity" in value for value in hints["vector_y_right"])


def test_dual_y_side_routing_only_overrides_an_unassigned_two_sided_panel():
    prefer = pipeline._profile_preferred_y_side
    assert prefer("UNASSIGNED", "RIGHT", True, True) == "RIGHT"
    assert prefer("LEFT", "RIGHT", True, True) == "LEFT"
    assert prefer("UNASSIGNED", "RIGHT", True, False) == "UNASSIGNED"
    assert prefer("UNASSIGNED", "RIGHT", False, True) == "UNASSIGNED"
    assert prefer("UNASSIGNED", "BOTH", True, True) == "UNASSIGNED"


def test_panel_ocr_sided_split_keeps_right_target_despite_left_exclusion():
    profile = _profile(allow_override=True)
    rows = [
        {"text": "TOF (s-1)", "bbox": [10, 10, 90, 24]},
        {"text": "Selectivity (%)", "bbox": [310, 10, 390, 24]},
    ]

    sided = pipeline._profile_sided_y_texts(rows, image_width=400)
    result = match_panel_ocr_evidence(
        [row["text"] for row in rows],
        profile,
        sided_y_texts=sided,
    )

    assert sided == {
        "LEFT": ["TOF (s-1)"],
        "RIGHT": ["Selectivity (%)"],
    }
    assert result["status"] == "MATCHED"
    assert result["target_y_axis_side"] == "RIGHT"
    assert result["excluded"] is False


def test_sided_ocr_split_fails_closed_without_a_valid_image_width():
    rows = [{"text": "Selectivity (%)", "bbox": [310, 10, 390, 24]}]
    assert pipeline._profile_sided_y_texts(rows, image_width=None) is None
    assert pipeline._profile_sided_y_texts(rows, image_width=0) is None
