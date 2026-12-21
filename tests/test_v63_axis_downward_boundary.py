from __future__ import annotations

import pytest

from scientific_figure_data.axis_text import extract_numeric_axis_anchors


PLOT_BOX = (100.0, 100.0, 500.0, 300.0)


def _ocr_number(
    text: str,
    center_x: float,
    center_y: float,
    confidence: float = 0.99,
) -> dict:
    half_width, half_height = 4.0, 2.0
    return {
        "text": text,
        "confidence": confidence,
        "polygon": [
            [center_x - half_width, center_y - half_height],
            [center_x + half_width, center_y - half_height],
            [center_x + half_width, center_y + half_height],
            [center_x - half_width, center_y + half_height],
        ],
    }


@pytest.mark.parametrize(
    ("row_y", "expected_fallback"),
    [
        pytest.param(
            PLOT_BOX[3] + max(8.0, (PLOT_BOX[3] - PLOT_BOX[1]) * 0.22) - 1.5,
            None,
            id="inside-normal-band-edge",
        ),
        pytest.param(
            PLOT_BOX[3] + max(8.0, (PLOT_BOX[3] - PLOT_BOX[1]) * 0.22) + 1.1,
            "band_fallback",
            id="1.1px-beyond-normal-band",
        ),
        pytest.param(
            PLOT_BOX[3] + 0.65 * (PLOT_BOX[3] - PLOT_BOX[1]),
            "downward_band_fallback",
            id="65-percent-below-plot",
        ),
    ],
)
def test_x_tick_rows_are_recovered_without_a_downward_band_seam(
    row_y: float,
    expected_fallback: str | None,
):
    values = (0, 25, 50, 75, 100)
    positions = (125.0, 210.0, 295.0, 380.0, 465.0)
    rows = [
        _ocr_number(str(value), x, row_y)
        for value, x in zip(values, positions)
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 25.0, 50.0, 75.0, 100.0,
    ], extracted["diagnostics"]
    assert [item["pixel"] for item in extracted["x_anchors"]] == list(positions)
    assert [item["pixel_y"] for item in extracted["x_evidence"]] == [
        row_y, row_y, row_y, row_y, row_y,
    ]

    diagnostics = extracted["diagnostics"]["x"]
    if expected_fallback == "band_fallback":
        fallback = diagnostics["band_fallback"]
        assert fallback["applied"] is True
        assert fallback["accepted"] is True
        assert fallback["lower_y"] == (
            PLOT_BOX[3] + max(8.0, (PLOT_BOX[3] - PLOT_BOX[1]) * 0.40)
        )
        assert "downward_band_fallback" not in diagnostics
    elif expected_fallback == "downward_band_fallback":
        fallback = diagnostics["downward_band_fallback"]
        assert fallback["applied"] is True
        assert fallback["accepted"] is True
        assert fallback["lower_y"] == PLOT_BOX[3]
        assert fallback["selected_row_y"] == row_y
        assert fallback["selected_count"] == 5
        assert "band_fallback" not in diagnostics
    else:
        # A row in the normal narrow band must retain normal-path priority.
        assert "band_fallback" not in diagnostics
        assert "downward_band_fallback" not in diagnostics


def test_downward_band_rejects_two_numeric_noise_anchors_in_expanded_range():
    row_y = PLOT_BOX[3] + 0.65 * (PLOT_BOX[3] - PLOT_BOX[1])
    rows = [
        _ocr_number("2024", 150.0, row_y),
        _ocr_number("3", 450.0, row_y),
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["downward_band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is False
    assert fallback["reason"] == "FEWER_THAN_THREE_LINEAR_ANCHORS"


def test_downward_band_does_not_mix_monotonic_reset_segments():
    row_y = PLOT_BOX[3] + 0.65 * (PLOT_BOX[3] - PLOT_BOX[1])
    values = (0, 50, 100, 0, 50, 100)
    positions = (130.0, 206.0, 282.0, 358.0, 434.0, 510.0)
    rows = [
        _ocr_number(str(value), x, row_y)
        for value, x in zip(values, positions)
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["downward_band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is False
    reset_guard = fallback["monotonic_reset_guard"]
    assert reset_guard["applied"] is True
    assert reset_guard["accepted"] is False
    assert reset_guard["reason"] == "NO_PANEL_SPANNING_MONOTONIC_SEGMENT"
