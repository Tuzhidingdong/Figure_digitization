"""Read-only reproduction of PR31 trajectory fixture checks for acceptance evidence.

Never imports from anything but the PR31 worktree src (PYTHONPATH set by caller).
Writes only into this evidence directory.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scientific_figure_data.trajectory import (
    detect_monotonic_raster_trajectories,
    _associate_dashed_path_fragments,
)

EV = Path(__file__).resolve().parent
PLOT_BOX = (35, 30, 565, 360)


def canvas():
    image = Image.new("RGB", (600, 400), "white")
    return image, ImageDraw.Draw(image)


def dash(draw, fn, color, period=28, length=17):
    for left in range(60, 530, period):
        right = min(left + length, 530)
        draw.line([(x, int(fn(x))) for x in range(left, right)], fill=color, width=3)


def dash_with_one_extended_gap(draw, fn, color):
    starts = [60, 88, 116, 144, 172, 200, 240, 268, 296, 324, 352, 380, 408, 436, 464, 492]
    for left in starts:
        draw.line([(x, int(fn(x))) for x in range(left, left + 17)], fill=color, width=3)


def run(path):
    return detect_monotonic_raster_trajectories(
        path, PLOT_BOX, max_tracks=10, min_active_columns=50
    )


def dump(name, obj):
    with (EV / name).open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)


def track_brief(track):
    keys = [
        "track_id", "status", "eligible_for_review", "review_reason",
        "line_style_candidate", "point_count", "segment_count",
        "x_range", "y_range", "x_coverage_fraction", "dash_periodicity_score",
        "gap_lengths_columns", "segment_lengths_columns", "confidence",
        "continuation_gaps_columns", "continuation_breaks", "fragment_association",
        "source_points_are_mask_members",
    ]
    out = {}
    for key in keys:
        if key in track:
            out[key] = track[key]
    return out


def main():
    report = {"schema": "pr31_specific_checks_v1", "plot_box": list(PLOT_BOX)}

    # Four-path fixture
    image, draw = canvas()
    draw.line([(x, int(260 - 150 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    draw.line([(x, int(300 - 100 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(110, 110, 110), width=3)
    dash_with_one_extended_gap(draw, lambda x: 150 - 50 * (x - 60) / 470, (135, 135, 135))
    dash(draw, lambda x: 180 + 40 * (x - 60) / 470, (160, 160, 160), period=30, length=18)
    four_path = EV / "four_paths.png"
    image.save(four_path)
    result = run(four_path)
    dump("four_path_result.json", result)
    candidates = [t for t in result["tracks"] if t["eligible_for_review"]]
    joined = [t for t in candidates
              if t.get("fragment_association", {}).get("status")
              == "GEOMETRIC_CONTINUATION_CONFIRMED"]
    ambiguous = [t for t in result["tracks"]
                 if t.get("fragment_association", {}).get("status") == "AMBIGUOUS"]
    report["four_path"] = {
        "image": str(four_path),
        "review_candidate_count": len(candidates),
        "styles": [t["line_style_candidate"] for t in candidates],
        "all_source_points_are_mask_members": all(
            t["source_points_are_mask_members"] for t in candidates),
        "candidate_tracks": [track_brief(t) for t in candidates],
        "confirmed_association_count": len(joined),
        "confirmed_associations": [track_brief(t) for t in joined],
        "unresolved_or_ambiguous_tracks": [track_brief(t) for t in ambiguous],
        "flow_diagnostics": result.get("flow_diagnostics"),
        "source_nodes_node_disjoint": result.get("source_nodes_node_disjoint"),
        "source_pixel_integrity": result.get("source_pixel_integrity"),
        "fragment_association_diagnostics": result.get("fragment_association_diagnostics"),
        "all_tracks_brief": [track_brief(t) for t in result["tracks"]],
    }

    # Nearby distinct dashed paths fixture (not merged / not cross-associated)
    image, draw = canvas()
    dash_with_one_extended_gap(draw, lambda x: 180 + 0.03 * (x - 60), (115, 115, 115))
    dash_with_one_extended_gap(draw, lambda x: 190 + 0.03 * (x - 60), (120, 120, 120))
    nearby = EV / "nearby_distinct_dashed_paths.png"
    image.save(nearby)
    result2 = run(nearby)
    dump("nearby_distinct_dashed_result.json", result2)
    coords2 = [(p["pixel_x"], p["pixel_y"])
               for t in result2["tracks"] for p in t["point_records"]]
    cand2 = [t for t in result2["tracks"] if t["eligible_for_review"]]
    report["nearby_distinct_dashed"] = {
        "image": str(nearby),
        "review_candidate_count": len(cand2),
        "all_confirmed": all(
            t.get("fragment_association", {}).get("status")
            == "GEOMETRIC_CONTINUATION_CONFIRMED" for t in cand2),
        "all_gaps_23": all(t.get("continuation_gaps_columns") == [23] for t in cand2),
        "coordinate_count": len(coords2),
        "unique_coordinate_count": len(set(coords2)),
        "node_disjoint_coordinates": len(coords2) == len(set(coords2)),
        "candidate_tracks": [track_brief(t) for t in cand2],
        "all_tracks_brief": [track_brief(t) for t in result2["tracks"]],
        "fragment_association_diagnostics": result2.get("fragment_association_diagnostics"),
    }

    # Ambiguous association direct check
    def fragment(y, start):
        nodes = []
        for left in (start, start + 10, start + 20, start + 30):
            for x in range(left, left + 4):
                nodes.append({
                    "x": x, "y": y, "width": 1, "rgb": [110, 110, 110], "reward": 1.5,
                })
        return {"nodes": nodes, "objective": 10.0}

    paths = [fragment(100, 10), fragment(102, 10), fragment(100, 64), fragment(102, 64)]
    associated, diagnostics = _associate_dashed_path_fragments(paths, 160, 12)
    dump("ambiguous_association_result.json", {
        "associated": associated, "diagnostics": diagnostics,
    })
    report["ambiguous"] = {
        "merged_group_count": diagnostics["merged_group_count"],
        "ambiguous_fragment_count": diagnostics["ambiguous_fragment_count"],
        "status": diagnostics["status"],
        "all_ambiguous": all(
            item["fragment_association"]["status"] == "AMBIGUOUS" for item in associated),
        "all_no_continuation_breaks": all(not item["continuation_breaks"] for item in associated),
        "fragment_indices": [
            item["fragment_association"].get("candidate_fragment_indices")
            for item in associated
        ],
        "diagnostics": diagnostics,
    }

    dump("specific_checks_report.json", report)
    print(json.dumps({
        "four_path_candidates": report["four_path"]["review_candidate_count"],
        "confirmed": report["four_path"]["confirmed_association_count"],
        "node_disjoint": report["four_path"]["flow_diagnostics"]["node_disjoint"],
        "source_node_disjoint": report["four_path"]["source_nodes_node_disjoint"],
        "source_pixel_integrity": report["four_path"]["source_pixel_integrity"],
        "nearby_candidates": report["nearby_distinct_dashed"]["review_candidate_count"],
        "nearby_node_disjoint": report["nearby_distinct_dashed"]["node_disjoint_coordinates"],
        "ambiguous_fragments": report["ambiguous"]["ambiguous_fragment_count"],
    }, indent=2))


if __name__ == "__main__":
    main()
