from __future__ import annotations

from scientific_figure_data.axis_text import extract_numeric_axis_anchors
from scientific_figure_data.calibration import fit_linear_axis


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


def test_t65_lower_band_recovers_linear_x_ticks_beyond_original_22_percent_band():
    # The row is 35% of plot height below the plot bottom: outside the default
    # 22% band but inside T65's newly symmetric 40% lower extension.
    rows = [
        _ocr_number(str(value), x, 370.0)
        for value, x in zip(
            (0, 25, 50, 75, 100),
            (125.0, 210.0, 295.0, 380.0, 465.0),
        )
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 25.0, 50.0, 75.0, 100.0,
    ], extracted["diagnostics"]
    assert all(item["pixel"] in {125.0, 210.0, 295.0, 380.0, 465.0}
               for item in extracted["x_anchors"])
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"
    fallback = extracted["diagnostics"]["x"]["band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is True
    assert fallback["selected_count"] == 5
    assert fallback["lower_y"] == PLOT_BOX[3] + 0.40 * (
        PLOT_BOX[3] - PLOT_BOX[1]
    )
    assert "downward_band_fallback" not in extracted["diagnostics"]["x"]


def test_downward_band_rejects_only_two_scattered_numeric_anchors():
    # Keep this case below T65's 40% band so it continues to exercise V6.1.
    rows = [
        _ocr_number("1.0", 150.0, 430.0),
        _ocr_number("2.0", 450.0, 430.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["downward_band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is False
    assert fallback["reason"] == "FEWER_THAN_THREE_LINEAR_ANCHORS"


def test_downward_band_rejects_caption_years_and_figure_numbers():
    # Caption identifiers share a row but provide only two numeric anchors.
    rows = [
        _ocr_number("2024", 170.0, 382.0),
        _ocr_number("3", 430.0, 382.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["downward_band_fallback"]
    assert fallback["accepted"] is False
    assert fallback["reason"] == "FEWER_THAN_THREE_LINEAR_ANCHORS"


def test_full_width_reset_row_is_not_mixed_into_one_linear_axis():
    values = (0, 50, 100, 150, 0, 50, 100, 150)
    positions = (140.0, 240.0, 340.0, 440.0, 540.0, 640.0, 740.0, 840.0)
    rows = [
        _ocr_number(str(value), x, 330.0)
        for value, x in zip(values, positions)
    ]

    extracted = extract_numeric_axis_anchors(
        rows,
        (100.0, 100.0, 900.0, 300.0),
    )

    assert extracted["x_anchors"] == []
    reset_guard = extracted["diagnostics"]["x"]["monotonic_reset_guard"]
    assert reset_guard["applied"] is True
    assert reset_guard["accepted"] is False
    assert reset_guard["reason"] == "NO_PANEL_SPANNING_MONOTONIC_SEGMENT"


def test_left_subplot_extracts_its_monotonic_segment_from_shared_reset_row():
    values = (0, 50, 100, 150, 0, 50, 100, 150)
    positions = (140.0, 240.0, 340.0, 440.0, 540.0, 640.0, 740.0, 840.0)
    rows = [
        _ocr_number(str(value), x, 330.0)
        for value, x in zip(values, positions)
    ]

    extracted = extract_numeric_axis_anchors(
        rows,
        (100.0, 100.0, 500.0, 300.0),
    )

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 50.0, 100.0, 150.0,
    ], extracted["diagnostics"]
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"
