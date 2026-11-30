from __future__ import annotations

import pytest

from scientific_figure_data.trajectory_association import (
    AssociationConfig,
    associate_fragments,
)


def _fragment(fragment_id: str, x0: int, length: int, y_fn, *, rgb=(120, 120, 120), width=3):
    return {
        "fragment_id": fragment_id,
        "points": [
            {"x": x, "y": int(round(y_fn(x))), "width": width, "rgb": list(rgb),
             "source_marker": f"{fragment_id}:{x}"}
            for x in range(x0, x0 + length)
        ],
    }


def _pairs(result):
    return {
        (item["source_fragment_id"], item["target_fragment_id"])
        for item in result["association_diagnostics"]["proposed_associations"]
        if item["decision"] == "ACCEPTED"
    }


def test_solid_curve_occlusion_fragments_are_associated_without_bridge_points():
    def curve(x):
        return 80 + 0.2 * x
    fragments = [
        _fragment("solid-left", 10, 28, curve),
        _fragment("solid-right", 43, 30, curve),
    ]
    before = [point.copy() for fragment in fragments for point in fragment["points"]]
    result = associate_fragments(fragments)

    assert _pairs(result) == {("solid-left", "solid-right")}
    group = result["grouped_paths"][0]
    assert group["status"] == "ASSOCIATED_OCCLUSION_CANDIDATE"
    assert group["line_style_candidate"] == "SOLID_WITH_OCCLUSION_CANDIDATE"
    assert group["source_fragment_ids"] == ["solid-left", "solid-right"]
    assert [segment["fragment_id"] for segment in group["segments"]] == [
        "solid-left", "solid-right"
    ]
    after = [point for segment in group["segments"] for point in segment["points"]]
    assert after == before
    assert len(after) == sum(len(fragment["points"]) for fragment in fragments)
    assert result["association_diagnostics"]["node_disjoint"] is True


def test_periodic_dashes_are_grouped_but_segment_boundaries_are_preserved():
    def curve(_x):
        return 110
    fragments = [
        _fragment(f"dash-{index}", x0, 18, curve)
        for index, x0 in enumerate((10, 34, 58, 82), start=1)
    ]
    result = associate_fragments(fragments)

    assert _pairs(result) == {
        ("dash-1", "dash-2"), ("dash-2", "dash-3"), ("dash-3", "dash-4")
    }
    group = result["grouped_paths"][0]
    assert group["status"] == "ASSOCIATED_DASHED_CANDIDATE"
    assert group["line_style_candidate"] == "DASHED_CANDIDATE"
    assert len(group["segments"]) == 4
    assert [len(segment["points"]) for segment in group["segments"]] == [18] * 4
    assert group["classification_evidence"]["gap_lengths_columns"] == [6, 6, 6]


def test_two_close_parallel_curves_remain_two_node_disjoint_tracks():
    def curve_a(x):
        return 90 + 0.1 * x
    def curve_b(x):
        return 96 + 0.1 * x
    fragments = [
        _fragment("a-left", 5, 20, curve_a),
        _fragment("b-left", 5, 20, curve_b),
        _fragment("a-right", 30, 20, curve_a),
        _fragment("b-right", 30, 20, curve_b),
    ]
    result = associate_fragments(fragments)

    assert _pairs(result) == {("a-left", "a-right"), ("b-left", "b-right")}
    groups = {tuple(group["source_fragment_ids"]) for group in result["grouped_paths"]}
    assert groups == {("a-left", "a-right"), ("b-left", "b-right")}
    all_nodes = [
        (point["x"], point["y"])
        for group in result["grouped_paths"]
        for segment in group["segments"]
        for point in segment["points"]
    ]
    assert len(all_nodes) == len(set(all_nodes))


def test_crossing_trajectories_follow_tangent_through_geometric_nearest_swap():
    # The two lines cross inside the gap. A nearest-endpoint join would swap
    # identities; tangent + endpoint extrapolation preserve both trajectories.
    fragments = [
        _fragment("rising-in", 20, 21, lambda x: 100 + 0.6 * (x - 45)),
        _fragment("falling-in", 20, 21, lambda x: 100 - 0.6 * (x - 45)),
        _fragment("rising-out", 50, 21, lambda x: 100 + 0.6 * (x - 45)),
        _fragment("falling-out", 50, 21, lambda x: 100 - 0.6 * (x - 45)),
    ]
    result = associate_fragments(fragments)

    assert _pairs(result) == {
        ("rising-in", "rising-out"), ("falling-in", "falling-out")
    }
    groups = {tuple(group["source_fragment_ids"]) for group in result["grouped_paths"]}
    assert groups == {
        ("rising-in", "rising-out"), ("falling-in", "falling-out")
    }
    assert all(group["status"] == "UNRESOLVED_FRAGMENT_PATH" for group in result["grouped_paths"])
    assert all(
        group["line_style_candidate"] == "DISCONTINUOUS_UNRESOLVED"
        for group in result["grouped_paths"]
    )


def test_gridline_or_legend_like_horizontal_fragment_is_not_joined_to_curve():
    fragments = [
        _fragment("curve-piece", 5, 16, lambda x: 70 + 0.25 * x),
        _fragment("legend-rule", 24, 28, lambda _x: 150),
    ]
    result = associate_fragments(fragments)

    assert _pairs(result) == set()
    assert len(result["grouped_paths"]) == 2
    refused = result["association_diagnostics"]["proposed_associations"]
    assert any(item["decision"] == "REFUSED" for item in refused)


def test_ambiguous_fork_is_deliberately_left_unresolved():
    fragments = [
        _fragment("fork-source", 5, 20, lambda _x: 100),
        _fragment("fork-upper", 30, 20, lambda _x: 99),
        _fragment("fork-lower", 30, 20, lambda _x: 101),
    ]
    result = associate_fragments(fragments)

    assert _pairs(result) == set()
    refused = result["association_diagnostics"]["proposed_associations"]
    assert any(
        "AMBIGUOUS_BEST_MATCH" in item.get("refusal_reasons", [])
        for item in refused
    )
    assert all(group["status"] == "UNRESOLVED_FRAGMENT_PATH" for group in result["grouped_paths"])


def test_node_overlap_is_rejected_before_association():
    fragments = [
        _fragment("left", 5, 10, lambda _x: 20),
        _fragment("overlap", 14, 10, lambda _x: 20),
    ]
    with pytest.raises(ValueError, match="node overlap"):
        associate_fragments(fragments)


def test_evidence_contains_features_competitors_and_provenance():
    def curve(x):
        return 40 + 0.1 * x
    result = associate_fragments([
        _fragment("first", 0, 20, curve),
        _fragment("second", 25, 20, curve),
    ])
    evidence = result["association_diagnostics"]["proposed_associations"][0]

    assert evidence["decision"] == "ACCEPTED"
    assert evidence["source_fragment_id"] == "first"
    assert evidence["target_fragment_id"] == "second"
    assert evidence["features"]["horizontal_gap_columns"] == 5
    assert evidence["features"]["source_fragment_length_columns"] == 20
    assert evidence["features"]["gap_to_shorter_fragment_length_ratio"] == 0.25
    assert "tangent_difference_deg" in evidence["features"]
    assert "rgb_distance" in evidence["features"]
    assert "relative_run_width_difference" in evidence["features"]
    assert "best_cost_margin" in evidence
    assert result["grouped_paths"][0]["source_fragment_ids"] == ["first", "second"]


def test_input_contract_rejects_non_monotonic_or_missing_point_evidence():
    invalid_order = _fragment("bad-order", 5, 5, lambda _x: 10)
    invalid_order["points"][2]["x"] = invalid_order["points"][1]["x"]
    with pytest.raises(ValueError, match="strictly increasing"):
        associate_fragments([invalid_order])

    missing_rgb = _fragment("missing-rgb", 5, 5, lambda _x: 10)
    del missing_rgb["points"][0]["rgb"]
    with pytest.raises(ValueError, match="require x, y, width and rgb"):
        associate_fragments([missing_rgb])


def test_config_is_explicit_and_candidate_budget_counts_only_feasible_gaps():
    with pytest.raises(ValueError, match="max_fragments must be positive"):
        AssociationConfig(max_fragments=0)
    fragments = [
        _fragment("near-one", 0, 4, lambda _x: 10),
        _fragment("near-two", 10, 4, lambda _x: 10),
        _fragment("far-one", 200, 4, lambda _x: 10),
        _fragment("far-two", 300, 4, lambda _x: 10),
    ]
    result = associate_fragments(
        fragments, config=AssociationConfig(max_candidate_pairs=1)
    )
    assert result["association_diagnostics"]["candidate_pair_count"] == 1
    with pytest.raises(ValueError, match="candidate-pair budget exceeded"):
        associate_fragments(
            [
                _fragment("one", 0, 4, lambda _x: 10),
                _fragment("two", 10, 4, lambda _x: 10),
                _fragment("three", 20, 4, lambda _x: 10),
            ],
            config=AssociationConfig(max_candidate_pairs=1),
        )


def test_fragment_with_internal_empty_columns_is_rejected_not_counted_as_stroke_length():
    sparse = _fragment("sparse-source-stroke", 10, 9, lambda _x: 42)
    sparse["points"].pop(4)

    with pytest.raises(ValueError, match="contiguous source stroke"):
        associate_fragments([sparse])
