from __future__ import annotations

from scientific_figure_data.axis_text import extract_numeric_axis_anchors
from scientific_figure_data.calibration import fit_linear_axis


PLOT_BOX = (68.0, 26.0, 656.0, 157.0)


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


def _b1_rows() -> list[dict]:
    tick_x = (100.0, 238.0, 376.0, 514.0, 652.0)
    rows = [
        _ocr_number(str(value), x, 125.0)
        for value, x in zip((0, 100, 200, 300, 400), tick_x)
    ]
    # Two unrelated in-band numeric strings must not beat the real five-tick row.
    rows.extend([
        _ocr_number("0.6", 210.0, 156.0),
        _ocr_number("0.4", 500.0, 173.0),
    ])
    return rows


def test_b1_p01_recovers_five_ticks_from_strict_wide_band_fallback():
    extracted = extract_numeric_axis_anchors(_b1_rows(), PLOT_BOX)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 100.0, 200.0, 300.0, 400.0,
    ], extracted["diagnostics"]
    assert [item["pixel_y"] for item in extracted["x_evidence"]] == [
        125.0, 125.0, 125.0, 125.0, 125.0,
    ]
    fallback = extracted["diagnostics"]["x"]["band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is True
    assert fallback["selected_count"] == 5
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"


def test_default_narrow_band_wins_without_running_fallback():
    rows = [
        _ocr_number(str(value), x, 170.0)
        for value, x in zip((0, 100, 200, 300), (120.0, 300.0, 480.0, 640.0))
    ]
    # A wider-band row has more labels, but must not replace a valid default row.
    rows.extend(
        _ocr_number(str(value), x, 125.0)
        for value, x in zip((0, 100, 200, 300, 400), (100.0, 238.0, 376.0, 514.0, 652.0))
    )

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 100.0, 200.0, 300.0,
    ]
    assert all(item["pixel_y"] == 170.0 for item in extracted["x_evidence"])
    assert "band_fallback" not in extracted["diagnostics"]["x"]


def test_wide_band_with_only_two_scattered_numbers_is_rejected():
    rows = [
        _ocr_number("0.6", 110.0, 125.0),
        _ocr_number("0.4", 610.0, 125.0),
        _ocr_number("12", 210.0, 156.0),
        _ocr_number("18", 500.0, 173.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    diagnostics = extracted["diagnostics"]["x"]
    assert diagnostics["status"] == "NO_ROBUST_LINEAR_CONSENSUS"
    assert diagnostics["band_fallback"]["applied"] is True
    assert diagnostics["band_fallback"]["accepted"] is False
    assert diagnostics["band_fallback"]["reason"] == "FEWER_THAN_THREE_LINEAR_ANCHORS"


def test_wide_band_with_non_monotonic_noise_is_rejected():
    rows = [
        _ocr_number(value, x, 125.0)
        for value, x in zip(("0.6", "0.4", "0.7"), (110.0, 380.0, 650.0))
    ]
    rows.extend([
        _ocr_number("12", 210.0, 156.0),
        _ocr_number("18", 500.0, 173.0),
    ])

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    diagnostics = extracted["diagnostics"]["x"]
    assert diagnostics["status"] == "NO_ROBUST_LINEAR_CONSENSUS"
    assert diagnostics["band_fallback"]["accepted"] is False


def test_explicit_legacy_margin_override_disables_wide_band_fallback():
    extracted = extract_numeric_axis_anchors(
        _b1_rows(),
        PLOT_BOX,
        margin_fraction=0.02,
    )

    assert extracted["x_anchors"] == []
    assert extracted["diagnostics"]["x"]["status"] == "NO_ROBUST_LINEAR_CONSENSUS"
    assert "band_fallback" not in extracted["diagnostics"]["x"]

def test_lower_fallback_band_recovers_four_strictly_increasing_x_ticks():
    row_y = PLOT_BOX[3] + 0.30 * (PLOT_BOX[3] - PLOT_BOX[1])
    rows = [
        _ocr_number(str(value), x, row_y)
        for value, x in zip((0, 10, 20, 30), (120.0, 280.0, 440.0, 600.0))
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 10.0, 20.0, 30.0,
    ], extracted["diagnostics"]
    assert [item["pixel_y"] for item in extracted["x_evidence"]] == [row_y] * 4
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"
    fallback = extracted["diagnostics"]["x"]["band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is True
    assert fallback["selected_count"] == 4
    assert fallback["lower_y"] == (
        PLOT_BOX[3] + max(8.0, (PLOT_BOX[3] - PLOT_BOX[1]) * 0.40)
    )


def test_lower_fallback_band_rejects_only_two_numeric_anchors():
    row_y = PLOT_BOX[3] + 0.30 * (PLOT_BOX[3] - PLOT_BOX[1])
    rows = [
        _ocr_number("0", 140.0, row_y),
        _ocr_number("100", 560.0, row_y),
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is False
    assert fallback["linear_consensus_count"] == 2
    assert fallback["reason"] == "FEWER_THAN_THREE_LINEAR_ANCHORS"


def test_lower_fallback_band_rejects_non_monotonic_numeric_noise():
    row_y = PLOT_BOX[3] + 0.30 * (PLOT_BOX[3] - PLOT_BOX[1])
    rows = [
        _ocr_number(str(value), x, row_y)
        for value, x in zip((0, 20, 10, 30), (120.0, 280.0, 440.0, 600.0))
    ]

    extracted = extract_numeric_axis_anchors(rows, PLOT_BOX)

    assert extracted["x_anchors"] == []
    fallback = extracted["diagnostics"]["x"]["band_fallback"]
    assert fallback["applied"] is True
    assert fallback["accepted"] is False
    assert fallback["linear_consensus_count"] < 3
