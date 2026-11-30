"""Conservative, standalone association of raster trajectory fragments.

The module consumes already-extracted source-pixel points and never generates,
interpolates, smooths, or moves pixels. Accepted fragments remain separate
segments with original IDs and point records preserved verbatim.
"""
from __future__ import annotations

import itertools
import math
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AssociationConfig:
    """Documented hard gates and bounded-work limits for fragment matching."""

    tangent_window: int = 6
    max_gap_columns: int = 40
    max_vertical_residual_px: float = 4.0
    max_tangent_angle_deg: float = 28.0
    max_curvature_delta: float = 0.75
    max_rgb_distance: float = 55.0
    max_relative_width_delta: float = 0.75
    max_pair_cost: float = 0.62
    min_best_cost_margin: float = 0.08
    max_fragments: int = 500
    max_candidate_pairs: int = 10000

    def __post_init__(self):
        for name in ("max_fragments", "max_candidate_pairs", "max_gap_columns", "tangent_window"):
            if getattr(self, name) < (2 if name == "tangent_window" else 1):
                raise ValueError(f"{name} must be positive")
        for name in ("max_vertical_residual_px", "max_tangent_angle_deg",
                     "max_curvature_delta", "max_rgb_distance",
                     "max_relative_width_delta", "max_pair_cost",
                     "min_best_cost_margin"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")


def _median(values: Sequence[float]) -> float:
    return float(statistics.median(values))


def _prepare(fragments: Sequence[Mapping[str, Any]], cfg: AssociationConfig):
    if isinstance(fragments, (str, bytes)) or not isinstance(fragments, Sequence):
        raise TypeError("fragments must be a sequence")
    if len(fragments) > cfg.max_fragments:
        raise ValueError("fragment budget exceeded")
    result, ids, nodes = [], set(), set()
    for raw in fragments:
        if not isinstance(raw, Mapping):
            raise TypeError("each fragment must be a mapping")
        fid = str(raw.get("fragment_id", "")).strip()
        pts = raw.get("points")
        if not fid or fid in ids:
            raise ValueError("fragment IDs must be non-empty and unique")
        if isinstance(pts, (str, bytes)) or not isinstance(pts, Sequence) or len(pts) < 2:
            raise ValueError(f"fragment {fid} needs at least two points")
        ids.add(fid)
        points, widths, colours = [], [], []
        for p in pts:
            if not isinstance(p, Mapping):
                raise TypeError("point must be a mapping")
            try:
                x, y, width = float(p["x"]), float(p["y"]), float(p["width"])
                rgb = tuple(float(c) for c in p["rgb"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"points require x, y, width and rgb in fragment {fid}") from exc
            if (not math.isfinite(x + y + width) or not x.is_integer() or not y.is_integer()
                    or width <= 0 or len(rgb) != 3
                    or any(not math.isfinite(c) or c < 0 or c > 255 for c in rgb)):
                raise ValueError(f"invalid coordinates, width, or RGB in fragment {fid}")
            coord = (int(x), int(y))
            if points and coord[0] <= int(points[-1]["x"]):
                raise ValueError(f"fragment {fid} x coordinates must be strictly increasing")
            if points and coord[0] != int(points[-1]["x"]) + 1:
                raise ValueError(
                    f"fragment {fid} must be one contiguous source stroke; "
                    "split internal x gaps into separately identified fragments"
                )
            if coord in nodes:
                raise ValueError(
                    f"node overlap: source node {coord} appears in more than one fragment"
                )
            nodes.add(coord)
            points.append(deepcopy(dict(p)))
            widths.append(width)
            colours.append(rgb)
        result.append({
            "fragment_id": fid, "points": points,
            "x0": int(points[0]["x"]), "x1": int(points[-1]["x"]),
            "y0": int(points[0]["y"]), "y1": int(points[-1]["y"]),
            "length": len(points),
            "width": _median(widths),
            "rgb": tuple(_median([c[i] for c in colours]) for i in range(3)),
        })
    return sorted(result, key=lambda f: (f["x0"], f["y0"], f["fragment_id"]))


def _slope(points, end: bool, window: int) -> float:
    sample = points[-window:] if end else points[:window]
    xs, ys = [p["x"] for p in sample], [p["y"] for p in sample]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 1e-12:
        raise ValueError("cannot estimate tangent for constant-x fragment")
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _curvature(points, end: bool, window: int) -> float:
    sample = points[-window:] if end else points[:window]
    slopes = [(b["y"] - a["y"]) / (b["x"] - a["x"]) for a, b in itertools.pairwise(sample)]
    changes = [abs(b - a) for a, b in itertools.pairwise(slopes)]
    return _median(changes) if changes else 0.0


def _evidence(a, b, cfg):
    dx = b["x0"] - a["x1"]
    gap = dx - 1
    sa = _slope(a["points"], True, cfg.tangent_window)
    sb = _slope(b["points"], False, cfg.tangent_window)
    angle = abs(math.degrees(math.atan(sa) - math.atan(sb)))
    angle = min(angle, 180.0 - angle)
    residual = abs(b["y0"] - (a["y1"] + sa * dx))
    ca, cb = _curvature(a["points"], True, cfg.tangent_window), _curvature(
        b["points"], False, cfg.tangent_window
    )
    curvature = abs(ca - cb)
    rgb = math.sqrt(sum((a["rgb"][i] - b["rgb"][i]) ** 2 for i in range(3)) / 3)
    width = abs(a["width"] - b["width"]) / max(1.0, a["width"], b["width"])
    limits = [
        (0 <= gap <= cfg.max_gap_columns, "ENDPOINT_GAP_OUT_OF_RANGE"),
        (residual <= cfg.max_vertical_residual_px, "ENDPOINT_EXTRAPOLATION_RESIDUAL_EXCEEDED"),
        (angle <= cfg.max_tangent_angle_deg, "TANGENT_DISAGREEMENT_EXCEEDED"),
        (curvature <= cfg.max_curvature_delta, "CURVATURE_DISAGREEMENT_EXCEEDED"),
        (rgb <= cfg.max_rgb_distance, "SOURCE_RGB_MISMATCH"),
        (width <= cfg.max_relative_width_delta, "RUN_WIDTH_MISMATCH"),
    ]
    refused = [reason for passed, reason in limits if not passed]
    terms = {
        "gap": gap / max(1, cfg.max_gap_columns),
        "endpoint_residual": residual / max(1e-9, cfg.max_vertical_residual_px),
        "tangent": angle / max(1e-9, cfg.max_tangent_angle_deg),
        "curvature": curvature / max(1e-9, cfg.max_curvature_delta),
        "rgb": rgb / max(1e-9, cfg.max_rgb_distance),
        "run_width": width / max(1e-9, cfg.max_relative_width_delta),
    }
    cost = (0.18 * terms["gap"] + 0.25 * terms["endpoint_residual"]
            + 0.20 * terms["tangent"] + 0.10 * terms["curvature"]
            + 0.15 * terms["rgb"] + 0.12 * terms["run_width"])
    details = {
        "horizontal_gap_columns": gap,
        "source_fragment_length_columns": a["length"],
        "target_fragment_length_columns": b["length"],
        "gap_to_shorter_fragment_length_ratio": round(
            gap / max(1, min(a["length"], b["length"])), 6
        ),
        "endpoint_distance_px": round(math.hypot(dx, b["y0"] - a["y1"]), 4),
        "endpoint_extrapolation_residual_px": round(residual, 4),
        "source_end_slope": round(sa, 6), "target_start_slope": round(sb, 6),
        "tangent_difference_deg": round(angle, 4),
        "source_end_curvature": round(ca, 6), "target_start_curvature": round(cb, 6),
        "curvature_difference": round(curvature, 6),
        "source_median_rgb": [round(x, 3) for x in a["rgb"]],
        "target_median_rgb": [round(x, 3) for x in b["rgb"]],
        "rgb_distance": round(rgb, 4), "source_median_run_width": round(a["width"], 4),
        "target_median_run_width": round(b["width"], 4),
        "relative_run_width_difference": round(width, 6),
        "normalised_cost_terms": {k: round(v, 6) for k, v in terms.items()},
    }
    return details, refused, cost


def _unique_best(edge, alternatives, margin):
    ranked = sorted(alternatives, key=lambda e: (e["cost"], e["target_fragment_id"]))
    best = ranked[0]
    is_best = (best["source_fragment_id"], best["target_fragment_id"]) == (
        edge["source_fragment_id"], edge["target_fragment_id"]
    )
    if not is_best:
        return False, False, [e["target_fragment_id"] for e in ranked], None
    runner = next((e for e in ranked[1:] if (
        e["source_fragment_id"], e["target_fragment_id"]
    ) != (edge["source_fragment_id"], edge["target_fragment_id"])), None)
    delta = None if runner is None else runner["cost"] - edge["cost"]
    return runner is None or delta >= margin, True, [
        e["target_fragment_id"] for e in ranked[1:]
    ], None if delta is None else round(delta, 6)


def _cv(values):
    return (statistics.pstdev(values) / statistics.mean(values)
            if len(values) > 1 and statistics.mean(values) else None)


def _classify(chain):
    lengths = [f["length"] for f in chain]
    gaps = [chain[i + 1]["x0"] - chain[i]["x1"] - 1 for i in range(len(chain) - 1)]
    gc, lc = _cv(gaps), _cv(lengths)
    med_gap, med_len = _median(gaps), _median(lengths)
    ratio = med_gap / max(1.0, med_len)
    dashed = (len(chain) >= 3 and all(g > 0 for g in gaps) and gc is not None and lc is not None
              and gc <= 0.55 and lc <= 0.60 and 0.20 <= ratio <= 1.80)
    solid = (len(chain) >= 2 and min(lengths) >= 12 and all(g > 0 for g in gaps)
             and ratio <= 0.25)
    if dashed:
        style, status, rule = (
            "DASHED_CANDIDATE", "ASSOCIATED_DASHED_CANDIDATE",
            "regular_periodic_segments",
        )
    elif solid:
        style, status, rule = (
            "SOLID_WITH_OCCLUSION_CANDIDATE", "ASSOCIATED_OCCLUSION_CANDIDATE",
            "long_segments_with_short_occlusion_gaps",
        )
    else:
        style, status, rule = (
            "DISCONTINUOUS_UNRESOLVED", "UNRESOLVED_FRAGMENT_PATH",
            "insufficient_or_irregular_fragment_evidence",
        )
    return {
        "line_style_candidate": style, "status": status,
        "segment_lengths_columns": lengths, "gap_lengths_columns": gaps,
        "gap_cv": None if gc is None else round(gc, 6),
        "segment_length_cv": None if lc is None else round(lc, 6),
        "median_gap_to_segment_length_ratio": round(ratio, 6),
        "classification_rule": rule,
    }


def associate_fragments(
    fragments: Sequence[Mapping[str, Any]], *, config: AssociationConfig | None = None
) -> dict[str, Any]:
    """Return conservative fragment groups and machine-readable pair evidence.

    Input fragments have 'fragment_id' and 'points'; every point has x, y,
    width and rgb. Output paths preserve each original fragment as a segment.
    """
    cfg = config or AssociationConfig()
    if cfg.tangent_window < 2 or cfg.max_gap_columns < 1 or cfg.max_candidate_pairs < 1:
        raise ValueError("invalid matching window or resource budget")
    fs = _prepare(fragments, cfg)
    candidates, diagnostics = [], []
    candidate_pair_count = 0
    for index, a in enumerate(fs):
        # Only count forward, gap-bounded pairs. Distant or overlapping pairs
        # cannot be continuations and must not consume the scoring budget.
        for b in fs[index + 1:]:
            if b["x0"] > a["x1"] + cfg.max_gap_columns + 1:
                break
            if b["x0"] <= a["x1"]:
                continue
            candidate_pair_count += 1
            if candidate_pair_count > cfg.max_candidate_pairs:
                raise ValueError("candidate-pair budget exceeded")
            features, refused, cost = _evidence(a, b, cfg)
            item = {
                "source_fragment_id": a["fragment_id"],
                "target_fragment_id": b["fragment_id"], "features": features,
                "cost": round(cost, 6), "confidence": round(max(0.0, 1.0 - cost), 6),
                "decision_rule": "reciprocal_unique_best_with_margin",
                "competing_alternatives": {"source_side": [], "target_side": []},
                "best_cost_margin": {"source_side": None, "target_side": None},
            }
            if refused or cost > cfg.max_pair_cost:
                item["decision"] = "REFUSED"
                item["refusal_reasons"] = refused or ["PAIR_COST_EXCEEDED"]
                diagnostics.append(item)
            else:
                candidates.append(item)
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for e in candidates:
        outgoing[e["source_fragment_id"]].append(e)
        incoming[e["target_fragment_id"]].append(e)
    accepted = []
    for e in candidates:
        rev = {
            **e, "source_fragment_id": e["target_fragment_id"],
            "target_fragment_id": e["source_fragment_id"],
        }
        src_ok, src_best, src_alt, src_margin = _unique_best(
            e, outgoing[e["source_fragment_id"]], cfg.min_best_cost_margin
        )
        reverse_options = [
            dict(
                x, source_fragment_id=x["target_fragment_id"],
                target_fragment_id=x["source_fragment_id"],
            )
            for x in incoming[e["target_fragment_id"]]
        ]
        dst_ok, dst_best, dst_alt, dst_margin = _unique_best(
            rev, reverse_options, cfg.min_best_cost_margin
        )
        e["competing_alternatives"] = {"source_side": src_alt, "target_side": dst_alt}
        e["best_cost_margin"] = {"source_side": src_margin, "target_side": dst_margin}
        if src_ok and dst_ok:
            e["decision"], e["refusal_reasons"] = "ACCEPTED", []
            accepted.append(e)
        else:
            reasons = []
            if not src_best:
                reasons.append("NOT_BEST_OUTGOING_CONTINUATION")
            elif not src_ok:
                reasons.append("AMBIGUOUS_BEST_MATCH")
                reasons.append("SOURCE_HAS_COMPETING_SUCCESSOR")
            if not dst_best:
                reasons.append("NOT_BEST_INCOMING_PREDECESSOR")
            elif not dst_ok:
                reasons.append("AMBIGUOUS_BEST_MATCH")
                reasons.append("TARGET_HAS_COMPETING_PREDECESSOR")
            e["decision"], e["refusal_reasons"] = "REFUSED", reasons
        diagnostics.append(e)
    successor = {e["source_fragment_id"]: e["target_fragment_id"] for e in accepted}
    predecessor = {e["target_fragment_id"]: e["source_fragment_id"] for e in accepted}
    by_id = {f["fragment_id"]: f for f in fs}
    edge_map = {(e["source_fragment_id"], e["target_fragment_id"]): e for e in accepted}
    groups, visited = [], set()
    for f in fs:
        start = f["fragment_id"]
        if start in predecessor:
            continue
        chain_ids, current = [], start
        while current not in visited:
            visited.add(current)
            chain_ids.append(current)
            if current not in successor:
                break
            current = successor[current]
        chain = [by_id[x] for x in chain_ids]
        cls = _classify(chain) if len(chain) > 1 else {
            "line_style_candidate": "UNRESOLVED_SINGLE_FRAGMENT",
            "status": "UNRESOLVED_FRAGMENT_PATH", "segment_lengths_columns": [chain[0]["length"]],
            "gap_lengths_columns": [], "classification_rule": "no_accepted_continuation",
        }
        evidence = [edge_map[(a, b)] for a, b in itertools.pairwise(chain_ids)]
        groups.append({
            "track_id": f"FA{len(groups) + 1:03d}", "status": cls["status"],
            "association_status": "ASSOCIATED" if len(chain_ids) > 1 else "UNASSOCIATED",
            "line_style_candidate": cls["line_style_candidate"],
            "source_fragment_ids": chain_ids,
            "segments": [
                {"fragment_id": x["fragment_id"], "points": deepcopy(x["points"])}
                for x in chain
            ],
            "association_evidence": deepcopy(evidence), "classification_evidence": cls,
            "confidence": min((e["confidence"] for e in evidence), default=None),
        })
    if visited != set(by_id):
        raise RuntimeError("association chain decomposition lost a fragment")
    output_nodes = [(p["x"], p["y"]) for g in groups for s in g["segments"] for p in s["points"]]
    if len(output_nodes) != len(set(output_nodes)):
        raise RuntimeError("association output is not node-disjoint")
    diagnostics.sort(key=lambda x: (x["source_fragment_id"], x["target_fragment_id"]))
    return {
        "schema_version": "1.0", "status": "PASS", "grouped_paths": groups,
        "association_diagnostics": {
            "config": asdict(cfg), "input_fragment_count": len(fs), "group_count": len(groups),
            "candidate_pair_count": candidate_pair_count,
            "accepted_association_count": len(accepted),
            "refused_or_rejected_pair_count": sum(x["decision"] == "REFUSED" for x in diagnostics),
            "node_disjoint": True, "source_point_count": len(output_nodes),
            "proposed_associations": diagnostics,
        },
    }
