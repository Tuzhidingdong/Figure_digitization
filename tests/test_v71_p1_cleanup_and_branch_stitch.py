from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data.axis_text import extract_axis_labels
from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.legend_mask import extract_panel_legend_entries
from scientific_figure_data.models import SeriesPoint, SeriesRecord
from scientific_figure_data.profiles import load_task_profile
from scientific_figure_data.pipeline import (
    _backfill_panel_y_axis_fields,
    _panel_axis_title_from_match,
    _panel_scoped_sided_y_texts,
    _extract_panel,
    _stitch_calibrated_branch_series,
    _supplement_panel_y_axis_from_vertical_strips,
)


def _legend_candidate(
    tmp_path: Path,
    label: str,
    *,
    profile_exclude_patterns: list[str] | None = None,
) -> list[dict]:
    image_path = tmp_path / "legend-filter.png"
    image = Image.new("RGB", (260, 100), "white")
    ImageDraw.Draw(image).rectangle((12, 35, 28, 42), fill=(25, 25, 25))
    image.save(image_path)
    return extract_panel_legend_entries(
        image_path,
        (5, 5, 250, 90),
        [],
        {
            "candidates": [{
                "text": label,
                "box": [35, 30, 240, 50],
                "swatch": {"box": [12, 35, 28, 42]},
            }],
            "profile_exclude_patterns": profile_exclude_patterns or [],
        },
    )


@pytest.mark.parametrize(
    "label",
    [
        "current density: 5 A/g",
        "Average 99.4%",
        "Average 98.9%",
        "Average 99%",
        "Average 98.7%",
        "avg. 97.2%",
        "mean 95.1%",
        "median 94.0%",
        "std. 1.2%",
        "sd 0.4%",
        "10 min Average CE: 97.85%",
        "Cycle number (n)",
        "Voltage (V)",
        "0.5 A g{1",
        "0.5Ag",
        "1Ag1",
        "0.2 A g1",
        "3000 mA g{1",
        "Capacitance (mAh g-1)",
    ],
)
def test_legend_filter_rejects_numeric_annotations_and_axis_titles(tmp_path, label):
    profile_patterns = None
    if label in {
        "0.5 A g{1", "0.5Ag", "1Ag1", "0.2 A g1", "3000 mA g{1",
    }:
        profile_patterns = load_task_profile("example_azib_ce")[
            "target_selection"
        ]["legend_exclude_patterns"]
    assert _legend_candidate(
        tmp_path, label, profile_exclude_patterns=profile_patterns,
    ) == []


@pytest.mark.parametrize(
    "label",
    [
        "Bare Zn",
        "BE",
        "BE+BT",
        "IHF/Zn",
        "AS-IHF/Zn",
        "Sample (Zn/Cu)",
        "GP/Zn",
        "SCZ",
        "75% PEGDME",
        "K, Fe-ZMO",
        "0.5 M",
        "5 wt%",
        "1 mA cm⁻²",
    ],
)
def test_legend_filter_preserves_sample_names_and_compact_conditions(tmp_path, label):
    assert len(_legend_candidate(tmp_path, label)) == 1


def _series_record(
    series_id: str,
    points: list[tuple[float, float]],
    *,
    color: tuple[int, int, int] = (100, 20, 20),
    label: str | None = None,
) -> SeriesRecord:
    x_calibration = {
        "axis": "x",
        "unit": "s",
        "slope": 1.0,
        "intercept": 0.0,
        "anchors": [{"pixel": 0.0, "value": 0.0}, {"pixel": 10.0, "value": 10.0}],
        "rmse": 0.0,
        "status": "CALIBRATED_NUMERIC",
    }
    y_calibration = {
        "axis": "y",
        "unit": "%",
        "slope": -1.0,
        "intercept": 100.0,
        "anchors": [{"pixel": 0.0, "value": 100.0}, {"pixel": 10.0, "value": 0.0}],
        "rmse": 0.0,
        "status": "CALIBRATED_NUMERIC",
    }
    return SeriesRecord(
        series_id=series_id,
        paper_id="paper",
        figure_id="figure",
        panel_id="panel-a",
        technique=None,
        domain=None,
        label=label,
        x_label="time",
        y_label="signal",
        x_unit="s",
        y_unit="%",
        y_axis_side="LEFT",
        points=[
            SeriesPoint(point_index=index, x=x, y=y)
            for index, (x, y) in enumerate(points)
        ],
        metadata={
            "x_calibration": x_calibration,
            "y_calibration": y_calibration,
            "y_axis_calibrations": {"LEFT": y_calibration},
            "color_detection": {"color_rgb": list(color)},
            "plot_box_pixels": [0, 0, 10, 10],
        },
    )


def test_x_axis_sequence_label_below_plot_never_becomes_y_unit():
    ocr_rows = [{
        "text": "Cycle number (n)",
        "confidence": 0.99,
        "polygon": [[80, 108], [120, 108], [120, 116], [80, 116]],
    }]
    evidence = extract_axis_labels(ocr_rows, (20, 20, 180, 100))
    assert evidence.get("x_label") == "Cycle number (n)"
    assert evidence.get("y_left_label") is None
    assert evidence.get("y_right_label") is None

    record = _series_record("plain-series", [(0, 10), (1, 11)])
    record.y_label = None
    record.y_unit = None
    record.metadata["axis_calibration"] = {}
    _backfill_panel_y_axis_fields(record, "Cycle number (n)")
    assert record.y_label is None
    assert record.y_unit is None
    assert record.metadata["axis_calibration"] == {}


def test_prepopulated_x_sequence_title_cannot_become_y_unit():
    class EmptyContext:
        def search(self, kind, text=""):
            return []

    definition = {
        "series_id": "sequence-axis-series",
        "x_label": "Time / s",
        "y_label": "Cycle number (n)",
        "plot_box": [20, 20, 180, 120],
        "pixel_points": [[20, 120], [100, 70], [180, 20]],
        "x_axis_anchors": [
            {"pixel": 20, "value": 0},
            {"pixel": 180, "value": 100},
        ],
        "y_axis_anchors": [
            {"pixel": 120, "value": 0},
            {"pixel": 20, "value": 100},
        ],
    }
    records = _extract_panel(
        None,
        "paper-sequence-axis",
        "Figure1",
        "a",
        {},
        {},
        {"figures": {"Figure1": {"panels": {"a": {"series": [definition]}}}}},
        EmptyContext(),
        1,
    )
    assert len(records) == 1
    assert records[0].y_unit is None
    assert records[0].y_label is None


def test_panel_local_ocr_excludes_text_below_plot_bottom():
    below_plot = [{
        "text": "Cycle number (n)",
        "bbox": [3, 110, 45, 120],
    }]
    sided, _source = _panel_scoped_sided_y_texts(
        {}, {}, 1, 1, below_plot, 200, (30, 20, 170, 100),
    )
    assert sided is None


def test_panel_axis_title_prefers_unique_candidate_with_explicit_unit():
    match = {
        "positive_match": True,
        "target_y_axis_side": "LEFT",
        "evidence": [{"field": "y_axis_patterns"}],
    }
    profile = {
        "target_selection": {"y_axis_patterns": [r"Efficiency"]},
    }
    assert _panel_axis_title_from_match(
        {"LEFT": ["Efficiency", "Efficiency (%)"], "RIGHT": []},
        match,
        profile,
    ) == "Efficiency (%)"


def test_panel_axis_title_fails_closed_on_conflicting_units():
    match = {
        "positive_match": True,
        "target_y_axis_side": "LEFT",
        "evidence": [{"field": "y_axis_patterns"}],
    }
    profile = {
        "target_selection": {"y_axis_patterns": [r"Efficiency"]},
    }
    assert _panel_axis_title_from_match(
        {"LEFT": ["Efficiency (%)", "Efficiency (mV)"], "RIGHT": []},
        match,
        profile,
    ) is None


def test_panel_vertical_strip_fallback_backfills_only_current_panel(tmp_path):
    crop = tmp_path / "panel.png"
    Image.new("RGB", (200, 160), "white").save(crop)
    current_panel = _series_record("current-panel-series", [(0, 10), (1, 11)])
    current_panel.y_label = None
    current_panel.y_unit = None
    current_panel.metadata["axis_calibration"] = {}
    opposite_axis = _series_record("opposite-axis-series", [(0, 15), (1, 16)])
    opposite_axis.y_axis_side = "RIGHT"
    opposite_axis.y_label = None
    opposite_axis.y_unit = None
    opposite_axis.metadata["axis_calibration"] = {}
    sibling_panel = _series_record("sibling-panel-series", [(0, 20), (1, 21)])
    sibling_panel.y_label = None
    sibling_panel.y_unit = None
    sibling_panel.metadata["axis_calibration"] = {}

    captured = {}

    def fake_scanner(image, **kwargs):
        captured["image"] = image
        captured.update(kwargs)
        return {
            "status": "SCANNED",
            "recognition_count": 7,
            "sided_y_texts": {"LEFT": ["Efficiency (%)"], "RIGHT": []},
        }

    result = _supplement_panel_y_axis_from_vertical_strips(
        crop,
        [current_panel, opposite_axis],
        {},
        {},
        scanner=fake_scanner,
    )
    assert result["status"] == "BACKFILLED"
    assert captured["max_strips"] == 2
    assert captured["max_recognition_calls"] == 24
    assert captured["panels"][0]["bbox"] == [0, 0, 200, 160]
    assert current_panel.y_label == "Efficiency"
    assert current_panel.y_unit == "%"
    assert current_panel.metadata["y_label"] == "Efficiency"
    assert current_panel.metadata["axis_calibration"]["y"]["unit"] == "%"
    assert current_panel.metadata["panel_target_y_axis_title_evidence"]["text"] == (
        "Efficiency (%)"
    )
    assert opposite_axis.y_label is None
    assert opposite_axis.y_unit is None
    assert sibling_panel.y_label is None
    assert sibling_panel.y_unit is None


def test_panel_vertical_strip_fallback_keeps_non_target_axis_for_export_gate(tmp_path):
    crop = tmp_path / "panel.png"
    Image.new("RGB", (200, 160), "white").save(crop)
    record = _series_record("voltage-panel-series", [(0, 10), (1, 11)])
    record.y_label = None
    record.y_unit = None

    def fake_scanner(_image, **_kwargs):
        return {
            "status": "SCANNED",
            "recognition_count": 3,
            "sided_y_texts": {"LEFT": ["Voltage (mV)"], "RIGHT": []},
        }

    result = _supplement_panel_y_axis_from_vertical_strips(
        crop, [record], {}, {}, scanner=fake_scanner,
    )
    assert result["status"] == "BACKFILLED"
    assert record.y_label == "Voltage"
    assert record.y_unit == "mV"


def test_same_parent_smooth_calibrated_branches_merge_without_new_points():
    branches = [
        _series_record("family_branch_01", [(0, 10), (1, 11), (2, 12)]),
        _series_record("family_branch_02", [(3, 12.5), (4, 13), (5, 13.5)]),
        _series_record("family_branch_03", [(6, 14), (7, 15), (8, 16)]),
    ]
    original_points = [
        point for branch in branches for point in branch.points
    ]
    original_ids = {id(point) for point in original_points}

    merged = _stitch_calibrated_branch_series(branches)

    assert len(merged) == 1
    assert len(merged[0].points) == len(original_points)
    assert {id(point) for point in merged[0].points} == original_ids
    assert [point.point_index for point in merged[0].points] == list(
        range(len(original_points))
    )
    assert merged[0].metadata["trace_provenance"]["merged_branch_ids"] == [
        "family_branch_01", "family_branch_02", "family_branch_03",
    ]
    assert merged[0].metadata["branch_stitch"]["point_count_before"] == len(
        original_points
    )
    assert merged[0].metadata["branch_stitch"]["point_count_after"] == len(
        original_points
    )
    assert merged[0].metadata["branch_stitch"]["interpolated_point_count"] == 0


@pytest.mark.parametrize(
    "branches",
    [
        [
            ("parent-a_branch_01", [(0, 10), (1, 11), (2, 12)], (100, 20, 20)),
            ("parent-b_branch_02", [(3, 12.5), (4, 13), (5, 13.5)], (100, 20, 20)),
        ],
        [
            ("family_branch_01", [(0, 10), (1, 11), (2, 12)], (100, 20, 20)),
            ("family_branch_02", [(3, 40), (4, 41), (5, 42)], (100, 20, 20)),
        ],
        [
            ("family_branch_01", [(0, 10), (1, 11), (2, 12)], (100, 20, 20)),
            ("family_branch_02", [(3, 12.5), (4, 13), (5, 13.5)], (20, 100, 20)),
        ],
        [
            ("family_branch_01", [(0, 10), (1, 11), (2, 12)], (100, 20, 20)),
            ("family_branch_02", [(1.5, 12.5), (4, 13), (5, 13.5)], (100, 20, 20)),
        ],
    ],
)
def test_branch_stitch_refuses_different_parent_colour_or_large_y_jump(branches):
    records = [
        _series_record(series_id, points, color=color)
        for series_id, points, color in branches
    ]
    result = _stitch_calibrated_branch_series(records)
    assert len(result) == 2
    assert [len(item.points) for item in result] == [3, 3]


def test_branch_stitch_requires_matching_y_axis_side():
    left = _series_record("family_branch_01", [(0, 10), (1, 11), (2, 12)])
    right = _series_record("family_branch_02", [(3, 12.5), (4, 13), (5, 13.5)])
    right.y_axis_side = "RIGHT"
    right.metadata["y_axis_calibrations"] = {
        "RIGHT": right.metadata["y_axis_calibrations"]["LEFT"],
    }
    result = _stitch_calibrated_branch_series([left, right])
    assert len(result) == 2


@pytest.mark.parametrize(
    "panel_text",
    [
        "Cell configuration: N/P",
        "Cell configuration: AS-IHF/Zn",
    ],
)
def test_cell_configuration_ignores_ratio_and_bound_slash_legend(panel_text):
    slots = [{
        "name": "cell_configuration",
        "regex": (
            r"Cell configuration\s*[:=]\s*"
            r"(?P<value>[A-Za-z0-9/+_-]+)"
        ),
        "inheritance_scope": "panel",
    }]
    bound = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": "",
            "PANEL": panel_text,
            "SERIES": "AS-IHF/Zn" if "AS-IHF/Zn" in panel_text else "",
        },
    )["cell_configuration"]
    assert bound["status"] == "NOT_REPORTED"
    assert bound["value"] is None



@pytest.mark.parametrize(
    ("panel_text", "panel_legend", "expected_status", "expected_value"),
    [
        ("Cell configuration: AS-IHF/Zn", "AS-IHF/Zn\nOther sample", "NOT_REPORTED", None),
        ("Cell configuration: Zn/Cu", "AS-IHF/Zn\nOther sample", "REPORTED", "Zn/Cu"),
        ("Cell configuration: Zn//Zn", "AS-IHF/Zn\nOther sample", "REPORTED", "Zn//Zn"),
    ],
)
def test_cell_configuration_uses_all_panel_legends_without_slash_name_regression(
    panel_text, panel_legend, expected_status, expected_value,
):
    bound = bind_conditions(
        [{
            "name": "cell_configuration",
            "regex": (
                r"Cell configuration\s*[:=]\s*"
                r"(?P<value>[A-Za-z0-9/+_-]+)"
            ),
            "inheritance_scope": "panel",
        }],
        {
            "PAPER": "",
            "FIGURE": "",
            "PANEL": panel_text,
            "PANEL_OCR": "",
            "PANEL_LEGEND": panel_legend,
            "SERIES": "Different series",
        },
    )["cell_configuration"]
    assert bound["status"] == expected_status
    assert bound["value"] == expected_value

def test_cell_configuration_keeps_unbound_generic_value():
    bound = bind_conditions(
        [{
            "name": "cell_configuration",
            "regex": (
                r"Cell configuration\s*[:=]\s*"
                r"(?P<value>[A-Za-z0-9/+_-]+)"
            ),
            "inheritance_scope": "panel",
        }],
        {
            "PAPER": "",
            "FIGURE": "",
            "PANEL": "Cell configuration: type-a",
            "SERIES": "",
        },
    )["cell_configuration"]
    assert bound["status"] == "REPORTED"
    assert bound["value"] == "type-a"

def test_cell_configuration_preserves_mixed_case_multi_letter_configuration():
    slots = [{
        "name": "cell_configuration",
        "regex": (
            r"Cell configuration\s*[:=]\s*"
            r"(?P<value>[A-Za-z0-9/+_-]+)"
        ),
        "inheritance_scope": "panel",
    }]

    def bind(panel_text):
        return bind_conditions(
            slots,
            {
                "PAPER": "",
                "FIGURE": "",
                "PANEL": panel_text,
                "SERIES": "",
            },
        )["cell_configuration"]

    reported = bind("Cell configuration: Aa/Bb")
    assert reported["status"] == "REPORTED"
    assert reported["value"] == "Aa/Bb"

    filtered = bind("Cell configuration: N/P")
    assert filtered["status"] == "NOT_REPORTED"
    assert filtered["value"] is None

