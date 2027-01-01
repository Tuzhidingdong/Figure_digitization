from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .chart_classifier import classify_figure_region
from .context_index import extract_figure_caption_evidence


def _iter_caption_panel_letter_ranges(caption_text: str):
    """Yield ASCII letter endpoints from the supported caption range forms."""
    text = str(caption_text or "")

    def is_panel_letter(value: str) -> bool:
        return len(value) == 1 and "A" <= value.upper() <= "Z"

    for index, char in enumerate(text):
        if not is_panel_letter(char):
            continue
        if index and (text[index - 1].isalnum() or text[index - 1] == "_"):
            continue

        position = index + 1
        while position < len(text) and text[position].isspace():
            position += 1
        if position < len(text) and text[position] == ")":
            position += 1
        while position < len(text) and text[position].isspace():
            position += 1

        if position < len(text) and text[position] in "-–—":
            position += 1
        elif text[position:position + 2].lower() == "to":
            after_to = position + 2
            if after_to < len(text) and (
                text[after_to].isalnum() or text[after_to] == "_"
            ):
                continue
            position = after_to
        else:
            continue

        while position < len(text) and text[position].isspace():
            position += 1
        if position < len(text) and text[position] == "(":
            position += 1
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text) or not is_panel_letter(text[position]):
            continue

        first, last = char.upper(), text[position].upper()
        position += 1
        if position < len(text) and text[position] == ")":
            position += 1
        if position < len(text) and (
            text[position].isalnum() or text[position] == "_"
        ):
            continue
        yield first, last


def _caption_panel_label_metadata(
    caption_text: str,
    parsed_labels: list[str] | None,
) -> tuple[list[str], int | None, int | None]:
    """Return normalized labels plus an exact count or conservative span bound.

    Contiguous and sufficiently dense multi-label sequences are exact. Two
    distant endpoint labels remain only a span upper bound, never an exact
    two-panel budget.
    """
    labels = {
        str(label).strip().upper()
        for label in (parsed_labels or [])
        if len(str(label).strip()) == 1
        and "A" <= str(label).strip().upper() <= "Z"
    }
    for first, last in _iter_caption_panel_letter_ranges(caption_text):
        span = ord(last) - ord(first) + 1
        if ord(last) >= ord(first) and 2 <= span <= 12:
            labels.update(chr(code) for code in range(ord(first), ord(last) + 1))

    ordered = sorted(labels)
    if not ordered:
        return [], None, None
    if len(ordered) == 1:
        return ordered, 1, 1

    codes = [ord(label) for label in ordered]
    span = codes[-1] - codes[0] + 1
    if span == len(ordered):
        return ordered, len(ordered), len(ordered)
    if 2 <= span <= 12:
        if len(ordered) == 2:
            return ordered, None, span
        if len(ordered) >= 3 and (
            len(ordered) / span >= 0.70 or span - len(ordered) <= 2
        ):
            return ordered, len(ordered), len(ordered)
        return ordered, None, span
    return ordered, None, None


def _has_valid_panel_plot_box(panel: dict) -> bool:
    value = panel.get("plot_box")
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return False
    try:
        x0, y0, x1, y1 = [float(item) for item in value]
    except (TypeError, ValueError, OverflowError):
        return False
    return x1 > x0 and y1 > y0


def _auto_frame_bottom_limit(
    frame_bbox: tuple[int, int, int, int],
    frame_geometry: list[tuple[dict, int, int, int, int]],
    image_height: int,
) -> int:
    """Return a bounded bottom crop edge that cannot enter a lower sibling frame."""
    fx0, fy0, fx1, fy1 = [int(value) for value in frame_bbox]
    frame_width = max(1, fx1 - fx0)
    frame_height = max(1, fy1 - fy0)
    limit = min(
        int(image_height),
        fy1 + max(8, round(frame_height * 0.35)),
    )
    has_lower_blocker = False
    for _other_panel, ox0, oy0, ox1, oy1 in frame_geometry:
        if oy0 < fy1:
            continue
        overlap_x = max(0, min(fx1, ox1) - max(fx0, ox0))
        minimum_width = max(1, min(frame_width, ox1 - ox0))
        # A partial horizontal overlap still denotes a lower sibling:
        # 25% catches staggered layouts without treating a distant panel as
        # a blocker. In particular, avoid losing a blocker to rounding at 30%.
        if overlap_x < 0.25 * minimum_width:
            continue
        has_lower_blocker = True
        # The gutter midpoint leaves the lower sibling's plot and labels alone.
        limit = min(limit, (fy1 + oy0) // 2)
    if not has_lower_blocker:
        # A bottom-row frame has no sibling boundary to protect. Permit the
        # complete numeric tick row below the plot, plus a fixed pixel buffer.
        bottom_row_margin = max(12, round(frame_height * 0.55) + 12)
        limit = min(int(image_height), fy1 + bottom_row_margin)
    return max(fy1, limit)



def _auto_frame_bottom_ocr_vertical_margin(
    frame_bbox: tuple[int, int, int, int],
    bottom_boundary: int,
) -> int:
    """Keep OCR association near the X-axis while respecting sibling limits."""
    _fx0, fy0, _fx1, fy1 = [int(value) for value in frame_bbox]
    frame_height = max(1, fy1 - fy0)
    minimum_margin = max(8, round(frame_height * 0.20))
    available_margin = max(minimum_margin, int(bottom_boundary) - fy1)
    axis_label_cap = max(minimum_margin, round(frame_height * 0.35))
    return min(available_margin, axis_label_cap)


def _is_auto_frame_x_axis_ocr_row(
    center_x: float,
    frame_bbox: tuple[int, int, int, int],
) -> bool:
    """Accept below-frame OCR only when horizontally aligned with the plot."""
    fx0, _fy0, fx1, _fy1 = [int(value) for value in frame_bbox]
    horizontal_margin = max(8, round((fx1 - fx0) * 0.05))
    return fx0 - horizontal_margin <= float(center_x) <= fx1 + horizontal_margin


def _expand_auto_frame_bottom_y1(
    current_y1: int,
    frame_bbox: tuple[int, int, int, int],
    ocr_row_y_bounds: list[tuple[int, int]],
    frame_geometry: list[tuple[dict, int, int, int, int]],
    image_height: int,
) -> int:
    """Include nearby OCR rows below a plot frame without crossing its safe limit."""
    fx0, fy0, fx1, fy1 = [int(value) for value in frame_bbox]
    limit = _auto_frame_bottom_limit(
        (fx0, fy0, fx1, fy1), frame_geometry, image_height
    )
    expanded_y1 = min(limit, max(fy1, int(current_y1)))
    for row_y0, row_y1 in ocr_row_y_bounds:
        center_y = (float(row_y0) + float(row_y1)) / 2.0
        if fy1 < center_y <= limit:
            expanded_y1 = max(
                expanded_y1,
                min(limit, int(row_y1) + 12),
            )
    # On an unblocked bottom row, a tick row that lands within a few
    # pixels of the image edge is safer to retain through the edge than to
    # stop at an arbitrary 12 px interior margin.
    if limit == int(image_height) and limit - expanded_y1 <= 8:
        expanded_y1 = limit
    return min(limit, max(fy1, expanded_y1))


def _select_stronger_complete_panel_frame(
    image_path: Path,
    crop,
    current_plot_box: list[int] | tuple[int, int, int, int],
) -> dict | None:
    """Replace a weak local frame only when one clearly stronger closed frame exists."""
    from .plot_region import detect_plot_box, detect_plot_box_candidates

    try:
        current_x0, current_y0, current_x1, current_y1 = [
            int(value) for value in current_plot_box
        ]
    except (TypeError, ValueError, OverflowError):
        return None
    current_area = max(0, current_x1 - current_x0) * max(
        0, current_y1 - current_y0
    )
    if current_area <= 0:
        return None

    # Reuse the strict single-frame detector first. It explicitly declines
    # ambiguous multi-frame crops, which is safer than selecting one of several
    # competing local rectangles.
    with TemporaryDirectory(prefix="sfd-panel-frame-refine-") as temp_root:
        crop_path = Path(temp_root) / "panel-crop.png"
        crop.save(crop_path, format="PNG")
        strict_detection = detect_plot_box(crop_path)
    if strict_detection.get("status") == "PROVISIONAL_PLOT_BOX":
        strict_box = strict_detection.get("pixel_bbox")
        strict_coverage = strict_detection.get("side_coverage")
        if (
            isinstance(strict_box, (list, tuple))
            and len(strict_box) == 4
            and isinstance(strict_coverage, dict)
            and all(
                float(strict_coverage.get(side, 0.0)) >= 0.85
                for side in ("top", "bottom", "left", "right")
            )
        ):
            sx0, sy0, sx1, sy1 = [int(value) for value in strict_box]
            strict_area = max(0, sx1 - sx0) * max(0, sy1 - sy0)
            if strict_area >= current_area * 1.20:
                return {
                    **strict_detection,
                    "pixel_bbox": [sx0, sy0, sx1, sy1],
                }

    result = detect_plot_box_candidates(
        image_path,
        max_candidates=16,
        minimum_line_fraction=0.12,
        minimum_adjacent_coverage=0.50,
        max_axis_lines=32,
        _source_image=crop,
        _suppress_enclosing_frames=False,
    )
    raw_candidates = result.get("candidates", [])
    if not isinstance(raw_candidates, list):
        return None

    candidates = []
    for candidate in raw_candidates:
        if not isinstance(candidate, dict) or not _has_complete_plot_frame(
            candidate, minimum_side_coverage=0.85
        ):
            continue
        bbox = candidate.get("pixel_bbox")
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            continue
        try:
            x0, y0, x1, y1 = [int(value) for value in bbox]
        except (TypeError, ValueError, OverflowError):
            continue
        area = max(0, x1 - x0) * max(0, y1 - y0)
        if area < current_area * 1.20:
            continue
        candidates.append((candidate, area))

    # Different luminance passes can report the same frame more than once.
    # Collapse those duplicates, but do not guess when two distinct strong
    # frames are present in the crop.
    distinct = []
    for candidate, area in sorted(
        candidates,
        key=lambda item: (
            float(item[0].get("score") or 0.0),
            item[1],
        ),
        reverse=True,
    ):
        x0, y0, x1, y1 = [int(value) for value in candidate["pixel_bbox"]]
        duplicate = False
        for prior, _prior_area in distinct:
            px0, py0, px1, py1 = [int(value) for value in prior["pixel_bbox"]]
            ix0, iy0 = max(x0, px0), max(y0, py0)
            ix1, iy1 = min(x1, px1), min(y1, py1)
            intersection = max(0, ix1 - ix0) * max(0, iy1 - iy0)
            union = area + _prior_area - intersection
            if union > 0 and intersection / float(union) >= 0.50:
                duplicate = True
                break
        if not duplicate:
            distinct.append((candidate, area))

    return distinct[0][0] if len(distinct) == 1 else None




def _panel_relative_plot_box_with_raster_edge_padding(
    frame_bbox: tuple[int, int, int, int],
    panel_bbox: tuple[int, int, int, int] | list[int],
) -> list[int]:
    """Convert a closed frame to a panel-relative half-open raster crop."""
    fx0, fy0, fx1, fy1 = [int(value) for value in frame_bbox]
    px0, py0, px1, py1 = [int(value) for value in panel_bbox]
    frame_width = max(1, fx1 - fx0)
    frame_height = max(1, fy1 - fy0)
    pad_x = max(1, round(frame_width * 0.01))
    # Preserve the closed frame stroke and near-edge data traces when the
    # panel-relative crop is formed; 1% clipped the upper/lower trace bands on
    # tightly detected raster panels.
    pad_y = max(2, round(frame_height * 0.025))
    panel_width = max(1, px1 - px0)
    panel_height = max(1, py1 - py0)
    return [
        max(0, fx0 - px0 - pad_x),
        max(0, fy0 - py0 - pad_y),
        min(panel_width, fx1 - px0 + pad_x),
        min(panel_height, fy1 - py0 + pad_y),
    ]

def _refine_weak_panel_frame_geometries(
    image_path: Path,
    frame_geometry: list[tuple],
) -> list[tuple]:
    """Resolve weak frames before they determine sibling blockers and OCR crop bounds."""
    from PIL import Image

    refined_geometry = list(frame_geometry)
    with Image.open(image_path) as source:
        for geometry_index, (panel, _fx0, _fy0, _fx1, _fy1) in enumerate(
            refined_geometry
        ):
            coverage = panel.get("plot_frame_side_coverage")
            try:
                weak_frame = not isinstance(coverage, dict) or sum(
                    float(coverage.get(side, 0.0)) >= 0.85
                    for side in ("top", "bottom", "left", "right")
                ) < 3
            except (TypeError, ValueError, OverflowError):
                weak_frame = True
            if not weak_frame:
                continue

            panel_bbox = panel.get("bbox")
            current_plot_box = panel.get("plot_box")
            if (
                not isinstance(panel_bbox, (list, tuple))
                or len(panel_bbox) != 4
                or not isinstance(current_plot_box, (list, tuple))
                or len(current_plot_box) != 4
            ):
                continue
            try:
                panel_x0, panel_y0, panel_x1, panel_y1 = [
                    int(value) for value in panel_bbox
                ]
            except (TypeError, ValueError, OverflowError):
                continue
            if panel_x1 <= panel_x0 or panel_y1 <= panel_y0:
                continue

            panel_height = max(1, _fy1 - _fy0)
            left_boundary = max(0, _fx0 - round(source.size[0] * 0.45))
            right_boundary = min(
                source.size[0], _fx1 + round(source.size[0] * 0.45)
            )
            for other_panel, ox0, oy0, ox1, oy1 in refined_geometry:
                if other_panel is panel:
                    continue
                vertical_overlap = max(
                    0, min(_fy1, oy1) - max(_fy0, oy0)
                )
                minimum_height = max(1, min(panel_height, oy1 - oy0))
                if vertical_overlap / float(minimum_height) < 0.30:
                    continue
                if ox1 <= _fx0:
                    left_boundary = max(left_boundary, ox1)
                elif ox0 >= _fx1:
                    right_boundary = min(right_boundary, ox0)

            # The initial panel box is only a small margin around its weak
            # candidate. Expand the temporary detector crop to the same
            # sibling-clipped horizontal search limits used by OCR assignment.
            crop_x0 = min(panel_x0, left_boundary)
            crop_x1 = max(panel_x1, right_boundary)
            crop = source.crop((crop_x0, panel_y0, crop_x1, panel_y1))
            crop_plot_box = [
                _fx0 - crop_x0, _fy0 - panel_y0,
                _fx1 - crop_x0, _fy1 - panel_y0,
            ]
            try:
                stronger = _select_stronger_complete_panel_frame(
                    image_path, crop, crop_plot_box
                )
            finally:
                crop.close()
            if stronger is None:
                continue

            try:
                sx0, sy0, sx1, sy1 = [
                    int(value) for value in stronger["pixel_bbox"]
                ]
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if sx1 <= sx0 or sy1 <= sy0:
                continue

            global_frame = [
                crop_x0 + sx0,
                panel_y0 + sy0,
                crop_x0 + sx1,
                panel_y0 + sy1,
            ]
            panel["plot_frame_bbox_pixels"] = global_frame
            panel["bbox"][0] = min(panel_x0, global_frame[0])
            panel["bbox"][2] = max(panel_x1, global_frame[2])

            panel["plot_frame_side_coverage"] = dict(
                stronger.get("side_coverage") or {}
            )
            panel["plot_frame_score"] = stronger.get("score")
            panel["plot_frame_refinement"] = (
                "STRONG_COMPLETE_FRAME_BEFORE_OCR_CROP_ASSIGNMENT"
            )
            refined_geometry[geometry_index] = (panel, *global_frame)

    return refined_geometry

def _split_wide_merged_frame_candidate(
    image_path: Path,
    candidate: dict,
    image_size: tuple[int, int],
) -> list[dict]:
    """Split a wide enclosing frame only when a blank gutter and two axis systems agree."""
    import numpy as np
    from PIL import Image

    bbox = candidate.get("pixel_bbox")
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return []
    try:
        x0, y0, x1, y1 = [int(value) for value in bbox]
    except (TypeError, ValueError, OverflowError):
        return []

    image_width, image_height = [int(value) for value in image_size]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(image_width, x1), min(image_height, y1)
    frame_width, frame_height = x1 - x0, y1 - y0
    if (
        frame_width < 180
        or frame_height < 80
        or frame_width / float(max(1, frame_height)) < 2.2
    ):
        return []

    with Image.open(image_path) as source:
        crop = source.crop((x0, y0, x1, y1))
        ink = _ink_mask(crop)
        crop.close()

    crop_height, crop_width = ink.shape
    band_y0 = max(1, round(crop_height * 0.10))
    band_y1 = min(crop_height - 1, round(crop_height * 0.90))
    if band_y1 - band_y0 < 40:
        return []

    column_counts = ink[band_y0:band_y1].sum(axis=0)
    blank_threshold = max(1, round((band_y1 - band_y0) * 0.003))
    minimum_gap = max(5, round(crop_width * 0.008))
    central_gutters = [
        (start, end)
        for start, end in _runs(column_counts <= blank_threshold)
        if (
            end - start >= minimum_gap
            and start >= crop_width * 0.25
            and end <= crop_width * 0.75
        )
    ]
    if not central_gutters:
        return []

    def independent_axis_evidence(region) -> dict | None:
        region_height, region_width = region.shape
        if (
            region_width < max(90, round(frame_width * 0.30))
            or region_height < max(70, round(frame_height * 0.55))
        ):
            return None

        vertical_y0 = max(1, round(region_height * 0.08))
        vertical_y1 = min(region_height - 1, round(region_height * 0.95))
        vertical_x0 = max(1, round(region_width * 0.03))
        vertical_x1 = max(vertical_x0 + 1, round(region_width * 0.45))
        if vertical_y1 <= vertical_y0 or vertical_x1 <= vertical_x0:
            return None

        vertical_profile = region[
            vertical_y0:vertical_y1, vertical_x0:vertical_x1
        ].mean(axis=0)
        axis_x = vertical_x0 + int(np.argmax(vertical_profile))
        vertical_support = float(np.max(vertical_profile))

        horizontal_y0 = max(1, round(region_height * 0.55))
        horizontal_y1 = min(region_height - 1, round(region_height * 0.97))
        horizontal_x0 = max(1, round(region_width * 0.05))
        horizontal_x1 = min(
            region_width - 1, round(region_width * 0.95)
        )
        if horizontal_y1 <= horizontal_y0 or horizontal_x1 <= horizontal_x0:
            return None

        horizontal_profile = region[
            horizontal_y0:horizontal_y1, horizontal_x0:horizontal_x1
        ].mean(axis=1)
        axis_y = horizontal_y0 + int(np.argmax(horizontal_profile))
        horizontal_support = float(np.max(horizontal_profile))

        vertical_neighborhood = region[
            vertical_y0:axis_y,
            max(0, axis_x - 1):min(region_width, axis_x + 2),
        ]
        horizontal_neighborhood = region[
            max(0, axis_y - 1):min(region_height, axis_y + 2),
            horizontal_x0:horizontal_x1,
        ]
        vertical_coverage = (
            float(np.any(vertical_neighborhood, axis=1).mean())
            if vertical_neighborhood.size else 0.0
        )
        horizontal_coverage = (
            float(np.any(horizontal_neighborhood, axis=0).mean())
            if horizontal_neighborhood.size else 0.0
        )
        intersection = region[
            max(0, axis_y - 1):min(region_height, axis_y + 2),
            max(0, axis_x - 1):min(region_width, axis_x + 2),
        ].any()
        if not (
            vertical_support >= 0.58
            and horizontal_support >= 0.58
            and vertical_coverage >= 0.58
            and horizontal_coverage >= 0.58
            and intersection
        ):
            return None
        return {
            "vertical_axis_x": int(axis_x),
            "horizontal_axis_y": int(axis_y),
            "vertical_support": round(vertical_support, 4),
            "horizontal_support": round(horizontal_support, 4),
            "vertical_coverage": round(vertical_coverage, 4),
            "horizontal_coverage": round(horizontal_coverage, 4),
        }

    gutter_start, gutter_end = max(
        central_gutters,
        key=lambda run: (
            run[1] - run[0],
            -abs((run[0] + run[1]) / 2.0 - crop_width / 2.0),
        ),
    )
    split_x = (gutter_start + gutter_end) // 2
    left_evidence = independent_axis_evidence(ink[:, :split_x])
    right_evidence = independent_axis_evidence(ink[:, split_x:])
    if left_evidence is None or right_evidence is None:
        return []

    split_global_x = x0 + split_x
    common = {
        "candidate_type": "WIDE_FRAME_SPLIT_BY_INDEPENDENT_SIDE_AXES",
        "parent_plot_frame_bbox": [x0, y0, x1, y1],
        "split_gutter_bbox": [
            x0 + gutter_start, y0, x0 + gutter_end, y1
        ],
        "split_axis": "VERTICAL",
    }
    score = float(candidate.get("score") or 0.0)
    return [
        {
            **candidate,
            **common,
            "pixel_bbox": [x0, y0, split_global_x, y1],
            "side_axis_evidence": left_evidence,
            "score": score,
        },
        {
            **candidate,
            **common,
            "pixel_bbox": [split_global_x, y0, x1, y1],
            "side_axis_evidence": right_evidence,
            "score": score,
        },
    ]


def _runs(mask) -> list[tuple[int, int]]:
    values = [bool(value) for value in mask]
    output: list[tuple[int, int]] = []
    start = None
    for index, value in enumerate(values + [False]):
        if value and start is None:
            start = index
        elif not value and start is not None:
            output.append((start, index))
            start = None
    return output


def _ink_mask(image):
    import numpy as np

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    luminance = (
        0.2126 * rgb[:, :, 0].astype(np.float32)
        + 0.7152 * rgb[:, :, 1].astype(np.float32)
        + 0.0722 * rgb[:, :, 2].astype(np.float32)
    )
    chroma = rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
    return (luminance < 246) | ((chroma > 28) & (luminance < 252))




def _split_failed_panel_plot_frames(
    image_path: Path,
    panels: list[dict],
    image_size: tuple[int, int],
    *,
    max_panels: int = 12,
) -> tuple[list[dict], list[dict]]:
    """Split only explicitly ambiguous plot-less panels into independent frames.

    This final-list fallback never changes panels with an existing plot_box and
    only runs after the single-frame detector explicitly reports ambiguity.
    Candidate selection is tiered and uses greedy NMS so one nested distractor
    cannot discard otherwise independent subplot frames.
    """
    import math

    import numpy as np
    from PIL import Image

    from .plot_region import (
        _frame_side_support,
        _intersection_over_union,
        detect_plot_box,
        detect_plot_box_candidates,
    )

    image_width, image_height = [int(value) for value in image_size]
    updated_panels: list[dict] = []
    diagnostics: list[dict] = []

    def valid_plot_box(value) -> bool:
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            return False
        try:
            x0, y0, x1, y1 = [float(item) for item in value]
        except (TypeError, ValueError, OverflowError):
            return False
        return x1 > x0 and y1 > y0

    def contains(outer, inner) -> bool:
        return (
            outer[0] <= inner[0]
            and outer[1] <= inner[1]
            and outer[2] >= inner[2]
            and outer[3] >= inner[3]
        )

    def finite_score(value) -> float:
        try:
            score = float(value or 0.0)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return score if math.isfinite(score) else 0.0

    def greedy_nms(candidates: list[dict]) -> list[dict]:
        ordered = sorted(
            candidates,
            key=lambda item: item["_selection_key"],
            reverse=True,
        )
        selected: list[dict] = []
        for candidate in ordered:
            box = candidate["pixel_bbox"]
            suppressed = any(
                _intersection_over_union(box, prior["pixel_bbox"]) >= 0.10
                or contains(box, prior["pixel_bbox"])
                or contains(prior["pixel_bbox"], box)
                for prior in selected
            )
            if suppressed:
                continue
            selected.append(candidate)
            if len(selected) >= max_panels:
                break
        return selected

    with Image.open(image_path) as source, TemporaryDirectory(
        prefix="sfd-failed-panel-frame-"
    ) as temp_root:
        for panel_index, panel_row in enumerate(panels):
            panel = dict(panel_row)
            if valid_plot_box(panel.get("plot_box")):
                updated_panels.append(panel)
                continue

            bbox = panel.get("bbox")
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                updated_panels.append(panel)
                continue
            try:
                px0, py0, px1, py1 = [int(value) for value in bbox]
            except (TypeError, ValueError, OverflowError):
                updated_panels.append(panel)
                continue
            px0, py0 = max(0, px0), max(0, py0)
            px1, py1 = min(image_width, px1), min(image_height, py1)
            if px1 - px0 < 40 or py1 - py0 < 40:
                updated_panels.append(panel)
                continue

            crop_path = Path(temp_root) / f"panel-{panel_index:03d}.png"
            with source.crop((px0, py0, px1, py1)) as crop:
                crop.save(crop_path, format="PNG")
                single_detection = detect_plot_box(crop_path)
                reason = str(single_detection.get("reason") or "")
                if (
                    single_detection.get("status") != "NEEDS_REVIEW"
                    or not reason.startswith(("MULTIPLE_", "NO_UNAMBIGUOUS_"))
                ):
                    updated_panels.append(panel)
                    continue

                rgb = np.asarray(crop.convert("RGB"), dtype=np.uint8)
                luminance = (
                    0.2126 * rgb[:, :, 0].astype(np.float32)
                    + 0.7152 * rgb[:, :, 1].astype(np.float32)
                    + 0.0722 * rgb[:, :, 2].astype(np.float32)
                )
                crop_width, crop_height = crop.size
                crop_area = max(1, crop_width * crop_height)
                raw_candidate_count = 0
                pooled_candidates: list[dict] = []

                for threshold in (178.0, 200.0):
                    candidate_result = detect_plot_box_candidates(
                        crop_path,
                        max_candidates=min(24, max(8, max_panels * 2)),
                        minimum_line_fraction=0.06,
                        minimum_adjacent_coverage=0.34,
                        max_axis_lines=48,
                        _source_image=crop,
                        _suppress_enclosing_frames=False,
                        _luminance_threshold=threshold,
                    )
                    raw_candidates = candidate_result.get("candidates", [])
                    if isinstance(raw_candidates, list):
                        raw_candidate_count += len(raw_candidates)
                    else:
                        continue

                    for candidate in raw_candidates:
                        if not isinstance(candidate, dict):
                            continue
                        candidate_box = candidate.get("pixel_bbox")
                        if (
                            not isinstance(candidate_box, (list, tuple))
                            or len(candidate_box) != 4
                        ):
                            continue
                        try:
                            cx0, cy0, cx1, cy1 = [
                                int(value) for value in candidate_box
                            ]
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if (
                            cx0 < 0 or cy0 < 0
                            or cx1 > crop_width or cy1 > crop_height
                            or cx1 <= cx0 or cy1 <= cy0
                        ):
                            continue

                        side_support = _frame_side_support(
                            luminance <= threshold, (cx0, cy0, cx1, cy1)
                        )
                        side_coverage = {
                            side: float(side_support[side]["support"])
                            for side in ("top", "bottom", "left", "right")
                        }
                        bottom_support = side_coverage["bottom"]
                        left_support = side_coverage["left"]
                        width = cx1 - cx0
                        height = cy1 - cy0
                        area = width * height
                        area_fraction = area / float(crop_area)
                        aspect_ratio = width / float(max(1, height))
                        minimum_side = min(side_coverage.values())
                        mean_side = sum(side_coverage.values()) / 4.0

                        # Tier 1: closed or nearly closed rectangular frames.
                        if (
                            minimum_side >= 0.72
                            and mean_side >= 0.82
                            and bottom_support >= 0.82
                            and left_support >= 0.82
                        ):
                            selection_tier = "TIER1"
                            tier_priority = 2
                            min_side_or_bl_support = minimum_side
                        # Tier 2 is considered only when Tier 1 cannot supply
                        # two independent frames. It deliberately accepts L axes.
                        elif (
                            bottom_support >= 0.82
                            and left_support >= 0.82
                            and 0.06 <= area_fraction <= 0.70
                            and 0.25 <= aspect_ratio <= 4.5
                        ):
                            selection_tier = "TIER2"
                            tier_priority = 1
                            min_side_or_bl_support = min(
                                bottom_support, left_support
                            )
                        else:
                            continue

                        score = finite_score(candidate.get("score"))
                        accepted = dict(candidate)
                        accepted.update({
                            "pixel_bbox": [cx0, cy0, cx1, cy1],
                            "side_support_any": side_support,
                            "side_coverage_any": side_coverage,
                            "luminance_threshold": threshold,
                            "_selection_tier": selection_tier,
                            "_selection_key": (
                                tier_priority,
                                min_side_or_bl_support,
                                score,
                                area,
                            ),
                        })
                        duplicate_index = next(
                            (
                                index
                                for index, prior in enumerate(pooled_candidates)
                                if _intersection_over_union(
                                    accepted["pixel_bbox"], prior["pixel_bbox"]
                                ) >= 0.50
                            ),
                            None,
                        )
                        if duplicate_index is None:
                            pooled_candidates.append(accepted)
                        elif (
                            accepted["_selection_key"]
                            > pooled_candidates[duplicate_index]["_selection_key"]
                        ):
                            pooled_candidates[duplicate_index] = accepted

                tier1_candidates = [
                    item for item in pooled_candidates
                    if item["_selection_tier"] == "TIER1"
                ]
                tier1_selected = greedy_nms(tier1_candidates)
                if len(tier1_selected) >= 2:
                    nms_selected = tier1_selected
                    selected_tier = "TIER1"
                else:
                    # Re-run over the combined pool. Tier priority in the sort
                    # key guarantees all eligible Tier 1 boxes are considered
                    # before Tier 2 open-axis candidates.
                    nms_selected = greedy_nms(pooled_candidates)
                    selected_tier = "TIER2"

                parent_id = str(panel.get("panel_id") or "auto-panel")
                if len(nms_selected) < 2:
                    updated_panels.append(panel)
                    diagnostics.append({
                        "source_panel_id": parent_id,
                        "status": "NO_INDEPENDENT_FRAMES",
                        "trigger_reason": reason,
                        "raw_candidate_count": raw_candidate_count,
                        "candidate_count": len(pooled_candidates),
                        "nms_selected_count": len(nms_selected),
                    })
                    continue

                # The panel list is kept in normal reading order; NMS ranking
                # remains available on each selected candidate for diagnostics.
                selected_candidates = sorted(
                    nms_selected,
                    key=lambda item: (
                        item["pixel_bbox"][1],
                        item["pixel_bbox"][0],
                    ),
                )
                child_panels = []
                for child_index, candidate in enumerate(selected_candidates, 1):
                    fx0, fy0, fx1, fy1 = [
                        px0 + candidate["pixel_bbox"][0],
                        py0 + candidate["pixel_bbox"][1],
                        px0 + candidate["pixel_bbox"][2],
                        py0 + candidate["pixel_bbox"][3],
                    ]
                    frame_width = fx1 - fx0
                    frame_height = fy1 - fy0
                    margin_x = max(18, round(frame_width * 0.16))
                    margin_y = max(18, round(frame_height * 0.20))
                    child_x0 = max(px0, fx0 - margin_x)
                    child_y0 = max(py0, fy0 - margin_y)
                    child_x1 = min(px1, fx1 + margin_x)
                    child_y1 = min(py1, fy1 + margin_y)

                    for sibling in selected_candidates:
                        sx0, sy0, sx1, sy1 = [
                            px0 + sibling["pixel_bbox"][0],
                            py0 + sibling["pixel_bbox"][1],
                            px0 + sibling["pixel_bbox"][2],
                            py0 + sibling["pixel_bbox"][3],
                        ]
                        if (sx0, sy0, sx1, sy1) == (fx0, fy0, fx1, fy1):
                            continue
                        sibling_width = sx1 - sx0
                        sibling_height = sy1 - sy0
                        overlap_y = max(0, min(fy1, sy1) - max(fy0, sy0))
                        overlap_x = max(0, min(fx1, sx1) - max(fx0, sx0))
                        if overlap_y >= 0.30 * min(frame_height, sibling_height):
                            if sy1 <= fy0:
                                child_y0 = max(child_y0, sy1)
                            elif sy0 >= fy1:
                                child_y1 = min(child_y1, sy0)
                        if overlap_x >= 0.30 * min(frame_width, sibling_width):
                            if sx1 <= fx0:
                                child_x0 = max(child_x0, sx1)
                            elif sx0 >= fx1:
                                child_x1 = min(child_x1, sx0)

                    if (
                        child_x0 > fx0 or child_y0 > fy0
                        or child_x1 < fx1 or child_y1 < fy1
                        or child_x1 <= child_x0 or child_y1 <= child_y0
                    ):
                        child_panels = []
                        break

                    child_panels.append({
                        "panel_id": f"{parent_id}-sub-{child_index:02d}",
                        "label": panel.get("label"),
                        "bbox": [
                            int(child_x0), int(child_y0),
                            int(child_x1), int(child_y1),
                        ],
                        "bbox_coordinate_space": "IMAGE_PIXELS",
                        "plot_box": [
                            int(fx0 - child_x0), int(fy0 - child_y0),
                            int(fx1 - child_x0), int(fy1 - child_y0),
                        ],
                        "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
                        "plot_frame_bbox_pixels": [fx0, fy0, fx1, fy1],
                        "plot_frame_score": candidate.get("score"),
                        "plot_frame_candidate_type": candidate.get(
                            "candidate_type", "RECTANGULAR_FRAME"
                        ),
                        "plot_frame_tier": candidate["_selection_tier"],
                        "plot_frame_side_support_any": candidate[
                            "side_support_any"
                        ],
                        "segmentation_provenance": (
                            "AUTO_FAILED_PANEL_INDEPENDENT_FRAME_FALLBACK"
                        ),
                        "segmentation_status": "PROVISIONAL_PLOT_FRAME_SPLIT",
                        "segmentation_confidence": round(
                            max(0.0, min(0.95, finite_score(candidate.get("score")))),
                            4,
                        ),
                        "segmentation_confidence_status": "HEURISTIC_UNCALIBRATED",
                        "split_parent_panel_id": parent_id,
                        "split_trigger_reason": reason,
                        "split_luminance_threshold": candidate[
                            "luminance_threshold"
                        ],
                    })

                if len(child_panels) < 2:
                    updated_panels.append(panel)
                    continue

                updated_panels.extend(child_panels)
                diagnostics.append({
                    "source_panel_id": parent_id,
                    "status": "SPLIT_INDEPENDENT_FRAMES",
                    "trigger_reason": reason,
                    "thresholds_tried": [178.0, 200.0],
                    "candidate_count": len(pooled_candidates),
                    "raw_candidate_count": raw_candidate_count,
                    "nms_selected_count": len(nms_selected),
                    "selected_tier": selected_tier,
                    "selected_candidate_tiers": [
                        row["plot_frame_tier"] for row in child_panels
                    ],
                    "accepted_plot_frame_boxes": [
                        row["plot_frame_bbox_pixels"] for row in child_panels
                    ],
                })

    return updated_panels, diagnostics

def _has_complete_plot_frame(candidate: dict, minimum_side_coverage: float = 0.55) -> bool:
    """Return true only when all four independent frame sides are supported."""
    coverage = candidate.get("side_coverage")
    if not isinstance(coverage, dict):
        return False
    try:
        return all(
            float(coverage.get(side, 0.0)) >= minimum_side_coverage
            for side in ("top", "bottom", "left", "right")
        )
    except (TypeError, ValueError, OverflowError):
        return False


def _best_split(mask, rect: tuple[int, int, int, int], min_gap: int,
                projection_threshold: float, min_child_fraction: float):
    x0, y0, x1, y1 = rect
    region = mask[y0:y1, x0:x1]
    height, width = region.shape
    candidates = []

    for axis, profile, dimension in (
        ("horizontal", region.mean(axis=1), height),
        ("vertical", region.mean(axis=0), width),
    ):
        for start, end in _runs(profile <= projection_threshold):
            gap = end - start
            if gap < min_gap or start < dimension * 0.06 or end > dimension * 0.94:
                continue
            first_size, second_size = start, dimension - end
            if min(first_size, second_size) < dimension * min_child_fraction:
                continue
            if axis == "horizontal":
                first = mask[y0:y0 + start, x0:x1]
                second = mask[y0 + end:y1, x0:x1]
                boxes = (
                    (x0, y0, x1, y0 + start),
                    (x0, y0 + end, x1, y1),
                )
            else:
                first = mask[y0:y1, x0:x0 + start]
                second = mask[y0:y1, x0 + end:x1]
                boxes = (
                    (x0, y0, x0 + start, y1),
                    (x0 + end, y0, x1, y1),
                )
            total_area = max(1, int(mask.shape[0] * mask.shape[1]))
            if any(
                (box[2] - box[0]) * (box[3] - box[1]) < total_area * 0.045
                for box in boxes
            ):
                continue
            if min(int(first.sum()), int(second.sum())) < 35:
                continue
            if min(float(first.mean()), float(second.mean())) < 0.002:
                continue
            gap_fraction = gap / dimension
            balance = min(first_size, second_size) / max(first_size, second_size)
            blankness = 1.0 - min(
                1.0, float(profile[start:end].mean()) / max(projection_threshold, 1e-9)
            )
            score = (
                0.55 * min(1.0, gap_fraction / 0.04)
                + 0.30 * balance
                + 0.15 * blankness
            )
            candidates.append((score, axis, start, end, boxes))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    best = candidates[0]
    return {
        "score": float(best[0]),
        "axis": best[1],
        "start": best[2],
        "end": best[3],
        "boxes": best[4],
    }


def _split_ultrawide_short_strip_panels(
    mask,
    *,
    max_panels: int,
) -> list[tuple[int, int, int, int]]:
    """Split a very wide, short raster strip at broad vertical whitespace."""
    height, width = mask.shape
    if (
        width < 400
        or height >= 110
        or width / float(max(1, height)) <= 6.0
        or max_panels < 2
    ):
        return []

    minimum_gap = max(4, round(height * 0.08))
    minimum_child_width = max(16, round(height * 0.80))
    maximum_panel_aspect = 6.0

    def has_panel_content(x0: int, x1: int) -> bool:
        region = mask[:, x0:x1]
        region_width = x1 - x0
        if region_width <= 0 or region.size == 0:
            return False
        area = int(region.size)
        active = int(region.sum())
        return (
            active >= max(35, round(area * 0.002))
            and active / float(area) >= 0.002
            and float(region.any(axis=1).mean()) >= 0.18
            and float(region.any(axis=0).mean()) >= 0.12
        )

    def best_vertical_gutter(x0: int, x1: int):
        region_width = x1 - x0
        if region_width < minimum_child_width * 2 + minimum_gap:
            return None
        profile = mask[:, x0:x1].mean(axis=0)
        candidates = []
        for start, end in _runs(profile <= 0.05):
            gap = end - start
            if gap < minimum_gap:
                continue
            left_width, right_width = start, region_width - end
            if min(left_width, right_width) < minimum_child_width:
                continue
            left_x1, right_x0 = x0 + start, x0 + end
            if not (
                has_panel_content(x0, left_x1)
                and has_panel_content(right_x0, x1)
            ):
                continue
            balance = min(left_width, right_width) / float(
                max(left_width, right_width)
            )
            blankness = 1.0 - min(
                1.0, float(profile[start:end].mean()) / 0.05
            )
            gap_strength = min(1.0, gap / max(minimum_gap, height * 0.30))
            score = 0.50 * gap_strength + 0.30 * balance + 0.20 * blankness
            candidates.append((score, gap, start, end))
        if not candidates:
            return None
        candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))
        return candidates[0][2], candidates[0][3]

    def partition(
        x0: int,
        x1: int,
        *,
        force_split: bool = False,
    ) -> list[tuple[int, int, int, int]]:
        region_width = x1 - x0
        aspect = region_width / float(max(1, height))
        if not force_split and aspect <= maximum_panel_aspect:
            return [(x0, 0, x1, height)]
        gutter = best_vertical_gutter(x0, x1)
        if gutter is None:
            return [(x0, 0, x1, height)]
        start, end = gutter
        left_x1, right_x0 = x0 + start, x0 + end
        left = partition(x0, left_x1)
        right = partition(right_x0, x1)
        if (
            not left
            or not right
            or len(left) + len(right) > max_panels
        ):
            return [(x0, 0, x1, height)]
        return left + right

    boxes = partition(0, width, force_split=True)
    if len(boxes) < 2 or len(boxes) > max_panels:
        return []
    for x0, _y0, x1, _y1 in boxes:
        aspect = (x1 - x0) / float(max(1, height))
        if (
            not 0.80 <= aspect <= maximum_panel_aspect
            or not has_panel_content(x0, x1)
        ):
            return []
    return sorted(boxes, key=lambda box: box[0])


def detect_panel_regions(
    image_path: Path,
    *,
    ocr_rows: list[dict] | None = None,
    max_panels: int = 12,
    projection_threshold: float = 0.006,
    minimum_gap_fraction: float = 0.008,
    minimum_child_fraction: float = 0.20,
    caption: str | None = None,
    vector_frame_boxes: list | None = None,
) -> dict[str, Any]:
    """Conservatively split a raster figure at broad, near-white gutters.

    This is geometric panel segmentation only. It does not identify scientific
    content or infer panel labels. A single unsplit image is returned as a
    reviewable fallback rather than inventing panel boundaries.
    """
    # OCR is optional. Normalize the absent-evidence case once so caption-only
    # and no-OCR callers follow the same conservative path without TypeError.
    ocr_rows = list(ocr_rows or [])
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError(
            "Panel segmentation requires Pillow and NumPy: pip install '.[images]'"
        ) from exc

    with Image.open(image_path) as source:
        width, height = source.size
        if (
            width >= 400
            and height < 110
            and width / float(max(1, height)) > 6.0
        ):
            strip_mask = _ink_mask(source)
            strip_boxes = _split_ultrawide_short_strip_panels(
                strip_mask, max_panels=max_panels
            )
            if len(strip_boxes) >= 2:
                panels = [
                    {
                        "panel_id": f"auto-{index:02d}",
                        "label": None,
                        "bbox": [x0, y0, x1, y1],
                        "bbox_coordinate_space": "IMAGE_PIXELS",
                        "segmentation_provenance": (
                            "AUTO_RASTER_WHITESPACE_SEGMENTATION"
                        ),
                        "segmentation_status": "PROVISIONAL_GEOMETRY_SPLIT",
                        "segmentation_confidence": 0.75,
                        "segmentation_confidence_status": "UN_CALIBRATED",
                        "split_axis": "VERTICAL",
                        "split_source": "SHORT_STRIP_WHITESPACE",
                    }
                    for index, (x0, y0, x1, y1) in enumerate(strip_boxes, 1)
                ]
                panels, fallback_split_diagnostics = _split_failed_panel_plot_frames(
                    image_path, panels, (width, height), max_panels=max_panels
                )
                return {
                    "status": "PROVISIONAL_PANELS_DETECTED",
                    "reason": "ULTRAWIDE_SHORT_STRIP_VERTICAL_GUTTERS",
                    "image_size": [width, height],
                    "panel_count": len(panels),
                    "panel_budget": len(panels),
                    **(
                        {"failed_panel_plot_frame_split": fallback_split_diagnostics}
                        if fallback_split_diagnostics else {}
                    ),
                    "panel_budget_source": (
                        "ULTRAWIDE_SHORT_STRIP_VERTICAL_GUTTERS"
                    ),
                    "panel_count_prior": {
                        "expected_panel_count": None,
                        "observed_panel_count": len(panels),
                        "count_mismatch": False,
                    },
                    "panels": panels,
                    "provisional": True,
                }
        if width < 100 or height < 100:
            return {
                "status": "NEEDS_REVIEW",
                "reason": "IMAGE_TOO_SMALL_FOR_PANEL_SEGMENTATION",
                "image_size": [width, height],
                "panels": [],
            }
        mask = _ink_mask(source)
        ocr_masked_pixels = 0
        if isinstance(ocr_rows, list) and ocr_rows:
            # Text boxes can bridge otherwise clear inter-panel gutters in
            # projection-based segmentation. Remove only their local ink from
            # the geometry mask; the source pixels and OCR evidence remain
            # untouched for later panel extraction.
            for row in ocr_rows:
                if not isinstance(row, dict):
                    continue
                polygon = row.get("polygon")
                if not isinstance(polygon, list) or len(polygon) < 4:
                    continue
                try:
                    points = [
                        (float(point[0]), float(point[1]))
                        for point in polygon
                        if isinstance(point, (list, tuple)) and len(point) >= 2
                    ]
                    if len(points) < 4:
                        continue
                    x0 = max(0, int(np.floor(min(point[0] for point in points))) - 1)
                    y0 = max(0, int(np.floor(min(point[1] for point in points))) - 1)
                    x1 = min(width, int(np.ceil(max(point[0] for point in points))) + 2)
                    y1 = min(height, int(np.ceil(max(point[1] for point in points))) + 2)
                except (TypeError, ValueError, OverflowError, IndexError):
                    continue
                if x1 > x0 and y1 > y0:
                    before = int(mask[y0:y1, x0:x1].sum())
                    mask[y0:y1, x0:x1] = False
                    ocr_masked_pixels += before

    from .plot_region import detect_plot_box, detect_plot_box_candidates

    vector_frame_present = bool(
        isinstance(vector_frame_boxes, list)
        and any(
            isinstance(item, (list, tuple)) and len(item) == 4
            or isinstance(item, dict) and (
                isinstance(item.get("pixel_bbox"), (list, tuple))
                and len(item["pixel_bbox"]) == 4
            )
            for item in vector_frame_boxes
        )
    )
    caption_text = " ".join([str(caption or "")] + [
        str(row.get("text") or "") for row in ocr_rows
        if isinstance(row, dict)
    ])
    caption_evidence = extract_figure_caption_evidence(caption_text)
    (
        caption_panel_labels,
        caption_panel_count_exact,
        caption_panel_count_upper_bound,
    ) = _caption_panel_label_metadata(
        caption_text, caption_evidence.get("panel_labels", [])
    )
    caption_evidence = dict(caption_evidence)
    caption_evidence["panel_labels"] = caption_panel_labels

    # Reject paragraph-like raster crops before projections or local frame scans.
    # A complete plot frame or a supplied vector frame always vetoes rejection.
    full_plot_detection = detect_plot_box(image_path)
    body_text_diagnostic = classify_figure_region(
        ocr_rows,
        (width, height),
        caption=caption,
        has_plot_frame=full_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX",
        has_vector_frame=vector_frame_present,
    )
    if body_text_diagnostic.get("should_reject"):
        return {
            "status": "REJECTED_BODY_TEXT_REGION",
            "reason": "REJECTED_BODY_TEXT_REGION",
            "image_size": [width, height],
            "body_text_rejection_diagnostic": {
                **body_text_diagnostic,
                "plot_frame_preflight": full_plot_detection,
                "vector_frame_present": vector_frame_present,
            },
            "panels": [],
            "provisional": True,
        }

    if not bool(np.any(mask)):
        return {
            "status": "NEEDS_REVIEW",
            "reason": "NO_VISIBLE_FIGURE_CONTENT",
            "image_size": [width, height],
            "panels": [],
        }

    # Determine the split budget from caption labels first, then independent
    # closed plot frames. A single enclosing plot frame fixes the budget at one,
    # preventing internal legend/curve whitespace from creating pseudo-panels.
    frame_preflight = detect_plot_box_candidates(image_path)
    frame_candidates_preflight = [
        item for item in frame_preflight.get("candidates", [])
        if isinstance(item, dict) and _has_complete_plot_frame(item)
    ]
    if caption_panel_count_exact is not None and caption_panel_count_exact >= 2:
        panel_budget = min(max_panels, caption_panel_count_exact)
        panel_budget_source = "CAPTION_PANEL_LABELS"
    elif (
        caption_panel_count_upper_bound is not None
        and caption_panel_count_upper_bound >= 2
    ):
        panel_budget = min(max_panels, caption_panel_count_upper_bound)
        panel_budget_source = "CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND"
    elif len(frame_candidates_preflight) >= 2:
        panel_budget = min(max_panels, len(frame_candidates_preflight))
        panel_budget_source = "INDEPENDENT_COMPLETE_PLOT_FRAMES"
    elif full_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX":
        panel_budget = 1
        panel_budget_source = "ONE_COMPLETE_OUTER_PLOT_FRAME"
    else:
        panel_budget = min(max_panels, 1)
        panel_budget_source = "NO_INDEPENDENT_PANEL_EVIDENCE"

    def make_panel_count_prior(observed_count: int) -> dict:
        exact_count = (
            caption_panel_count_exact
            if caption_panel_count_exact is not None
            and caption_panel_count_exact >= 2
            else None
        )
        return {
            "expected_panel_count": exact_count,
            "caption_panel_count_upper_bound": caption_panel_count_upper_bound,
            "candidate_complete_plot_frames": len(frame_candidates_preflight),
            "observed_panel_count": observed_count,
            "count_mismatch": bool(
                exact_count is not None and observed_count != exact_count
            ),
        }

    leaves: list[tuple[tuple[int, int, int, int], float]] = []

    def split(
        rect: tuple[int, int, int, int],
        inherited_score: float = 0.0,
        budget: int = 1,
    ) -> None:
        if budget <= 1:
            leaves.append((rect, inherited_score))
            return
        x0, y0, x1, y1 = rect
        minimum_gap = max(3, round(min(x1 - x0, y1 - y0) * minimum_gap_fraction))
        candidate = _best_split(
            mask, rect, minimum_gap, projection_threshold, minimum_child_fraction
        )
        if candidate is None:
            leaves.append((rect, inherited_score))
            return
        first_budget = max(1, budget // 2)
        second_budget = max(1, budget - first_budget)
        for child_index, box in enumerate(candidate["boxes"]):
            child_budget = first_budget if child_index == 0 else second_budget
            split(box, max(inherited_score, candidate["score"]), child_budget)

    split((0, 0, width, height), budget=panel_budget)
    leaves.sort(key=lambda item: (item[0][1], item[0][0]))
    panels = []
    for index, (box, score) in enumerate(leaves, 1):
        x0, y0, x1, y1 = box
        box_width = x1 - x0
        box_height = y1 - y0
        area_fraction = (box_width * box_height) / float(width * height)
        # Panel rows can be intentionally short (e.g. a narrow upper plot
        # stacked above another plot inside one labeled panel). Reject tiny
        # fragments by area and minimum dimension, not by requiring every
        # panel to occupy 18% of the full figure in both directions.
        if (
            box_width < width * 0.06
            or box_height < height * 0.06
            or area_fraction < 0.045
        ):
            continue
        panels.append({
            "panel_id": f"auto-{index:02d}",
            "label": None,
            "bbox": [int(x0), int(y0), int(x1), int(y1)],
            "bbox_coordinate_space": "IMAGE_PIXELS",
            "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
            "segmentation_status": "PROVISIONAL_GEOMETRY_SPLIT",
            "segmentation_confidence": round(min(0.90, 0.55 + 0.25 * score), 4),
            "segmentation_confidence_status": "UN_CALIBRATED",
        })

    # Expand whitespace leaves through the inter-row gutter to retain
    # X-axis tick labels and titles that sit just below the plot frame. Keep
    # adjacent panels non-overlapping by stopping at the next row's start.
    for panel in panels:
        box = panel.get("bbox")
        if not isinstance(box, list) or len(box) != 4:
            continue
        x0, y0, x1, y1 = [int(value) for value in box]
        following_rows = []
        for other in panels:
            if other is panel:
                continue
            ox0, oy0, ox1, oy1 = [int(value) for value in other["bbox"]]
            if oy0 < y1:
                continue
            overlap_x = max(0, min(x1, ox1) - max(x0, ox0))
            denominator = max(1, min(x1 - x0, ox1 - ox0))
            if overlap_x / denominator >= 0.50:
                following_rows.append(oy0)
        if following_rows:
            panel["bbox"] = [x0, y0, x1, min(height, min(following_rows))]

    # Whitespace boundaries can cut off numeric Y tick labels that sit in
    # the gutter immediately beside a plot. Reattach each nearby numeric OCR
    # box to its nearest panel edge before panel crops are created. This keeps
    # axis evidence with the panel without widening every crop blindly.
    if isinstance(ocr_rows, list) and ocr_rows:
        numeric_tick_boxes = []
        for row in ocr_rows:
            if not isinstance(row, dict):
                continue
            text_value = str(row.get("text") or "").strip()
            numeric_value = (
                text_value.replace("−", "-").replace("—", "-")
                .replace(",", "").replace(" ", "")
            )
            try:
                float(numeric_value)
            except (TypeError, ValueError, OverflowError):
                continue
            polygon = row.get("polygon")
            if not isinstance(polygon, list) or len(polygon) < 4:
                continue
            try:
                points = [
                    (float(point[0]), float(point[1]))
                    for point in polygon
                    if isinstance(point, (list, tuple)) and len(point) >= 2
                ]
            except (TypeError, ValueError, OverflowError, IndexError):
                continue
            if len(points) < 4:
                continue
            rx0 = max(0, int(np.floor(min(point[0] for point in points))))
            ry0 = max(0, int(np.floor(min(point[1] for point in points))))
            rx1 = min(width, int(np.ceil(max(point[0] for point in points))))
            ry1 = min(height, int(np.ceil(max(point[1] for point in points))))
            if rx1 > rx0 and ry1 > ry0:
                numeric_tick_boxes.append((
                    rx0, ry0, rx1, ry1,
                    (rx0 + rx1) / 2.0, (ry0 + ry1) / 2.0,
                ))

        horizontal_margin = max(8, round(width * 0.045))
        vertical_margin = max(4, round(height * 0.025))
        assigned_tick_boxes: dict[int, list[tuple[int, int, int, int]]] = {
            index: [] for index in range(len(panels))
        }
        for tick_box in numeric_tick_boxes:
            rx0, ry0, rx1, ry1, center_x, center_y = tick_box
            candidates = []
            for index, panel in enumerate(panels):
                px0, py0, px1, py1 = [int(value) for value in panel["bbox"]]
                if center_y < py0 - vertical_margin or center_y > py1 + vertical_margin:
                    continue
                if center_x < px0:
                    distance = px0 - center_x
                elif center_x > px1:
                    distance = center_x - px1
                else:
                    continue
                if distance <= horizontal_margin:
                    candidates.append((distance, index))
            if candidates:
                _, selected_index = min(candidates, key=lambda item: (item[0], item[1]))
                assigned_tick_boxes[selected_index].append((rx0, ry0, rx1, ry1))

        for index, boxes in assigned_tick_boxes.items():
            if not boxes:
                continue
            panel = panels[index]
            px0, py0, px1, py1 = [int(value) for value in panel["bbox"]]
            expanded_x0 = min(px0, *(box[0] for box in boxes))
            expanded_x1 = max(px1, *(box[2] for box in boxes))
            panel["bbox"] = [
                max(0, expanded_x0), py0, min(width, expanded_x1), py1
            ]
            panel["ocr_tick_labels_included"] = len(boxes)

    # Run plot-frame fallback whenever whitespace splitting did not produce
    # at least two geometrically usable panels. The pre-filter leaf count is
    # not sufficient: recursive splits can yield several text-sized fragments
    # that are all rejected by the minimum panel geometry gate.
    leaf_diagnostics = []
    for box, score in leaves:
        x0, y0, x1, y1 = box
        width_fraction = (x1 - x0) / float(width)
        height_fraction = (y1 - y0) / float(height)
        area_fraction = width_fraction * height_fraction
        rejected = (
            width_fraction < 0.06
            or height_fraction < 0.06
            or area_fraction < 0.045
        )
        leaf_diagnostics.append({
            "bbox": [int(x0), int(y0), int(x1), int(y1)],
            "score": float(score),
            "width_fraction": width_fraction,
            "height_fraction": height_fraction,
            "area_fraction": area_fraction,
            "rejected_by_minimum_geometry": rejected,
        })

    # Whitespace leaves can still be composite rows/columns: a full-width
    # leaf may contain several plot frames, while a wide short leaf may be one
    # of multiple vertically stacked plots. Do not stop at the first two
    # leaves in those cases; send them through the independent plot-frame scan.
    contains_composite_region = any(
        (panel["bbox"][2] - panel["bbox"][0]) >= width * 0.55
        or (panel["bbox"][3] - panel["bbox"][1]) >= height * 0.72
        for panel in panels
    )
    caption_count_mismatch = (
        caption_panel_count_exact is not None
        and caption_panel_count_exact >= 2
        and len(panels) != caption_panel_count_exact
    )
    native_multiframe_fallthrough = False
    whitespace_fallback_panels: list[dict] = []
    whitespace_fallback_diagnostics: list[dict] = []
    if (
        (
            not caption_count_mismatch
            and (
                len(panels) >= 4
                or (len(panels) >= 2 and not contains_composite_region)
            )
        )
        or (panel_budget >= 2 and len(panels) == panel_budget)
    ):
        split_panels, fallback_split_diagnostics = _split_failed_panel_plot_frames(
            image_path, panels, (width, height), max_panels=max_panels
        )
        panels = split_panels
        has_failed_multiple_frame_split = any(
            isinstance(item, dict)
            and item.get("status") == "NO_INDEPENDENT_FRAMES"
            and str(item.get("trigger_reason") or "").startswith("MULTIPLE_")
            and isinstance(item.get("nms_selected_count"), (int, float))
            and int(item.get("nms_selected_count", 0)) < 2
            for item in fallback_split_diagnostics
        )
        if (
            panels
            and all(not _has_valid_panel_plot_box(panel) for panel in panels)
            and has_failed_multiple_frame_split
        ):
            # The whitespace panels are only coarse parent regions. A failed
            # single-frame MULTIPLE_* scan must not hide the native whole-image
            # and region-local multi-frame detector below.
            native_multiframe_fallthrough = True
            whitespace_fallback_panels = [dict(panel) for panel in panels]
            whitespace_fallback_diagnostics = list(fallback_split_diagnostics)
        else:
            return {
                "status": "PROVISIONAL_PANELS_DETECTED",
                "reason": "BROAD_WHITESPACE_GUTTERS_AFTER_OCR_MASK" if ocr_masked_pixels else "BROAD_WHITESPACE_GUTTERS",
                "image_size": [width, height],
                "ocr_layout_evidence": {
                    "status": "APPLIED" if ocr_masked_pixels else "NOT_AVAILABLE",
                    "masked_ink_pixel_count": ocr_masked_pixels,
                    "ocr_row_count": len(ocr_rows) if isinstance(ocr_rows, list) else 0,
                },
                "panel_count": len(panels),
                "panel_budget": panel_budget,
                **(
                    {"failed_panel_plot_frame_split": fallback_split_diagnostics}
                    if fallback_split_diagnostics else {}
                ),
                "panel_budget_source": panel_budget_source,
                "caption_panel_labels": caption_evidence.get("panel_labels", []),
                "panel_count_prior": make_panel_count_prior(len(panels)),
                "body_text_rejection_diagnostic": body_text_diagnostic,
                "panels": panels,
                "provisional": True,
            }

    frame_detections = []
    frames = []

    def add_frame(candidate: dict, offset_x: int = 0, offset_y: int = 0,
                  source_region: list[int] | None = None) -> None:
        bbox = candidate.get("pixel_bbox")
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            return
        try:
            x0, y0, x1, y1 = [int(value) for value in bbox]
        except (TypeError, ValueError, OverflowError):
            return
        x0, y0, x1, y1 = (
            x0 + offset_x, y0 + offset_y, x1 + offset_x, y1 + offset_y
        )
        if x1 <= x0 or y1 <= y0:
            return
        item = dict(candidate)
        item["pixel_bbox"] = [x0, y0, x1, y1]
        item["image_size"] = [width, height]
        item["normalized_bbox"] = [
            x0 / width, y0 / height, x1 / width, y1 / height
        ]
        if source_region is not None:
            item["source_region_bbox"] = list(source_region)
        frames.append(item)

    # A conservative full-image rectangular detector can retain a large plot
    # that spans most of the figure. It complements, rather than replaces,
    # local multi-frame scans because a dense row of subplots can hide its
    # vertical dividers in the whole-image projection.
    if full_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX":
        add_frame({
            "pixel_bbox": full_plot_detection.get("pixel_bbox"),
            "score": full_plot_detection.get("score", 0.0),
            "candidate_type": "FULL_IMAGE_RECTANGULAR_FRAME",
            "side_coverage": full_plot_detection.get("side_coverage", {}),
            "provisional": True,
        })

    # Scan independent horizontal bands and overlapping column tiles. Real
    # papers often place three compact plots on one row; a single full-width
    # projection lets vertical traces in one panel monopolize the strongest
    # axis columns and hide the middle panel.
    scan_regions: set[tuple[int, int, int, int]] = set()
    if full_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX":
        _, _full_y0, _, full_y1 = [
            int(value) for value in full_plot_detection["pixel_bbox"]
        ]
        # A full-size plot frame is authoritative for its own band. Only scan
        # the figure area below it, avoiding false sub-panels carved out of the
        # same plot (a single time-series chart must remain a single panel).
        lower_y0 = max(round(height * 0.50), full_y1 + round(height * 0.04))
        if height - lower_y0 >= height * 0.18:
            scan_y_bands = [(lower_y0, height)]
        else:
            scan_y_bands = []
    else:
        scan_y_bands = [
            (0, round(height * 0.52)),
            (round(height * 0.45), height),
        ]

    # Also retain sufficiently large non-trivial recursive whitespace leaves.
    for box, _ in leaves:
        x0, y0, x1, y1 = [int(value) for value in box]
        if (
            x1 - x0 >= width * 0.18 and y1 - y0 >= height * 0.18
            and not (x0 == 0 and y0 == 0 and x1 == width and y1 == height)
        ):
            scan_regions.add((x0, y0, x1, y1))

    column_windows = (
        # Isolated near-third columns keep neighboring plot traces and tick
        # marks from crowding the axis candidate ranking for a narrow panel.
        (0.00, 0.36), (0.32, 0.68), (0.64, 1.00),
        # Wider overlapping windows retain plots that span more than one
        # column, such as a two-axis comparison panel in the lower figure row.
        (0.00, 0.44), (0.28, 0.72), (0.56, 1.00),
        (0.00, 0.68), (0.32, 1.00),
    )
    for band_y0, band_y1 in scan_y_bands:
        band_height = band_y1 - band_y0
        if band_height < height * 0.18:
            continue
        for left_fraction, right_fraction in column_windows:
            region_x0 = round(width * left_fraction)
            region_x1 = round(width * right_fraction)
            if region_x1 - region_x0 >= width * 0.18:
                scan_regions.add((region_x0, band_y0, region_x1, band_y1))

    with Image.open(image_path) as source:
        for region_x0, region_y0, region_x1, region_y1 in sorted(
            scan_regions, key=lambda box: (box[1], box[0], box[3], box[2])
        ):
            region_width = region_x1 - region_x0
            region_height = region_y1 - region_y0
            if (
                region_width < width * 0.18
                or region_height < height * 0.18
                or (region_x0 == 0 and region_y0 == 0
                    and region_x1 == width and region_y1 == height)
            ):
                continue

            crop = source.crop((region_x0, region_y0, region_x1, region_y1))
            # Standard and relaxed passes inspect the same pixels. Keep the
            # crop in memory and share threshold-independent decoded planes;
            # do not encode a temporary PNG only to decode it again.
            analysis_cache = {}
            try:
                local_detection = detect_plot_box_candidates(
                    image_path,
                    _source_image=crop,
                    _analysis_cache=analysis_cache,
                )
                local_candidates = local_detection.get("candidates", [])
                frame_detections.append({
                    "region_bbox": [
                        region_x0, region_y0, region_x1, region_y1
                    ],
                    "image_size": [region_width, region_height],
                    "detection_mode": "STANDARD",
                    "detection": local_detection,
                })
                if not local_candidates:
                    # Reuse the same decoded raster, ink planes and integral
                    # images while changing only the established retry thresholds.
                    relaxed_detection = detect_plot_box_candidates(
                        image_path,
                        max_candidates=16,
                        minimum_line_fraction=0.06,
                        minimum_adjacent_coverage=0.34,
                        max_axis_lines=48,
                        _source_image=crop,
                        _analysis_cache=analysis_cache,
                    )
                    local_candidates = relaxed_detection.get("candidates", [])
                    frame_detections.append({
                        "region_bbox": [
                            region_x0, region_y0, region_x1, region_y1
                        ],
                        "image_size": [region_width, region_height],
                        "detection_mode": "RELAXED_BORDER_RETRY",
                        "detection": relaxed_detection,
                    })
                for candidate in local_candidates:
                    add_frame(
                        candidate, region_x0, region_y0,
                        [region_x0, region_y0, region_x1, region_y1],
                    )
            finally:
                crop.close()

    def intersection_over_union(first, second):
        ax0, ay0, ax1, ay1 = first
        bx0, by0, bx1, by1 = second
        ix0, iy0 = max(ax0, bx0), max(ay0, by0)
        ix1, iy1 = min(ax1, bx1), min(ay1, by1)
        intersection = max(0, ix1 - ix0) * max(0, iy1 - iy0)
        area_a = max(1, ax1 - ax0) * max(1, ay1 - ay0)
        area_b = max(1, bx1 - bx0) * max(1, by1 - by0)
        return intersection / max(1, area_a + area_b - intersection)

    # Prefer large, conservative frames and then append region-local frames.
    # Suppress local fragments fully explained by a larger enclosing plot.
    frames.sort(key=lambda item: (
        -(
            (item["pixel_bbox"][2] - item["pixel_bbox"][0])
            * (item["pixel_bbox"][3] - item["pixel_bbox"][1])
        ),
        -float(item.get("score", 0.0)),
    ))
    deduplicated = []
    for candidate in frames:
        box = candidate["pixel_bbox"]
        candidate_area = max(1, (box[2] - box[0]) * (box[3] - box[1]))
        explained_by_outer = False
        for prior in deduplicated:
            prior_box = prior["pixel_bbox"]
            if intersection_over_union(box, prior_box) >= 0.55:
                explained_by_outer = True
                break
            px0, py0, px1, py1 = prior_box
            if px0 <= box[0] and py0 <= box[1] and px1 >= box[2] and py1 >= box[3]:
                explained_by_outer = True
                break
            # A candidate whose center is inside a previously accepted plot
            # and whose area is mostly covered is an internal trace/grid
            # fragment, not a separate panel.
            cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
            if (
                px0 <= cx <= px1 and py0 <= cy <= py1
                and intersection_over_union(box, prior_box) > 0.12
            ):
                explained_by_outer = True
                break
        if not explained_by_outer:
            deduplicated.append(candidate)

    # A wide local frame may actually be a row/column group containing
    # multiple adjacent plots. Refine it with a second, region-local whitespace
    # projection: the full-figure split cannot see these gutters when another
    # panel occupies the same x/y projection elsewhere in the image.
    refined_frames = []
    for candidate in deduplicated:
        side_by_side_children = []
        if caption_panel_count_exact != 1 and max_panels >= 2:
            side_by_side_children = _split_wide_merged_frame_candidate(
                image_path, candidate, (width, height)
            )
        if len(side_by_side_children) == 2:
            refined_frames.extend(side_by_side_children)
            panel_budget = min(max_panels, max(panel_budget, 2))
            if panel_budget_source == "ONE_COMPLETE_OUTER_PLOT_FRAME":
                panel_budget_source = "WIDE_FRAME_INDEPENDENT_SIDE_AXES"
            continue

        x0, y0, x1, y1 = candidate["pixel_bbox"]
        box_width, box_height = x1 - x0, y1 - y0
        if (
            candidate.get("candidate_type") == "FULL_IMAGE_RECTANGULAR_FRAME"
            or box_width * box_height < width * height * 0.12
            or (
                _has_complete_plot_frame(candidate)
                and len(frame_candidates_preflight) >= 2
            )
        ):
            refined_frames.append(candidate)
            continue
        split = _best_split(
            mask,
            (x0, y0, x1, y1),
            max(4, round(min(box_width, box_height) * 0.008)),
            max(projection_threshold, 0.006),
            0.22,
        )
        if split is None:
            refined_frames.append(candidate)
            continue
        children = []
        for child_box in split["boxes"]:
            cx0, cy0, cx1, cy1 = [int(value) for value in child_box]
            child_width, child_height = cx1 - cx0, cy1 - cy0
            if (
                child_width < width * 0.18
                or child_height < height * 0.18
                or child_width * child_height < width * height * 0.045
            ):
                continue
            child = dict(candidate)
            child["pixel_bbox"] = [cx0, cy0, cx1, cy1]
            child["candidate_type"] = "PLOT_FRAME_SPLIT_BY_LOCAL_GUTTER"
            child["parent_plot_frame_bbox"] = [x0, y0, x1, y1]
            child["local_gutter_axis"] = split["axis"]
            child["local_gutter_score"] = round(float(split["score"]), 4)
            child["score"] = min(
                0.95, float(candidate.get("score", 0.0)) + 0.03
            )
            child["image_size"] = [width, height]
            child["normalized_bbox"] = [
                cx0 / width, cy0 / height, cx1 / width, cy1 / height,
            ]
            children.append(child)
        if len(children) >= 2:
            refined_frames.extend(children)
        else:
            refined_frames.append(candidate)
    # Re-deduplicate after local-gutter refinement. The local tile scans
    # can contribute small fragments from the same frame that was just split
    # into its real child panels. Those fragments were not contained by the
    # parent candidate during the first pass, so they must be suppressed now.
    refined_frames.sort(key=lambda item: -(
        (item["pixel_bbox"][2] - item["pixel_bbox"][0])
        * (item["pixel_bbox"][3] - item["pixel_bbox"][1])
    ))
    deduplicated = []
    for candidate in refined_frames:
        box = candidate["pixel_bbox"]
        candidate_area = max(
            1, (box[2] - box[0]) * (box[3] - box[1])
        )
        explained_by_refined_panel = False
        for prior in deduplicated:
            prior_box = prior["pixel_bbox"]
            prior_area = max(
                1, (prior_box[2] - prior_box[0])
                * (prior_box[3] - prior_box[1])
            )
            if prior_area < candidate_area * 1.12:
                continue
            ix0, iy0 = max(box[0], prior_box[0]), max(box[1], prior_box[1])
            ix1, iy1 = min(box[2], prior_box[2]), min(box[3], prior_box[3])
            covered = (
                max(0, ix1 - ix0) * max(0, iy1 - iy0)
            ) / float(candidate_area)
            if covered >= 0.88:
                explained_by_refined_panel = True
                break
        if not explained_by_refined_panel:
            deduplicated.append(candidate)

    # Join adjacent frame fragments that share the same top/bottom extent.
    # Internal vertical grid lines can be ranked ahead of a faint outer side,
    # splitting one real panel into two touching rectangles. A tiny pixel gap
    # is allowed for anti-aliased or interrupted borders, but distinct panels
    # separated by a visible gutter remain independent.
    stitch_gap = max(6, round(width * 0.008))
    stitched = list(deduplicated)
    changed = True
    while changed:
        changed = False
        for first_index in range(len(stitched)):
            if changed:
                break
            first = stitched[first_index]
            ax0, ay0, ax1, ay1 = first["pixel_bbox"]
            for second_index in range(first_index + 1, len(stitched)):
                second = stitched[second_index]
                bx0, by0, bx1, by1 = second["pixel_bbox"]
                overlap_y = max(0, min(ay1, by1) - max(ay0, by0))
                min_height = max(1, min(ay1 - ay0, by1 - by0))
                if overlap_y / min_height < 0.90:
                    continue
                if abs(ay0 - by0) > max(8, round(height * 0.015)):
                    continue
                if abs(ay1 - by1) > max(8, round(height * 0.015)):
                    continue
                gap = max(0, max(ax0, bx0) - min(ax1, bx1))
                first_region = first.get("source_region_bbox")
                second_region = second.get("source_region_bbox")
                same_scan_region = False
                if (
                    isinstance(first_region, (list, tuple))
                    and len(first_region) == 4
                    and isinstance(second_region, (list, tuple))
                    and len(second_region) == 4
                ):
                    try:
                        rx0 = max(int(first_region[0]), int(second_region[0]))
                        ry0 = max(int(first_region[1]), int(second_region[1]))
                        rx1 = min(int(first_region[2]), int(second_region[2]))
                        ry1 = min(int(first_region[3]), int(second_region[3]))
                        overlap_area = max(0, rx1 - rx0) * max(0, ry1 - ry0)
                        first_area = max(
                            1,
                            (int(first_region[2]) - int(first_region[0]))
                            * (int(first_region[3]) - int(first_region[1])),
                        )
                        second_area = max(
                            1,
                            (int(second_region[2]) - int(second_region[0]))
                            * (int(second_region[3]) - int(second_region[1])),
                        )
                        same_scan_region = (
                            overlap_area / float(min(first_area, second_area)) >= 0.95
                        )
                    except (TypeError, ValueError, OverflowError):
                        same_scan_region = False
                # A single subplot can be returned as two narrow frame fragments
                # by the same overlapping tile (e.g. an internal divider or
                # dual-axis boundary). Rejoin only when provenance is shared,
                # vertical extents match, and the combined footprint remains a
                # plausible single panel. Distinct complete frames with a real
                # gutter remain separate.
                union_width = max(ax1, bx1) - min(ax0, bx0)
                first_width = ax1 - ax0
                second_width = bx1 - bx0
                same_panel_fragments = (
                    same_scan_region
                    and first_width < width * 0.18
                    and second_width < width * 0.18
                    and width * 0.18 <= union_width <= width * 0.34
                    and gap <= max(stitch_gap, round(width * 0.04))
                )
                if (
                    _has_complete_plot_frame(first)
                    and _has_complete_plot_frame(second)
                    and not same_panel_fragments
                ):
                    continue
                if gap > (
                    max(stitch_gap, round(width * 0.04))
                    if same_panel_fragments else stitch_gap
                ):
                    continue
                union_box = [
                    min(ax0, bx0), min(ay0, by0),
                    max(ax1, bx1), max(ay1, by1),
                ]
                merged = dict(first)
                merged["pixel_bbox"] = union_box
                merged["score"] = min(
                    float(first.get("score", 0.0)),
                    float(second.get("score", 0.0)),
                )
                merged["candidate_type"] = "STITCHED_ADJACENT_FRAME_SEGMENTS"
                merged["stitched_from"] = [
                    list(first["pixel_bbox"]), list(second["pixel_bbox"])
                ]
                merged["image_size"] = [width, height]
                merged["normalized_bbox"] = [
                    union_box[0] / width, union_box[1] / height,
                    union_box[2] / width, union_box[3] / height,
                ]
                stitched[first_index] = merged
                stitched.pop(second_index)
                changed = True
                break
    deduplicated = stitched

    # If local scans and the conservative full-frame scan do not expose at
    # least two panels, retain the original whole-image multi-frame fallback.
    global_frame_detection = frame_preflight
    if len(deduplicated) < 2:
        for candidate in global_frame_detection.get("candidates", []):
            add_frame(candidate)
        for candidate in frames:
            box = candidate["pixel_bbox"]
            explained = False
            for prior in deduplicated:
                prior_box = prior["pixel_bbox"]
                if intersection_over_union(box, prior_box) >= 0.55:
                    explained = True
                    break
                if (
                    prior_box[0] <= box[0] and prior_box[1] <= box[1]
                    and prior_box[2] >= box[2] and prior_box[3] >= box[3]
                ):
                    explained = True
                    break
            if not explained:
                deduplicated.append(candidate)

    frame_limit = min(12, max_panels)
    if caption_panel_count_exact is not None and caption_panel_count_exact >= 2:
        frame_limit = min(frame_limit, caption_panel_count_exact)
    elif (
        caption_panel_count_upper_bound is not None
        and caption_panel_count_upper_bound >= 2
    ):
        frame_limit = min(frame_limit, caption_panel_count_upper_bound)
    elif len(frame_candidates_preflight) >= 2:
        frame_limit = min(frame_limit, len(frame_candidates_preflight))
    frames = deduplicated[:frame_limit]
    frames.sort(key=lambda item: (
        item["pixel_bbox"][1], item["pixel_bbox"][0]
    ))

    frame_detection = {
        "status": "PLOT_FRAME_CANDIDATES_FOUND" if frames else "NEEDS_REVIEW",
        "reason": "REGION_LOCAL_AND_FULL_IMAGE_FRAME_SCAN",
        "image_size": [width, height],
        "candidate_count": len(frames),
        "candidates": frames,
        "full_image_plot_detection": full_plot_detection,
        "global_multi_frame_detection": global_frame_detection,
        "region_detections": frame_detections,
        "provisional": True,
    }

    panel_rows = []
    for index, candidate in enumerate(frames, 1):
        x0, y0, x1, y1 = [int(value) for value in candidate["pixel_bbox"]]
        frame_width, frame_height = x1 - x0, y1 - y0
        margin_x = max(18, round(frame_width * 0.16))
        margin_y = max(18, round(frame_height * 0.20))
        panel_x0, panel_y0 = max(0, x0 - margin_x), max(0, y0 - margin_y)
        panel_x1, panel_y1 = min(width, x1 + margin_x), min(height, y1 + margin_y)

        for other_index, other in enumerate(frames):
            if other_index == index - 1:
                continue
            ox0, oy0, ox1, oy1 = [int(value) for value in other["pixel_bbox"]]
            overlap_y = max(0, min(y1, oy1) - max(y0, oy0))
            overlap_x = max(0, min(x1, ox1) - max(x0, ox0))
            if overlap_y >= 0.30 * min(frame_height, oy1 - oy0):
                # Use the neighboring plot-frame edge as a hard crop boundary.
                # The intervening gutter remains available for this panel's
                # tick labels, but the sibling's true frame_bbox is never cropped.
                if ox1 <= x0:
                    panel_x0 = max(panel_x0, ox1)
                elif ox0 >= x1:
                    panel_x1 = min(panel_x1, ox0)
            if overlap_x >= 0.30 * min(frame_width, ox1 - ox0):
                if oy1 <= y0:
                    panel_y0 = max(panel_y0, oy1)
                elif oy0 >= y1:
                    panel_y1 = min(panel_y1, (y1 + oy0) // 2)

        if panel_x1 <= panel_x0 or panel_y1 <= panel_y0:
            continue
        panel_rows.append({
            "panel_id": f"auto-frame-{index:02d}",
            "label": None,
            "bbox": [panel_x0, panel_y0, panel_x1, panel_y1],
            "bbox_coordinate_space": "IMAGE_PIXELS",
            "plot_box": [
                x0 - panel_x0, y0 - panel_y0,
                x1 - panel_x0, y1 - panel_y0,
            ],
            "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
            "plot_frame_bbox_pixels": [x0, y0, x1, y1],
            "plot_frame_side_coverage": candidate.get("side_coverage"),
            "plot_frame_score": candidate.get("score"),
            "segmentation_provenance": "AUTO_PLOT_FRAME_CANDIDATE_SEGMENTATION",
            "segmentation_status": "PROVISIONAL_PLOT_FRAME_SPLIT",
            "segmentation_confidence": round(
                max(0.0, min(0.95, float(candidate.get("score", 0.0)))), 4
            ),
            "segmentation_confidence_status": "HEURISTIC_UNCALIBRATED",
        })

    # Frame-based panels also need their own axis and legend text. Associate OCR
    # rows to the nearest frame in the same vertical band, then extend only the
    # panel crop (never the detected plot-frame geometry) to include those rows.
    # A neighboring frame in the same band supplies a hard midpoint boundary,
    # preventing one panel from claiming the next panel's tick labels.
    if isinstance(ocr_rows, list) and ocr_rows and panel_rows:
        frame_geometry = []
        for panel in panel_rows:
            frame_box = panel.get("plot_frame_bbox_pixels")
            if not isinstance(frame_box, (list, tuple)) or len(frame_box) != 4:
                continue
            try:
                fx0, fy0, fx1, fy1 = [int(value) for value in frame_box]
            except (TypeError, ValueError, OverflowError):
                continue
            if fx1 <= fx0 or fy1 <= fy0:
                continue
            frame_geometry.append((panel, fx0, fy0, fx1, fy1))

        # A stronger closed frame can change whether a lower plot overlaps this
        # panel horizontally. Resolve weak frames before computing blockers or
        # assigning nearby OCR labels to panel crops.
        frame_geometry = _refine_weak_panel_frame_geometries(
            image_path, frame_geometry
        )

        for panel, fx0, fy0, fx1, fy1 in frame_geometry:
            panel_height = fy1 - fy0
            vertical_margin = max(8, round(panel_height * 0.20))
            bottom_boundary = _auto_frame_bottom_limit(
                (fx0, fy0, fx1, fy1), frame_geometry, height
            )
            bottom_vertical_margin = (
                _auto_frame_bottom_ocr_vertical_margin(
                    (fx0, fy0, fx1, fy1), bottom_boundary
                )
            )
            left_boundary = max(0, fx0 - round(width * 0.45))
            right_boundary = min(width, fx1 + round(width * 0.45))

            for other_panel, ox0, oy0, ox1, oy1 in frame_geometry:
                if other_panel is panel:
                    continue
                vertical_overlap = max(0, min(fy1, oy1) - max(fy0, oy0))
                minimum_height = max(1, min(panel_height, oy1 - oy0))
                if vertical_overlap / float(minimum_height) < 0.30:
                    continue
                if ox1 <= fx0:
                    left_boundary = max(left_boundary, ox1)
                elif ox0 >= fx1:
                    right_boundary = min(right_boundary, ox0)

            current_bbox = panel.get("bbox")
            if not isinstance(current_bbox, list) or len(current_bbox) != 4:
                continue
            expanded_left = int(current_bbox[0])
            expanded_right = int(current_bbox[2])
            bottom_ocr_rows: list[tuple[int, int]] = []
            assigned_tick_count = 0

            for row in ocr_rows:
                if not isinstance(row, dict) or not str(row.get("text") or "").strip():
                    continue
                polygon = row.get("polygon")
                if not isinstance(polygon, (list, tuple)) or len(polygon) < 4:
                    continue
                try:
                    points = [
                        (float(point[0]), float(point[1]))
                        for point in polygon
                        if isinstance(point, (list, tuple)) and len(point) >= 2
                    ]
                except (TypeError, ValueError, OverflowError, IndexError):
                    continue
                if len(points) < 4:
                    continue
                row_x0 = max(0, int(np.floor(min(point[0] for point in points))))
                row_y0 = max(0, int(np.floor(min(point[1] for point in points))))
                row_x1 = min(width, int(np.ceil(max(point[0] for point in points))))
                row_y1 = min(height, int(np.ceil(max(point[1] for point in points))))
                if row_x1 <= row_x0 or row_y1 <= row_y0:
                    continue
                center_x = (row_x0 + row_x1) / 2.0
                center_y = (row_y0 + row_y1) / 2.0
                if not (
                    fy0 - vertical_margin <= center_y
                    <= min(fy1 + bottom_vertical_margin, bottom_boundary)
                    and left_boundary <= center_x <= right_boundary
                ):
                    continue

                current_distance = (
                    fx0 - center_x if center_x < fx0
                    else center_x - fx1 if center_x > fx1
                    else 0.0
                )
                closer_neighbor = False
                for other_panel, ox0, oy0, ox1, oy1 in frame_geometry:
                    if other_panel is panel:
                        continue
                    other_overlap = max(0, min(fy1, oy1) - max(fy0, oy0))
                    other_min_height = max(1, min(panel_height, oy1 - oy0))
                    if other_overlap / float(other_min_height) < 0.30:
                        continue
                    other_distance = (
                        ox0 - center_x if center_x < ox0
                        else center_x - ox1 if center_x > ox1
                        else 0.0
                    )
                    if other_distance < current_distance:
                        closer_neighbor = True
                        break
                if closer_neighbor:
                    continue

                if center_x < fx0:
                    expanded_left = min(
                        expanded_left, max(left_boundary, row_x0 - 8)
                    )
                expanded_right = max(expanded_right, min(row_x1, right_boundary))
                if (
                    center_y > fy1
                    and _is_auto_frame_x_axis_ocr_row(
                        center_x, (fx0, fy0, fx1, fy1)
                    )
                ):
                    bottom_ocr_rows.append((row_y0, row_y1))
                normalized_text = (
                    str(row.get("text") or "").strip()
                    .replace("−", "-").replace("—", "-")
                    .replace(",", "").replace(" ", "")
                )
                try:
                    float(normalized_text)
                except (TypeError, ValueError, OverflowError):
                    continue
                assigned_tick_count += 1

            panel["bbox"][0] = max(
                left_boundary, min(int(panel["bbox"][0]), expanded_left)
            )
            panel["bbox"][2] = min(
                right_boundary,
                max(int(panel["bbox"][2]), expanded_right + 8),
            )
            panel["bbox"][3] = _expand_auto_frame_bottom_y1(
                panel["bbox"][3],
                (fx0, fy0, fx1, fy1),
                bottom_ocr_rows,
                frame_geometry,
                height,
            )
            # plot_box is panel-relative; moving the crop origin left must move
            # the local plot geometry by the same amount.
            if (
                panel.get("plot_frame_refinement")
                == "STRONG_COMPLETE_FRAME_BEFORE_OCR_CROP_ASSIGNMENT"
            ):
                panel["plot_box"] = (
                    _panel_relative_plot_box_with_raster_edge_padding(
                        (fx0, fy0, fx1, fy1), panel["bbox"]
                    )
                )
            else:
                panel["plot_box"] = [
                    fx0 - panel["bbox"][0], fy0 - panel["bbox"][1],
                    fx1 - panel["bbox"][0], fy1 - panel["bbox"][1],
                ]

            panel["ocr_tick_labels_included"] = assigned_tick_count

    if len(panel_rows) >= 2:
        return {
            "status": "PROVISIONAL_PANELS_DETECTED",
            "reason": "MULTIPLE_PLOT_FRAME_CANDIDATES",
            "image_size": [width, height],
            "ocr_layout_evidence": {
                "status": "APPLIED" if ocr_masked_pixels else "NOT_AVAILABLE",
                "masked_ink_pixel_count": ocr_masked_pixels,
                "ocr_row_count": len(ocr_rows),
                "panel_tick_label_assignment": {
                    panel.get("panel_id"): panel.get("ocr_tick_labels_included", 0)
                    for panel in panel_rows
                },
                "assigned_tick_label_count": sum(
                    int(panel.get("ocr_tick_labels_included", 0) or 0)
                    for panel in panel_rows
                ),
            },
            "panel_count": len(panel_rows),
            "panel_budget": panel_budget,
            **(
                {"failed_panel_plot_frame_split": whitespace_fallback_diagnostics}
                if native_multiframe_fallthrough and whitespace_fallback_diagnostics
                else {}
            ),
            "panel_budget_source": panel_budget_source,
            "caption_panel_labels": caption_evidence.get("panel_labels", []),
            "panel_count_prior": make_panel_count_prior(len(panel_rows)),
            "body_text_rejection_diagnostic": body_text_diagnostic,
            "plot_frame_detection": frame_detection,
            "whitespace_split_diagnostic": {
                "leaf_count": len(leaves),
                "usable_panel_count": len(panels),
                "leaf_diagnostics": leaf_diagnostics,
            },
            "panels": panel_rows,
            "provisional": True,
        }

    if native_multiframe_fallthrough:
        return {
            "status": "PROVISIONAL_PANELS_DETECTED",
            "reason": (
                "BROAD_WHITESPACE_GUTTERS_AFTER_OCR_MASK"
                if ocr_masked_pixels else "BROAD_WHITESPACE_GUTTERS"
            ),
            "image_size": [width, height],
            "ocr_layout_evidence": {
                "status": "APPLIED" if ocr_masked_pixels else "NOT_AVAILABLE",
                "masked_ink_pixel_count": ocr_masked_pixels,
                "ocr_row_count": len(ocr_rows),
            },
            "panel_count": len(whitespace_fallback_panels),
            "panel_budget": panel_budget,
            "failed_panel_plot_frame_split": whitespace_fallback_diagnostics,
            "panel_budget_source": panel_budget_source,
            "caption_panel_labels": caption_evidence.get("panel_labels", []),
            "panel_count_prior": make_panel_count_prior(
                len(whitespace_fallback_panels)
            ),
            "body_text_rejection_diagnostic": body_text_diagnostic,
            "plot_frame_detection": frame_detection,
            "native_multiframe_fallback": {
                "status": "NO_TWO_INDEPENDENT_PLOT_FRAMES",
                "candidate_frame_count": len(frames),
                "panel_row_count": len(panel_rows),
            },
            "panels": whitespace_fallback_panels,
            "provisional": True,
        }

    if (
        (caption_panel_count_exact is None or caption_panel_count_exact < 2)
        and (
            len(frames) == 1
            or (
                not frames
                and full_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX"
            )
        )
    ):
        candidate = frames[0] if frames else {
            "pixel_bbox": full_plot_detection.get("pixel_bbox"),
            "score": full_plot_detection.get("score", 0.0),
        }
        return {
            "status": "SINGLE_PLOT_FRAME_DETECTED",
            "reason": "ONE_SUPPORTED_PLOT_FRAME",
            "image_size": [width, height],
            "plot_frame_detection": frame_detection,
            "plot_frame_bbox_pixels": candidate.get("pixel_bbox"),
            "plot_frame_score": candidate.get("score"),
            "panel_budget": panel_budget,
            "panel_budget_source": panel_budget_source,
            "caption_panel_labels": caption_evidence.get("panel_labels", []),
            "panel_count_prior": make_panel_count_prior(1),
            "body_text_rejection_diagnostic": body_text_diagnostic,
            "panels": [],
            "provisional": True,
        }

    return {
        "status": "NO_CONFIDENT_PANEL_SPLIT",
        "reason": (
            "CAPTION_PANEL_COUNT_NOT_SUPPORTED_BY_GEOMETRY"
            if (
                caption_panel_count_exact is not None
                and caption_panel_count_exact >= 2
                and max(len(panel_rows), len(frames)) < caption_panel_count_exact
            )
            else "SPLIT_REGIONS_FAILED_MINIMUM_GEOMETRY"
            if leaves else "NO_WHITESPACE_GUTTER_OR_PLOT_FRAME_CANDIDATES"
        ),
        "image_size": [width, height],
        "whitespace_split_diagnostic": {
            "leaf_count": len(leaves),
            "usable_panel_count": len(panels),
            "leaf_diagnostics": leaf_diagnostics,
        },
        "panel_budget": panel_budget,
        "panel_budget_source": panel_budget_source,
        "caption_panel_labels": caption_evidence.get("panel_labels", []),
        "panel_count_prior": make_panel_count_prior(
            max(len(panel_rows), len(frames))
        ),
        "body_text_rejection_diagnostic": body_text_diagnostic,
        "plot_frame_detection": frame_detection,
        "panels": [],
    }
