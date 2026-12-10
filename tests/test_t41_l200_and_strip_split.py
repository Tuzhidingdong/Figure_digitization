from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from scientific_figure_data.panel_segmentation import detect_panel_regions
from scientific_figure_data.plot_region import (
    detect_plot_box,
    detect_plot_box_candidates,
)


def _draw_frame(draw: ImageDraw.ImageDraw, box, color, width: int = 3) -> None:
    draw.rectangle(box, outline=color, width=width)


def test_luminance_192_single_frame_uses_strict_200_threshold_fallback(
    tmp_path: Path,
):
    image_path = tmp_path / "luminance-192-single-frame.png"
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    _draw_frame(draw, (48, 36, 352, 264), (192, 192, 192), width=4)
    image.save(image_path)

    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"
    assert result["pixel_bbox"] == pytest_approx_box([48, 36, 352, 264], tolerance=2)
    assert min(result["side_coverage"].values()) >= 0.90


def pytest_approx_box(expected, *, tolerance: int):
    # Keep this test dependency-light while allowing projection clustering to
    # center the detected raster stroke within its four-pixel line width.
    return [
        value for value in expected
    ] if tolerance == 0 else _ApproxBox(expected, tolerance)


class _ApproxBox:
    def __init__(self, expected, tolerance):
        self.expected = expected
        self.tolerance = tolerance

    def __eq__(self, actual):
        return (
            len(actual) == len(self.expected)
            and all(
                abs(int(observed) - int(wanted)) <= self.tolerance
                for observed, wanted in zip(actual, self.expected)
            )
        )


def test_equal_side_by_side_frames_remain_fail_closed_at_200_threshold(
    tmp_path: Path,
):
    image_path = tmp_path / "luminance-192-parallel-frames.png"
    image = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(image)
    _draw_frame(draw, (42, 54, 400, 446), (192, 192, 192), width=4)
    _draw_frame(draw, (500, 54, 858, 446), (192, 192, 192), width=4)
    image.save(image_path)

    candidates = detect_plot_box_candidates(
        image_path,
        max_candidates=8,
        minimum_line_fraction=0.12,
        minimum_adjacent_coverage=0.50,
        max_axis_lines=32,
        _suppress_enclosing_frames=False,
        _luminance_threshold=200.0,
    )
    assert len(candidates.get("candidates", [])) >= 2, candidates

    result = detect_plot_box(image_path)

    assert result["status"] == "NEEDS_REVIEW", result
    assert result["reason"] in {
        "MULTIPLE_RELAXED_200_PLOT_FRAME_CANDIDATES",
        "MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES",
        "MULTIPLE_SIMILAR_PLOT_FRAME_CANDIDATES",
        "NO_UNAMBIGUOUS_RECTANGULAR_FRAME",
    }


def test_ultrawide_92px_strip_splits_at_vertical_whitespace_gutter(
    tmp_path: Path,
):
    image_path = tmp_path / "ultrawide-short-strip.png"
    image = Image.new("RGB", (900, 92), "white")
    draw = ImageDraw.Draw(image)
    _draw_frame(draw, (18, 8, 420, 84), (30, 30, 30), width=3)
    _draw_frame(draw, (480, 8, 882, 84), (30, 30, 30), width=3)
    draw.line(
        [(30 + offset, 58 - (offset % 23)) for offset in range(0, 370, 5)],
        fill=(40, 80, 190),
        width=2,
    )
    draw.line(
        [(492 + offset, 56 - (offset % 19)) for offset in range(0, 370, 5)],
        fill=(190, 60, 50),
        width=2,
    )
    image.save(image_path)

    result = detect_panel_regions(image_path)

    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    assert result["reason"] == "ULTRAWIDE_SHORT_STRIP_VERTICAL_GUTTERS"
    assert result["panel_count"] == 2
    boxes = [panel["bbox"] for panel in result["panels"]]
    assert boxes[0][2] < boxes[1][0], boxes
    assert all(box[1] == 0 and box[3] == 92 for box in boxes)
    assert all(0.80 <= (box[2] - box[0]) / 92.0 <= 6.0 for box in boxes)
