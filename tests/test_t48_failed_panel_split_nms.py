from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data import plot_region
from scientific_figure_data.panel_segmentation import (
    _split_failed_panel_plot_frames,
)


IMAGE_SIZE = (1400, 600)
FRAME_BOXES = (
    (110, 90, 610, 510),
    (790, 90, 1290, 510),
)


def _draw_partial_closed_frame(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    coverage: float,
) -> None:
    x0, y0, x1, y1 = box
    width = x1 - x0
    height = y1 - y0
    draw.rectangle(box, outline="black", width=2)
    # Keep approximately 78% (or the requested fraction) of the top and
    # right sides. The bottom and left axes remain fully supported.
    top_gap_start = x0 + round(width * coverage)
    right_gap_start = y0 + round(height * coverage)
    draw.line((top_gap_start, y0, x1, y0), fill="white", width=7)
    draw.line((x1, right_gap_start, x1, y1), fill="white", width=7)


def _draw_l_axis(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
) -> None:
    x0, y0, x1, y1 = box
    draw.line((x0, y1, x1, y1), fill="black", width=2)
    draw.line((x0, y0, x0, y1), fill="black", width=2)


def _patch_ambiguous_scan(
    monkeypatch: pytest.MonkeyPatch,
    candidate_boxes: list[tuple[tuple[int, int, int, int], str, float]],
) -> None:
    def ambiguous_detection(_image_path: Path) -> dict:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "MULTIPLE_SPATIALLY_DISTINCT_PLOT_FRAMES",
        }

    def candidate_scan(*_args, **_kwargs) -> dict:
        return {
            "status": "PLOT_FRAME_CANDIDATES_FOUND",
            "candidates": [
                {
                    "pixel_bbox": list(box),
                    "candidate_type": candidate_type,
                    "score": score,
                }
                for box, candidate_type, score in candidate_boxes
            ],
        }

    monkeypatch.setattr(plot_region, "detect_plot_box", ambiguous_detection)
    monkeypatch.setattr(
        plot_region, "detect_plot_box_candidates", candidate_scan
    )


def _parent_panel() -> dict:
    return {
        "panel_id": "auto-02",
        "label": None,
        "bbox": [0, 0, IMAGE_SIZE[0], IMAGE_SIZE[1]],
        "bbox_coordinate_space": "IMAGE_PIXELS",
        "segmentation_provenance": "TEST_COMPOSITE_PARENT",
    }


def test_tier1_keeps_two_nearly_closed_frames_and_nms_skips_nested_wrapper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = tmp_path / "tier1-partial-frames-with-wrapper.png"
    image = Image.new("RGB", IMAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)

    # The two true subplots have ~0.78 top/right coverage. The larger
    # enclosing wrapper also passes Tier 1, but has weaker side support.
    wrapper_box = (60, 50, 1340, 550)
    _draw_partial_closed_frame(draw, wrapper_box, 0.73)
    for frame_box in FRAME_BOXES:
        _draw_partial_closed_frame(draw, frame_box, 0.78)
    image.save(image_path)

    _patch_ambiguous_scan(
        monkeypatch,
        [
            (FRAME_BOXES[0], "RECTANGULAR_FRAME", 0.86),
            (FRAME_BOXES[1], "RECTANGULAR_FRAME", 0.85),
            (wrapper_box, "RECTANGULAR_FRAME", 0.99),
        ],
    )

    split_panels, diagnostics = _split_failed_panel_plot_frames(
        image_path,
        [_parent_panel()],
        IMAGE_SIZE,
        max_panels=12,
    )

    assert len(split_panels) == 2, diagnostics
    assert len(diagnostics) == 1, diagnostics
    diagnostic = diagnostics[0]
    assert diagnostic["selected_tier"] == "TIER1"
    assert diagnostic["raw_candidate_count"] == 6
    assert diagnostic["nms_selected_count"] == 2
    assert diagnostic["candidate_count"] == 3
    assert [
        panel["plot_frame_bbox_pixels"] for panel in split_panels
    ] == [list(FRAME_BOXES[0]), list(FRAME_BOXES[1])]
    assert all(panel["plot_frame_tier"] == "TIER1" for panel in split_panels)
    assert all(panel["plot_box_coordinate_space"] == "PANEL_IMAGE_PIXELS" for panel in split_panels)

    for panel, frame_box in zip(split_panels, FRAME_BOXES):
        px0, py0, _, _ = panel["bbox"]
        x0, y0, x1, y1 = frame_box
        assert panel["plot_box"] == [
            x0 - px0, y0 - py0, x1 - px0, y1 - py0,
        ]


def test_tier2_splits_two_bottom_left_l_axes_and_preserves_panel_relative_boxes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = tmp_path / "tier2-open-l-axes.png"
    image = Image.new("RGB", IMAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)
    for frame_box in FRAME_BOXES:
        _draw_l_axis(draw, frame_box)
    image.save(image_path)

    # The unmodified single-frame detector must remain fail-closed on the
    # parallel pair of open-axis subplots.
    single_detection = plot_region.detect_plot_box(image_path)
    assert single_detection["status"] == "NEEDS_REVIEW", single_detection
    assert str(single_detection.get("reason", "")).startswith(
        ("MULTIPLE_", "NO_UNAMBIGUOUS_")
    )

    original_detect_plot_box = plot_region.detect_plot_box
    original_detect_plot_box_candidates = plot_region.detect_plot_box_candidates
    _patch_ambiguous_scan(
        monkeypatch,
        [
            (FRAME_BOXES[0], "OPEN_AXIS_CORNER", 0.88),
            (FRAME_BOXES[1], "OPEN_AXIS_CORNER", 0.87),
        ],
    )

    split_panels, diagnostics = _split_failed_panel_plot_frames(
        image_path,
        [_parent_panel()],
        IMAGE_SIZE,
        max_panels=12,
    )

    assert len(split_panels) == 2, diagnostics
    assert len(diagnostics) == 1, diagnostics
    diagnostic = diagnostics[0]
    assert diagnostic["selected_tier"] == "TIER2"
    assert diagnostic["raw_candidate_count"] == 4
    assert diagnostic["nms_selected_count"] == 2
    assert diagnostic["selected_candidate_tiers"] == ["TIER2", "TIER2"]
    assert all(
        panel["plot_frame_candidate_type"] == "OPEN_AXIS_CORNER"
        for panel in split_panels
    )
    assert [
        panel["plot_frame_bbox_pixels"] for panel in split_panels
    ] == [list(FRAME_BOXES[0]), list(FRAME_BOXES[1])]

    # The stored plot_box is already panel-relative; a single-panel crop also
    # remains independently detectable as one provisional L-axis plot.
    monkeypatch.setattr(plot_region, "detect_plot_box", original_detect_plot_box)
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box_candidates",
        original_detect_plot_box_candidates,
    )
    with Image.open(image_path) as source:
        for panel, frame_box in zip(split_panels, FRAME_BOXES):
            panel_box = panel["bbox"]
            crop_path = tmp_path / f"{panel['panel_id']}.png"
            with source.crop(tuple(panel_box)) as crop:
                crop.save(crop_path)
            px0, py0, _, _ = panel_box
            x0, y0, x1, y1 = frame_box
            expected_plot_box = [
                x0 - px0, y0 - py0, x1 - px0, y1 - py0,
            ]
            assert panel["plot_box"] == expected_plot_box
            local_detection = original_detect_plot_box(crop_path)
            assert local_detection["status"] == "PROVISIONAL_PLOT_BOX", (
                panel,
                local_detection,
            )
            assert local_detection["pixel_bbox"] == pytest.approx(
                expected_plot_box, abs=2
            )
