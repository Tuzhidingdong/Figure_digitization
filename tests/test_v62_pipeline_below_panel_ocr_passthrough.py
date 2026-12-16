from __future__ import annotations

import copy

import pytest

from scientific_figure_data import pipeline
from scientific_figure_data.axis_text import extract_numeric_axis_anchors


PANEL_BBOX = (100.0, 200.0, 300.0, 300.0)
PLOT_BOX = (0.0, 0.0, 200.0, 100.0)


def _ocr_row(text: str, center_x: float, center_y: float) -> dict:
    return {
        "text": text,
        "confidence": 0.99,
        "polygon": [
            [center_x - 3.0, center_y - 4.0],
            [center_x + 3.0, center_y - 4.0],
            [center_x + 3.0, center_y + 4.0],
            [center_x - 3.0, center_y + 4.0],
        ],
    }


def _linear_tick_rows(absolute_y: float) -> list[dict]:
    return [
        _ocr_row(str(value), 100.0 + pixel, absolute_y)
        for value, pixel in zip((0, 100, 200, 300), (20.0, 75.0, 130.0, 185.0))
    ]


@pytest.mark.parametrize("below_offset", [5.0, 40.0])
def test_below_panel_ocr_recovers_linear_x_axis_without_profile_pollution(
    below_offset: float,
) -> None:
    profile_ocr_evidence = [_ocr_row("panel heading", 180.0, 250.0)]
    original_profile_rows = copy.deepcopy(profile_ocr_evidence)
    full_figure_ocr = profile_ocr_evidence + _linear_tick_rows(
        PANEL_BBOX[3] + below_offset
    )

    below_rows = pipeline._collect_below_panel_axis_ocr_rows(
        full_figure_ocr, PANEL_BBOX, sibling_bboxes=[]
    )
    axis_ocr_evidence = [*profile_ocr_evidence, *below_rows]

    assert len(below_rows) == 4
    assert profile_ocr_evidence == original_profile_rows
    assert all(row["text"] != "panel heading" for row in below_rows)
    local_centres = [
        sum(point[1] for point in row["polygon"]) / len(row["polygon"])
        for row in below_rows
    ]
    assert local_centres == pytest.approx([100.0 + below_offset] * 4)

    fallback = pipeline._extract_below_panel_x_axis_evidence(
        axis_ocr_evidence,
        PLOT_BOX,
        [],
    )
    assert fallback is not None
    assert [anchor["value"] for anchor in fallback["x_anchors"]] == [
        0.0, 100.0, 200.0, 300.0
    ]
    assert len(fallback["x_anchors"]) >= 3


def test_below_panel_ocr_is_clipped_at_lower_sibling_midpoint() -> None:
    lower_sibling = (150.0, 330.0, 250.0, 430.0)
    below_midpoint_row = _ocr_row("100", 200.0, 320.0)

    localized = pipeline._collect_below_panel_axis_ocr_rows(
        [below_midpoint_row],
        PANEL_BBOX,
        sibling_bboxes=[lower_sibling],
    )

    # The sibling overlaps 100% of the narrower width. Its midpoint is y=315;
    # OCR below that boundary must not be exposed to the upper panel.
    assert localized == []


def test_existing_panel_x_calibration_skips_below_panel_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    panel_ticks = [
        _ocr_row(str(value), pixel, 94.0)
        for value, pixel in zip((0, 100, 200, 300), (20.0, 75.0, 130.0, 185.0))
    ]
    baseline = extract_numeric_axis_anchors(panel_ticks, PLOT_BOX)
    baseline_x_anchors = copy.deepcopy(baseline["x_anchors"])
    assert len(baseline_x_anchors) >= 3

    calls = []

    def unexpected_extraction(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("below-panel fallback must not run for a calibrated X axis")

    monkeypatch.setattr(pipeline, "extract_numeric_axis_anchors", unexpected_extraction)
    fallback = pipeline._extract_below_panel_x_axis_evidence(
        [*panel_ticks, *_linear_tick_rows(PANEL_BBOX[3] + 40.0)],
        PLOT_BOX,
        baseline_x_anchors,
    )

    assert fallback is None
    assert calls == []
    assert baseline["x_anchors"] == baseline_x_anchors
