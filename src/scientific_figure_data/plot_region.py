from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from typing import Any


def _integral_image(mask):
    """Build a uint32 summed-area table for a bounded analysis raster."""
    import numpy as np

    height, width = mask.shape
    integral = np.zeros((height + 1, width + 1), dtype=np.uint32)
    np.cumsum(mask, axis=0, dtype=np.uint32, out=integral[1:, 1:])
    np.cumsum(
        integral[1:, 1:], axis=1, dtype=np.uint32, out=integral[1:, 1:]
    )
    return integral


def _integral_mean(integral, y0: int, y1: int, x0: int, x1: int) -> float:
    """Return the mean of a half-open rectangle using four table reads."""
    area = (y1 - y0) * (x1 - x0)
    if area <= 0:
        return 0.0
    total = (
        int(integral[y1, x1])
        - int(integral[y0, x1])
        - int(integral[y1, x0])
        + int(integral[y0, x0])
    )
    return total / float(area)


def _intersection_over_union(first, second) -> float:
    ax0, ay0, ax1, ay1 = first
    bx0, by0, bx1, by1 = second
    ix0, iy0, ix1, iy1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
    intersection = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    area_a = max(1, ax1 - ax0) * max(1, ay1 - ay0)
    area_b = max(1, bx1 - bx0) * max(1, by1 - by0)
    return intersection / max(1, area_a + area_b - intersection)


def _deduplicate_plot_candidates(candidates, width: int, height: int):
    """Preserve greedy IoU suppression while comparing only nearby boxes.

    Oversized boxes are kept in a fallback list so every possible overlapping
    pair is still considered. The grid is only a broad phase: the original
    0.72 IoU threshold remains the sole suppression criterion.
    """
    if not candidates:
        return []

    cell_size = max(32, min(width, height) // 24)
    max_cells_per_box = 256
    buckets: dict[tuple[int, int], list[int]] = {}
    oversized_indices: list[int] = []
    deduplicated = []

    for candidate in candidates:
        box = candidate["pixel_bbox"]
        x0, y0, x1, y1 = [int(value) for value in box]
        grid_x0, grid_y0 = x0 // cell_size, y0 // cell_size
        grid_x1 = max(x0, x1 - 1) // cell_size
        grid_y1 = max(y0, y1 - 1) // cell_size
        cell_count = (grid_x1 - grid_x0 + 1) * (grid_y1 - grid_y0 + 1)

        candidate_cells = None
        if cell_count <= max_cells_per_box:
            candidate_cells = [
                (gx, gy)
                for gy in range(grid_y0, grid_y1 + 1)
                for gx in range(grid_x0, grid_x1 + 1)
            ]
            possible_prior_indices = set(oversized_indices)
            for cell in candidate_cells:
                possible_prior_indices.update(buckets.get(cell, ()))
            prior_indices = sorted(possible_prior_indices)
        else:
            # Large candidates can touch most cells. Check all accepted boxes,
            # but use a constant-time AABB gate before computing IoU.
            prior_indices = range(len(deduplicated))

        explained = False
        for prior_index in prior_indices:
            prior_box = deduplicated[prior_index]["pixel_bbox"]
            px0, py0, px1, py1 = prior_box
            if x0 >= px1 or px0 >= x1 or y0 >= py1 or py0 >= y1:
                continue
            if _intersection_over_union(box, prior_box) >= 0.72:
                explained = True
                break
        if explained:
            continue

        candidate_index = len(deduplicated)
        deduplicated.append(candidate)
        if candidate_cells is None:
            oversized_indices.append(candidate_index)
        else:
            for cell in candidate_cells:
                buckets.setdefault(cell, []).append(candidate_index)

    return deduplicated




def _box_area(box) -> int:
    x0, y0, x1, y1 = [int(value) for value in box]
    return max(0, x1 - x0) * max(0, y1 - y0)


def _box_contains(outer, inner, tolerance: int = 2) -> bool:
    ox0, oy0, ox1, oy1 = [int(value) for value in outer]
    ix0, iy0, ix1, iy1 = [int(value) for value in inner]
    return (
        ox0 - tolerance <= ix0
        and oy0 - tolerance <= iy0
        and ox1 + tolerance >= ix1
        and oy1 + tolerance >= iy1
    )


def _frame_side_support(mask, box) -> dict:
    """Measure how continuously dark ink supports each side of a candidate frame."""
    x0, y0, x1, y1 = [int(value) for value in box]
    height, width = mask.shape
    x0c, x1c = max(0, x0), min(width, x1)
    y0c, y1c = max(0, y0), min(height, y1)
    bands = {
        "top": mask[max(0, y0 - 1):min(height, y0 + 2), x0c:x1c].any(axis=0),
        "bottom": mask[max(0, y1 - 2):min(height, y1 + 1), x0c:x1c].any(axis=0),
        "left": mask[y0c:y1c, max(0, x0 - 1):min(width, x0 + 2)].any(axis=1),
        "right": mask[y0c:y1c, max(0, x1 - 2):min(width, x1 + 1)].any(axis=1),
    }
    result = {}
    for name, values in bands.items():
        if values.size == 0:
            result[name] = {"support": 0.0, "longest_gap": 0}
            continue
        longest = current = 0
        for value in values:
            current = 0 if value else current + 1
            longest = max(longest, current)
        result[name] = {
            "support": round(float(values.mean()), 4),
            "longest_gap": int(longest),
        }
    return result


def _band_any_coverage(mask, y0: int, y1: int, x0: int, x1: int, axis: int) -> float:
    """Measure support across a 3-row/3-column band without mean dilution."""
    height, width = mask.shape
    band = mask[max(0, y0):min(height, y1), max(0, x0):min(width, x1)]
    if band.size == 0:
        return 0.0
    supported = band.any(axis=axis)
    return float(supported.mean()) if supported.size else 0.0


def _strict_luminance_projection_frames(
    luminance,
    *,
    threshold: float = 200.0,
    minimum_width_fraction: float,
    minimum_height_fraction: float,
) -> list[dict]:
    """Enumerate strictly closed, high-continuity frames at luminance <= 200."""
    import numpy as np

    mask = np.asarray(luminance <= float(threshold), dtype=bool)
    height, width = mask.shape
    row_profile = mask.mean(axis=1)
    column_profile = mask.mean(axis=0)

    def supported_positions(profile, dimension: int) -> list[int]:
        raw = [
            index for index, fraction in enumerate(profile)
            if fraction >= 0.12 and dimension * 0.015 <= index <= dimension * 0.985
        ]
        clustered = _collapse_nearby(raw, max(1, round(dimension * 0.004)))
        ranked = []
        for position in clustered:
            radius = max(1, round(dimension * 0.002))
            start = max(0, position - radius)
            end = min(dimension, position + radius + 1)
            ranked.append((float(profile[start:end].max()), int(position)))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return sorted(position for _, position in ranked[:32])

    rows = supported_positions(row_profile, height)
    columns = supported_positions(column_profile, width)
    frames = []
    for top_index, top in enumerate(rows[:-1]):
        for bottom in rows[top_index + 1:]:
            box_height = bottom - top
            if (
                box_height < height * minimum_height_fraction
                or box_height > height * 0.96
            ):
                continue
            for left_index, left in enumerate(columns[:-1]):
                for right in columns[left_index + 1:]:
                    box_width = right - left
                    if (
                        box_width < width * minimum_width_fraction
                        or box_width > width * 0.96
                        or not 0.18 <= box_width / max(1, box_height) <= 5.5
                    ):
                        continue
                    support = _frame_side_support(mask, (left, top, right, bottom))
                    if any(
                        support[side]["support"] < 0.90
                        or support[side]["longest_gap"] > 3
                        for side in ("top", "bottom", "left", "right")
                    ):
                        continue
                    frames.append({
                        "pixel_bbox": [int(left), int(top), int(right), int(bottom)],
                        "normalized_bbox": [
                            left / width, top / height, right / width, bottom / height,
                        ],
                        "image_size": [width, height],
                        "side_coverage": {
                            side: support[side]["support"]
                            for side in ("top", "bottom", "left", "right")
                        },
                        "score": min(
                            support[side]["support"]
                            for side in ("top", "bottom", "left", "right")
                        ),
                        "candidate_type": "STRICT_LUMINANCE_200_PROJECTION_FRAME",
                        "provisional": True,
                    })

    # Exact duplicate boxes collapse; distinct/nested alternatives remain
    # ambiguous for this single-box fallback and therefore fail closed.
    unique = {}
    for frame in frames:
        unique.setdefault(tuple(frame["pixel_bbox"]), frame)
    return list(unique.values())


def _select_dominant_relaxed_candidate(candidates, image_size, dark_mask=None):
    """Return the overwhelming main frame from relaxed candidates, or None.

    A relaxed pass can return the main frame together with contained insets or
    legend boxes. Only an unambiguous dominant frame is accepted: it must contain
    every other candidate, or be at least 1.8x the largest non-overlapping
    competitor while covering at least 35% of the panel. Similar-sized,
    mutually non-containing frames deliberately return None so the caller keeps
    the fail-closed MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES result.
    """
    if len(candidates) < 2:
        return None
    width, height = image_size
    panel_area = max(1, int(width) * int(height))
    ranked = sorted(
        candidates,
        key=lambda item: (
            -_box_area(item["pixel_bbox"]),
            item["pixel_bbox"][1],
            item["pixel_bbox"][0],
        ),
    )
    largest = ranked[0]
    largest_box = largest["pixel_bbox"]
    largest_area = _box_area(largest_box)
    suppressed = []
    competing_areas = []
    all_contained = True
    for candidate in ranked[1:]:
        box = candidate["pixel_bbox"]
        contained = _box_contains(largest_box, box)
        iou = _intersection_over_union(largest_box, box)
        if not contained:
            all_contained = False
        if not contained and iou < 0.5:
            competing_areas.append(_box_area(box))
        suppressed.append({
            "pixel_bbox": [int(value) for value in box],
            "area": _box_area(box),
            "area_ratio_to_dominant": round(
                _box_area(box) / max(1, largest_area), 4
            ),
            "contained": contained,
            "iou_with_dominant": round(iou, 4),
            "candidate_type": candidate.get("candidate_type", "RECTANGULAR_FRAME"),
            "score": candidate.get("score"),
        })
    second_area = max(competing_areas, default=0)
    area_fraction = largest_area / float(panel_area)
    area_ratio = largest_area / second_area if second_area else None
    ratio_rule = (
        second_area > 0
        and largest_area >= 1.8 * second_area
        and area_fraction >= 0.35
    )
    if not all_contained and not ratio_rule:
        return None
    continuity = (
        _frame_side_support(dark_mask, largest_box)
        if dark_mask is not None else None
    )
    if continuity is not None:
        if min(side["support"] for side in continuity.values()) < 0.90:
            return None
        if max(side["longest_gap"] for side in continuity.values()) > 3:
            return None
    return {
        "candidate": largest,
        "selection_rule": (
            "CONTAINS_ALL_CANDIDATES"
            if all_contained
            else "AREA_RATIO_GE_1.8_AND_PANEL_COVERAGE_GE_35PCT"
        ),
        "area_fraction": round(area_fraction, 4),
        "area_ratio_to_second_nonoverlap": (
            round(area_ratio, 3) if area_ratio is not None else None
        ),
        "side_continuity": continuity,
        "suppressed_candidates": suppressed,
    }


def extend_truncated_plot_box_right(
    image_path: Path,
    plot_box_pixels: tuple[int, int, int, int],
    *,
    diagnostics: dict | None = None,
) -> tuple[int, int, int, int]:
    """Extend a truncated plot box only across a continuous bottom-axis line.

    A gap longer than three pixels between the first and last bottom-axis ink
    pixels blocks extension. Empty space after the final ink pixel is ignored.
    """
    try:
        x0, y0, x1, y1 = (
            int(round(float(value))) for value in plot_box_pixels
        )
    except (TypeError, ValueError, OverflowError):
        return tuple(plot_box_pixels)

    box_width = x1 - x0
    box_height = y1 - y0
    if box_width <= 0 or box_height <= 0:
        return (x0, y0, x1, y1)

    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return (x0, y0, x1, y1)

    try:
        with Image.open(image_path) as source:
            width, height = source.size
            if (
                x0 < 0 or y0 < 0 or x1 >= width
                or y1 < 0 or y1 >= height
                or width - x1 < max(30.0, 0.30 * box_width)
            ):
                return (x0, y0, x1, y1)
            band_top = max(0, y1 - 2)
            band_bottom = min(height, y1 + 3)
            with source.crop((0, band_top, width, band_bottom)).convert("RGB") as axis_band:
                rgb = np.asarray(axis_band, dtype=np.uint8).copy()
    except (OSError, ValueError):
        return (x0, y0, x1, y1)

    luminance = (
        0.2126 * rgb[:, :, 0].astype(np.float32)
        + 0.7152 * rgb[:, :, 1].astype(np.float32)
        + 0.0722 * rgb[:, :, 2].astype(np.float32)
    )
    bottom_axis_ink = np.any(luminance <= 178.0, axis=0)
    ink_offsets = np.flatnonzero(bottom_axis_ink[x1:])
    if ink_offsets.size == 0:
        return (x0, y0, x1, y1)

    far_right = x1 + int(ink_offsets[-1])
    continuation = bottom_axis_ink[x1:far_right + 1]
    gaps = np.diff(ink_offsets) - 1
    longest_gap = int(gaps.max()) if gaps.size else 0
    coverage = float(continuation.mean()) if continuation.size else 0.0
    extension = far_right - x1
    aspect_ratio = (far_right - x0) / float(max(1, box_height))
    if (
        extension < 0.30 * box_width
        or coverage < 0.90
        or longest_gap > 3
        or not 0.18 <= aspect_ratio <= 5.5
    ):
        return (x0, y0, x1, y1)

    if diagnostics is not None:
        diagnostics["right_axis_continuation_extended"] = True
        diagnostics["right_axis_continuation_far_right"] = int(far_right)
        diagnostics["right_axis_continuation_coverage"] = round(coverage, 4)
        diagnostics["right_axis_continuation_longest_gap"] = longest_gap
    return (x0, y0, int(far_right), y1)

def detect_plot_box(
    image_path: Path,
    *,
    dark_threshold: int = 165,
    minimum_side_coverage: float = 0.62,
    minimum_width_fraction: float = 0.25,
    minimum_height_fraction: float = 0.25,
) -> dict:
    """Detect one conservative rectangular plot frame from raster line projections.

    Returns NEEDS_REVIEW when a four-sided frame cannot be distinguished. It does
    not guess a plotting region from arbitrary image borders or text blocks.
    """
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Plot-region detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]
    if width < 40 or height < 40:
        return {"status": "NEEDS_REVIEW", "reason": "IMAGE_TOO_SMALL"}

    def relaxed_200_fallback(reason: str) -> dict | None:
        """Accept only one high-coverage closed frame at luminance <= 200."""
        candidate_result = detect_plot_box_candidates(
            image_path,
            max_candidates=8,
            minimum_width_fraction=minimum_width_fraction,
            minimum_height_fraction=minimum_height_fraction,
            minimum_line_fraction=0.12,
            minimum_adjacent_coverage=0.50,
            max_axis_lines=32,
            _suppress_enclosing_frames=False,
            _luminance_threshold=200.0,
        )

        relaxed_mask = luminance <= 200.0

        def has_strong_four_sided_support(candidate: dict) -> bool:
            if candidate.get("candidate_type") == "OPEN_AXIS_CORNER":
                return False
            coverage = candidate.get("side_coverage")
            box = candidate.get("pixel_bbox")
            if not isinstance(coverage, dict) or not isinstance(box, (list, tuple)):
                return False
            try:
                band_support = _frame_side_support(relaxed_mask, box)
                return all(
                    float(coverage.get(side, 0.0)) >= 0.90
                    and band_support[side]["support"] >= 0.90
                    and band_support[side]["longest_gap"] <= 3
                    for side in ("top", "bottom", "left", "right")
                )
            except (KeyError, TypeError, ValueError, OverflowError):
                return False

        candidates = [
            candidate
            for candidate in candidate_result.get("candidates", [])
            if isinstance(candidate, dict)
            and has_strong_four_sided_support(candidate)
        ]
        selection_rule = "UNIQUE_HIGH_COVERAGE_RECTANGULAR_FRAME"
        dominant = None
        if len(candidates) == 1:
            candidate = candidates[0]
        elif len(candidates) > 1:
            dominant = _select_dominant_relaxed_candidate(
                candidates,
                candidate_result.get("image_size") or [width, height],
                dark_mask=luminance <= 200.0,
            )
            if dominant is None:
                # Preserve the original 178-threshold fail-closed result and
                # reason code when the relaxed pass still has parallel frames.
                return None
            candidate = dominant["candidate"]
            selection_rule = dominant["selection_rule"]
        else:
            # Use an independent strict projection only when no relaxed
            # candidate passed the four-sided continuity gate. A competing
            # set of strong candidates remains fail-closed above.
            projected_frames = _strict_luminance_projection_frames(
                luminance,
                minimum_width_fraction=minimum_width_fraction,
                minimum_height_fraction=minimum_height_fraction,
            )
            if len(projected_frames) != 1:
                return None
            candidate = projected_frames[0]
            selection_rule = "UNIQUE_STRICT_LUMINANCE_200_PROJECTION_FRAME"

        if not has_strong_four_sided_support(candidate):
            return None
        return {
            "status": "PROVISIONAL_PLOT_BOX",
            "pixel_bbox": candidate["pixel_bbox"],
            "normalized_bbox": candidate["normalized_bbox"],
            "image_size": candidate["image_size"],
            "side_coverage": candidate.get("side_coverage", {}),
            "score": candidate.get("score"),
            "diagnostics": {
                "source": "RELAXED_200_THRESHOLD_FALLBACK",
                "fallback_reason": reason,
                "relaxed_dark_threshold": 200.0,
                "candidate_type": candidate.get(
                    "candidate_type", "RECTANGULAR_FRAME"
                ),
                "selection_rule": selection_rule,
                **(
                    {
                        "dominant_area_fraction": dominant["area_fraction"],
                        "area_ratio_to_second_nonoverlap": dominant[
                            "area_ratio_to_second_nonoverlap"
                        ],
                        "side_continuity": dominant["side_continuity"],
                        "suppressed_candidates": dominant[
                            "suppressed_candidates"
                        ],
                    }
                    if dominant is not None else {}
                ),
            },
            "provisional": True,
        }

    def relaxed_fallback(
        reason: str,
        horizontal_count: int = 0,
        vertical_count: int = 0,
    ) -> dict:
        """Use the shared 178-threshold/open-axis candidate detector conservatively."""
        candidate_result = detect_plot_box_candidates(
            image_path,
            max_candidates=4,
            minimum_width_fraction=minimum_width_fraction,
            minimum_height_fraction=minimum_height_fraction,
            minimum_line_fraction=0.12,
            minimum_adjacent_coverage=0.50,
            max_axis_lines=24,
            _suppress_enclosing_frames=False,
        )
        candidates = candidate_result.get("candidates", [])
        if len(candidates) == 1:
            candidate = candidates[0]
            open_axis = candidate.get("candidate_type") == "OPEN_AXIS_CORNER"
            if not open_axis:
                side_support = _frame_side_support(
                    luminance <= 178.0, candidate["pixel_bbox"]
                )
                if any(
                    side_support[side]["support"] < 0.90
                    or side_support[side]["longest_gap"] > 3
                    for side in ("top", "bottom", "left", "right")
                ):
                    high_luminance_fallback = relaxed_200_fallback(reason)
                    if high_luminance_fallback is not None:
                        return high_luminance_fallback
                    return {
                        "status": "NEEDS_REVIEW",
                        "reason": "NO_UNAMBIGUOUS_RECTANGULAR_FRAME",
                        "candidate_boxes": [candidate.get("pixel_bbox")],
                        "diagnostics": {
                            "source": "RELAXED_178_THRESHOLD_INCOMPLETE_FRAME",
                            "fallback_reason": reason,
                            "side_continuity": side_support,
                        },
                    }
            source = (
                "OPEN_L_AXIS_FALLBACK"
                if open_axis else "RELAXED_178_THRESHOLD_FALLBACK"
            )
            return {
                "status": "PROVISIONAL_PLOT_BOX",
                "pixel_bbox": candidate["pixel_bbox"],
                "normalized_bbox": candidate["normalized_bbox"],
                "image_size": candidate["image_size"],
                "side_coverage": candidate.get("side_coverage", {}),
                "score": candidate.get("score"),
                "diagnostics": {
                    "source": source,
                    "fallback_reason": reason,
                    "relaxed_dark_threshold": 178,
                    "candidate_type": candidate.get("candidate_type", "RECTANGULAR_FRAME"),
                },
                "provisional": True,
            }
        if len(candidates) > 1:
            dominant = _select_dominant_relaxed_candidate(
                candidates,
                candidate_result.get("image_size") or [width, height],
                dark_mask=luminance <= 178.0,
            )
            if dominant is not None:
                candidate = dominant["candidate"]
                return {
                    "status": "PROVISIONAL_PLOT_BOX",
                    "pixel_bbox": candidate["pixel_bbox"],
                    "normalized_bbox": candidate["normalized_bbox"],
                    "image_size": candidate["image_size"],
                    "side_coverage": candidate.get("side_coverage", {}),
                    "score": candidate.get("score"),
                    "diagnostics": {
                        "source": "DOMINANT_RELAXED_PLOT_FRAME",
                        "fallback_reason": reason,
                        "relaxed_dark_threshold": 178,
                        "candidate_type": candidate.get(
                            "candidate_type", "RECTANGULAR_FRAME"
                        ),
                        "selection_rule": dominant["selection_rule"],
                        "dominant_area_fraction": dominant["area_fraction"],
                        "area_ratio_to_second_nonoverlap": dominant[
                            "area_ratio_to_second_nonoverlap"
                        ],
                        "side_continuity": dominant["side_continuity"],
                        "suppressed_candidates": dominant["suppressed_candidates"],
                    },
                    "provisional": True,
                }
            high_luminance_fallback = relaxed_200_fallback(reason)
            if high_luminance_fallback is not None:
                return high_luminance_fallback
            return {
                "status": "NEEDS_REVIEW",
                "reason": "MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES",
                "candidate_boxes": [item.get("pixel_bbox") for item in candidates],
                "horizontal_candidates": horizontal_count,
                "vertical_candidates": vertical_count,
                "diagnostics": {
                    "source": "RELAXED_178_THRESHOLD_AMBIGUOUS",
                    "fallback_reason": reason,
                    "dominance_evaluated": True,
                    "dominance_rejected": "NO_UNAMBIGUOUS_DOMINANT_FRAME",
                },
            }
        high_luminance_fallback = relaxed_200_fallback(reason)
        if high_luminance_fallback is not None:
            return high_luminance_fallback
        return {
            "status": "NEEDS_REVIEW",
            "reason": reason,
            "horizontal_candidates": horizontal_count,
            "vertical_candidates": vertical_count,
            "diagnostics": {
                "source": "RELAXED_178_THRESHOLD_NO_CANDIDATE",
                "fallback_reason": reason,
                "relaxed_dark_threshold": 178,
                "candidate_detection_reason": candidate_result.get("reason"),
            },
        }

    # Use low luminance rather than a fixed RGB value to tolerate grayscale and dark axes.
    luminance = (
        0.2126 * rgb[:, :, 0].astype(np.float32)
        + 0.7152 * rgb[:, :, 1].astype(np.float32)
        + 0.0722 * rgb[:, :, 2].astype(np.float32)
    )
    dark = luminance <= float(dark_threshold)
    row_candidates = [
        index for index, fraction in enumerate(dark.mean(axis=1))
        if fraction >= minimum_side_coverage and 0.025 * height <= index <= 0.975 * height
    ]
    column_candidates = [
        index for index, fraction in enumerate(dark.mean(axis=0))
        if fraction >= minimum_side_coverage and 0.025 * width <= index <= 0.975 * width
    ]
    row_candidates = _collapse_nearby(row_candidates, max(1, round(height * 0.008)))
    column_candidates = _collapse_nearby(column_candidates, max(1, round(width * 0.008)))

    if len(row_candidates) < 2 or len(column_candidates) < 2:
        return relaxed_fallback(
            "NO_UNAMBIGUOUS_RECTANGULAR_FRAME",
            len(row_candidates),
            len(column_candidates),
        )

    ranked = []
    for top_index, top in enumerate(row_candidates[:-1]):
        for bottom in row_candidates[top_index + 1:]:
            box_height = bottom - top
            if box_height < height * minimum_height_fraction:
                continue
            for left_index, left in enumerate(column_candidates[:-1]):
                for right in column_candidates[left_index + 1:]:
                    box_width = right - left
                    if box_width < width * minimum_width_fraction:
                        continue
                    if not 0.18 <= box_width / box_height <= 5.5:
                        continue
                    side_support = _frame_side_support(
                        dark, (left, top, right, bottom)
                    )
                    sides = tuple(
                        side_support[name]["support"]
                        for name in ("top", "bottom", "left", "right")
                    )
                    if (
                        min(sides) < minimum_side_coverage
                        or max(
                            side_support[name]["longest_gap"]
                            for name in ("top", "bottom", "left", "right")
                        ) > 3
                    ):
                        continue
                    coverage = sum(sides) / 4.0
                    area_fraction = (box_width * box_height) / (width * height)
                    margin_fraction = min(
                        left / width, (width - right) / width,
                        top / height, (height - bottom) / height,
                    )
                    # Favor a large, well-supported internal frame, but reject one-sided panel borders.
                    score = 0.62 * coverage + 0.30 * area_fraction + 0.08 * min(1.0, margin_fraction / 0.08)
                    ranked.append((score, left, top, right, bottom, sides))

    # An internal divider can be mistaken for the right edge when the real
    # outer border is close to the image boundary and therefore excluded from
    # the global column projection. Recover only when a top/bottom axis runs
    # continuously beyond that divider and a farther vertical side supports
    # a wider, fully legal rectangle. A white gutter between independent
    # subplot frames breaks the continuity check and remains fail-closed.
    axis_extension_boxes = set()
    if ranked:
        existing_boxes = {
            tuple(int(value) for value in candidate[1:5])
            for candidate in ranked
        }
        for candidate in tuple(ranked):
            _, left, top, right, bottom, _ = candidate
            candidate_width = right - left
            minimum_extension = max(3, int(round(candidate_width * 0.30)))
            search_start = right + minimum_extension
            if search_start >= width - 2:
                continue

            local_vertical_support = dark[top:bottom + 1, :].mean(axis=0)
            possible_edges = [
                x for x in range(search_start, width - 1)
                if local_vertical_support[x] >= minimum_side_coverage
            ]
            edge_positions = _collapse_nearby(
                possible_edges, max(1, round(width * 0.008))
            )
            for far_right in reversed(edge_positions):
                if far_right - right <= candidate_width * 0.30:
                    continue

                def continuous_horizontal_side(y_position: int) -> bool:
                    band = dark[
                        max(0, y_position - 1):min(height, y_position + 2),
                        right:far_right + 1,
                    ].any(axis=0)
                    if band.size < 2 or float(band.mean()) < 0.90:
                        return False
                    longest_gap = current_gap = 0
                    for ink_present in band:
                        if ink_present:
                            current_gap = 0
                        else:
                            current_gap += 1
                            longest_gap = max(longest_gap, current_gap)
                    return longest_gap <= 2

                if not (
                    continuous_horizontal_side(top)
                    or continuous_horizontal_side(bottom)
                ):
                    continue

                box_width = far_right - left
                box_height = bottom - top
                if (
                    box_width < width * minimum_width_fraction
                    or not 0.18 <= box_width / max(1, box_height) <= 5.5
                ):
                    continue
                extension_support = _frame_side_support(
                    dark, (left, top, far_right, bottom)
                )
                sides = tuple(
                    extension_support[name]["support"]
                    for name in ("top", "bottom", "left", "right")
                )
                if (
                    min(sides) < minimum_side_coverage
                    or max(
                        extension_support[name]["longest_gap"]
                        for name in ("top", "bottom", "left", "right")
                    ) > 3
                ):
                    continue

                expanded_box = (left, top, far_right, bottom)
                if expanded_box in existing_boxes:
                    continue
                coverage = sum(sides) / 4.0
                area_fraction = (box_width * box_height) / (width * height)
                margin_fraction = min(
                    left / width, (width - far_right) / width,
                    top / height, (height - bottom) / height,
                )
                score = (
                    0.62 * coverage
                    + 0.30 * area_fraction
                    + 0.08 * min(1.0, margin_fraction / 0.08)
                )
                ranked.append((
                    score, left, top, far_right, bottom, sides
                ))
                existing_boxes.add(expanded_box)
                axis_extension_boxes.add(expanded_box)
                # The farthest valid side is the intended outer frame. Do not
                # also add intermediate gridlines as alternative right edges.
                break

    if not ranked:
        return relaxed_fallback(
            "NO_RECTANGULAR_FRAME_PASSED_SIDE_COVERAGE",
            len(row_candidates),
            len(column_candidates),
        )

    ranked.sort(reverse=True)
    # A continuity-qualified extension and the truncated rectangle it came
    # from are two representations of the same frame, not two independent
    # plot candidates. Suppress only that exact shared-left/top/bottom parent
    # candidate; unrelated or side-by-side frames remain subject to the
    # original strict similar-candidate rejection below.
    continued_base_boxes = set()
    for extended_box in axis_extension_boxes:
        ex0, ey0, ex1, ey1 = extended_box
        for candidate in ranked:
            _, cx0, cy0, cx1, cy1, _ = candidate
            if (
                cx0 == ex0 and cy0 == ey0 and cy1 == ey1
                and ex1 > cx1
                and ex1 - cx1 > (cx1 - cx0) * 0.30
            ):
                continued_base_boxes.add((cx0, cy0, cx1, cy1))
    if continued_base_boxes:
        ranked = [
            candidate for candidate in ranked
            if tuple(int(value) for value in candidate[1:5])
            not in continued_base_boxes
        ]

    best = ranked[0]
    if len(ranked) > 1:
        second = ranked[1]
        best_box = best[1:5]
        second_box = second[1:5]
        overlap_difference = sum(abs(a - b) for a, b in zip(best_box, second_box))
        if second[0] >= best[0] * 0.985 and overlap_difference > 0.10 * (width + height):
            return {
                "status": "NEEDS_REVIEW",
                "reason": "MULTIPLE_SIMILAR_PLOT_FRAME_CANDIDATES",
                "candidate_boxes": [list(best_box), list(second_box)],
                "scores": [best[0], second[0]],
            }

    _, left, top, right, bottom, sides = best
    return {
        "status": "PROVISIONAL_PLOT_BOX",
        "pixel_bbox": [int(left), int(top), int(right), int(bottom)],
        "normalized_bbox": [left / width, top / height, right / width, bottom / height],
        "image_size": [width, height],
        "side_coverage": {
            "top": sides[0], "bottom": sides[1], "left": sides[2], "right": sides[3],
        },
        "score": best[0],
        "diagnostics": {
            "source": "STRICT_165_RECTANGULAR_FRAME",
            **(
                {"axis_continuation_extension": True}
                if tuple(int(value) for value in best[1:5]) in axis_extension_boxes
                else {}
            ),
        },
        "provisional": True,
    }



def detect_plot_box_candidates(
    image_path: Path,
    *,
    max_candidates: int = 12,
    minimum_width_fraction: float = 0.18,
    minimum_height_fraction: float = 0.18,
    minimum_line_fraction: float = 0.12,
    minimum_adjacent_coverage: float = 0.50,
    max_axis_lines: int = 20,
    _source_image: Any | None = None,
    _analysis_cache: dict | None = None,
    _suppress_enclosing_frames: bool = True,
    _luminance_threshold: float = 178.0,
) -> dict:
    """Detect multiple independent chart frames in one source figure.

    Unlike the single-frame detector, this function does not rank the largest
    rectangle as the sole plot. It retains spatially distinct frame candidates
    so a large subplot cannot hide the remaining plots in a multi-panel figure.
    Three-sided/open-axis plots are allowed when two adjacent sides provide
    strong evidence. Candidates remain provisional and are never treated as
    scientific data until panel-level axis and trace checks pass.
    """
    if max_candidates < 1 or max_axis_lines < 4:
        raise ValueError("max_candidates must be positive and max_axis_lines at least 4")
    if not 0 < minimum_line_fraction < 1 or not 0 < minimum_adjacent_coverage <= 1:
        raise ValueError("line and side coverage thresholds must be in (0, 1]")
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Plot-frame detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    prepared = (
        _analysis_cache.get("plot_region_prepared")
        if isinstance(_analysis_cache, dict) else None
    )
    if (
        prepared is not None
        and float(prepared.get("luminance_threshold", 178.0))
        != float(_luminance_threshold)
    ):
        prepared = None
    if prepared is None:
        source_context = (
            nullcontext(_source_image)
            if _source_image is not None
            else Image.open(image_path)
        )
        with source_context as source:
            original_width, original_height = source.size
            if original_width < 100 or (
                original_height < 100
                and not (original_width >= 120 and 70 <= original_height < 100)
            ):
                return {
                    "status": "NEEDS_REVIEW",
                    "reason": "IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES",
                    "image_size": [original_width, original_height],
                    "candidates": [],
                }
            max_analysis_pixels = 5_000_000
            analysis_scale = min(
                1.0,
                (max_analysis_pixels / float(original_width * original_height)) ** 0.5,
            )
            analysis_width = max(100, int(original_width * analysis_scale))
            analysis_height = max(100, int(original_height * analysis_scale))
            # Integer rounding must never push the resized image over the
            # explicit memory bound.
            while analysis_width * analysis_height > max_analysis_pixels:
                if analysis_width >= analysis_height:
                    analysis_width -= 1
                else:
                    analysis_height -= 1
            analysis_scale = min(
                analysis_width / float(original_width),
                analysis_height / float(original_height),
            )
            # Resize before RGB conversion to avoid an unbounded full-resolution
            # RGB allocation for large CMYK/RGBA sources.
            resized = None
            analysis_image = source
            if (analysis_width, analysis_height) != (original_width, original_height):
                resampling = getattr(Image, "Resampling", Image).BOX
                resized = source.resize(
                    (analysis_width, analysis_height),
                    resample=resampling,
                )
                analysis_image = resized
            converted = None
            try:
                converted = (
                    analysis_image
                    if analysis_image.mode == "RGB"
                    else analysis_image.convert("RGB")
                )
                rgb = np.asarray(converted, dtype=np.uint8)
            finally:
                if converted is not None and converted is not analysis_image:
                    converted.close()
                if resized is not None:
                    resized.close()

        height, width = rgb.shape[:2]
        luminance = (
            0.2126 * rgb[:, :, 0].astype(np.float32)
            + 0.7152 * rgb[:, :, 1].astype(np.float32)
            + 0.0722 * rgb[:, :, 2].astype(np.float32)
        )
        chroma = (
            rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
        )
        dark = luminance <= float(_luminance_threshold)
        # Mostly achromatic ink locates axes; saturated data traces can be
        # long and nearly horizontal/vertical and must not dominate the scan.
        axis_ink = dark & (chroma <= 65)
        chromatic_axis_ink = (chroma >= 80) & (luminance <= 220)
        vertical_ink = axis_ink | chromatic_axis_ink
        row_profile = axis_ink.mean(axis=1)
        column_profile = vertical_ink.mean(axis=0)

        # Standard and relaxed region passes share threshold-independent
        # raster planes and summed-area tables through _analysis_cache.
        prepared = {
            "original_width": original_width,
            "original_height": original_height,
            "width": width,
            "height": height,
            "analysis_scale": analysis_scale,
            "luminance": luminance,
            "luminance_threshold": float(_luminance_threshold),
            "axis_ink": axis_ink,
            "vertical_ink": vertical_ink,
            "row_profile": row_profile,
            "column_profile": column_profile,
            "axis_integral": _integral_image(axis_ink),
            "vertical_integral": _integral_image(vertical_ink),
            "chroma_integral": _integral_image(chroma >= 32),
        }
        if isinstance(_analysis_cache, dict):
            _analysis_cache["plot_region_prepared"] = prepared

    original_width = prepared["original_width"]
    original_height = prepared["original_height"]
    short_frame_mode = (
        original_width >= 120 and 70 <= original_height < 100
    )
    width = prepared["width"]
    height = prepared["height"]
    analysis_scale = prepared["analysis_scale"]
    luminance = prepared["luminance"]
    axis_ink = prepared["axis_ink"]
    vertical_ink = prepared["vertical_ink"]
    row_profile = prepared["row_profile"]
    column_profile = prepared["column_profile"]
    axis_integral = prepared["axis_integral"]
    vertical_integral = prepared["vertical_integral"]
    chroma_integral = prepared["chroma_integral"]

    def line_positions(profile, dimension):
        raw = [
            index for index, fraction in enumerate(profile)
            if fraction >= minimum_line_fraction
            and dimension * 0.015 <= index <= dimension * 0.985
        ]
        clusters = _collapse_nearby(raw, max(1, round(dimension * 0.004)))
        ranked = []
        for position in clusters:
            radius = max(1, round(dimension * 0.002))
            start, end = max(0, position - radius), min(dimension, position + radius + 1)
            ranked.append((float(profile[start:end].max()), int(position)))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return sorted(position for _, position in ranked[:max_axis_lines])

    rows = line_positions(row_profile, height)
    columns = line_positions(column_profile, width)
    if not rows or not columns:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "INSUFFICIENT_LONG_AXIS_LINES",
            "image_size": [original_width, original_height],
            "analysis_image_size": [width, height],
            "analysis_scale": analysis_scale,
            "horizontal_candidate_count": len(rows),
            "vertical_candidate_count": len(columns),
            "candidates": [],
        }

    horizontal_pairs = []
    for top_index, top in enumerate(rows[:-1]):
        for bottom in rows[top_index + 1:]:
            box_height = bottom - top
            if box_height < height * minimum_height_fraction or box_height > height * 0.96:
                continue
            horizontal_pairs.append((top, bottom))

    vertical_pairs = []
    for left_index, left in enumerate(columns[:-1]):
        for right in columns[left_index + 1:]:
            box_width = right - left
            if box_width < width * minimum_width_fraction or box_width > width * 0.96:
                continue
            vertical_pairs.append((left, right))

    candidates = []
    for top, bottom in horizontal_pairs:
        box_height = bottom - top
        for left, right in vertical_pairs:
            box_width = right - left
            aspect = box_width / max(1, box_height)
            if not 0.20 <= aspect <= 5.0:
                continue
            area_fraction = (box_width * box_height) / float(width * height)
            if area_fraction < 0.035:
                continue

            horizontal_top = _band_any_coverage(
                axis_ink, max(0, top - 1), min(height, top + 2), left, right, axis=0
            )
            horizontal_bottom = _band_any_coverage(
                axis_ink, max(0, bottom - 1), min(height, bottom + 2), left, right, axis=0
            )
            vertical_left = _band_any_coverage(
                vertical_ink, top, bottom, max(0, left - 1), min(width, left + 2), axis=1
            )
            vertical_right = _band_any_coverage(
                vertical_ink, top, bottom, max(0, right - 1), min(width, right + 2), axis=1
            )
            sides = (horizontal_top, horizontal_bottom, vertical_left, vertical_right)

            adjacent = max(
                min(horizontal_top, vertical_left),
                min(horizontal_top, vertical_right),
                min(horizontal_bottom, vertical_left),
                min(horizontal_bottom, vertical_right),
            )
            if adjacent < minimum_adjacent_coverage:
                continue

            strongest = sorted(sides, reverse=True)
            # Full rectangular frames are preferred, while ordinary L-shaped
            # axes remain discoverable from one horizontal and one vertical side.
            if strongest[1] < minimum_adjacent_coverage:
                continue

            size_score = max(0.25, 1.0 - max(0.0, area_fraction - 0.38) * 1.7)
            interior_y0 = min(height - 1, top + 2)
            interior_y1 = min(height, max(top + 3, bottom - 1))
            interior_x0 = min(width - 1, left + 2)
            interior_x1 = min(width, max(left + 3, right - 1))
            chroma_fraction = _integral_mean(
                chroma_integral,
                interior_y0, interior_y1, interior_x0, interior_x1,
            )
            chroma_score = min(1.0, chroma_fraction / 0.018)
            side_score = 0.55 * adjacent + 0.45 * (sum(strongest[:2]) / 2.0)
            score = 0.55 * side_score + 0.22 * size_score + 0.23 * chroma_score
            if score < 0.44:
                continue
            candidates.append({
                "pixel_bbox": [int(left), int(top), int(right), int(bottom)],
                "normalized_bbox": [
                    left / width, top / height, right / width, bottom / height,
                ],
                "image_size": [width, height],
                "side_coverage": {
                    "top": horizontal_top, "bottom": horizontal_bottom,
                    "left": vertical_left, "right": vertical_right,
                },
                "adjacent_side_coverage": adjacent,
                "area_fraction": area_fraction,
                "chromatic_pixel_fraction": chroma_fraction,
                "score": float(score),
                "provisional": True,
            })

    # Also recover open-axis charts. A conventional L-shaped plot has one
    # long horizontal axis and one long vertical axis that meet at a corner;
    # requiring all four dark borders would incorrectly reject it.
    def contiguous_segments(mask, minimum_length):
        indices = np.flatnonzero(mask)
        if not indices.size:
            return []
        segments = []
        start = previous = int(indices[0])
        for raw_index in indices[1:]:
            index = int(raw_index)
            if index - previous <= 3:
                previous = index
                continue
            if previous - start + 1 >= minimum_length:
                segments.append((start, previous + 1))
            start = previous = index
        if previous - start + 1 >= minimum_length:
            segments.append((start, previous + 1))
        return segments

    minimum_horizontal_length = max(20, int(round(width * minimum_width_fraction)))
    minimum_vertical_length = max(20, int(round(height * minimum_height_fraction)))
    corner_tolerance = max(3, int(round(min(width, height) * 0.008)))
    for y in rows:
        horizontal_band = axis_ink[max(0, y - 1):min(height, y + 2), :]
        horizontal_segments = contiguous_segments(
            horizontal_band.any(axis=0), minimum_horizontal_length
        )
        if not horizontal_segments:
            continue
        horizontal_band_y0 = max(0, y - 1)
        horizontal_band_y1 = min(height, y + 2)
        horizontal_coverage_by_segment = {
            segment: _band_any_coverage(
                axis_ink,
                horizontal_band_y0, horizontal_band_y1,
                segment[0], segment[1], axis=0,
            )
            for segment in horizontal_segments
        }
        for x in columns:
            vertical_band = vertical_ink[:, max(0, x - 1):min(width, x + 2)]
            vertical_segments = contiguous_segments(
                vertical_band.any(axis=1), minimum_vertical_length
            )
            for horizontal_start, horizontal_end in horizontal_segments:
                if abs(x - horizontal_start) <= corner_tolerance:
                    horizontal_side = "left"
                elif abs(x - (horizontal_end - 1)) <= corner_tolerance:
                    horizontal_side = "right"
                else:
                    continue
                horizontal_coverage = horizontal_coverage_by_segment[
                    (horizontal_start, horizontal_end)
                ]
                for vertical_start, vertical_end in vertical_segments:
                    if abs(y - vertical_start) <= corner_tolerance:
                        vertical_side = "top"
                    elif abs(y - (vertical_end - 1)) <= corner_tolerance:
                        vertical_side = "bottom"
                    else:
                        continue
                    vertical_coverage = _band_any_coverage(
                        vertical_ink,
                        vertical_start, vertical_end,
                        max(0, x - 1), min(width, x + 2), axis=1,
                    )
                    adjacent = min(horizontal_coverage, vertical_coverage)
                    if adjacent < minimum_adjacent_coverage:
                        continue
                    box_width = horizontal_end - horizontal_start
                    box_height = vertical_end - vertical_start
                    aspect = box_width / max(1, box_height)
                    if not 0.20 <= aspect <= 5.0:
                        continue
                    area_fraction = (box_width * box_height) / float(width * height)
                    if area_fraction < 0.035:
                        continue
                    x0, x1 = horizontal_start, horizontal_end
                    y0, y1 = vertical_start, vertical_end
                    interior_y0 = min(height - 1, y0 + 2)
                    interior_y1 = min(height, max(y0 + 3, y1 - 1))
                    interior_x0 = min(width - 1, x0 + 2)
                    interior_x1 = min(width, max(x0 + 3, x1 - 1))
                    chroma_fraction = _integral_mean(
                        chroma_integral,
                        interior_y0, interior_y1, interior_x0, interior_x1,
                    )
                    chroma_score = min(1.0, chroma_fraction / 0.018)
                    size_score = max(0.25, 1.0 - max(0.0, area_fraction - 0.38) * 1.7)
                    side_score = 0.70 * adjacent + 0.30 * max(
                        horizontal_coverage, vertical_coverage
                    )
                    score = 0.55 * side_score + 0.22 * size_score + 0.23 * chroma_score
                    if score < 0.44:
                        continue
                    coverage = {"top": 0.0, "bottom": 0.0, "left": 0.0, "right": 0.0}
                    coverage[vertical_side] = vertical_coverage
                    coverage[horizontal_side] = horizontal_coverage
                    candidates.append({
                        "pixel_bbox": [int(x0), int(y0), int(x1), int(y1)],
                        "normalized_bbox": [
                            x0 / width, y0 / height, x1 / width, y1 / height,
                        ],
                        "image_size": [width, height],
                        "side_coverage": coverage,
                        "adjacent_side_coverage": adjacent,
                        "area_fraction": area_fraction,
                        "chromatic_pixel_fraction": chroma_fraction,
                        "score": float(score),
                        "candidate_type": "OPEN_AXIS_CORNER",
                        "provisional": True,
                    })

    candidates.sort(key=lambda item: (
        -item["score"],
        (item["pixel_bbox"][2] - item["pixel_bbox"][0])
        * (item["pixel_bbox"][3] - item["pixel_bbox"][1]),
        item["pixel_bbox"][1], item["pixel_bbox"][0],
    ))

    deduplicated = _deduplicate_plot_candidates(candidates, width, height)

    # Remove an enclosing rectangle when one or more similarly supported
    # internal frames explain the chart area more precisely. Callers that need
    # the raw enclosing evidence (e.g. dominant-frame arbitration) can disable
    # this suppression explicitly.
    rejected = set()
    if _suppress_enclosing_frames:
        for outer_index, outer in enumerate(deduplicated):
            ox0, oy0, ox1, oy1 = outer["pixel_bbox"]
            outer_area = max(1, (ox1 - ox0) * (oy1 - oy0))
            children = []
            for inner_index, inner in enumerate(deduplicated):
                if inner_index == outer_index:
                    continue
                ix0, iy0, ix1, iy1 = inner["pixel_bbox"]
                contained = ox0 <= ix0 and oy0 <= iy0 and ox1 >= ix1 and oy1 >= iy1
                if not contained:
                    continue
                inner_area = max(1, (ix1 - ix0) * (iy1 - iy0))
                ratio = inner_area / outer_area
                if 0.12 <= ratio <= 0.82 and inner["score"] >= outer["score"] - 0.12:
                    children.append(inner_index)
            if len(children) >= 2:
                rejected.add(outer_index)
            elif len(children) == 1:
                child = deduplicated[children[0]]
                if child["score"] >= outer["score"] - 0.06:
                    rejected.add(outer_index)

    selected = [
        item for index, item in enumerate(deduplicated)
        if index not in rejected
    ][:max_candidates]
    selected.sort(key=lambda item: (
        item["pixel_bbox"][1], item["pixel_bbox"][0], -item["score"]
    ))
    scale_x = original_width / float(width)
    scale_y = original_height / float(height)
    for item in selected:
        x0, y0, x1, y1 = item["pixel_bbox"]
        original_box = [
            max(0, min(original_width, int(round(x0 * scale_x)))),
            max(0, min(original_height, int(round(y0 * scale_y)))),
            max(0, min(original_width, int(round(x1 * scale_x)))),
            max(0, min(original_height, int(round(y1 * scale_y)))),
        ]
        item["analysis_pixel_bbox"] = item["pixel_bbox"]
        item["pixel_bbox"] = original_box
        item["normalized_bbox"] = [
            original_box[0] / original_width,
            original_box[1] / original_height,
            original_box[2] / original_width,
            original_box[3] / original_height,
        ]
        item["image_size"] = [original_width, original_height]

    short_frame_mode = (
        original_width >= 120 and 70 <= original_height < 100
    )
    if short_frame_mode and not selected:
        projection_frames = _strict_luminance_projection_frames(
            luminance,
            threshold=float(_luminance_threshold),
            minimum_width_fraction=minimum_width_fraction,
            minimum_height_fraction=minimum_height_fraction,
        )
        if len(projection_frames) == 1:
            projected = projection_frames[0]
            analysis_box = list(projected["pixel_bbox"])
            px0, py0, px1, py1 = analysis_box
            projected_box = [
                max(0, min(original_width, int(round(px0 * original_width / float(width))))),
                max(0, min(original_height, int(round(py0 * original_height / float(height))))),
                max(0, min(original_width, int(round(px1 * original_width / float(width))))),
                max(0, min(original_height, int(round(py1 * original_height / float(height))))),
            ]
            projected["analysis_pixel_bbox"] = analysis_box
            projected["pixel_bbox"] = projected_box
            projected["normalized_bbox"] = [
                projected_box[0] / original_width,
                projected_box[1] / original_height,
                projected_box[2] / original_width,
                projected_box[3] / original_height,
            ]
            projected["image_size"] = [original_width, original_height]
            selected = [projected]
    if short_frame_mode:
        selected = [
            item for item in selected
            if (
                item["pixel_bbox"][2] - item["pixel_bbox"][0] >= 120
                and isinstance(item.get("side_coverage"), dict)
                and all(
                    float(item["side_coverage"].get(side, 0.0)) >= 0.90
                    for side in ("top", "bottom", "left", "right")
                )
            )
        ]

    return {
        "status": "PLOT_FRAME_CANDIDATES_FOUND" if selected else "NEEDS_REVIEW",
        "reason": (
            "MULTIPLE_SPATIALLY_DISTINCT_PLOT_FRAMES"
            if len(selected) >= 2 else
            "ONE_SUPPORTED_PLOT_FRAME" if len(selected) == 1 else
            "NO_HIGH_COVERAGE_FRAME_IN_SHORT_IMAGE"
            if short_frame_mode and not selected else
            "NO_PLOT_FRAME_CANDIDATE_PASSED_GEOMETRY"
        ),
        "image_size": [original_width, original_height],
        "analysis_image_size": [width, height],
        "analysis_scale": analysis_scale,
        "horizontal_candidate_count": len(rows),
        "vertical_candidate_count": len(columns),
        "candidate_count": len(selected),
        "candidates": selected,
        "provisional": True,
    }


def _collapse_nearby(values: list[int], gap: int) -> list[int]:
    if not values:
        return []
    groups = [[values[0]]]
    for value in values[1:]:
        if value - groups[-1][-1] <= gap:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [round(sum(group) / len(group)) for group in groups]


def detect_single_trace_color(
    image_path: Path,
    plot_box: tuple[int, int, int, int],
    *,
    minimum_saturated_pixels: int = 12,
    minimum_color_purity: float = 0.86,
    maximum_distance: float = 52.0,
) -> dict:
    """Return a dominant chromatic line color only when one color family is clear."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Color trace detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = [int(value) for value in plot_box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    if x1 <= x0 or y1 <= y0:
        return {"status": "NEEDS_REVIEW", "reason": "INVALID_PLOT_BOX"}
    region = rgb[y0:y1, x0:x1].reshape(-1, 3)
    values = region.astype(np.int16)
    saturation = values.max(axis=1) - values.min(axis=1)
    brightness = values.max(axis=1)
    selected = values[(saturation >= 45) & (brightness >= 55)]
    if len(selected) < minimum_saturated_pixels:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "NO_DOMINANT_CHROMATIC_TRACE",
            "saturated_pixel_count": int(len(selected)),
        }
    colors, counts = np.unique(selected, axis=0, return_counts=True)
    dominant = colors[int(counts.argmax())].astype(np.float32)
    distances = np.sqrt(((selected.astype(np.float32) - dominant) ** 2).sum(axis=1))
    family = selected[distances <= maximum_distance]
    purity = len(family) / max(1, len(selected))
    if purity < minimum_color_purity:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "MULTIPLE_CHROMATIC_FAMILIES",
            "saturated_pixel_count": int(len(selected)),
            "dominant_family_pixels": int(len(family)),
            "dominant_family_purity": float(purity),
            "dominant_color_rgb": [int(value) for value in dominant],
        }
    center = np.median(family, axis=0)
    color = [int(round(value)) for value in center]
    return {
        "status": "UNIQUE_CHROMATIC_FAMILY",
        "color_rgb": color,
        "color_tolerance": int(maximum_distance / 2),
        "saturated_pixel_count": int(len(selected)),
        "dominant_family_pixels": int(len(family)),
        "dominant_family_purity": float(purity),
        "provisional": True,
    }


def _rgb_to_hsv_arrays(values):
    """Convert an Nx3 uint8/int RGB array to hue degrees, saturation and value."""
    import numpy as np

    rgb = values.astype(np.float32) / 255.0
    red, green, blue = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    maximum = rgb.max(axis=1)
    minimum = rgb.min(axis=1)
    delta = maximum - minimum
    safe_delta = np.where(delta > 1e-8, delta, 1.0)
    hue = np.zeros(len(rgb), dtype=np.float32)
    red_max = (maximum == red) & (delta > 1e-8)
    green_max = (maximum == green) & (delta > 1e-8)
    blue_max = (maximum == blue) & (delta > 1e-8)
    hue[red_max] = ((green[red_max] - blue[red_max]) / safe_delta[red_max]) % 6.0
    hue[green_max] = (
        (blue[green_max] - red[green_max]) / safe_delta[green_max] + 2.0
    )
    hue[blue_max] = (
        (red[blue_max] - green[blue_max]) / safe_delta[blue_max] + 4.0
    )
    hue *= 60.0
    saturation = np.divide(
        delta, maximum, out=np.zeros_like(delta), where=maximum > 1e-8
    )
    return hue, saturation, maximum


def _rgb_hue_degrees(color) -> float | None:
    import numpy as np

    values = np.asarray(color, dtype=np.float32).reshape(1, 3)
    hue, saturation, _ = _rgb_to_hsv_arrays(values)
    return float(hue[0]) if float(saturation[0]) > 1e-6 else None


def detect_chromatic_color_families(
    image_path: Path,
    plot_box: tuple[int, int, int, int],
    *,
    max_families: int = 8,
    minimum_family_pixels: int = 24,
    minimum_family_fraction: float = 0.025,
    maximum_distance: float = 52.0,
    hue_tolerance_degrees: float = 12.0,
    minimum_saturation: float = 0.16,
    minimum_value: float = 0.22,
) -> dict:
    """Group chromatic shades by circular HSV hue; candidates still require path validation."""
    if max_families < 1 or minimum_family_pixels < 1:
        raise ValueError("max_families and minimum_family_pixels must be positive")
    if not 0 < minimum_family_fraction <= 1:
        raise ValueError("minimum_family_fraction must be between 0 and 1")
    if not 0 < hue_tolerance_degrees <= 45:
        raise ValueError("hue_tolerance_degrees must be between 0 and 45")
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Color trace detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = [int(value) for value in plot_box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    if x1 <= x0 or y1 <= y0:
        return {"status": "NEEDS_REVIEW", "reason": "INVALID_PLOT_BOX", "families": []}

    region_rgb = rgb[y0:y1, x0:x1]
    boundary_spine_exclusion = np.zeros(region_rgb.shape[:2], dtype=bool)
    axis_spine_evidence = detect_colored_y_axis_spines(
        image_path, (x0, y0, x1, y1)
    )
    edge_width = max(3, min(14, int(round((x1 - x0) * 0.012))))
    for side in ("LEFT", "RIGHT"):
        side_evidence = axis_spine_evidence.get("sides", {}).get(side, {})
        if side_evidence.get("status") != "CHROMATIC_Y_AXIS_SPINE_DETECTED":
            continue
        if side == "LEFT":
            boundary_spine_exclusion[:, :min(edge_width, region_rgb.shape[1])] = True
        else:
            boundary_spine_exclusion[:, max(0, region_rgb.shape[1] - edge_width):] = True

    region = region_rgb.reshape(-1, 3).astype(np.int16)
    hues, saturations, values = _rgb_to_hsv_arrays(region)
    selected_mask = (
        (saturations >= float(minimum_saturation))
        & (values >= float(minimum_value))
        & ~boundary_spine_exclusion.reshape(-1)
    )
    selected = region[selected_mask]
    selected_hues = hues[selected_mask]
    selected_saturations = saturations[selected_mask]
    selected_values = values[selected_mask]
    total = int(len(selected))
    if total < minimum_family_pixels:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "INSUFFICIENT_CHROMATIC_PIXELS",
            "saturated_pixel_count": total,
            "axis_spine_exclusion": axis_spine_evidence,
            "families": [],
        }

    remaining = np.ones(total, dtype=bool)
    families = []
    bin_width = 3.0
    bin_count = int(round(360.0 / bin_width))
    while int(remaining.sum()) >= minimum_family_pixels and len(families) < max_families:
        remaining_hues = selected_hues[remaining]
        bins = np.floor(remaining_hues / bin_width).astype(int) % bin_count
        counts = np.bincount(bins, minlength=bin_count)
        seed_bin = int(counts.argmax())
        seed_hue = (seed_bin + 0.5) * bin_width
        seed_distance = np.abs((selected_hues - seed_hue + 180.0) % 360.0 - 180.0)
        members = remaining & (seed_distance <= hue_tolerance_degrees)
        if int(members.sum()) < minimum_family_pixels:
            break

        angles = np.deg2rad(selected_hues[members])
        center_hue = float(
            np.rad2deg(np.arctan2(np.sin(angles).mean(), np.cos(angles).mean())) % 360.0
        )
        refined_distance = np.abs(
            (selected_hues - center_hue + 180.0) % 360.0 - 180.0
        )
        refined = remaining & (refined_distance <= hue_tolerance_degrees)
        count = int(refined.sum())
        if count < minimum_family_pixels or count / total < minimum_family_fraction:
            break

        family_pixels = selected[refined]
        color_rgb = [int(round(value)) for value in np.median(family_pixels, axis=0)]
        families.append({
            "color_rgb": color_rgb,
            "color_tolerance": 24,
            "color_match": {
                "space": "HSV_HUE_FAMILY",
                "hue_center_degrees": round(center_hue, 3),
                "hue_tolerance_degrees": float(hue_tolerance_degrees),
                "minimum_saturation": float(max(0.12, minimum_saturation - 0.02)),
                "minimum_value": float(max(0.18, minimum_value - 0.02)),
            },
            "pixel_count": count,
            "pixel_fraction": count / total,
            "hue_spread_degrees": float(np.max(refined_distance[refined])),
            "median_saturation": float(np.median(selected_saturations[refined])),
            "median_value": float(np.median(selected_values[refined])),
            "provisional": True,
        })
        remaining[refined] = False

    families.sort(key=lambda item: (-item["pixel_count"], item["color_rgb"]))
    if not families:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "NO_SEPARABLE_CHROMATIC_FAMILY",
            "saturated_pixel_count": total,
            "families": [],
        }
    residual_pixels = int(remaining.sum())
    # Residual saturated pixels do not by themselves mean that candidate
    # enumeration was truncated. The loop also stops normally when the
    # strongest residual hue cluster falls below minimum_family_fraction.
    # Mark truncation only when the configured family-count cap was reached;
    # every retained family is still only a candidate and must pass the
    # independent branch-continuity and trace-QC stages.
    family_limit_reached = (
        len(families) >= max_families
        and residual_pixels >= minimum_family_pixels
    )
    return {
        "status": (
            "UNIQUE_CHROMATIC_FAMILY" if len(families) == 1
            else "MULTIPLE_CHROMATIC_FAMILIES"
        ),
        "reason": "HUE_FAMILIES_ARE_CANDIDATES_NOT_CONFIRMED_SERIES",
        "saturated_pixel_count": total,
        "family_count": len(families),
        "families": families,
        "truncated": family_limit_reached,
        "residual_pixel_count": residual_pixels,
        "residual_pixel_fraction": residual_pixels / max(1, total),
        "family_limit_reached": family_limit_reached,
        "color_space": "HSV_HUE_FAMILY",
        "hue_tolerance_degrees": float(hue_tolerance_degrees),
        "axis_spine_exclusion": axis_spine_evidence,
        "provisional": True,
    }



def detect_achromatic_trace_family(
    image_path: Path,
    plot_box: tuple[int, int, int, int],
    *,
    maximum_chroma: int = 24,
    minimum_luminance: int = 28,
    maximum_luminance: int = 210,
    boundary_exclusion_fraction: float = 0.015,
    minimum_pixels: int = 48,
    minimum_pixel_fraction: float = 0.0008,
) -> dict:
    """Propose a neutral-pixel pool for geometric path separation.

    This is deliberately one achromatic candidate pool, not a claim that all
    neutral pixels belong to one scientific series. Connected-path and
    fragment-track validation must separate candidate traces downstream.
    """
    if maximum_chroma < 0 or not 0 <= minimum_luminance < maximum_luminance <= 255:
        raise ValueError("Invalid achromatic luminance/chroma bounds")
    if not 0 <= boundary_exclusion_fraction < 0.1:
        raise ValueError("boundary_exclusion_fraction must be in [0, 0.1)")
    if minimum_pixels < 1 or not 0 < minimum_pixel_fraction <= 1:
        raise ValueError("Invalid achromatic minimum-pixel thresholds")
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Achromatic trace detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]
    x0, y0, x1, y1 = [int(value) for value in plot_box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    if x1 <= x0 or y1 <= y0:
        return {"status": "NEEDS_REVIEW", "reason": "INVALID_PLOT_REGION", "families": []}

    region = rgb[y0:y1, x0:x1].astype(np.int16)
    region_height, region_width = region.shape[:2]
    luminance = (
        0.2126 * region[:, :, 0]
        + 0.7152 * region[:, :, 1]
        + 0.0722 * region[:, :, 2]
    )
    chroma = region.max(axis=2) - region.min(axis=2)
    mask = (
        (chroma <= int(maximum_chroma))
        & (luminance >= int(minimum_luminance))
        & (luminance <= int(maximum_luminance))
    )

    # Plot-frame strokes are geometrically tied to the crop boundary. Excluding
    # a narrow edge band avoids proposing the axes as data paths; the source
    # pixels remain untouched and the exclusion is recorded as provenance.
    edge = max(
        1,
        int(round(min(region_width, region_height) * boundary_exclusion_fraction)),
    )
    if edge * 2 >= min(region_width, region_height):
        return {"status": "NEEDS_REVIEW", "reason": "PLOT_REGION_TOO_SMALL", "families": []}
    mask[:edge, :] = False
    mask[-edge:, :] = False
    mask[:, :edge] = False
    mask[:, -edge:] = False

    active = int(mask.sum())
    fraction = active / max(1, region_width * region_height)
    if active < minimum_pixels or fraction < minimum_pixel_fraction:
        return {
            "status": "NEEDS_REVIEW",
            "reason": "INSUFFICIENT_ACHROMATIC_TRACE_PIXELS",
            "achromatic_pixel_count": active,
            "achromatic_pixel_fraction": fraction,
            "families": [],
        }

    center = int(round(float(np.median(luminance[mask]))))
    color = [center, center, center]
    candidate = {
        "family_type": "ACHROMATIC",
        "color_rgb": color,
        "color_tolerance": 0,
        "color_match": {
            "space": "ACHROMATIC_LUMINANCE_RANGE",
            "minimum_chroma": 0,
            "maximum_chroma": int(maximum_chroma),
            "minimum_luminance": int(minimum_luminance),
            "maximum_luminance": int(maximum_luminance),
            "boundary_exclusion_fraction": float(boundary_exclusion_fraction),
        },
        "pixel_count": active,
        "pixel_fraction": fraction,
        "median_luminance": center,
        "provisional": True,
    }
    return {
        "status": "UNIQUE_ACHROMATIC_FAMILY",
        "reason": "NEUTRAL_PIXEL_POOL_REQUIRES_GEOMETRIC_SERIES_SEPARATION",
        "family_count": 1,
        "families": [candidate],
        "achromatic_pixel_count": active,
        "achromatic_pixel_fraction": fraction,
        "plot_box": [x0, y0, x1, y1],
        "boundary_exclusion_pixels": edge,
        "luminance_bounds": [int(minimum_luminance), int(maximum_luminance)],
        "maximum_chroma": int(maximum_chroma),
        "provisional": True,
    }


def detect_colored_y_axis_spines(
    image_path: Path,
    plot_box: tuple[int, int, int, int],
    *,
    minimum_vertical_coverage: float = 0.35,
    hue_tolerance_degrees: float = 14.0,
    minimum_hue_purity: float = 0.80,
) -> dict:
    """Detect a persistent chromatic spine on the left/right plot boundary.

    This is supporting evidence for dual-Y assignment, not a curve detector.
    A color must occupy a substantial, vertically continuous portion of a
    narrow axis-edge strip and form one dominant circular-HSV hue family.
    A colored curve endpoint or isolated tick mark must not be sufficient.
    """
    if not 0 < minimum_vertical_coverage <= 1:
        raise ValueError("minimum_vertical_coverage must be between 0 and 1")
    if not 0 < hue_tolerance_degrees <= 45:
        raise ValueError("hue_tolerance_degrees must be between 0 and 45")
    if not 0 < minimum_hue_purity <= 1:
        raise ValueError("minimum_hue_purity must be between 0 and 1")
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Colored Y-axis detection requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        width, height = source.size
        x0, y0, x1, y1 = [int(value) for value in plot_box]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(width, x1), min(height, y1)
        if x1 <= x0 or y1 <= y0:
            return {
                "status": "NEEDS_REVIEW",
                "reason": "INVALID_PLOT_BOX",
                "sides": {},
            }
        plot_width, plot_height = x1 - x0, y1 - y0
        if plot_height < 30 or plot_width < 20:
            return {
                "status": "NEEDS_REVIEW",
                "reason": "PLOT_REGION_TOO_SMALL_FOR_AXIS_SPINE_EVIDENCE",
                "sides": {},
            }

        band_width = max(3, min(14, int(round(plot_width * 0.012))))
        y_start, y_end = min(y1, y0 + 1), max(y0 + 1, y1 - 1)
        side_boxes = {
            "LEFT": (
                max(0, x0 - 1), y_start,
                min(width, x0 + band_width), y_end,
            ),
            "RIGHT": (
                max(0, x1 - band_width), y_start,
                min(width, x1 + 1), y_end,
            ),
        }
        image_rgb = source.convert("RGB")
        sides = {}
        try:
            for side, box in side_boxes.items():
                sx0, sy0, sx1, sy1 = box
                if sx1 <= sx0 or sy1 <= sy0:
                    sides[side] = {
                        "status": "NO_AXIS_SPINE_COLOR_EVIDENCE",
                        "reason": "EMPTY_AXIS_EDGE_SAMPLE",
                    }
                    continue
                strip = np.asarray(
                    image_rgb.crop(box), dtype=np.uint8
                )
                hues, saturations, values = _rgb_to_hsv_arrays(
                    strip.reshape(-1, 3)
                )
                chromatic = (saturations >= 0.28) & (values >= 0.22)
                selected_count = int(chromatic.sum())
                if selected_count < max(18, int(round(plot_height * 0.10))):
                    sides[side] = {
                        "status": "NO_AXIS_SPINE_COLOR_EVIDENCE",
                        "reason": "INSUFFICIENT_CHROMATIC_EDGE_PIXELS",
                        "sample_pixel_count": int(strip.shape[0] * strip.shape[1]),
                        "chromatic_pixel_count": selected_count,
                    }
                    continue

                selected_hues = hues[chromatic]
                selected_rgb = strip.reshape(-1, 3)[chromatic]
                bin_width = 3.0
                bin_count = int(round(360.0 / bin_width))
                bins = np.floor(selected_hues / bin_width).astype(int) % bin_count
                histogram = np.bincount(bins, minlength=bin_count)
                seed_bin = int(histogram.argmax())
                seed_hue = (seed_bin + 0.5) * bin_width
                seed_distance = np.abs(
                    (selected_hues - seed_hue + 180.0) % 360.0 - 180.0
                )
                members = seed_distance <= hue_tolerance_degrees
                family_count = int(members.sum())
                purity = family_count / max(1, selected_count)
                family_hues = selected_hues[members]
                family_rgb = selected_rgb[members]

                angles = np.deg2rad(family_hues)
                center_hue = float(
                    np.rad2deg(
                        np.arctan2(np.sin(angles).mean(), np.cos(angles).mean())
                    ) % 360.0
                ) if family_count else None
                refined_distance = np.abs(
                    (selected_hues - center_hue + 180.0) % 360.0 - 180.0
                ) if center_hue is not None else np.full(selected_count, 180.0)
                refined_members = refined_distance <= hue_tolerance_degrees
                refined_count = int(refined_members.sum())
                purity = refined_count / max(1, selected_count)
                family_rgb = selected_rgb[refined_members]

                family_mask = np.zeros(chromatic.shape, dtype=bool)
                family_mask[chromatic] = refined_members
                family_rows = family_mask.reshape(strip.shape[0], strip.shape[1]).any(axis=1)
                row_coverage = float(family_rows.mean()) if len(family_rows) else 0.0
                longest_run = 0
                current_run = 0
                for present in family_rows:
                    current_run = current_run + 1 if bool(present) else 0
                    longest_run = max(longest_run, current_run)
                longest_run_fraction = longest_run / max(1, len(family_rows))

                detected = (
                    refined_count >= max(18, int(round(plot_height * 0.10)))
                    and row_coverage >= minimum_vertical_coverage
                    and longest_run_fraction >= minimum_vertical_coverage * 0.70
                    and purity >= minimum_hue_purity
                )
                if detected:
                    color_rgb = [
                        int(round(value)) for value in np.median(family_rgb, axis=0)
                    ]
                    sides[side] = {
                        "status": "CHROMATIC_Y_AXIS_SPINE_DETECTED",
                        "color_rgb": color_rgb,
                        "hue_center_degrees": round(float(center_hue), 3),
                        "hue_tolerance_degrees": float(hue_tolerance_degrees),
                        "hue_purity": round(float(purity), 4),
                        "vertical_row_coverage": round(row_coverage, 4),
                        "longest_vertical_run_fraction": round(
                            longest_run_fraction, 4
                        ),
                        "chromatic_pixel_count": refined_count,
                        "sample_pixel_count": int(strip.shape[0] * strip.shape[1]),
                        "sample_bbox": list(box),
                        "provisional": True,
                    }
                else:
                    sides[side] = {
                        "status": "NO_CONTINUOUS_CHROMATIC_SPINE",
                        "hue_center_degrees": (
                            round(float(center_hue), 3) if center_hue is not None else None
                        ),
                        "hue_purity": round(float(purity), 4),
                        "vertical_row_coverage": round(row_coverage, 4),
                        "longest_vertical_run_fraction": round(
                            longest_run_fraction, 4
                        ),
                        "chromatic_pixel_count": refined_count,
                        "sample_pixel_count": int(strip.shape[0] * strip.shape[1]),
                        "sample_bbox": list(box),
                    }
        finally:
            image_rgb.close()

    return {
        "status": (
            "CHROMATIC_Y_AXIS_SPINES_DETECTED"
            if any(
                item.get("status") == "CHROMATIC_Y_AXIS_SPINE_DETECTED"
                for item in sides.values()
            )
            else "NO_CHROMATIC_Y_AXIS_SPINE_DETECTED"
        ),
        "plot_box_pixels": [x0, y0, x1, y1],
        "sides": sides,
        "provisional": True,
    }



def estimate_ocr_text_ink_color(
    image_path: Path,
    text_rows: list[dict],
    *,
    minimum_pixels_per_label: int = 3,
    minimum_colored_labels: int = 2,
    minimum_saturation: int = 38,
    maximum_label_color_spread: float = 58.0,
) -> dict:
    """Estimate a shared chromatic ink color from OCR-located tick-label pixels.

    This is evidence for matching a curve to a color-coded Y axis, not a generic
    color classifier. At least two OCR boxes must contain consistent chromatic
    glyph pixels. Black/gray labels and inconsistent colors remain unresolved.
    """
    if minimum_pixels_per_label < 1 or minimum_colored_labels < 1:
        raise ValueError("minimum pixel and label counts must be positive")
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "OCR text-color analysis requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        image = np.asarray(source.convert("RGB"), dtype=np.uint8)
    height, width = image.shape[:2]
    label_colors = []
    label_pixel_counts = []
    for row in text_rows:
        polygon = row.get("polygon")
        try:
            points = [(float(point[0]), float(point[1])) for point in polygon]
        except (TypeError, ValueError, IndexError):
            continue
        if len(points) < 3:
            continue
        x0 = max(0, int(np.floor(min(point[0] for point in points))))
        y0 = max(0, int(np.floor(min(point[1] for point in points))))
        x1 = min(width, int(np.ceil(max(point[0] for point in points))) + 1)
        y1 = min(height, int(np.ceil(max(point[1] for point in points))) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        crop = image[y0:y1, x0:x1].reshape(-1, 3).astype(np.int16)
        saturation = crop.max(axis=1) - crop.min(axis=1)
        brightness = crop.max(axis=1)
        chromatic = crop[(saturation >= minimum_saturation) & (brightness >= 55) & (brightness < 250)]
        if len(chromatic) < minimum_pixels_per_label:
            continue
        # Prefer the dominant quantized ink cluster over a raw median:
        # antialiased glyph edges mix with the white background and can shift
        # the median far away from the actual axis-label color.
        quantization = 16
        quantized = ((chromatic + quantization // 2) // quantization) * quantization
        quantized = np.clip(quantized, 0, 255).astype(np.uint8)
        bins, counts = np.unique(quantized, axis=0, return_counts=True)
        dominant_bin = bins[int(counts.argmax())]
        dominant_pixels = chromatic[np.all(quantized == dominant_bin, axis=1)]
        center = np.median(dominant_pixels.astype(np.float32), axis=0)
        label_colors.append(center)
        label_pixel_counts.append(int(len(dominant_pixels)))

    if len(label_colors) < minimum_colored_labels:
        return {
            "status": "NO_CHROMATIC_TEXT_COLOR",
            "colored_label_count": len(label_colors),
            "required_label_count": minimum_colored_labels,
            "label_pixel_counts": label_pixel_counts,
        }
    centers = np.asarray(label_colors, dtype=np.float32)
    shared = np.median(centers, axis=0)
    distances = np.sqrt(((centers - shared) ** 2).sum(axis=1))
    spread = float(np.max(distances)) if len(distances) else 0.0
    if spread > maximum_label_color_spread:
        return {
            "status": "INCONSISTENT_TEXT_COLORS",
            "colored_label_count": len(label_colors),
            "label_colors_rgb": [[int(round(v)) for v in row] for row in centers],
            "color_spread": spread,
        }
    return {
        "status": "CHROMATIC_TEXT_COLOR_DETECTED",
        "color_rgb": [int(round(value)) for value in shared],
        "hue_degrees": _rgb_hue_degrees(shared),
        "colored_label_count": len(label_colors),
        "label_pixel_counts": label_pixel_counts,
        "color_spread": spread,
        "provisional": True,
    }
