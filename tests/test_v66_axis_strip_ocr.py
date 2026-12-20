from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scientific_figure_data.models import InputArtifact, PaperSnapshot
from scientific_figure_data import pipeline, scheduler
from scientific_figure_data.exporter import _profile_panel_gate_reasons

from scientific_figure_data.axis_strip_ocr import (
    DEFAULT_MAX_RECOGNITION_CALLS,
    DEFAULT_MAX_STRIPS,
    _prepare_recognition_image,
    _split_ink_lines,
    scan_figure_axis_strips,
)
from scientific_figure_data.profiles import (
    match_panel_ocr_evidence,
    match_target_figure,
)
from scientific_figure_data.scheduler import _match_raster_axis_strip_profile


def _panel():
    return {
        "bbox": [0, 0, 520, 520],
        "plot_box": [140, 100, 370, 420],
        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
    }


def _fake_runner(text="target axis"):
    calls = []

    def run(image):
        values = np.asarray(image)
        calls.append(values.copy())
        if not np.any(values < 200):
            return []
        return [(text, 0.99)]

    return run, calls



def test_rapidocr_310_is_configured_through_public_params_as_rec_only(monkeypatch):
    import sys
    import types

    from scientific_figure_data import axis_strip_ocr

    captured = {}
    engine_type = types.SimpleNamespace(ONNXRUNTIME=object())

    def construct(*, params):
        captured.update(params)
        return lambda image: types.SimpleNamespace(
            boxes=[], txts=["axis label"], scores=[0.99],
        )

    fake_package = types.ModuleType("rapidocr")
    fake_package.EngineType = engine_type
    fake_package.RapidOCR = construct
    monkeypatch.setitem(sys.modules, "rapidocr", fake_package)
    axis_strip_ocr._cached_recognizer.cache_clear()
    try:
        runner = axis_strip_ocr._cached_recognizer()
        assert runner is not None
        assert captured["Global.use_det"] is False
        assert captured["Global.use_cls"] is False
        assert captured["Global.use_rec"] is True
        assert captured["EngineConfig.onnxruntime.intra_op_num_threads"] <= 4
        assert captured["EngineConfig.onnxruntime.intra_op_num_threads"] >= 1
        assert axis_strip_ocr._run_recognizer(runner, np.zeros((48, 64, 3), dtype=np.uint8)) == [
            "axis label"
        ]
    finally:
        axis_strip_ocr._cached_recognizer.cache_clear()

def test_colored_right_vertical_title_keeps_full_extended_height():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # Red ink is deliberately outside the frame by more than ten percent.
    for y in range(65, 455, 18):
        draw.rectangle((385, y, 397, y + 8), fill=(220, 25, 35))
    run, calls = _fake_runner("target axis")
    result = scan_figure_axis_strips(
        image, [_panel()], ocr_runner=run,
    )
    assert result["status"] == "SCANNED"
    assert result["sided_y_texts"]["RIGHT"]
    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "vertical"
        and item["orientation_degrees"] in {90, 270}
        for item in result["records"]
    )
    assert calls


def test_prepare_recognition_image_is_three_channel_rgb():
    source = np.full((18, 64, 3), 255, dtype=np.uint8)
    source[5:12, 8:50] = 0
    prepared = _prepare_recognition_image(source)
    assert prepared.ndim == 3
    assert prepared.shape[2] == 3
    assert prepared.dtype == np.uint8
    Image.fromarray(prepared, mode="RGB")


def test_prepare_recognition_image_preserves_antialiased_rgb_values():
    source = np.full((20, 64, 3), 255, dtype=np.uint8)
    source[6:13, 8:48] = (92, 118, 146)
    source[5:14, 20:23] = (168, 182, 196)

    prepared = _prepare_recognition_image(source)
    inner = prepared[5:-5, 5:-5, :]
    assert prepared.shape[0] >= 54
    assert np.any((inner > 0) & (inner < 255))
    assert np.any(inner[:, :, 0] != inner[:, :, 1])


def test_scanner_budget_defaults_are_raised():
    assert DEFAULT_MAX_STRIPS == 128
    assert DEFAULT_MAX_RECOGNITION_CALLS == 320


def test_adjacent_folded_lines_are_joined_after_single_line_recognition():
    strip = np.full((90, 160, 3), 255, dtype=np.uint8)
    strip[8:20, 10:80] = 0
    strip[48:60, 20:100] = 0
    assert len(_split_ink_lines(strip)) == 2

    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # Two separated text rows across the outer right strip become adjacent
    # rows after the vertical strip is rotated for recognition.
    draw.rectangle((356, 190, 368, 202), fill=(20, 20, 20))
    draw.rectangle((392, 190, 404, 202), fill=(20, 20, 20))
    recognition_rows = []

    def run(candidate):
        values = np.asarray(candidate)
        recognition_rows.append(len(_split_ink_lines(values)))
        return [("fragment", 0.95)]

    result = scan_figure_axis_strips(image, [_panel()], ocr_runner=run)
    assert recognition_rows
    assert set(recognition_rows) == {1}
    assert any(
        item["candidate_kind"] == "adjacent_lines"
        and item["text"] == "fragment fragment"
        and item["line_indices"] == [0, 1]
        for item in result["records"]
    )


def test_scanner_runs_all_vertical_specs_before_top_specs_under_small_budget():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((88, 200, 116, 210), fill=(20, 20, 20))
    draw.rectangle((388, 200, 416, 210), fill=(20, 20, 20))
    run, calls = _fake_runner("vertical axis")

    result = scan_figure_axis_strips(
        image,
        [_panel(), _panel()],
        ocr_runner=run,
        max_strips=3,
        max_recognition_calls=30,
    )

    assert result["strip_count"] == 3
    assert result["records"]
    assert all(item["strip_kind"] == "vertical" for item in result["records"])
    assert calls


def test_top_right_horizontal_axis_title_uses_zero_degree_recognition():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((300, 63, 405, 75), fill=(30, 30, 30))
    run, _calls = _fake_runner("top axis title")
    result = scan_figure_axis_strips(image, [_panel()], ocr_runner=run)
    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "top"
        and item["orientation_degrees"] == 0
        for item in result["records"]
    )


def test_non_target_axis_title_is_rejected_by_profile_patterns():
    result = match_target_figure(
        "",
        {},
        {
            "profile_id": "synthetic",
            "target_selection": {
                "y_axis_title_patterns": [r"temperature\s+axis"],
                "allow_axis_title_override": True,
            },
        },
        sided_y_texts={"RIGHT": ["relative signal"]},
    )
    assert result["status"] != "MATCHED"
    assert result.get("target_y_axis_side") is None



def test_panel_ocr_does_not_apply_axis_title_rules_without_override():
    profile = {
        "profile_id": "synthetic",
        "target_selection": {
            "y_axis_title_patterns": [r"target\s+axis"],
            "allow_axis_title_override": False,
        },
    }
    result = match_panel_ocr_evidence(
        [],
        profile,
        sided_y_texts={"LEFT": [], "RIGHT": ["Target axis"]},
    )
    assert result["status"] != "MATCHED"

    profile["target_selection"]["allow_axis_title_override"] = True
    matched = match_panel_ocr_evidence(
        [],
        profile,
        sided_y_texts={"LEFT": [], "RIGHT": ["Target axis"]},
    )
    assert matched["status"] == "MATCHED"
    assert matched["target_y_axis_side"] == "RIGHT"


def test_excluded_caption_is_overridden_only_by_profile_matched_raster_axis():
    profile = {
        "profile_id": "synthetic",
        "target_selection": {
            "caption_exclude_patterns": [r"control\s+experiment"],
            "y_axis_title_patterns": [r"target\s+axis"],
            "exclude_axis_title_patterns": [r"reference\s+axis"],
            "allow_axis_title_override": True,
        },
    }
    axis_hints, match = _match_raster_axis_strip_profile(
        "Control experiment without useful caption evidence.",
        {},
        {"sided_y_texts": {"LEFT": [], "RIGHT": ["Target axis"]}},
        profile,
    )
    assert match["status"] == "MATCHED"
    assert match["target_y_axis_side"] == "RIGHT"
    assert match["reason"] == "AXIS_TITLE_SIDE_MATCH"
    assert axis_hints["y_right"] == ["Target axis"]



def test_scheduler_raster_axis_match_precedes_caption_exclusion_and_persists_side(
    tmp_path, monkeypatch,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({
            "figures": [{
                "figure_id": "Figure-1",
                "caption": "Control experiment with no other caption evidence.",
            }],
        }),
        encoding="utf-8",
    )
    stat = inventory_path.stat()
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-12-19T00:00:00Z",
        artifacts=[InputArtifact(
            path="paper/figure_inventory.json",
            role="figure_inventory",
            size_bytes=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            sha256="test-inventory",
        )],
        input_fingerprint="test-fingerprint",
    )
    profile = {
        "profile_id": "synthetic",
        "target_selection": {
            "caption_exclude_patterns": [r"control\s+experiment"],
            "y_axis_title_patterns": [r"target\s+axis"],
            "exclude_axis_title_patterns": [r"reference\s+axis"],
            "allow_axis_title_override": True,
        },
    }
    scan_calls = []

    def fake_scan(source_paper, figure, *, max_recognition_calls=48):
        scan_calls.append((source_paper, figure, max_recognition_calls))
        return {
            "status": "SCANNED",
            "recognition_count": 2,
            "sided_y_texts": {"LEFT": [], "RIGHT": ["Target axis"]},
        }

    monkeypatch.setattr(scheduler, "_profile_raster_axis_scan", fake_scan)
    overlay_root, _filtered_snapshot, audit = scheduler._task_profile_pre_filter(
        input_root,
        "paper",
        snapshot,
        profile,
    )
    try:
        filtered_inventory = json.loads(
            (overlay_root / "paper" / "figure_inventory.json").read_text(
                encoding="utf-8",
            )
        )
        figure = filtered_inventory["figures"][0]
        assert len(scan_calls) == 1
        assert audit["summary"]["matched_figures"] == 1
        assert figure["profile_match_reason"] == "RASTER_AXIS_TITLE_MATCH"
        assert figure["target_y_axis_side"] == "RIGHT"
        assert figure["axis_hints"]["y_right"] == ["Target axis"]
        assert figure["axis_strip_ocr"]["method"] == "RAPIDOCR_REC_ONLY"
    finally:
        shutil.rmtree(overlay_root, ignore_errors=True)

def test_pipeline_deferred_si_layout_figure_uses_raster_axis_fallback(
    tmp_path, monkeypatch,
):
    paper_dir = tmp_path / "input" / "paper"
    paper_dir.mkdir(parents=True)
    layout_root = tmp_path / "layout-temp"
    layout_root.mkdir()
    image_path = layout_root / "si-figure.png"
    Image.new("RGB", (120, 120), "white").save(image_path)
    import hashlib
    expected_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
    figure = {
        "figure_id": "SI-Figure-1",
        "caption": "Control experiment without target caption evidence.",
        "_layout_image_source": str(image_path),
        "image_asset_status": "PDF_LAYOUT_TEMP_ASSET",
        "image_asset_sha256": expected_hash,
    }
    profile = {
        "profile_id": "synthetic-si-profile",
        "target_selection": {
            "caption_exclude_patterns": ["control experiment"],
            "y_axis_title_patterns": ["target axis"],
            "exclude_axis_title_patterns": ["reference axis"],
            "allow_axis_title_override": True,
        },
    }
    scan_calls = []

    def fake_scan(
        source_paper, source_figure, *, max_recognition_calls=160,
        resolved_image_path=None,
    ):
        scan_calls.append(
            (source_paper, source_figure, max_recognition_calls, resolved_image_path)
        )
        return {
            "status": "SCANNED",
            "recognition_count": 3,
            "sided_y_texts": {"LEFT": [], "RIGHT": ["Target axis"]},
            "records": [{"text": "Target axis", "side": "RIGHT"}],
        }

    monkeypatch.setattr(scheduler, "_profile_raster_axis_scan", fake_scan)
    matches, _eligible, selected = pipeline._semantic_figure_budget_selection(
        [figure],
        profile,
        paper_dir,
        layout_root,
        0,
        deferred_profile_filter=True,
    )
    assert len(scan_calls) == 1
    assert scan_calls[0][0] == paper_dir
    assert scan_calls[0][2] == 320
    assert scan_calls[0][3] == image_path
    assert matches[1]["status"] == "MATCHED"
    assert matches[1]["target_y_axis_side"] == "RIGHT"
    assert selected == set()
    assert figure["profile_match_reason"] == "RASTER_AXIS_TITLE_MATCH"
    assert figure["profile_axis_match_reason"] == "AXIS_TITLE_SIDE_MATCH"
    assert figure["target_y_axis_side"] == "RIGHT"
    assert figure["axis_hints"]["y_right"] == ["Target axis"]
    assert figure["axis_strip_ocr"]["method"] == "RAPIDOCR_REC_ONLY"


def test_pipeline_does_not_repeat_raster_scan_outside_deferred_path(
    tmp_path, monkeypatch,
):
    paper_dir = tmp_path / "input" / "paper"
    paper_dir.mkdir(parents=True)
    image_path = paper_dir / "figure.png"
    Image.new("RGB", (120, 120), "white").save(image_path)
    figure = {
        "figure_id": "Figure-1",
        "caption": "Control experiment.",
        "image_path": "figure.png",
    }
    profile = {
        "profile_id": "synthetic",
        "target_selection": {
            "caption_exclude_patterns": ["control experiment"],
            "y_axis_title_patterns": ["target axis"],
            "allow_axis_title_override": True,
        },
    }
    calls = []
    monkeypatch.setattr(
        scheduler, "_profile_raster_axis_scan",
        lambda *args, **kwargs: calls.append((args, kwargs)) or {
            "recognition_count": 0,
            "sided_y_texts": {"LEFT": [], "RIGHT": ["Target axis"]},
        },
    )
    pipeline._semantic_figure_budget_selection(
        [figure], profile, paper_dir, None, 0, deferred_profile_filter=False,
    )
    assert calls == []


def test_scheduler_marks_deferred_pipeline_call_for_si_layout_filter(
    tmp_path, monkeypatch,
):
    from scientific_figure_data import pipeline as pipeline_module

    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    output_root = tmp_path / "output"
    captured = []

    def fake_process_paper(
        _input_root, _paper_relative, _output_root, options, input_snapshot=None,
    ):
        captured.append(dict(options))
        return {}

    monkeypatch.setattr(pipeline_module, "process_paper", fake_process_paper)
    monkeypatch.setattr(
        scheduler, "_layout_requires_deferred_profile_filter",
        lambda *args, **kwargs: True,
    )
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-12-19T00:00:00Z",
        artifacts=[],
        input_fingerprint="test-fingerprint",
    )
    result = scheduler._process_paper_task(
        str(input_root),
        "paper",
        str(output_root),
        {"task_profile": {"profile_id": "synthetic"}},
        snapshot,
    )
    assert captured[0]["_sfd_deferred_profile_filter"] is True
    assert result["profile_prefilter_audit"]["status"] == (
        "DEFERRED_UNTIL_PDF_LAYOUT_EXTRACTION"
    )


def test_compact_panel_bbox_keeps_right_axis_strip_expansion_in_full_image():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # The plot box ends at x=370; ink at +20% is outside this tight panel bbox.
    for y in range(130, 400, 18):
        draw.rectangle((416, y, 428, y + 8), fill=(220, 25, 35))
    compact_panel = {
        "bbox": [140, 100, 370, 420],
        "plot_box": [0, 0, 230, 320],
        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
    }
    run, calls = _fake_runner("target axis")
    result = scan_figure_axis_strips(image, [compact_panel], ocr_runner=run)
    assert result["status"] == "SCANNED"
    assert result["sided_y_texts"]["RIGHT"]
    assert any(
        item["side"] == "RIGHT" and item["strip_kind"] == "vertical"
        for item in result["records"]
    )
    assert calls


def test_panel_y_axis_patterns_remain_active_when_title_override_is_enabled():
    profile = {
        "profile_id": "synthetic",
        "target_selection": {
            "y_axis_patterns": [r"potential\s+axis"],
            "y_axis_title_patterns": [r"temperature\s+axis"],
            "allow_axis_title_override": True,
        },
    }
    result = match_panel_ocr_evidence("Potential axis", profile)
    assert result["status"] == "MATCHED"
    assert any(
        item.get("field") == "y_axis_patterns"
        for item in result.get("evidence", [])
    )


def test_target_y_axis_side_rejects_calibrated_series_assigned_only_to_opposite_side():
    calibrated_points = [
        {"x": float(index), "y": float(index * 2)}
        for index in range(6)
    ]
    series = {
        "raw_curve": {
            "status": "AVAILABLE",
            "points": calibrated_points,
            "curve_sanity_flags": [],
        },
        "trace_provenance": {
            "y_axis_side": "LEFT",
            "metadata": {
                "target_y_axis_side": "RIGHT",
                "series_axis_assignment": {
                    "status": "ASSIGNED",
                    "selected_side": "LEFT",
                },
            },
        },
    }
    reasons = _profile_panel_gate_reasons([series], {})
    assert "TARGET_Y_AXIS_SIDE_SERIES_MISMATCH" in reasons


def test_layout_defers_pure_main_pdf_for_enabled_raster_axis_title_fallback(
    tmp_path,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    pdf_path = paper_dir / "main.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\\n% test fixture\\n")
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({
            "figures": [{
                "figure_id": "Figure-1",
                "doc_type": "MAIN",
                "caption": "Control experiment without a target-axis label.",
            }],
        }),
        encoding="utf-8",
    )

    artifacts = []
    for path, role in (
        (pdf_path, "main_pdf"),
        (inventory_path, "figure_inventory"),
    ):
        stat = path.stat()
        artifacts.append(InputArtifact(
            path=f"paper/{path.name}",
            role=role,
            size_bytes=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            sha256="test-artifact-hash",
        ))
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-12-20T00:00:00Z",
        artifacts=artifacts,
        input_fingerprint="test-fingerprint",
    )
    options = {"layout_backend": "test-layout"}
    profile = {
        "profile_id": "synthetic-main-only",
        "target_selection": {
            "allow_axis_title_override": True,
            "y_axis_title_patterns": [r"target\s+axis"],
        },
    }

    assert scheduler._layout_requires_deferred_profile_filter(
        input_root, "paper", snapshot, options, profile,
    ) is True

    profile["target_selection"]["allow_axis_title_override"] = False
    assert scheduler._layout_requires_deferred_profile_filter(
        input_root, "paper", snapshot, options, profile,
    ) is False


def test_deferred_raster_ocr_budget_scans_main_figures_before_si(
    tmp_path, monkeypatch,
):
    paper_dir = tmp_path / "input" / "paper"
    paper_dir.mkdir(parents=True)
    (paper_dir / "main.png").write_bytes(b"main raster placeholder")
    (paper_dir / "si.png").write_bytes(b"si raster placeholder")
    figures = [{
        "figure_id": "SI-Figure-1",
        "doc_type": "SI",
        "image_path": "si.png",
        "caption": "Control experiment.",
    }]
    figures.extend({
        "figure_id": f"Figure-{index}",
        "doc_type": "MAIN",
        "image_path": "main.png",
        "caption": "Control experiment.",
    } for index in range(1, 9))
    scan_calls = []

    def fake_scan(
        _source_paper, source_figure, *, max_recognition_calls=320,
        resolved_image_path=None,
    ):
        scan_calls.append((
            source_figure["doc_type"],
            max_recognition_calls,
            resolved_image_path,
        ))
        return {
            "status": "SCANNED",
            "recognition_count": max_recognition_calls,
            "sided_y_texts": {"LEFT": [], "RIGHT": []},
            "records": [],
        }

    monkeypatch.setattr(scheduler, "_profile_raster_axis_scan", fake_scan)
    profile = {
        "profile_id": "synthetic-main-first",
        "target_selection": {
            "allow_axis_title_override": True,
            "y_axis_title_patterns": [r"target\s+axis"],
        },
    }

    pipeline._semantic_figure_budget_selection(
        figures,
        profile,
        paper_dir,
        None,
        0,
        deferred_profile_filter=True,
    )

    assert len(scan_calls) == 8
    assert [item[0] for item in scan_calls] == ["MAIN"] * 8
    assert [item[1] for item in scan_calls] == [320] * 7 + [160]
    assert all(item[2] == paper_dir / "main.png" for item in scan_calls)


def test_axis_strip_scanner_remains_domain_neutral():
    from pathlib import Path
    import ast

    source_path = (
        Path(__file__).resolve().parents[1]
        / "src" / "scientific_figure_data" / "axis_strip_ocr.py"
    )
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    literals = [
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    identifiers = [
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
    ]
    combined = " ".join([*literals, *identifiers]).casefold()
    for forbidden in (
        "ZnSO4", "AZIB", "Coulombic", "PFAS", "AOP", "Ag/AgCl",
        "SCE", "RHE", "XRD", "FTIR", "Raman", "XPS", "GITT",
        "GCD", "current_density", "areal_capacity",
        "electrolyte_concentration", "overpotential", "battery",
        "electrolyte", "reference_electrode", "pH",
    ):
        assert forbidden.casefold() not in combined


def test_deferred_profile_gate_rejects_unmatched_figure_without_layout_temp_root(
    tmp_path, monkeypatch,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    Image.new("RGB", (120, 120), "white").save(paper_dir / "figure.png")
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps({
            "figures": [{
                "figure_id": "Figure-1",
                "doc_type": "MAIN",
                "caption": "Control experiment without target evidence.",
                "image_path": "figure.png",
                "panels": [{
                    "panel_id": "A",
                    "bbox": [0, 0, 120, 120],
                }],
            }],
        }),
        encoding="utf-8",
    )
    profile = {
        "profile_id": "synthetic-deferred-main",
        "target_selection": {
            "caption_exclude_patterns": [r"control\s+experiment"],
            "y_axis_title_patterns": [r"target\s+axis"],
            "allow_axis_title_override": True,
        },
    }
    monkeypatch.setattr(
        scheduler,
        "_profile_raster_axis_scan",
        lambda *args, **kwargs: {
            "status": "NO_TEXT",
            "recognition_count": 0,
            "sided_y_texts": {"LEFT": [], "RIGHT": []},
            "records": [],
        },
    )
    extraction_calls = []
    monkeypatch.setattr(
        pipeline,
        "_extract_panel",
        lambda *args, **kwargs: extraction_calls.append(args) or [],
    )

    result = pipeline.process_paper(
        input_root,
        Path("paper"),
        tmp_path / "output",
        options={
            "task_profile": profile,
            "_sfd_deferred_profile_filter": True,
        },
    )

    assert result["figures"][0]["profile_layout_decision"] == (
        "REJECTED_BY_TASK_PROFILE"
    )
    assert result["panel_count"] == 0
    assert result["series_count"] == 0
    assert not any(
        str(item.get("status") or "").upper() == "READY"
        for item in result["series"]
    )
    assert extraction_calls == []


def test_panel_local_vertical_strip_ignores_adjacent_panel_border():
    image = Image.new("RGB", (540, 360), "white")
    draw = ImageDraw.Draw(image)
    # The first panel's axis title lies inside its crop. Its neighbour's
    # high-contrast frame sits immediately outside that crop's right edge.
    draw.rectangle((220, 160, 240, 180), fill=(20, 20, 20))
    draw.line((251, 20, 251, 340), fill=(255, 0, 255), width=1)
    panels = [
        {
            "bbox": [20, 20, 250, 340],
            "plot_box": [30, 60, 210, 260],
            "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
        },
        {
            "bbox": [250, 20, 520, 340],
            "plot_box": [30, 60, 210, 260],
            "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
        },
    ]
    calls = []

    def run(candidate):
        values = np.asarray(candidate)
        has_neighbor_frame = bool(np.any(
            (values[:, :, 0] > 200)
            & (values[:, :, 1] < 80)
            & (values[:, :, 2] > 200)
        ))
        calls.append(has_neighbor_frame)
        return [("neighbor frame" if has_neighbor_frame else "target axis", 0.99)]

    result = scan_figure_axis_strips(image, panels, ocr_runner=run)
    first_panel_local = [
        item for item in result["records"]
        if item["panel_index"] == 0
        and item["strip_tier"] == "TIER_1_PANEL_LOCAL"
    ]
    assert first_panel_local
    assert any(item["text"] == "target axis" for item in first_panel_local)
    assert not any(item["text"] == "neighbor frame" for item in first_panel_local)
    assert calls


def test_full_image_vertical_strip_recovers_title_outside_panel_bbox():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # The title is just beyond the compact panel's right boundary, but remains
    # within the expanded full-image strip of the same plot box.
    draw.rectangle((416, 190, 428, 202), fill=(20, 20, 20))
    compact_panel = {
        "bbox": [140, 100, 370, 420],
        "plot_box": [0, 0, 230, 320],
        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
    }
    run, calls = _fake_runner("target axis")
    result = scan_figure_axis_strips(image, [compact_panel], ocr_runner=run)
    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "vertical"
        and item["strip_tier"] == "TIER_2_FULL_IMAGE"
        and item["text"] == "target axis"
        for item in result["records"]
    )
    assert calls


def test_identical_panel_local_and_full_image_strips_are_deduplicated_before_ocr():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((400, 190, 405, 225), fill=(20, 20, 20))
    run, calls = _fake_runner("target axis")
    result = scan_figure_axis_strips(
        image, [_panel()], ocr_runner=run,
    )

    # Tier-2 duplicates are removed, while the two distinct horizontal
    # mid-side strips remain scheduled after the original top strips.
    assert result["strip_count"] == 6
    assert len(calls) == 3
    assert {
        item["strip_tier"] for item in result["records"]
    } == {"TIER_1_PANEL_LOCAL", "TIER_3_MID_PANEL_LOCAL"}



def test_panel_local_vertical_strips_cover_entire_panel_height():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # This mark is above the old plot-box minus 15% crop, but inside the panel.
    draw.rectangle((78, 18, 90, 31), fill=(20, 20, 20))
    run, _calls = _fake_runner("upper axis title")
    result = scan_figure_axis_strips(image, [_panel()], ocr_runner=run)

    assert any(
        item["side"] == "LEFT"
        and item["strip_kind"] == "vertical"
        and item["strip_tier"] == "TIER_1_PANEL_LOCAL"
        and item["text"] == "upper axis title"
        for item in result["records"]
    )


def test_full_image_vertical_strips_extend_35_percent_past_panel_bbox():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # The title starts 40 px below the panel bbox and is still in the 35%-expanded
    # full-image strip (112 px for this plot-box height).
    draw.rectangle((416, 458, 428, 472), fill=(20, 20, 20))
    compact_panel = {
        "bbox": [140, 100, 370, 420],
        "plot_box": [0, 0, 230, 320],
        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
    }
    run, _calls = _fake_runner("extended axis title")
    result = scan_figure_axis_strips(image, [compact_panel], ocr_runner=run)

    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "vertical"
        and item["strip_tier"] == "TIER_2_FULL_IMAGE"
        and item["text"] == "extended axis title"
        for item in result["records"]
    )


def test_panel_mid_right_horizontal_strip_keeps_zero_degree_orientation_distinct():
    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # The panel plot box fills its panel, so the mid-right crop shares exact
    # coordinates with the Tier-1 right crop but has a different rotation set.
    draw.rectangle((352, 248, 366, 259), fill=(20, 20, 20))
    full_panel = {
        "bbox": [140, 100, 370, 420],
        "plot_box": [0, 0, 230, 320],
        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
    }
    run, _calls = _fake_runner("horizontal side title")
    result = scan_figure_axis_strips(image, [full_panel], ocr_runner=run)

    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "vertical"
        and item["strip_tier"] == "TIER_1_PANEL_LOCAL"
        for item in result["records"]
    )
    assert any(
        item["side"] == "RIGHT"
        and item["strip_kind"] == "mid"
        and item["strip_tier"] == "TIER_3_MID_PANEL_LOCAL"
        and item["orientation_degrees"] == 0
        and item["text"] == "horizontal side title"
        for item in result["records"]
    )
