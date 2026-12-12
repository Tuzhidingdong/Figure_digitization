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
    extended_gap_joins = [
        track for track in joined
        if track["continuation_gaps_columns"] == [23]
    ]
    assert len(extended_gap_joins) == 1, result
    extended_gap_join = extended_gap_joins[0]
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
    assert extended_gap_join["gap_lengths_columns"].count(23) == 1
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



def _ocr_row(text: str, box: tuple[int, int, int, int]):
    x0, y0, x1, y1 = box
    return {
        "text": text,
        "confidence": 0.98,
        "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
    }


def test_dark_gray_solid_and_light_gray_dashed_paths_keep_luminance_layers(
    tmp_path: Path,
):
    image, draw = _canvas()
    draw.line((60, 180, 530, 180), fill=(68, 68, 68), width=3)
    _dash(draw, lambda _x: 186, (158, 158, 158), period=28, length=17)
    source = tmp_path / "achromatic_solid_dashed.png"
    image.save(source)

    result = detect_monotonic_raster_trajectories(
        source, PLOT_BOX, max_tracks=8, min_active_columns=50
    )
    candidates = [track for track in result["tracks"] if track["eligible_for_review"]]
    dark = [
        track for track in candidates
        if sum(track["median_source_rgb"]) / 3 < 100
    ]
    light = [
        track for track in candidates
        if sum(track["median_source_rgb"]) / 3 > 125
    ]

    assert len(dark) == 1, result
    assert len(light) == 1, result
    assert dark[0]["line_style_candidate"].startswith("SOLID")
    assert light[0]["line_style_candidate"] == "DASHED_CANDIDATE"
    assert result["flow_diagnostics"]["achromatic_layer_edge_rejections"] > 0
    coordinates = [
        (point["pixel_x"], point["pixel_y"])
        for track in result["tracks"] for point in track["point_records"]
    ]
    assert len(coordinates) == len(set(coordinates))
    assert result["source_pixel_integrity"]["status"] == "PASS"
    assert result["source_pixel_integrity"]["node_disjoint"] is True
    assert result["source_pixel_integrity"]["generated_pixels"] == 0
    assert result["source_pixel_integrity"]["interpolated_pixels"] == 0


def test_red_solid_red_dashed_and_gray_pair_survive_legend_exclusion(
    tmp_path: Path,
):
    image, draw = _canvas()
    draw.line((60, 75, 530, 75), fill=(190, 45, 55), width=3)
    _dash(draw, lambda _x: 155, (190, 45, 55), period=28, length=17)
    draw.line((60, 235, 530, 235), fill=(72, 72, 72), width=3)
    _dash(draw, lambda _x: 315, (158, 158, 158), period=28, length=17)
    draw.line((425, 344, 449, 344), fill=(190, 45, 55), width=3)
    source = tmp_path / "four_paths_with_legend.png"
    image.save(source)

    result = detect_monotonic_raster_trajectories(
        source,
        PLOT_BOX,
        max_tracks=10,
        min_active_columns=50,
        legend_ocr_rows=[_ocr_row("Modified Cu", (455, 335, 540, 353))],
    )
    candidates = [track for track in result["tracks"] if track["eligible_for_review"]]
    red = [
        track for track in candidates
        if track["median_source_rgb"][0] - max(track["median_source_rgb"][1:]) > 35
    ]
    gray = [
        track for track in candidates
        if max(track["median_source_rgb"]) - min(track["median_source_rgb"]) < 20
    ]

    assert len(candidates) == 4, result
    assert len(red) == 2, result
    assert len(gray) == 2, result
    assert sum(track["line_style_candidate"].startswith("SOLID") for track in candidates) == 2
    assert sum(track["line_style_candidate"] == "DASHED_CANDIDATE" for track in candidates) == 2
    assert result["legend_exclusion"]["legend_exclusion_boxes"]
    integrity = result["source_pixel_integrity"]
    assert integrity["status"] == "PASS"
    assert integrity["node_disjoint"] is True
    assert integrity["generated_pixels"] == 0
    assert integrity["interpolated_pixels"] == 0


def test_steep_antialiased_achromatic_solid_survives_nearby_light_dashes(
    tmp_path: Path,
):
    width, height, scale = 600, 400, 4
    high = Image.new("RGB", (width * scale, height * scale), "white")
    draw = ImageDraw.Draw(high)

    def draw_scaled_line(points, color, line_width):
        draw.line(
            [(int(x * scale), int(y * scale)) for x, y in points],
            fill=color, width=line_width * scale, joint="curve",
        )

    # A steep single-color solid stroke with Lanczos antialiasing. Its
    # -1 px/column slope lies exactly on the detector's 0.5-step lattice.
    draw_scaled_line([(90, 340), (360, 70)], (76, 76, 76), 4)

    # A neighboring pale dashed series begins beyond the solid end, close in
    # image space but outside the fragment-association range.
    for left in (420, 450, 480, 510):
        draw_scaled_line([(left, 55), (left + 18, 55)], (180, 180, 180), 2)

    image = high.resize((width, height), Image.Resampling.LANCZOS)
    source = tmp_path / "steep_antialiased_dark_solid_near_light_dashes.png"
    image.save(source)

    result = detect_monotonic_raster_trajectories(
        source, PLOT_BOX, max_tracks=10, min_active_columns=50
    )
    candidates = [
        track for track in result["tracks"] if track["eligible_for_review"]
    ]
    dark = [
        track for track in candidates
        if sum(track["median_source_rgb"]) / 3 < 120
    ]
    light = [
        track for track in candidates
        if sum(track["median_source_rgb"]) / 3 > 150
    ]
    track_diagnostics = [
        {
            "track_id": track["track_id"],
            "status": track["status"],
            "eligible_for_review": track["eligible_for_review"],
            "reason": track["review_reason"],
            "style": track["line_style_candidate"],
            "point_count": track["point_count"],
            "x_coverage_fraction": track["x_coverage_fraction"],
            "median_source_rgb": track["median_source_rgb"],
            "x_range": track["x_range"],
        }
        for track in result["tracks"]
    ]
    failure_context = {
        "tracks": track_diagnostics,
        "flow_diagnostics": result["flow_diagnostics"],
    }

    print(json.dumps(failure_context, sort_keys=True))
    assert len(dark) == 1, failure_context
    assert len(light) == 1, failure_context
    assert dark[0]["status"] == "CANDIDATE_REVIEW", dark[0]
    assert dark[0]["line_style_candidate"].startswith("SOLID"), dark[0]
    assert dark[0]["point_count"] >= 260, dark[0]
    assert dark[0]["x_range"][0] <= 91, dark[0]
    assert dark[0]["x_range"][1] >= 359, dark[0]
    assert light[0]["status"] == "CANDIDATE_REVIEW", light[0]
    assert light[0]["line_style_candidate"] == "DASHED_CANDIDATE", light[0]
    assert light[0]["point_count"] >= 60, light[0]
    assert dark[0]["median_source_rgb"] != light[0]["median_source_rgb"]

    coordinates = [
        (point["pixel_x"], point["pixel_y"])
        for track in result["tracks"] for point in track["point_records"]
    ]
    assert len(coordinates) == len(set(coordinates))
    integrity = result["source_pixel_integrity"]
    assert integrity["status"] == "PASS"
    assert integrity["node_disjoint"] is True
    assert integrity["generated_pixels"] == 0
    assert integrity["interpolated_pixels"] == 0


def test_unimodal_antialiased_achromatic_profile_is_not_ambiguous():
    # Antialiased diagonal rasterization can produce a jagged dark core;
    # this exact profile contains a 10.9 L* core-phase offset.
    profile = [78.4, 28.9, 32.7, 35.3, 24.4, 54.0]
    core, spread, adjacent_step, ambiguous, unimodal_aa = (
        trajectory._achromatic_luminance_profile_summary(
            profile, ambiguity_spread=16.0
        )
    )

    assert spread > 16.0
    assert adjacent_step > 16.0
    assert len(core) >= 2
    assert max(core) - min(core) <= 12.0
    assert ambiguous is False
    assert unimodal_aa is True


def test_low_spread_two_sided_antialias_profile_gets_transition_signature():
    profile = [62.0, 48.0, 50.0, 49.0, 48.0, 50.0, 63.0]
    core, spread, _, ambiguous, unimodal_aa = (
        trajectory._achromatic_luminance_profile_summary(
            profile, ambiguity_spread=16.0
        )
    )

    assert spread < 16.0
    assert len(core) >= 3
    assert ambiguous is False
    assert unimodal_aa is True


def test_split_core_profile_never_gets_antialias_transition_signature():
    profile = [78.0, 48.0, 50.0, 75.0, 52.0, 49.0, 80.0]
    _, spread, _, ambiguous, unimodal_aa = (
        trajectory._achromatic_luminance_profile_summary(
            profile, ambiguity_spread=16.0
        )
    )

    assert spread >= 16.0
    assert ambiguous is True
    assert unimodal_aa is False


def test_unimodal_antialiased_achromatic_runs_tolerate_bounded_transition_jitter():
    previous = {
        "_achromatic": True,
        "_luminance_ambiguous": False,
        "_lstar_unimodal_aa": True,
        "_lstar": 48.0,
    }
    current = {
        "_achromatic": True,
        "_luminance_ambiguous": False,
        "_lstar_unimodal_aa": True,
        "_lstar": 78.0,
    }

    penalty, refusal = trajectory._achromatic_transition_penalty(
        previous, current, max_lstar_step=24.0, luminance_penalty=3.5
    )
    assert refusal is None
    assert penalty is not None

    # The same L* step remains fail-closed unless both runs have a
    # unimodal-antialiasing signature.
    current["_lstar_unimodal_aa"] = False
    penalty, refusal = trajectory._achromatic_transition_penalty(
        previous, current, max_lstar_step=24.0, luminance_penalty=3.5
    )
    assert penalty is None
    assert refusal == "ACHROMATIC_LAYER_MISMATCH"


def test_ambiguous_achromatic_convergence_run_is_not_connected_across_layers():
    import numpy as np

    pixels = np.full((16, 4, 3), 255, dtype=np.uint8)
    pixels[4:7, 1] = (65, 65, 65)
    pixels[7:10, 1] = (158, 158, 158)
    contrast = np.sqrt(np.mean((pixels.astype(float) - 255.0) ** 2, axis=2))
    mask = np.zeros((16, 4), dtype=bool)
    mask[4:10, 1] = True

    nodes = trajectory._column_nodes(
        pixels, contrast, mask, 0, 0, 4, 12,
        achromatic_chroma_threshold=12.0,
        achromatic_ambiguity_spread=12.0,
    )
    assert len(nodes) == 1
    assert nodes[0]["_luminance_ambiguous"] is True
    assert nodes[0]["_lstar_spread"] > 12.0

    continuation = {
        "x": 0, "y": 6, "rgb": [65, 65, 65],
        "_achromatic": True, "_lstar": 28.0,
        "_luminance_ambiguous": False,
    }
    penalty, reason = trajectory._achromatic_transition_penalty(
        continuation, nodes[0], max_lstar_step=12.0, luminance_penalty=3.5
    )
    assert penalty is None
    assert reason == "AMBIGUOUS_LUMINANCE"


def test_generic_association_recovers_solid_occlusion_without_bridge_pixels():
    from scientific_figure_data.trajectory import _associate_fragment_candidates

    def solution(x0: int, length: int) -> dict:
        nodes = [
            {
                "x": x, "y": 100, "width": 3, "rgb": [88, 88, 88],
                "reward": 1.5, "contrast": 120.0, "peak_contrast": 120.0,
            }
            for x in range(x0, x0 + length)
        ]
        return {
            "nodes": nodes, "objective": 10.0, "continuation_breaks": [],
            "fragment_association": {"status": "NOT_ASSOCIATED"},
        }

    original = [solution(10, 20), solution(35, 20)]
    associated, diagnostics = _associate_fragment_candidates(
        original, enable=True, max_gap_columns=40
    )

    assert len(associated) == 1
    assert diagnostics["associated_group_count"] == 1
    metadata = associated[0]["fragment_association"]
    assert metadata["association_engine"] == "trajectory_association"
    assert metadata["classification_status"] == "ASSOCIATED_OCCLUSION_CANDIDATE"
    coordinates = [(node["x"], node["y"]) for node in associated[0]["nodes"]]
    expected_x = list(range(10, 30)) + list(range(35, 55))
    assert coordinates == [(x, 100) for x in expected_x]
    assert not any(30 <= x < 35 for x, _ in coordinates)


def test_generic_association_groups_regular_dash_fragments_without_interpolation():
    from scientific_figure_data.trajectory import _associate_fragment_candidates

    fragments = []
    for fragment_index, start in enumerate((10, 32, 54), start=1):
        nodes = [
            {
                "x": x, "y": 130, "width": 3, "rgb": [142, 142, 142],
                "reward": 1.5, "contrast": 120.0, "peak_contrast": 120.0,
            }
            for x in range(start, start + 14)
        ]
        fragments.append({
            "nodes": nodes, "objective": 10.0, "continuation_breaks": [],
            "fragment_association": {"status": "NOT_ASSOCIATED"},
        })

    associated, diagnostics = _associate_fragment_candidates(
        fragments, enable=True, max_gap_columns=40
    )
    assert len(associated) == 1
    assert diagnostics["associated_group_count"] == 1
    assert associated[0]["fragment_association"]["classification_status"] == (
        "ASSOCIATED_DASHED_CANDIDATE"
    )
    assert associated[0]["continuation_breaks"] == []
    assert sum(len(item["nodes"]) for item in associated) == 42


def test_generic_fragment_association_is_configurable_off():
    from scientific_figure_data.trajectory import _associate_fragment_candidates

    original = [{"nodes": [{"x": 1, "y": 2}], "objective": 1.0}]
    associated, diagnostics = _associate_fragment_candidates(
        original, enable=False, max_gap_columns=40
    )

    assert associated == original
    assert diagnostics["status"] == "DISABLED"



def test_generic_association_splits_internal_gaps_before_fragment_matching():
    from scientific_figure_data.trajectory import _associate_fragment_candidates

    nodes = []
    for start in (10, 35, 60):
        nodes.extend({
            "x": x, "y": 100, "width": 3, "rgb": [88, 88, 88],
            "reward": 1.5, "contrast": 120.0, "peak_contrast": 120.0,
        } for x in range(start, start + 20))
    original = [{
        "nodes": nodes,
        "objective": 40.0,
        "continuation_breaks": [],
        "fragment_association": {"status": "NOT_ASSOCIATED"},
    }]

    associated, diagnostics = _associate_fragment_candidates(
        original, enable=True, max_gap_columns=40, plot_width=160
    )

    assert diagnostics["input_fragment_count"] == 3
    assert diagnostics["associated_group_count"] == 1
    assert diagnostics["applied_group_count"] == 1
    assert len(associated) == 1
    assert associated[0]["fragment_association"]["association_engine"] == (
        "trajectory_association"
    )
    assert associated[0]["fragment_association"]["classification_status"] == (
        "ASSOCIATED_DASHED_CANDIDATE"
    )
    coordinates = [(node["x"], node["y"]) for node in associated[0]["nodes"]]
    assert coordinates == (
        [(x, 100) for start in (10, 35, 60) for x in range(start, start + 20)]
    )
    assert len(coordinates) == len(set(coordinates))
    assert not any(30 <= x < 35 or 55 <= x < 60 for x, _ in coordinates)


@pytest.mark.parametrize("bottom_offset", [3, 4])
def test_frame_hugging_240_point_horizontal_line_is_rejected(
    tmp_path: Path, bottom_offset: int,
):
    image, draw = _canvas()
    y = PLOT_BOX[3] - bottom_offset
    draw.line((160, y, 399, y), fill=(190, 45, 55), width=1)
    source = tmp_path / f"frame_hugging_{bottom_offset}px.png"
    image.save(source)

    result = detect_monotonic_raster_trajectories(
        source, PLOT_BOX, max_tracks=4, min_active_columns=50,
        # Exercise the status guard on the 3 px case as well; retain the
        # production edge-mask behavior in the normal F04 acceptance path.
        boundary_exclusion_fraction=0.0,
    )

    assert result["tracks"], result
    track = max(result["tracks"], key=lambda item: item["point_count"])
    assert track["point_count"] >= 220, track
    assert track["status"] == "REJECTED_WEAK_PATH", track
    assert track["eligible_for_review"] is False
    assert track["review_reason"] == "FRAME_HUGGING_HORIZONTAL_LINE"
    assert "FRAME_HUGGING_HORIZONTAL_LINE" in track["diagnostic_reasons"]
    assert result["review_candidate_count"] == 0
    assert result["source_pixel_integrity"]["status"] == "PASS"
    assert result["source_pixel_integrity"]["generated_pixels"] == 0
    assert result["source_pixel_integrity"]["interpolated_pixels"] == 0


def test_true_flat_plateau_away_from_frame_remains_reviewable(tmp_path: Path):
    image, draw = _canvas()
    y = PLOT_BOX[3] - 18
    draw.line((160, y, 399, y), fill=(190, 45, 55), width=1)
    source = tmp_path / "true_flat_plateau.png"
    image.save(source)

    result = detect_monotonic_raster_trajectories(
        source, PLOT_BOX, max_tracks=4, min_active_columns=50,
        boundary_exclusion_fraction=0.0,
    )

    candidates = [item for item in result["tracks"] if item["eligible_for_review"]]
    assert len(candidates) == 1, result
    assert candidates[0]["status"] == "CANDIDATE_REVIEW"
    assert candidates[0]["review_reason"] == "COHERENT_SOLID_PATH"
    assert "FRAME_HUGGING_HORIZONTAL_LINE" not in candidates[0]["diagnostic_reasons"]
    assert result["source_pixel_integrity"]["status"] == "PASS"
