from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data.panel_segmentation import (
    _split_failed_panel_plot_frames,
)
from scientific_figure_data.plot_region import (
    detect_plot_box,
    detect_plot_box_candidates,
)


def _draw_frame(draw: ImageDraw.ImageDraw, box, color, width: int = 1) -> None:
    draw.rectangle(box, outline=color, width=width)


def test_one_pixel_luminance_192_frame_uses_any_band_relaxed_200_fallback(
    tmp_path: Path,
):
    image_path = tmp_path / "one-pixel-luminance-192.png"
    image = Image.new("RGB", (300, 220), "white")
    _draw_frame(
        ImageDraw.Draw(image),
        (34, 24, 266, 196),
        (192, 192, 192),
        width=1,
    )
    image.save(image_path)

    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"
    assert result["diagnostics"]["side_support_method"] == "THREE_PIXEL_BAND_ANY"
    assert min(result["side_coverage"].values()) >= 0.90
    assert min(
        side["support"]
        for side in result["diagnostics"]["side_support_any"].values()
    ) >= 0.90


@pytest.mark.parametrize("brightness", [178, 192])
def test_300_by_93_short_high_coverage_frame_is_not_rejected_as_too_small(
    tmp_path: Path,
    brightness: int,
):
    image_path = tmp_path / f"short-frame-{brightness}.png"
    image = Image.new("RGB", (300, 93), "white")
    _draw_frame(
        ImageDraw.Draw(image),
        (18, 8, 282, 85),
        (brightness, brightness, brightness),
        width=1,
    )
    image.save(image_path)

    result = detect_plot_box(image_path)

    assert result["status"] == "PROVISIONAL_PLOT_BOX", result
    assert result["diagnostics"]["source"] == "RELAXED_200_THRESHOLD_FALLBACK"
    assert min(result["side_coverage"].values()) >= 0.90


@pytest.mark.parametrize("brightness", [178, 192])
def test_short_height_candidate_scan_keeps_only_strong_closed_frames(
    tmp_path: Path,
    brightness: int,
):
    image_path = tmp_path / f"short-candidate-{brightness}.png"
    image = Image.new("RGB", (300, 93), "white")
    _draw_frame(
        ImageDraw.Draw(image),
        (18, 8, 282, 85),
        (brightness, brightness, brightness),
        width=3,
    )
    image.save(image_path)

    result = detect_plot_box_candidates(
        image_path,
        _luminance_threshold=200.0,
    )

    candidates = result.get("candidates", [])
    assert candidates, result
    assert all(
        candidate.get("candidate_type") != "OPEN_AXIS_CORNER"
        and candidate["pixel_bbox"][2] - candidate["pixel_bbox"][0] >= 120
        and min(candidate["side_coverage"].values()) >= 0.90
        for candidate in candidates
    )


@pytest.mark.parametrize("orientation", ["side_by_side", "stacked"])
@pytest.mark.parametrize("brightness", [178, 192])
def test_failed_composite_panel_is_split_into_two_single_plot_panels(
    tmp_path: Path,
    orientation: str,
    brightness: int,
):
    if orientation == "side_by_side":
        image_size = (1000, 460)
        frame_boxes = (
            (40, 45, 420, 415),
            (580, 45, 960, 415),
        )
    else:
        image_size = (460, 1000)
        frame_boxes = (
            (45, 40, 415, 420),
            (45, 580, 415, 960),
        )

    image_path = tmp_path / f"{orientation}-{brightness}.png"
    image = Image.new("RGB", image_size, "white")
    draw = ImageDraw.Draw(image)
    for frame_box in frame_boxes:
        _draw_frame(
            draw,
            frame_box,
            (brightness, brightness, brightness),
            width=2,
        )
    image.save(image_path)

    parent_panel = {
        "panel_id": "auto-02",
        "label": None,
        "bbox": [0, 0, image_size[0], image_size[1]],
        "bbox_coordinate_space": "IMAGE_PIXELS",
        "segmentation_provenance": "TEST_COMPOSITE_PARENT",
    }
    split_panels, diagnostics = _split_failed_panel_plot_frames(
        image_path,
        [parent_panel],
        image_size,
        max_panels=12,
    )

    assert len(split_panels) == 2, diagnostics
    assert len(diagnostics) == 1, diagnostics
    assert all(panel.get("plot_box") for panel in split_panels)
    assert all(
        panel["segmentation_provenance"]
        == "AUTO_FAILED_PANEL_INDEPENDENT_FRAME_FALLBACK"
        for panel in split_panels
    )

    with Image.open(image_path) as source:
        for panel in split_panels:
            crop_path = tmp_path / f"{panel['panel_id']}.png"
            with source.crop(tuple(panel["bbox"])) as crop:
                crop.save(crop_path)
            local_detection = detect_plot_box(crop_path)
            assert local_detection["status"] == "PROVISIONAL_PLOT_BOX", (
                panel,
                local_detection,
            )
            assert local_detection["pixel_bbox"] == pytest.approx(
                panel["plot_box"], abs=2
            )


def test_detect_plot_box_keeps_parallel_luminance_192_frames_fail_closed(
    tmp_path: Path,
):
    image_path = tmp_path / "parallel-two-frame-single-call.png"
    image = Image.new("RGB", (1000, 460), "white")
    draw = ImageDraw.Draw(image)
    _draw_frame(draw, (40, 45, 420, 415), (192, 192, 192), width=2)
    _draw_frame(draw, (580, 45, 960, 415), (192, 192, 192), width=2)
    image.save(image_path)

    result = detect_plot_box(image_path)

    assert result["status"] == "NEEDS_REVIEW", result
    assert str(result.get("reason", "")).startswith(
        ("MULTIPLE_", "NO_UNAMBIGUOUS_")
    )
