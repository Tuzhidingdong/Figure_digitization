from __future__ import annotations

import csv
import itertools
import json
import shutil
import statistics
from pathlib import Path
from typing import Any

from .legend_mask import apply_legend_exclusion_boxes, detect_inplot_legend_exclusion

_TRACK_STATUS_SEMANTICS = {
    "CANDIDATE_REVIEW": (
        "Eligible for human review; not accepted as a scientific measurement."
    ),
    "UNRESOLVED_FRAGMENT_PATH": (
        "Retained evidence whose association or classification is unresolved; not rejected."
    ),
    "REJECTED_WEAK_PATH": (
        "Insufficiently supported evidence excluded from human review."
    ),
}


def _track_status_counts(tracks: list[dict[str, Any]]) -> dict[str, int]:
    """Count tracks only when every authoritative status is declared."""
    declared = ", ".join(sorted(_TRACK_STATUS_SEMANTICS))
    for track in tracks:
        status = track["status"]
        if not isinstance(status, str) or status not in _TRACK_STATUS_SEMANTICS:
            raise ValueError(
                f"Undeclared track status {status!r} for track "
                f"{track.get('track_id', '<missing>')!r}; expected one of: {declared}"
            )

    counts = {status: 0 for status in _TRACK_STATUS_SEMANTICS}
    for track in tracks:
        counts[track["status"]] += 1
    return counts


def _track_status_summary(tracks: list[dict[str, Any]]) -> dict[str, Any]:
    """Build all status indexes and counts from authoritative track records."""
    counts = _track_status_counts(tracks)
    return {
        "non_review_candidate_track_ids": [
            track["track_id"] for track in tracks
            if track["status"] != "CANDIDATE_REVIEW"
        ],
        "candidate_review_track_ids": [
            track["track_id"] for track in tracks
            if track["status"] == "CANDIDATE_REVIEW"
        ],
        "rejected_candidate_track_ids": [
            track["track_id"] for track in tracks
            if track["status"] == "REJECTED_WEAK_PATH"
        ],
        "unresolved_fragment_track_ids": [
            track["track_id"] for track in tracks
            if track["status"] == "UNRESOLVED_FRAGMENT_PATH"
        ],
        "track_status_counts": counts,
        "track_status_semantics": dict(_TRACK_STATUS_SEMANTICS),
    }



def _box(width: int, height: int, values: tuple[float, float, float, float]):
    values = [float(v) for v in values]
    if max(abs(v) for v in values) <= 1.01:
        values[0] *= width
        values[2] *= width
        values[1] *= height
        values[3] *= height
    x0, y0, x1, y1 = (round(v) for v in values)
    return max(0, x0), max(0, y0), min(width, x1), min(height, y1)


def _mask(pixels, threshold: float, edge_fraction: float):
    import numpy as np
    background = np.percentile(pixels.reshape(-1, 3).astype(float), 92, axis=0)
    contrast = np.sqrt(np.mean((pixels.astype(float) - background) ** 2, axis=2))
    mask = contrast >= threshold
    h, w = mask.shape
    edge = max(1, round(min(h, w) * edge_fraction))
    mask[:edge] = False
    mask[-edge:] = False
    mask[:, :edge] = False
    mask[:, -edge:] = False
    return background, contrast, mask


def _srgb_to_lab_lstar_chroma(rgb: list[int] | tuple[int, ...]) -> tuple[float, float]:
    """Return CIELAB L* and chroma for an sRGB pixel using the D65 white point."""
    import math

    linear = []
    for value in rgb:
        channel = float(value) / 255.0
        linear.append(
            channel / 12.92 if channel <= 0.04045
            else ((channel + 0.055) / 1.055) ** 2.4
        )
    red, green, blue = linear
    x = (0.4124564 * red + 0.3575761 * green + 0.1804375 * blue) / 0.95047
    y = 0.2126729 * red + 0.7151522 * green + 0.0721750 * blue
    z = (0.0193339 * red + 0.1191920 * green + 0.9503041 * blue) / 1.08883
    delta = 6.0 / 29.0

    def transfer(value: float) -> float:
        if value > delta ** 3:
            return value ** (1.0 / 3.0)
        return value / (3.0 * delta * delta) + 4.0 / 29.0

    fx, fy, fz = transfer(x), transfer(y), transfer(z)
    lightness = 116.0 * fy - 16.0
    a_star = 500.0 * (fx - fy)
    b_star = 200.0 * (fy - fz)
    return lightness, math.hypot(a_star, b_star)


def _achromatic_transition_penalty(
    previous: dict,
    current: dict,
    *,
    max_lstar_step: float,
    luminance_penalty: float,
) -> tuple[float | None, str | None]:
    """Return a continuous L* cost, or fail closed at a layer/ambiguity boundary."""
    if previous.get("_luminance_ambiguous") or current.get("_luminance_ambiguous"):
        return None, "AMBIGUOUS_LUMINANCE"
    if not previous.get("_achromatic") or not current.get("_achromatic"):
        return 0.0, None
    difference = abs(float(previous["_lstar"]) - float(current["_lstar"]))
    if difference > max_lstar_step:
        # A diagonal stroke can shift its sampled dark-core pixels between
        # columns as the raster phase changes. Permit a small, bounded extra
        # step only when both runs independently show a single-core AA profile.
        # Bimodal or otherwise ambiguous contact runs never receive this allowance.
        aa_core_step_allowance = max(
            8.0, min(12.0, float(max_lstar_step) * 0.5)
        )
        both_unimodal_aa = (
            previous.get("_lstar_unimodal_aa") is True
            and current.get("_lstar_unimodal_aa") is True
        )
        if (
            not both_unimodal_aa
            or difference > max_lstar_step + aa_core_step_allowance
        ):
            return None, "ACHROMATIC_LAYER_MISMATCH"
    return luminance_penalty * difference / 100.0, None


def _achromatic_luminance_profile_summary(
    profile: list[float], *, ambiguity_spread: float
) -> tuple[list[float], float, float, bool, bool]:
    """Separate a single dark core with AA shoulders from gray-layer contact.

    The ambiguity decision and the AA signature are independent: low-spread
    profiles can still have genuine two-sided antialiasing shoulders, while
    split cores and non-monotonic interiors remain conservative refusals.
    """
    import numpy as np

    values = [float(value) for value in profile]
    if not values:
        return [], 0.0, 0.0, False, False

    spread = (
        float(np.percentile(values, 90) - np.percentile(values, 10))
        if len(values) >= 3 else 0.0
    )
    adjacent_step = max(
        (abs(right - left) for left, right in itertools.pairwise(values)),
        default=0.0,
    )
    minimum = min(values)
    # Rasterized diagonal cores can fluctuate by several L* between
    # adjacent source pixels even when they belong to the same dark mode.
    core_tolerance = max(8.0, min(12.0, ambiguity_spread * 0.8))
    core_indices = [
        index for index, value in enumerate(values)
        if value <= minimum + core_tolerance
    ]
    core = [values[index] for index in core_indices]
    if len(values) < 3:
        return core or values, spread, adjacent_step, False, False

    core_start, core_end = core_indices[0], core_indices[-1]
    core_is_contiguous = len(core_indices) == core_end - core_start + 1
    if not core_is_contiguous:
        return (
            core or values, spread, adjacent_step,
            spread >= ambiguity_spread, False,
        )

    left = values[:core_start]
    right = values[core_end + 1:]
    monotonic_tolerance = 3.0
    left_is_edge_ramp = all(
        left[index] >= left[index + 1] - monotonic_tolerance
        for index in range(len(left) - 1)
    )
    right_is_edge_ramp = all(
        right[index + 1] >= right[index] - monotonic_tolerance
        for index in range(len(right) - 1)
    )
    if not left_is_edge_ramp or not right_is_edge_ramp:
        return (
            core, spread, adjacent_step,
            spread >= ambiguity_spread, False,
        )

    def raised_edge_plateau(tail: list[float]) -> tuple[int, float] | None:
        """Return a multi-pixel, near-level second mode in an edge shoulder."""
        best: tuple[int, float] | None = None
        group: list[float] = []

        def consider(candidate: list[float]) -> None:
            nonlocal best
            if (
                len(candidate) >= 2
                and min(candidate) >= minimum + ambiguity_spread
                and (best is None or len(candidate) > best[0])
            ):
                best = (len(candidate), float(np.median(candidate)))

        for value in tail:
            if value < minimum + ambiguity_spread:
                consider(group)
                group = []
            elif group and abs(value - group[-1]) > 4.0:
                consider(group)
                group = [value]
            else:
                group.append(value)
        consider(group)
        return best

    left_plateau = raised_edge_plateau(left)
    right_plateau = raised_edge_plateau(right)
    asymmetric_plateau = (left_plateau is None) != (right_plateau is None)
    symmetric_plateaus = True
    if left_plateau and right_plateau:
        symmetric_plateaus = (
            abs(left_plateau[0] - right_plateau[0]) <= 1
            and abs(left_plateau[1] - right_plateau[1])
            <= max(8.0, ambiguity_spread * 0.5)
        )
    plateau_ambiguous = asymmetric_plateau or not symmetric_plateaus
    if plateau_ambiguous:
        return core, spread, adjacent_step, spread >= ambiguity_spread, False

    # AA signature requires a contiguous dark core and non-empty, monotonic
    # shoulders on both sides. This remains useful below the ambiguity spread
    # threshold, where an edge profile can be low-contrast but still unimodal.
    shoulder_floor = max(3.0, ambiguity_spread * 0.2)
    two_sided_aa_shoulders = bool(
        left and right
        and max(left) - min(core) >= shoulder_floor
        and max(right) - min(core) >= shoulder_floor
    )
    return core, spread, adjacent_step, False, two_sided_aa_shoulders


def _column_nodes(
    pixels, contrast, mask, x0: int, y0: int, max_runs: int, max_height: int,
    *, achromatic_chroma_threshold: float = 12.0,
    achromatic_ambiguity_spread: float = 16.0,
):
    import numpy as np

    nodes: list[dict[str, Any]] = []
    for local_x in range(mask.shape[1]):
        rows = np.flatnonzero(mask[:, local_x])
        if not rows.size:
            continue
        splits = np.flatnonzero(np.diff(rows) > 1) + 1
        column = []
        for run in np.split(rows, splits):
            if run.size > max_height:
                continue
            values = contrast[run, local_x]
            peak = int(np.argmax(values))
            y = int(run[peak])
            width = int(run.size)
            mean_score = float(np.mean(values))
            reward = (
                0.30 + min(1.50, mean_score / 42.0)
                + min(0.18, 0.06 * (width - 1))
                - max(0, width - 5) * 0.10
            )
            if reward <= 0:
                continue

            rgb = [int(value) for value in pixels[y, local_x]]
            _, chroma = _srgb_to_lab_lstar_chroma(rgb)
            profile_lstar = [
                _srgb_to_lab_lstar_chroma(pixels[int(row), local_x])[0]
                for row in run
            ]
            (
                core_lstar, lstar_spread, lstar_adjacent_step,
                profile_ambiguous, profile_unimodal_aa,
            ) = _achromatic_luminance_profile_summary(
                profile_lstar,
                ambiguity_spread=achromatic_ambiguity_spread,
            )
            # Use the robust dark-core median for inter-column layer continuity.
            # Keep the detected source pixel coordinate and RGB unchanged.
            lightness = float(np.median(core_lstar)) if core_lstar else (
                _srgb_to_lab_lstar_chroma(rgb)[0]
            )
            achromatic = chroma <= achromatic_chroma_threshold
            luminance_ambiguous = achromatic and profile_ambiguous
            column.append({
                "x": local_x + x0, "y": y + y0, "width": width,
                "rgb": rgb, "contrast": mean_score,
                "peak_contrast": float(values[peak]), "reward": reward,
                "_lstar": lightness, "_lab_chroma": chroma,
                "_achromatic": achromatic, "_lstar_spread": lstar_spread,
                "_lstar_adjacent_step": lstar_adjacent_step,
                "_lstar_unimodal_aa": bool(
                    achromatic and profile_unimodal_aa and not profile_ambiguous
                ),
                "_luminance_ambiguous": luminance_ambiguous,
            })
        column.sort(key=lambda node: (-node["reward"], node["y"], node["width"]))
        nodes.extend(column[:max_runs])
    return nodes


def _best_path(
    nodes: list[dict], *, max_gap: int, max_slope: float,
    slope_step: float, max_slope_change: float, curve_cost: float,
    gap_cost: float, color_cost: float, width_cost: float, start_cost: float,
    achromatic_max_lstar_step: float = 24.0,
    achromatic_lstar_penalty: float = 3.5,
):
    import math
    from bisect import bisect_left

    import numpy as np
    if not nodes:
        return [], 0.0
    nodes = sorted(nodes, key=lambda n: (n["x"], n["y"]))
    xs = [int(n["x"]) for n in nodes]
    slopes = np.arange(-max_slope, max_slope + slope_step * 0.5, slope_step)
    count = int(slopes.size)
    none = count
    scores = np.full((len(nodes), count + 1), -np.inf)
    prev_node = np.full((len(nodes), count + 1), -1, dtype=np.int32)
    prev_state = np.full((len(nodes), count + 1), -1, dtype=np.int16)
    for i, current in enumerate(nodes):
        scores[i, none] = current["reward"] - start_cost
        first = bisect_left(xs, current["x"] - max_gap - 1, 0, i)
        for j in range(first, i):
            previous = nodes[j]
            dx = current["x"] - previous["x"]
            if dx < 1 or dx > max_gap + 1:
                continue
            slope = (current["y"] - previous["y"]) / dx
            if abs(slope) > max_slope:
                continue
            si = max(0, min(count - 1, round((slope - slopes[0]) / slope_step)))
            qs = float(slopes[si])
            if abs(slope - qs) > slope_step * 0.75:
                continue
            color_delta = math.sqrt(sum(
                (current["rgb"][k] - previous["rgb"][k]) ** 2 for k in range(3)
            ) / 3) / 255
            width_delta = abs(current["width"] - previous["width"]) / max(
                1, current["width"], previous["width"]
            )
            luminance_cost, refusal = _achromatic_transition_penalty(
                previous, current,
                max_lstar_step=achromatic_max_lstar_step,
                luminance_penalty=achromatic_lstar_penalty,
            )
            if refusal is not None:
                continue
            base = (
                gap_cost * (dx - 1) + color_cost * color_delta
                + width_cost * width_delta + float(luminance_cost or 0.0)
            )
            transition = curve_cost * np.abs(slopes - qs)
            valid = np.abs(slopes - qs) <= max_slope_change
            candidates = np.where(valid, scores[j, :count] - transition, -np.inf)
            state = int(np.argmax(candidates))
            value = float(candidates[state])
            if scores[j, none] > value:
                state, value = none, float(scores[j, none])
            candidate = value - base + current["reward"]
            if candidate > scores[i, si]:
                scores[i, si] = candidate
                prev_node[i, si] = j
                prev_state[i, si] = state
    end_node, end_state = np.unravel_index(int(np.argmax(scores)), scores.shape)
    best_score = float(scores[end_node, end_state])
    indices, seen = [], set()
    i, state = int(end_node), int(end_state)
    while i >= 0 and (i, state) not in seen:
        seen.add((i, state))
        indices.append(i)
        i, state = int(prev_node[i, state]), int(prev_state[i, state])
    indices.reverse()
    return [nodes[i] for i in indices], best_score


def _angle_difference_pi(a: float, b: float) -> float:
    """Smallest undirected angle difference in radians (line direction is modulo pi)."""
    import math
    return abs((a - b + math.pi / 2) % math.pi - math.pi / 2)


def _attach_local_tangents(nodes: list[dict], contrast, x0: int, y0: int,
                           radius: int = 2) -> None:
    """Estimate a local line tangent from the contrast structure tensor."""
    import math

    import numpy as np

    gy, gx = np.gradient(contrast.astype(np.float32))
    height, width = contrast.shape
    for node in nodes:
        x = int(node["x"]) - x0
        y = int(node["y"]) - y0
        xa, xb = max(0, x - radius), min(width, x + radius + 1)
        ya, yb = max(0, y - radius), min(height, y + radius + 1)
        patch_x, patch_y = gx[ya:yb, xa:xb], gy[ya:yb, xa:xb]
        jxx = float(np.sum(patch_x * patch_x))
        jyy = float(np.sum(patch_y * patch_y))
        jxy = float(np.sum(patch_x * patch_y))
        matrix = np.asarray([[jxx, jxy], [jxy, jyy]], dtype=np.float64)
        values, vectors = np.linalg.eigh(matrix)
        tangent = vectors[:, 0]
        if tangent[0] < 0:
            tangent = -tangent
        energy = float(values[0] + values[1])
        confidence = float(values[1] - values[0]) / energy if energy > 1e-8 else 0.0
        node["_tangent_angle"] = math.atan2(float(tangent[1]), float(tangent[0]))
        node["_tangent_confidence"] = max(0.0, min(1.0, confidence))


def _global_node_disjoint_paths(
    nodes: list[dict], contrast, x0: int, y0: int, *,
    max_tracks: int, max_gap: int, max_slope: float,
    start_cost: float, gap_cost: float, angle_cost: float,
    color_cost: float, width_cost: float, max_graph_edges: int = 300_000,
    achromatic_max_lstar_step: float = 24.0,
    achromatic_lstar_penalty: float = 3.5,
) -> tuple[list[dict], dict]:
    """Select globally node-disjoint paths with successive-shortest-path min-cost flow.

    Every run-node has unit capacity. Residual edges allow later augmentations to
    reroute earlier choices, unlike sequential greedy path peeling.
    """
    import heapq
    import math

    if not nodes:
        return [], {"flow_count": 0, "transition_edges": 0, "objective": 0.0}
    ordered = sorted(nodes, key=lambda node: (int(node["x"]), int(node["y"])))
    count = len(ordered)
    if count > 6000:
        return [], {
            "flow_count": 0, "transition_edges": 0, "objective": 0.0,
            "status": "NODE_BUDGET_EXCEEDED", "node_count": count,
        }

    _attach_local_tangents(ordered, contrast, x0, y0)
    by_x: dict[int, list[int]] = {}
    for index, node in enumerate(ordered):
        by_x.setdefault(int(node["x"]), []).append(index)

    source, sink = 2 * count, 2 * count + 1
    graph: list[list[list[Any]]] = [[] for _ in range(2 * count + 2)]

    def add_edge(u: int, v: int, capacity: int, cost: float):
        forward = [v, len(graph[v]), capacity, float(cost)]
        reverse = [u, len(graph[u]), 0, -float(cost)]
        graph[u].append(forward)
        graph[v].append(reverse)
        return forward

    node_edges = []
    transitions: list[tuple[int, int, list[Any], float]] = []
    transitions_by_node: list[list[tuple[int, list[Any]]]] = [[] for _ in range(count)]
    achromatic_layer_edge_rejections = 0
    ambiguous_luminance_edge_rejections = 0
    for index, node in enumerate(ordered):
        incoming, outgoing = 2 * index, 2 * index + 1
        add_edge(source, incoming, 1, start_cost)
        node_edges.append(add_edge(incoming, outgoing, 1, -float(node["reward"])))
        add_edge(outgoing, sink, 1, 0.0)

    for index, current in enumerate(ordered):
        current_x = int(current["x"])
        for dx in range(1, max_gap + 2):
            for next_index in by_x.get(current_x + dx, []):
                following = ordered[next_index]
                dy = int(following["y"]) - int(current["y"])
                if abs(dy / dx) > max_slope:
                    continue
                rgb_delta = math.sqrt(sum(
                    (int(current["rgb"][k]) - int(following["rgb"][k])) ** 2
                    for k in range(3)
                ) / 3.0) / 255.0
                width_delta = abs(
                    int(current["width"]) - int(following["width"])
                ) / max(1, int(current["width"]), int(following["width"]))
                edge_angle = math.atan2(float(dy), float(dx))
                conf_a = float(current.get("_tangent_confidence", 0.0))
                conf_b = float(following.get("_tangent_confidence", 0.0))
                angle_a = _angle_difference_pi(
                    edge_angle, float(current.get("_tangent_angle", edge_angle))
                )
                angle_b = _angle_difference_pi(
                    edge_angle, float(following.get("_tangent_angle", edge_angle))
                )
                tangent_error = (
                    conf_a * angle_a + conf_b * angle_b
                ) / max(1e-8, conf_a + conf_b)
                tangent_error /= math.pi / 2.0
                luminance_cost, refusal = _achromatic_transition_penalty(
                    current, following,
                    max_lstar_step=achromatic_max_lstar_step,
                    luminance_penalty=achromatic_lstar_penalty,
                )
                if refusal == "ACHROMATIC_LAYER_MISMATCH":
                    achromatic_layer_edge_rejections += 1
                    continue
                if refusal == "AMBIGUOUS_LUMINANCE":
                    ambiguous_luminance_edge_rejections += 1
                    continue
                cost = (
                    gap_cost * (dx - 1) + angle_cost * tangent_error
                    + color_cost * rgb_delta + width_cost * width_delta
                    + float(luminance_cost or 0.0)
                )
                edge = add_edge(2 * index + 1, 2 * next_index, 1, cost)
                transitions.append((index, next_index, edge, cost))
                transitions_by_node[index].append((next_index, edge))
                if len(transitions) > max_graph_edges:
                    return [], {
                        "flow_count": 0, "transition_edges": len(transitions),
                        "objective": 0.0, "status": "EDGE_BUDGET_EXCEEDED",
                        "node_count": count,
                    }

    infinity = float("inf")
    potentials = [infinity] * len(graph)
    potentials[source] = 0.0
    for index, node in enumerate(ordered):
        incoming, outgoing = 2 * index, 2 * index + 1
        potentials[incoming] = min(potentials[incoming], start_cost)
        potentials[outgoing] = min(
            potentials[outgoing], potentials[incoming] - float(node["reward"])
        )
        potentials[sink] = min(potentials[sink], potentials[outgoing])
        for next_index, edge in transitions_by_node[index]:
            next_incoming = 2 * next_index
            potentials[next_incoming] = min(
                potentials[next_incoming], potentials[outgoing] + float(edge[3])
            )
    potentials = [value if math.isfinite(value) else 0.0 for value in potentials]

    flow, objective = 0, 0.0
    while flow < max_tracks:
        distances = [infinity] * len(graph)
        previous_node, previous_edge = [-1] * len(graph), [-1] * len(graph)
        distances[source] = 0.0
        queue = [(0.0, source)]
        while queue:
            distance, u = heapq.heappop(queue)
            if distance > distances[u] + 1e-12:
                continue
            for edge_index, edge in enumerate(graph[u]):
                if edge[2] <= 0:
                    continue
                v = int(edge[0])
                reduced = float(edge[3]) + potentials[u] - potentials[v]
                if reduced < 0.0 and reduced > -1e-8:
                    reduced = 0.0
                candidate = distance + reduced
                if candidate + 1e-12 < distances[v]:
                    distances[v] = candidate
                    previous_node[v], previous_edge[v] = u, edge_index
                    heapq.heappush(queue, (candidate, v))
        if not math.isfinite(distances[sink]):
            break
        actual_cost = distances[sink] - potentials[source] + potentials[sink]
        if actual_cost >= -1e-8:
            break
        for vertex, distance in enumerate(distances):
            if math.isfinite(distance):
                potentials[vertex] += distance
        vertex = sink
        while vertex != source:
            parent, edge_index = previous_node[vertex], previous_edge[vertex]
            if parent < 0 or edge_index < 0:
                raise RuntimeError("Incomplete augmenting path in trajectory flow graph")
            edge = graph[parent][edge_index]
            edge[2] -= 1
            graph[vertex][edge[1]][2] += 1
            vertex = parent
        flow += 1
        objective += -actual_cost

    selected = {index for index, edge in enumerate(node_edges) if edge[2] == 0}
    successor: dict[int, int] = {}
    predecessor: dict[int, int] = {}
    edge_costs: dict[tuple[int, int], float] = {}
    for left, right, edge, cost in transitions:
        if edge[2] == 0:
            successor[left], predecessor[right] = right, left
            edge_costs[(left, right)] = cost

    paths, visited = [], set()
    starts = sorted(
        (index for index in selected if index not in predecessor),
        key=lambda index: (ordered[index]["x"], ordered[index]["y"]),
    )
    for start in starts:
        indices, current = [], start
        while current in selected and current not in visited:
            indices.append(current)
            visited.add(current)
            if current not in successor:
                break
            current = successor[current]
        if not indices:
            continue
        score = (
            sum(float(ordered[index]["reward"]) for index in indices) - start_cost
            - sum(edge_costs[(a, b)] for a, b in itertools.pairwise(indices))
        )
        paths.append({"nodes": [ordered[index] for index in indices],
                      "objective": float(score)})
    node_disjoint = len(visited) == len(selected)
    if not node_disjoint or len(paths) != flow:
        return [], {
            "status": "PATH_DECOMPOSITION_FAILED",
            "flow_count": flow, "path_count": len(paths),
            "selected_node_count": len(selected), "visited_node_count": len(visited),
            "transition_edges": len(transitions), "objective": round(objective, 6),
            "node_disjoint": node_disjoint, "max_tracks": max_tracks,
        }
    paths.sort(key=lambda item: (
        -len(item["nodes"]), item["nodes"][0]["x"], item["nodes"][0]["y"]
    ))
    return paths, {
        "status": "PASS", "flow_count": flow, "path_count": len(paths),
        "selected_node_count": len(selected),
        "transition_edges": len(transitions), "objective": round(objective, 6),
        "node_disjoint": True, "max_tracks": max_tracks,
        "achromatic_layer_edge_rejections": achromatic_layer_edge_rejections,
        "ambiguous_luminance_edge_rejections": ambiguous_luminance_edge_rejections,
    }


def _endpoint_line_fit(nodes: list[dict], *, from_right: bool) -> tuple[float, float]:
    """Fit a local endpoint tangent using original run-centre pixels."""
    ordered = sorted(nodes, key=lambda node: int(node["x"]))
    endpoint = ordered[-1] if from_right else ordered[0]
    endpoint_x = float(endpoint["x"])
    window = [
        node for node in ordered
        if abs(float(node["x"]) - endpoint_x) <= 36.0
    ]
    if len(window) < 2:
        return 0.0, float(endpoint["y"])
    mean_x = sum(float(node["x"]) for node in window) / len(window)
    mean_y = sum(float(node["y"]) for node in window) / len(window)
    variance = sum((float(node["x"]) - mean_x) ** 2 for node in window)
    if variance <= 1e-9:
        return 0.0, float(endpoint["y"])
    covariance = sum(
        (float(node["x"]) - mean_x) * (float(node["y"]) - mean_y)
        for node in window
    )
    slope = covariance / variance
    return slope, mean_y + slope * (endpoint_x - mean_x)


_MIN_BOUNDARY_DASH_RUN_RATIO = 0.65


def _dash_boundary_run_evidence(stats: dict, *, at_end: bool) -> dict:
    """Compare a boundary dash to the fragment's median interior dash length."""
    import statistics

    lengths = [int(value) for value in stats["segment_lengths_columns"]]
    if not lengths:
        return {"boundary_run_columns": 0, "reference_run_columns": None, "boundary_run_ratio": 0.0}
    boundary = lengths[-1] if at_end else lengths[0]
    interior = lengths[:-1] if at_end else lengths[1:]
    reference = float(statistics.median(interior or lengths))
    return {
        "boundary_run_columns": boundary,
        "reference_run_columns": round(reference, 4),
        "boundary_run_ratio": round(boundary / max(reference, 1.0), 5),
    }


def _dashed_fragment_match(
    left_nodes: list[dict],
    right_nodes: list[dict],
    plot_width: int,
    max_gap_columns: int,
) -> dict | None:
    """Return a geometric continuation match; colour/periodicity are supporting evidence."""
    import math
    import statistics

    left = sorted(left_nodes, key=lambda node: int(node["x"]))
    right = sorted(right_nodes, key=lambda node: int(node["x"]))
    if not left or not right or int(left[-1]["x"]) >= int(right[0]["x"]):
        return None

    left_stats = _stats(left, plot_width)
    right_stats = _stats(right, plot_width)
    if (left_stats["line_style_candidate"] != "DASHED_CANDIDATE"
            or right_stats["line_style_candidate"] != "DASHED_CANDIDATE"):
        return None

    gap_columns = int(right[0]["x"]) - int(left[-1]["x"]) - 1
    left_period = (
        left_stats["median_segment_length_columns"]
        + left_stats["median_gap_columns"] + 1.0
    )
    right_period = (
        right_stats["median_segment_length_columns"]
        + right_stats["median_gap_columns"] + 1.0
    )
    max_join_gap = max(
        2 * max_gap_columns,
        math.ceil(1.25 * min(left_period, right_period)),
    )
    if gap_columns <= max_gap_columns or gap_columns > max_join_gap:
        return None

    period_delta = abs(left_period - right_period) / max(left_period, right_period, 1.0)
    if period_delta > 0.45:
        return None

    left_width = float(left_stats["median_run_width"])
    right_width = float(right_stats["median_run_width"])
    width_delta = abs(left_width - right_width) / max(left_width, right_width, 1.0)
    if width_delta > 0.80:
        return None

    left_rgb = [
        statistics.median(float(node["rgb"][channel]) for node in left)
        for channel in range(3)
    ]
    right_rgb = [
        statistics.median(float(node["rgb"][channel]) for node in right)
        for channel in range(3)
    ]
    color_delta = math.sqrt(sum(
        (left_rgb[channel] - right_rgb[channel]) ** 2 for channel in range(3)
    ) / 3.0) / 255.0
    if color_delta > 0.28:
        return None

    left_slope, left_endpoint_y = _endpoint_line_fit(left, from_right=True)
    right_slope, right_endpoint_y = _endpoint_line_fit(right, from_right=False)
    slope_delta = abs(left_slope - right_slope)
    if slope_delta > 0.20:
        return None

    dx = float(int(right[0]["x"]) - int(left[-1]["x"]))
    forward_error = abs(left_endpoint_y + left_slope * dx - right_endpoint_y)
    backward_error = abs(right_endpoint_y - right_slope * dx - left_endpoint_y)
    geometry_error = max(forward_error, backward_error)
    tolerance = max(3.0, 1.25 * max(left_width, right_width))
    if geometry_error > tolerance:
        return None

    source_boundary = _dash_boundary_run_evidence(left_stats, at_end=True)
    target_boundary = _dash_boundary_run_evidence(right_stats, at_end=False)
    boundary_complete = (
        source_boundary["boundary_run_ratio"] >= _MIN_BOUNDARY_DASH_RUN_RATIO
        and target_boundary["boundary_run_ratio"] >= _MIN_BOUNDARY_DASH_RUN_RATIO
    )
    score = (
        geometry_error + 6.0 * slope_delta + 1.5 * period_delta
        + 0.5 * width_delta + 0.5 * color_delta
    )
    return {
        "eligible": boundary_complete,
        "refusal_reason": None if boundary_complete else "INCOMPLETE_BOUNDARY_DASH_RUN",
        "gap_columns": gap_columns,
        "geometry_error_px": round(float(geometry_error), 4),
        "slope_delta": round(float(slope_delta), 5),
        "period_delta": round(float(period_delta), 5),
        "source_boundary_dash": source_boundary,
        "target_boundary_dash": target_boundary,
        "minimum_boundary_run_ratio": _MIN_BOUNDARY_DASH_RUN_RATIO,
        "score": round(float(score), 5),
    }


def _associate_dashed_path_fragments(
    path_solutions: list[dict],
    plot_width: int,
    max_gap_columns: int,
) -> tuple[list[dict], dict]:
    """Join only reciprocal unique geometric continuations after bounded path selection.

    Ambiguous associations remain separate and are explicitly marked unresolved.
    The original flow graph, node budget, edge budget and source nodes are untouched.
    """
    count = len(path_solutions)
    if count < 2:
        return [
            {
                **solution,
                "continuation_breaks": [],
                "fragment_association": {"status": "NOT_ASSOCIATED"},
            }
            for solution in path_solutions
        ], {
            "status": "NO_ASSOCIATIONS_REQUIRED",
            "input_path_count": count,
            "merged_group_count": 0,
            "merged_fragment_count": 0,
            "ambiguous_fragment_count": 0,
            "matches": [],
        }

    left_options: dict[int, list[dict]] = {}
    right_options: dict[int, list[dict]] = {}
    refused_matches: list[dict] = []
    incomplete_boundary_evidence: dict[int, dict] = {}
    for left_index, left_solution in enumerate(path_solutions):
        for right_index, right_solution in enumerate(path_solutions):
            if left_index == right_index:
                continue
            match = _dashed_fragment_match(
                left_solution["nodes"], right_solution["nodes"],
                plot_width, max_gap_columns,
            )
            if match is None:
                continue
            if not match.get("eligible", True):
                refused_matches.append({
                    "left_fragment": left_index + 1,
                    "right_fragment": right_index + 1,
                    **match,
                })
                if match["source_boundary_dash"]["boundary_run_ratio"] < _MIN_BOUNDARY_DASH_RUN_RATIO:
                    incomplete_boundary_evidence[left_index] = {
                        "side": "source_terminal",
                        **match["source_boundary_dash"],
                        "minimum_boundary_run_ratio": _MIN_BOUNDARY_DASH_RUN_RATIO,
                    }
                if match["target_boundary_dash"]["boundary_run_ratio"] < _MIN_BOUNDARY_DASH_RUN_RATIO:
                    incomplete_boundary_evidence[right_index] = {
                        "side": "target_initial",
                        **match["target_boundary_dash"],
                        "minimum_boundary_run_ratio": _MIN_BOUNDARY_DASH_RUN_RATIO,
                    }
                continue
            left_options.setdefault(left_index, []).append({
                "index": right_index, **match,
            })
            right_options.setdefault(right_index, []).append({
                "index": left_index, **match,
            })

    def best_unique(options: list[dict]) -> tuple[dict | None, bool, float]:
        if not options:
            return None, True, 0.0
        ranked = sorted(options, key=lambda item: (item["score"], item["index"]))
        margin = max(2.5, 0.50 * ranked[0]["score"])
        if len(ranked) > 1 and ranked[1]["score"] - ranked[0]["score"] < margin:
            return ranked[0], False, margin
        return ranked[0], True, margin

    left_best: dict[int, int] = {}
    right_best: dict[int, int] = {}
    ambiguous: set[int] = set()
    ambiguity_neighbors: dict[int, set[int]] = {}

    for left_index, options in left_options.items():
        best, unique, margin = best_unique(options)
        if best is None:
            continue
        if unique:
            left_best[left_index] = int(best["index"])
        else:
            ambiguous.add(left_index)
            near = {
                int(option["index"]) for option in options
                if float(option["score"]) <= float(best["score"]) + margin
            }
            ambiguity_neighbors.setdefault(left_index, set()).update(near)
            for neighbor in near:
                ambiguous.add(neighbor)
                ambiguity_neighbors.setdefault(neighbor, set()).add(left_index)

    for right_index, options in right_options.items():
        best, unique, margin = best_unique(options)
        if best is None:
            continue
        if unique:
            right_best[right_index] = int(best["index"])
        else:
            ambiguous.add(right_index)
            near = {
                int(option["index"]) for option in options
                if float(option["score"]) <= float(best["score"]) + margin
            }
            ambiguity_neighbors.setdefault(right_index, set()).update(near)
            for neighbor in near:
                ambiguous.add(neighbor)
                ambiguity_neighbors.setdefault(neighbor, set()).add(right_index)

    links: dict[int, int] = {}
    link_metrics: dict[tuple[int, int], dict] = {}
    for left_index, right_index in left_best.items():
        if right_best.get(right_index) != left_index:
            ambiguous.update((left_index, right_index))
            if right_index in right_best:
                ambiguous.add(right_best[right_index])
            continue
        if left_index in ambiguous or right_index in ambiguous:
            continue
        links[left_index] = right_index
        match = next(
            item for item in left_options[left_index]
            if int(item["index"]) == right_index
        )
        link_metrics[(left_index, right_index)] = match

    for right_index, left_index in right_best.items():
        if left_best.get(left_index) != right_index:
            ambiguous.update((right_index, left_index))
            if left_index in left_best:
                ambiguous.add(left_best[left_index])

    links = {
        left_index: right_index
        for left_index, right_index in links.items()
        if left_index not in ambiguous and right_index not in ambiguous
    }
    predecessor = {right_index: left_index for left_index, right_index in links.items()}

    groups: list[list[int]] = []
    visited: set[int] = set()
    for start in range(count):
        if start in predecessor or start in visited:
            continue
        group, current = [], start
        while current not in visited:
            group.append(current)
            visited.add(current)
            if current not in links:
                break
            current = links[current]
        groups.append(group)
    for index in range(count):
        if index not in visited:
            groups.append([index])

    associated: list[dict] = []
    matches = []
    merged_group_count = 0
    merged_fragment_count = 0
    for group in groups:
        group_nodes = [
            node for index in group for node in path_solutions[index]["nodes"]
        ]
        group_nodes.sort(key=lambda node: (int(node["x"]), int(node["y"])))
        continuation_breaks = []
        join_gaps, geometry_errors, slope_deltas = [], [], []
        for left_index, right_index in itertools.pairwise(group):
            left_endpoint = max(
                path_solutions[left_index]["nodes"], key=lambda node: int(node["x"])
            )
            right_endpoint = min(
                path_solutions[right_index]["nodes"], key=lambda node: int(node["x"])
            )
            continuation_breaks.append((
                int(left_endpoint["x"]), int(right_endpoint["x"])
            ))
            metrics = link_metrics[(left_index, right_index)]
            join_gaps.append(int(metrics["gap_columns"]))
            geometry_errors.append(float(metrics["geometry_error_px"]))
            slope_deltas.append(float(metrics["slope_delta"]))
            matches.append({
                "left_fragment": left_index + 1,
                "right_fragment": right_index + 1,
                **metrics,
            })

        if len(group) > 1:
            merged_group_count += 1
            merged_fragment_count += len(group)
            association = {
                "status": "GEOMETRIC_CONTINUATION_CONFIRMED",
                "source_fragment_indices": [index + 1 for index in group],
                "join_gaps_columns": join_gaps,
                "join_geometry_error_px": geometry_errors,
                "join_slope_delta": slope_deltas,
            }
        elif group[0] in ambiguous:
            index = group[0]
            neighbors = sorted(ambiguity_neighbors.get(index, set()))
            association = {
                "status": "AMBIGUOUS",
                "candidate_fragment_indices": [index + 1] + [
                    neighbor + 1 for neighbor in neighbors
                ],
                "reason": "NO_RECIPROCAL_UNIQUE_GEOMETRIC_CONTINUATION",
            }
        elif group[0] in incomplete_boundary_evidence:
            association = {
                "status": "INCOMPLETE_BOUNDARY",
                "reason": "BOUNDARY_DASH_RUN_BELOW_EXPECTED_LENGTH",
                "boundary_evidence": incomplete_boundary_evidence[group[0]],
            }
        else:
            association = {"status": "NOT_ASSOCIATED"}

        associated.append({
            "nodes": group_nodes,
            "objective": sum(
                float(path_solutions[index]["objective"]) for index in group
            ),
            "continuation_breaks": continuation_breaks,
            "fragment_association": association,
        })

    associated.sort(key=lambda item: (
        -len(item["nodes"]), item["nodes"][0]["x"], item["nodes"][0]["y"]
    ))
    return associated, {
        "status": (
            "AMBIGUOUS_ASSOCIATIONS_RETAINED" if ambiguous
            else "PASS" if matches else "NO_ASSOCIATIONS_REQUIRED"
        ),
        "input_path_count": count,
        "merged_group_count": merged_group_count,
        "merged_fragment_count": merged_fragment_count,
        "ambiguous_fragment_count": len(ambiguous),
        "incomplete_boundary_fragment_count": len(incomplete_boundary_evidence),
        "incomplete_boundary_fragments": {
            str(index + 1): evidence
            for index, evidence in sorted(incomplete_boundary_evidence.items())
        },
        "refused_matches": refused_matches,
        "matches": matches,
    }


def _associate_fragment_candidates(
    path_solutions: list[dict],
    *,
    enable: bool,
    max_gap_columns: int,
    max_rgb_distance: float = 22.0,
    plot_width: int = 160,
) -> tuple[list[dict], dict]:
    """Associate real contiguous runs split out of otherwise incomplete paths.

    Every supplied fragment is a contiguous source-pixel run. Ambiguous luminance
    paths and paths already governed by the V5 dashed continuation guard are never
    offered. A partial association cannot consume or discard unmatched source nodes.
    """
    if not enable:
        return path_solutions, {
            "status": "DISABLED", "input_fragment_count": 0,
            "associated_group_count": 0, "applied_group_count": 0,
            "ambiguous_fragment_count": 0,
        }

    fragments: list[dict] = []
    fragment_to_solution: dict[str, int] = {}
    fragment_node_map: dict[str, list[dict]] = {}
    fragment_counts: dict[int, int] = {}
    orphan_counts: dict[int, int] = {}
    parent_styles: dict[int, str] = {}

    for solution_index, solution in enumerate(path_solutions):
        association = solution.get("fragment_association", {})
        if association.get("status") in {"AMBIGUOUS", "INCOMPLETE_BOUNDARY"}:
            continue
        if solution.get("continuation_breaks"):
            continue
        nodes = sorted(
            solution["nodes"],
            key=lambda node: (int(node["x"]), int(node["y"])),
        )
        if any(node.get("_luminance_ambiguous") for node in nodes):
            continue
        runs: list[list[dict]] = []
        current_run: list[dict] = []
        for node in nodes:
            if current_run and int(node["x"]) != int(current_run[-1]["x"]) + 1:
                runs.append(current_run)
                current_run = []
            current_run.append(node)
        if current_run:
            runs.append(current_run)
        if not runs:
            continue

        parent_styles[solution_index] = _stats(nodes, plot_width)["line_style_candidate"]
        orphan_counts[solution_index] = sum(
            len(run) for run in runs if len(run) < 2
        )
        for run_index, run in enumerate(runs):
            if len(run) < 2:
                continue
            fragment_id = f"V5PATH{solution_index + 1:04d}SEG{run_index + 1:04d}"
            fragments.append({
                "fragment_id": fragment_id,
                "points": [
                    {
                        "x": int(node["x"]), "y": int(node["y"]),
                        "width": int(node["width"]), "rgb": list(node["rgb"]),
                        "source_marker": (
                            f"{fragment_id}:{node['x']}:{node['y']}"
                        ),
                    }
                    for node in run
                ],
            })
            fragment_to_solution[fragment_id] = solution_index
            fragment_node_map[fragment_id] = run
            fragment_counts[solution_index] = fragment_counts.get(solution_index, 0) + 1

    if len(fragments) < 2:
        return path_solutions, {
            "status": "INSUFFICIENT_CONTIGUOUS_FRAGMENTS",
            "input_fragment_count": len(fragments),
            "associated_group_count": 0, "applied_group_count": 0,
            "ambiguous_fragment_count": 0,
            "orphan_singleton_node_count": sum(orphan_counts.values()),
        }

    from .trajectory_association import AssociationConfig, associate_fragments

    try:
        association_result = associate_fragments(
            fragments,
            config=AssociationConfig(
                max_gap_columns=max_gap_columns,
                max_rgb_distance=max_rgb_distance,
            ),
        )
    except ValueError as exc:
        reason = str(exc)
        if reason in {"fragment budget exceeded", "candidate-pair budget exceeded"}:
            return path_solutions, {
                "status": "SKIPPED_RESOURCE_BUDGET",
                "reason": reason, "input_fragment_count": len(fragments),
                "associated_group_count": 0, "applied_group_count": 0,
                "ambiguous_fragment_count": 0,
            }
        raise

    proposed = association_result["association_diagnostics"]["proposed_associations"]
    ambiguous_ids = {
        fragment_id
        for item in proposed
        if item.get("decision") == "REFUSED"
        and "AMBIGUOUS_BEST_MATCH" in item.get("refusal_reasons", [])
        for fragment_id in (
            item["source_fragment_id"], item["target_fragment_id"]
        )
    }

    output: list[dict] = []
    consumed_solutions: set[int] = set()
    applied_group_count = 0
    associated_group_count = 0
    partial_groups_by_solution: dict[int, list[dict]] = {}
    ambiguous_solutions = {
        fragment_to_solution[fragment_id]
        for fragment_id in ambiguous_ids
    }
    for group in association_result["grouped_paths"]:
        fragment_ids = list(group["source_fragment_ids"])
        solution_indices = [fragment_to_solution[item] for item in fragment_ids]
        group_parent_counts: dict[int, int] = {}
        for solution_index in solution_indices:
            group_parent_counts[solution_index] = (
                group_parent_counts.get(solution_index, 0) + 1
            )
        group_nodes = [
            node for fragment_id in fragment_ids
            for node in fragment_node_map[fragment_id]
        ]
        group_nodes.sort(key=lambda node: (int(node["x"]), int(node["y"])))
        coordinates = [(int(node["x"]), int(node["y"])) for node in group_nodes]
        if len(coordinates) != len(set(coordinates)):
            raise RuntimeError("trajectory association would duplicate source nodes")

        is_associated = len(fragment_ids) > 1
        if is_associated:
            associated_group_count += 1
            for solution_index in group_parent_counts:
                partial_groups_by_solution.setdefault(solution_index, []).append({
                    "source_fragment_ids": fragment_ids,
                    "association_status": group["status"],
                    "classification_evidence": group["classification_evidence"],
                })

        full_parent_coverage = is_associated and all(
            group_parent_counts[solution_index] == fragment_counts[solution_index]
            and orphan_counts.get(solution_index, 0) == 0
            for solution_index in group_parent_counts
        )
        group_style = group["line_style_candidate"]
        parent_style_compatible = all(
            parent_styles[solution_index] in {
                "DISCONTINUOUS_UNRESOLVED",
                "SOLID_CANDIDATE",
                "DASHED_CANDIDATE",
            }
            or (
                group_style == "SOLID_WITH_OCCLUSION_CANDIDATE"
                and parent_styles[solution_index].startswith("SOLID")
            )
            or (
                group_style == "DASHED_CANDIDATE"
                and parent_styles[solution_index] == "DASHED_CANDIDATE"
            )
            for solution_index in group_parent_counts
        )
        if not (full_parent_coverage and parent_style_compatible):
            continue

        classification_status = group["status"]
        continuation_breaks = []
        if classification_status == "ASSOCIATED_OCCLUSION_CANDIDATE":
            for left_segment, right_segment in itertools.pairwise(group["segments"]):
                left_x = max(int(point["x"]) for point in left_segment["points"])
                right_x = min(int(point["x"]) for point in right_segment["points"])
                continuation_breaks.append((left_x, right_x))

        output.append({
            "nodes": group_nodes,
            "objective": sum(
                float(path_solutions[index]["objective"])
                for index in group_parent_counts
            ),
            "continuation_breaks": continuation_breaks,
            "fragment_association": {
                "status": (
                    "GEOMETRIC_CONTINUATION_CONFIRMED"
                    if classification_status != "UNRESOLVED_FRAGMENT_PATH"
                    else "ASSOCIATION_EVIDENCE_RETAINED_UNRESOLVED"
                ),
                "association_engine": "trajectory_association",
                "source_fragment_ids": fragment_ids,
                "classification_status": classification_status,
                "line_style_candidate": group_style,
                "association_evidence": group["association_evidence"],
                "classification_evidence": group["classification_evidence"],
            },
        })
        consumed_solutions.update(group_parent_counts)
        applied_group_count += 1

    for solution_index, solution in enumerate(path_solutions):
        if solution_index in consumed_solutions:
            continue
        partial_groups = partial_groups_by_solution.get(solution_index, [])
        ambiguous_parent = solution_index in ambiguous_solutions
        if (
            (partial_groups or ambiguous_parent)
            and parent_styles.get(solution_index) == "DISCONTINUOUS_UNRESOLVED"
        ):
            metadata = dict(solution.get("fragment_association", {}))
            metadata.update({
                "status": (
                    "AMBIGUOUS" if ambiguous_parent
                    else "ASSOCIATION_PARTIAL_UNRESOLVED"
                ),
                "association_engine": "trajectory_association",
                "classification_status": "UNRESOLVED_FRAGMENT_PATH",
                "accepted_fragment_groups": partial_groups,
                "unmatched_fragment_count": max(
                    0,
                    fragment_counts[solution_index]
                    - sum(
                        sum(
                            fragment_to_solution[fragment_id] == solution_index
                            for fragment_id in group["source_fragment_ids"]
                        )
                        for group in partial_groups
                    ),
                ),
                "orphan_singleton_node_count": orphan_counts.get(solution_index, 0),
            })
            output.append({**solution, "fragment_association": metadata})
        else:
            output.append(solution)

    output.sort(key=lambda item: (
        -len(item["nodes"]), item["nodes"][0]["x"], item["nodes"][0]["y"]
    ))
    return output, {
        "status": association_result["status"],
        "input_fragment_count": len(fragments),
        "associated_group_count": associated_group_count,
        "applied_group_count": applied_group_count,
        "partial_parent_solution_count": sum(
            bool(groups) and index not in consumed_solutions
            for index, groups in partial_groups_by_solution.items()
        ),
        "orphan_singleton_node_count": sum(orphan_counts.values()),
        "ambiguous_fragment_count": len(ambiguous_ids),
        "association_diagnostics": association_result["association_diagnostics"],
    }


def _stats(
    path: list[dict],
    plot_width: int,
    *,
    continuation_breaks: set[tuple[int, int]] | None = None,
):
    import math
    import statistics

    path = sorted(path, key=lambda node: node["x"])
    xs, ys = [node["x"] for node in path], [node["y"] for node in path]
    widths = [node["width"] for node in path]
    continuation_breaks = continuation_breaks or set()
    lengths, current = [], 1
    all_positive_gaps, periodic_gaps, continuation_gaps = [], [], []
    for index in range(1, len(xs)):
        gap = max(0, int(xs[index]) - int(xs[index - 1]) - 1)
        if gap:
            lengths.append(current)
            current = 1
            all_positive_gaps.append(gap)
            boundary = (int(xs[index - 1]), int(xs[index]))
            if boundary in continuation_breaks:
                continuation_gaps.append(gap)
            else:
                periodic_gaps.append(gap)
        else:
            current += 1
    lengths.append(current)

    gap_cv = (
        statistics.pstdev(periodic_gaps) / statistics.mean(periodic_gaps)
        if len(periodic_gaps) > 1 else None
    )
    length_cv = (
        statistics.pstdev(lengths) / statistics.mean(lengths)
        if len(lengths) > 1 else None
    )
    slopes = [(ys[index] - ys[index - 1]) / max(1, xs[index] - xs[index - 1])
              for index in range(1, len(xs))]
    curvature = [abs(slopes[index] - slopes[index - 1])
                 for index in range(1, len(slopes))]
    median_curvature = statistics.median(curvature) if curvature else 0.0
    mean_width = statistics.mean(widths)
    width_cv = statistics.pstdev(widths) / mean_width if mean_width else 0.0
    median_gap = statistics.median(periodic_gaps) if periodic_gaps else 0.0
    median_segment_length = statistics.median(lengths)
    segments = len(lengths)
    dash_pattern = (
        segments >= 3 and gap_cv is not None and length_cv is not None
        and gap_cv <= 0.55 and length_cv <= 0.60 and median_gap >= 2.0
        and median_segment_length >= 3.0
        and 0.20 <= median_gap / max(1.0, median_segment_length) <= 1.8
    )
    small_gaps = (
        segments <= 3 and len(periodic_gaps) <= 2
        and (not periodic_gaps
             or max(periodic_gaps) <= max(2, round(plot_width * 0.02)))
    )
    if dash_pattern:
        style = "DASHED_CANDIDATE"
    elif segments == 1:
        style = "SOLID_CANDIDATE"
    elif small_gaps:
        style = "SOLID_WITH_OCCLUSION_CANDIDATE"
    else:
        style = "DISCONTINUOUS_UNRESOLVED"

    dash_periodicity = 0.0
    if dash_pattern:
        dash_periodicity = math.exp(-float(gap_cv)) * math.exp(-float(length_cv))
    elif periodic_gaps and length_cv is not None and gap_cv is not None:
        dash_periodicity = (
            0.25 * math.exp(-float(gap_cv)) * math.exp(-float(length_cv))
        )
    x_span = max(1, xs[-1] - xs[0] + 1)
    active = len(set(xs)) / x_span
    coverage = x_span / max(1, plot_width)
    rgb_median = [statistics.median(node["rgb"][k] for node in path)
                  for k in range(3)]
    color_spread = statistics.median(
        math.sqrt(sum((node["rgb"][k] - rgb_median[k]) ** 2 for k in range(3)) / 3)
        / 255.0 for node in path
    )
    raw_confidence = (
        0.28 * min(1.0, coverage / 0.65)
        + 0.24 * min(1.0, active / (0.58 if dash_pattern else 0.90))
        + 0.24 * math.exp(-median_curvature / 1.25)
        + 0.14 * math.exp(-color_spread / 0.12)
        + 0.10 * math.exp(-max(0.0, width_cv - 0.20))
    )
    structure_factor = (
        1.0 if style in {"SOLID_CANDIDATE", "SOLID_WITH_OCCLUSION_CANDIDATE"}
        else dash_periodicity if dash_pattern else 0.25
    )
    return {
        "point_count": len(path), "segment_count": segments,
        "segment_lengths_columns": lengths, "gap_lengths_columns": all_positive_gaps,
        "continuation_gaps_columns": continuation_gaps,
        "gap_cv": round(gap_cv, 4) if gap_cv is not None else None,
        "segment_length_cv": round(length_cv, 4) if length_cv is not None else None,
        "median_gap_columns": round(float(median_gap), 3),
        "median_segment_length_columns": round(float(median_segment_length), 3),
        "dash_periodicity_score": round(float(dash_periodicity), 4),
        "x_range": [xs[0], xs[-1]], "y_range": [min(ys), max(ys)],
        "x_coverage_fraction": round(coverage, 4),
        "active_column_fraction": round(active, 4),
        "median_abs_curvature": round(median_curvature, 4),
        "median_run_width": round(statistics.median(widths), 3),
        "run_width_cv": round(width_cv, 4),
        "line_style_candidate": style,
        "confidence": round(raw_confidence * structure_factor, 4),
    }

def _is_frame_hugging_horizontal_line(
    path_nodes: list[dict[str, Any]],
    plot_box: tuple[float, float, float, float],
) -> bool:
    """Identify long, effectively zero-variance paths sitting on the plot frame."""
    if not path_nodes:
        return False
    x0, y0, x1, y1 = (float(value) for value in plot_box)
    xs = [float(node["x"]) for node in path_nodes]
    ys = [float(node["y"]) for node in path_nodes]
    median_y = statistics.median(ys)
    distance_to_frame = min(abs(median_y - y0), abs(median_y - y1))
    horizontal_span = max(xs) - min(xs) + 1.0
    return (
        distance_to_frame <= 6.0
        and max(ys) - min(ys) <= 2.0
        and horizontal_span >= (x1 - x0) * 0.25
    )


def detect_monotonic_raster_trajectories(
    image_path: str | Path, plot_box: tuple[float, float, float, float], *,
    max_tracks: int = 12, max_gap_columns: int = 12, max_abs_slope: float = 6.0,
    slope_step: float = 0.5, min_contrast: float = 12.0, max_run_height: int = 12,
    max_nodes_per_column: int = 16, min_x_coverage: float = 0.25,
    min_active_columns: int = 48, min_active_fraction: float = 0.20,
    start_penalty: float = 6.0, max_slope_change: float = 1.5,
    curvature_penalty: float = 1.20, gap_penalty: float = 0.35,
    color_penalty: float = 2.4, width_penalty: float = 0.30,
    min_dashed_points: int = 24, min_dashed_x_coverage: float = 0.10,
    min_dashed_active_fraction: float = 0.30,
    boundary_exclusion_fraction: float = 0.012,
    max_candidate_pixels: int = 250_000,
    achromatic_chroma_threshold: float = 12.0,
    achromatic_max_lstar_step: float = 24.0,
    achromatic_lstar_penalty: float = 3.5,
    achromatic_ambiguity_spread: float = 16.0,
    enable_fragment_association: bool = True,
    fragment_association_max_gap_columns: int = 40,
    fragment_association_max_rgb_distance: float = 22.0,
    legend_ocr_rows: list[dict[str, Any]] | None = None,
) -> dict:
    """Discover globally competing review-only paths from original image pixels."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        from .errors import OptionalDependencyError
        raise OptionalDependencyError("Install Pillow and NumPy with the images extra.") from exc

    path = Path(image_path)
    if not path.is_file():
        return {"status": "NEEDS_REVIEW", "reason": "SOURCE_IMAGE_UNAVAILABLE", "tracks": [], **_track_status_summary([])}
    with Image.open(path) as source_image:
        image_width, image_height = source_image.size
        x0, y0, x1, y1 = _box(image_width, image_height, plot_box)
        if x1 <= x0 or y1 <= y0:
            return {"status": "NEEDS_REVIEW", "reason": "INVALID_PLOT_BOX", "tracks": [], **_track_status_summary([])}
        pixels = np.asarray(
            source_image.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.uint8
        )
    region_height, region_width = pixels.shape[:2]
    if region_width < 32 or region_height < 16:
        return {"status": "NEEDS_REVIEW", "reason": "PLOT_BOX_TOO_SMALL", "tracks": [], **_track_status_summary([])}
    numeric_settings = (
        achromatic_chroma_threshold, achromatic_max_lstar_step,
        achromatic_lstar_penalty, achromatic_ambiguity_spread,
        fragment_association_max_rgb_distance,
    )
    if (
        not all(np.isfinite(value) for value in numeric_settings)
        or achromatic_chroma_threshold < 0
        or achromatic_max_lstar_step <= 0
        or achromatic_lstar_penalty < 0
        or achromatic_ambiguity_spread < 0
        or fragment_association_max_gap_columns < 1
    ):
        raise ValueError("Achromatic-layer and fragment-association settings are invalid")
    background, contrast, mask = _mask(pixels, min_contrast, boundary_exclusion_fraction)
    legend_exclusion = detect_inplot_legend_exclusion(
        path, (x0, y0, x1, y1), ocr_rows=legend_ocr_rows
    )
    accepted_candidates = [
        item for item in legend_exclusion["candidates"] if item["accepted"]
    ]
    removed_counts = apply_legend_exclusion_boxes(
        mask, (x0, y0, x1, y1), legend_exclusion["legend_exclusion_boxes"]
    )
    for item, removed_count in zip(accepted_candidates, removed_counts):
        item["pixels_removed"] = removed_count
    legend_exclusion["pixels_removed_total"] = sum(removed_counts)
    candidate_count = int(mask.sum())
    if candidate_count > max_candidate_pixels:
        return {
            "status": "NEEDS_REVIEW", "reason": "CANDIDATE_PIXEL_BUDGET_EXCEEDED",
            "candidate_pixel_count": candidate_count, "tracks": [],
            "legend_exclusion": legend_exclusion, **_track_status_summary([]),
        }
    if candidate_count < min_active_columns:
        return {
            "status": "NO_TRAJECTORY_CANDIDATES",
            "reason": "INSUFFICIENT_CONTRAST_PIXELS", "tracks": [],
            "legend_exclusion": legend_exclusion, **_track_status_summary([]),
        }
    nodes = _column_nodes(
        pixels, contrast, mask, x0, y0, max_nodes_per_column, max_run_height,
        achromatic_chroma_threshold=achromatic_chroma_threshold,
        achromatic_ambiguity_spread=achromatic_ambiguity_spread,
    )
    if not nodes:
        return {
            "status": "NO_TRAJECTORY_CANDIDATES", "reason": "NO_COLUMN_RUNS",
            "tracks": [], "legend_exclusion": legend_exclusion,
            **_track_status_summary([]),
        }

    path_solutions, flow_diagnostics = _global_node_disjoint_paths(
        nodes, contrast, x0, y0,
        max_tracks=max_tracks, max_gap=max_gap_columns,
        max_slope=max_abs_slope, start_cost=start_penalty,
        gap_cost=gap_penalty, angle_cost=curvature_penalty,
        color_cost=color_penalty, width_cost=width_penalty,
        achromatic_max_lstar_step=achromatic_max_lstar_step,
        achromatic_lstar_penalty=achromatic_lstar_penalty,
    )
    if flow_diagnostics.get("status") in {"NODE_BUDGET_EXCEEDED", "EDGE_BUDGET_EXCEEDED"}:
        return {
            "status": "NEEDS_REVIEW", "reason": flow_diagnostics["status"],
            "candidate_pixel_count": candidate_count,
            "candidate_run_count": len(nodes), "flow_diagnostics": flow_diagnostics,
            "tracks": [], "legend_exclusion": legend_exclusion,
            **_track_status_summary([]),
        }

    path_solutions, legacy_fragment_association_diagnostics = _associate_dashed_path_fragments(
        path_solutions, region_width, max_gap_columns
    )
    path_solutions, generic_fragment_association_diagnostics = _associate_fragment_candidates(
        path_solutions,
        enable=enable_fragment_association,
        max_gap_columns=fragment_association_max_gap_columns,
        max_rgb_distance=fragment_association_max_rgb_distance,
        plot_width=region_width,
    )
    fragment_association_diagnostics = {
        **legacy_fragment_association_diagnostics,
        "generic_association": generic_fragment_association_diagnostics,
    }

    tracks = []
    minimum_solid_nodes = max(min_active_columns, round(region_width * 0.18))
    for track_index, solution in enumerate(path_solutions):
        path_nodes = solution["nodes"]
        continuation_breaks = {
            tuple(boundary) for boundary in solution.get("continuation_breaks", [])
        }
        stats = _stats(
            path_nodes, region_width, continuation_breaks=continuation_breaks
        )
        frame_hugging_horizontal_line = _is_frame_hugging_horizontal_line(
            path_nodes, (x0, y0, x1, y1)
        )
        fragment_association = solution.get(
            "fragment_association", {"status": "NOT_ASSOCIATED"}
        )
        ambiguous_association = fragment_association.get("status") == "AMBIGUOUS"
        incomplete_boundary = fragment_association.get("status") == "INCOMPLETE_BOUNDARY"
        association_unresolved = (
            fragment_association.get("classification_status") == "UNRESOLVED_FRAGMENT_PATH"
        )
        ambiguous_luminance = any(
            node.get("_luminance_ambiguous") for node in path_nodes
        )
        style = stats["line_style_candidate"]
        solid_style = style in {
            "SOLID_CANDIDATE", "SOLID_WITH_OCCLUSION_CANDIDATE"
        }
        solid_eligible = (
            solid_style and len(path_nodes) >= minimum_solid_nodes
            and stats["x_coverage_fraction"] >= min_x_coverage
            and stats["active_column_fraction"] >= max(0.65, min_active_fraction)
        )
        dashed_eligible = (
            style == "DASHED_CANDIDATE" and len(path_nodes) >= min_dashed_points
            and stats["x_coverage_fraction"] >= min_dashed_x_coverage
            and stats["active_column_fraction"] >= min_dashed_active_fraction
            and stats["dash_periodicity_score"] >= 0.30
        )
        eligible = (
            (solid_eligible or dashed_eligible)
            and not ambiguous_association and not incomplete_boundary
            and not association_unresolved and not ambiguous_luminance
            and not frame_hugging_horizontal_line
        )
        if frame_hugging_horizontal_line:
            status = "REJECTED_WEAK_PATH"
            reason = "FRAME_HUGGING_HORIZONTAL_LINE"
        elif ambiguous_association:
            status = "UNRESOLVED_FRAGMENT_PATH"
            reason = "AMBIGUOUS_GEOMETRIC_CONTINUATION"
        elif incomplete_boundary:
            status = "UNRESOLVED_FRAGMENT_PATH"
            reason = "INCOMPLETE_BOUNDARY_DASH_RUN"
        elif association_unresolved:
            status = "UNRESOLVED_FRAGMENT_PATH"
            reason = "FRAGMENT_ASSOCIATION_CLASSIFICATION_UNRESOLVED"
        elif ambiguous_luminance:
            status = "UNRESOLVED_FRAGMENT_PATH"
            reason = "AMBIGUOUS_ACHROMATIC_LUMINANCE"
        elif eligible:
            status = "CANDIDATE_REVIEW"
            reason = "COHERENT_SOLID_PATH" if solid_eligible else "PERIODIC_DASH_PATTERN"
        elif style == "DISCONTINUOUS_UNRESOLVED":
            status = "UNRESOLVED_FRAGMENT_PATH"
            reason = "GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR"
        else:
            status = "REJECTED_WEAK_PATH"
            reason = "INSUFFICIENT_COVERAGE_OR_SUPPORT"

        segments, segment, previous_x = [], [], None
        for node in path_nodes:
            if previous_x is not None and node["x"] > previous_x + 1 and segment:
                segments.append(segment)
                segment = []
            segment.append([int(node["x"]), int(node["y"])])
            previous_x = node["x"]
        if segment:
            segments.append(segment)
        record = {
            "track_id": f"TR{track_index + 1:02d}",
            "status": status, "eligible_for_review": bool(eligible),
            "review_reason": reason,
            "diagnostic_reasons": (
                ["FRAME_HUGGING_HORIZONTAL_LINE"]
                if frame_hugging_horizontal_line else []
            ),
            "fragment_association": fragment_association,
            "continuation_gaps_columns": stats["continuation_gaps_columns"],
            "path_objective": round(float(solution["objective"]), 6),
            "path_score": round(float(solution["objective"]), 6),
            "median_source_rgb": [
                round(float(np.median([node["rgb"][k] for node in path_nodes])))
                for k in range(3)
            ],
            **stats, "segments": segments,
            "point_records": [
                {
                    "pixel_x": int(node["x"]), "pixel_y": int(node["y"]),
                    "source_rgb": node["rgb"], "source_run_width": node["width"],
                    "mean_contrast": float(node["contrast"]),
                    "peak_contrast": float(node["peak_contrast"]),
                }
                for node in path_nodes
            ],
            "source_points_are_mask_members": all(
                mask[int(node["y"] - y0), int(node["x"] - x0)] for node in path_nodes
            ),
            "source_pixel_policy": "ONE_REAL_SOURCE_PIXEL_PER_ACTIVE_COLUMN",
        }
        record["segment_count"] = len(segments)
        record["point_count"] = sum(len(points) for points in segments)
        tracks.append(record)

    review_count = sum(bool(track["eligible_for_review"]) for track in tracks)
    source_coordinates = [
        (point["pixel_x"], point["pixel_y"])
        for track in tracks for point in track["point_records"]
    ]
    source_nodes_disjoint = len(source_coordinates) == len(set(source_coordinates))
    return {
        "status": "CANDIDATE_TRACKS_FOUND" if review_count else "NO_CONFIDENT_TRAJECTORY_CANDIDATES",
        "method": "GLOBAL_NODE_DISJOINT_MIN_COST_FLOW_WITH_LOCAL_TANGENTS",
        "experimental": True, "plot_box": [x0, y0, x1, y1],
        "image_size": [image_width, image_height],
        "estimated_background_rgb": [round(float(value), 2) for value in background],
        "candidate_pixel_count": candidate_count,
        "candidate_run_count": len(nodes),
        "review_candidate_count": review_count,
        **_track_status_summary(tracks),
        "tracks": tracks, "flow_diagnostics": flow_diagnostics,
        "fragment_association_diagnostics": fragment_association_diagnostics,
        "legend_exclusion": legend_exclusion,
        "source_nodes_node_disjoint": source_nodes_disjoint,
        "parameters": {
            "max_tracks": max_tracks, "max_gap_columns": max_gap_columns,
            "max_abs_slope": max_abs_slope, "slope_step": slope_step,
            "min_contrast": min_contrast, "max_run_height": max_run_height,
            "max_nodes_per_column": max_nodes_per_column,
            "min_x_coverage": min_x_coverage,
            "min_active_columns": minimum_solid_nodes,
            "min_active_fraction": min_active_fraction,
            "start_penalty": start_penalty, "max_slope_change": max_slope_change,
            "curvature_penalty": curvature_penalty, "gap_penalty": gap_penalty,
            "color_penalty": color_penalty, "width_penalty": width_penalty,
            "min_dashed_points": min_dashed_points,
            "min_dashed_x_coverage": min_dashed_x_coverage,
            "min_dashed_active_fraction": min_dashed_active_fraction,
            "boundary_exclusion_fraction": boundary_exclusion_fraction,
            "achromatic_chroma_threshold": achromatic_chroma_threshold,
            "achromatic_max_lstar_step": achromatic_max_lstar_step,
            "achromatic_lstar_penalty": achromatic_lstar_penalty,
            "achromatic_ambiguity_spread": achromatic_ambiguity_spread,
            "enable_fragment_association": enable_fragment_association,
            "fragment_association_max_gap_columns": fragment_association_max_gap_columns,
            "fragment_association_max_rgb_distance": fragment_association_max_rgb_distance,
        },
        "source_pixel_integrity": {
            "status": "PASS" if (
                source_nodes_disjoint
                and all(track["source_points_are_mask_members"] for track in tracks)
            ) else "FAIL",
            "node_disjoint": source_nodes_disjoint,
            "generated_pixels": 0, "interpolated_pixels": 0,
        },
        "note": (
            "Global node-disjoint path hypotheses only; candidate-review status is not "
            "acceptance as scientific measurements."
        ),
    }


def write_trajectory_artifacts(image_path: str | Path,
                               plot_box: tuple[float, float, float, float],
                               output_dir: str | Path, **options) -> dict:
    """Write offline overlays, point CSV, inventory, and source-pixel diagnostics."""
    import html

    import numpy as np
    from PIL import Image, ImageDraw
    source_path = Path(image_path).resolve()
    output = Path(output_dir).resolve()
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if output == source_path.parent or source_path.is_relative_to(output):
        raise ValueError("Output directory must not contain or replace the source image")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty directory: {output}")
    output.mkdir(parents=True, exist_ok=True)
    result = detect_monotonic_raster_trajectories(source_path, plot_box, **options)
    result.update(_track_status_summary(result.get("tracks", [])))
    result.setdefault("legend_exclusion", {
        "status": "NOT_RUN", "reason": "NO_VALID_PLOT_BOX",
        "legend_exclusion_boxes": [], "candidates": [], "pixels_removed_total": 0,
    })
    shutil.copy2(source_path, output / "01_original.png")
    with Image.open(source_path) as src:
        original = src.convert("RGB")
        width, height = original.size
        x0, y0, x1, y1 = _box(width, height, plot_box)
        crop = np.asarray(original.crop((x0, y0, x1, y1)), dtype=np.uint8)
    _, _, local_mask = _mask(
        crop, float(result.get("parameters", {}).get("min_contrast", 12)),
        float(result.get("parameters", {}).get("boundary_exclusion_fraction", .012)),
    )
    legend_boxes = result["legend_exclusion"].get("legend_exclusion_boxes", [])
    writer_removed = apply_legend_exclusion_boxes(
        local_mask, (x0, y0, x1, y1), legend_boxes
    )
    accepted_writer_candidates = [
        item for item in result["legend_exclusion"].get("candidates", [])
        if item.get("accepted")
    ]
    for item, removed_count in zip(accepted_writer_candidates, writer_removed):
        item["pixels_removed"] = removed_count
    result["legend_exclusion"]["pixels_removed_total"] = sum(writer_removed)
    full_mask = np.zeros((height, width), dtype=np.uint8)
    full_mask[y0:y1, x0:x1] = local_mask.astype(np.uint8) * 255
    Image.fromarray(full_mask).save(output / "02_candidate_mask.png")
    legend_overlay = original.copy()
    legend_draw = ImageDraw.Draw(legend_overlay)
    for index, values in enumerate(legend_boxes, start=1):
        bx0, by0, bx1, by1 = [int(value) for value in values]
        if bx1 > bx0 and by1 > by0:
            legend_draw.rectangle(
                (bx0, by0, bx1 - 1, by1 - 1), outline=(255, 0, 220), width=2
            )
            legend_draw.text((bx0, by0), f"EXCLUDED {index}", fill=(255, 0, 220))
    legend_overlay.save(output / "05_legend_exclusion_overlay.png")
    palette = [(255, 40, 150), (0, 160, 255), (255, 170, 0), (0, 190, 120),
               (160, 80, 255), (230, 60, 50), (30, 180, 180), (120, 90, 40)]
    combined = original.copy()
    point_fields = ["track_id", "status", "segment_index", "point_index", "pixel_x", "pixel_y",
                    "source_r", "source_g", "source_b", "source_run_width",
                    "mean_contrast", "peak_contrast", "source_pixel_verified"]
    inventory_fields = ["track_id", "status", "eligible_for_review", "point_count",
                        "segment_count", "x_start", "x_end", "y_min", "y_max",
                        "x_coverage_fraction", "active_column_fraction",
                        "line_style_candidate", "confidence", "path_score",
                        "median_source_rgb", "median_run_width", "run_width_cv",
                        "gap_lengths_columns", "segment_lengths_columns", "gap_cv",
                        "segment_length_cv", "median_gap_columns",
                        "median_segment_length_columns", "dash_periodicity_score",
                        "continuation_gaps_columns", "fragment_association",
                        "review_reason", "path_objective"]
    rows = []
    with (output / "all_series_digitized.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=point_fields)
        writer.writeheader()
        for index, track in enumerate(result.get("tracks", [])):
            color = palette[index % len(palette)]
            individual = original.copy()
            segment_map = {
                (int(x), int(y)): sid
                for sid, segment in enumerate(track["segments"]) for x, y in segment
            }
            for point_index, record in enumerate(track["point_records"]):
                x, y = int(record["pixel_x"]), int(record["pixel_y"])
                verified = 0 <= x < width and 0 <= y < height and full_mask[y, x] > 0
                rgb = record["source_rgb"]
                writer.writerow({
                    "track_id": track["track_id"], "status": track["status"],
                    "segment_index": segment_map.get((x, y), -1),
                    "point_index": point_index, "pixel_x": x, "pixel_y": y,
                    "source_r": rgb[0], "source_g": rgb[1], "source_b": rgb[2],
                    "source_run_width": record["source_run_width"],
                    "mean_contrast": record["mean_contrast"],
                    "peak_contrast": record["peak_contrast"],
                    "source_pixel_verified": verified,
                })
                if verified:
                    ImageDraw.Draw(combined).point((x, y), fill=color)
                    ImageDraw.Draw(individual).point((x, y), fill=color)
            individual.save(output / f"track_{track['track_id']}_overlay.png")
            xr, yr = track["x_range"], track["y_range"]
            rows.append({
                "track_id": track["track_id"], "status": track["status"],
                "eligible_for_review": track["eligible_for_review"],
                "point_count": track["point_count"], "segment_count": track["segment_count"],
                "x_start": xr[0], "x_end": xr[1], "y_min": yr[0], "y_max": yr[1],
                "x_coverage_fraction": track["x_coverage_fraction"],
                "active_column_fraction": track["active_column_fraction"],
                "line_style_candidate": track["line_style_candidate"],
                "confidence": track["confidence"], "path_score": track["path_score"],
                "median_source_rgb": json.dumps(track["median_source_rgb"]),
                "median_run_width": track["median_run_width"],
                "run_width_cv": track["run_width_cv"],
                "gap_lengths_columns": json.dumps(track["gap_lengths_columns"]),
                "segment_lengths_columns": json.dumps(track["segment_lengths_columns"]),
                "gap_cv": track.get("gap_cv"),
                "segment_length_cv": track.get("segment_length_cv"),
                "median_gap_columns": track.get("median_gap_columns"),
                "median_segment_length_columns": track.get("median_segment_length_columns"),
                "dash_periodicity_score": track.get("dash_periodicity_score"),
                "continuation_gaps_columns": json.dumps(
                    track.get("continuation_gaps_columns", [])
                ),
                "fragment_association": json.dumps(
                    track.get("fragment_association", {})
                ),
                "review_reason": track.get("review_reason"),
                "path_objective": track.get("path_objective"),
            })
    combined.save(output / "03_reconstructed_trajectories.png")
    combined.save(output / "04_all_series_overlay.png")
    with (output / "trajectory_inventory.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=inventory_fields)
        writer.writeheader()
        writer.writerows(rows)
    result["artifact_summary"] = {
        "output_dir": str(output), "source_image": str(source_path),
        "tracks_written": len(result.get("tracks", [])),
        "review_candidates": result.get("review_candidate_count", 0),
        "track_status_counts": result["track_status_counts"],
    }
    (output / "trajectory_diagnostics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    images = ["01_original.png", "02_candidate_mask.png",
              "03_reconstructed_trajectories.png", "04_all_series_overlay.png",
              "05_legend_exclusion_overlay.png"]
    images += sorted(p.name for p in output.glob("track_TR*_overlay.png"))
    cards = "".join(
        f"<figure><img src='{html.escape(name, quote=True)}' alt='{html.escape(name)}'>"
        f"<figcaption>{html.escape(name)}</figcaption></figure>" for name in images
    )
    table = "".join(
        f"<tr><td>{r['track_id']}</td><td>{r['status']}</td>"
        f"<td>{r['line_style_candidate']}</td><td>{r['point_count']}</td>"
        f"<td>{r['segment_count']}</td><td>{r['x_coverage_fraction']}</td></tr>"
        for r in rows
    )
    document = (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Experimental raster trajectory hypotheses</title>"
        "<style>body{font:15px system-ui,sans-serif;margin:24px;color:#222}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}"
        "figure{margin:0}img{max-width:100%;height:auto;border:1px solid #bbb}"
        "figcaption{margin-top:6px}table{border-collapse:collapse;margin:16px 0}"
        "td,th{border:1px solid #ccc;padding:5px 8px;text-align:left}</style>"
        "<h1>Experimental raster trajectory hypotheses</h1>"
        "<p>Candidate paths only, not accepted scientific measurements. "
        "Every point is a source pixel; no gap interpolation or smoothing.</p>"
        f"<p>Review candidates: {result.get('review_candidate_count', 0)}</p>"
        f"<div class='grid'>{cards}</div><h2>Inventory</h2>"
        "<table><tr><th>ID</th><th>Status</th><th>Style</th><th>Points</th>"
        f"<th>Segments</th><th>X coverage</th></tr>{table}</table>"
        "<p><a href='trajectory_inventory.csv'>Inventory CSV</a> · "
        "<a href='all_series_digitized.csv'>Point CSV</a> · "
        "<a href='trajectory_diagnostics.json'>Diagnostics JSON</a></p></html>"
    )
    (output / "index.html").write_text(document, encoding="utf-8")
    return result
