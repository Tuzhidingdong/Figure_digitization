from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any


DEFAULT_MAX_STRIPS = 128
DEFAULT_MAX_RECOGNITION_CALLS = 320


@lru_cache(maxsize=1)
def _cached_recognizer():
    """Create one lazy, process-local RapidOCR recognizer in recognition-only mode."""
    try:
        from rapidocr import EngineType, RapidOCR
    except ImportError:
        return None
    threads = min(4, os.cpu_count() or 1)
    params = {
        "Global.use_det": False,
        "Global.use_cls": False,
        "Global.use_rec": True,
        "EngineConfig.onnxruntime.use_cuda": False,
        "EngineConfig.onnxruntime.use_dml": False,
        "EngineConfig.onnxruntime.intra_op_num_threads": threads,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        "Det.engine_type": EngineType.ONNXRUNTIME,
        "Cls.engine_type": EngineType.ONNXRUNTIME,
        "Rec.engine_type": EngineType.ONNXRUNTIME,
    }
    try:
        return RapidOCR(params=params)
    except Exception:
        return None


def _rgb_array(image: Any):
    import numpy as np
    from PIL import Image

    if isinstance(image, (str, Path)):
        with Image.open(image) as opened:
            return np.asarray(opened.convert("RGB"), dtype=np.uint8).copy()
    if isinstance(image, Image.Image):
        return np.asarray(image.convert("RGB"), dtype=np.uint8).copy()
    array = np.asarray(image)
    if array.ndim != 3 or array.shape[2] < 3:
        raise ValueError("Expected an RGB image")
    return np.asarray(array[:, :, :3], dtype=np.uint8).copy()


def _valid_box(value, width: int, height: int):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x0, y0, x1, y1 = (int(round(float(item))) for item in value)
    except (TypeError, ValueError, OverflowError):
        return None
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _split_ink_lines(rgb):
    """Extract non-empty text rows using color-safe maximum channel difference."""
    import numpy as np

    values = np.asarray(rgb, dtype=np.uint8)
    if values.ndim != 3 or values.shape[2] < 3:
        return []
    ink = np.max(255 - values[:, :, :3].astype(np.int16), axis=2) > 40
    if not bool(ink.any()):
        return []
    projection = np.count_nonzero(ink, axis=1)
    row_threshold = max(1, min(8, int(round(values.shape[1] * 0.0008))))
    active_rows = np.flatnonzero(projection >= row_threshold)
    if not len(active_rows):
        return []
    groups = []
    start = previous = int(active_rows[0])
    for row in active_rows[1:]:
        row = int(row)
        if row - previous > 3:
            groups.append((start, previous + 1))
            start = row
        previous = row
    groups.append((start, previous + 1))

    output = []
    for top, bottom in groups:
        region = ink[top:bottom]
        columns = np.flatnonzero(np.any(region, axis=0))
        if not len(columns):
            continue
        left = max(0, int(columns[0]) - 2)
        right = min(values.shape[1], int(columns[-1]) + 3)
        crop = values[max(0, top - 1):min(values.shape[0], bottom + 1), left:right]
        if crop.shape[0] < 3 or crop.shape[1] < 4:
            continue
        if int(ink[top:bottom, left:right].sum()) < 5:
            continue
        output.append(crop.copy())
    return output


def _prepare_recognition_image(rgb):
    import numpy as np

    # Preserve the original antialiased RGB strokes for Rec-only recognition.
    # Ink thresholding belongs exclusively to _split_ink_lines row localization.
    values = np.asarray(rgb, dtype=np.uint8)
    height, width = values.shape[:2]
    if height < 44:
        target_height = 44
        target_width = max(1, int(round(width * target_height / max(1, height))))
        try:
            import cv2
            values = cv2.resize(
                values, (target_width, target_height),
                interpolation=cv2.INTER_CUBIC,
            )
        except ImportError:
            from PIL import Image
            values = np.asarray(
                Image.fromarray(values).resize(
                    (target_width, target_height), Image.Resampling.BICUBIC,
                ),
                dtype=np.uint8,
            )
    pad = 5
    return np.pad(
        values,
        ((pad, pad), (pad, pad), (0, 0)),
        mode="constant",
        constant_values=255,
    )


def _collect_text(value):
    """Flatten common RapidOCR return shapes without interpreting scores as text."""
    output = []
    if value is None:
        return output
    if isinstance(value, str):
        text = value.strip()
        if text:
            output.append(text)
        return output
    if isinstance(value, dict):
        for key in ("text", "txt", "rec_text", "rec_texts", "texts"):
            if key in value:
                output.extend(_collect_text(value[key]))
        if not output:
            for item in value.values():
                output.extend(_collect_text(item))
        return output
    for attribute in ("txts", "texts", "rec_texts"):
        nested = getattr(value, attribute, None)
        if nested is not None:
            output.extend(_collect_text(nested))
            if output:
                return output
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, (str, dict, list, tuple)) or any(
                getattr(item, name, None) is not None
                for name in ("txts", "texts", "rec_texts")
            ):
                output.extend(_collect_text(item))
    return output


def _run_recognizer(runner, image):
    try:
        result = runner(image)
    except Exception:
        return []
    seen = set()
    output = []
    for text in _collect_text(result):
        key = " ".join(text.split()).casefold()
        if key and key not in seen:
            seen.add(key)
            output.append(" ".join(text.split()))
    return output


def _panel_sources(full_rgb, panels):
    """Return panel-local crops and their matching full-image plot coordinates."""
    height, width = full_rgb.shape[:2]
    usable = []
    if isinstance(panels, (list, tuple)):
        for panel in panels:
            if not isinstance(panel, dict):
                continue
            bbox = _valid_box(panel.get("bbox"), width, height)
            if bbox is None:
                continue
            bx0, by0, bx1, by1 = bbox
            plot_box = panel.get("plot_box")
            coordinate_space = str(
                panel.get("plot_box_coordinate_space") or "PANEL_IMAGE_PIXELS"
            ).upper()
            try:
                x0, y0, x1, y1 = (float(item) for item in plot_box)
                if coordinate_space not in {"IMAGE_PIXELS", "SOURCE_IMAGE_PIXELS"}:
                    x0, x1 = x0 + bx0, x1 + bx0
                    y0, y1 = y0 + by0, y1 + by0
                full_plot_box = _valid_box(
                    (x0, y0, x1, y1), width, height,
                )
            except (TypeError, ValueError, OverflowError):
                full_plot_box = None
            if full_plot_box is None:
                continue
            fx0, fy0, fx1, fy1 = full_plot_box
            panel_width, panel_height = bx1 - bx0, by1 - by0
            panel_plot_box = _valid_box(
                (fx0 - bx0, fy0 - by0, fx1 - bx0, fy1 - by0),
                panel_width,
                panel_height,
            )
            usable.append({
                "panel_rgb": full_rgb[by0:by1, bx0:bx1],
                "panel_origin": (bx0, by0),
                "panel_plot_box": panel_plot_box,
                "full_plot_box": full_plot_box,
            })
    return usable


def _strip_specs(rgb, plot_box, *, panel_local=False):
    height, width = rgb.shape[:2]
    if plot_box is None:
        # With no structure, restrict the fallback to image-edge zones.
        return [
            ("LEFT", "vertical", (0, 0, max(1, round(width * 0.36)), height), (90, 270)),
            ("RIGHT", "vertical", (min(width - 1, round(width * 0.64)), 0, width, height), (90, 270)),
            ("LEFT", "top", (0, 0, max(1, round(width * 0.50)), max(1, round(height * 0.32))), (0,)),
            ("RIGHT", "top", (min(width - 1, round(width * 0.50)), 0, width, max(1, round(height * 0.32))), (0,)),
        ]
    x0, y0, x1, y1 = plot_box
    box_width, box_height = x1 - x0, y1 - y0
    if panel_local:
        vertical_top, vertical_bottom = 0, height
    else:
        vertical_top = max(0, int(round(y0 - 0.35 * box_height)))
        vertical_bottom = min(height, int(round(y1 + 0.35 * box_height)))
    left = (
        max(0, int(round(x0 - 0.32 * box_width))),
        vertical_top,
        min(width, int(round(x0 + 0.10 * box_width))),
        vertical_bottom,
    )
    right = (
        max(0, int(round(x1 - 0.10 * box_width))),
        vertical_top,
        min(width, int(round(x1 + 0.32 * box_width))),
        vertical_bottom,
    )
    top = max(0, int(round(y0 - 0.15 * box_height)))
    bottom = min(height, int(round(y0 + 0.10 * box_height)))
    middle = (x0 + x1) // 2
    top_left = (
        max(0, int(round(x0 - 0.32 * box_width))),
        top,
        min(width, middle),
        bottom,
    )
    top_right = (
        max(0, middle),
        top,
        min(width, int(round(x1 + 0.32 * box_width))),
        bottom,
    )
    specs = [
        ("LEFT", "vertical", left, (90, 270)),
        ("RIGHT", "vertical", right, (90, 270)),
        ("LEFT", "top", top_left, (0,)),
        ("RIGHT", "top", top_right, (0,)),
    ]
    if panel_local:
        # Horizontal mid-side strips complement the vertical orientations
        # without leaving the panel crop or consuming neighboring panels.
        specs.extend([
            ("LEFT", "mid", (
                max(0, int(round(x0 - 0.32 * box_width))),
                max(0, int(round(y0))),
                min(width, int(round(x0 + 0.10 * box_width))),
                min(height, int(round(y1))),
            ), (0,)),
            ("RIGHT", "mid", (
                max(0, int(round(x1 - 0.10 * box_width))),
                max(0, int(round(y0))),
                min(width, int(round(x1 + 0.32 * box_width))),
                min(height, int(round(y1))),
            ), (0,)),
        ])
    return specs


def scan_figure_axis_strips(
    image: Any,
    panels: list[dict] | None = None,
    *,
    ocr_runner=None,
    max_strips: int = DEFAULT_MAX_STRIPS,
    max_recognition_calls: int = DEFAULT_MAX_RECOGNITION_CALLS,
) -> dict[str, Any]:
    """Read profile-neutral axis strips from a raster figure using Rec-only OCR.

    Panel plot boxes are normalized to full-image pixel coordinates before
    strip expansion. If no usable plot box exists, a bounded whole-image edge
    fallback is used.
    """
    try:
        import numpy as np
        full_rgb = _rgb_array(image)
    except (ImportError, OSError, TypeError, ValueError):
        return {
            "status": "UNAVAILABLE",
            "reason": "IMAGE_OR_NUMPY_UNAVAILABLE",
            "sided_y_texts": {"LEFT": [], "RIGHT": []},
            "records": [],
            "recognition_count": 0,
        }
    runner = ocr_runner if ocr_runner is not None else _cached_recognizer()
    if runner is None:
        return {
            "status": "UNAVAILABLE",
            "reason": "RAPIDOCR_NOT_INSTALLED",
            "sided_y_texts": {"LEFT": [], "RIGHT": []},
            "records": [],
            "recognition_count": 0,
        }
    try:
        strip_limit = max(1, min(int(max_strips), 192))
        call_limit = max(0, min(int(max_recognition_calls), 480))
    except (TypeError, ValueError, OverflowError):
        strip_limit, call_limit = DEFAULT_MAX_STRIPS, DEFAULT_MAX_RECOGNITION_CALLS
    panel_sources = _panel_sources(full_rgb, panels)[:24]
    fallback_used = not panel_sources
    tier1_vertical = []
    tier2_vertical = []
    top_specs = []
    mid_specs = []
    seen_strip_coordinates = set()

    def _append_strip_spec(
        target, source_index, source_rgb, bounds, rotations,
        side, strip_kind, origin, tier,
    ):
        x0, y0, x1, y1 = bounds
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1 = min(source_rgb.shape[1], int(x1))
        y1 = min(source_rgb.shape[0], int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        origin_x, origin_y = origin
        absolute_bounds = (
            x0 + origin_x, y0 + origin_y,
            x1 + origin_x, y1 + origin_y,
        )
        coordinate_key = (side, *absolute_bounds, tuple(rotations))
        if coordinate_key in seen_strip_coordinates:
            return
        seen_strip_coordinates.add(coordinate_key)
        target.append((
            source_index, side, strip_kind,
            source_rgb[y0:y1, x0:x1].copy(), rotations, tier,
        ))

    if fallback_used:
        # Preserve the bounded whole-image edge fallback when no panel plot box
        # can be normalized.
        for side, strip_kind, bounds, rotations in _strip_specs(full_rgb, None):
            target = tier2_vertical if strip_kind == "vertical" else top_specs
            tier = "TIER_2_FULL_IMAGE" if strip_kind == "vertical" else "TIER_3_TOP"
            _append_strip_spec(
                target, 0, full_rgb, bounds, rotations,
                side, strip_kind, (0, 0), tier,
            )
    else:
        for source_index, source in enumerate(panel_sources):
            panel_rgb = source["panel_rgb"]
            panel_plot_box = source["panel_plot_box"]
            panel_origin = source["panel_origin"]
            if panel_plot_box is not None:
                for side, strip_kind, bounds, rotations in _strip_specs(
                    panel_rgb, panel_plot_box, panel_local=True,
                ):
                    if strip_kind == "vertical":
                        _append_strip_spec(
                            tier1_vertical, source_index, panel_rgb, bounds,
                            rotations, side, strip_kind, panel_origin,
                            "TIER_1_PANEL_LOCAL",
                        )
                    elif strip_kind == "mid":
                        _append_strip_spec(
                            mid_specs, source_index, panel_rgb, bounds,
                            rotations, side, strip_kind, panel_origin,
                            "TIER_3_MID_PANEL_LOCAL",
                        )

            full_plot_box = source["full_plot_box"]
            for side, strip_kind, bounds, rotations in _strip_specs(
                full_rgb, full_plot_box,
            ):
                if strip_kind == "vertical":
                    _append_strip_spec(
                        tier2_vertical, source_index, full_rgb, bounds,
                        rotations, side, strip_kind, (0, 0),
                        "TIER_2_FULL_IMAGE",
                    )
                elif strip_kind == "top":
                    _append_strip_spec(
                        top_specs, source_index, full_rgb, bounds,
                        rotations, side, strip_kind, (0, 0),
                        "TIER_3_TOP",
                    )

    # Panel-local vertical strips get first claim, followed by expanded
    # full-image vertical strips, then the zero-degree top strips.
    specs = (tier1_vertical + tier2_vertical + top_specs + mid_specs)[:strip_limit]

    records = []
    sided = {"LEFT": [], "RIGHT": []}
    seen = {"LEFT": set(), "RIGHT": set()}
    calls = 0
    def _append_candidate(
        text, side, rotation, strip_kind, source_index, strip_tier,
        candidate_kind, line_indices,
    ):
        normalized = " ".join(str(text).split())
        if not normalized:
            return
        key = normalized.casefold()
        if key not in seen[side]:
            seen[side].add(key)
            sided[side].append(normalized)
        records.append({
            "text": normalized,
            "side": side,
            "orientation_degrees": rotation,
            "strip_kind": strip_kind,
            "strip_tier": strip_tier,
            "panel_index": source_index,
            "candidate_kind": candidate_kind,
            "line_indices": list(line_indices),
        })

    for source_index, side, strip_kind, strip_rgb, rotations, strip_tier in specs:
        for rotation in rotations:
            if calls >= call_limit:
                break
            oriented = np.rot90(strip_rgb, k={90: 1, 270: 3, 0: 0}[rotation])
            recognized_lines = []
            recognized_line_indices = []
            for line_index, line_rgb in enumerate(_split_ink_lines(oriented)):
                if calls >= call_limit:
                    break
                recognition_image = _prepare_recognition_image(line_rgb)
                calls += 1
                line_texts = _run_recognizer(runner, recognition_image)
                recognized_line = " ".join(line_texts).strip()
                if not recognized_line:
                    continue
                recognized_lines.append(recognized_line)
                recognized_line_indices.append(line_index)
                _append_candidate(
                    recognized_line,
                    side,
                    rotation,
                    strip_kind,
                    source_index,
                    strip_tier,
                    "single_line",
                    (line_index,),
                )

            # Rec-only recognizes each source row independently. Join neighboring
            # recognized strings in text space; never send a multi-row image to Rec.
            for line_index in range(len(recognized_lines) - 1):
                _append_candidate(
                    f"{recognized_lines[line_index]} {recognized_lines[line_index + 1]}",
                    side,
                    rotation,
                    strip_kind,
                    source_index,
                    strip_tier,
                    "adjacent_lines",
                    (
                        recognized_line_indices[line_index],
                        recognized_line_indices[line_index + 1],
                    ),
                )
        if calls >= call_limit:
            break

    return {
        "status": "SCANNED" if records else "NO_TEXT",
        "reason": "WHOLE_IMAGE_EDGE_FALLBACK" if fallback_used else "STRUCTURE_AWARE_STRIPS",
        "sided_y_texts": sided,
        "records": records,
        "recognition_count": calls,
        "strip_count": len(specs),
        "recognition_limit": call_limit,
    }
