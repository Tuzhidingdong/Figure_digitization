from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class VectorPathCandidate:
    object_index: int
    subpath_index: int
    points_pdf: tuple[tuple[float, float], ...]
    bbox_pdf: tuple[float, float, float, float]
    stroke_rgba: tuple[int, int, int, int] | None
    stroke_width_pdf: float | None
    dash_pattern_pdf: tuple[float, ...] | None
    dash_phase_pdf: float | None
    point_provenance: str
    segment_count: int
    closed: bool
    score: float

    @property
    def style_group_key(self) -> tuple:
        width = None if self.stroke_width_pdf is None else round(self.stroke_width_pdf, 3)
        phase = None if self.dash_phase_pdf is None else round(self.dash_phase_pdf, 3)
        return (self.stroke_rgba, self.dash_pattern_pdf, phase, width)


def _bounds(points: Iterable[tuple[float, float]]) -> tuple[float, float, float, float]:
    values = list(points)
    return (
        min(point[0] for point in values), min(point[1] for point in values),
        max(point[0] for point in values), max(point[1] for point in values),
    )


def _distance_to_chord(point, start, end) -> float:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 1e-12:
        return math.dist(point, start)
    return abs(dy * point[0] - dx * point[1] + end[0] * start[1]
               - end[1] * start[0]) / length


def _midpoint(first, second):
    return ((first[0] + second[0]) / 2.0, (first[1] + second[1]) / 2.0)


def _sample_cubic_bezier(start, control1, control2, end, tolerance, max_depth=14):
    """Flatten a cubic curve using recursive de Casteljau subdivision."""
    output = []

    def subdivide(p0, p1, p2, p3, depth):
        flatness = max(
            _distance_to_chord(p1, p0, p3),
            _distance_to_chord(p2, p0, p3),
        )
        if flatness <= tolerance or depth >= max_depth:
            output.append(p3)
            return
        p01, p12, p23 = _midpoint(p0, p1), _midpoint(p1, p2), _midpoint(p2, p3)
        p012, p123 = _midpoint(p01, p12), _midpoint(p12, p23)
        middle = _midpoint(p012, p123)
        subdivide(p0, p01, p012, middle, depth + 1)
        subdivide(middle, p123, p23, p3, depth + 1)

    subdivide(start, control1, control2, end, 0)
    return output


def _sample_quadratic_bezier(start, control, end, tolerance):
    control1 = (
        start[0] + (2.0 / 3.0) * (control[0] - start[0]),
        start[1] + (2.0 / 3.0) * (control[1] - start[1]),
    )
    control2 = (
        end[0] + (2.0 / 3.0) * (control[0] - end[0]),
        end[1] + (2.0 / 3.0) * (control[1] - end[1]),
    )
    return _sample_cubic_bezier(start, control1, control2, end, tolerance)


def _parsed_subpaths(path_object, flatness_tolerance_pdf):
    """Split MOVE_TO-delimited paths and sample supported Bezier segments."""
    output = []
    current = []
    has_sampled_curve = False
    pending_bezier = []

    def flush(closed=False):
        nonlocal current, has_sampled_curve
        if len(current) >= 2:
            output.append((
                current,
                "VECTOR_BEZIER_SAMPLED" if has_sampled_curve else "VECTOR_POLYLINE_VERTEX",
                bool(closed),
            ))
        current = []
        has_sampled_curve = False

    for segment in path_object.get("segments") or []:
        kind = segment.get("type_name")
        point = segment.get("point_pdf")
        if kind == "MOVE_TO":
            if pending_bezier or point is None:
                return None
            flush()
            current = [(float(point[0]), float(point[1]))]
        elif kind == "LINE_TO":
            if pending_bezier or point is None or not current:
                return None
            current.append((float(point[0]), float(point[1])))
        elif kind == "BEZIER_TO":
            if point is None or not current:
                return None
            endpoint = (float(point[0]), float(point[1]))
            controls = segment.get("control_points_pdf")
            if isinstance(controls, (list, tuple)) and len(controls) == 2:
                if pending_bezier:
                    return None
                control1 = tuple(float(value) for value in controls[0])
                control2 = tuple(float(value) for value in controls[1])
                if len(control1) != 2 or len(control2) != 2:
                    return None
                sampled = _sample_cubic_bezier(
                    current[-1], control1, control2, endpoint, flatness_tolerance_pdf
                )
            else:
                # PDFium represents a cubic curve as three consecutive points:
                # first control, second control, then endpoint.
                pending_bezier.append(endpoint)
                if len(pending_bezier) < 3:
                    if segment.get("closes_subpath"):
                        return None
                    continue
                sampled = _sample_cubic_bezier(
                    current[-1], pending_bezier[0], pending_bezier[1],
                    pending_bezier[2], flatness_tolerance_pdf,
                )
                pending_bezier.clear()
            current.extend(sampled)
            has_sampled_curve = True
        elif kind == "QUADRATIC_TO":
            if pending_bezier or point is None or not current:
                return None
            endpoint = (float(point[0]), float(point[1]))
            control = segment.get("control_point_pdf")
            if not isinstance(control, (list, tuple)) or len(control) != 2:
                return None
            current.extend(_sample_quadratic_bezier(
                current[-1], tuple(float(value) for value in control),
                endpoint, flatness_tolerance_pdf,
            ))
            has_sampled_curve = True
        else:
            return None
        if segment.get("closes_subpath"):
            if pending_bezier:
                return None
            flush(closed=True)
    if pending_bezier:
        return None
    flush()
    return output


def _inside_fraction(bbox, plot_bbox) -> float:
    x0, y0, x1, y1 = bbox
    px0, py0, px1, py1 = plot_bbox
    width = max(0.0, min(x1, px1) - max(x0, px0))
    height = max(0.0, min(y1, py1) - max(y0, py0))
    intersection = width * height
    area = max(1e-9, (x1 - x0) * (y1 - y0))
    return min(1.0, intersection / area)


def _style_group(path_style):
    color = path_style.get("stroke_rgba")
    color_key = tuple(int(value) for value in color) if color and len(color) == 4 else None
    dash = path_style.get("dash_pattern_pdf")
    dash_key = None if dash is None else tuple(round(float(value), 4) for value in dash)
    raw_phase = path_style.get("dash_phase_pdf")
    phase = None if raw_phase is None else round(float(raw_phase), 4)
    width = path_style.get("stroke_width_pdf")
    width_key = None if width is None else round(float(width), 3)
    return color_key, dash_key, phase, width_key


def group_vector_path_candidates(candidates: Iterable[VectorPathCandidate]) -> list[dict]:
    """Group independent subpaths by stroke color, dash template and line width."""
    grouped = defaultdict(list)
    for candidate in candidates:
        grouped[candidate.style_group_key].append(candidate)
    return [
        {
            "stroke_rgba": key[0],
            "dash_pattern_pdf": list(key[1]) if key[1] is not None else None,
            "dash_phase_pdf": key[2],
            "stroke_width_pdf": key[3],
            "candidate_count": len(items),
            "candidates": items,
            "object_subpaths": [
                {"object_index": item.object_index, "subpath_index": item.subpath_index}
                for item in items
            ],
        }
        for key, items in sorted(grouped.items(), key=lambda item: repr(item[0]))
    ]


def vector_path_candidates(
    native_page: dict,
    plot_bbox_pdf: tuple[float, float, float, float],
    *,
    min_segments: int = 7,
    min_plot_width_fraction: float = 0.12,
    min_inside_fraction: float = 0.85,
    flatness_tolerance_pdf: float = 0.5,
) -> list[VectorPathCandidate]:
    """Return conservative, stroke-only subpaths that plausibly represent plotted traces.

    Cubic and quadratic curves are sampled with a bounded chord error. Closed
    paths, filled regions, short marks, plot-frame edges, and grid-like lines
    are rejected rather than interpreted as series.
    """
    if flatness_tolerance_pdf <= 0:
        raise ValueError("flatness_tolerance_pdf must be positive")
    px0, py0, px1, py1 = [float(v) for v in plot_bbox_pdf]
    if px1 <= px0 or py1 <= py0:
        raise ValueError("plot_bbox_pdf must have positive width and height")
    plot_width, plot_height = px1 - px0, py1 - py0
    candidates = []
    for obj in native_page.get("objects", []):
        if obj.get("object_type") != "PATH" or obj.get("segments_truncated"):
            continue
        style = obj.get("path_style") or {}
        if style.get("stroke_enabled") is not True:
            continue
        if style.get("fill_mode") not in (0, None):
            continue
        fill_color = style.get("fill_rgba")
        if (style.get("fill_mode") is None and fill_color is not None
                and len(fill_color) == 4 and int(fill_color[3]) > 0):
            continue
        color = style.get("stroke_rgba")
        if color and len(color) == 4 and int(color[3]) == 0:
            continue
        subpaths = _parsed_subpaths(obj, flatness_tolerance_pdf)
        if not subpaths:
            continue
        for subpath_index, (points, point_provenance, closed) in enumerate(subpaths):
            if closed:
                continue
            clean = []
            for point in points:
                if not clean or math.dist(clean[-1], point) > 1e-7:
                    clean.append(point)
            if len(clean) < min_segments:
                continue
            bbox = _bounds(clean)
            width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
            if width <= plot_width * min_plot_width_fraction:
                continue
            if _inside_fraction(bbox, (px0, py0, px1, py1)) < min_inside_fraction:
                continue
            if width >= plot_width * 0.25 and height <= plot_height * 0.012:
                continue
            if height >= plot_height * 0.25 and width <= plot_width * 0.012:
                continue
            edge_margin_x, edge_margin_y = plot_width * 0.008, plot_height * 0.008
            touches_horizontal_frame = (
                abs(bbox[1] - py0) <= edge_margin_y
                or abs(bbox[3] - py1) <= edge_margin_y
            )
            touches_vertical_frame = (
                abs(bbox[0] - px0) <= edge_margin_x
                or abs(bbox[2] - px1) <= edge_margin_x
            )
            if touches_horizontal_frame and width >= plot_width * 0.75 and height <= plot_height * 0.04:
                continue
            if touches_vertical_frame and height >= plot_height * 0.75 and width <= plot_width * 0.04:
                continue
            score = min(1.0, 0.55 * width / plot_width
                        + 0.25 * min(1.0, height / plot_height)
                        + 0.20 * min(1.0, len(clean) / 40))
            dash = style.get("dash_pattern_pdf")
            candidates.append(VectorPathCandidate(
                object_index=int(obj["object_index"]),
                subpath_index=subpath_index,
                points_pdf=tuple(clean),
                bbox_pdf=bbox,
                stroke_rgba=tuple(int(value) for value in color) if color else None,
                stroke_width_pdf=style.get("stroke_width_pdf"),
                dash_pattern_pdf=(
                    tuple(float(value) for value in dash) if dash is not None else None
                ),
                dash_phase_pdf=(
                    float(style["dash_phase_pdf"])
                    if style.get("dash_phase_pdf") is not None else None
                ),
                point_provenance=point_provenance,
                segment_count=len(clean),
                closed=False,
                score=score,
            ))
    return sorted(candidates, key=lambda item: (-item.score, item.object_index, item.subpath_index))


def choose_vector_paths(
    native_page: dict,
    plot_bbox_pdf: tuple[float, float, float, float],
    requested_indices: list[int] | None = None,
) -> tuple[list[VectorPathCandidate], dict]:
    candidates = vector_path_candidates(native_page, plot_bbox_pdf)
    groups = group_vector_path_candidates(candidates)
    group_diagnostics = [
        {key: value for key, value in group.items() if key != "candidates"}
        for group in groups
    ]
    if requested_indices:
        requested = set(requested_indices)
        selected = [item for item in candidates if item.object_index in requested]
        found_indices = {item.object_index for item in selected}
        missing = sorted(requested - found_indices)
        if missing:
            return [], {
                "status": "NEEDS_REVIEW",
                "reason": "REQUESTED_VECTOR_OBJECT_NOT_A_SUPPORTED_STROKE_SUBPATH",
                "missing_object_indices": missing,
                "candidate_count": len(candidates),
                "style_groups": group_diagnostics,
            }
        if len(selected) != len(requested_indices):
            return [], {
                "status": "NEEDS_REVIEW",
                "reason": "REQUESTED_VECTOR_OBJECT_HAS_MULTIPLE_SUBPATHS",
                "candidate_count": len(candidates),
                "selected_subpaths": [
                    {"object_index": item.object_index, "subpath_index": item.subpath_index}
                    for item in selected
                ],
            }
        return selected, {
            "status": "SELECTED_EXPLICITLY",
            "candidate_count": len(candidates),
            "selected_object_indices": requested_indices,
            "style_groups": group_diagnostics,
        }
    if len(candidates) == 1:
        return candidates, {
            "status": "UNIQUE_LOW_AMBIGUITY_CANDIDATE",
            "candidate_count": 1,
            "selected_object_indices": [candidates[0].object_index],
            "selected_subpath_indices": [candidates[0].subpath_index],
            "style_groups": group_diagnostics,
        }
    return [], {
        "status": "NEEDS_REVIEW",
        "reason": "NO_VECTOR_CANDIDATE" if not candidates else "MULTIPLE_VECTOR_CANDIDATES",
        "candidate_count": len(candidates),
        "candidate_object_indices": sorted({item.object_index for item in candidates})[:100],
        "candidate_subpaths": [
            {"object_index": item.object_index, "subpath_index": item.subpath_index,
             "point_provenance": item.point_provenance}
            for item in candidates[:100]
        ],
        "style_groups": group_diagnostics,
    }


def pdf_points_to_crop_pixels(
    points_pdf: Iterable[tuple[float, float]],
    *,
    crop_left_pdf: float,
    crop_top_pdf: float,
    render_scale: float,
) -> list[tuple[float, float]]:
    if render_scale <= 0:
        raise ValueError("render_scale must be positive")
    return [
        ((float(x) - crop_left_pdf) * render_scale,
         (crop_top_pdf - float(y)) * render_scale)
        for x, y in points_pdf
    ]
