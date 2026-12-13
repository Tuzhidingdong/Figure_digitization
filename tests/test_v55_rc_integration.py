from __future__ import annotations

import csv
import json
import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scientific_figure_data import pipeline, profiles, scheduler
from scientific_figure_data.exporter import export_causal_ready_bundle
from scientific_figure_data.models import InputArtifact, PaperSnapshot


class _FakeContext:
    fingerprint = "v55-rc-test-context"

    def search(self, *_args, **_kwargs):
        return []


class _Catalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        yield from sorted(
            self.records,
            key=lambda row: (
                row["paper_id"], row["figure_id"], row["panel_id"], row["series_id"]
            ),
        )

    def series_associations(self, _series_id):
        return {}


def _generic_profile():
    return {
        "profile_id": "v55-rc-generic",
        "version": "1.0",
        "target_selection": {
            "caption_include_patterns": [r"\btarget caption\b"],
            "caption_exclude_patterns": [],
            "x_axis_patterns": [],
            "y_axis_patterns": [r"\btarget\s+metric\b"],
            "expected_units": [],
            "require_caption_match": True,
            "require_primary_target_match": True,
        },
        "chart_morphology": {},
        "condition_slots": [],
    }


def _install_pipeline_stubs(monkeypatch, ocr_rows, extract_calls, ocr_paths):
    monkeypatch.setattr(
        pipeline,
        "processing_stage_state",
        lambda *_args, **_kwargs: {
            "overrides": {},
            "qc_thresholds": {"status": "OK"},
            "stage_fingerprint": "v55-rc-stage",
            "algorithm_implementation_fingerprint": "v55-rc-algorithm",
            "profile_config_fingerprint": "v55-rc-profile",
        },
    )
    monkeypatch.setattr(
        pipeline.PaperContextIndex, "build",
        lambda *_args, **_kwargs: _FakeContext(),
    )
    monkeypatch.setattr(pipeline, "build_semantic_pass1", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        pipeline, "build_semantic_package",
        lambda *_args, **_kwargs: {"cross_validation": {"status": "NOT_EVALUATED"}},
    )
    monkeypatch.setattr(
        pipeline, "_check_memory_budget",
        lambda *_args, **_kwargs: {"rss_bytes": 0, "soft_limit_exceeded": False},
    )
    monkeypatch.setattr(
        pipeline, "_extract_panel",
        lambda *args, **_kwargs: (extract_calls.append(args) or []),
    )
    monkeypatch.setattr(
        pipeline, "detect_plot_box",
        lambda *_args, **_kwargs: {"status": "NOT_APPLIED"},
    )
    monkeypatch.setattr(
        pipeline, "build_panel_comparison_sheet",
        lambda *_args, **_kwargs: {"status": "CREATED"},
    )
    monkeypatch.setattr(
        pipeline, "write_paper_artifacts",
        lambda output_root, *_args, **_kwargs: {
            "paper_root": str(Path(output_root) / "papers" / "paper")
        },
    )
    monkeypatch.setitem(
        sys.modules,
        "scientific_figure_data.ocr",
        SimpleNamespace(
            run_ocr=lambda image_path: (ocr_paths.append(Path(image_path)) or ocr_rows)
        ),
    )


def _make_profile_prefilter_fixture(tmp_path: Path):
    image_module = pytest.importorskip("PIL.Image")
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    image_path = paper_dir / "figure.png"
    image_module.new("RGB", (120, 80), "white").save(image_path)

    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({
            "figures": [{
                "figure_id": "Figure-A",
                "caption": "Unclassified overview",
                "image_path": "figure.png",
                "panels": [{
                    "panel_id": "A",
                    "bbox": [0, 0, 120, 80],
                    "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                }],
            }]
        }),
        encoding="utf-8",
    )
    artifacts = []
    for path, role in (
        (inventory_path, "figure_inventory"),
        (image_path, "figure_image"),
    ):
        stat = path.stat()
        artifacts.append(InputArtifact(
            path=f"paper/{path.name}",
            role=role,
            size_bytes=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        ))
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="v55-rc-test",
        created_at="2026-12-13T00:00:00+00:00",
        artifacts=artifacts,
        missing_roles=["main_pdf"],
        input_fingerprint="v55-rc-input",
    )
    return input_root, snapshot


@pytest.mark.parametrize(
    ("ocr_text", "should_extract"),
    [
        ("Target metric", True),
        ("Other metric", False),
    ],
)
def test_scheduler_axis_fallback_flows_through_pipeline_confirmation(
    tmp_path, monkeypatch, ocr_text, should_extract,
):
    input_root, snapshot = _make_profile_prefilter_fixture(tmp_path)
    profile = _generic_profile()

    overlay_root, filtered_snapshot, audit = scheduler._task_profile_pre_filter(
        input_root, "paper", snapshot, profile,
    )
    try:
        filtered_inventory = json.loads(
            (overlay_root / "paper" / "figure_inventory.json").read_text(encoding="utf-8")
        )
        filtered_figure = filtered_inventory["figures"][0]
        assert filtered_figure["profile_prefilter_mode"] == "AXIS_OCR_FALLBACK"
        assert audit["summary"]["axis_ocr_fallback_figures"] == 1
        assert (overlay_root / "paper" / "figure.png").is_file()

        extract_calls = []
        ocr_paths = []
        _install_pipeline_stubs(
            monkeypatch, [{"text": ocr_text, "score": 0.99}], extract_calls, ocr_paths,
        )
        result = pipeline.process_paper(
            overlay_root,
            Path("paper"),
            tmp_path / "output",
            options={
                "ocr": False,
                "task_profile": profile,
                "temp_disk_limit_mb": 64,
                "memory_soft_limit_mb": 0,
                "memory_hard_limit_mb": 0,
            },
            input_snapshot=filtered_snapshot,
        )

        assert len(ocr_paths) == 1
        assert ocr_paths[0].is_file()
        if should_extract:
            assert len(extract_calls) == 1
            assert result["panels"][0]["status"] != "SKIPPED_AXIS_OCR_NO_MATCH"
        else:
            assert extract_calls == []
            assert result["panels"][0]["status"] == "SKIPPED_AXIS_OCR_NO_MATCH"
            assert any(
                warning.startswith("SKIPPED_AXIS_OCR_NO_MATCH:")
                for warning in result["snapshot"]["warnings"]
            )
    finally:
        scheduler._rmtree_with_readonly_retry(overlay_root, ignore_errors=True)


def _export_profile_gated_panel(
    tmp_path: Path,
    monkeypatch,
    *,
    y_values: list[float],
    y_axis_text: str,
    target_selection: dict,
):
    output_root = tmp_path / "output"
    destination = output_root / "papers" / "paper"
    series_directory = destination / "series" / "Figure-1__Panel-1"
    series_directory.mkdir(parents=True)
    (destination / "profile_prefilter_audit.json").write_text(
        json.dumps({"profile_id": "v55-rc-generic"}), encoding="utf-8",
    )
    monkeypatch.setattr(
        profiles,
        "load_task_profile",
        lambda _profile_id: {"target_selection": target_selection},
    )

    metadata = {
        "y_axis_label": y_axis_text,
        "profile_ocr_evidence": {"normalized_text": y_axis_text},
        "condition_contexts": {
            "PANEL": f"Panel description\nIndependent variable\n{y_axis_text}",
            "PANEL_OCR": y_axis_text,
        },
    }
    record = {
        "paper_id": "paper",
        "figure_id": "Figure-1",
        "panel_id": "Panel-1",
        "series_id": "Series-1",
        "label": "Series condition: control",
        "metadata_json": json.dumps(metadata),
        "y_axis_side": "LEFT",
        "qc_status": "REVIEWED",
        "review_state": "REVIEWED_ACCEPTED",
        "extraction_status": "EXTRACTED",
        "x_unit": None,
        "y_unit": None,
    }
    points_path = series_directory / "panel_series.csv"
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "x_value", "y_value", "pixel_x", "pixel_y",
            ],
        )
        writer.writeheader()
        for index, y_value in enumerate(y_values):
            writer.writerow({
                "series_id": "Series-1",
                "point_index": index,
                "x_value": index + 1,
                "y_value": y_value,
                "pixel_x": 20 + index * 10,
                "pixel_y": 100 - index * 10,
            })

    condition_slots = [{
        "slot_name": "series_condition",
        "value_type": "categorical",
        "unit_patterns": [],
        "extraction_regexes": [r"(?i)series condition:\s*(?P<value>control)"],
        "inheritance_scope": "series",
        "required": False,
        "explicit_absent_patterns": [],
    }]
    result = export_causal_ready_bundle(
        _Catalog([record]),
        output_root,
        destination,
        filters={"paper_id": "paper"},
        condition_slots=condition_slots,
    )
    return result["bundle"]["panels"][0]


@pytest.mark.parametrize(
    ("y_values", "y_axis_text", "target_selection", "expected_reason"),
    [
        (
            [0.8, 0.65, 0.5, 0.35, 0.2],
            "Target metric",
            {"min_expected_y_max": 5.0, "y_axis_patterns": [r"\btarget\s+metric\b"]},
            "PANEL_Y_RANGE_BELOW_TARGET_MIN",
        ),
        (
            [9.0, 8.0, 7.0, 6.0, 5.0],
            "Alternate metric",
            {
                "y_axis_patterns": [r"\btarget\s+metric\b"],
                "panel_exclude_y_axis_patterns": [r"\balternate\s+metric\b"],
            },
            "NON_TARGET_PANEL_AXIS_MISMATCH",
        ),
    ],
)
def test_exporter_panel_axis_gate_blocks_non_target_curves(
    tmp_path, monkeypatch, y_values, y_axis_text, target_selection, expected_reason,
):
    panel = _export_profile_gated_panel(
        tmp_path,
        monkeypatch,
        y_values=y_values,
        y_axis_text=y_axis_text,
        target_selection=target_selection,
    )

    assert expected_reason in panel["causal_readiness_reasons"]
    assert panel["causal_readiness"] == "NOT_READY_PROFILE_PANEL_GATE"
    assert panel["causal_readiness"] != "READY_FOR_CAUSAL_REVIEW"
