from __future__ import annotations

from pathlib import Path

import pytest

from scientific_figure_data.legend_mask import (
    _deduplicate_ocr_rows,
    _find_adjacent_swatch,
    _horizontal_ink_bands,
    _normalise_text_rows,
    apply_legend_exclusion_boxes,
    detect_inplot_legend_exclusion,
    extract_panel_legend_entries,
)
from scientific_figure_data.trajectory import detect_monotonic_raster_trajectories

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ImageDraw = pytest.importorskip("PIL.ImageDraw")


def _row(text: str, box: tuple[int, int, int, int], confidence: float = 0.96):
    x0, y0, x1, y1 = box
    return {
        "text": text,
        "confidence": confidence,
        "polygon": [
            [x0, y0],
            [x1, y0],
            [x1, y1],
            [x0, y1],
        ],
    }


@pytest.mark.parametrize(
    ("text_box", "swatch_box"),
    [
        ((395, 278, 465, 296), (362, 284, 386, 289)),
        ((395, 43, 465, 61), (362, 49, 386, 54)),
    ],
    ids=("right-bottom-legend", "right-top-legend"),
)
def test_detects_paired_legend_rows_in_right_plot_corners(
    tmp_path: Path,
    text_box: tuple[int, int, int, int],
    swatch_box: tuple[int, int, int, int],
):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line(
        (swatch_box[0], (swatch_box[1] + swatch_box[3]) // 2,
         swatch_box[2], (swatch_box[1] + swatch_box[3]) // 2),
        fill=(150, 70, 90),
        width=3,
    )
    source = tmp_path / "legend_corner.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("Series alpha", text_box)],
    )

    assert result["status"] == "LEGEND_EXCLUSION_DETECTED"
    assert len(result["legend_exclusion_boxes"]) == 1
    box = result["legend_exclusion_boxes"][0]
    assert box[0] <= swatch_box[0]
    assert box[2] >= text_box[2]
    assert box[1] <= text_box[1]
    assert box[3] >= text_box[3]
    assert result["candidates"][0]["trigger_reason"] == (
        "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"
    )


def test_ocr_rows_group_words_but_keep_overlapping_legend_lines_separate():
    words_on_one_line = [
        _row("series", (250, 100, 300, 118)),
        _row("alpha", (305, 101, 345, 117)),
    ]
    adjacent_legend_lines = [
        _row("upper entry", (250, 150, 340, 168)),
        _row("lower entry", (250, 160, 340, 178)),
    ]

    same_line = _normalise_text_rows(
        words_on_one_line, (20, 20, 480, 340), 0.55
    )
    separate_lines = _normalise_text_rows(
        adjacent_legend_lines, (20, 20, 480, 340), 0.55
    )

    assert len(same_line) == 1
    assert len(separate_lines) == 2

    tall_legend_rows = [
        _row("upper entry", (250, 190, 340, 218)),
        _row("lower entry", (250, 215, 340, 243)),
    ]
    retained_tall_rows = _normalise_text_rows(
        tall_legend_rows, (20, 20, 480, 340), 0.40
    )
    assert len(retained_tall_rows) == 2


def test_duplicate_ocr_passes_keep_the_tightest_text_polygon():
    rows = [
        _row("Modified Cu with Zn", (247, 241, 449, 262), confidence=0.96),
        _row("Modified Cu with Zn", (253, 239, 451, 264), confidence=0.98),
        _row("Normal Cu with Zn", (236, 291, 435, 313), confidence=0.99),
        _row("Normal Cu with Zn", (253, 289, 437, 315), confidence=0.97),
    ]

    deduplicated = _deduplicate_ocr_rows(rows)

    assert len(deduplicated) == 2
    assert deduplicated[0]["polygon"] == rows[0]["polygon"]
    assert deduplicated[1]["polygon"] == rows[2]["polygon"]


def test_sloped_continuous_main_curve_is_safely_rejected(tmp_path: Path):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((30, 175, 465, 198), fill=(80, 80, 80), width=3)
    source = tmp_path / "sloped_curve_text.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("nearby annotation", (255, 181, 340, 199))],
    )

    assert result["legend_exclusion_boxes"] == []
    assert result["candidates"][0]["rejection_reason"] == (
        "LONG_PLOT_STROKE_CROSSES_TEXT_ROW"
    )


def test_no_legend_image_returns_no_exclusion_boxes(tmp_path: Path):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((60, 120, 440, 180), fill=(110, 110, 110), width=3)
    source = tmp_path / "no_legend.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[],
    )

    assert result["legend_exclusion_boxes"] == []
    assert result["candidates"] == []
    assert result["status"] == "NO_IN_PLOT_TEXT_ROWS"


def test_compact_dashed_swatch_is_detected_when_only_one_dash_is_exposed(
    tmp_path: Path,
):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((362, 287, 369, 287), fill=(110, 110, 110), width=3)
    draw.line((375, 287, 382, 287), fill=(110, 110, 110), width=3)
    source = tmp_path / "dashed_legend.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("series dashed", (370, 278, 450, 296))],
    )

    assert len(result["legend_exclusion_boxes"]) == 1
    assert result["candidates"][0]["accepted"] is True
    assert result["candidates"][0]["swatch"]["side"] == "left"


def test_thin_physical_trace_does_not_create_text_bands():
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((60, 120, 440, 180), fill=(110, 110, 110), width=3)

    rgb = __import__("numpy").asarray(image.convert("RGB"))[20:340, 20:480]

    assert _horizontal_ink_bands(rgb) == []


def test_text_without_a_swatch_is_not_excluded(tmp_path: Path):
    image = Image.new("RGB", (500, 360), "white")
    source = tmp_path / "text_only.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("annotation text", (250, 150, 330, 168))],
    )

    assert result["legend_exclusion_boxes"] == []
    assert result["candidates"][0]["accepted"] is False
    assert result["candidates"][0]["rejection_reason"] == "NO_ADJACENT_SHORT_SWATCH"


def test_text_and_swatch_outside_plot_are_ignored(tmp_path: Path):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((405, 350, 430, 350), fill=(30, 30, 30), width=3)
    source = tmp_path / "outside_legend.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("outside label", (485, 342, 495, 358))],
    )

    assert result["legend_exclusion_boxes"] == []
    assert result["candidates"] == []
    assert result["status"] == "NO_IN_PLOT_TEXT_ROWS"


def test_text_tightly_adjacent_to_a_main_curve_is_safely_rejected(tmp_path: Path):
    image = Image.new("RGB", (500, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.line((35, 190, 465, 190), fill=(80, 80, 80), width=3)
    source = tmp_path / "text_on_curve.png"
    image.save(source)

    result = detect_inplot_legend_exclusion(
        source,
        (20, 20, 480, 340),
        ocr_rows=[_row("nearby annotation", (255, 181, 340, 199))],
    )

    assert result["legend_exclusion_boxes"] == []
    assert result["candidates"][0]["accepted"] is False
    assert result["candidates"][0]["rejection_reason"] == (
        "LONG_PLOT_STROKE_CROSSES_TEXT_ROW"
    )


def test_hard_mask_subtraction_uses_absolute_half_open_boxes():
    mask = __import__("numpy").ones((30, 40), dtype=bool)
    removed = apply_legend_exclusion_boxes(
        mask, (100, 200, 140, 230), [[110, 205, 120, 215]]
    )

    assert removed == [100]
    assert not mask[5:15, 10:20].any()
    assert mask[:5].all()
    assert mask[:, :10].all()


def test_trajectory_generation_hard_subtracts_detected_legend_pixels(tmp_path: Path):
    image = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(image)
    draw.line(
        [(x, int(140 - 0.15 * (x - 60))) for x in range(60, 531)],
        fill=(190, 45, 55),
        width=3,
    )
    draw.line((400, 301, 423, 301), fill=(80, 80, 80), width=3)
    source = tmp_path / "pipeline_legend.png"
    image.save(source)
    ocr_rows = [_row("series beta", (432, 293, 510, 311))]

    result = detect_monotonic_raster_trajectories(
        source,
        (35, 30, 565, 360),
        max_tracks=6,
        min_active_columns=50,
        legend_ocr_rows=ocr_rows,
    )

    exclusion = result["legend_exclusion"]
    assert len(exclusion["legend_exclusion_boxes"]) == 1
    assert exclusion["pixels_removed_total"] > 0
    assert exclusion["candidates"][0]["pixels_removed"] > 0
    for track in result["tracks"]:
        for point in track["point_records"]:
            x, y = point["pixel_x"], point["pixel_y"]
            assert not any(
                x0 <= x < x1 and y0 <= y < y1
                for x0, y0, x1, y1 in exclusion["legend_exclusion_boxes"]
            )
    integrity = result["source_pixel_integrity"]
    assert integrity["status"] == "PASS"
    assert integrity["node_disjoint"] is True
    assert integrity["generated_pixels"] == 0
    assert integrity["interpolated_pixels"] == 0



def test_three_tightly_stacked_colored_marker_swatches_are_detected_independently(
    tmp_path: Path,
):
    image = Image.new("RGB", (500, 260), "white")
    draw = ImageDraw.Draw(image)
    expected = [
        (150, 150, 150),
        (230, 70, 130),
        (40, 100, 220),
    ]
    text_boxes = [
        (180, 60, 260, 90),
        (180, 92, 260, 122),
        (180, 124, 260, 154),
    ]
    for color, (_, top, _, bottom) in zip(expected, text_boxes):
        center_y = (top + bottom) // 2
        draw.ellipse((132, center_y - 12, 158, center_y + 12), fill=color)

    source = tmp_path / "three_packed_legend_rows.png"
    image.save(source)
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    plot_box = (20, 20, 480, 240)

    candidates = []
    for text_box in text_boxes:
        swatch = _find_adjacent_swatch(
            rgb,
            plot_box,
            text_box,
            float(text_box[3] - text_box[1]),
            "left",
        )
        candidates.append(swatch)

    assert all(candidate is not None for candidate in candidates)
    boxes = [candidate["box"] for candidate in candidates]
    assert boxes[0][3] <= boxes[1][1]
    assert boxes[1][3] <= boxes[2][1]

    sampled_colors = []
    for box in boxes:
        left, top, right, bottom = box
        region = rgb[top:bottom, left:right]
        colored_pixels = region[np.any(region < 245, axis=2)]
        assert colored_pixels.size
        sampled_colors.append(
            tuple(int(value) for value in np.median(colored_pixels, axis=0))
        )
    assert sampled_colors == expected

    # Exercise both OCR-row pairing and the public legend color sampler.
    ocr_rows = [
        _row("Series A", text_boxes[0]),
        _row("Series B", text_boxes[1]),
        _row("Series C", text_boxes[2]),
    ]
    result = detect_inplot_legend_exclusion(
        source, plot_box, ocr_rows=ocr_rows,
    )
    accepted = [item for item in result["candidates"] if item["accepted"]]
    assert len(accepted) == 3
    assert [item["swatch"]["box"] for item in accepted] == boxes

    legend_entries = extract_panel_legend_entries(
        source, plot_box, ocr_rows,
    )
    assert len(legend_entries) == 3
    assert [entry["color_rgb"] for entry in legend_entries] == [
        list(color) for color in expected
    ]



def test_contiguous_vertical_swatch_rows_use_compact_text_band_fallback(
    tmp_path: Path,
):
    image = Image.new("RGB", (500, 260), "white")
    draw = ImageDraw.Draw(image)
    expected = [
        (150, 150, 150),
        (230, 70, 130),
        (40, 100, 220),
    ]
    text_boxes = [
        (180, 60, 260, 90),
        (180, 92, 260, 122),
        (180, 124, 260, 154),
    ]
    # The three swatches touch vertically even though OCR rows retain a 2 px gap.
    for color, (_, top, _, bottom) in zip(expected, text_boxes):
        draw.ellipse((132, top, 161, bottom + 1), fill=color)

    source = tmp_path / "three_contiguous_legend_rows.png"
    image.save(source)
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    plot_box = (20, 20, 480, 240)
    sampled_colors = []
    boxes = []
    ocr_rows = [
        _row("Series A", text_boxes[0]),
        _row("Series B", text_boxes[1]),
        _row("Series C", text_boxes[2]),
    ]
    for text_box in text_boxes:
        swatch = _find_adjacent_swatch(
            rgb,
            plot_box,
            text_box,
            float(text_box[3] - text_box[1]),
            "left",
        )
        assert swatch is not None
        boxes.append(swatch["box"])
        left, top, right, bottom = swatch["box"]
        region = rgb[top:bottom, left:right]
        colored_pixels = region[np.any(region < 245, axis=2)]
        assert colored_pixels.size
        sampled_colors.append(
            tuple(int(value) for value in np.median(colored_pixels, axis=0))
        )

    assert boxes[0][3] <= boxes[1][1]
    assert boxes[1][3] <= boxes[2][1]
    assert sampled_colors == expected

    legend_entries = extract_panel_legend_entries(
        source, plot_box, ocr_rows,
    )
    assert len(legend_entries) == 3
    assert [entry["color_rgb"] for entry in legend_entries] == [
        list(color) for color in expected
    ]


def test_adjacent_ocr_annotation_is_not_mistaken_for_right_swatch(
    tmp_path: Path,
):
    image = Image.new("RGB", (500, 220), "white")
    draw = ImageDraw.Draw(image)
    expected = [
        (150, 150, 150),
        (230, 70, 130),
        (40, 100, 220),
    ]
    text_boxes = [
        (180, 50, 260, 64),
        (180, 80, 260, 94),
        (180, 110, 260, 124),
    ]
    annotation_boxes = [
        (264, 56, 380, 70),
        (264, 86, 380, 100),
        (264, 116, 380, 130),
    ]
    ocr_rows = []
    for index, (color, text_box, annotation_box) in enumerate(
        zip(expected, text_boxes, annotation_boxes)
    ):
        center_y = (text_box[1] + text_box[3]) // 2
        # Keep the true marker just inside the left adjacency limit. Its
        # confidence is intentionally lower than the nearby black annotation.
        draw.ellipse(
            (158, center_y - 4, 166, center_y + 4),
            fill=color,
        )
        draw.text(
            (annotation_box[0], annotation_box[1] + 1),
            "Mean: 97.8%",
            fill=(20, 20, 20),
        )
        ocr_rows.extend([
            _row(f"Series {chr(ord('A') + index)}", text_box),
            _row("Mean: 97.8%", annotation_box),
        ])

    source = tmp_path / "legend_with_adjacent_ocr_annotation.png"
    image.save(source)
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    plot_box = (20, 20, 480, 200)

    left = _find_adjacent_swatch(
        rgb, plot_box, text_boxes[0], 14.0, "left"
    )
    right = _find_adjacent_swatch(
        rgb, plot_box, text_boxes[0], 14.0, "right"
    )
    assert left is not None
    assert right is not None
    assert right["confidence"] > left["confidence"]
    protected_right = _find_adjacent_swatch(
        rgb,
        plot_box,
        text_boxes[0],
        14.0,
        "right",
        exclude_text_boxes=[annotation_boxes[0]],
    )
    assert protected_right is None

    exclusion = detect_inplot_legend_exclusion(
        source, plot_box, ocr_rows=ocr_rows,
    )
    accepted = [
        item for item in exclusion["candidates"] if item["accepted"]
    ]
    assert len(accepted) == 3
    assert [item["swatch"]["side"] for item in accepted] == [
        "left", "left", "left",
    ]

    legend_entries = extract_panel_legend_entries(
        source, plot_box, ocr_rows,
    )
    series_entries = [
        entry for entry in legend_entries
        if entry["text"].startswith("Series ")
    ]
    assert [entry["text"] for entry in series_entries] == [
        "Series A", "Series B", "Series C",
    ]
    assert [entry["color_rgb"] for entry in series_entries] == [
        list(color) for color in expected
    ]

