from __future__ import annotations

import csv
import importlib
import json
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ImageDraw = pytest.importorskip("PIL.ImageDraw")

trajectory = importlib.import_module("scientific_figure_data.trajectory")
detect_monotonic_raster_trajectories = trajectory.detect_monotonic_raster_trajectories
write_trajectory_artifacts = trajectory.write_trajectory_artifacts

PLOT_BOX = (35, 30, 565, 360)


def _canvas():
    image = Image.new("RGB", (600, 400), "white")
    return image, ImageDraw.Draw(image)


def _dash(draw, fn, color, period=28, length=17):
    for left in range(60, 530, period):
        right = min(left + length, 530)
        draw.line([(x, int(fn(x))) for x in range(left, right)], fill=color, width=3)


def _run(path):
    return detect_monotonic_raster_trajectories(
        path, PLOT_BOX, max_tracks=10, min_active_columns=50
    )


def test_two_solid_traces_are_separated(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(260 - 150 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    draw.line([(x, int(300 - 100 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(110, 110, 110), width=3)
    path = tmp_path / "two_solid.png"
    image.save(path)
    candidates = [t for t in _run(path)["tracks"] if t["eligible_for_review"]]
    assert len(candidates) == 2
    assert all(t["line_style_candidate"] == "SOLID_CANDIDATE" for t in candidates)
    assert all(t["x_coverage_fraction"] >= 0.80 for t in candidates)


def test_solid_and_dashed_paths_keep_real_gaps(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(260 - 150 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    _dash(draw, lambda x: 150 - 50 * (x - 60) / 470, (110, 110, 110))
    path = tmp_path / "solid_dashed.png"
    image.save(path)
    candidates = [t for t in _run(path)["tracks"] if t["eligible_for_review"]]
    assert len(candidates) == 2
    dashed = next(t for t in candidates if t["line_style_candidate"] == "DASHED_CANDIDATE")
    assert dashed["segment_count"] >= 10
    assert dashed["gap_lengths_columns"]


def test_four_mixed_paths_are_independently_traced(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(260 - 150 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    draw.line([(x, int(300 - 100 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(110, 110, 110), width=3)
    _dash_with_one_extended_gap(
        draw, lambda x: 150 - 50 * (x - 60) / 470, (135, 135, 135)
    )
    _dash(draw, lambda x: 180 + 40 * (x - 60) / 470, (160, 160, 160),
          period=30, length=18)
    path = tmp_path / "four_paths.png"
    image.save(path)
    result = _run(path)
    candidates = [t for t in result["tracks"] if t["eligible_for_review"]]
    assert len(candidates) == 4, result
    styles = [t["line_style_candidate"] for t in candidates]
    assert sum(s.startswith("SOLID") for s in styles) == 2
    assert sum(s == "DASHED_CANDIDATE" for s in styles) == 2
    assert all(t["source_points_are_mask_members"] for t in candidates)
    joined = [
        track for track in candidates
        if track["fragment_association"]["status"] == "GEOMETRIC_CONTINUATION_CONFIRMED"
    ]
    assert len(joined) == 1, result
    assert joined[0]["continuation_gaps_columns"] == [23]
    refused = result["fragment_association_diagnostics"]["refused_matches"]
    false_join = next(item for item in refused if item["gap_columns"] == 22)
    assert false_join["refusal_reason"] == "INCOMPLETE_BOUNDARY_DASH_RUN"
    assert false_join["source_boundary_dash"]["boundary_run_columns"] == 8
    assert false_join["source_boundary_dash"]["boundary_run_ratio"] < 0.65
    incomplete = [
        track for track in result["tracks"]
        if track["review_reason"] == "INCOMPLETE_BOUNDARY_DASH_RUN"
    ]
    assert len(incomplete) == 1
    assert incomplete[0]["status"] == "UNRESOLVED_FRAGMENT_PATH"
    assert not incomplete[0]["eligible_for_review"]
    assert joined[0]["gap_lengths_columns"].count(23) == 1
    assert result["flow_diagnostics"]["node_disjoint"] is True
    assert result["source_nodes_node_disjoint"] is True
    assert result["source_pixel_integrity"]["status"] == "PASS"
    assert result["source_pixel_integrity"]["generated_pixels"] == 0
    assert result["source_pixel_integrity"]["interpolated_pixels"] == 0


def test_crossing_paths_are_not_collapsed(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(270 - 170 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    draw.line([(x, int(80 + 180 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(110, 110, 110), width=3)
    path = tmp_path / "crossing.png"
    image.save(path)
    candidates = [t for t in _run(path)["tracks"] if t["eligible_for_review"]]
    assert len(candidates) == 2
    assert all(t["point_count"] > 350 for t in candidates)


def test_short_legend_swatches_are_not_full_tracks(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(250 - 130 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(210, 30, 40), width=3)
    for y, color in ((295, (100, 100, 100)), (310, (130, 130, 130)), (325, (160, 160, 160))):
        draw.line((390, y, 420, y), fill=color, width=3)
    path = tmp_path / "legend.png"
    image.save(path)
    candidates = [t for t in _run(path)["tracks"] if t["eligible_for_review"]]
    assert len(candidates) == 1


def test_blank_plot_returns_no_candidates(tmp_path: Path):
    image, _ = _canvas()
    path = tmp_path / "blank.png"
    image.save(path)
    result = _run(path)
    assert result["status"] == "NO_TRAJECTORY_CANDIDATES"
    assert result["tracks"] == []


def test_artifact_writer_checks_source_pixels_and_refuses_overwrite(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(240 - 100 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(180, 60, 60), width=3)
    source = tmp_path / "source.png"
    image.save(source)
    output = tmp_path / "review"
    result = write_trajectory_artifacts(source, PLOT_BOX, output, min_active_columns=50)
    assert (output / "index.html").is_file()
    assert (output / "04_all_series_overlay.png").is_file()
    assert result["source_pixel_integrity"]["status"] == "PASS"
    with pytest.raises(FileExistsError):
        write_trajectory_artifacts(source, PLOT_BOX, output)


def test_cli_accepts_trace_image_command():
    from scientific_figure_data.cli import build_parser

    args = build_parser().parse_args([
        "trace-image", "figure.png", "--plot-box", "1", "2", "300", "220",
        "--out", "review",
    ])
    assert args.command == "trace-image"
    assert args.plot_box == [1.0, 2.0, 300.0, 220.0]

def test_short_regular_dash_pattern_is_reviewable_below_solid_point_threshold(tmp_path: Path):
    image, draw = _canvas()
    for left in (80, 106, 132, 158):
        draw.line((left, 250, left + 15, 247), fill=(110, 110, 110), width=3)
    path = tmp_path / "short_regular_dash.png"
    image.save(path)
    result = _run(path)
    candidates = [track for track in result["tracks"] if track["eligible_for_review"]]
    assert len(candidates) == 1, result
    assert candidates[0]["line_style_candidate"] == "DASHED_CANDIDATE"
    assert candidates[0]["point_count"] < max(50, round(530 * 0.18))
    assert candidates[0]["review_reason"] == "PERIODIC_DASH_PATTERN"


def test_irregular_fragment_path_is_not_promoted_by_coverage_alone():
    from scientific_figure_data.trajectory import _stats

    spans = [(20, 8), (33, 3), (66, 15), (82, 1), (121, 6)]
    nodes = []
    for left, length in spans:
        for x in range(left, left + length):
            nodes.append({
                "x": x, "y": 180 - (x // 20), "width": 3,
                "rgb": [130, 130, 130], "reward": 1.5,
            })
    stats = _stats(nodes, 160)
    assert stats["line_style_candidate"] == "DISCONTINUOUS_UNRESOLVED"
    assert stats["dash_periodicity_score"] < 0.30


def test_global_path_selection_is_node_disjoint(tmp_path: Path):
    image, draw = _canvas()
    draw.line([(x, int(260 - 150 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(220, 30, 40), width=3)
    draw.line([(x, int(300 - 100 * (x - 60) / 470)) for x in range(60, 531)],
              fill=(110, 110, 110), width=3)
    path = tmp_path / "global_node_disjoint.png"
    image.save(path)
    result = _run(path)
    assert result["flow_diagnostics"]["status"] == "PASS"
    assert result["flow_diagnostics"]["node_disjoint"] is True
    coordinates = [
        (point["pixel_x"], point["pixel_y"])
        for track in result["tracks"] for point in track["point_records"]
    ]
    assert len(coordinates) == len(set(coordinates))



def _dash_with_one_extended_gap(draw, fn, color):
    starts = [60, 88, 116, 144, 172, 200, 240, 268, 296, 324, 352, 380, 408, 436, 464, 492]
    for left in starts:
        draw.line(
            [(x, int(fn(x))) for x in range(left, left + 17)],
            fill=color, width=3,
        )


def test_nearby_distinct_dashed_paths_are_not_cross_associated(tmp_path: Path):
    image, draw = _canvas()
    _dash_with_one_extended_gap(
        draw, lambda x: 180 + 0.03 * (x - 60), (115, 115, 115)
    )
    _dash_with_one_extended_gap(
        draw, lambda x: 190 + 0.03 * (x - 60), (120, 120, 120)
    )
    path = tmp_path / "nearby_distinct_dashed_paths.png"
    image.save(path)

    result = _run(path)
    candidates = [track for track in result["tracks"] if track["eligible_for_review"]]
    assert len(candidates) == 2, result
    assert all(
        track["fragment_association"]["status"] == "GEOMETRIC_CONTINUATION_CONFIRMED"
        for track in candidates
    )
    assert all(track["continuation_gaps_columns"] == [23] for track in candidates)
    coordinates = [
        (point["pixel_x"], point["pixel_y"])
        for track in result["tracks"] for point in track["point_records"]
    ]
    assert len(coordinates) == len(set(coordinates))


def test_ambiguous_dashed_fragment_association_remains_unresolved():
    from scientific_figure_data.trajectory import _associate_dashed_path_fragments

    def fragment(y: int, start: int) -> dict:
        nodes = []
        for left in (start, start + 10, start + 20, start + 30):
            for x in range(left, left + 4):
                nodes.append({
                    "x": x, "y": y, "width": 1,
                    "rgb": [110, 110, 110], "reward": 1.5,
                })
        return {"nodes": nodes, "objective": 10.0}

    paths = [
        fragment(100, 10),
        fragment(102, 10),
        fragment(100, 64),
        fragment(102, 64),
    ]
    associated, diagnostics = _associate_dashed_path_fragments(paths, 160, 12)

    assert diagnostics["merged_group_count"] == 0
    assert diagnostics["ambiguous_fragment_count"] == 4
    assert all(
        item["fragment_association"]["status"] == "AMBIGUOUS"
        for item in associated
    )
    assert all(not item["continuation_breaks"] for item in associated)


def test_status_diagnostics_and_csv_artifacts_agree(tmp_path: Path, monkeypatch):
    from scientific_figure_data import trajectory

    image, draw = _canvas()
    fixture_tracks = []
    fixture_specs = [
        ("TR01", "CANDIDATE_REVIEW", 120, (210, 30, 40)),
        ("TR02", "UNRESOLVED_FRAGMENT_PATH", 160, (110, 110, 110)),
        ("TR03", "REJECTED_WEAK_PATH", 200, (30, 80, 210)),
    ]
    for track_id, status, y, color in fixture_specs:
        draw.point((100, y), fill=color)
        point = {
            "pixel_x": 100, "pixel_y": y, "source_rgb": list(color),
            "source_run_width": 1, "mean_contrast": 100.0, "peak_contrast": 100.0,
        }
        fixture_tracks.append({
            "track_id": track_id,
            "status": status,
            "fragment_association": {
                "status": "AMBIGUOUS"
                if status == "UNRESOLVED_FRAGMENT_PATH" else "NOT_ASSOCIATED"
            },
            "eligible_for_review": status == "CANDIDATE_REVIEW",
            "review_reason": "STATUS_FIXTURE",
            "segments": [[[100, y]]],
            "point_records": [point],
            "source_points_are_mask_members": True,
            "point_count": 1,
            "segment_count": 1,
            "x_range": [100, 100],
            "y_range": [y, y],
            "x_coverage_fraction": 0.1,
            "active_column_fraction": 1.0,
            "line_style_candidate": "SOLID_CANDIDATE",
            "confidence": 0.5,
            "path_score": 1.0,
            "path_objective": 1.0,
            "median_source_rgb": list(color),
            "median_run_width": 1.0,
            "run_width_cv": 0.0,
            "gap_lengths_columns": [],
            "segment_lengths_columns": [1],
            "gap_cv": None,
            "segment_length_cv": None,
            "median_gap_columns": 0.0,
            "median_segment_length_columns": 1.0,
            "dash_periodicity_score": 0.0,
        })

    source = tmp_path / "status_fixture.png"
    image.save(source)
    expected_counts = {
        "CANDIDATE_REVIEW": 1,
        "UNRESOLVED_FRAGMENT_PATH": 1,
        "REJECTED_WEAK_PATH": 1,
    }
    mocked_result = {
        "status": "CANDIDATE_TRACKS_FOUND",
        "review_candidate_count": 1,
        "tracks": fixture_tracks,
        "parameters": {"min_contrast": 12.0, "boundary_exclusion_fraction": 0.012},
        "source_pixel_integrity": {
            "status": "PASS", "generated_pixels": 0, "interpolated_pixels": 0,
        },
    }
    monkeypatch.setattr(
        trajectory, "detect_monotonic_raster_trajectories",
        lambda *_args, **_kwargs: mocked_result,
    )

    output = tmp_path / "status_review"
    result = trajectory.write_trajectory_artifacts(source, PLOT_BOX, output)

    diagnostics = json.loads((output / "trajectory_diagnostics.json").read_text(
        encoding="utf-8"
    ))
    with (output / "trajectory_inventory.csv").open(encoding="utf-8", newline="") as stream:
        inventory = list(csv.DictReader(stream))
    with (output / "all_series_digitized.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        points = list(csv.DictReader(stream))

    expected_by_track = {track_id: status for track_id, status, _, _ in fixture_specs}
    inventory_statuses = {row["track_id"]: row["status"] for row in inventory}
    point_statuses = {row["track_id"]: row["status"] for row in points}
    json_statuses = {
        track["track_id"]: track["status"] for track in diagnostics["tracks"]
    }
    observed_counts = dict(Counter(inventory_statuses.values()))

    assert inventory_statuses == expected_by_track
    assert point_statuses == expected_by_track
    assert json_statuses == expected_by_track
    assert diagnostics["track_status_counts"] == expected_counts
    assert diagnostics["artifact_summary"]["track_status_counts"] == expected_counts
    assert result["track_status_counts"] == expected_counts
    assert observed_counts == expected_counts
    assert sum(diagnostics["track_status_counts"].values()) == len(diagnostics["tracks"])
    assert diagnostics["candidate_review_track_ids"] == ["TR01"]
    assert diagnostics["non_review_candidate_track_ids"] == ["TR02", "TR03"]
    assert diagnostics["unresolved_fragment_track_ids"] == ["TR02"]
    assert diagnostics["rejected_candidate_track_ids"] == ["TR03"]
    candidate_ids = set(diagnostics["candidate_review_track_ids"])
    unresolved_ids = set(diagnostics["unresolved_fragment_track_ids"])
    rejected_ids = set(diagnostics["rejected_candidate_track_ids"])
    assert candidate_ids.isdisjoint(unresolved_ids)
    assert candidate_ids.isdisjoint(rejected_ids)
    assert unresolved_ids.isdisjoint(rejected_ids)
    assert candidate_ids | unresolved_ids | rejected_ids == set(expected_by_track)
    assert "TR02" not in diagnostics["rejected_candidate_track_ids"]
    assert diagnostics["track_status_semantics"] == trajectory._TRACK_STATUS_SEMANTICS
    assert diagnostics["tracks"][1]["fragment_association"]["status"] == "AMBIGUOUS"
    assert all(
        track["status"] in trajectory._TRACK_STATUS_SEMANTICS
        for track in diagnostics["tracks"]
    )



def test_track_status_helpers_reject_undeclared_top_level_status():
    tracks = [
        {"track_id": "TR01", "status": "CANDIDATE_REVIEW"},
        {"track_id": "TR99", "status": "UNDECLARED_TEST_STATUS"},
    ]

    with pytest.raises(ValueError, match="UNDECLARED_TEST_STATUS"):
        trajectory._track_status_counts(tracks)

    with pytest.raises(ValueError, match="UNDECLARED_TEST_STATUS"):
        trajectory._track_status_summary(tracks)
