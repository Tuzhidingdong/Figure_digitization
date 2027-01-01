from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any


def _numeric_calibration(value: Any) -> dict | None:
    if not isinstance(value, dict) or value.get("status") != "CALIBRATED_NUMERIC":
        return None
    for key in ("slope", "intercept"):
        raw = value.get(key)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(float(raw)):
            return None
    return value


def figure_plot_box_from_panel(panel: dict[str, Any]) -> tuple[float, float, float, float] | None:
    """Resolve panel-local plot geometry in the parent Figure coordinate space."""
    if not isinstance(panel, dict):
        return None
    frame = panel.get("plot_frame_bbox_pixels")
    if isinstance(frame, (list, tuple)) and len(frame) == 4:
        try:
            result = tuple(float(value) for value in frame)
            if all(math.isfinite(value) for value in result) and result[2] > result[0] and result[3] > result[1]:
                return result
        except (TypeError, ValueError, OverflowError):
            pass
    plot = panel.get("plot_box") or panel.get("plot_box_pixels")
    if not isinstance(plot, (list, tuple)) or len(plot) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(value) for value in plot)
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(value) for value in (x0, y0, x1, y1)) or x1 <= x0 or y1 <= y0:
        return None
    coordinate_space = str(panel.get("plot_box_coordinate_space") or "PANEL_IMAGE_PIXELS").upper()
    if coordinate_space in {"IMAGE_PIXELS", "SOURCE_IMAGE_PIXELS"}:
        return (x0, y0, x1, y1)
    bbox = panel.get("bbox") or panel.get("bounding_box")
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        bx0, by0 = float(bbox[0]), float(bbox[1])
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(bx0) or not math.isfinite(by0):
        return None
    return (x0 + bx0, y0 + by0, x1 + bx0, y1 + by0)


def panel_bottom_sort_key(item: tuple[int, dict]) -> tuple[float, int]:
    """Process lower sibling panels first, preserving their original panel index."""
    index, panel = item
    plot = figure_plot_box_from_panel(panel)
    if plot is not None:
        return (-float(plot[3]), index)
    bbox = panel.get("bbox") or panel.get("bounding_box")
    try:
        bottom = float(bbox[3]) if isinstance(bbox, (list, tuple)) and len(bbox) == 4 else float(index)
    except (TypeError, ValueError, OverflowError):
        bottom = float(index)
    return (-bottom, index)


def shared_column_x_axis_transform(
    target_plot_box: tuple[float, float, float, float],
    donor_plot_box: tuple[float, float, float, float],
    target_crop_x0: float,
    donor_crop_x0: float,
) -> float | None:
    """Return x-pixel offset only when the donor is below and strictly same-column."""
    try:
        tx0, ty0, tx1, ty1 = (float(value) for value in target_plot_box)
        dx0, dy0, dx1, dy1 = (float(value) for value in donor_plot_box)
        target_origin, donor_origin = float(target_crop_x0), float(donor_crop_x0)
    except (TypeError, ValueError, OverflowError):
        return None
    values = (tx0, ty0, tx1, ty1, dx0, dy0, dx1, dy1, target_origin, donor_origin)
    if not all(math.isfinite(value) for value in values) or tx1 <= tx0 or ty1 <= ty0 or dx1 <= dx0 or dy1 <= dy0:
        return None
    donor_width, donor_height = dx1 - dx0, dy1 - dy0
    if ty1 > dy0 + max(12.0, 0.08 * donor_height):
        return None
    if abs(tx0 - dx0) > 0.04 * donor_width or abs(tx1 - dx1) > 0.04 * donor_width:
        return None
    return target_origin - donor_origin


def _x_anchor_sets(record: Any) -> list[list[dict]]:
    metadata = record.metadata if isinstance(record.metadata, dict) else {}
    evidence = metadata.get("axis_text_evidence")
    if not isinstance(evidence, dict):
        return []
    return [
        source["x_anchors"]
        for source in (evidence.get("native"), evidence.get("ocr"), evidence.get("below_panel_fallback"))
        if isinstance(source, dict) and isinstance(source.get("x_anchors"), list) and source["x_anchors"]
    ]


def _target_x_ticks_conflict(record: Any, calibration: dict, delta_px: float) -> bool:
    try:
        slope = float(calibration["slope"])
        intercept = float(calibration["intercept"]) + slope * float(delta_px)
        anchors = [item for group in _x_anchor_sets(record) for item in group if isinstance(item, dict)]
        if not anchors:
            return False
        pairs = [(float(item["pixel"]), float(item["value"])) for item in anchors]
    except (KeyError, TypeError, ValueError, OverflowError):
        return True
    value_span = max(value for _, value in pairs) - min(value for _, value in pairs)
    tolerance = max(1e-6, value_span * 0.025)
    return any(abs(slope * pixel + intercept - value) > tolerance for pixel, value in pairs)


def apply_shared_column_x_axis_inheritance(
    records: list[Any],
    donor_panels: list[dict[str, Any]],
    target_geometry: dict[str, Any] | None,
) -> int:
    """Apply donor's exact affine mapping to original target pixels, never new points."""
    if not records or not isinstance(target_geometry, dict):
        return 0
    target_plot, target_origin = target_geometry.get("plot_box"), target_geometry.get("crop_origin")
    target_hash = target_geometry.get("source_image_sha256")
    if not isinstance(target_plot, (list, tuple)) or len(target_plot) != 4 or not isinstance(target_origin, (list, tuple)) or len(target_origin) != 2 or not target_hash:
        return 0
    ranked = []
    for donor in donor_panels:
        if not isinstance(donor, dict) or donor.get("source_image_sha256") != target_hash:
            continue
        calibration, donor_plot, donor_origin = donor.get("x_calibration"), donor.get("plot_box"), donor.get("crop_origin")
        if _numeric_calibration(calibration) is None or len(calibration.get("anchors", [])) < 2:
            continue
        if not isinstance(donor_plot, (list, tuple)) or len(donor_plot) != 4 or not isinstance(donor_origin, (list, tuple)) or len(donor_origin) != 2:
            continue
        delta = shared_column_x_axis_transform(target_plot, donor_plot, target_origin[0], donor_origin[0])
        if delta is None:
            continue
        ranked.append((abs(float(donor_plot[1]) - float(target_plot[3])), donor, delta))

    applied = 0
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        if _numeric_calibration(metadata.get("x_calibration")) is not None:
            continue
        eligible = []
        for distance, donor, delta in ranked:
            donor_label, target_label = str(donor.get("x_label") or "").strip(), str(record.x_label or "").strip()
            donor_unit, target_unit = str(donor.get("x_unit") or "").strip(), str(record.x_unit or "").strip()
            if target_label and (
                not donor_label
                or " ".join(target_label.casefold().split()) != " ".join(donor_label.casefold().split())
            ):
                continue
            if target_unit and (
                not donor_unit or target_unit.casefold() != donor_unit.casefold()
            ):
                continue
            if _target_x_ticks_conflict(record, donor["x_calibration"], delta):
                continue
            eligible.append((distance, donor, delta))
        if not eligible:
            continue
        _, donor, delta = min(eligible, key=lambda item: item[0])
        inherited = dict(donor["x_calibration"])
        slope = float(inherited["slope"])
        inherited["intercept"] = float(inherited["intercept"]) + slope * float(delta)
        inherited["anchors"] = [
            {**dict(anchor), "pixel": float(anchor["pixel"]) - float(delta)}
            for anchor in inherited.get("anchors", [])
            if isinstance(anchor, dict) and anchor.get("pixel") is not None
        ]
        inherited["calibration_source"] = "SHARED_COLUMN_X_AXIS_INHERITANCE"
        inherited["donor_panel_id"] = str(donor.get("panel_id") or "")
        metadata["x_calibration"] = inherited
        metadata["x_calibration_source"] = "SHARED_COLUMN_X_AXIS_INHERITANCE"
        metadata["x_calibration_donor_panel_id"] = inherited["donor_panel_id"]
        y_cal = _numeric_calibration(metadata.get("y_calibration"))
        for point in record.points or []:
            try:
                pixel_x = float(point.pixel_x)
            except (AttributeError, TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(pixel_x):
                continue
            point.x = slope * pixel_x + float(inherited["intercept"])
            if y_cal is not None and point.pixel_y is not None:
                try:
                    pixel_y = float(point.pixel_y)
                    if math.isfinite(pixel_y):
                        point.y = float(y_cal["slope"]) * pixel_y + float(y_cal["intercept"])
                except (TypeError, ValueError, OverflowError):
                    pass
        if not record.x_label and donor.get("x_label"):
            record.x_label = donor["x_label"]
        if not record.x_unit and donor.get("x_unit"):
            record.x_unit = donor["x_unit"]
        record.metadata = metadata
        applied += 1
    return applied


def figure_axis_recovery_geometry(
    panel: dict[str, Any],
    crop_mapping: dict | None,
    records: list[Any],
) -> dict[str, Any] | None:
    """Capture crop origin, source-image identity, and full-Figure plot bounds."""
    if not isinstance(crop_mapping, dict) or crop_mapping.get("coordinate_space") != "SOURCE_IMAGE_PIXELS":
        return None
    bbox = crop_mapping.get("crop_bbox_source_pixels")
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        cx0, cy0, cx1, cy1 = (float(value) for value in bbox)
    except (TypeError, ValueError, OverflowError):
        return None
    if cx1 <= cx0 or cy1 <= cy0:
        return None
    local_box = None
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        candidate = metadata.get("plot_box_pixels")
        if isinstance(candidate, (list, tuple)) and len(candidate) == 4:
            try:
                local_box = tuple(float(value) for value in candidate)
            except (TypeError, ValueError, OverflowError):
                local_box = None
            break
    if local_box is None:
        candidate = panel.get("plot_box") or panel.get("plot_box_pixels")
        if isinstance(candidate, (list, tuple)) and len(candidate) == 4:
            try:
                local_box = tuple(float(value) for value in candidate)
            except (TypeError, ValueError, OverflowError):
                local_box = None
    if local_box is None:
        return None
    coordinate_space = str(panel.get("plot_box_coordinate_space") or "PANEL_IMAGE_PIXELS").upper()
    global_box = local_box if coordinate_space in {"IMAGE_PIXELS", "SOURCE_IMAGE_PIXELS"} else (
        local_box[0] + cx0, local_box[1] + cy0, local_box[2] + cx0, local_box[3] + cy0
    )
    image_hash = crop_mapping.get("source_image_sha256")
    if not image_hash:
        return None
    return {
        "panel_id": panel.get("panel_id"),
        "crop_origin": (cx0, cy0),
        "crop_bbox": (cx0, cy0, cx1, cy1),
        "plot_box": global_box,
        "source_image_sha256": image_hash,
    }


def register_figure_axis_donor(
    donor_panels: list[dict[str, Any]],
    records: list[Any],
    geometry: dict[str, Any] | None,
) -> None:
    if not isinstance(geometry, dict):
        return
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        calibration = _numeric_calibration(metadata.get("x_calibration"))
        if calibration is not None and len(calibration.get("anchors", [])) >= 2:
            donor_panels.append({
                **geometry,
                "panel_id": record.panel_id,
                "x_calibration": dict(calibration),
                "x_label": record.x_label,
                "x_unit": record.x_unit,
            })
            return


def run_figure_outer_margin_tick_rescue(
    figure_image_path: Path,
    crop_bbox: tuple[float, float, float, float] | list[float],
    plot_box_pixels: tuple[float, float, float, float] | list[float],
    axes: list[str],
    sibling_plot_boxes: list[tuple[float, float, float, float]] | None = None,
    *,
    ocr_runner=None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """OCR only narrow Figure-exterior bands, clipped by sibling plot geometry."""
    from PIL import Image

    diagnostics = {
        "status": "NOT_APPLIED",
        "rescue_source": "FIGURE_OUTER_MARGIN_TICK_RESCUE",
        "bands": [],
        "record_count": 0,
    }
    try:
        cx0, cy0, cx1, cy1 = (int(round(float(value))) for value in crop_bbox)
        px0, py0, px1, py1 = (int(round(float(value))) for value in plot_box_pixels)
    except (TypeError, ValueError, OverflowError):
        diagnostics["reason"] = "INVALID_CROP_OR_PLOT_GEOMETRY"
        return [], diagnostics
    if cx1 <= cx0 or cy1 <= cy0 or px1 <= px0 or py1 <= py0:
        diagnostics["reason"] = "INVALID_CROP_OR_PLOT_GEOMETRY"
        return [], diagnostics
    try:
        source = Image.open(figure_image_path).convert("RGB")
    except (OSError, ValueError):
        diagnostics["reason"] = "FIGURE_IMAGE_UNAVAILABLE"
        return [], diagnostics
    try:
        width, height = source.size
        panel_width, panel_height = cx1 - cx0, cy1 - cy0
        gx0, gy0, gx1, gy1 = cx0 + px0, cy0 + py0, cx0 + px1, cy0 + py1
        siblings = [
            tuple(float(value) for value in box)
            for box in (sibling_plot_boxes or [])
            if isinstance(box, (list, tuple)) and len(box) == 4
        ]
        bands = []
        requested = {str(axis).lower() for axis in axes}
        if "y" in requested:
            pad = min(90, max(1, round(0.22 * panel_width)))
            y_pad = max(4, round(0.035 * panel_height))
            top, bottom = max(0, gy0 - y_pad), min(height, gy1 + y_pad)
            for side, bounds in (
                ("LEFT", [max(0, cx0 - pad), top, cx0, bottom]),
                ("RIGHT", [cx1, top, min(width, cx1 + pad), bottom]),
            ):
                for sx0, sy0, sx1, sy1 in siblings:
                    if min(bottom, sy1) <= max(top, sy0):
                        continue
                    if side == "LEFT" and sx1 <= cx0 and sx1 > bounds[0]:
                        bounds[0] = int(math.ceil(sx1))
                    if side == "RIGHT" and sx0 >= cx1 and sx0 < bounds[2]:
                        bounds[2] = int(math.floor(sx0))
                bands.append((f"Y_{side}", tuple(bounds)))
        if "x" in requested:
            x_pad = max(4, round(0.035 * (gx1 - gx0)))
            downward_pad = min(75, max(1, round(0.25 * panel_height)))
            bounds = [
                max(0, gx0 - x_pad), cy1,
                min(width, gx1 + x_pad), min(height, cy1 + downward_pad),
            ]
            for sx0, sy0, sx1, sy1 in siblings:
                if sy0 >= cy1 and min(bounds[2], sx1) > max(bounds[0], sx0):
                    bounds[3] = min(bounds[3], int(math.floor(sy0)))
            bands.append(("X_BOTTOM", tuple(bounds)))
        if ocr_runner is None:
            from .ocr import run_ocr
            ocr_runner = run_ocr
        rows = []
        with tempfile.TemporaryDirectory(prefix="sfd-figure-margin-") as temp_dir:
            for index, (name, bounds) in enumerate(bands):
                bx0, by0, bx1, by1 = bounds
                bx0, by0, bx1, by1 = max(0, bx0), max(0, by0), min(width, bx1), min(height, by1)
                if bx1 <= bx0 or by1 <= by0:
                    diagnostics["bands"].append({
                        "name": name,
                        "status": "BLOCKED_BY_SIBLING_OR_FIGURE_EDGE",
                    })
                    continue
                crop = source.crop((bx0, by0, bx1, by1))
                crop_path = Path(temp_dir) / f"strip_{index:02d}.png"
                crop.save(crop_path, format="PNG")
                crop.close()
                try:
                    detected = ocr_runner(crop_path) or []
                except Exception as exc:
                    diagnostics["bands"].append({
                        "name": name,
                        "status": "OCR_FAILED",
                        "error_type": type(exc).__name__,
                    })
                    continue
                accepted = 0
                for row in detected:
                    polygon = row.get("polygon") if isinstance(row, dict) else None
                    if not isinstance(polygon, list) or len(polygon) < 4:
                        continue
                    try:
                        localized = dict(row)
                        localized["polygon"] = [
                            [float(point[0]) + bx0 - cx0, float(point[1]) + by0 - cy0]
                            for point in polygon
                        ]
                    except (TypeError, ValueError, IndexError, OverflowError):
                        continue
                    rows.append(localized)
                    accepted += 1
                diagnostics["bands"].append({
                    "name": name,
                    "status": "OCR_COMPLETED",
                    "bounds_figure_pixels": [bx0, by0, bx1, by1],
                    "record_count": accepted,
                })
        diagnostics["record_count"] = len(rows)
        diagnostics["status"] = "TICKS_CANDIDATES_FOUND" if rows else "NO_TICK_CANDIDATES"
        return rows, diagnostics
    finally:
        source.close()


def has_vlm_axis_side_candidates(record: Any) -> bool:
    """Allow semantic side assignment when X is calibrated and a Y mapping is available."""
    metadata = record.metadata if isinstance(record.metadata, dict) else {}
    if _numeric_calibration(metadata.get("x_calibration")) is None:
        return False
    calibrations = metadata.get("y_axis_calibrations")
    if not isinstance(calibrations, dict) or not any(
        _numeric_calibration(value) is not None for value in calibrations.values()
    ):
        return False
    count = 0
    for point in record.points or []:
        try:
            pixel_x, pixel_y = float(point.pixel_x), float(point.pixel_y)
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(pixel_x) and math.isfinite(pixel_y):
            count += 1
    return count >= 2
