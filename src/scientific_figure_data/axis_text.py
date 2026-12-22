from __future__ import annotations

import logging
import math
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)

NUMBER_RE = re.compile(
    r"^[+\-−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+\-]?\d+)?$"
)


def _box_center(polygon: Any) -> tuple[float, float] | None:
    try:
        points = [(float(point[0]), float(point[1])) for point in polygon]
    except (TypeError, ValueError, IndexError):
        return None
    if len(points) < 2:
        return None
    return (
        sum(point[0] for point in points) / len(points),
        sum(point[1] for point in points) / len(points),
    )


def _parse_numeric(text: str) -> float | None:
    value = text.strip().replace("−", "-").replace("–", "-").replace(" ", "")
    if not NUMBER_RE.fullmatch(value):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _linear_fit(items: list[dict]) -> tuple[float, float, float]:
    """Return slope, intercept and RMSE for value = slope * pixel + intercept."""
    pixels = [float(item["pixel"]) for item in items]
    values = [float(item["value"]) for item in items]
    xbar = sum(pixels) / len(pixels)
    ybar = sum(values) / len(values)
    denominator = sum((pixel - xbar) ** 2 for pixel in pixels)
    if denominator <= 1e-12:
        raise ValueError("axis anchors have identical pixel coordinates")
    slope = sum(
        (pixel - xbar) * (value - ybar)
        for pixel, value in zip(pixels, values)
    ) / denominator
    intercept = ybar - slope * xbar
    residuals = [
        slope * pixel + intercept - value
        for pixel, value in zip(pixels, values)
    ]
    rmse = math.sqrt(sum(value * value for value in residuals) / len(residuals))
    return slope, intercept, rmse


def _disambiguate_duplicate_x_values(
    items: list[dict],
    y_left_items: list[dict],
    *,
    row_tolerance: float = 2.0,
) -> tuple[list[dict], dict]:
    """Drop the Y-axis copy of a shared-origin X tick label.

    A bottom-left origin can be OCR'd twice (for example two ``0`` labels). One
    copy belongs to the left Y tick column and sits away from the X baseline
    row; the other belongs to the X row. Only a geometrically unambiguous loser
    is removed. Ties keep all copies so the monotonic linear consensus remains
    fail-closed.
    """

    def center_x(item: dict) -> float | None:
        evidence = item.get("evidence") or {}
        value = evidence.get("pixel_x", evidence.get("center_x_pdf"))
        return None if value is None else float(value)

    def center_y(item: dict) -> float | None:
        evidence = item.get("evidence") or {}
        value = evidence.get("pixel_y", evidence.get("center_y_pdf"))
        return None if value is None else float(value)

    def median(values: list[float]) -> float | None:
        if not values:
            return None
        ordered = sorted(values)
        return ordered[len(ordered) // 2]

    groups: dict[float, list[dict]] = {}
    for item in items:
        groups.setdefault(round(float(item["value"]), 6), []).append(item)
    duplicate_values = sorted(value for value, group in groups.items() if len(group) > 1)
    if not duplicate_values:
        return items, {"applied": False, "reason": "NO_DUPLICATE_VALUES"}

    baseline_y = median([
        value for item in items
        if round(float(item["value"]), 6) not in duplicate_values
        for value in [center_y(item)] if value is not None
    ])
    if baseline_y is None:
        baseline_y = median([
            value for item in items for value in [center_y(item)] if value is not None
        ])
    y_column_x = median([
        value for item in y_left_items for value in [center_x(item)] if value is not None
    ])

    kept: list[dict] = []
    dropped: list[dict] = []
    for value in sorted(groups):
        group = groups[value]
        if len(group) == 1:
            kept.extend(group)
            continue
        survivors = []
        for item in group:
            cx, cy = center_x(item), center_y(item)
            if cx is None or cy is None or baseline_y is None:
                survivors.append(item)
                continue
            distance_to_column = (
                abs(cx - y_column_x) if y_column_x is not None else None
            )
            distance_to_row = abs(cy - baseline_y)
            if (
                distance_to_column is not None
                and distance_to_row > row_tolerance
                and distance_to_column < distance_to_row
            ):
                evidence = item.get("evidence") or {}
                dropped.append({
                    "text": evidence.get("text"),
                    "value": float(value),
                    "pixel_x": round(cx, 2),
                    "pixel_y": round(cy, 2),
                    "distance_to_y_column": round(distance_to_column, 2),
                    "distance_to_x_baseline": round(distance_to_row, 2),
                    "reason": "SHARED_ORIGIN_Y_AXIS_LABEL",
                })
            else:
                survivors.append(item)
        if len(survivors) > 1 and baseline_y is not None:
            def row_distance(item: dict) -> float:
                value = center_y(item)
                return abs((baseline_y if value is None else value) - baseline_y)

            ranked = sorted(
                survivors,
                key=lambda item: (
                    row_distance(item),
                    -float(((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)),
                ),
            )
            best_distance = row_distance(ranked[0])
            second_distance = row_distance(ranked[1])
            if second_distance - best_distance > row_tolerance:
                for item in ranked[1:]:
                    evidence = item.get("evidence") or {}
                    dropped.append({
                        "text": evidence.get("text"),
                        "value": float(value),
                        "pixel_x": round(center_x(item) or 0.0, 2),
                        "pixel_y": round(center_y(item) or 0.0, 2),
                        "distance_to_x_baseline": round(row_distance(item), 2),
                        "reason": "OFF_X_AXIS_BASELINE",
                    })
                survivors = ranked[:1]
        kept.extend(survivors)

    kept_ids = {id(item) for item in kept}
    kept = [item for item in items if id(item) in kept_ids]
    diagnostics = {
        "applied": True,
        "duplicate_values": duplicate_values,
        "x_baseline_y": round(baseline_y, 2) if baseline_y is not None else None,
        "y_tick_column_x": round(y_column_x, 2) if y_column_x is not None else None,
        "row_tolerance": row_tolerance,
        "dropped": dropped,
        "kept_count": len(kept),
        "input_count": len(items),
    }
    return kept, diagnostics


def _primary_frame_scale_selection(
    ranked_clusters: list[dict],
    *,
    axis_span_pixels: float | None,
    spine_pixel: float | None,
) -> dict | None:
    """Resolve competing numeric scales only when frame geometry is decisive."""
    try:
        axis_span = float(axis_span_pixels)
        spine = float(spine_pixel)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(axis_span) or axis_span <= 0 or not math.isfinite(spine):
        return None

    candidate_indices = [
        index for index, cluster in enumerate(ranked_clusters)
        if len(cluster.get("items", [])) >= 4
    ]
    if len(candidate_indices) < 2:
        return None

    def finite_coordinate(item: dict, key: str) -> float | None:
        evidence = item.get("evidence") or {}
        try:
            numeric = float(evidence.get(key))
        except (TypeError, ValueError, OverflowError):
            return None
        return numeric if math.isfinite(numeric) else None

    all_items = [
        item
        for index in candidate_indices
        for item in ranked_clusters[index]["items"]
    ]
    coordinate_spreads = {}
    for key in ("pixel_x", "pixel_y"):
        values = [
            value for item in all_items
            if (value := finite_coordinate(item, key)) is not None
        ]
        if len(values) >= 4:
            coordinate_spreads[key] = max(values) - min(values)
    if not coordinate_spreads:
        return None

    # The coordinate perpendicular to a tick row/column has the smaller spread.
    spine_coordinate_key = min(
        coordinate_spreads, key=lambda key: coordinate_spreads[key]
    )
    cluster_metrics = []
    for index in candidate_indices:
        items = ranked_clusters[index]["items"]
        pixels = [float(item["pixel"]) for item in items]
        pixel_coverage = max(pixels) - min(pixels)
        spine_distances = [
            abs(value - spine)
            for item in items
            if (value := finite_coordinate(item, spine_coordinate_key)) is not None
        ]
        if len(spine_distances) < 4:
            continue
        cluster_metrics.append({
            "cluster_index": index,
            "support_count": len(items),
            "pixel_coverage": pixel_coverage,
            "coverage_fraction": pixel_coverage / axis_span,
            "mean_spine_distance": sum(spine_distances) / len(spine_distances),
        })
    if len(cluster_metrics) < 2:
        return None

    selected_index = None
    basis = None
    by_coverage = sorted(
        cluster_metrics,
        key=lambda item: (-item["pixel_coverage"], item["cluster_index"]),
    )
    broadest, next_broadest = by_coverage[:2]
    if (
        broadest["coverage_fraction"] >= 0.45
        and broadest["pixel_coverage"]
        >= next_broadest["pixel_coverage"] * 1.35
    ):
        selected_index = broadest["cluster_index"]
        basis = "PIXEL_SPAN_DOMINANCE"
    else:
        by_spine_distance = sorted(
            cluster_metrics,
            key=lambda item: (
                item["mean_spine_distance"], item["cluster_index"]
            ),
        )
        nearest, next_nearest = by_spine_distance[:2]
        distance_gap = (
            next_nearest["mean_spine_distance"]
            - nearest["mean_spine_distance"]
        )
        required_gap = max(12.0, axis_span * 0.08)
        if (
            nearest["mean_spine_distance"] <= axis_span * 0.25
            and distance_gap >= required_gap
            and next_nearest["mean_spine_distance"]
            >= max(
                nearest["mean_spine_distance"] * 1.5,
                axis_span * 0.12,
            )
        ):
            selected_index = nearest["cluster_index"]
            basis = "SPINE_PROXIMITY_DOMINANCE"

    return {
        "selected_index": selected_index,
        "basis": basis,
        "axis_span_pixels": axis_span,
        "spine_pixel": spine,
        "spine_coordinate_key": spine_coordinate_key,
        "coordinate_spreads": coordinate_spreads,
        "cluster_metrics": cluster_metrics,
    }


def _robust_monotonic_subset(
    items: list[dict],
    *,
    min_confidence: float = 0.90,
    residual_fraction: float = 0.035,
    axis_span_pixels: float | None = None,
    spine_pixel: float | None = None,
    expected_value_range: tuple[float, float] | None = None,
) -> tuple[list[dict], dict]:
    """Select the largest confidence-aware, strictly monotonic linear consensus.

    Pairwise line hypotheses make the selection tolerant to isolated OCR errors.
    When three or more eligible candidates exist, at least three must agree with
    one fitted line; two points alone cannot validate an otherwise scattered axis.
    """
    ordered = sorted(items, key=lambda item: float(item["pixel"]))
    eligible = []
    rejected = []
    for item in ordered:
        evidence = item.get("evidence") or {}
        confidence = float(evidence.get("confidence", 1.0) or 0.0)
        if confidence < min_confidence:
            rejected.append({
                "text": evidence.get("text"),
                "pixel": float(item["pixel"]),
                "value": float(item["value"]),
                "confidence": confidence,
                "reason": "LOW_CONFIDENCE",
            })
        else:
            eligible.append(item)

    value_span = (
        max(float(item["value"]) for item in eligible)
        - min(float(item["value"]) for item in eligible)
        if eligible else 0.0
    )
    tolerance = max(1e-6, value_span * residual_fraction)
    minimum_support = 3 if len(eligible) >= 3 else 2
    best_items: list[dict] = []
    best_fit = None
    best_key = None
    best_residual_tolerance = tolerance
    candidate_hypotheses = []

    for first_index in range(len(eligible) - 1):
        first = eligible[first_index]
        for second_index in range(first_index + 1, len(eligible)):
            second = eligible[second_index]
            delta_pixel = float(second["pixel"]) - float(first["pixel"])
            delta_value = float(second["value"]) - float(first["value"])
            if delta_pixel <= 1e-9 or abs(delta_value) <= 1e-9:
                continue
            slope = delta_value / delta_pixel
            # Use the value span represented by this line hypothesis, rather
            # than the mixed candidate-pool range. Otherwise a large primary
            # scale can give a tiny inset scale an excessively loose residual
            # tolerance and erase the very slope clusters geometry must compare.
            hypothesis_tolerance = max(
                1e-6, abs(delta_value) * residual_fraction
            )
            intercept = float(first["value"]) - slope * float(first["pixel"])
            consensus = [
                item for item in eligible
                if abs(
                    slope * float(item["pixel"]) + intercept - float(item["value"])
                ) <= hypothesis_tolerance
            ]
            if len(consensus) < minimum_support:
                continue

            for _ in range(2):
                try:
                    slope, intercept, _ = _linear_fit(consensus)
                except ValueError:
                    consensus = []
                    break
                refined = [
                    item for item in eligible
                    if abs(
                        slope * float(item["pixel"]) + intercept - float(item["value"])
                    ) <= hypothesis_tolerance
                ]
                if len(refined) == len(consensus):
                    consensus = refined
                    break
                consensus = refined
                if len(consensus) < minimum_support:
                    break
            if len(consensus) < minimum_support:
                continue

            consensus.sort(key=lambda item: float(item["pixel"]))
            direction = 1 if slope > 0 else -1
            differences = [
                float(right["value"]) - float(left["value"])
                for left, right in zip(consensus, consensus[1:])
            ]
            if not differences or not all(direction * value > 1e-9 for value in differences):
                continue

            try:
                slope, intercept, rmse = _linear_fit(consensus)
            except ValueError:
                continue
            residuals = [
                abs(slope * float(item["pixel"]) + intercept - float(item["value"]))
                for item in consensus
            ]
            maximum_residual = max(residuals, default=0.0)
            if maximum_residual > hypothesis_tolerance:
                continue
            confidence_sum = sum(
                float((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)
                for item in consensus
            )
            pixel_coverage = (
                float(consensus[-1]["pixel"]) - float(consensus[0]["pixel"])
            )
            score = (len(consensus), confidence_sum, -rmse, pixel_coverage)
            candidate_hypotheses.append({
                "items": consensus,
                "score": score,
                "residual_tolerance": hypothesis_tolerance,
                "fit": {
                    "slope": slope,
                    "intercept": intercept,
                    "rmse": rmse,
                    "max_abs_residual": maximum_residual,
                },
            })

    # Group pairwise hypotheses by scale rather than letting an arbitrary
    # first-seen slope win a tie between two plausible numeric scales.
    slope_clusters = []
    for hypothesis in sorted(
        candidate_hypotheses,
        key=lambda item: float(item["fit"]["slope"]),
    ):
        slope = float(hypothesis["fit"]["slope"])
        matching_cluster = next(
            (
                cluster for cluster in slope_clusters
                if abs(slope - cluster["reference_slope"])
                <= max(
                    1e-9,
                    0.05 * max(abs(slope), abs(cluster["reference_slope"])),
                )
            ),
            None,
        )
        if matching_cluster is None:
            slope_clusters.append({
                "reference_slope": slope,
                "hypotheses": [hypothesis],
            })
        else:
            matching_cluster["hypotheses"].append(hypothesis)

    ranked_slope_clusters = []
    for cluster in slope_clusters:
        winner = max(cluster["hypotheses"], key=lambda item: item["score"])
        ranked_slope_clusters.append({
            "items": winner["items"],
            "score": winner["score"],
            "residual_tolerance": winner.get("residual_tolerance", tolerance),
            "fit": winner["fit"],
        })
    ranked_slope_clusters.sort(key=lambda item: item["score"], reverse=True)

    multi_scale_ambiguity = False
    geometric_suppressed_ids: set[int] = set()
    geometry_selection = None
    disambiguation_reason = None
    profile_range_selection = None
    if ranked_slope_clusters:
        winner = ranked_slope_clusters[0]
        best_items = winner["items"]
        best_fit = winner["fit"]
        best_key = winner["score"]
        best_residual_tolerance = winner.get("residual_tolerance", tolerance)
        if len(ranked_slope_clusters) > 1:
            geometry_selection = _primary_frame_scale_selection(
                ranked_slope_clusters,
                axis_span_pixels=axis_span_pixels,
                spine_pixel=spine_pixel,
            )
            selected_cluster_index = (
                geometry_selection.get("selected_index")
                if geometry_selection is not None else None
            )
            profile_range_ambiguity = False
            if selected_cluster_index is None and expected_value_range is not None:
                try:
                    expected_min, expected_max = (
                        float(expected_value_range[0]),
                        float(expected_value_range[1]),
                    )
                except (TypeError, ValueError, IndexError, OverflowError):
                    expected_min = expected_max = float("nan")
                expected_span = expected_max - expected_min
                if (
                    math.isfinite(expected_min)
                    and math.isfinite(expected_max)
                    and math.isfinite(expected_span)
                    and expected_span > 0
                ):
                    profile_candidates = [
                        (index, cluster)
                        for index, cluster in enumerate(ranked_slope_clusters)
                        if len(cluster.get("items", [])) >= 4
                    ]
                    if len(profile_candidates) >= 2:
                        range_metrics = []
                        for cluster_index, cluster in profile_candidates:
                            values = [
                                float(item["value"])
                                for item in cluster["items"]
                                if math.isfinite(float(item["value"]))
                            ]
                            if len(values) < 4:
                                continue
                            lower_bound = expected_min - 0.15 * expected_span
                            upper_bound = expected_max + 0.15 * expected_span
                            in_range_fraction = sum(
                                lower_bound <= value <= upper_bound
                                for value in values
                            ) / len(values)
                            violates_nonnegative_floor = (
                                expected_min >= 0
                                and any(
                                    value < expected_min - 0.05 * expected_span
                                    for value in values
                                )
                            )
                            cluster_value_span = max(values) - min(values)
                            matches_expected_range = (
                                in_range_fraction >= 0.80
                                and not violates_nonnegative_floor
                                and cluster_value_span >= 0.20 * expected_span
                            )
                            range_metrics.append({
                                "cluster_index": cluster_index,
                                "support_count": len(values),
                                "in_range_fraction": in_range_fraction,
                                "violates_nonnegative_floor": (
                                    violates_nonnegative_floor
                                ),
                                "value_span": cluster_value_span,
                                "target_span_fraction": (
                                    cluster_value_span / expected_span
                                ),
                                "matches_expected_range": matches_expected_range,
                            })
                        matching_indices = [
                            item["cluster_index"]
                            for item in range_metrics
                            if item["matches_expected_range"]
                        ]
                        profile_range_selection = {
                            "expected_value_range": [
                                expected_min, expected_max
                            ],
                            "cluster_metrics": range_metrics,
                            "selected_index": (
                                matching_indices[0]
                                if len(matching_indices) == 1 else None
                            ),
                            "status": (
                                "UNIQUE_MATCH"
                                if len(matching_indices) == 1
                                and len(range_metrics) == len(profile_candidates)
                                else "AMBIGUOUS_OR_NO_MATCH"
                            ),
                        }
                        if (
                            len(matching_indices) == 1
                            and len(range_metrics) == len(profile_candidates)
                        ):
                            selected_cluster_index = matching_indices[0]
                            disambiguation_reason = (
                                "PROFILE_EXPECTED_RANGE_DISAMBIGUATION"
                            )
                        else:
                            profile_range_ambiguity = True
            if selected_cluster_index is not None:
                winner = ranked_slope_clusters[selected_cluster_index]
                best_items = winner["items"]
                best_fit = winner["fit"]
                best_key = winner["score"]
                best_residual_tolerance = winner.get(
                    "residual_tolerance", tolerance
                )
                selected_item_ids = {id(item) for item in best_items}
                geometric_suppressed_ids = {
                    id(item)
                    for cluster_index, cluster in enumerate(ranked_slope_clusters)
                    if cluster_index != selected_cluster_index
                    for item in cluster["items"]
                    if id(item) not in selected_item_ids
                }
                disambiguation_reason = (
                    disambiguation_reason or "PRIMARY_FRAME_SPAN_DOMINANCE"
                )
            else:
                next_support = len(ranked_slope_clusters[1]["items"])
                required_support_margin = max(2, math.ceil(next_support * 0.5))
                # A valid profile range is a strict tie-breaker: when it cannot
                # identify exactly one eligible scale, do not fall back to
                # support-count preference.
                if profile_range_ambiguity or (
                    len(best_items) < 4
                    or len(best_items) < next_support + required_support_margin
                ):
                    multi_scale_ambiguity = True
                    best_items = []
                    best_fit = None
                    best_key = None

    geometry_metrics_by_index = {
        item["cluster_index"]: item
        for item in (
            geometry_selection.get("cluster_metrics", [])
            if geometry_selection is not None else []
        )
    }
    slope_cluster_diagnostics = []
    for index, cluster in enumerate(ranked_slope_clusters):
        diagnostic = {
            "slope": float(cluster["fit"]["slope"]),
            "support_count": len(cluster["items"]),
            "rmse": float(cluster["fit"]["rmse"]),
            "residual_tolerance": float(
                cluster.get("residual_tolerance", tolerance)
            ),
        }
        geometry_metric = geometry_metrics_by_index.get(index)
        if geometry_metric is not None:
            diagnostic.update({
                "pixel_coverage": geometry_metric["pixel_coverage"],
                "coverage_fraction": geometry_metric["coverage_fraction"],
                "mean_spine_distance": geometry_metric["mean_spine_distance"],
            })
        slope_cluster_diagnostics.append(diagnostic)

    # A 65% inlier floor still tolerates two isolated artifacts around a
    # four-tick axis (4/6), while avoiding accidental three-of-five fits in a
    # scattered numeric column. The explicit endpoint exception also retains
    # a genuine three-tick line when at most two OCR artifacts sit entirely
    # above/below its pixel interval.
    minimum_consensus_fraction = 0.65
    consensus_candidate_count = len(eligible) - len(geometric_suppressed_ids)
    consensus_fraction = len(best_items) / max(1, consensus_candidate_count)
    endpoint_outlier_exception_applied = False
    if best_items and consensus_fraction < minimum_consensus_fraction:
        selected_ids_for_support = {id(item) for item in best_items}
        outlier_items = [
            item for item in eligible if id(item) not in selected_ids_for_support
        ]
        selected_min_pixel = min(float(item["pixel"]) for item in best_items)
        selected_max_pixel = max(float(item["pixel"]) for item in best_items)
        endpoint_only = (
            len(outlier_items) <= 2
            and bool(outlier_items)
            and all(
                float(item["pixel"]) < selected_min_pixel
                or float(item["pixel"]) > selected_max_pixel
                for item in outlier_items
            )
        )
        if endpoint_only:
            endpoint_outlier_exception_applied = True
        else:
            best_items = []
            best_fit = None
            best_key = None

    selected_ids = {id(item) for item in best_items}
    if best_items:
        for item in eligible:
            if id(item) in selected_ids:
                continue
            evidence = item.get("evidence") or {}
            rejected.append({
                "text": evidence.get("text"),
                "pixel": float(item["pixel"]),
                "value": float(item["value"]),
                "confidence": float(evidence.get("confidence", 1.0) or 0.0),
                "reason": (
                    "SECONDARY_SCALE_SUPPRESSED_BY_PROFILE_EXPECTED_RANGE"
                    if (
                        id(item) in geometric_suppressed_ids
                        and disambiguation_reason
                        == "PROFILE_EXPECTED_RANGE_DISAMBIGUATION"
                    )
                    else "SECONDARY_SCALE_SUPPRESSED_BY_PRIMARY_FRAME_GEOMETRY"
                    if id(item) in geometric_suppressed_ids
                    else "NON_MONOTONIC_OR_NONLINEAR_OUTLIER"
                ),
            })
    else:
        for item in eligible:
            evidence = item.get("evidence") or {}
            rejected.append({
                "text": evidence.get("text"),
                "pixel": float(item["pixel"]),
                "value": float(item["value"]),
                "confidence": float(evidence.get("confidence", 1.0) or 0.0),
                "reason": "NO_ROBUST_LINEAR_CONSENSUS",
            })

    diagnostics = {
        "status": (
            "AMBIGUOUS_SLOPE_SCALE_COMPETITION" if multi_scale_ambiguity
            else "ROBUST_LINEAR_CONSENSUS_SELECTED" if best_items
            else "NO_ROBUST_LINEAR_CONSENSUS"
        ),
        "multi_scale_ambiguity": multi_scale_ambiguity,
        "slope_clusters": slope_cluster_diagnostics,
        "input_count": len(ordered),
        "eligible_count": len(eligible),
        "consensus_candidate_count": consensus_candidate_count,
        "geometric_suppressed_count": len(geometric_suppressed_ids),
        "selected_count": len(best_items),
        "consensus_fraction": consensus_fraction,
        "disambiguation_reason": disambiguation_reason,
        "disambiguation_basis": (
            geometry_selection.get("basis")
            if geometry_selection is not None else None
        ),
        "geometry_selection": geometry_selection,
        "profile_range_selection": profile_range_selection,
        "minimum_consensus_fraction": minimum_consensus_fraction,
        "minimum_consensus_fraction_applied": True,
        "endpoint_outlier_exception_applied": endpoint_outlier_exception_applied,
        "residual_tolerance": best_residual_tolerance,
        "fit": best_fit,
        "outliers": rejected,
    }
    if rejected:
        _LOGGER.warning(
            "Dropped numeric axis tick candidates: %s",
            [
                {
                    "text": item["text"],
                    "confidence": item["confidence"],
                    "reason": item["reason"],
                }
                for item in rejected
            ],
        )
    return best_items, diagnostics


def _select_vertical_column(
    items: list[dict],
    *,
    plot_width: float,
    plot_height: float,
    min_confidence: float = 0.0,
    diagnostic_input_count: int | None = None,
) -> tuple[list[dict], dict]:
    """Select the strongest narrow X-aligned tick column from a margin band.

    Numeric annotations can fall inside the same generous edge margin as true
    tick labels. A single label far from the dominant column must not veto the
    whole axis. Use a bounded sliding window to retain the largest vertical
    column, then let the numeric monotonic/linear consensus reject value
    outliers. Requiring at least half of the margin candidates and three labels
    when three or more exist keeps isolated in-plot numbers fail-closed.
    """
    eligible = []
    rejected = []
    for item in items:
        evidence = item.get("evidence") or {}
        confidence = float(evidence.get("confidence", 1.0) or 0.0)
        center = evidence.get("pixel_x", evidence.get("center_x_pdf"))
        if center is None:
            rejected.append((item, "MISSING_HORIZONTAL_COORDINATE"))
            continue
        # Keep low-confidence candidates during geometric clustering when they
        # share the true column; the numeric selector below must emit the
        # canonical LOW_CONFIDENCE outlier diagnostic for them.
        eligible.append((float(center), item))

    tolerance = max(8.0, plot_width * 0.04)
    minimum_vertical_span = max(18.0, plot_height * 0.25)
    ordered = sorted(eligible, key=lambda pair: pair[0])
    clusters = []
    for start in range(len(ordered)):
        for end in range(start + 1, len(ordered)):
            spread = ordered[end][0] - ordered[start][0]
            if spread > tolerance:
                break
            subset = [item for _, item in ordered[start:end + 1]]
            pixels = [float(item["pixel"]) for item in subset]
            vertical_span = max(pixels) - min(pixels)
            if vertical_span < minimum_vertical_span:
                continue
            confidences = [
                float((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)
                for item in subset
            ]
            confident_count = sum(value >= min_confidence for value in confidences)
            confidence_sum = sum(confidences)
            clusters.append({
                "items": subset,
                "spread": spread,
                "vertical_span": vertical_span,
                "confident_count": confident_count,
                "confidence_sum": confidence_sum,
                "score": (
                    confident_count, len(subset), vertical_span,
                    confidence_sum, -spread,
                ),
            })

    best = max(clusters, key=lambda cluster: cluster["score"], default=None)
    selected = best["items"] if best else []
    confidence_eligible_count = sum(
        float((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)
        >= min_confidence
        for _, item in eligible
    )
    selected_confident_count = sum(
        float((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)
        >= min_confidence
        for item in selected
    )
    support_fraction = selected_confident_count / max(1, confidence_eligible_count)
    minimum_count = 3 if confidence_eligible_count >= 3 else 2
    aligned = (
        selected_confident_count >= minimum_count
        and support_fraction >= 0.50
    )
    if not aligned:
        selected = []

    selected_ids = {id(item) for item in selected}
    for _, item in eligible:
        if id(item) not in selected_ids:
            evidence = item.get("evidence") or {}
            confidence = float(evidence.get("confidence", 1.0) or 0.0)
            rejected.append((
                item,
                "LOW_CONFIDENCE" if confidence < min_confidence
                else "OUTSIDE_DOMINANT_VERTICAL_COLUMN",
            ))

    outlier_diagnostics = []
    for item, reason in rejected:
        evidence = item.get("evidence") or {}
        confidence = float(evidence.get("confidence", 1.0) or 0.0)
        outlier_diagnostics.append({
            "text": evidence.get("text"),
            "pixel": float(item["pixel"]),
            "pixel_x": evidence.get("pixel_x", evidence.get("center_x_pdf")),
            "confidence": confidence,
            "reason": reason,
            "geometry_reason": (
                "OUTSIDE_DOMINANT_VERTICAL_COLUMN"
                if id(item) not in selected_ids and reason == "LOW_CONFIDENCE"
                else None
            ),
        })

    diagnostics = {
        "status": "VERTICAL_COLUMN_SELECTED" if aligned else "NO_DOMINANT_VERTICAL_COLUMN",
        "input_count": (
            len(items) if diagnostic_input_count is None
            else max(0, int(diagnostic_input_count))
        ),
        "expanded_band_candidate_count": len(items),
        "eligible_count": len(eligible),
        "confidence_eligible_count": confidence_eligible_count,
        "selected_count": len(selected),
        "selected_confident_count": selected_confident_count,
        "support_fraction": support_fraction if aligned else 0.0,
        "minimum_support_fraction": 0.50,
        "minimum_count": minimum_count,
        "horizontal_tolerance": tolerance,
        "horizontal_spread": best["spread"] if best and aligned else None,
        "vertical_span": best["vertical_span"] if best and aligned else None,
        "minimum_vertical_span": minimum_vertical_span,
        "outliers": outlier_diagnostics,
    }
    if outlier_diagnostics:
        _LOGGER.warning(
            "Dropped numeric axis candidates outside dominant tick column: %s",
            [
                {"text": item["text"], "reason": item["reason"]}
                for item in outlier_diagnostics
            ],
        )
    return selected, diagnostics


def _horizontal_row_aligned(
    items: list[dict],
    *,
    plot_width: float,
    plot_height: float,
    min_confidence: float = 0.0,
) -> bool:
    """Require X tick labels to form one narrow row across a meaningful width."""
    aligned = []
    for item in items:
        evidence = item.get("evidence") or {}
        confidence = float(evidence.get("confidence", 1.0) or 0.0)
        if confidence < min_confidence:
            continue
        center = evidence.get("pixel_y", evidence.get("center_y_pdf"))
        if center is not None:
            aligned.append((float(center), float(item["pixel"])))
    if len(aligned) < 2:
        return False
    row_spread = max(item[0] for item in aligned) - min(item[0] for item in aligned)
    if row_spread > max(8.0, plot_height * 0.04):
        return False
    pixel_span = max(item[1] for item in aligned) - min(item[1] for item in aligned)
    return pixel_span >= max(18.0, plot_width * 0.25)


def _select_horizontal_tick_row(
    items: list[dict],
    *,
    plot_width: float,
    plot_height: float,
    min_confidence: float = 0.0,
) -> tuple[list[dict], list[dict]]:
    """Choose the strongest candidate row and return non-row labels separately."""
    if not items:
        return [], []
    def center_y(item: dict) -> float | None:
        evidence = item.get("evidence") or {}
        value = evidence.get("pixel_y", evidence.get("center_y_pdf"))
        return None if value is None else float(value)

    tolerance = max(8.0, plot_height * 0.04)
    ordered = sorted(
        (item for item in items if center_y(item) is not None),
        key=lambda item: float(center_y(item)),
    )
    best: list[dict] = []
    best_score = None
    for start_index, first in enumerate(ordered):
        first_y = float(center_y(first))
        cluster = [
            item for item in ordered
            if first_y <= float(center_y(item)) <= first_y + tolerance
        ]
        if not _horizontal_row_aligned(
            cluster, plot_width=plot_width, plot_height=plot_height,
            min_confidence=min_confidence,
        ):
            continue
        confidence_sum = sum(
            float((item.get("evidence") or {}).get("confidence", 1.0) or 0.0)
            for item in cluster
        )
        pixel_span = max(float(item["pixel"]) for item in cluster) - min(
            float(item["pixel"]) for item in cluster
        )
        score = (len(cluster), confidence_sum, pixel_span)
        if best_score is None or score > best_score:
            best, best_score = cluster, score
    selected_ids = {id(item) for item in best}
    rejected = [item for item in items if id(item) not in selected_ids]
    return best, rejected


def _guard_monotonic_reset_segments(
    items: list[dict],
    *,
    x_min: float,
    x_max: float,
    plot_width: float,
) -> tuple[list[dict], dict]:
    """Fail closed when a horizontal tick row contains a clear scale reset.

    The current panel's horizontal bounds are applied before reset detection so
    labels belonging to a neighbouring subplot cannot make two independent
    monotonic segments look like one scale. A reset segment is retained only
    when exactly one strictly increasing segment has at least three anchors and
    spans at least 60% of the current plot width.
    """
    ordered = sorted(
        (
            item for item in items
            if x_min <= float(item["pixel"]) <= x_max
        ),
        key=lambda item: float(item["pixel"]),
    )
    if len(ordered) < 3:
        return ordered, {
            "applied": False,
            "reason": "INSUFFICIENT_ANCHORS_FOR_RESET_CHECK",
            "input_count": len(items),
            "filtered_count": len(ordered),
        }

    values = [float(item["value"]) for item in ordered]
    positive_steps = sorted(
        right - left
        for left, right in zip(values, values[1:])
        if right - left > 1e-9
    )
    if not positive_steps:
        return ordered, {
            "applied": False,
            "reason": "NO_INCREASING_RUN_TO_RESET",
            "input_count": len(items),
            "filtered_count": len(ordered),
        }
    middle = len(positive_steps) // 2
    median_positive_step = (
        positive_steps[middle]
        if len(positive_steps) % 2
        else (positive_steps[middle - 1] + positive_steps[middle]) / 2.0
    )
    reset_threshold = max(1e-6, median_positive_step * 1.5)
    reset_indices = [
        index
        for index, (left, right) in enumerate(zip(values, values[1:]), start=1)
        if left - right >= reset_threshold
    ]
    if not reset_indices:
        return ordered, {
            "applied": False,
            "reason": "NO_SIGNIFICANT_MONOTONIC_RESET",
            "input_count": len(items),
            "filtered_count": len(ordered),
        }

    segments = []
    start = 0
    for reset_index in reset_indices:
        segments.append(ordered[start:reset_index])
        start = reset_index
    segments.append(ordered[start:])

    required_coverage = max(1e-9, float(plot_width) * 0.60)
    qualifying = []
    segment_diagnostics = []
    for segment in segments:
        segment_values = [float(item["value"]) for item in segment]
        pixel_span = (
            float(segment[-1]["pixel"]) - float(segment[0]["pixel"])
            if len(segment) >= 2 else 0.0
        )
        strictly_increasing = (
            len(segment_values) >= 3
            and all(
                right > left + 1e-9
                for left, right in zip(segment_values, segment_values[1:])
            )
        )
        accepted = (
            len(segment) >= 3
            and strictly_increasing
            and pixel_span >= required_coverage
        )
        segment_diagnostics.append({
            "count": len(segment),
            "pixel_span": pixel_span,
            "coverage_fraction": (
                pixel_span / float(plot_width) if plot_width > 0 else 0.0
            ),
            "strictly_increasing": strictly_increasing,
            "qualifies": accepted,
        })
        if accepted:
            qualifying.append(segment)

    if len(qualifying) == 1:
        selected = qualifying[0]
        return selected, {
            "applied": True,
            "accepted": True,
            "reason": "UNIQUE_PANEL_SPANNING_MONOTONIC_SEGMENT",
            "input_count": len(items),
            "filtered_count": len(ordered),
            "reset_count": len(reset_indices),
            "reset_threshold": reset_threshold,
            "required_pixel_coverage": required_coverage,
            "segments": segment_diagnostics,
            "selected_count": len(selected),
        }

    return [], {
        "applied": True,
        "accepted": False,
        "reason": (
            "NO_PANEL_SPANNING_MONOTONIC_SEGMENT"
            if not qualifying else "AMBIGUOUS_MONOTONIC_RESET_SEGMENTS"
        ),
        "input_count": len(items),
        "filtered_count": len(ordered),
        "reset_count": len(reset_indices),
        "reset_threshold": reset_threshold,
        "required_pixel_coverage": required_coverage,
        "segments": segment_diagnostics,
        "selected_count": 0,
    }


def _monotonic_anchors(anchors: list[dict]) -> bool:
    """Compatibility predicate backed by the robust monotonic line selector."""
    selected, _ = _robust_monotonic_subset(
        [{"pixel": item["pixel"], "value": item["value"]} for item in anchors],
        min_confidence=0.0,
    )
    return len(selected) >= 2


def _split_horizontal_numeric_ocr_row(
    text: str,
    polygon: Any,
    confidence: float,
) -> list[dict]:
    """Split whitespace-delimited numeric ticks from one horizontal OCR box."""
    matches = list(re.finditer(r"\S+", text))
    if len(matches) < 2 or any(_parse_numeric(match.group(0)) is None for match in matches):
        return []
    try:
        points = [(float(point[0]), float(point[1])) for point in polygon]
    except (TypeError, ValueError, IndexError):
        return []
    if len(points) < 2 or not text:
        return []
    left = min(point[0] for point in points)
    right = max(point[0] for point in points)
    top = min(point[1] for point in points)
    bottom = max(point[1] for point in points)
    width = right - left
    if width <= 1e-9:
        return []
    center_y = sum(point[1] for point in points) / len(points)
    result = []
    for index, match in enumerate(matches):
        # Map each numeric token's character-order position into the OCR
        # box. Treat a whole tick label as one unit so variable digit counts
        # (e.g. 0 vs 1500) do not distort the inter-tick spacing.
        token_left = left + index / len(matches) * width
        token_right = left + (index + 1) / len(matches) * width
        result.append({
            "text": match.group(0),
            "value": _parse_numeric(match.group(0)),
            "pixel_x": (token_left + token_right) / 2.0,
            "pixel_y": center_y,
            "confidence": confidence,
            "polygon": [
                [token_left, top], [token_right, top],
                [token_right, bottom], [token_left, bottom],
            ],
            "split_from_text": text,
            "split_token_index": index,
        })
    return result


def extract_numeric_axis_anchors(
    ocr_rows: list[dict],
    plot_box: tuple[float, float, float, float],
    *,
    min_confidence: float = 0.90,
    margin_fraction: float | None = None,
    y_axis_margin_fraction: float = 0.36,
    x_axis_margin_fraction: float = 0.22,
    min_margin_pixels: float = 8.0,
    expected_x_range: tuple[float, float] | None = None,
    expected_y_range: tuple[float, float] | None = None,
) -> dict:
    """Extract only numeric tick candidates outside an explicit plot box.

    The method never pairs arbitrary numbers from inside the chart. OCR text
    must form a bottom X-tick row or a narrow vertical Y-tick column. A Y column
    may sit just inside a conservative outer frame when its alignment and linear
    numeric sequence provide independent axis evidence. Returned anchors remain provisional.

    ``y_axis_margin_fraction`` controls the horizontal gutter for Y-axis ticks;
    ``x_axis_margin_fraction`` controls the vertical search band for X-axis ticks.
    Explicit legacy ``margin_fraction`` applies to both bands for compatibility.
    """
    x0, y0, x1, y1 = [float(value) for value in plot_box]
    if x1 <= x0 or y1 <= y0:
        raise ValueError("plot_box must have positive width and height")
    if margin_fraction is not None:
        y_axis_margin_fraction = float(margin_fraction)
        x_axis_margin_fraction = float(margin_fraction)
    margin_x = max(min_margin_pixels, (x1 - x0) * y_axis_margin_fraction)
    margin_y = max(min_margin_pixels, (y1 - y0) * x_axis_margin_fraction)
    x_candidates = []
    y_left_candidates = []
    y_right_candidates = []

    for row in ocr_rows:
        confidence = float(row.get("confidence", 0.0) or 0.0)
        text = str(row.get("text", "")).strip()
        value = _parse_numeric(text)
        polygon = row.get("polygon")
        center = _box_center(polygon)
        if center is None:
            continue
        cx, cy = center
        # Accept tick labels on either side of the bottom frame. Keep the
        # horizontal search extent narrow and leave row/line consensus strict.
        x_edge_tolerance = max(4.0, float(min_margin_pixels))
        y_edge_tolerance = max(4.0, float(min_margin_pixels))
        in_x_span = x0 - x_edge_tolerance <= cx <= x1 + x_edge_tolerance
        in_bottom_band = y1 - margin_y <= cy <= y1 + margin_y
        if in_x_span and in_bottom_band:
            split_items = _split_horizontal_numeric_ocr_row(
                text, polygon, confidence,
            )
            if split_items:
                for split_item in split_items:
                    split_x = split_item["pixel_x"]
                    if x0 - x_edge_tolerance <= split_x <= x1 + x_edge_tolerance:
                        x_candidates.append({
                            "pixel": split_x,
                            "value": split_item["value"],
                            "evidence": split_item,
                        })
            elif value is not None:
                item = {
                    "text": text, "value": value, "pixel_x": cx, "pixel_y": cy,
                    "confidence": confidence, "polygon": polygon,
                }
                x_candidates.append({"pixel": cx, "value": value, "evidence": item})
            continue
        if value is None:
            continue
        item = {
            "text": text, "value": value, "pixel_x": cx, "pixel_y": cy,
            "confidence": confidence, "polygon": polygon,
        }
        if (
            x0 - margin_x <= cx <= x0 + margin_x
            and y0 - y_edge_tolerance <= cy <= y1 + y_edge_tolerance
        ):
            # A conservative outer frame may include the true tick-label gutter.
            # The full candidate column is validated below for narrow X alignment,
            # vertical span, monotonicity and linear residual before acceptance.
            y_left_candidates.append({"pixel": cy, "value": value, "evidence": item})
        elif (
            x1 - margin_x <= cx <= x1 + margin_x
            and y0 - y_edge_tolerance <= cy <= y1 + y_edge_tolerance
        ):
            y_right_candidates.append({"pixel": cy, "value": value, "evidence": item})
    def normalize(items):
        by_pixel = {}
        for item in items:
            key = round(item["pixel"], 1)
            current = by_pixel.get(key)
            if current is None or item["evidence"]["confidence"] > current["evidence"]["confidence"]:
                by_pixel[key] = item
        values = list(by_pixel.values())
        return sorted(values, key=lambda item: item["pixel"])

    x_values = normalize(x_candidates)
    y_left_values = normalize(y_left_candidates)
    y_right_values = normalize(y_right_candidates)

    x_values, x_duplicate_diagnostics = _disambiguate_duplicate_x_values(
        x_values, y_left_values
    )

    # The expanded bottom band can also catch the lowest Y tick. Select one
    # dominant horizontal row first, then send edge-column leftovers back to
    # the vertical-column validator instead of allowing one Y tick to veto X.
    x_values, rejected_x_rows = _select_horizontal_tick_row(
        x_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=min_confidence,
    )
    x_values, x_reset_guard_diagnostics = _guard_monotonic_reset_segments(
        x_values,
        x_min=x0 - margin_x,
        x_max=x1 + margin_x,
        plot_width=x1 - x0,
    )
    for rejected in rejected_x_rows:
        evidence = rejected.get("evidence") or {}
        center_x = evidence.get("pixel_x", evidence.get("center_x_pdf"))
        if center_x is None:
            continue
        y_candidate = dict(rejected)
        y_pixel = evidence.get("pixel_y", evidence.get("center_y_pdf"))
        if y_pixel is None:
            continue
        y_candidate["pixel"] = float(y_pixel)
        if x0 - margin_x <= float(center_x) <= x0 + margin_x:
            y_left_values.append(y_candidate)
        elif x1 - margin_x <= float(center_x) <= x1 + margin_x:
            y_right_values.append(y_candidate)
    y_left_values = normalize(y_left_values)
    y_right_values = normalize(y_right_values)

    x_row_aligned = _horizontal_row_aligned(
        x_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=min_confidence,
    )
    if not x_row_aligned:
        x_values = []

    legacy_margin_x = max(min_margin_pixels, (x1 - x0) * 0.25)
    left_legacy_candidate_count = sum(
        x0 - legacy_margin_x
        <= float((item.get("evidence") or {}).get("pixel_x", float("inf")))
        <= x0 + legacy_margin_x
        for item in y_left_values
    )
    right_legacy_candidate_count = sum(
        x1 - legacy_margin_x
        <= float((item.get("evidence") or {}).get("pixel_x", float("-inf")))
        <= x1 + legacy_margin_x
        for item in y_right_values
    )
    y_left, left_column_diagnostics = _select_vertical_column(
        y_left_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=min_confidence,
        diagnostic_input_count=left_legacy_candidate_count,
    )
    y_right, right_column_diagnostics = _select_vertical_column(
        y_right_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=min_confidence,
        diagnostic_input_count=right_legacy_candidate_count,
    )
    y_left_column = bool(y_left)
    y_right_column = bool(y_right)

    selected_x, x_diagnostics = _robust_monotonic_subset(
        x_values,
        min_confidence=min_confidence,
        axis_span_pixels=x1 - x0,
        spine_pixel=y1,
        expected_value_range=expected_x_range,
    )
    x_diagnostics["monotonic_reset_guard"] = x_reset_guard_diagnostics

    # T65: preserve the calibrated narrow-band path exactly. Only when it
    # yields no X anchors, and the caller did not explicitly override the
    # legacy margin, retry with a wider upper edge and a three-anchor gate.
    if (
        not selected_x
        and margin_fraction is None
        and (
            not x_values
            or x_diagnostics.get("status") == "NO_ROBUST_LINEAR_CONSENSUS"
        )
    ):
        fallback_upper = y1 - max(
            min_margin_pixels, (y1 - y0) * 0.40
        )
        fallback_lower = y1 + max(
            min_margin_pixels, (y1 - y0) * 0.40
        )
        fallback_x_candidates = []
        fallback_x_edge_tolerance = max(4.0, float(min_margin_pixels))

        for row in ocr_rows:
            confidence = float(row.get("confidence", 0.0) or 0.0)
            text = str(row.get("text", "")).strip()
            value = _parse_numeric(text)
            center = _box_center(row.get("polygon"))
            if center is None:
                continue
            cx, cy = center
            if not (
                x0 - fallback_x_edge_tolerance
                <= cx
                <= x1 + fallback_x_edge_tolerance
                and fallback_upper <= cy <= fallback_lower
            ):
                continue

            split_items = _split_horizontal_numeric_ocr_row(
                text, row.get("polygon"), confidence,
            )
            if split_items:
                for split_item in split_items:
                    split_x = split_item["pixel_x"]
                    if (
                        x0 - fallback_x_edge_tolerance
                        <= split_x
                        <= x1 + fallback_x_edge_tolerance
                    ):
                        fallback_x_candidates.append({
                            "pixel": split_x,
                            "value": split_item["value"],
                            "evidence": split_item,
                        })
            elif value is not None:
                evidence = {
                    "text": text,
                    "value": value,
                    "pixel_x": cx,
                    "pixel_y": cy,
                    "confidence": confidence,
                    "polygon": row.get("polygon"),
                }
                fallback_x_candidates.append({
                    "pixel": cx,
                    "value": value,
                    "evidence": evidence,
                })

        fallback_values = normalize(fallback_x_candidates)
        fallback_values, fallback_duplicate_diagnostics = (
            _disambiguate_duplicate_x_values(fallback_values, y_left_values)
        )
        fallback_values, fallback_rejected_rows = _select_horizontal_tick_row(
            fallback_values,
            plot_width=x1 - x0,
            plot_height=y1 - y0,
            min_confidence=min_confidence,
        )
        fallback_values, fallback_reset_guard_diagnostics = (
            _guard_monotonic_reset_segments(
                fallback_values,
                x_min=x0 - margin_x,
                x_max=x1 + margin_x,
                plot_width=x1 - x0,
            )
        )
        # Preserve the existing edge-candidate handoff: numeric items rejected
        # as an X row remain eligible for the established Y-column validator.
        for rejected in fallback_rejected_rows:
            evidence = rejected.get("evidence") or {}
            center_x = evidence.get("pixel_x", evidence.get("center_x_pdf"))
            if center_x is None:
                continue
            y_candidate = dict(rejected)
            y_pixel = evidence.get("pixel_y", evidence.get("center_y_pdf"))
            if y_pixel is None:
                continue
            y_candidate["pixel"] = float(y_pixel)
            if x0 - margin_x <= float(center_x) <= x0 + margin_x:
                y_left_values.append(y_candidate)
            elif x1 - margin_x <= float(center_x) <= x1 + margin_x:
                y_right_values.append(y_candidate)
        y_left_values = normalize(y_left_values)
        y_right_values = normalize(y_right_values)

        fallback_row_aligned = _horizontal_row_aligned(
            fallback_values,
            plot_width=x1 - x0,
            plot_height=y1 - y0,
            min_confidence=min_confidence,
        )
        if not fallback_row_aligned:
            fallback_values = []

        fallback_selected, fallback_diagnostics = _robust_monotonic_subset(
            fallback_values,
            min_confidence=min_confidence,
            axis_span_pixels=x1 - x0,
            spine_pixel=y1,
            expected_value_range=expected_x_range,
        )
        fallback_diagnostics["monotonic_reset_guard"] = (
            fallback_reset_guard_diagnostics
        )
        strictly_increasing = (
            len(fallback_selected) >= 3
            and all(
                float(right["value"]) > float(left["value"])
                for left, right in zip(
                    fallback_selected, fallback_selected[1:]
                )
            )
        )
        robust_consensus = (
            fallback_diagnostics.get("status")
            == "ROBUST_LINEAR_CONSENSUS_SELECTED"
        )
        accepted = (
            fallback_row_aligned
            and robust_consensus
            and len(fallback_selected) >= 3
            and strictly_increasing
        )
        fallback_reason = None
        if not fallback_row_aligned:
            fallback_reason = "NO_HORIZONTAL_ROW_ALIGNMENT"
        elif not robust_consensus:
            fallback_reason = fallback_diagnostics.get(
                "status", "NO_ROBUST_LINEAR_CONSENSUS"
            )
        elif len(fallback_selected) < 3:
            fallback_reason = "FEWER_THAN_THREE_LINEAR_ANCHORS"
        elif not strictly_increasing:
            fallback_reason = "X_VALUES_NOT_STRICTLY_INCREASING"

        if accepted:
            selected_x = fallback_selected
            x_values = fallback_values
            x_row_aligned = True
            x_duplicate_diagnostics = fallback_duplicate_diagnostics
            x_diagnostics = {
                **fallback_diagnostics,
                "monotonic_reset_guard": fallback_reset_guard_diagnostics,
                "band_fallback": {
                    "applied": True,
                    "accepted": True,
                    "upper_y": fallback_upper,
                    "lower_y": fallback_lower,
                    "selected_count": len(selected_x),
                },
            }
        else:
            x_diagnostics = {
                **fallback_diagnostics,
                "monotonic_reset_guard": fallback_reset_guard_diagnostics,
                "status": "NO_ROBUST_LINEAR_CONSENSUS",
                "selected_count": 0,
                "band_fallback": {
                    "applied": True,
                    "accepted": False,
                    "upper_y": fallback_upper,
                    "lower_y": fallback_lower,
                    "candidate_count": len(fallback_values),
                    "linear_consensus_count": len(fallback_selected),
                    "reason": fallback_reason,
                },
            }
    # V6.1-T3: only after the normal band and T65 upward widening fail,
    # inspect a bounded band below the plot. OCR polygons themselves are
    # image-bounded; their greatest observed Y coordinate provides a safe
    # conservative image-bottom cap when the caller does not supply dimensions.
    if (
        not selected_x
        and margin_fraction is None
        and x_diagnostics.get("status") == "NO_ROBUST_LINEAR_CONSENSUS"
    ):
        downward_lower = y1
        downward_limit = y1 + max(64.0, (y1 - y0) * 0.75)
        observed_bottoms = []
        for row in ocr_rows:
            for point in row.get("polygon") or []:
                try:
                    observed_bottoms.append(float(point[1]))
                except (TypeError, ValueError, IndexError):
                    continue
        if observed_bottoms:
            downward_limit = min(downward_limit, max(observed_bottoms))

        downward_candidates = []
        if downward_lower <= downward_limit:
            for row in ocr_rows:
                confidence = float(row.get("confidence", 0.0) or 0.0)
                text = str(row.get("text", "")).strip()
                value = _parse_numeric(text)
                center = _box_center(row.get("polygon"))
                if center is None:
                    continue
                cx, cy = center
                if not (
                    x0 - margin_x <= cx <= x1 + margin_x
                    and downward_lower <= cy <= downward_limit
                ):
                    continue

                split_items = _split_horizontal_numeric_ocr_row(
                    text, row.get("polygon"), confidence,
                )
                if split_items:
                    for split_item in split_items:
                        split_x = float(split_item["pixel_x"])
                        if x0 - margin_x <= split_x <= x1 + margin_x:
                            downward_candidates.append({
                                "pixel": split_x,
                                "value": float(split_item["value"]),
                                "evidence": split_item,
                            })
                elif value is not None:
                    evidence = {
                        "text": text,
                        "value": value,
                        "pixel_x": cx,
                        "pixel_y": cy,
                        "confidence": confidence,
                        "polygon": row.get("polygon"),
                    }
                    downward_candidates.append({
                        "pixel": cx,
                        "value": value,
                        "evidence": evidence,
                    })

        downward_values = normalize(downward_candidates)
        downward_values, downward_duplicate_diagnostics = (
            _disambiguate_duplicate_x_values(
                downward_values, y_left_values
            )
        )

        row_tolerance = max(8.0, (y1 - y0) * 0.04)
        ordered_downward = sorted(
            downward_values,
            key=lambda item: float(
                (item.get("evidence") or {}).get("pixel_y", float("inf"))
            ),
        )
        downward_rows = []
        for item in ordered_downward:
            evidence = item.get("evidence") or {}
            row_y = evidence.get("pixel_y", evidence.get("center_y_pdf"))
            if row_y is None:
                continue
            row_y = float(row_y)
            group = next(
                (
                    candidate for candidate in downward_rows
                    if abs(row_y - candidate["anchor_y"]) <= row_tolerance
                ),
                None,
            )
            if group is None:
                group = {"anchor_y": row_y, "items": []}
                downward_rows.append(group)
            group["items"].append(item)

        downward_rows.sort(key=lambda group: group["anchor_y"])
        downward_reason = "NO_NUMERIC_CANDIDATES"
        downward_selected = []
        downward_fit_diagnostics = None
        downward_reset_diagnostics = None
        downward_row_y = None
        for group in downward_rows:
            row_values, _ = _select_horizontal_tick_row(
                group["items"],
                plot_width=x1 - x0,
                plot_height=y1 - y0,
                min_confidence=min_confidence,
            )
            row_values, reset_diagnostics = _guard_monotonic_reset_segments(
                row_values,
                x_min=x0 - margin_x,
                x_max=x1 + margin_x,
                plot_width=x1 - x0,
            )
            downward_reset_diagnostics = reset_diagnostics
            row_aligned = _horizontal_row_aligned(
                row_values,
                plot_width=x1 - x0,
                plot_height=y1 - y0,
                min_confidence=min_confidence,
            )
            if not row_aligned:
                downward_reason = "NO_HORIZONTAL_ROW_ALIGNMENT"
                continue

            row_selected, row_diagnostics = _robust_monotonic_subset(
                row_values,
                min_confidence=min_confidence,
                axis_span_pixels=x1 - x0,
                spine_pixel=y1,
                expected_value_range=expected_x_range,
            )
            fit = row_diagnostics.get("fit") or {}
            residual_tolerance = row_diagnostics.get("residual_tolerance")
            strict_increase = (
                len(row_selected) >= 3
                and all(
                    float(right["value"]) > float(left["value"])
                    for left, right in zip(row_selected, row_selected[1:])
                )
            )
            coordinates_in_range = all(
                x0 - margin_x <= float(item["pixel"]) <= x1 + margin_x
                for item in row_selected
            )
            try:
                rmse_ok = (
                    residual_tolerance is not None
                    and float(fit["rmse"]) <= float(residual_tolerance)
                    and float(fit["max_abs_residual"])
                    <= float(residual_tolerance)
                )
            except (KeyError, TypeError, ValueError, OverflowError):
                rmse_ok = False

            if len(row_selected) < 3:
                downward_reason = "FEWER_THAN_THREE_LINEAR_ANCHORS"
                continue
            if not strict_increase:
                downward_reason = "X_VALUES_NOT_STRICTLY_INCREASING"
                continue
            if not coordinates_in_range:
                downward_reason = "X_COORDINATE_OUTSIDE_PLOT_MARGIN"
                continue
            if row_diagnostics.get("status") != "ROBUST_LINEAR_CONSENSUS_SELECTED":
                downward_reason = row_diagnostics.get(
                    "status", "NO_ROBUST_LINEAR_CONSENSUS"
                )
                continue
            if not rmse_ok:
                downward_reason = "FIT_RESIDUAL_EXCEEDS_ROBUST_THRESHOLD"
                continue
            if reset_diagnostics.get("applied") and not reset_diagnostics.get(
                "accepted"
            ):
                downward_reason = reset_diagnostics.get(
                    "reason", "MONOTONIC_RESET_REJECTED"
                )
                continue

            # Rows are ordered by distance from the plot bottom, so the first
            # valid consensus is the nearest usable X tick row.
            downward_selected = row_selected
            downward_fit_diagnostics = row_diagnostics
            downward_reset_diagnostics = reset_diagnostics
            downward_row_y = group["anchor_y"]
            downward_values = row_values
            downward_reason = "SELECTED_NEAREST_VALID_ROW"
            break

        downward_accepted = len(downward_selected) >= 3
        downward_diagnostics = {
            "applied": True,
            "accepted": downward_accepted,
            "lower_y": downward_lower,
            "upper_y": downward_limit,
            "candidate_count": len(downward_candidates),
            "row_count": len(downward_rows),
            "selected_count": len(downward_selected),
            "selected_row_y": downward_row_y,
            "reason": downward_reason,
            "duplicate_disambiguation": downward_duplicate_diagnostics,
            "monotonic_reset_guard": downward_reset_diagnostics,
            "fit": downward_fit_diagnostics,
        }
        if downward_accepted:
            selected_x = downward_selected
            x_values = downward_values
            x_row_aligned = True
            x_duplicate_diagnostics = downward_duplicate_diagnostics
            x_reset_guard_diagnostics = downward_reset_diagnostics or {}
            x_diagnostics = {
                **downward_fit_diagnostics,
                "status": "ROBUST_LINEAR_CONSENSUS_SELECTED",
                "selected_count": len(selected_x),
                "monotonic_reset_guard": x_reset_guard_diagnostics,
                "downward_band_fallback": downward_diagnostics,
            }
        else:
            x_diagnostics = {
                **x_diagnostics,
                "status": "NO_ROBUST_LINEAR_CONSENSUS",
                "selected_count": 0,
                "monotonic_reset_guard": x_reset_guard_diagnostics,
                "downward_band_fallback": downward_diagnostics,
            }

    selected_left, left_diagnostics = _robust_monotonic_subset(
        y_left,
        min_confidence=min_confidence,
        axis_span_pixels=y1 - y0,
        spine_pixel=x0,
        expected_value_range=expected_y_range,
    )
    selected_right, right_diagnostics = _robust_monotonic_subset(
        y_right,
        min_confidence=min_confidence,
        axis_span_pixels=y1 - y0,
        spine_pixel=x1,
        expected_value_range=expected_y_range,
    )

    x_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_x
    ]
    y_left_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_left
    ]
    y_right_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_right
    ]

    return {
        "x_anchors": x_anchors,
        "y_left_anchors": y_left_anchors,
        "y_right_anchors": y_right_anchors,
        "x_evidence": [item["evidence"] for item in selected_x],
        "y_left_evidence": [item["evidence"] for item in selected_left],
        "y_right_evidence": [item["evidence"] for item in selected_right],
        "status": "NUMERIC_TICKS_CANDIDATES_FOUND" if x_anchors or y_left_anchors or y_right_anchors
                  else "NO_CONFIDENT_NUMERIC_TICKS",
        "min_confidence": min_confidence,
        "diagnostics": {
            "x": {**x_diagnostics, "horizontal_row_aligned": x_row_aligned, "shared_origin_disambiguation": x_duplicate_diagnostics},
            "y_left": {
                **left_diagnostics,
                "vertical_column_aligned": y_left_column,
                "column_selection": left_column_diagnostics,
            },
            "y_right": {
                **right_diagnostics,
                "vertical_column_aligned": y_right_column,
                "column_selection": right_column_diagnostics,
            },
        },
        "provisional": True,
    }



def _merge_native_numeric_glyph_objects(objects: list[dict]) -> list[dict]:
    """Join adjacent one-character numeric PDF glyphs into complete labels."""
    numeric_glyphs = []
    for object_position, obj in enumerate(objects):
        if not isinstance(obj, dict) or obj.get("object_type") != "TEXT":
            continue
        text = str(obj.get("text", "")).strip()
        bounds = obj.get("bounds_pdf")
        if (
            len(text) != 1
            or not re.fullmatch(r"[0-9.+−–-]", text)
            or not isinstance(bounds, (list, tuple))
            or len(bounds) != 4
        ):
            continue
        try:
            left, bottom, right, top = [float(value) for value in bounds]
            font_size = float(obj.get("font_size") or 0.0)
        except (TypeError, ValueError, OverflowError):
            continue
        if not all(math.isfinite(value) for value in (left, bottom, right, top)):
            continue
        if right <= left or top <= bottom:
            continue
        numeric_glyphs.append({
            "object_position": object_position,
            "object": obj,
            "text": text,
            "left": left,
            "right": right,
            "bottom": bottom,
            "top": top,
            "font_size": font_size if font_size > 0 else top - bottom,
        })

    if len(numeric_glyphs) < 2:
        return list(objects)

    rows = []
    for glyph in sorted(
        numeric_glyphs, key=lambda item: (item["bottom"], item["left"])
    ):
        row = next(
            (
                candidate for candidate in rows
                if abs(glyph["bottom"] - candidate["baseline"])
                <= candidate["baseline_tolerance"]
            ),
            None,
        )
        if row is None:
            row = {
                "baseline": glyph["bottom"],
                "baseline_tolerance": max(
                    0.75, min(2.0, glyph["font_size"] * 0.25)
                ),
                "glyphs": [],
            }
            rows.append(row)
        row["glyphs"].append(glyph)

    replacements = {}
    consumed = set()

    def save_chain(chain):
        if len(chain) < 2:
            return
        first = chain[0]
        bounds = [
            min(item["left"] for item in chain),
            min(item["bottom"] for item in chain),
            max(item["right"] for item in chain),
            max(item["top"] for item in chain),
        ]
        merged = dict(first["object"])
        merged.update({
            "text": "".join(item["text"] for item in chain),
            "bounds_pdf": bounds,
            "merged_numeric_glyphs": True,
            "merged_from_object_indices": [
                item["object"].get("object_index", item["object_position"])
                for item in chain
            ],
        })
        replacements[first["object_position"]] = merged
        consumed.update(item["object_position"] for item in chain[1:])

    for row in rows:
        ordered = sorted(row["glyphs"], key=lambda item: item["left"])
        chain = []
        for glyph in ordered:
            if not chain:
                chain = [glyph]
                continue
            previous = chain[-1]
            font_size = max(previous["font_size"], glyph["font_size"])
            gap = glyph["left"] - previous["right"]
            maximum_gap = max(1.0, min(3.0, font_size * 0.35))
            overlap_tolerance = max(0.5, font_size * 0.10)
            if -overlap_tolerance <= gap <= maximum_gap:
                chain.append(glyph)
            else:
                save_chain(chain)
                chain = [glyph]
        save_chain(chain)

    if not replacements:
        return list(objects)

    merged_objects = []
    for position, obj in enumerate(objects):
        if position in replacements:
            merged_objects.append(replacements[position])
        elif position not in consumed:
            merged_objects.append(obj)
    return merged_objects


def extract_native_numeric_axis_anchors(
    native_page: dict,
    plot_bbox_pdf: tuple[float, float, float, float],
    crop_mapping: dict,
    *,
    margin_fraction: float | None = None,
    y_axis_margin_fraction: float = 0.36,
    x_axis_margin_fraction: float = 0.22,
    min_margin_pdf_points: float = 4.0,
    expected_x_range: tuple[float, float] | None = None,
    expected_y_range: tuple[float, float] | None = None,
) -> dict:
    """Read numeric tick labels directly from PDF text objects without OCR.

    The axis-specific fractions separate the horizontal Y-tick gutter from the
    vertical X-tick search band. Explicit legacy ``margin_fraction`` applies
    to both bands for compatibility.
    """
    x0, y0, x1, y1 = [float(value) for value in plot_bbox_pdf]
    if x1 <= x0 or y1 <= y0:
        raise ValueError("plot_bbox_pdf must have positive width and height")
    if margin_fraction is not None:
        y_axis_margin_fraction = float(margin_fraction)
        x_axis_margin_fraction = float(margin_fraction)
    margin_x = max(min_margin_pdf_points, (x1 - x0) * y_axis_margin_fraction)
    margin_y = max(min_margin_pdf_points, (y1 - y0) * x_axis_margin_fraction)
    crop_left = float(crop_mapping["crop_left_pdf"])
    crop_top = float(crop_mapping["crop_top_pdf"])
    render_scale = float(crop_mapping["render_scale"])
    if render_scale <= 0:
        raise ValueError("crop_mapping render_scale must be positive")

    x_candidates = []
    y_left_candidates = []
    y_right_candidates = []
    native_objects = _merge_native_numeric_glyph_objects(
        native_page.get("objects", [])
    )
    for obj in native_objects:
        if obj.get("object_type") != "TEXT":
            continue
        value = _parse_numeric(str(obj.get("text", "")))
        bounds = obj.get("bounds_pdf")
        if value is None or not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
            continue
        left, bottom, right, top = [float(item) for item in bounds]
        cx = (left + right) / 2
        cy = (bottom + top) / 2
        evidence = {
            "object_index": obj.get("object_index"),
            "text": str(obj.get("text", "")),
            "value": value,
            "bounds_pdf": list(bounds),
            "center_x_pdf": cx,
            "center_y_pdf": cy,
            "pixel_x": (cx - crop_left) * render_scale,
            "pixel_y": (crop_top - cy) * render_scale,
            "font_size_pdf": obj.get("font_size"),
            "font_name": obj.get("font_name"),
            "merged_numeric_glyphs": bool(obj.get("merged_numeric_glyphs")),
            "merged_from_object_indices": obj.get(
                "merged_from_object_indices", []
            ),
        }
        if x0 <= cx <= x1 and y0 - margin_y <= cy < y0:
            x_candidates.append({
                "pixel": (cx - crop_left) * render_scale,
                "value": value, "evidence": evidence,
            })
        elif x0 - margin_x <= cx <= x0 + margin_x and y0 <= cy <= y1:
            evidence["center_x_pdf"] = cx
            y_left_candidates.append({
                "pixel": (crop_top - cy) * render_scale,
                "value": value, "evidence": evidence,
            })
        elif x1 - margin_x <= cx <= x1 + margin_x and y0 <= cy <= y1:
            evidence["center_x_pdf"] = cx
            y_right_candidates.append({
                "pixel": (crop_top - cy) * render_scale,
                "value": value, "evidence": evidence,
            })

    def normalize(items):
        by_pixel = {}
        for item in items:
            key = round(item["pixel"], 1)
            current = by_pixel.get(key)
            if current is None:
                by_pixel[key] = item
            else:
                current_text_len = len(current["evidence"]["text"])
                new_text_len = len(item["evidence"]["text"])
                if new_text_len > current_text_len:
                    by_pixel[key] = item
        return sorted(by_pixel.values(), key=lambda item: item["pixel"])

    x_values = normalize(x_candidates)
    y_left_values = normalize(y_left_candidates)
    y_right_values = normalize(y_right_candidates)
    x_values, x_duplicate_diagnostics = _disambiguate_duplicate_x_values(
        x_values, y_left_values
    )
    x_row_aligned = _horizontal_row_aligned(
        x_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=0.0,
    )
    if not x_row_aligned:
        x_values = []
    legacy_margin_pdf = max(
        min_margin_pdf_points, (x1 - x0) * 0.25
    )
    left_legacy_candidate_count = sum(
        x0 - legacy_margin_pdf
        <= float((item.get("evidence") or {}).get("center_x_pdf", float("inf")))
        <= x0 + legacy_margin_pdf
        for item in y_left_values
    )
    right_legacy_candidate_count = sum(
        x1 - legacy_margin_pdf
        <= float((item.get("evidence") or {}).get("center_x_pdf", float("-inf")))
        <= x1 + legacy_margin_pdf
        for item in y_right_values
    )
    y_left, left_column_diagnostics = _select_vertical_column(
        y_left_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=0.0,
        diagnostic_input_count=left_legacy_candidate_count,
    )
    y_right, right_column_diagnostics = _select_vertical_column(
        y_right_values, plot_width=x1 - x0, plot_height=y1 - y0,
        min_confidence=0.0,
        diagnostic_input_count=right_legacy_candidate_count,
    )
    y_left_column = bool(y_left)
    y_right_column = bool(y_right)
    selected_x, x_diagnostics = _robust_monotonic_subset(
        x_values,
        min_confidence=0.0,
        axis_span_pixels=(x1 - x0) * render_scale,
        spine_pixel=(crop_top - y0) * render_scale,
        expected_value_range=expected_x_range,
    )
    selected_left, left_diagnostics = _robust_monotonic_subset(
        y_left,
        min_confidence=0.0,
        axis_span_pixels=(y1 - y0) * render_scale,
        spine_pixel=(x0 - crop_left) * render_scale,
        expected_value_range=expected_y_range,
    )
    selected_right, right_diagnostics = _robust_monotonic_subset(
        y_right,
        min_confidence=0.0,
        axis_span_pixels=(y1 - y0) * render_scale,
        spine_pixel=(x1 - crop_left) * render_scale,
        expected_value_range=expected_y_range,
    )
    x_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_x
    ]
    y_left_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_left
    ]
    y_right_anchors = [
        {"pixel": item["pixel"], "value": item["value"]} for item in selected_right
    ]
    return {
        "x_anchors": x_anchors,
        "y_left_anchors": y_left_anchors,
        "y_right_anchors": y_right_anchors,
        "x_evidence": [item["evidence"] for item in selected_x],
        "y_left_evidence": [item["evidence"] for item in selected_left],
        "y_right_evidence": [item["evidence"] for item in selected_right],
        "status": "NATIVE_NUMERIC_TICKS_FOUND" if x_anchors or y_left_anchors or y_right_anchors
                  else "NO_NATIVE_NUMERIC_TICKS",
        "source": "PDF_NATIVE_TEXT",
        "diagnostics": {
            "x": {**x_diagnostics, "horizontal_row_aligned": x_row_aligned, "shared_origin_disambiguation": x_duplicate_diagnostics},
            "y_left": {
                **left_diagnostics,
                "vertical_column_aligned": y_left_column,
                "column_selection": left_column_diagnostics,
            },
            "y_right": {
                **right_diagnostics,
                "vertical_column_aligned": y_right_column,
                "column_selection": right_column_diagnostics,
            },
        },
        "provisional": True,
    }

def _label_candidate(row: dict, plot_box: tuple[float, float, float, float]) -> dict | None:
    text = " ".join(str(row.get("text", "")).replace("\n", " ").split())
    if not text or not re.search(r"[A-Za-zΑ-Ωα-ω]", text):
        return None
    try:
        confidence = float(row.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError, OverflowError):
        return None
    center = _box_center(row.get("polygon"))
    if center is None or not math.isfinite(confidence):
        return None
    return {
        "text": text,
        "confidence": confidence,
        "center_x": center[0],
        "center_y": center[1],
        "polygon": row.get("polygon"),
    }


def extract_axis_labels(
    ocr_rows: list[dict],
    plot_box: tuple[float, float, float, float],
    *,
    min_confidence: float = 0.55,
    margin_fraction: float = 0.65,
    min_margin_pixels: float = 18.0,
) -> dict:
    """Identify axis-label candidates by OCR text position relative to a plot box.

    This is deliberately conservative and returns evidence/candidates rather
    than asserting scientific semantics. Tick numbers are excluded.
    """
    x0, y0, x1, y1 = [float(value) for value in plot_box]
    if x1 <= x0 or y1 <= y0:
        raise ValueError("plot_box must have positive width and height")
    margin_x = max(min_margin_pixels, (x1 - x0) * margin_fraction)
    margin_y = max(min_margin_pixels, (y1 - y0) * margin_fraction)
    candidates = {"x": [], "y_left": [], "y_right": []}

    for row in ocr_rows:
        item = _label_candidate(row, (x0, y0, x1, y1))
        if item is None or item["confidence"] < min_confidence:
            continue
        cx, cy = item["center_x"], item["center_y"]
        if x0 <= cx <= x1 and y1 < cy <= y1 + margin_y:
            horizontal_center = 1.0 - min(1.0, abs(cx - (x0 + x1) / 2) / max(1.0, (x1 - x0) / 2))
            distance = (cy - y1) / max(1.0, margin_y)
            item["score"] = 0.55 * item["confidence"] + 0.30 * horizontal_center + 0.15 * (1.0 - distance)
            candidates["x"].append(item)
        elif x0 - margin_x <= cx < x0 and y0 <= cy <= y1:
            distance = (x0 - cx) / max(1.0, margin_x)
            item["score"] = 0.75 * item["confidence"] + 0.25 * (1.0 - distance)
            candidates["y_left"].append(item)
        elif x1 < cx <= x1 + margin_x and y0 <= cy <= y1:
            distance = (cx - x1) / max(1.0, margin_x)
            item["score"] = 0.75 * item["confidence"] + 0.25 * (1.0 - distance)
            candidates["y_right"].append(item)

    for values in candidates.values():
        values.sort(key=lambda item: (-item["score"], -len(item["text"]), item["center_y"]))

    selected = {
        key: values[0] if values else None
        for key, values in candidates.items()
    }
    return {
        "x_label": selected["x"]["text"] if selected["x"] else None,
        "y_left_label": selected["y_left"]["text"] if selected["y_left"] else None,
        "y_right_label": selected["y_right"]["text"] if selected["y_right"] else None,
        "selected": selected,
        "candidates": candidates,
        "status": "AXIS_LABEL_CANDIDATES_FOUND" if any(selected.values()) else "NO_AXIS_LABELS_FOUND",
        "min_confidence": min_confidence,
        "provisional": True,
    }


def split_axis_label_unit(label: str | None) -> tuple[str | None, str | None]:
    """Split an explicitly written trailing axis unit without guessing."""
    if not isinstance(label, str) or not label.strip():
        return None, None
    value = " ".join(label.strip().split())

    bracket_match = re.match(
        r"^(.*?)\s*[\(\[]\s*([^\)\]]{1,48})\s*[\)\]]\s*$",
        value,
    )
    if bracket_match and bracket_match.group(1).strip():
        unit = bracket_match.group(2).strip()
        if re.search(r"[A-Za-z%µμΩ°]", unit):
            return bracket_match.group(1).strip(), unit

    # A spaced slash is an explicit unit separator. The no-space form is
    # accepted only for a terminal percent sign (e.g. "Efficiency/%"), so
    # chemical/sample names and ordinary slash-separated phrases stay intact.
    slash_match = re.match(
        r"^(?P<label>.+?)\s+/\s*(?P<unit>[^/]{1,48})$",
        value,
    )
    if slash_match is None:
        slash_match = re.match(
            r"^(?P<label>.+?)/(?P<unit>%)$",
            value,
        )
    if slash_match and slash_match.group("label").strip():
        unit = slash_match.group("unit").strip()
        if re.search(r"[A-Za-z%µμΩ°]", unit):
            return slash_match.group("label").strip(), unit
    return value, None

