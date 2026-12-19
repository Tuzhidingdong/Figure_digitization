from __future__ import annotations

import json
import shutil

import numpy as np
from PIL import Image, ImageDraw

from scientific_figure_data.models import InputArtifact, PaperSnapshot
from scientific_figure_data import scheduler

from scientific_figure_data.axis_strip_ocr import (
    _line_variants,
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


def test_adjacent_folded_lines_are_also_recognized_as_one_candidate():
    strip = np.full((90, 160, 3), 255, dtype=np.uint8)
    strip[8:20, 10:80] = 0
    strip[48:60, 20:100] = 0
    variants = _line_variants(strip)
    joined = [item for item in variants if item[1] == "adjacent_lines"]
    assert joined
    assert joined[0][2] == (0, 1)

    image = Image.new("RGB", (520, 520), "white")
    draw = ImageDraw.Draw(image)
    # Two separated text rows across the outer right strip become adjacent
    # rows after the vertical strip is rotated for recognition.
    draw.rectangle((356, 190, 368, 202), fill=(20, 20, 20))
    draw.rectangle((392, 190, 404, 202), fill=(20, 20, 20))
    recognition_calls = {"count": 0}

    def run(candidate):
        recognition_calls["count"] += 1
        text = "folded axis title" if recognition_calls["count"] == 3 else "fragment"
        return [(text, 0.95)]

    result = scan_figure_axis_strips(image, [_panel()], ocr_runner=run)
    assert any(
        item["candidate_kind"] == "adjacent_lines"
        and item["text"] == "folded axis title"
        for item in result["records"]
    )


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
