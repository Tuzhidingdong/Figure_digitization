from __future__ import annotations

from copy import deepcopy

from scientific_figure_data.axis_text import extract_numeric_axis_anchors
from scientific_figure_data.pipeline import (
    _collect_below_panel_axis_ocr_rows,
    _extract_below_panel_x_axis_evidence,
    _sibling_panel_axis_boundary_bboxes,
)
from scientific_figure_data.profiles import match_panel_ocr_evidence


def _ocr_row(text: str, center_x: float, center_y: float) -> dict:
    half_width = max(2.5, len(text) * 1.5)
    half_height = 3.0
    return {
        "text": text,
        "confidence": 0.99,
        "polygon": [
            [center_x - half_width, center_y - half_height],
            [center_x + half_width, center_y - half_height],
            [center_x + half_width, center_y + half_height],
            [center_x - half_width, center_y + half_height],
        ],
    }


def _numeric_tick_rows(center_y: float, *, x_offset: float = 10.0) -> list[dict]:
    return [
        _ocr_row(str(value), x_offset + center, center_y)
        for value, center in enumerate((20.0, 40.0, 60.0, 80.0))
    ]


def _x_values(result: dict) -> list[float]:
    return [float(anchor["value"]) for anchor in result["x_anchors"]]


def test_flush_sibling_crop_uses_plot_frame_cap_and_calibrates_only_upper_ticks() -> None:
    panel_bbox = [10.0, 20.0, 110.0, 120.0]
    source_panel = {"bbox": panel_bbox}
    lower_panel = {
        "bbox": [10.0, 120.0, 110.0, 250.0],
        "plot_frame_bbox_pixels": [10.0, 180.0, 110.0, 240.0],
    }
    sibling_bboxes, plot_frame_bboxes = _sibling_panel_axis_boundary_bboxes(
        [source_panel, lower_panel], source_panel,
    )
    assert sibling_bboxes == [lower_panel["plot_frame_bbox_pixels"]]
    assert plot_frame_bboxes == [lower_panel["plot_frame_bbox_pixels"]]

    figure_rows = _numeric_tick_rows(135.0) + [
        _ocr_row("999", 70.0, 190.0),
    ]
    original_rows = deepcopy(figure_rows)
    localized = _collect_below_panel_axis_ocr_rows(
        figure_rows,
        panel_bbox,
        sibling_bboxes,
        plot_frame_sibling_bboxes=plot_frame_bboxes,
    )

    assert [row["text"] for row in localized] == ["0", "1", "2", "3"]
    assert figure_rows == original_rows
    # The X-axis detector's monotonic/RMSE/nearest-row gates still arbitrate
    # the forwarded candidates; the lower panel's in-frame number is absent.
    calibrated = extract_numeric_axis_anchors(
        localized, (10.0, 10.0, 90.0, 70.0),
    )
    assert _x_values(calibrated) == [0.0, 1.0, 2.0, 3.0]
    assert len(calibrated["x_anchors"]) == 4


def test_no_sibling_uses_bounded_window_and_keeps_axis_ocr_out_of_profile_evidence() -> None:
    panel_bbox = [10.0, 20.0, 110.0, 90.0]
    source_panel = {"bbox": panel_bbox}
    sibling_bboxes, plot_frame_bboxes = _sibling_panel_axis_boundary_bboxes(
        [source_panel], source_panel,
    )
    assert sibling_bboxes == []
    assert plot_frame_bboxes == []

    # The tick row sits 60% of the crop height below its bottom boundary.
    figure_rows = _numeric_tick_rows(132.0)
    original_rows = deepcopy(figure_rows)
    panel_ocr_evidence: list[dict] = []
    below_panel_axis_ocr = _collect_below_panel_axis_ocr_rows(
        figure_rows, panel_bbox, [],
    )
    axis_ocr_evidence = [*panel_ocr_evidence, *below_panel_axis_ocr]

    assert len(below_panel_axis_ocr) == 4
    assert figure_rows == original_rows
    assert panel_ocr_evidence == []

    calibrated = extract_numeric_axis_anchors(
        axis_ocr_evidence, (10.0, 10.0, 90.0, 70.0),
    )
    assert _x_values(calibrated) == [0.0, 1.0, 2.0, 3.0]

    # A profile rule that would match the numeric tick "1" must not see the
    # axis-only channel: the pipeline computes profile evidence from the
    # untouched panel_ocr_evidence, not axis_ocr_evidence.
    profile = {
        "profile_id": "axis-evidence-is-not-panel-evidence",
        "target_selection": {"x_axis_patterns": ["1"]},
    }
    panel_profile_match = match_panel_ocr_evidence(
        [row["text"] for row in panel_ocr_evidence], profile,
    )
    axis_only_match = match_panel_ocr_evidence(
        [row["text"] for row in below_panel_axis_ocr], profile,
    )
    assert panel_profile_match["positive_match"] is False
    assert axis_only_match["positive_match"] is True


def test_existing_x_axis_calibration_short_circuits_below_panel_fallback() -> None:
    plot_box = (10.0, 10.0, 90.0, 70.0)
    panel_ocr_evidence = _numeric_tick_rows(72.0, x_offset=0.0)
    existing = extract_numeric_axis_anchors(panel_ocr_evidence, plot_box)

    assert _x_values(existing) == [0.0, 1.0, 2.0, 3.0]
    assert len(existing["x_anchors"]) == 4

    below_panel_rows = _numeric_tick_rows(112.0, x_offset=0.0)
    retry = _extract_below_panel_x_axis_evidence(
        [*panel_ocr_evidence, *below_panel_rows],
        plot_box,
        existing["x_anchors"],
    )
    assert retry is None
