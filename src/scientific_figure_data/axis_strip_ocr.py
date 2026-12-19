from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any


DEFAULT_MAX_STRIPS = 16
DEFAULT_MAX_RECOGNITION_CALLS = 48


@lru_cache(maxsize=1)
def _cached_recognizer():
    """Create one lazy, process-local RapidOCR recognizer in recognition-only mode."""
    try:
        from rapidocr import RapidOCR
    except ImportError:
        return None
    threads = min(4, os.cpu_count() or 1)
    try:
        return RapidOCR(
            use_det=False,
            use_cls=False,
            use_rec=True,
            intra_op_num_threads=threads,
        )
    except TypeError:
        # Older RapidOCR releases expose the same switches but not the thread
        # argument. Keep compatibility and set the exposed option when present.
        try:
            runner = RapidOCR(use_det=False, use_cls=False, use_rec=True)
        except Exception:
            return None
        for target in (runner, getattr(runner, "session", None)):
            if target is not None and hasattr(target, "intra_op_num_threads"):
                try:
                    target.intra_op_num_threads = threads
                except Exception:
                    pass
        return runner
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


def _line_variants(rgb):
    """Return individual text rows and adjacent two-row combinations."""
    import numpy as np

    lines = _split_ink_lines(rgb)
    variants = [
        (line, "single_line", (index,))
        for index, line in enumerate(lines)
    ]
    for index in range(len(lines) - 1):
        first, second = lines[index], lines[index + 1]
        width = max(first.shape[1], second.shape[1])
        gap = 4
        joined = np.full(
            (first.shape[0] + gap + second.shape[0], width, 3),
            255,
            dtype=np.uint8,
        )
        first_x = (width - first.shape[1]) // 2
        second_x = (width - second.shape[1]) // 2
        joined[:first.shape[0], first_x:first_x + first.shape[1]] = first
        offset = first.shape[0] + gap
        joined[offset:offset + second.shape[0], second_x:second_x + second.shape[1]] = second
        variants.append((joined, "adjacent_lines", (index, index + 1)))
    return variants


def _prepare_recognition_image(rgb):
    import numpy as np

    values = np.asarray(rgb, dtype=np.uint8)
    ink = np.max(255 - values[:, :, :3].astype(np.int16), axis=2) > 40
    binary = np.where(ink[:, :, None], 0, 255).astype(np.uint8)
    height, width = binary.shape[:2]
    if height < 40:
        target_height = 44
        target_width = max(1, int(round(width * target_height / max(1, height))))
        try:
            import cv2
            binary = cv2.resize(
                binary, (target_width, target_height),
                interpolation=cv2.INTER_CUBIC,
            )
        except ImportError:
            from PIL import Image
            binary = np.asarray(
                Image.fromarray(binary).resize(
                    (target_width, target_height), Image.Resampling.BICUBIC,
                ),
                dtype=np.uint8,
            )
    pad = 5
    return np.pad(
        binary,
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
    """Yield panel-local RGB arrays and panel-relative plot boxes."""
    height, width = full_rgb.shape[:2]
    usable = []
    if isinstance(panels, (list, tuple)):
        for panel in panels:
            if not isinstance(panel, dict):
                continue
            bbox = _valid_box(panel.get("bbox"), width, height)
            if bbox is None:
                continue
            px0, py0, px1, py1 = bbox
            crop = full_rgb[py0:py1, px0:px1]
            plot_box = panel.get("plot_box")
            coordinate_space = str(
                panel.get("plot_box_coordinate_space") or "PANEL_IMAGE_PIXELS"
            ).upper()
            if coordinate_space in {"IMAGE_PIXELS", "SOURCE_IMAGE_PIXELS"}:
                try:
                    x0, y0, x1, y1 = (float(item) for item in plot_box)
                    plot_box = [x0 - px0, y0 - py0, x1 - px0, y1 - py0]
                except (TypeError, ValueError, OverflowError):
                    plot_box = None
            local_box = _valid_box(plot_box, crop.shape[1], crop.shape[0])
            if local_box is not None:
                usable.append((crop.copy(), local_box))
    return usable


def _strip_specs(rgb, plot_box):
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
    vertical_top = max(0, int(round(y0 - 0.15 * box_height)))
    vertical_bottom = min(height, int(round(y1 + 0.15 * box_height)))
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
    return [
        ("LEFT", "vertical", left, (90, 270)),
        ("RIGHT", "vertical", right, (90, 270)),
        ("LEFT", "top", top_left, (0,)),
        ("RIGHT", "top", top_right, (0,)),
    ]


def scan_figure_axis_strips(
    image: Any,
    panels: list[dict] | None = None,
    *,
    ocr_runner=None,
    max_strips: int = DEFAULT_MAX_STRIPS,
    max_recognition_calls: int = DEFAULT_MAX_RECOGNITION_CALLS,
) -> dict[str, Any]:
    """Read profile-neutral axis strips from a raster figure using Rec-only OCR.

    Panel plot boxes are panel-relative, matching detect_panel_regions output.
    If no usable plot box exists, a bounded whole-image edge fallback is used.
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
        strip_limit = max(1, min(int(max_strips), 32))
        call_limit = max(0, min(int(max_recognition_calls), 96))
    except (TypeError, ValueError, OverflowError):
        strip_limit, call_limit = DEFAULT_MAX_STRIPS, DEFAULT_MAX_RECOGNITION_CALLS
    sources = _panel_sources(full_rgb, panels)
    fallback_used = not sources
    if fallback_used:
        sources = [(full_rgb, None)]

    specs = []
    for source_index, (panel_rgb, plot_box) in enumerate(sources[:8]):
        for side, strip_kind, bounds, rotations in _strip_specs(panel_rgb, plot_box):
            if len(specs) >= strip_limit:
                break
            x0, y0, x1, y1 = bounds
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(panel_rgb.shape[1], x1), min(panel_rgb.shape[0], y1)
            if x1 <= x0 or y1 <= y0:
                continue
            specs.append((
                source_index, side, strip_kind,
                panel_rgb[y0:y1, x0:x1].copy(), rotations,
            ))
        if len(specs) >= strip_limit:
            break

    records = []
    sided = {"LEFT": [], "RIGHT": []}
    seen = {"LEFT": set(), "RIGHT": set()}
    calls = 0
    for source_index, side, strip_kind, strip_rgb, rotations in specs:
        for rotation in rotations:
            if calls >= call_limit:
                break
            oriented = np.rot90(strip_rgb, k={90: 1, 270: 3, 0: 0}[rotation])
            variants = _line_variants(oriented)
            for candidate_rgb, candidate_kind, line_indices in variants:
                if calls >= call_limit:
                    break
                if not _split_ink_lines(candidate_rgb):
                    continue
                recognition_image = _prepare_recognition_image(candidate_rgb)
                calls += 1
                for recognized in _run_recognizer(runner, recognition_image):
                    key = recognized.casefold()
                    if key not in seen[side]:
                        seen[side].add(key)
                        sided[side].append(recognized)
                    records.append({
                        "text": recognized,
                        "side": side,
                        "orientation_degrees": rotation,
                        "strip_kind": strip_kind,
                        "panel_index": source_index,
                        "candidate_kind": candidate_kind,
                        "line_indices": list(line_indices),
                    })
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
