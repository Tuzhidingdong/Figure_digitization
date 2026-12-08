from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .legend_mask import apply_legend_exclusion_boxes


def _rgb_to_lab(rgb):
    """Convert an (..., 3) uint8 RGB array to CIELAB (D65, 2 degree)."""
    import numpy as np

    values = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(
        values <= 0.04045,
        values / 12.92,
        ((values + 0.055) / 1.055) ** 2.4,
    )
    matrix = np.asarray(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float64,
    )
    xyz = linear @ matrix.T
    white = np.asarray([0.95047, 1.00000, 1.08883])
    ratio = xyz / white
    delta = 6.0 / 29.0
    transformed = np.where(
        ratio > delta**3,
        np.cbrt(ratio),
        ratio / (3.0 * delta**2) + 4.0 / 29.0,
    )
    x, y, z = transformed[..., 0], transformed[..., 1], transformed[..., 2]
    return np.stack(
        [116.0 * y - 16.0, 500.0 * (x - y), 200.0 * (y - z)], axis=-1
    )


def _box_sum(mask, window_size: int):
    import numpy as np

    radius = window_size // 2
    padded = np.pad(
        np.asarray(mask, dtype=np.int32),
        ((radius, radius), (radius, radius)),
        mode="constant",
    )
    integral = np.pad(
        padded.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)), mode="constant"
    )
    return (
        integral[window_size:, window_size:]
        - integral[:-window_size, window_size:]
        - integral[window_size:, :-window_size]
        + integral[:-window_size, :-window_size]
    )


def _connected_components(binary) -> list[list[tuple[int, int]]]:
    """Return 8-connected components as (row, column) coordinates."""
    import numpy as np

    foreground = np.asarray(binary, dtype=bool)
    visited = np.zeros(foreground.shape, dtype=bool)
    height, width = foreground.shape
    components: list[list[tuple[int, int]]] = []
    for start_y, start_x in np.argwhere(foreground):
        start_y, start_x = int(start_y), int(start_x)
        if visited[start_y, start_x]:
            continue
        visited[start_y, start_x] = True
        stack = [(start_y, start_x)]
        component: list[tuple[int, int]] = []
        while stack:
            y, x = stack.pop()
            component.append((y, x))
            for next_y in range(max(0, y - 1), min(height, y + 2)):
                for next_x in range(max(0, x - 1), min(width, x + 2)):
                    if foreground[next_y, next_x] and not visited[next_y, next_x]:
                        visited[next_y, next_x] = True
                        stack.append((next_y, next_x))
        components.append(component)
    return components


def _component_peaks(component, score, threshold: int, minimum_spacing: int):
    """Find separated density maxima without splitting one marker's flat top."""
    ordered = sorted(
        component,
        key=lambda point: (-int(score[point[0], point[1]]), point[0], point[1]),
    )
    peaks: list[tuple[int, int]] = []
    for y, x in ordered:
        if int(score[y, x]) < threshold:
            break
        if all(
            (y - py) ** 2 + (x - px) ** 2 >= minimum_spacing**2
            for py, px in peaks
        ):
            peaks.append((y, x))
    return peaks


def _hole_count(mask) -> int:
    """Count enclosed background components in a small binary marker patch."""
    import numpy as np

    background = ~np.asarray(mask, dtype=bool)
    height, width = background.shape
    visited = np.zeros(background.shape, dtype=bool)
    holes = 0
    for y in range(height):
        for x in range(width):
            if not background[y, x] or visited[y, x]:
                continue
            stack = [(y, x)]
            visited[y, x] = True
            touches_edge = False
            while stack:
                cy, cx = stack.pop()
                if cy in (0, height - 1) or cx in (0, width - 1):
                    touches_edge = True
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if (
                        0 <= ny < height
                        and 0 <= nx < width
                        and background[ny, nx]
                        and not visited[ny, nx]
                    ):
                        visited[ny, nx] = True
                        stack.append((ny, nx))
            if not touches_edge:
                holes += 1
    return holes


def _marker_features(mask, rgb, center_x: float, center_y: float, radius: int):
    import numpy as np

    height, width = mask.shape
    left = max(0, math.floor(center_x) - radius)
    right = min(width, math.floor(center_x) + radius + 1)
    top = max(0, math.floor(center_y) - radius)
    bottom = min(height, math.floor(center_y) + radius + 1)
    local_mask = mask[top:bottom, left:right].copy()
    yy, xx = np.ogrid[top:bottom, left:right]
    disk = (xx - center_x) ** 2 + (yy - center_y) ** 2 <= radius**2
    local_mask &= disk
    locations = np.argwhere(local_mask)
    area = len(locations)
    if area:
        source_pixels = rgb[top:bottom, left:right][local_mask]
        source_rgb = [round(value) for value in np.median(source_pixels, axis=0)]
        local_lab = _rgb_to_lab(source_pixels)
        median_lab = np.median(local_lab, axis=0)
        source_lab = [round(float(value), 3) for value in median_lab]
        color_deviation = np.linalg.norm(local_lab - median_lab, axis=1)
        color_spread = float(np.percentile(color_deviation, 90))
        local_y, local_x = locations[:, 0], locations[:, 1]
        box_width = int(local_x.max() - local_x.min() + 1)
        box_height = int(local_y.max() - local_y.min() + 1)
    else:
        source_rgb = [0, 0, 0]
        source_lab = [0.0, 0.0, 0.0]
        color_spread = 0.0
        box_width = box_height = 0
    padded = np.pad(local_mask.astype(np.uint8), 1)
    horizontal_pairs = np.sum(padded[1:-1, 1:-1] * padded[1:-1, 2:])
    vertical_pairs = np.sum(padded[1:-1, 1:-1] * padded[2:, 1:-1])
    perimeter = int(4 * local_mask.sum() - 2 * (horizontal_pairs + vertical_pairs))
    compactness = 4.0 * math.pi * area / max(1, perimeter**2)
    disk_area = max(1, int(disk.sum()))
    fill_ratio = area / disk_area
    holes = _hole_count(local_mask) if area else 0
    return {
        "area_pixels": area,
        "bbox_width": box_width,
        "bbox_height": box_height,
        "fill_ratio": round(float(fill_ratio), 4),
        "compactness": round(float(compactness), 4),
        "lab_color_spread_p90": round(color_spread, 3),
        "hole_count": holes,
        "shape": "HOLLOW" if holes else "SOLID_OR_FILLED",
    }, source_rgb, source_lab


def _cluster_by_lab(candidates: list[dict[str, Any]], max_distance: float):
    """Cluster by CIELAB distance plus conservative morphology compatibility."""
    clusters: list[dict[str, Any]] = []
    for candidate in sorted(
        candidates,
        key=lambda item: (*item["source_lab"], item["pixel_x"], item["pixel_y"]),
    ):
        lab = candidate["source_lab"]
        morphology = candidate["morphology"]
        compatible = []
        for cluster in clusters:
            color_distance = math.sqrt(
                sum((lab[index] - cluster["center"][index]) ** 2 for index in range(3))
            )
            reference = cluster["morphology_center"]
            area_ratio = max(morphology["area_pixels"], reference["area_pixels"]) / max(
                1, min(morphology["area_pixels"], reference["area_pixels"])
            )
            fill_difference = abs(morphology["fill_ratio"] - reference["fill_ratio"])
            compactness_difference = abs(
                morphology["compactness"] - reference["compactness"]
            )
            same_hollow_class = morphology["shape"] == reference["shape"]
            if (
                color_distance <= max_distance
                and area_ratio <= 3.0
                and fill_difference <= 0.30
                and compactness_difference <= 0.45
                and same_hollow_class
            ):
                compatible.append((color_distance, cluster))
        nearest = min(compatible, key=lambda item: item[0])[1] if compatible else None
        if nearest is None:
            clusters.append({
                "center": list(lab),
                "members": [candidate],
                "morphology_center": {
                    "area_pixels": morphology["area_pixels"],
                    "fill_ratio": morphology["fill_ratio"],
                    "compactness": morphology["compactness"],
                    "shape": morphology["shape"],
                },
            })
            continue

        nearest["members"].append(candidate)
        count = len(nearest["members"])
        nearest["center"] = [
            (nearest["center"][index] * (count - 1) + lab[index]) / count
            for index in range(3)
        ]
        for key in ("area_pixels", "fill_ratio", "compactness"):
            nearest["morphology_center"][key] = (
                nearest["morphology_center"][key] * (count - 1) + morphology[key]
            ) / count
    clusters.sort(key=lambda item: tuple(item["center"]))
    return clusters


def extract_marker_series(
    image_path: str | Path,
    plot_box: tuple[int, int, int, int],
    *,
    legend_exclusion_boxes: list[list[int]] | None = None,
    density_window: int = 9,
    min_density: int | None = None,
    lab_color_distance: float = 18.0,
    max_marker_size: int = 24,
    audit_path: str | Path | None = None,
) -> dict[str, Any]:
    """Extract direct raster marker centroids and group them into color series.

    Coordinates in plot_box and returned centroids are absolute image pixels;
    boxes are half-open. Thin connecting strokes are suppressed by local ink
    density rather than traced as points. Ambiguous joined regions are reported
    and never split by interpolation.
    """
    import numpy as np
    from PIL import Image, ImageDraw

    if density_window < 5 or density_window % 2 == 0:
        raise ValueError("density_window must be an odd integer >= 5")
    if max_marker_size < density_window:
        raise ValueError("max_marker_size must be >= density_window")
    try:
        x0, y0, x1, y1 = (int(value) for value in plot_box)
    except (TypeError, ValueError) as exc:
        raise ValueError("plot_box must contain four integer coordinates") from exc
    if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
        raise ValueError("plot_box must be a positive in-image half-open box")

    with Image.open(image_path) as image:
        source_image = image.convert("RGB")
        if x1 > source_image.width or y1 > source_image.height:
            raise ValueError("plot_box extends beyond the source image")
        image_rgb = np.asarray(source_image, dtype=np.uint8)
        crop_rgb = image_rgb[y0:y1, x0:x1].copy()

    plot_height, plot_width = crop_rgb.shape[:2]
    border = np.concatenate(
        [
            crop_rgb[0, :, :], crop_rgb[-1, :, :],
            crop_rgb[:, 0, :], crop_rgb[:, -1, :],
        ],
        axis=0,
    )
    border_median = np.median(border, axis=0)
    border_spread = float(
        np.percentile(
            np.linalg.norm(border.astype(np.float64) - border_median, axis=1),
            75,
        )
    )
    pixels = crop_rgb.reshape(-1, 3)
    quantized = pixels.astype(np.int32) >> 3
    bin_indices = (
        (quantized[:, 0] << 10)
        | (quantized[:, 1] << 5)
        | quantized[:, 2]
    )
    histogram = np.bincount(bin_indices, minlength=32 ** 3)
    dominant_bin = int(np.argmax(histogram))
    dominant_pixels = pixels[bin_indices == dominant_bin]
    dominant_rgb = np.median(dominant_pixels, axis=0)
    dominant_fraction = len(dominant_pixels) / max(1, len(pixels))
    dominant_border_distance = float(
        np.linalg.norm(dominant_rgb.astype(np.float64) - border_median)
    )
    # A crop may start exactly on all four axis spines. In that case the
    # border can be uniformly colored but still be a minority of the plot.
    # Prefer the crop's dominant color only when it clearly occupies most
    # pixels and differs materially from the sampled border color.
    use_dominant_background = (
        border_spread > 24.0
        or (dominant_fraction >= 0.50 and dominant_border_distance > 24.0)
    )
    if use_dominant_background:
        background_source = "DOMINANT_PLOT_COLOR"
        background_rgb = dominant_rgb
    else:
        background_source = "BORDER_MEDIAN"
        background_rgb = border_median
    crop_lab = _rgb_to_lab(crop_rgb)
    background_lab = _rgb_to_lab(background_rgb.reshape(1, 1, 3))[0, 0]
    delta_e = np.linalg.norm(crop_lab - background_lab, axis=2)
    foreground = delta_e >= 6.0
    removed_pixels = []
    if legend_exclusion_boxes:
        removed_pixels = apply_legend_exclusion_boxes(
            foreground, (x0, y0, x1, y1), legend_exclusion_boxes
        )

    threshold = min_density if min_density is not None else max(
        16, round(density_window * density_window * 0.22)
    )
    score = _box_sum(foreground, density_window)
    dense_mask = score >= threshold
    components = _connected_components(dense_mask)
    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    marker_radius = max(4, density_window // 2 + 1)

    for component in components:
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        left, right = min(xs), max(xs) + 1
        top, bottom = min(ys), max(ys) + 1
        component_width, component_height = right - left, bottom - top
        peaks = _component_peaks(
            component, score, threshold, minimum_spacing=max(10, density_window + 2)
        )
        weights = [max(1, int(score[y, x]) - threshold + 1) for y, x in component]
        weight_sum = float(sum(weights))
        center_x = sum(x * weight for (_, x), weight in zip(component, weights)) / weight_sum
        center_y = sum(y * weight for (y, _), weight in zip(component, weights)) / weight_sum
        patch_top = max(0, int(center_y) - marker_radius)
        patch_bottom = min(plot_height, int(center_y) + marker_radius + 1)
        patch_left = max(0, int(center_x) - marker_radius)
        patch_right = min(plot_width, int(center_x) + marker_radius + 1)
        patch_mask = foreground[patch_top:patch_bottom, patch_left:patch_right]
        region_box = [x0 + left, y0 + top, x0 + right, y0 + bottom]
        local_area = int(patch_mask.sum())
        if (
            len(peaks) > 1
            or max(component_width, component_height) > max_marker_size
            or local_area > max(150, int(density_window * density_window * 1.9))
        ):
            overlaps.append({
                "status": "DENSE_OVERLAP_UNCERTAIN",
                "bbox": region_box,
                "component_pixels": len(component),
                "component_width": component_width,
                "component_height": component_height,
                "peak_count": len(peaks),
                "reason": "MULTIPLE_DENSITY_PEAKS_OR_OVERSIZED_MARKER_COMPONENT",
            })
            continue

        features, source_rgb, source_lab = _marker_features(
            foreground, crop_rgb, center_x, center_y, marker_radius
        )
        if features["lab_color_spread_p90"] > 30.0:
            overlaps.append({
                "status": "DENSE_OVERLAP_UNCERTAIN",
                "bbox": region_box,
                "component_pixels": len(component),
                "peak_count": len(peaks),
                "reason": "MULTIPLE_SOURCE_COLORS_IN_ONE_MARKER_REGION",
            })
            continue
        aspect_ratio = max(component_width, component_height) / max(
            1, min(component_width, component_height)
        )
        reject_reason = None
        if features["area_pixels"] < 7:
            reject_reason = "INSUFFICIENT_LOCAL_INK"
        elif aspect_ratio > 2.0:
            reject_reason = "ELONGATED_NON_MARKER_COMPONENT"
        elif features["compactness"] < 0.025:
            reject_reason = "LOW_COMPACTNESS_NOISE_OR_STROKE"
        elif max(component_width, component_height) < 3:
            reject_reason = "COMPONENT_TOO_SMALL"
        if reject_reason:
            rejected.append({"bbox": region_box, "reason": reject_reason, **features})
            continue

        candidates.append({
            "pixel_x": round(x0 + center_x, 3),
            "pixel_y": round(y0 + center_y, 3),
            "source_rgb": source_rgb,
            "source_lab": source_lab,
            "morphology": features,
            "provenance": "DIRECT_MARKER_CENTROID",
            "_local_bbox": region_box,
        })

    clusters = _cluster_by_lab(candidates, float(lab_color_distance))
    series = []
    points = []
    for index, cluster in enumerate(clusters, start=1):
        series_id = f"series_{index:02d}"
        members = sorted(
            cluster["members"], key=lambda item: (item["pixel_x"], item["pixel_y"])
        )
        for point in members:
            point["series_id"] = series_id
            point.pop("_local_bbox", None)
            points.append(point)
        series.append({
            "series_id": series_id,
            "source_lab_center": [round(float(value), 3) for value in cluster["center"]],
            "point_count": len(members),
            "points": members,
        })

    audit_result = None
    if audit_path is not None:
        audit = source_image.copy()
        draw = ImageDraw.Draw(audit)
        for point in points:
            cx, cy = point["pixel_x"], point["pixel_y"]
            draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), outline=(255, 0, 180), width=1)
            draw.line((cx - 3, cy, cx + 3, cy), fill=(255, 0, 180), width=1)
            draw.line((cx, cy - 3, cx, cy + 3), fill=(255, 0, 180), width=1)
        for region in overlaps:
            bx0, by0, bx1, by1 = region["bbox"]
            draw.rectangle((bx0, by0, bx1 - 1, by1 - 1), outline=(255, 120, 0), width=2)
        audit_path = Path(audit_path)
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        audit.save(audit_path)
        audit_result = str(audit_path)

    return {
        "status": "DENSE_OVERLAP_UNCERTAIN" if overlaps else "MARKERS_EXTRACTED",
        "plot_box": [x0, y0, x1, y1],
        "series": series,
        "points": points,
        "rejected_regions": rejected,
        "overlap_regions": overlaps,
        "diagnostics": {
            "foreground_pixels": int(foreground.sum()),
            "background_rgb": [round(float(value), 2) for value in background_rgb],
            "background_source": background_source,
            "border_color_spread_p75": round(border_spread, 3),
            "dominant_background_fraction": round(dominant_fraction, 4),
            "dominant_border_distance_rgb": round(dominant_border_distance, 3),
            "legend_pixels_removed": int(sum(removed_pixels)),
            "density_window": density_window,
            "density_threshold": threshold,
            "candidate_count": len(candidates),
            "rejected_region_count": len(rejected),
            "overlap_region_count": len(overlaps),
        },
        "source_pixel_integrity": {
            "generated_pixels": 0,
            "interpolated_pixels": 0,
            "point_provenance": "DIRECT_MARKER_CENTROID",
        },
        "audit_image_path": audit_result,
    }
