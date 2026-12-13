from __future__ import annotations

import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scientific_figure_data import pipeline


class _FakeContext:
    fingerprint = "t67-test-context"

    def search(self, *_args, **_kwargs):
        return []


def _install_process_stubs(monkeypatch, ocr_rows, extract_calls, ocr_paths):
    monkeypatch.setattr(
        pipeline,
        "processing_stage_state",
        lambda *args, **kwargs: {
            "overrides": {},
            "qc_thresholds": {"status": "OK"},
            "stage_fingerprint": "t67-stage",
            "algorithm_implementation_fingerprint": "t67-algorithm",
            "profile_config_fingerprint": "t67-profiles",
        },
    )
    monkeypatch.setattr(
        pipeline.PaperContextIndex,
        "build",
        lambda *args, **kwargs: _FakeContext(),
    )
    monkeypatch.setattr(pipeline, "build_semantic_pass1", lambda *args, **kwargs: {})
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
    monkeypatch.setattr(
        pipeline,
        "_extract_panel",
        lambda *args, **kwargs: (extract_calls.append(args) or []),
    )
    monkeypatch.setattr(
        pipeline,
        "detect_plot_box",
        lambda *_args, **_kwargs: {"status": "NOT_APPLIED"},
    )
    monkeypatch.setattr(
        pipeline,
        "build_panel_comparison_sheet",
        lambda *args, **kwargs: {"status": "CREATED"},
    )
    monkeypatch.setattr(
        pipeline,
        "write_paper_artifacts",
        lambda output_root, *args, **kwargs: {
            "paper_root": str(Path(output_root) / "papers" / "paper")
        },
    )
    monkeypatch.setitem(
        sys.modules,
        "scientific_figure_data.ocr",
        SimpleNamespace(
            run_ocr=lambda image_path: (
                ocr_paths.append(Path(image_path)) or ocr_rows
            )
        ),
    )


def _make_package(tmp_path: Path):
    image_module = pytest.importorskip("PIL.Image")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    image_module.new("RGB", (120, 80), "white").save(paper_dir / "figure.png")
    figure = {
        "figure_id": "Figure-A",
        "image_path": "figure.png",
        "profile_prefilter_mode": "AXIS_OCR_FALLBACK",
        "panels": [
            {
                "panel_id": "A",
                "bbox": [0, 0, 120, 80],
                "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
            }
        ],
    }
    (paper_dir / "figure_inventory.json").write_text(
        __import__("json").dumps({"figures": [figure]}),
        encoding="utf-8",
    )
    return input_root


def _run_axis_fallback(tmp_path, monkeypatch, ocr_rows):
    input_root = _make_package(tmp_path)
    extract_calls = []
    ocr_paths = []
    _install_process_stubs(monkeypatch, ocr_rows, extract_calls, ocr_paths)
    task_profile = {
        "profile_id": "t67-axis-ocr-test",
        "target_selection": {
            "y_axis_patterns": [r"current\\s+density"],
        },
        "chart_morphology": {},
    }
    result = pipeline.process_paper(
        input_root,
        Path("paper"),
        tmp_path / "output",
        options={
            "ocr": False,
            "task_profile": task_profile,
            "temp_disk_limit_mb": 64,
            "memory_soft_limit_mb": 0,
            "memory_hard_limit_mb": 0,
        },
    )
    return result, extract_calls, ocr_paths


def test_axis_ocr_fallback_y_axis_hit_allows_extraction(tmp_path, monkeypatch):
    result, extract_calls, ocr_paths = _run_axis_fallback(
        tmp_path,
        monkeypatch,
        [
            {"text": "Current density", "score": 0.98},
            {"text": "(mA cm−2)", "score": 0.95},
        ],
    )

    assert len(ocr_paths) == 1
    assert ocr_paths[0].is_file()
    assert len(extract_calls) == 1
    assert result["panels"][0]["status"] != "SKIPPED_AXIS_OCR_NO_MATCH"


def test_axis_ocr_fallback_y_axis_miss_skips_before_extraction(tmp_path, monkeypatch):
    result, extract_calls, ocr_paths = _run_axis_fallback(
        tmp_path,
        monkeypatch,
        [{"text": "Wavenumber (cm-1)", "score": 0.99}],
    )

    assert len(ocr_paths) == 1
    assert ocr_paths[0].is_file()
    assert extract_calls == []
    assert result["panels"][0]["status"] == "SKIPPED_AXIS_OCR_NO_MATCH"
    assert any(
        warning.startswith("SKIPPED_AXIS_OCR_NO_MATCH:")
        for warning in result["snapshot"]["warnings"]
    )


def test_axis_ocr_excluded_axis_phrase_cannot_be_the_only_hit():
    diagnostic = pipeline._axis_ocr_fallback_skip_diagnostic(
        {"profile_prefilter_mode": "AXIS_OCR_FALLBACK"},
        {
            "target_selection": {
                "y_axis_patterns": [r"capacity"],
                "panel_exclude_y_axis_patterns": [r"specific\\s+capacity"],
            }
        },
        [{"text": "Specific capacity (mAh g-1)"}],
    )

    assert diagnostic is not None
    assert diagnostic["status"] == "SKIPPED_AXIS_OCR_NO_MATCH"
    assert diagnostic["matched_y_axis_patterns"] == ["capacity"]
    assert diagnostic["excluded_y_axis_patterns"] == [r"specific\\s+capacity"]


def test_strong_profile_path_is_not_subject_to_axis_ocr_fallback_gate():
    diagnostic = pipeline._axis_ocr_fallback_skip_diagnostic(
        {"profile_prefilter_mode": "STRONG_MATCH"},
        {"target_selection": {"y_axis_patterns": [r"current"]}},
        [{"text": "Wavenumber"}],
    )

    assert diagnostic is None


def test_safe_rmtree_removes_tree_with_read_only_file(tmp_path):
    partial_root = tmp_path / "partial"
    nested = partial_root / "series" / "panel-1"
    nested.mkdir(parents=True)
    read_only_file = nested / "partial.csv"
    read_only_file.write_text("partial\n", encoding="utf-8")
    read_only_file.chmod(stat.S_IREAD)

    pipeline._safe_rmtree(partial_root)

    assert not partial_root.exists()
