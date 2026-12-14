from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from scientific_figure_data.adapter import discover_papers
from scientific_figure_data.cli import _run, build_parser
from scientific_figure_data.condition_binding import normalize_condition_text
from scientific_figure_data.manifest import detect_role, iter_files
from scientific_figure_data.models import SeriesRecord
from scientific_figure_data.pdf_layout_adapter import PdfFigureRecord
from scientific_figure_data.pipeline import (
    _attach_semantic_condition_attributions,
    _layout_inventory_records,
    _merge_pdf_layout_figures,
    _prepare_optional_pdf_layout,
    _semantic_condition_context_blocks,
    _semantic_panel_for_label,
    _semantic_profile_ocr_evidence,
)
from scientific_figure_data.scheduler import _process_paper_task
from scientific_figure_data.semantic_provider import (
    SemanticConditionAttribution,
    SemanticFigureAssessment,
)


def test_run_cli_optional_backends_are_explicit_and_disabled_by_default(tmp_path: Path):
    args = build_parser().parse_args([
        "run", "--input-root", str(tmp_path / "input"),
        "--output-root", str(tmp_path / "output"), "--all",
    ])
    assert args.layout_backend == "none"
    assert args.semantic_provider == "none"

    enabled = build_parser().parse_args([
        "run", "--input-root", str(tmp_path / "input"),
        "--output-root", str(tmp_path / "output"), "--all",
        "--layout-backend", "docling",
        "--semantic-provider", "openai-compatible",
        "--profile", "external-profile.json",
    ])
    assert enabled.layout_backend == "docling"
    assert enabled.semantic_provider == "openai-compatible"
    assert enabled.profile == "external-profile.json"


def test_semantic_cli_requires_task_profile_before_dispatch(tmp_path: Path):
    input_root = tmp_path / "input"
    input_root.mkdir()
    args = build_parser().parse_args([
        "run", "--input-root", str(input_root),
        "--output-root", str(tmp_path / "output"), "--all",
        "--semantic-provider", "openai-compatible",
    ])
    with pytest.raises(ValueError, match="requires --profile"):
        _run(args)


@pytest.mark.parametrize(
    ("options", "mode"),
    [
        ({"task_profile": {"profile_id": "p"}, "semantic_provider": "openai-compatible"}, "semantic"),
        ({"task_profile": {"profile_id": "p"}, "layout_backend": "auto"}, "layout"),
    ],
)
def test_scheduler_bypasses_caption_prefilter_for_opt_in_semantic_or_layout(
    monkeypatch, tmp_path: Path, options: dict, mode: str,
):
    import scientific_figure_data.pipeline as pipeline
    import scientific_figure_data.scheduler as scheduler

    calls: list[str] = []

    def fake_process(input_root, paper_relative, output_root, options, input_snapshot=None):
        calls.append("process")
        return {"status": "COMPLETED"}

    def forbidden_prefilter(*args, **kwargs):
        pytest.fail(f"early deterministic prefilter ran for opt-in {mode} mode")

    monkeypatch.setattr(pipeline, "process_paper", fake_process)
    monkeypatch.setattr(scheduler, "_task_profile_pre_filter", forbidden_prefilter)
    result = _process_paper_task(
        str(tmp_path / "input"), "paper", str(tmp_path / "output"),
        options, SimpleNamespace(source_dir="paper"),
    )
    assert calls == ["process"]
    assert result["profile_prefilter_audit"]["status"] == "BYPASSED_FOR_OPT_IN_BACKENDS"


def test_layout_backend_none_is_a_noop_without_pdf_discovery(tmp_path: Path):
    result = _prepare_optional_pdf_layout(
        tmp_path, tmp_path, SimpleNamespace(warnings=[]), [], "none",
    )
    assert result is None


def test_raw_main_and_bare_si_pdf_are_discovered_as_one_paper(tmp_path: Path):
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "main.pdf").write_bytes(b"%PDF-main")
    (paper / "SI.pdf").write_bytes(b"%PDF-si")
    assert detect_role("SI.pdf") == "si_pdf"
    assert detect_role("main.pdf") == "main_pdf"
    assert list(discover_papers(tmp_path)) == [paper]


def test_layout_cache_directories_are_not_reingested_as_source_artifacts(tmp_path: Path):
    (tmp_path / "source.pdf").write_bytes(b"%PDF-source")
    for folder in (".sfd_layout", ".sfd_layout_abc123"):
        asset = tmp_path / folder / "figures" / "plot.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"generated-image")
    files = {path.relative_to(tmp_path).as_posix() for path in iter_files(tmp_path)}
    assert files == {"source.pdf"}


def test_pdf_layout_assets_are_hash_verified_and_fill_missing_inventory_images(tmp_path: Path):
    paper = tmp_path / "paper"
    layout_dir = paper / ".sfd_layout"
    image_path = layout_dir / "figures" / "main.png"
    image_path.parent.mkdir(parents=True)
    image_bytes = b"layout-image"
    image_path.write_bytes(image_bytes)
    digest = hashlib.sha256(image_bytes).hexdigest()
    figure = {
        "figure_id": "MAIN_FIG_P0001_001",
        "doc_type": "MAIN",
        "page": 1,
        "bbox": [10.0, 20.0, 120.0, 100.0],
        "image_path": "figures/main.png",
        "caption": "Figure 1. A matched caption.",
        "backend_name": "stub-layout",
    }
    layout_state = {
        "directory": layout_dir,
        "input_root": tmp_path,
        "si_pdfs": [],
        "inventory": {
            "figures": [figure],
            "media_assets": [{
                "figure_id": figure["figure_id"],
                "asset_id": "asset-1",
                "sha256": digest,
                "bbox": figure["bbox"],
                "page_number": 1,
                "extraction_method": "stub-layout",
            }],
        },
    }
    extracted = _layout_inventory_records(paper, layout_state)
    assert len(extracted) == 1
    assert extracted[0]["image_asset_status"] == "LOCAL_PATH_HASH_VERIFIED"
    assert extracted[0]["image_asset_sha256"] == digest
    assert (paper / extracted[0]["image_path"]).read_bytes() == image_bytes

    upstream = [{
        "figure_id": figure["figure_id"],
        "doc_type": "MAIN",
        "page": 1,
        "bbox": figure["bbox"],
        "caption": None,
    }]
    merged = _merge_pdf_layout_figures(paper, upstream, extracted)
    assert len(merged) == 1
    assert merged[0]["image_path"] == extracted[0]["image_path"]
    assert merged[0]["caption"] == figure["caption"]
    assert merged[0]["image_asset_sha256"] == digest


def test_layout_merge_does_not_assign_a_same_page_non_overlapping_asset(tmp_path: Path):
    upstream = [{
        "figure_id": "upstream-figure",
        "doc_type": "MAIN",
        "page": 1,
        "bbox": [0, 0, 20, 20],
        "caption": "Existing",
    }]
    extracted = [{
        "figure_id": "layout-figure",
        "doc_type": "MAIN",
        "page": 1,
        "bbox": [200, 200, 300, 300],
        "image_path": ".sfd_layout/figures/other.png",
        "caption": "Other",
    }]
    merged = _merge_pdf_layout_figures(tmp_path, upstream, extracted)
    assert len(merged) == 2
    assert merged[0]["figure_id"] == "upstream-figure"
    assert merged[0].get("image_path") is None


def test_semantic_panel_assessment_overrides_caption_only_profile_signals():
    assessment = SemanticFigureAssessment.from_dict({
        "status": "ASSESSED",
        "matches_target": True,
        "confidence": 0.93,
        "reason_code": "PANEL_TARGET_MATCH",
        "reason": "One panel matches the Task Profile.",
        "panels": [
            {
                "label": "a", "matches_target": True,
                "reason_code": "MATCH", "reason": "Target quantity is visible.",
                "confidence": 0.95,
            },
            {
                "label": "b", "matches_target": False,
                "reason_code": "NON_TARGET", "reason": "Different quantity.",
                "confidence": 0.92,
            },
        ],
    })
    panel = _semantic_panel_for_label(assessment, "(b)", 2, 2)
    assert panel is not None
    assert panel.matches_target is False
    signal = _semantic_profile_ocr_evidence(panel)
    assert signal["semantic_provider"] is True
    assert signal["positive_match"] is False
    assert signal["reason"] == "NON_TARGET"


def test_semantic_condition_contexts_keep_explicit_scope_and_source_text():
    blocks = _semantic_condition_context_blocks(
        "The material was prepared at 25 °C.",
        "Figure 1. Measured response.",
        "Panel (a), after treatment.",
        ["Stress (MPa)", "Strain (%)"],
        ["Stress (MPa)", "Strain (%)"],
        "Series: Sample A",
    )
    assert any(item == {"scope": "PAPER", "text": "The material was prepared at 25 °C."} for item in blocks)
    assert any(item["scope"] == "PANEL" and item["text"] == "Stress (MPa)" for item in blocks)
    assert any(item == {"scope": "SERIES", "text": "Series: Sample A"} for item in blocks)
    assert normalize_condition_text("25 °C") == "25 °C"


def test_only_verified_semantic_attributions_are_attached_without_changing_points():
    record = SeriesRecord(
        series_id="s1", paper_id="p1", figure_id="f1", panel_id="a",
        technique=None, domain=None, label="Series A", x_label=None, y_label=None,
        x_unit=None, y_unit=None,
    )
    reported = SemanticConditionAttribution(
        slot_name="preparation_temperature", value=25, unit="°C",
        scope="PAPER", evidence_quote="Prepared at 25 °C.",
        status="REPORTED", confidence=0.91,
    )
    abstained = SemanticConditionAttribution.abstain(
        "pressure", reason="VERIFICATION_FAILED",
    )
    payloads = _attach_semantic_condition_attributions(record, [reported, abstained])
    assert len(payloads) == 2
    assert payloads[0]["verification_status"] == "VERIFIED"
    assert payloads[1]["verification_status"] == "ABSTAIN"
    assert len(record.conditions) == 1
    assert record.conditions[0]["value"] == 25
    assert record.conditions[0]["unit"] == "°C"
    assert record.conditions[0]["evidence"]["quote"] == "Prepared at 25 °C."
    assert record.points == []


def test_no_semantic_or_layout_provider_is_instantiated_by_default():
    args = build_parser().parse_args([
        "run", "--input-root", "input", "--output-root", "output", "--all",
    ])
    assert args.semantic_provider == "none"
    assert args.layout_backend == "none"
    assert not hasattr(args, "semantic_provider_instance")
