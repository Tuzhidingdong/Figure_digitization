from __future__ import annotations

import math
import re
from pathlib import Path
from collections.abc import Sequence
from typing import Any

from .errors import OptionalDependencyError


def _polygon_bounds(polygon: Any) -> tuple[float, float, float, float] | None:
    try:
        points = [(float(point[0]), float(point[1])) for point in polygon]
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if len(points) < 3 or not all(
        math.isfinite(value) for point in points for value in point
    ):
        return None
    left = min(point[0] for point in points)
    top = min(point[1] for point in points)
    right = max(point[0] for point in points)
    bottom = max(point[1] for point in points)
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def _deduplicate_ocr_rows(
    ocr_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Collapse overlapping detections from repeated OCR passes.

    Repeated full-plot and row-crop passes often return two slightly different
    polygons for the same label. Keep the tightest credible polygon so the
    resulting exclusion box reflects the text itself, not the union of OCR
    detector jitter.
    """
    selected: list[tuple[tuple[float, float, float, float], dict[str, Any]]] = []
    for row in ocr_rows:
        bounds = _polygon_bounds(row.get("polygon"))
        if bounds is None:
            selected.append(((float("inf"), 0.0), row))
            continue
        left, top, right, bottom = bounds
        width, height = right - left, bottom - top
        center_y = (top + bottom) / 2.0
        duplicate_index = None
        for index, (existing_bounds, _) in enumerate(selected):
            if not all(math.isfinite(value) for value in existing_bounds):
                continue
            ex0, ey0, ex1, ey1 = existing_bounds
            ewidth, eheight = ex1 - ex0, ey1 - ey0
            existing_center_y = (ey0 + ey1) / 2.0
            overlap_width = max(0.0, min(right, ex1) - max(left, ex0))
            overlap_height = max(0.0, min(bottom, ey1) - max(top, ey0))
            if (
                overlap_width / max(1.0, min(width, ewidth)) >= 0.65
                and overlap_height / max(1.0, min(height, eheight)) >= 0.50
                and abs(center_y - existing_center_y)
                <= 0.45 * min(height, eheight)
            ):
                duplicate_index = index
                break
        area = width * height
        try:
            confidence = float(row.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            confidence = 0.0
        score = (area, -confidence)
        if duplicate_index is None:
            selected.append((bounds, row))
            continue
        old_bounds, old_row = selected[duplicate_index]
        old_area = (
            (old_bounds[2] - old_bounds[0]) * (old_bounds[3] - old_bounds[1])
        )
        try:
            old_confidence = float(old_row.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            old_confidence = 0.0
        if score < (old_area, -old_confidence):
            selected[duplicate_index] = (bounds, row)
    return [row for _, row in selected]


def _normalise_text_rows(
    ocr_rows: list[dict[str, Any]],
    plot_box: tuple[int, int, int, int],
    min_confidence: float,
) -> list[dict[str, Any]]:
    x0, y0, x1, y1 = plot_box
    plot_width, plot_height = x1 - x0, y1 - y0
    normalised = []
    for row in ocr_rows:
        bounds = _polygon_bounds(row.get("polygon"))
        if bounds is None:
            continue
        try:
            confidence = float(row.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(confidence) or confidence < min_confidence:
            continue
        left, top, right, bottom = bounds
        width, height = right - left, bottom - top
        if height < 3.0 or height > max(14.0, plot_height * 0.15):
            continue
        intersection_width = max(0.0, min(right, x1) - max(left, x0))
        intersection_height = max(0.0, min(bottom, y1) - max(top, y0))
        overlap = intersection_width * intersection_height / max(1.0, width * height)
        center_x, center_y = (left + right) / 2.0, (top + bottom) / 2.0
        if overlap < 0.70 or not (x0 <= center_x < x1 and y0 <= center_y < y1):
            continue
        normalised.append({
            "text": " ".join(str(row.get("text", "")).split()),
            "confidence": confidence,
            "bounds": bounds,
            "center_y": center_y,
            "height": height,
        })

    # OCR engines sometimes split one visual label into several word boxes.
    # Merge boxes sharing a baseline before checking their horizontal geometry.
    groups: list[list[dict[str, Any]]] = []
    for item in sorted(normalised, key=lambda value: (value["center_y"], value["bounds"][0])):
        match = None
        for group in reversed(groups[-4:]):
            group_top = min(value["bounds"][1] for value in group)
            group_bottom = max(value["bounds"][3] for value in group)
            group_center = (group_top + group_bottom) / 2.0
            group_height = group_bottom - group_top
            # Group adjacent OCR word boxes on the same baseline only.
            # Bounding boxes from consecutive legend rows may overlap vertically;
            # overlap alone must not merge distinct entries into one tall region.
            center_tolerance = max(
                2.0, 0.35 * min(item["height"], group_height)
            )
            if abs(item["center_y"] - group_center) <= center_tolerance:
                match = group
                break
        if match is None:
            groups.append([item])
        else:
            match.append(item)

    output = []
    for group in groups:
        left = min(item["bounds"][0] for item in group)
        top = min(item["bounds"][1] for item in group)
        right = max(item["bounds"][2] for item in group)
        bottom = max(item["bounds"][3] for item in group)
        width, height = right - left, bottom - top
        if width < max(4.0, height * 1.25):
            continue
        if width > plot_width * 0.90:
            continue
        output.append({
            "text": " ".join(item["text"] for item in sorted(
                group, key=lambda value: value["bounds"][0]
            )).strip(),
            "confidence": sum(item["confidence"] for item in group) / len(group),
            "box": [left, top, right, bottom],
            "height": height,
        })
    return output


def _contrast_mask(rgb, threshold: float = 18.0):
    import numpy as np

    values = rgb.astype(np.float32)
    background = np.percentile(values.reshape(-1, 3), 90, axis=0)
    distance = np.sqrt(np.mean((values - background) ** 2, axis=2))
    return distance >= float(threshold)


def _horizontal_ink_bands(rgb) -> list[tuple[int, int]]:
    """Find compact horizontal ink bands that may contain text rows.

    A row band needs distributed horizontal ink over multiple rows, which
    avoids treating a thin physical trace as a text line. The output is only
    used to focus OCR; it never independently authorizes an exclusion mask.
    """
    import numpy as np

    ink = _contrast_mask(rgb, threshold=14.0)
    height, width = ink.shape
    if height < 8 or width < 24:
        return []
    row_counts = ink.sum(axis=1)
    minimum_row_ink = max(8, round(width * 0.05))
    active_rows = np.flatnonzero(row_counts >= minimum_row_ink)
    if not active_rows.size:
        return []
    groups = np.split(
        active_rows,
        np.flatnonzero(np.diff(active_rows) > 3) + 1,
    )
    minimum_height = max(5, round(height * 0.018))
    maximum_height = max(14, round(height * 0.12))
    bands = []
    for group in groups:
        if not group.size:
            continue
        top, bottom = int(group[0]), int(group[-1]) + 1
        band_height = bottom - top
        if not minimum_height <= band_height <= maximum_height:
            continue
        if int(ink[top:bottom].sum()) < minimum_row_ink * minimum_height:
            continue
        bands.append((top, bottom))
    return bands


def _longest_horizontal_run(row_mask) -> int:
    import numpy as np

    columns = np.flatnonzero(row_mask)
    if not columns.size:
        return 0
    boundaries = np.flatnonzero(np.diff(columns) > 1) + 1
    groups = np.split(columns, boundaries)
    return max(int(group[-1] - group[0] + 1) for group in groups if group.size)


def _find_adjacent_swatch(
    rgb,
    plot_box: tuple[int, int, int, int],
    text_box: tuple[float, float, float, float],
    text_height: float,
    side: str,
    *,
    search_bounds: tuple[int, int, int, int] | None = None,
    exclude_text_boxes: Sequence[tuple[float, float, float, float]] | None = None,
) -> dict[str, Any] | None:
    import numpy as np

    search_x0, search_y0, search_x1, search_y1 = (
        search_bounds if search_bounds is not None else plot_box
    )
    text_x0, text_y0, text_x1, text_y1 = text_box
    plot_width = search_x1 - search_x0
    radius = max(8, min(round(plot_width * 0.18), round(text_height * 10.0)))
    vertical_pad = max(2, round(text_height * 0.30))
    y_start = max(search_y0, math.floor(text_y0) - vertical_pad)
    y_end = min(search_y1, math.ceil(text_y1) + vertical_pad)
    gap_exclusion = max(1, round(text_height * 0.12))

    if side == "left":
        x_start = max(search_x0, math.floor(text_x0) - radius)
        x_end = min(search_x1, math.floor(text_x0) - gap_exclusion)
    else:
        x_start = max(search_x0, math.ceil(text_x1) + gap_exclusion)
        x_end = min(search_x1, math.ceil(text_x1) + radius)
    if x_end <= x_start or y_end <= y_start:
        return None

    roi = rgb[y_start:y_end, x_start:x_end]
    ink = _contrast_mask(roi)
    if not bool(ink.any()):
        return None
    column_counts = ink.sum(axis=0)
    active_columns = np.flatnonzero(column_counts > 0)
    if not active_columns.size:
        return None

    dash_gap = max(1, round(text_height * 0.55))
    groups = np.split(
        active_columns,
        np.flatnonzero(np.diff(active_columns) > dash_gap + 1) + 1,
    )
    candidates = []
    # A dashed swatch may expose only one short dash before the OCR
    # polygon begins; accept compact horizontal fragments while still requiring
    # multiple source pixels, a bounded width, and sufficient column activity.
    minimum_width = max(6, round(text_height * 0.35))
    maximum_width = max(
        minimum_width,
        min(round(plot_width * 0.20), round(text_height * 10.0)),
    )
    adjacency_limit = max(3, round(text_height * 0.90))

    for group in groups:
        if not group.size:
            continue
        first, last = int(group[0]), int(group[-1])
        swatch_width = last - first + 1
        if not minimum_width <= swatch_width <= maximum_width:
            continue
        sample = ink[:, first:last + 1]
        active_rows = np.flatnonzero(sample.any(axis=1))
        if not active_rows.size:
            continue
        vertical_bands = np.split(
            active_rows,
            np.flatnonzero(np.diff(active_rows) > 1) + 1,
        )
        text_center = (text_y0 + text_y1) / 2.0 - y_start
        text_top = text_y0 - y_start
        text_bottom = text_y1 - y_start
        eligible_bands = []
        for band in vertical_bands:
            band_top = int(band[0])
            band_bottom = int(band[-1]) + 1
            overlap = max(
                0.0, min(float(band_bottom), text_bottom)
                - max(float(band_top), text_top),
            )
            distance = max(
                0.0, float(band_top) - text_bottom,
                text_top - float(band_bottom),
            )
            if overlap > 0.0 or distance <= 0.5 * text_height:
                center_distance = abs(
                    (band_top + band_bottom) / 2.0 - text_center
                )
                eligible_bands.append((
                    center_distance, -overlap, band_top, band_bottom,
                ))
        single_band_requires_compact_clip = False
        if len(vertical_bands) == 1:
            only_band = vertical_bands[0]
            compact_top = math.floor(text_top) - 1
            compact_bottom = math.ceil(text_bottom) + 1
            single_band_requires_compact_clip = (
                int(only_band[0]) < compact_top
                or int(only_band[-1]) + 1 > compact_bottom
            )
        if single_band_requires_compact_clip or (
            len(vertical_bands) == 1 and not eligible_bands
        ):
            # Touching rows can become one continuous band; trim it to this
            # OCR row before measuring so neighboring swatches cannot merge.
            selected_top = max(
                0, math.floor(text_y0) - 1 - y_start
            )
            selected_bottom = min(
                sample.shape[0], math.ceil(text_y1) + 1 - y_start
            )
            if selected_bottom <= selected_top:
                continue
            selected_sample = sample[selected_top:selected_bottom, :]
            selected_y_offset = selected_top
        elif eligible_bands:
            _, _, selected_top, selected_bottom = min(eligible_bands)
            selected_sample = sample[selected_top:selected_bottom, :]
            selected_y_offset = selected_top
        else:
            continue

        rows, columns = np.where(selected_sample)
        if not rows.size or rows.size < max(5, round(text_height * 0.35)):
            continue
        swatch_height = int(rows.max() - rows.min() + 1)
        marker_like = (
            swatch_width <= text_height * 2.0
            and swatch_height <= text_height * 1.25
        )
        if swatch_height > max(6, round(text_height * 0.90)) and not marker_like:
            continue
        active_fraction = len(np.unique(columns)) / max(1, swatch_width)
        if active_fraction < 0.25:
            continue
        absolute_left = x_start + first
        absolute_right = x_start + last + 1
        if side == "left":
            gap = max(0.0, text_x0 - absolute_right)
        else:
            gap = max(0.0, absolute_left - text_x1)
        if gap > adjacency_limit:
            continue

        absolute_top = y_start + selected_y_offset + int(rows.min())
        absolute_bottom = y_start + selected_y_offset + int(rows.max()) + 1
        candidate_area = max(
            1.0,
            float(absolute_right - absolute_left)
            * float(absolute_bottom - absolute_top),
        )
        overlaps_other_text = False
        for excluded_box in exclude_text_boxes or ():
            exclude_left, exclude_top, exclude_right, exclude_bottom = (
                float(value) for value in excluded_box
            )
            intersection_width = max(
                0.0,
                min(float(absolute_right), exclude_right)
                - max(float(absolute_left), exclude_left),
            )
            intersection_height = max(
                0.0,
                min(float(absolute_bottom), exclude_bottom)
                - max(float(absolute_top), exclude_top),
            )
            if intersection_width * intersection_height / candidate_area >= 0.25:
                overlaps_other_text = True
                break
        if overlaps_other_text:
            continue

        density_score = min(1.0, float(active_fraction) / 0.65)
        gap_score = max(0.0, 1.0 - gap / max(1.0, adjacency_limit))
        width_ratio = swatch_width / max(1.0, text_height)
        width_score = math.exp(-abs(width_ratio - 1.8) / 5.0)
        score = 0.45 * density_score + 0.30 * gap_score + 0.25 * width_score
        candidates.append({
            "box": [absolute_left, absolute_top, absolute_right, absolute_bottom],
            "gap_pixels": round(gap, 2),
            "active_column_fraction": round(float(active_fraction), 4),
            "confidence": round(float(score), 4),
            "side": side,
        })
    return max(candidates, key=lambda item: item["confidence"]) if candidates else None


def _crosses_long_plot_stroke(
    rgb,
    plot_box: tuple[int, int, int, int],
    vertical_box: tuple[int, int],
) -> bool:
    x0, y0, x1, y1 = plot_box
    top = max(y0, int(vertical_box[0]))
    bottom = min(y1, int(vertical_box[1]))
    if bottom <= top:
        return False
    band = rgb[top:bottom, x0:x1]
    ink = _contrast_mask(band)
    minimum_run = max(12, round((x1 - x0) * 0.55))
    if any(_longest_horizontal_run(row) >= minimum_run for row in ink):
        return True

    # Also find a single 8-connected diagonal stroke spanning most of the plot.
    # Summing active columns would incorrectly treat separate letter glyphs as
    # one long curve, so require actual pixel connectivity here.
    import numpy as np

    visited = np.zeros(ink.shape, dtype=bool)
    height, width = ink.shape
    for start_y, start_x in np.argwhere(ink):
        if visited[start_y, start_x]:
            continue
        stack = [(int(start_y), int(start_x))]
        visited[start_y, start_x] = True
        min_x = max_x = int(start_x)
        min_y = max_y = int(start_y)
        pixel_count = 0
        while stack:
            current_y, current_x = stack.pop()
            pixel_count += 1
            min_x = min(min_x, current_x)
            max_x = max(max_x, current_x)
            min_y = min(min_y, current_y)
            max_y = max(max_y, current_y)
            for next_y in range(max(0, current_y - 1), min(height, current_y + 2)):
                for next_x in range(max(0, current_x - 1), min(width, current_x + 2)):
                    if ink[next_y, next_x] and not visited[next_y, next_x]:
                        visited[next_y, next_x] = True
                        stack.append((next_y, next_x))
        component_width = max_x - min_x + 1
        if (
            component_width >= minimum_run
            and pixel_count >= max(12, round(component_width * 0.55))
        ):
            return True
    return False


def _candidate_box(
    text_box: tuple[float, float, float, float],
    swatch_box: list[int] | None,
    plot_box: tuple[int, int, int, int],
    text_height: float,
) -> list[int]:
    x0, y0, x1, y1 = plot_box
    left, top, right, bottom = text_box
    if swatch_box is not None:
        left = min(left, swatch_box[0])
        top = min(top, swatch_box[1])
        right = max(right, swatch_box[2])
        bottom = max(bottom, swatch_box[3])
    # A legend swatch is a compound visual: short line, marker and antialiased
    # shoulders can extend beyond the OCR polygon and detected swatch bounds.
    # Add a compact same-row safety margin while retaining the independent
    # 8% safe-area and long-plot-stroke guards below.
    pad_x = max(1, round(text_height * 0.35))
    pad_y = max(1, round(text_height * 0.25))
    return [
        max(x0, math.floor(left) - pad_x),
        max(y0, math.floor(top) - pad_y),
        min(x1, math.ceil(right) + pad_x),
        min(y1, math.ceil(bottom) + pad_y),
    ]


def detect_inplot_legend_exclusion(
    image_path: str | Path,
    plot_box: tuple[int, int, int, int],
    *,
    ocr_rows: list[dict[str, Any]] | None = None,
    min_ocr_confidence: float = 0.40,
) -> dict[str, Any]:
    """Detect conservative in-plot legend rows from OCR text and adjacent swatches.

    Only paired text-plus-short-ink evidence can produce an exclusion box.
    Text-only annotations, long plot strokes, and oversized boxes are retained
    as rejected diagnostics rather than being masked.
    """
    import numpy as np
    from PIL import Image

    x0, y0, x1, y1 = [int(value) for value in plot_box]
    if x1 <= x0 or y1 <= y0:
        raise ValueError("plot_box must have positive width and height")

    ocr_status = "INJECTED_TEST_OR_CALLER_ROWS"
    ocr_error = None
    ocr_scale_factor = 1
    ocr_preprocessing = "NONE"
    ocr_passes: list[dict[str, Any]] = []
    ocr_raw_text_rows: list[dict[str, Any]] = []
    with Image.open(image_path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)

    if ocr_rows is None:
        from tempfile import TemporaryDirectory

        from PIL import ImageOps

        from .ocr import run_ocr

        try:
            # Detect high-ink horizontal bands to re-run OCR on compact strips.
            # The band detector only focuses OCR; paired text+swatch evidence
            # remains mandatory before a mask can be accepted.
            plot_rgb = rgb[y0:y1, x0:x1]
            bands = _horizontal_ink_bands(plot_rgb)
            ocr_scale_factor = 3
            ocr_rows = []
            with TemporaryDirectory(prefix="v5-legend-ocr-") as temporary_dir:
                full_crop = Image.fromarray(plot_rgb)
                full_enhanced = ImageOps.autocontrast(
                    full_crop.convert("L")
                ).convert("RGB")
                full_enlarged = full_enhanced.resize(
                    (
                        max(1, full_enhanced.width * ocr_scale_factor),
                        max(1, full_enhanced.height * ocr_scale_factor),
                    ),
                    Image.Resampling.LANCZOS,
                )
                full_path = Path(temporary_dir) / "legend_plot_crop.png"
                full_enlarged.save(full_path)
                full_rows = run_ocr(full_path)
                ocr_passes.append({"pass": "full_plot", "raw_row_count": len(full_rows)})
                for row in full_rows:
                    try:
                        polygon = [
                            [
                                x0 + float(point[0]) / ocr_scale_factor,
                                y0 + float(point[1]) / ocr_scale_factor,
                            ]
                            for point in row.get("polygon", [])
                        ]
                    except (TypeError, ValueError, IndexError, OverflowError):
                        continue
                    ocr_rows.append({**row, "polygon": polygon})
                    bounds = _polygon_bounds(polygon)
                    if bounds is not None:
                        ocr_raw_text_rows.append({
                            "pass": "full_plot",
                            "text": " ".join(str(row.get("text", "")).split()),
                            "confidence": float(row.get("confidence", 0.0) or 0.0),
                            "box": [round(float(value), 2) for value in bounds],
                        })

                for index, (band_top, band_bottom) in enumerate(bands):
                    vertical_pad = max(5, round((band_bottom - band_top) * 0.45))
                    crop_top = max(0, band_top - vertical_pad)
                    crop_bottom = min(
                        plot_rgb.shape[0], band_bottom + vertical_pad
                    )
                    strip = Image.fromarray(plot_rgb[crop_top:crop_bottom])
                    enhanced_strip = ImageOps.autocontrast(
                        strip.convert("L")
                    ).convert("RGB")
                    enlarged_strip = enhanced_strip.resize(
                        (
                            max(1, enhanced_strip.width * ocr_scale_factor),
                            max(1, enhanced_strip.height * ocr_scale_factor),
                        ),
                        Image.Resampling.LANCZOS,
                    )
                    strip_path = Path(temporary_dir) / f"legend_band_{index:02d}.png"
                    enlarged_strip.save(strip_path)
                    strip_rows = run_ocr(strip_path)
                    ocr_passes.append({
                        "pass": f"horizontal_band_{index}",
                        "band_plot_local": [band_top, band_bottom],
                        "raw_row_count": len(strip_rows),
                    })
                    for row in strip_rows:
                        try:
                            polygon = [
                                [
                                    x0 + float(point[0]) / ocr_scale_factor,
                                    y0 + crop_top + float(point[1]) / ocr_scale_factor,
                                ]
                                for point in row.get("polygon", [])
                            ]
                        except (TypeError, ValueError, IndexError, OverflowError):
                            continue
                        ocr_rows.append({**row, "polygon": polygon})
                        bounds = _polygon_bounds(polygon)
                        if bounds is not None:
                            ocr_raw_text_rows.append({
                                "pass": f"horizontal_band_{index}",
                                "text": " ".join(str(row.get("text", "")).split()),
                                "confidence": float(row.get("confidence", 0.0) or 0.0),
                                "box": [round(float(value), 2) for value in bounds],
                            })
            ocr_status = "OCR_COMPLETED_WITH_HORIZONTAL_BAND_PASSES"
            ocr_preprocessing = (
                "PLOT_CROP_GRAYSCALE_AUTOCONTRAST_3X_AND_ROW_BAND_OCR"
            )
        except (
            ImportError,
            OSError,
            OverflowError,
            OptionalDependencyError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as exc:  # OCR failure must never trigger a mask.
            ocr_rows = []
            ocr_status = "OCR_UNAVAILABLE"
            ocr_error = f"{type(exc).__name__}: {exc}"[:240]

    if ocr_status == "INJECTED_TEST_OR_CALLER_ROWS":
        for row in ocr_rows:
            bounds = _polygon_bounds(row.get("polygon"))
            if bounds is not None:
                try:
                    raw_confidence = float(row.get("confidence", 0.0) or 0.0)
                except (TypeError, ValueError, OverflowError):
                    raw_confidence = 0.0
                ocr_raw_text_rows.append({
                    "pass": "injected",
                    "text": " ".join(str(row.get("text", "")).split()),
                    "confidence": raw_confidence,
                    "box": [round(float(value), 2) for value in bounds],
                })
    ocr_rows = _deduplicate_ocr_rows(ocr_rows)
    text_rows = _normalise_text_rows(
        ocr_rows, (x0, y0, x1, y1), min_ocr_confidence
    )
    candidates = []
    boxes = []
    plot_area = max(1, (x1 - x0) * (y1 - y0))

    for text_row in text_rows:
        left, top, right, bottom = text_row["box"]
        text_box = (left, top, right, bottom)
        text_height = max(1.0, bottom - top)
        exclude_text_boxes = [
            tuple(other_row["box"])
            for other_row in text_rows
            if other_row is not text_row
        ]
        left_swatch = _find_adjacent_swatch(
            rgb, (x0, y0, x1, y1), text_box, text_height, "left",
            exclude_text_boxes=exclude_text_boxes,
        )
        right_swatch = _find_adjacent_swatch(
            rgb, (x0, y0, x1, y1), text_box, text_height, "right",
            exclude_text_boxes=exclude_text_boxes,
        )
        swatch = max(
            (item for item in (left_swatch, right_swatch) if item is not None),
            key=lambda item: item["confidence"],
            default=None,
        )
        swatch_box = swatch["box"] if swatch is not None else None
        box = _candidate_box(text_box, swatch_box, (x0, y0, x1, y1), text_height)
        box_width = max(0, box[2] - box[0])
        box_height = max(0, box[3] - box[1])
        area_fraction = box_width * box_height / plot_area
        long_stroke = _crosses_long_plot_stroke(
            rgb, (x0, y0, x1, y1), (box[1], box[3])
        )
        pairing_score = (
            0.45 * float(text_row["confidence"])
            + 0.55 * float(swatch["confidence"])
            if swatch is not None else 0.0
        )
        rejection_reason = None
        trigger_reason = None
        accepted = False

        if long_stroke:
            rejection_reason = "LONG_PLOT_STROKE_CROSSES_TEXT_ROW"
        elif swatch is None:
            rejection_reason = "NO_ADJACENT_SHORT_SWATCH"
        elif area_fraction > 0.08 or box_width > (x1 - x0) * 0.72:
            rejection_reason = "EXCLUSION_BOX_EXCEEDS_SAFE_AREA"
        elif pairing_score < 0.62:
            rejection_reason = "TEXT_SWATCH_PAIR_CONFIDENCE_TOO_LOW"
        else:
            accepted = True
            trigger_reason = "HORIZONTAL_TEXT_PAIRED_WITH_ADJACENT_SHORT_SWATCH"
            boxes.append(box)

        candidates.append({
            "box": box,
            "text": text_row["text"],
            "confidence": round(float(pairing_score), 4),
            "ocr_confidence": round(float(text_row["confidence"]), 4),
            "swatch": swatch,
            "accepted": accepted,
            "trigger_reason": trigger_reason,
            "rejection_reason": rejection_reason,
            "pixels_removed": 0,
        })

    if ocr_status == "OCR_UNAVAILABLE":
        status, reason = "OCR_UNAVAILABLE", "OCR_EXECUTION_FAILED_NO_MASK_APPLIED"
    elif boxes:
        status, reason = "LEGEND_EXCLUSION_DETECTED", "PAIRED_TEXT_AND_SWATCH_EVIDENCE"
    elif not text_rows:
        status, reason = "NO_IN_PLOT_TEXT_ROWS", "NO_HORIZONTAL_TEXT_INSIDE_PLOT_BOX"
    else:
        status, reason = "NO_LEGEND_PAIR_FOUND", "NO_SAFE_TEXT_AND_SWATCH_PAIR"
    return {
        "status": status,
        "reason": reason,
        "ocr_status": ocr_status,
        "ocr_error": ocr_error,
        "ocr_scale_factor": ocr_scale_factor,
        "ocr_preprocessing": ocr_preprocessing,
        "ocr_passes": ocr_passes,
        "ocr_raw_text_rows": ocr_raw_text_rows,
        "ocr_text_rows": [
            {
                "text": item["text"],
                "confidence": round(float(item["confidence"]), 4),
                "box": [
                    round(float(value), 2) for value in item["box"]
                ],
            }
            for item in text_rows
        ],
        "legend_exclusion_boxes": boxes,
        "candidates": candidates,
        "pixels_removed_total": 0,
        "min_ocr_confidence": float(min_ocr_confidence),
    }


def apply_legend_exclusion_boxes(
    mask,
    plot_box: tuple[int, int, int, int],
    boxes: list[list[int]],
) -> list[int]:
    """Hard-remove accepted absolute half-open boxes from a plot-local mask."""
    x0, y0, x1, y1 = [int(value) for value in plot_box]
    if mask.ndim != 2 or mask.shape != (y1 - y0, x1 - x0):
        raise ValueError("mask shape must match the plot_box extent")
    removed = []
    for values in boxes:
        if len(values) != 4:
            raise ValueError("legend exclusion boxes must contain four coordinates")
        bx0, by0, bx1, by1 = [int(value) for value in values]
        left, top = max(x0, bx0), max(y0, by0)
        right, bottom = min(x1, bx1), min(y1, by1)
        if right <= left or bottom <= top:
            removed.append(0)
            continue
        region = mask[top - y0:bottom - y0, left - x0:right - x0]
        count = int(region.sum())
        region[:] = False
        removed.append(count)
    return removed



def _is_eligible_panel_legend_text(
    value: Any,
    profile_exclude_patterns: Any = None,
    *,
    allow_duration: bool = False,
) -> bool:
    """Apply the deterministic text-only legend gate shared by CV and VLM paths."""
    text = " ".join(str(value or "").split()).strip()
    pure_color_pattern = re.compile(
        r"(?:(?:light|dark|bright|deep|pale)[\s-]+)?"
        r"(?:red|blue|green|yellow|orange|purple|violet|cyan|magenta|pink|brown|"
        r"black|white|gray|grey|teal|navy|olive|maroon|lime|silver|gold)",
        re.IGNORECASE,
    )
    if pure_color_pattern.fullmatch(text):
        return False
    numeric_pattern = re.compile(
        r"^[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
        r"(?:[eE][+\-]?\d+)?(?:\s*(?:\^\s*[+\-]?\d+|[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?$"
    )
    panel_pattern = re.compile(r"^\(?[A-Za-z]\)?$")
    duration_only_pattern = re.compile(
        r"^[\s]*[+\-−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)\s*"
        r"(?:ms|s|sec|secs|second|seconds|min|mins|minute|minutes|"
        r"h|hr|hrs|hour|hours|d|day|days)\s*$",
        re.IGNORECASE,
    )
    multiplier_annotation_pattern = re.compile(r"^\d+(?:[.,]\d+)?\s*[xX×]$")
    numeric_unit_clause_pattern = re.compile(
        r"^[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
        r"(?:[eE][+\-]?\d+)?\s*"
        r"[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*"
        r"(?:\s+[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*)*$"
    )
    numeric_unit_space_segment_pattern = re.compile(
        r"[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
        r"(?:[eE][+\-]?\d+)?\s+"
        r"[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*"
        r"(?:\s+[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*)*",
        re.IGNORECASE,
    )
    statistical_summary_pattern = re.compile(
        r"(?:=|≈)\s*[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
    )
    colon_numeric_annotation_pattern = re.compile(
        r"[:：]\s*[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
    )
    leading_statistical_value_pattern = re.compile(
        r"^(?:avg\.?|average|mean|median|std\.?|sd)\s+"
        r"[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))",
        re.IGNORECASE,
    )
    axis_unit_title_pattern = re.compile(
        r"(?i)^[A-Za-z][A-Za-z0-9 /_-]{1,48}\s*\([^)]*"
        r"(?:[\^\{\-−]\s*\d|[⁻¹²³]|%)"
        r"[^)]*\)$"
    )
    trailing_parenthetical_unit_pattern = re.compile(r"\s*\([^)]{1,20}\)\s*$")
    generic_axis_words = {
        "volt", "volts", "voltage", "potential", "time", "cycle", "cycles",
        "capacity", "efficiency", "intensity", "current", "frequency",
        "wavelength", "temperature", "absorbance", "retention",
    }
    generic_axis_phrases = {
        "cycle number", "cycle life", "scan rate", "flow rate",
        "sample number", "iteration number",
    }

    def excluded_by_profile() -> bool:
        if not isinstance(profile_exclude_patterns, (list, tuple)):
            return False
        for pattern in profile_exclude_patterns:
            try:
                if re.search(str(pattern), text, flags=re.IGNORECASE):
                    return True
            except re.error:
                continue
        return False

    def space_separated_numeric_unit_segments() -> bool:
        position = 0
        segment_count = 0
        while position < len(text):
            while position < len(text) and text[position].isspace():
                position += 1
            if position >= len(text):
                break
            match = numeric_unit_space_segment_pattern.match(text, position)
            if match is None:
                return False
            segment_count += 1
            position = match.end()
        return segment_count >= 2

    if (
        excluded_by_profile()
        or not text
        or numeric_pattern.fullmatch(text)
        or (duration_only_pattern.fullmatch(text) and not allow_duration)
        or panel_pattern.fullmatch(text)
        or multiplier_annotation_pattern.fullmatch(text)
    ):
        return False
    if (
        statistical_summary_pattern.search(text)
        or colon_numeric_annotation_pattern.search(text)
        or leading_statistical_value_pattern.search(text)
        or axis_unit_title_pattern.fullmatch(text)
    ):
        return False
    axis_phrase = trailing_parenthetical_unit_pattern.sub("", text).strip()
    normalized_word = re.sub(r"[^a-z]", "", axis_phrase.casefold())
    normalized_phrase = " ".join(
        re.sub(r"[^a-z0-9]+", " ", axis_phrase.casefold()).split()
    )
    if (
        normalized_word in generic_axis_words
        or normalized_phrase in generic_axis_phrases
    ):
        return False
    if not any(character.isalpha() for character in text):
        return False

    clauses = re.split(
        r"\s*(?:[,;@])\s*|\s+\b(?:for|at|and)\b\s+",
        text,
        flags=re.IGNORECASE,
    )
    if not allow_duration and (
        (
            len(clauses) >= 2
            and all(
                numeric_unit_clause_pattern.fullmatch(clause.strip())
                for clause in clauses
            )
        )
        or space_separated_numeric_unit_segments()
    ):
        return False
    return sum(character.isalnum() for character in text) >= 2


def extract_panel_legend_entries(
    image_path: Path,
    plot_box: tuple[int, int, int, int] | None,
    ocr_rows: list[dict] | None,
    legend_exclusion: dict | None = None,
) -> list[dict]:
    """Read panel legend identities without changing pixel-exclusion decisions.

    Exclusion candidates are identity evidence only. Rejected candidates with a
    valid swatch may be read, but no exclusion boxes are created or applied.
    """
    import numpy as np
    from PIL import Image

    try:
        with Image.open(Path(image_path)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except (ImportError, OSError, TypeError, ValueError):
        return []

    image_height, image_width = rgb.shape[:2]
    full_bounds = (0, 0, image_width, image_height)
    try:
        panel_box = (
            tuple(round(float(value)) for value in plot_box)
            if isinstance(plot_box, (list, tuple)) and len(plot_box) == 4
            else None
        )
    except (TypeError, ValueError, OverflowError):
        panel_box = None
    if panel_box is not None and (
        panel_box[2] <= panel_box[0] or panel_box[3] <= panel_box[1]
    ):
        panel_box = None

    def coerce_box(value: Any) -> list[float] | None:
        try:
            values = [float(item) for item in value]
        except (TypeError, ValueError, OverflowError):
            return None
        if len(values) != 4 or not all(math.isfinite(item) for item in values):
            return None
        if values[2] <= values[0] or values[3] <= values[1]:
            return None
        return values

    def row_box(row: dict) -> list[float] | None:
        polygon_box = _polygon_bounds(row.get("polygon"))
        if polygon_box is not None:
            return [float(value) for value in polygon_box]
        return coerce_box(row.get("box"))

    def clean_text(value: Any) -> str:
        return " ".join(str(value or "").split()).strip()

    profile_exclude_patterns = (
        legend_exclusion.get("profile_exclude_patterns")
        if isinstance(legend_exclusion, dict) else None
    )

    duration_pattern = re.compile(
        r"^\s*[+\-−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)\s*"
        r"(?P<unit>ms|s|sec|secs|second|seconds|min|mins|minute|minutes|"
        r"h|hr|hrs|hour|hours|d|day|days)\s*$",
        re.IGNORECASE,
    )

    def duration_key(value: Any) -> str | None:
        match = duration_pattern.fullmatch(clean_text(value))
        return match.group("unit").casefold() if match else None

    # A duration is a legitimate series identity only when it belongs to a
    # grouped, independently swatched set. A lone "5 min" annotation remains
    # excluded. Geometry is checked before granting the group exception.
    swatched_duration_rows: dict[str, set[tuple[str, tuple[float, ...]]]] = {}
    detector_candidates = (
        legend_exclusion.get("candidates")
        if isinstance(legend_exclusion, dict) else None
    )
    for candidate in detector_candidates if isinstance(detector_candidates, list) else []:
        if not isinstance(candidate, dict) or not isinstance(candidate.get("swatch"), dict):
            continue
        key = duration_key(candidate.get("text"))
        candidate_box = coerce_box(candidate.get("box"))
        if key and candidate_box is not None:
            identity = (clean_text(candidate.get("text")).casefold(), tuple(candidate_box))
            swatched_duration_rows.setdefault(key, set()).add(identity)

    raw_rows = ocr_rows if isinstance(ocr_rows, list) else []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        text = clean_text(row.get("text"))
        key = duration_key(text)
        box = row_box(row)
        if key is None or box is None:
            continue
        left, top, right, bottom = box
        if right - left < bottom - top:
            continue
        exclude_text_boxes = [
            tuple(other_box)
            for other_row in raw_rows
            if other_row is not row and isinstance(other_row, dict)
            for other_box in (row_box(other_row),)
            if other_box is not None
        ]
        adjacent = [
            _find_adjacent_swatch(
                rgb, panel_box or full_bounds,
                (left, top, right, bottom), max(3.0, bottom - top),
                side, search_bounds=full_bounds,
                exclude_text_boxes=exclude_text_boxes,
            )
            for side in ("left", "right")
        ]
        if any(swatch is not None for swatch in adjacent):
            identity = (
                text.casefold(),
                tuple(round(float(value), 2) for value in box),
            )
            swatched_duration_rows.setdefault(key, set()).add(identity)
    swatched_duration_counts = {
        key: len(rows) for key, rows in swatched_duration_rows.items()
    }

    def eligible_text(
        value: Any, box: list[float] | None, *, allow_duration: bool = False,
    ) -> bool:
        text = clean_text(value)
        if not _is_eligible_panel_legend_text(
            text, profile_exclude_patterns, allow_duration=allow_duration,
        ):
            return False
        if box is None or panel_box is None:
            return True
        x0, _y0, x1, y1 = panel_box
        left, top, right, bottom = box
        center_x = (left + right) / 2.0
        center_y = (top + bottom) / 2.0
        width = right - left
        height = bottom - top
        if center_y > y1:
            return False
        vertical_axis_band = height > max(10.0, width * 1.15)
        side_margin = max(18.0, (x1 - x0) * 0.20)
        return not (
            vertical_axis_band and (
                (center_x < x0 and x0 - center_x <= side_margin)
                or (center_x > x1 and center_x - x1 <= side_margin)
            )
        )

    def sample_color(
        box: list[float],
        *,
        chroma_threshold: float = 24.0,
        require_chromatic: bool = False,
        direct_text: bool = False,
    ) -> list[int] | None:
        left = max(0, math.floor(box[0]))
        top = max(0, math.floor(box[1]))
        right = min(image_width, math.ceil(box[2]))
        bottom = min(image_height, math.ceil(box[3]))
        if right <= left or bottom <= top:
            return None
        pixels = rgb[top:bottom, left:right].reshape(-1, 3).astype(np.float32)
        if not len(pixels):
            return None
        distance = np.sqrt(((pixels - 255.0) ** 2).mean(axis=1))
        ink = pixels[distance >= 18.0]
        if not len(ink):
            return None
        chroma = ink.max(axis=1) - ink.min(axis=1)
        chromatic = ink[chroma >= float(chroma_threshold)]
        if direct_text:
            if len(chromatic) < 6 or len(chromatic) / max(1, len(ink)) < 0.25:
                return None
            selected = chromatic
        elif require_chromatic:
            if len(chromatic) < 3:
                return None
            selected = chromatic
        else:
            selected = (
                chromatic
                if len(chromatic) >= max(3, int(len(ink) * 0.15))
                else ink
            )
        return [
            round(value)
            for value in np.median(selected, axis=0)
        ]

    entries: list[dict] = []

    def append_entry(text: str, box: list[float], color: list[int] | None, source: str):
        entries.append({
            "text": clean_text(text),
            "box": [round(float(value), 2) for value in box],
            "color_rgb": color,
            "source": source,
        })

    candidates = (
        legend_exclusion.get("candidates")
        if isinstance(legend_exclusion, dict) else None
    )
    for candidate in candidates if isinstance(candidates, list) else []:
        if not isinstance(candidate, dict):
            continue
        text = clean_text(candidate.get("text"))
        swatch = candidate.get("swatch")
        swatch = swatch if isinstance(swatch, dict) else {}
        swatch_box = coerce_box(swatch.get("box"))
        candidate_box = coerce_box(candidate.get("box")) or swatch_box
        if not text or swatch_box is None:
            continue
        duration_unit = duration_key(text)
        allow_duration = bool(
            duration_unit and (
                swatched_duration_counts.get(duration_unit, 0) >= 2
                or swatch_box is not None
            )
        )
        if not eligible_text(text, candidate_box, allow_duration=allow_duration):
            continue
        color = sample_color(swatch_box, chroma_threshold=24.0)
        append_entry(text, candidate_box, color, "INPLOT_SWATCH")

    raw_rows = ocr_rows if isinstance(ocr_rows, list) else []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        text = clean_text(row.get("text"))
        box = row_box(row)
        if box is None:
            continue
        left, top, right, bottom = box
        width, height = right - left, bottom - top
        center_x = (left + right) / 2.0
        center_y = (top + bottom) / 2.0
        horizontal = width >= height
        above_plot = panel_box is not None and center_y < panel_box[1]
        right_of_plot = (
            panel_box is not None and center_x > panel_box[2] and horizontal
        )

        exclude_text_boxes = [
            tuple(other_box)
            for other_row in raw_rows
            if other_row is not row and isinstance(other_row, dict)
            for other_box in (row_box(other_row),)
            if other_box is not None
        ]
        adjacent = []
        if horizontal:
            for side in ("left", "right"):
                swatch = _find_adjacent_swatch(
                    rgb,
                    panel_box or full_bounds,
                    (left, top, right, bottom),
                    max(3.0, height),
                    side,
                    search_bounds=full_bounds,
                    exclude_text_boxes=exclude_text_boxes,
                )
                if swatch is not None:
                    adjacent.append(swatch)

        duration_unit = duration_key(text)
        allow_duration = bool(
            duration_unit and (
                swatched_duration_counts.get(duration_unit, 0) >= 2
                or bool(adjacent)
            )
        )
        if not eligible_text(text, box, allow_duration=allow_duration):
            continue

        if (above_plot or right_of_plot) and horizontal and adjacent:
            selected_swatch = max(
                adjacent, key=lambda item: float(item.get("confidence", 0.0))
            )
            color = sample_color(
                selected_swatch["box"],
                chroma_threshold=24.0,
                require_chromatic=False,
            )
            if color is not None:
                append_entry(text, box, color, "OUT_OF_PLOT_SWATCH")
                continue

        inside_plot = (
            panel_box is not None
            and panel_box[0] <= center_x <= panel_box[2]
            and panel_box[1] <= center_y <= panel_box[3]
        )
        if inside_plot and horizontal and adjacent:
            selected_swatch = max(
                adjacent, key=lambda item: float(item.get("confidence", 0.0))
            )
            color = sample_color(
                selected_swatch["box"],
                chroma_threshold=24.0,
                require_chromatic=False,
            )
            if color is not None:
                append_entry(text, box, color, "INPLOT_SWATCH")
                continue
        if (
            horizontal
            and panel_box is not None
            and (inside_plot or above_plot)
            and not adjacent
        ):
            color = sample_color(
                box,
                chroma_threshold=35.0,
                direct_text=True,
            )
            if color is not None:
                append_entry(text, box, color, "CHROMATIC_TEXT_DIRECT")

    priority = {
        "INPLOT_SWATCH": 0,
        "OUT_OF_PLOT_SWATCH": 1,
        "CHROMATIC_TEXT_DIRECT": 2,
    }

    def normalised_text(value: str) -> str:
        return " ".join(value.casefold().split())

    def center(box: list[float]) -> tuple[float, float]:
        return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)

    deduplicated: list[dict] = []
    for entry in entries:
        key = normalised_text(entry["text"])
        cx, cy = center(entry["box"])
        match_index = None
        for index, existing in enumerate(deduplicated):
            if normalised_text(existing["text"]) != key:
                continue
            ex, ey = center(existing["box"])
            tolerance = max(
                8.0,
                1.5 * max(
                    entry["box"][3] - entry["box"][1],
                    existing["box"][3] - existing["box"][1],
                ),
            )
            if math.hypot(cx - ex, cy - ey) <= tolerance:
                match_index = index
                break
        if match_index is None:
            deduplicated.append(entry)
        elif priority[entry["source"]] < priority[deduplicated[match_index]["source"]]:
            deduplicated[match_index] = entry

    return deduplicated
