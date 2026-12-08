from __future__ import annotations

import random
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scientific_figure_data.panel_segmentation import detect_panel_regions
from scientific_figure_data.plot_region import (
    _deduplicate_plot_candidates,
    _integral_image,
    _integral_mean,
    detect_plot_box_candidates,
)


def _legacy_deduplicate(candidates: list[dict]) -> list[dict]:
    """Reference implementation of the pre-optimization greedy IoU pass."""
    def iou(first, second):
        ax0, ay0, ax1, ay1 = first
        bx0, by0, bx1, by1 = second
        ix0, iy0, ix1, iy1 = (
            max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
        )
        intersection = max(0, ix1 - ix0) * max(0, iy1 - iy0)
        area_a = max(1, ax1 - ax0) * max(1, ay1 - ay0)
        area_b = max(1, bx1 - bx0) * max(1, by1 - by0)
        return intersection / max(1, area_a + area_b - intersection)

    result = []
    for candidate in candidates:
        if any(
            iou(candidate["pixel_bbox"], prior["pixel_bbox"]) >= 0.72
            for prior in result
        ):
            continue
        result.append(candidate)
    return result


def _make_six_panel_figure(path: Path) -> None:
    image = Image.new("RGB", (2400, 1800), "white")
    draw = ImageDraw.Draw(image)
    x_starts = (90, 850, 1610)
    y_starts = (90, 960)
    for row, top in enumerate(y_starts):
        for column, left in enumerate(x_starts):
            right, bottom = left + 650, top + 620
            draw.rectangle(
                (left, top, right, bottom),
                outline=(24, 24, 24),
                width=5,
            )
            red_points = []
            blue_points = []
            for offset in range(45, 606, 5):
                red_points.append((
                    left + offset,
                    top + 330 - int(95 * np.sin(offset / 86.0 + column)),
                ))
                blue_points.append((
                    left + offset,
                    top + 260 - int(72 * np.cos(offset / 103.0 + row)),
                ))
            draw.line(red_points, fill=(205, 35 + 30 * column, 45), width=3)
            draw.line(blue_points, fill=(35, 80 + 25 * row, 205), width=3)
            for x, y in red_points[::18]:
                draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(205, 35, 45))
    image.save(path, format="PNG")


def test_integral_means_match_boolean_and_chroma_slice_means():
    rng = np.random.default_rng(20261208)
    mask = rng.random((47, 61)) > 0.73
    integral = _integral_image(mask)

    rgb = rng.integers(0, 256, size=(47, 61, 3), dtype=np.uint8)
    chroma = (
        rgb.max(axis=2).astype(np.int16)
        - rgb.min(axis=2).astype(np.int16)
    )
    chromatic_integral = _integral_image(chroma >= 32)

    for _ in range(200):
        y0 = int(rng.integers(0, 46))
        y1 = int(rng.integers(y0 + 1, 48))
        x0 = int(rng.integers(0, 60))
        x1 = int(rng.integers(x0 + 1, 62))
        assert _integral_mean(integral, y0, y1, x0, x1) == float(
            mask[y0:y1, x0:x1].mean()
        )
        expected_chroma = float((chroma[y0:y1, x0:x1] >= 32).mean())
        assert _integral_mean(
            chromatic_integral, y0, y1, x0, x1
        ) == expected_chroma


def test_spatial_iou_dedup_matches_legacy_greedy_result():
    rng = random.Random(20261208)
    width, height = 2400, 1800
    candidates = []
    for index in range(700):
        box_width = rng.randint(24, width // 2)
        box_height = rng.randint(24, height // 2)
        left = rng.randint(0, width - box_width)
        top = rng.randint(0, height - box_height)
        if index % 19 == 0:
            box_width = min(width - left, width * 3 // 4)
            box_height = min(height - top, height * 3 // 4)
        candidates.append({
            "id": index,
            "pixel_bbox": [left, top, left + box_width, top + box_height],
        })

    expected = _legacy_deduplicate(candidates)
    actual = _deduplicate_plot_candidates(candidates, width, height)
    assert [item["id"] for item in actual] == [
        item["id"] for item in expected
    ]


def test_cached_standard_and_relaxed_passes_are_result_equivalent(tmp_path: Path):
    image_path = tmp_path / "cached_plot.png"
    image = Image.new("RGB", (720, 520), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((54, 48, 666, 438), outline=(25, 25, 25), width=4)
    draw.line(
        [(90 + offset, 260 - int(100 * np.sin(offset / 80.0)))
         for offset in range(0, 540, 4)],
        fill=(205, 35, 45),
        width=3,
    )
    image.save(image_path, format="PNG")

    cache: dict = {}
    with Image.open(image_path) as source:
        crop = source.copy()
    try:
        standard_cached = detect_plot_box_candidates(
            image_path, _source_image=crop, _analysis_cache=cache
        )
        standard_uncached = detect_plot_box_candidates(image_path)
        assert standard_cached == standard_uncached

        relaxed_kwargs = {
            "max_candidates": 16,
            "minimum_line_fraction": 0.06,
            "minimum_adjacent_coverage": 0.34,
            "max_axis_lines": 48,
        }
        relaxed_cached = detect_plot_box_candidates(
            image_path,
            _source_image=crop,
            _analysis_cache=cache,
            **relaxed_kwargs,
        )
        relaxed_uncached = detect_plot_box_candidates(
            image_path, **relaxed_kwargs
        )
        assert relaxed_cached == relaxed_uncached
        assert "plot_region_prepared" in cache
    finally:
        crop.close()


def test_2400x1800_multi_panel_detection_stays_within_budget(tmp_path: Path):
    image_path = tmp_path / "six_panel_2400x1800.png"
    _make_six_panel_figure(image_path)

    started = time.perf_counter()
    frame_result = detect_plot_box_candidates(image_path, max_axis_lines=32)
    frame_seconds = time.perf_counter() - started
    assert frame_result["image_size"] == [2400, 1800]
    assert frame_result["status"] == "PLOT_FRAME_CANDIDATES_FOUND", frame_result
    assert frame_result["candidate_count"] >= 4, frame_result

    started = time.perf_counter()
    panel_result = detect_panel_regions(
        image_path,
        caption="Figure 1(A–F) compares six independent measurements.",
    )
    panel_seconds = time.perf_counter() - started
    assert panel_result["image_size"] == [2400, 1800]
    assert panel_result["panel_budget"] == 6, panel_result
    assert panel_result["panel_budget_source"] == "CAPTION_PANEL_LABELS"

    print(
        "2400x1800 six-panel benchmark: "
        f"detect_plot_box_candidates={frame_seconds:.3f}s; "
        f"detect_panel_regions={panel_seconds:.3f}s"
    )
    assert frame_seconds < 20.0, f"plot-frame detector exceeded 20s: {frame_seconds:.3f}s"
    assert panel_seconds < 60.0, f"panel segmentation exceeded 60s: {panel_seconds:.3f}s"
