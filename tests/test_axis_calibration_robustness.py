from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from scientific_figure_data.axis_text import (
    extract_native_numeric_axis_anchors,
    extract_numeric_axis_anchors,
)
from scientific_figure_data.calibration import calibration_to_dict, fit_linear_axis
from scientific_figure_data.plot_region import detect_plot_box


def _ocr_number(text: str, x: float, y: float, confidence: float = 0.99) -> dict:
    half_width, half_height = 7.0, 5.0
    return {
        "text": text,
        "confidence": confidence,
        "polygon": [
            [x - half_width, y - half_height],
            [x + half_width, y - half_height],
            [x + half_width, y + half_height],
            [x - half_width, y + half_height],
        ],
    }


def _y_axis_rows(
    values: list[str],
    positions: list[float],
    *,
    x: float = 65.0,
    confidence: float = 0.99,
) -> list[dict]:
    return [
        _ocr_number(value, x, position, confidence)
        for value, position in zip(values, positions)
    ]


def test_low_confidence_numeric_outlier_is_dropped_and_axis_calibrates():
    rows = _y_axis_rows(
        ["120", "90", "60", "30"],
        [45.0, 95.0, 145.0, 195.0],
    )
    rows.append(_ocr_number("00", 65.0, 120.0, confidence=0.57))

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0,
    ]
    dropped = extracted["diagnostics"]["y_left"]["outliers"]
    assert any(
        item["text"] == "00" and item["reason"] == "LOW_CONFIDENCE"
        for item in dropped
    )

    calibration = fit_linear_axis("y", extracted["y_left_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"
    assert calibration.rmse < 1e-8


def test_inside_spine_margin_vertical_column_is_accepted_as_left_y_axis():
    rows = _y_axis_rows(
        ["120", "90", "60", "30"],
        [45.0, 95.0, 145.0, 195.0],
        x=65.0,
    )

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert len(extracted["y_left_anchors"]) == 4
    assert extracted["diagnostics"]["y_left"]["vertical_column_aligned"] is True
    calibration = fit_linear_axis("y", extracted["y_left_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"



def test_axis_specific_margins_ignore_inplot_x_numbers_and_keep_inner_y_ticks():
    plot_box = (20.0, 30.0, 280.0, 230.0)
    x_positions = (50.0, 120.0, 190.0, 260.0)
    rows = [
        _ocr_number(value, center_x, 245.0)
        for value, center_x in zip(("0", "10", "20", "30"), x_positions)
    ]
    # The decoy row is 0.30 * plot_height inside the bottom frame.
    # A shared 0.36 margin admits it; the X-specific 0.22 band excludes it.
    rows.extend(
        _ocr_number(value, center_x, 170.0)
        for value, center_x in zip(("90", "95", "100", "105"), x_positions)
    )
    inner_y_x = plot_box[0] + 0.33 * (plot_box[2] - plot_box[0])
    rows.extend(
        _ocr_number(value, inner_y_x, center_y)
        for value, center_y in zip(
            ("120", "90", "60", "30"), (50.0, 85.0, 120.0, 155.0)
        )
    )

    extracted = extract_numeric_axis_anchors(rows, plot_box)

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 10.0, 20.0, 30.0,
    ]
    assert [item["pixel_y"] for item in extracted["x_evidence"]] == [
        245.0, 245.0, 245.0, 245.0,
    ]
    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0,
    ]
    assert extracted["diagnostics"]["y_left"]["vertical_column_aligned"] is True
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"
    assert fit_linear_axis("y", extracted["y_left_anchors"]).status == "CALIBRATED_NUMERIC"


def test_native_axis_specific_margins_exclude_far_x_row_and_keep_inner_y_ticks():
    plot_bbox = (20.0, 30.0, 280.0, 230.0)
    objects = []

    def add_text(text: str, center_x: float, center_y: float):
        objects.append({
            "object_type": "TEXT",
            "object_index": len(objects),
            "text": text,
            "bounds_pdf": [
                center_x - 3.0, center_y - 3.0,
                center_x + 3.0, center_y + 3.0,
            ],
            "font_size": 8.0,
            "font_name": "Arial",
        })

    x_positions = (50.0, 120.0, 190.0, 260.0)
    for value, center_x in zip(("0", "10", "20", "30"), x_positions):
        add_text(value, center_x, 20.0)
    # 0.30 * plot_height below the bottom edge: outside the 0.22 X band.
    for value, center_x in zip(("90", "95", "100", "105"), x_positions):
        add_text(value, center_x, -30.0)

    inner_y_x = plot_bbox[0] + 0.33 * (plot_bbox[2] - plot_bbox[0])
    for value, center_y in zip(
        ("120", "90", "60", "30"), (180.0, 140.0, 100.0, 60.0)
    ):
        add_text(value, inner_y_x, center_y)

    extracted = extract_native_numeric_axis_anchors(
        {"objects": objects},
        plot_bbox,
        {
            "crop_left_pdf": 0.0,
            "crop_top_pdf": 300.0,
            "render_scale": 1.0,
        },
        y_axis_margin_fraction=0.36,
        x_axis_margin_fraction=0.22,
    )

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 10.0, 20.0, 30.0,
    ]
    assert [item["text"] for item in extracted["x_evidence"]] == [
        "0", "10", "20", "30",
    ]
    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0,
    ]
    assert fit_linear_axis("x", extracted["x_anchors"]).status == "CALIBRATED_NUMERIC"
    assert fit_linear_axis("y", extracted["y_left_anchors"]).status == "CALIBRATED_NUMERIC"

def test_scattered_numeric_labels_remain_fail_closed():
    rows = _y_axis_rows(
        ["4", "91", "13", "72", "28"],
        [35.0, 75.0, 115.0, 155.0, 195.0],
    )

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert extracted["y_left_anchors"] == []
    assert extracted["status"] == "NO_CONFIDENT_NUMERIC_TICKS"
    assert (
        extracted["diagnostics"]["y_left"]["status"]
        == "NO_ROBUST_LINEAR_CONSENSUS"
    )


def test_plot_box_gray_frame_uses_relaxed_threshold_fallback(tmp_path: Path):
    image_path = tmp_path / "gray_plot_frame.png"
    image = Image.new("RGB", (320, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 25, 290, 230), outline=(172, 172, 172), width=3)
    image.save(image_path)

    detected = detect_plot_box(image_path)

    assert detected["status"] == "PROVISIONAL_PLOT_BOX", detected
    assert 33 <= detected["pixel_bbox"][0] <= 38
    assert detected["diagnostics"]["source"] == "RELAXED_178_THRESHOLD_FALLBACK"


def test_plot_box_dominant_relaxed_frame_prefers_main_frame(tmp_path: Path):
    """A main frame containing a wide/short in-plot legend box stays dominant."""
    image_path = tmp_path / "dominant_main_frame.png"
    image = Image.new("RGB", (460, 365), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 40, 420, 330), outline=(172, 172, 172), width=3)
    draw.rectangle((200, 150, 380, 170), outline=(172, 172, 172), width=2)
    image.save(image_path)

    detected = detect_plot_box(image_path)

    assert detected["status"] == "PROVISIONAL_PLOT_BOX", detected
    assert detected["diagnostics"]["source"] == "DOMINANT_RELAXED_PLOT_FRAME"
    left, top, right, bottom = detected["pixel_bbox"]
    assert abs(left - 61) <= 2 and abs(top - 41) <= 2
    assert abs(right - 419) <= 2 and abs(bottom - 329) <= 2
    assert detected["diagnostics"]["selection_rule"] in {
        "CONTAINS_ALL_CANDIDATES",
        "AREA_RATIO_GE_1.8_AND_PANEL_COVERAGE_GE_35PCT",
    }
    assert detected["diagnostics"]["suppressed_candidates"]


def test_plot_box_equal_parallel_frames_remain_fail_closed(tmp_path: Path):
    """Two similar, mutually non-containing subplot frames must stay ambiguous."""
    image_path = tmp_path / "two_equal_subplots.png"
    image = Image.new("RGB", (320, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 150, 230), outline=(172, 172, 172), width=3)
    draw.rectangle((170, 20, 300, 230), outline=(172, 172, 172), width=3)
    image.save(image_path)

    detected = detect_plot_box(image_path)

    assert detected["status"] == "NEEDS_REVIEW", detected
    assert detected["reason"] == "MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES"
    assert len(detected["candidate_boxes"]) >= 2


def test_plot_box_recovers_outer_right_edge_after_internal_vertical_line(tmp_path: Path):
    image_path = tmp_path / "internal_divider_with_full_width_axis.png"
    image = Image.new("RGB", (648, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.line((113, 45, 640, 45), fill=(20, 20, 20), width=3)
    draw.line((113, 360, 640, 360), fill=(20, 20, 20), width=3)
    draw.line((113, 45, 113, 360), fill=(20, 20, 20), width=3)
    draw.line((348, 45, 348, 360), fill=(20, 20, 20), width=3)
    # The external right edge is real, but its short upper omission keeps it
    # below the global full-height column threshold.
    draw.line((640, 115, 640, 360), fill=(20, 20, 20), width=3)
    image.save(image_path, format="PNG")

    detected = detect_plot_box(image_path)

    assert detected["status"] == "PROVISIONAL_PLOT_BOX", detected
    left, top, right, bottom = detected["pixel_bbox"]
    assert abs(left - 113) <= 2, detected
    assert abs(top - 45) <= 2 and abs(bottom - 360) <= 2, detected
    assert 636 <= right <= 642, detected
    assert detected["diagnostics"].get("axis_continuation_extension") is True, detected


def test_shared_origin_duplicate_zero_x_ticks_calibrate():
    """The Y-axis copy of a shared origin 0 must not veto the X tick row."""
    rows = [
        _ocr_number("0", 68.0, 233.0),   # Y-axis origin copy, near the left column
        _ocr_number("0", 85.5, 242.0),   # X-axis origin copy, on the baseline row
        _ocr_number("100", 159.5, 242.0),
        _ocr_number("200", 234.0, 242.0),
    ]
    rows += _y_axis_rows(["120", "90", "60", "30"], [45.0, 95.0, 145.0, 195.0])

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert [item["value"] for item in extracted["x_anchors"]] == [0.0, 100.0, 200.0]
    disambiguation = extracted["diagnostics"]["x"]["shared_origin_disambiguation"]
    assert disambiguation["applied"] is True
    assert any(
        item["reason"] == "SHARED_ORIGIN_Y_AXIS_LABEL"
        for item in disambiguation["dropped"]
    )
    calibration = fit_linear_axis("x", extracted["x_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"


def test_scrambled_x_ticks_with_duplicate_zero_remain_fail_closed():
    """Duplicate-origin cleanup must not manufacture a consensus for bad ticks."""
    rows = [
        _ocr_number("0", 68.0, 233.0),
        _ocr_number("0", 85.5, 242.0),
        _ocr_number("7", 120.0, 242.0),
        _ocr_number("91", 180.0, 242.0),
        _ocr_number("13", 240.0, 242.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert extracted["x_anchors"] == []
    assert extracted["diagnostics"]["x"]["status"] == "NO_ROBUST_LINEAR_CONSENSUS"


def test_plot_box_open_l_axis_uses_explicit_l_axis_fallback(tmp_path: Path):
    image_path = tmp_path / "open_l_plot.png"
    image = Image.new("RGB", (320, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.line((45, 25, 45, 230), fill=(25, 25, 25), width=3)
    draw.line((45, 230, 290, 230), fill=(25, 25, 25), width=3)
    image.save(image_path)

    detected = detect_plot_box(image_path)

    assert detected["status"] == "PROVISIONAL_PLOT_BOX", detected
    assert detected["diagnostics"]["source"] == "OPEN_L_AXIS_FALLBACK"
    assert detected["pixel_bbox"][0] <= 48
    assert detected["pixel_bbox"][3] >= 227


def test_p3_archived_dual_y_axes_survive_robust_alignment():
    """Real archived OCR keeps both well-aligned Y tick columns."""
    fixture = Path(__file__).parent / "fixtures" / "real_figures" / "P3_02_ocr.json"
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    panel_x0, panel_y0, panel_x1, panel_y1 = (838.0, 0.0, 1393.0, 394.0)
    local_rows = []
    for row in payload["rows"]:
        polygon = row.get("polygon")
        if not isinstance(polygon, list) or not polygon:
            continue
        points = [(float(point[0]), float(point[1])) for point in polygon]
        cx = sum(point[0] for point in points) / len(points)
        cy = sum(point[1] for point in points) / len(points)
        if not (panel_x0 <= cx < panel_x1 and panel_y0 <= cy < panel_y1):
            continue
        local = dict(row)
        local["polygon"] = [
            [point[0] - panel_x0, point[1] - panel_y0] for point in points
        ]
        local_rows.append(local)

    anchors = extract_numeric_axis_anchors(local_rows, (124.0, 34.0, 480.0, 334.0))

    assert [item["value"] for item in anchors["y_left_anchors"]] == [
        4000.0, 3000.0, 2000.0, 1000.0,
    ], anchors["diagnostics"]
    assert [item["value"] for item in anchors["y_right_anchors"]] == [
        600.0, 450.0, 300.0, 150.0,
    ], anchors["diagnostics"]


def test_acsami_frame_01_inner_left_tick_column_calibrates_at_25_percent_band():
    rows = [
        _ocr_number("120", 66.0, 45.0),
        _ocr_number("90", 68.0, 95.0),
        _ocr_number("60", 70.0, 145.0),
        _ocr_number("30", 71.0, 195.0),
        # A plausible-looking annotation in the plot middle is outside the
        # permitted 25%-wide edge band and must not join the Y tick column.
        _ocr_number("10", 100.0, 65.0),
        _ocr_number("20", 100.0, 115.0),
        _ocr_number("30", 100.0, 165.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 245.0, 230.0))

    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0,
    ], extracted["diagnostics"]
    assert extracted["diagnostics"]["y_left"]["column_selection"]["input_count"] == 4
    calibration = fit_linear_axis("y", extracted["y_left_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"


def test_acsami_frame_02_keeps_four_tick_consensus_and_records_two_outliers():
    rows = [
        _ocr_number("120", 66.0, 50.0),
        _ocr_number("90", 68.0, 100.0),
        _ocr_number("60", 70.0, 150.0),
        _ocr_number("30", 71.0, 200.0),
        _ocr_number("00", 69.0, 35.0),
        _ocr_number("777", 69.0, 215.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 245.0, 230.0))

    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0,
    ], extracted["diagnostics"]
    outliers = extracted["diagnostics"]["y_left"]["outliers"]
    assert {item["text"] for item in outliers} >= {"00", "777"}
    assert all(
        item["reason"] == "NON_MONOTONIC_OR_NONLINEAR_OUTLIER"
        for item in outliers
    )
    calibration = fit_linear_axis("y", extracted["y_left_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"
    assert calibration.rmse < 1e-8


def test_three_clean_ticks_survive_two_endpoint_ocr_artifacts():
    rows = [
        _ocr_number("120", 66.0, 50.0),
        _ocr_number("90", 68.0, 100.0),
        _ocr_number("60", 70.0, 150.0),
        _ocr_number("00", 69.0, 35.0),
        _ocr_number("777", 69.0, 170.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 245.0, 230.0))

    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0,
    ], extracted["diagnostics"]
    diagnostics = extracted["diagnostics"]["y_left"]
    assert diagnostics["endpoint_outlier_exception_applied"] is True
    assert {item["text"] for item in diagnostics["outliers"]} >= {"00", "777"}
    calibration = fit_linear_axis("y", extracted["y_left_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"
    assert calibration.rmse < 1e-8

def test_bottom_x_ticks_just_inside_plot_box_calibrate():
    rows = [
        _ocr_number("0", 45.0, 226.0),
        _ocr_number("500", 135.0, 226.0),
        _ocr_number("1000", 225.0, 226.0),
    ]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 500.0, 1000.0,
    ], extracted["diagnostics"]
    calibration = fit_linear_axis("x", extracted["x_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"


def test_merged_bottom_x_tick_numbers_split_and_calibrate():
    merged_text = "0 500 1000 1500"
    rows = [{
        "text": merged_text,
        "confidence": 0.97,
        "polygon": [
            [25.0, 237.0], [290.0, 237.0],
            [290.0, 247.0], [25.0, 247.0],
        ],
    }]

    extracted = extract_numeric_axis_anchors(rows, (21.0, 30.0, 280.0, 230.0))

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 500.0, 1000.0, 1500.0,
    ], extracted["diagnostics"]
    assert all(
        item["split_from_text"] == merged_text
        for item in extracted["x_evidence"]
    )
    assert all(item["confidence"] == 0.97 for item in extracted["x_evidence"])
    calibration = fit_linear_axis("x", extracted["x_anchors"])
    assert calibration_to_dict(calibration)["status"] == "CALIBRATED_NUMERIC"
