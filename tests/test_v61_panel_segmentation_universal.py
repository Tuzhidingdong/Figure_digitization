from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from scientific_figure_data.panel_segmentation import (
    _auto_frame_bottom_limit,
    _auto_frame_bottom_ocr_vertical_margin,
    _expand_auto_frame_bottom_y1,
    _is_auto_frame_x_axis_ocr_row,
    _panel_relative_plot_box_with_raster_edge_padding,
    _refine_weak_panel_frame_geometries,
    _select_stronger_complete_panel_frame,
    detect_panel_regions,
)


def test_wide_enclosing_frame_splits_only_with_two_independent_axis_systems(
    tmp_path: Path,
) -> None:
    image = Image.new("RGB", (1000, 450), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((25, 35, 975, 410), outline="black", width=4)

    # Two independent L-shaped axis systems share one enclosing raster frame.
    draw.line((80, 80, 80, 345), fill="black", width=4)
    draw.line((80, 345, 470, 345), fill="black", width=4)
    draw.line((530, 80, 530, 345), fill="black", width=4)
    draw.line((530, 345, 930, 345), fill="black", width=4)
    draw.line(
        ((95, 275), (150, 230), (210, 255), (280, 170), (350, 205), (455, 120)),
        fill="black",
        width=3,
    )
    draw.line(
        ((545, 250), (610, 205), (680, 245), (745, 160), (820, 200), (915, 125)),
        fill="black",
        width=3,
    )
    path = tmp_path / "two-independent-frames.png"
    image.save(path)

    result = detect_panel_regions(path)

    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    assert result["panel_count"] == 2, result
    panels = sorted(result["panels"], key=lambda item: item["bbox"][0])
    assert len(panels) == 2, result
    assert panels[0]["bbox"][2] <= panels[1]["bbox"][0], panels
    assert all(panel.get("plot_box") for panel in panels), panels
    assert all(
        panel.get("segmentation_provenance") == "AUTO_PLOT_FRAME_CANDIDATE_SEGMENTATION"
        for panel in panels
    )


def test_wide_single_plot_without_a_vertical_gutter_is_not_split(
    tmp_path: Path,
) -> None:
    image = Image.new("RGB", (1000, 450), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 55, 965, 390), outline="black", width=4)
    draw.line((85, 85, 85, 350), fill="black", width=4)
    draw.line((85, 350, 930, 350), fill="black", width=4)
    draw.line(
        (
            (90, 275), (175, 170), (260, 245), (345, 130),
            (430, 240), (515, 145), (600, 255), (685, 155),
            (770, 245), (855, 165), (940, 215),
        ),
        fill="black",
        width=5,
    )
    path = tmp_path / "one-wide-plot.png"
    image.save(path)

    result = detect_panel_regions(path)

    assert result["status"] == "SINGLE_PLOT_FRAME_DETECTED", result
    assert result.get("panels") == [], result


def test_weak_partial_frame_is_replaced_by_one_stronger_complete_frame(
    tmp_path: Path,
) -> None:
    image = Image.new("RGB", (560, 360), "white")
    draw = ImageDraw.Draw(image)

    # A weak local frame candidate: only a vertical side and bottom side.
    draw.line((35, 35, 35, 325), fill="black", width=4)
    draw.line((35, 325, 220, 325), fill="black", width=4)

    # The actual plotting area is a larger, independent complete rectangle.
    draw.rectangle((145, 75, 510, 325), outline="black", width=4)
    draw.line(
        ((155, 260), (220, 210), (285, 240), (350, 150), (430, 190), (500, 115)),
        fill="black",
        width=3,
    )
    path = tmp_path / "weak-plus-strong-frame.png"
    image.save(path)

    with Image.open(path) as crop:
        stronger = _select_stronger_complete_panel_frame(
            path,
            crop,
            current_plot_box=(35, 35, 220, 325),
        )

    assert stronger is not None
    expected_bbox = [145, 75, 510, 325]
    assert all(
        abs(actual - expected) <= 2
        for actual, expected in zip(stronger["pixel_bbox"], expected_bbox)
    ), stronger
    assert all(
        stronger["side_coverage"][side] >= 0.85
        for side in ("top", "bottom", "left", "right")
    )



def test_stronger_frame_refinement_precedes_lower_sibling_crop_blocking(
    tmp_path: Path,
) -> None:
    image = Image.new("RGB", (1399, 807), "white")
    draw = ImageDraw.Draw(image)

    # This weak partial frame overlaps the lower sibling by 28.7%, creating a
    # false blocker when its geometry is used before the complete frame is found.
    draw.line((868, 34, 868, 334), fill="black", width=4)
    draw.line((868, 334, 1056, 334), fill="black", width=4)

    # The actual top-right plot is a complete frame to the right of the lower
    # sibling, so its OCR X-axis title belongs to the upper panel.
    draw.rectangle((972, 82, 1307, 334), outline="black", width=4)
    draw.line(
        ((985, 270), (1040, 225), (1100, 245), (1170, 170), (1235, 205), (1295, 125)),
        fill="black",
        width=3,
    )
    path = tmp_path / "weak-top-frame-and-staggered-lower-sibling.png"
    image.save(path)

    top_panel = {
        "panel_id": "upper-right",
        "bbox": [838, 0, 1086, 357],
        "plot_box": [30, 34, 218, 334],
        "plot_frame_bbox_pixels": [868, 34, 1056, 334],
        "plot_frame_side_coverage": {
            "top": 0.0, "bottom": 1.0, "left": 1.0, "right": 0.28
        },
    }
    left_panel = {"panel_id": "upper-middle"}
    left_frame = (left_panel, 526, 155, 817, 334)
    lower_panel = {"panel_id": "lower-left"}
    lower_frame = (lower_panel, 34, 381, 922, 493)
    geometry = [
        (top_panel, 868, 34, 1056, 334), left_frame, lower_frame
    ]

    # Before refinement, the false 54 px overlap truncates the OCR crop at y=357.
    assert _auto_frame_bottom_limit(
        (868, 34, 1056, 334), geometry, 807
    ) == 357

    refined = _refine_weak_panel_frame_geometries(path, geometry)

    expected_frame = (972, 82, 1307, 334)
    actual_frame = refined[0][1:]
    assert all(
        abs(actual - expected) <= 2
        for actual, expected in zip(actual_frame, expected_frame)
    ), refined[0]
    # The closed frame remains the detector's measured geometry; the downstream
    # half-open raster crop encloses it with a small, clipped edge allowance.
    raster_crop = _panel_relative_plot_box_with_raster_edge_padding(
        actual_frame, top_panel["bbox"]
    )
    local_frame = [
        actual_frame[0] - top_panel["bbox"][0],
        actual_frame[1] - top_panel["bbox"][1],
        actual_frame[2] - top_panel["bbox"][0],
        actual_frame[3] - top_panel["bbox"][1],
    ]
    assert raster_crop[0] < local_frame[0]
    assert raster_crop[1] < local_frame[1]
    assert raster_crop[2] >= local_frame[2]
    assert raster_crop[3] > local_frame[3]
    assert raster_crop[0] >= 0 and raster_crop[1] >= 0
    assert raster_crop[2] <= top_panel["bbox"][2] - top_panel["bbox"][0]
    assert raster_crop[3] <= top_panel["bbox"][3] - top_panel["bbox"][1]
    assert top_panel["plot_frame_bbox_pixels"] == list(actual_frame)
    assert top_panel["plot_frame_refinement"] == (
        "STRONG_COMPLETE_FRAME_BEFORE_OCR_CROP_ASSIGNMENT"
    )
    assert top_panel["bbox"][0] <= actual_frame[0]
    assert top_panel["bbox"][2] >= actual_frame[2]
    # Once the correct X extent is known, the lower-left plot is not a blocker;
    # the upper crop can retain the Cycle Numbers row through y=410.
    assert _auto_frame_bottom_limit(refined[0][1:], refined, 807) >= 410
    assert _expand_auto_frame_bottom_y1(
        current_y1=357,
        frame_bbox=refined[0][1:],
        ocr_row_y_bounds=[(367, 398)],
        frame_geometry=refined,
        image_height=807,
    ) == 410



def test_bottom_ocr_association_stays_in_the_axis_band() -> None:
    frame = (972, 82, 1307, 334)

    # The plot-aligned "Cycle Numbers" title sits just below the frame. A
    # neighboring lower-panel marker and its first Y tick do not belong here.
    assert _is_auto_frame_x_axis_ocr_row(1140.0, frame)
    assert not _is_auto_frame_x_axis_ocr_row(928.0, frame)
    assert _auto_frame_bottom_ocr_vertical_margin(frame, 485) == 88
    assert _auto_frame_bottom_ocr_vertical_margin(frame, 357) == 50
    assert (425.0 - frame[3]) > _auto_frame_bottom_ocr_vertical_margin(frame, 485)


def test_bottom_row_tick_rows_receive_expanded_crop_and_pixel_buffer() -> None:
    frame = (100, 80, 500, 280)
    tick_rows = [
        (frame[3] + 72, frame[3] + 82),
        (frame[3] + 85, frame[3] + 95),
    ]

    expanded = _expand_auto_frame_bottom_y1(
        current_y1=frame[3] + 30,
        frame_bbox=frame,
        ocr_row_y_bounds=tick_rows,
        frame_geometry=[],
        image_height=500,
    )

    assert expanded >= tick_rows[-1][1] + 12
    assert expanded <= 500


def test_bottom_expansion_stops_before_a_lower_sibling_panel() -> None:
    frame = (100, 80, 500, 280)
    lower_sibling = ({"panel_id": "synthetic-lower"}, 100, 330, 500, 480)

    expanded = _expand_auto_frame_bottom_y1(
        current_y1=frame[3] + 20,
        frame_bbox=frame,
        ocr_row_y_bounds=[(290, 298), (310, 318)],
        frame_geometry=[lower_sibling],
        image_height=500,
    )

    assert expanded <= (frame[3] + lower_sibling[2]) // 2
    assert expanded == 305


def test_partial_horizontal_overlap_still_blocks_lower_panel_expansion() -> None:
    # P3 has a staggered lower plot whose 54 px overlap is 28.7% of the
    # narrower frame. It must not be classified as an unblocked bottom row.
    frame = (868, 34, 1056, 334)
    lower_sibling = ({"panel_id": "staggered-lower"}, 34, 381, 922, 493)

    expanded = _expand_auto_frame_bottom_y1(
        current_y1=frame[3] + 30,
        frame_bbox=frame,
        ocr_row_y_bounds=[(350, 365), (390, 405)],
        frame_geometry=[lower_sibling],
        image_height=800,
    )

    assert expanded == (frame[3] + lower_sibling[2]) // 2
    assert expanded < lower_sibling[2]


def test_bottom_expansion_is_clipped_to_image_height() -> None:
    frame = (100, 80, 500, 300)
    expanded = _expand_auto_frame_bottom_y1(
        current_y1=frame[3] + 20,
        frame_bbox=frame,
        ocr_row_y_bounds=[(350, 360)],
        frame_geometry=[],
        image_height=365,
    )

    assert expanded == 365
