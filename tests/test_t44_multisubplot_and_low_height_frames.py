from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data.panel_segmentation import detect_panel_regions
from scientific_figure_data.plot_region import detect_plot_box, detect_plot_box_candidates


def _draw_frame(draw: ImageDraw.ImageDraw, box, color, width: int = 4) -> None:
    draw.rectangle(box, outline=color, width=width)


def _draw_pair(image: Image.Image, orientation: str) -> None:
    draw = ImageDraw.Draw(image)
    width, height = image.size
    if orientation == "horizontal":
        boxes = (
            (36, 38, width // 2 - 24, height - 38),
            (width // 2 + 24, 38, width - 36, height - 38),
        )
    else:
        boxes = (
            (38, 28, width - 38, height // 2 - 20),
            (38, height // 2 + 20, width - 38, height - 28),
        )
    for index, box in enumerate(boxes):
        _draw_frame(draw, box, (32, 32, 32))
        x0, y0, x1, y1 = box
        draw.line(
            [
                (x0 + 15, y0 + (y1 - y0) // 2),
                (x0 + (x1 - x0) // 3, y0 + (y1 - y0) // 3),
                (x0 + 2 * (x1 - x0) // 3, y0 + 2 * (y1 - y0) // 3),
                (x1 - 15, y0 + (y1 - y0) // 2),
            ],
            fill=(30, 80 + index * 70, 190 - index * 50),
            width=3,
        )

    # Sparse structural marks bridge the broad inter-frame gutter so the
    # ordinary figure-wide whitespace pass cannot solve this fixture first.
    # The panel-local frame scan must therefore recover both siblings.
    if orientation == "horizontal":
        center = width // 2
        for y in range(90, height - 70, 8):
            draw.line((center - 22, y, center + 22, y), fill=(185, 185, 185), width=1)
    else:
        center = height // 2
        for x in range(90, width - 70, 8):
            draw.line((x, center - 18, x, center + 18), fill=(185, 185, 185), width=1)


@pytest.mark.parametrize(
    ("orientation", "size"),
    [("horizontal", (1000, 500)), ("vertical", (720, 760))],
)
def test_recursive_panel_split_finds_two_independent_plot_frames(
    tmp_path: Path, orientation: str, size: tuple[int, int],
):
    image_path = tmp_path / f"{orientation}-independent-frames.png"
    image = Image.new("RGB", size, "white")
    _draw_pair(image, orientation)
    image.save(image_path)

    result = detect_panel_regions(image_path)

    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    assert result["panel_count"] == 2, result
    assert len(result["panels"]) == 2
    recursive_scans = result["plot_frame_detection"]["recursive_panel_scans"]
    assert any(item["candidate_count"] == 2 for item in recursive_scans), result
    for panel in result["panels"]:
        assert panel["plot_box_coordinate_space"] == "PANEL_IMAGE_PIXELS"
        x0, y0, x1, y1 = panel["bbox"]
        with Image.open(image_path) as source:
            crop = source.crop((x0, y0, x1, y1))
            crop_path = tmp_path / f"{orientation}-{panel['panel_id']}.png"
            crop.save(crop_path)
            crop.close()
        local_result = detect_plot_box(crop_path)
        assert local_result["status"] == "PROVISIONAL_PLOT_BOX", local_result
        assert local_result["pixel_bbox"] == pytest.approx(panel["plot_box"], abs=4)


@pytest.mark.parametrize("luminance", [178, 192])
def test_300_by_93_high_coverage_frame_is_admitted(
    tmp_path: Path, luminance: int,
):
    image_path = tmp_path / f"short-frame-{luminance}.png"
    image = Image.new("RGB", (300, 93), "white")
    draw = ImageDraw.Draw(image)
    _draw_frame(draw, (18, 9, 282, 84), (luminance,) * 3, width=4)
    image.save(image_path)

    candidates = detect_plot_box_candidates(
        image_path,
        max_candidates=8,
        minimum_line_fraction=0.08,
        minimum_adjacent_coverage=0.50,
        max_axis_lines=32,
        _suppress_enclosing_frames=False,
        _luminance_threshold=200.0,
    )
    assert candidates["reason"] == "ONE_SUPPORTED_PLOT_FRAME", candidates
    assert len(candidates["candidates"]) == 1
    assert min(candidates["candidates"][0]["side_coverage"].values()) >= 0.90

    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result.get("reason") != "IMAGE_TOO_SMALL"
    assert result["pixel_bbox"] == pytest.approx([18, 9, 282, 84], abs=4)
    assert min(result["side_coverage"].values()) >= 0.90
    if luminance == 192:
        assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"


def test_one_pixel_luminance_192_frame_uses_relaxed_200_fallback(
    tmp_path: Path,
):
    image_path = tmp_path / "one-pixel-frame-luminance-192.png"
    image = Image.new("RGB", (300, 93), "white")
    draw = ImageDraw.Draw(image)
    color = (192, 192, 192)
    draw.line((18, 9, 282, 9), fill=color, width=1)
    draw.line((18, 84, 282, 84), fill=color, width=1)
    draw.line((18, 9, 18, 84), fill=color, width=1)
    draw.line((282, 9, 282, 84), fill=color, width=1)
    image.save(image_path)

    candidates = detect_plot_box_candidates(
        image_path,
        max_candidates=8,
        minimum_line_fraction=0.08,
        minimum_adjacent_coverage=0.50,
        max_axis_lines=32,
        _suppress_enclosing_frames=False,
        _luminance_threshold=200.0,
    )
    assert len(candidates["candidates"]) == 1, candidates
    assert min(candidates["candidates"][0]["side_coverage"].values()) >= 0.90

    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"
    assert result["pixel_bbox"] == pytest.approx([18, 9, 282, 84], abs=4)
    assert min(result["side_coverage"].values()) >= 0.90


def test_strict_luminance_200_projection_fallback_recovers_one_closed_frame(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    image_path = tmp_path / "one-pixel-strict-projection-fallback.png"
    image = Image.new("RGB", (300, 93), "white")
    draw = ImageDraw.Draw(image)
    color = (192, 192, 192)
    draw.line((18, 9, 282, 9), fill=color, width=1)
    draw.line((18, 84, 282, 84), fill=color, width=1)
    draw.line((18, 9, 18, 84), fill=color, width=1)
    draw.line((282, 9, 282, 84), fill=color, width=1)
    image.save(image_path)

    def no_candidates(*args, **kwargs):
        return {"status": "NEEDS_REVIEW", "image_size": [300, 93], "candidates": []}

    monkeypatch.setattr(
        "scientific_figure_data.plot_region.detect_plot_box_candidates",
        no_candidates,
    )
    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"
    assert result["diagnostics"]["selection_rule"] == (
        "UNIQUE_STRICT_LUMINANCE_200_PROJECTION_FRAME"
    )
    assert min(result["side_coverage"].values()) >= 0.90


def test_parallel_complete_frames_remain_fail_closed_for_single_box_api(
    tmp_path: Path,
):
    image_path = tmp_path / "parallel-frames-single-box-api.png"
    image = Image.new("RGB", (900, 500), "white")
    _draw_pair(image, "horizontal")
    image.save(image_path)

    candidates = detect_plot_box_candidates(
        image_path,
        max_candidates=8,
        minimum_line_fraction=0.08,
        minimum_adjacent_coverage=0.50,
        max_axis_lines=32,
        _suppress_enclosing_frames=False,
        _luminance_threshold=200.0,
    )
    assert len(candidates["candidates"]) >= 2, candidates

    result = detect_plot_box(image_path)

    assert result["status"] == "NEEDS_REVIEW", result
    assert result["reason"] in {
        "MULTIPLE_RELAXED_200_PLOT_FRAME_CANDIDATES",
        "MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES",
        "MULTIPLE_SIMILAR_PLOT_FRAME_CANDIDATES",
        "NO_UNAMBIGUOUS_RECTANGULAR_FRAME",
    }
