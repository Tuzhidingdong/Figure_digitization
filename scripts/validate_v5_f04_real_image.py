from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import subprocess
import urllib.request
from collections import Counter
from pathlib import Path

from scientific_figure_data.trajectory import write_trajectory_artifacts

REPOSITORY = "Tuzhidingdong/Figure_digitization"
EVIDENCE_REF = "report/v5-local-acceptance-20261130"
EVIDENCE_ROOT = "test_outputs/v5_local_acceptance_20261130"
SOURCE_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/01_original.png"
BASELINE_CSV_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/all_series_digitized.csv"
BASELINE_DIAGNOSTICS_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/trajectory_diagnostics.json"
EXPECTED_SOURCE_SHA256 = "11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73"
PLOT_BOX = (85, 51, 457, 327)

# Frozen PR #45 (T1) F04-P01 comparator. This is post-hoc reporting data,
# not a production detector threshold, coordinate, or matching rule.
PR45_BASELINE_TRACKS = [
    {"physical_curve": "red_solid", "track_id": "TR01",
     "status": "CANDIDATE_REVIEW", "line_style_candidate": "SOLID_WITH_OCCLUSION_CANDIDATE",
     "point_count": 297, "median_source_rgb": [250, 120, 123]},
    {"physical_curve": "dark_gray_solid", "track_id": "TR02",
     "status": "REJECTED_WEAK_PATH", "line_style_candidate": "SOLID_WITH_OCCLUSION_CANDIDATE",
     "point_count": 52, "median_source_rgb": [117, 118, 117],
     "reported_coverage_percent": 50.6},
    {"physical_curve": "light_gray_dashed", "track_id": "TR03",
     "status": "UNRESOLVED_FRAGMENT_PATH", "line_style_candidate": "DISCONTINUOUS_UNRESOLVED",
     "point_count": 38, "median_source_rgb": [200, 198, 198]},
    {"physical_curve": "red_dashed", "track_id": "TR04",
     "status": "CANDIDATE_REVIEW", "line_style_candidate": "DASHED_CANDIDATE",
     "point_count": 31, "median_source_rgb": [253, 174, 175]},
]
PR45_BASELINE_STATUS_COUNTS = {
    "CANDIDATE_REVIEW": 2,
    "UNRESOLVED_FRAGMENT_PATH": 1,
    "REJECTED_WEAK_PATH": 1,
}

# Frozen PR #48 (T2) F04-P01 comparator, measured on the same source image.
PR48_BASELINE_TRACKS = [
    {"physical_curve": "red_solid", "track_id": "TR01",
     "status": "CANDIDATE_REVIEW", "point_count": 297,
     "reported_coverage_percent": 100.0},
    {"physical_curve": "red_dashed", "track_id": "TR02",
     "status": "CANDIDATE_REVIEW", "point_count": 39,
     "reported_coverage_percent": 87.0},
    {"physical_curve": "light_gray_dashed", "track_id": "TR03",
     "status": "CANDIDATE_REVIEW", "point_count": 30,
     "reported_coverage_percent": 67.3},
    {"physical_curve": "dark_gray_solid", "track_id": "TR04",
     "status": "UNRESOLVED_FRAGMENT_PATH", "point_count": 15,
     "reported_coverage_percent": 23.2},
]
PR48_BASELINE_STATUS_COUNTS = {
    "CANDIDATE_REVIEW": 3,
    "UNRESOLVED_FRAGMENT_PATH": 1,
    "REJECTED_WEAK_PATH": 0,
}


def _physical_curve_inventory(tracks: list[dict]) -> dict[str, dict]:
    """Map measured output tracks onto T1 curve families for acceptance reporting."""
    red_tracks = [
        track for track in tracks
        if track["median_source_rgb"][0] - max(track["median_source_rgb"][1:]) >= 35
    ]
    gray_tracks = [
        track for track in tracks
        if max(track["median_source_rgb"]) - min(track["median_source_rgb"]) <= 25
        and track not in red_tracks
    ]
    gray_tracks.sort(key=lambda track: sum(track["median_source_rgb"]) / 3.0)
    red_solid = [
        track for track in red_tracks
        if track["line_style_candidate"].startswith("SOLID")
    ]
    red_dashed = [
        track for track in red_tracks
        if track["line_style_candidate"] == "DASHED_CANDIDATE"
    ]

    def describe(
        matches: list[dict], baseline_track: dict, pr48_track: dict
    ) -> dict:
        baseline_fields = {
            "baseline_track_id": baseline_track["track_id"],
            "baseline_status": baseline_track["status"],
            "baseline_point_count": baseline_track["point_count"],
            "baseline_reported_coverage_percent": baseline_track.get(
                "reported_coverage_percent"
            ),
            "pr48_track_id": pr48_track["track_id"],
            "pr48_status": pr48_track["status"],
            "pr48_point_count": pr48_track["point_count"],
            "pr48_reported_coverage_percent": pr48_track[
                "reported_coverage_percent"
            ],
        }
        if len(matches) != 1:
            return {
                **baseline_fields,
                "recovery_status": "MISSING" if not matches else "MULTIPLE_CANDIDATES",
                "current_track_ids": [track["track_id"] for track in matches],
                "current_point_counts": [track["point_count"] for track in matches],
            }
        track = matches[0]
        current_status = track["status"]
        recovery_status = {
            "CANDIDATE_REVIEW": "RECOVERED_CANDIDATE_REVIEW",
            "UNRESOLVED_FRAGMENT_PATH": "IDENTIFIED_UNRESOLVED_FRAGMENT",
            "REJECTED_WEAK_PATH": "IDENTIFIED_BUT_REJECTED",
        }[current_status]
        return {
            **baseline_fields,
            "recovery_status": recovery_status,
            "current_track_id": track["track_id"],
            "current_status": current_status,
            "current_line_style_candidate": track["line_style_candidate"],
            "current_point_count": track["point_count"],
            "current_plot_width_x_coverage_percent": round(
                100.0 * float(track.get("x_coverage_fraction", 0.0)), 2
            ),
            "point_count_delta_vs_pr45": (
                track["point_count"] - baseline_track["point_count"]
            ),
            "current_x_range": track["x_range"],
            "current_y_range": track["y_range"],
        }

    baselines = {item["physical_curve"]: item for item in PR45_BASELINE_TRACKS}
    pr48_baselines = {item["physical_curve"]: item for item in PR48_BASELINE_TRACKS}
    return {
        "red_solid": describe(
            red_solid, baselines["red_solid"], pr48_baselines["red_solid"]
        ),
        "red_dashed": describe(
            red_dashed, baselines["red_dashed"], pr48_baselines["red_dashed"]
        ),
        "dark_gray_solid": describe(
            gray_tracks[:1], baselines["dark_gray_solid"],
            pr48_baselines["dark_gray_solid"],
        ),
        "light_gray_dashed": describe(
            gray_tracks[1:], baselines["light_gray_dashed"],
            pr48_baselines["light_gray_dashed"],
        ),
    }



# Post-hoc regression audit only; never imported by the production detector.
LEGEND_VALIDATION_REGION = (216, 218, 455, 310)


def _download_evidence(path: str, destination: Path) -> None:
    encoded_ref = EVIDENCE_REF.replace("/", "%2F")
    url = (
        f"https://api.github.com/repos/{REPOSITORY}/contents/{path}"
        f"?ref={encoded_ref}"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Figure-digitization-V5-real-image-validation",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if payload.get("encoding") != "base64" or not payload.get("content"):
        raise RuntimeError(f"GitHub did not return base64 content for {path}")
    destination.write_bytes(base64.b64decode(payload["content"]))


def _read_points(path: Path) -> list[tuple[str, int, int]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return [
            (row["track_id"], int(row["pixel_x"]), int(row["pixel_y"]))
            for row in csv.DictReader(stream)
        ]


def _count_region_points(points, region):
    x0, y0, x1, y1 = region
    selected = [
        (track_id, x, y)
        for track_id, x, y in points
        if x0 <= x < x1 and y0 <= y < y1
    ]
    counts = dict(Counter(track_id for track_id, _, _ in selected))
    return len(selected), counts


def _read_inventory_statuses(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as stream:
        return {row["track_id"]: row["status"] for row in csv.DictReader(stream)}


def _status_counts(tracks: list[dict]) -> dict[str, int]:
    observed = Counter(track["status"] for track in tracks)
    declared = (
        "CANDIDATE_REVIEW",
        "UNRESOLVED_FRAGMENT_PATH",
        "REJECTED_WEAK_PATH",
    )
    counts = {status: observed.get(status, 0) for status in declared}
    counts.update({
        status: count for status, count in observed.items()
        if status not in counts
    })
    return counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)

    source = output / "01_original_source.png"
    baseline_csv = output / "baseline_all_series_digitized.csv"
    baseline_json = output / "baseline_trajectory_diagnostics.json"
    _download_evidence(SOURCE_PATH, source)
    _download_evidence(BASELINE_CSV_PATH, baseline_csv)
    _download_evidence(BASELINE_DIAGNOSTICS_PATH, baseline_json)

    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_sha != EXPECTED_SOURCE_SHA256:
        raise AssertionError(
            f"F04-P01 source SHA mismatch: expected {EXPECTED_SOURCE_SHA256}, got {source_sha}"
        )

    from PIL import Image

    with Image.open(source) as image:
        image_size = list(image.size)
    if image_size != [460, 365]:
        raise AssertionError(f"Unexpected F04-P01 dimensions: {image_size}")

    baseline_diagnostics = json.loads(baseline_json.read_text(encoding="utf-8"))
    baseline_tracks = baseline_diagnostics["tracks"]
    baseline_counts = _status_counts(baseline_tracks)
    baseline_points = _read_points(baseline_csv)
    baseline_legend_points, baseline_legend_by_track = _count_region_points(
        baseline_points, LEGEND_VALIDATION_REGION
    )

    write_trajectory_artifacts(source, PLOT_BOX, output / "current_v5_output")
    diagnostics_path = output / "current_v5_output" / "trajectory_diagnostics.json"
    inventory_path = output / "current_v5_output" / "trajectory_inventory.csv"
    point_csv_path = output / "current_v5_output" / "all_series_digitized.csv"
    diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8"))
    current_tracks = diagnostics["tracks"]
    current_points = _read_points(point_csv_path)
    current_legend_points, current_legend_by_track = _count_region_points(
        current_points, LEGEND_VALIDATION_REGION
    )
    current_counts = _status_counts(current_tracks)
    current_track_details = [
        {
            "track_id": track["track_id"],
            "status": track["status"],
            "line_style_candidate": track["line_style_candidate"],
            "point_count": track["point_count"],
            "x_coverage_fraction": track.get("x_coverage_fraction", 0.0),
            "median_source_rgb": track["median_source_rgb"],
            "x_range": track["x_range"],
            "y_range": track["y_range"],
            "fragment_association": track.get("fragment_association", {}),
        }
        for track in current_tracks
    ]
    physical_curve_recovery = _physical_curve_inventory(current_track_details)
    physical_curve_identity_complete = all(
        "current_track_id" in item
        for item in physical_curve_recovery.values()
    )
    physical_curve_recovery_complete = all(
        item["recovery_status"] == "RECOVERED_CANDIDATE_REVIEW"
        for item in physical_curve_recovery.values()
    )

    declared = diagnostics["track_status_semantics"]
    if set(current_counts) - set(declared):
        raise AssertionError("A track emitted an undeclared status")
    if current_counts != diagnostics["track_status_counts"]:
        raise AssertionError("track_status_counts does not match tracks[].status")
    if current_counts != diagnostics["artifact_summary"]["track_status_counts"]:
        raise AssertionError("artifact_summary counts do not reconcile")
    if sum(current_counts.values()) != len(current_tracks):
        raise AssertionError("Status counts do not sum to the number of tracks")

    expected_lists = {
        "candidate_review_track_ids": {
            track["track_id"] for track in current_tracks
            if track["status"] == "CANDIDATE_REVIEW"
        },
        "unresolved_fragment_track_ids": {
            track["track_id"] for track in current_tracks
            if track["status"] == "UNRESOLVED_FRAGMENT_PATH"
        },
        "rejected_candidate_track_ids": {
            track["track_id"] for track in current_tracks
            if track["status"] == "REJECTED_WEAK_PATH"
        },
    }
    for key, expected in expected_lists.items():
        if set(diagnostics[key]) != expected:
            raise AssertionError(f"{key} does not match tracks[].status")
    candidate_ids = expected_lists["candidate_review_track_ids"]
    unresolved_ids = expected_lists["unresolved_fragment_track_ids"]
    rejected_ids = expected_lists["rejected_candidate_track_ids"]
    all_track_ids = {track["track_id"] for track in current_tracks}
    if (
        not candidate_ids.isdisjoint(unresolved_ids)
        or not candidate_ids.isdisjoint(rejected_ids)
        or not unresolved_ids.isdisjoint(rejected_ids)
        or candidate_ids | unresolved_ids | rejected_ids != all_track_ids
    ):
        raise AssertionError("Top-level track-status ID sets are not disjoint and complete")

    inventory_statuses = _read_inventory_statuses(inventory_path)
    track_statuses = {track["track_id"]: track["status"] for track in current_tracks}
    if inventory_statuses != track_statuses:
        raise AssertionError("Inventory CSV statuses do not match JSON statuses")
    with point_csv_path.open(encoding="utf-8", newline="") as stream:
        point_rows = list(csv.DictReader(stream))
    if any(row["status"] != track_statuses[row["track_id"]] for row in point_rows):
        raise AssertionError("Point CSV statuses do not match JSON statuses")

    integrity = diagnostics.get("source_pixel_integrity", {})
    if integrity.get("status") != "PASS":
        raise AssertionError(f"Source pixel integrity failed: {integrity}")
    if integrity.get("node_disjoint") is not True:
        raise AssertionError(f"Node-disjoint contract failed: {integrity}")
    if integrity.get("generated_pixels") != 0 or integrity.get("interpolated_pixels") != 0:
        raise AssertionError(f"Generated/interpolated pixel contract failed: {integrity}")
    if diagnostics.get("source_nodes_node_disjoint") is not True:
        raise AssertionError("Reconstructed source nodes are not pairwise disjoint")
    if diagnostics.get("flow_diagnostics", {}).get("node_disjoint") is not True:
        raise AssertionError("Global flow solver did not report node_disjoint=true")

    legend = diagnostics.get("legend_exclusion", {})
    accepted_boxes = legend.get("legend_exclusion_boxes", [])
    if not accepted_boxes:
        raise AssertionError(
            f"No in-plot legend boxes were accepted: {json.dumps(legend, ensure_ascii=False)}"
        )
    if current_legend_points != 0:
        raise AssertionError(
            f"Legend validation ROI still contains {current_legend_points} candidate points: "
            f"{current_legend_by_track}"
        )
    if baseline_legend_points != 578:
        raise AssertionError(
            f"Frozen baseline legend ROI count changed: expected 578, got {baseline_legend_points}"
        )

    summary = {
        "schema_version": "2.0",
        "result": (
            "PASS" if physical_curve_recovery_complete
            else "PASS_WITH_UNRESOLVED_PHYSICAL_CURVE"
        ),
        "implementation_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "source": {
            "repository": REPOSITORY,
            "evidence_ref": EVIDENCE_REF,
            "path": SOURCE_PATH,
            "sha256": source_sha,
            "image_size_px": image_size,
            "plot_box": list(PLOT_BOX),
        },
        "pr45_baseline": {
            "track_count": len(PR45_BASELINE_TRACKS),
            "track_status_counts": PR45_BASELINE_STATUS_COUNTS,
            "physical_curves": PR45_BASELINE_TRACKS,
        },
        "pr48_baseline": {
            "track_count": len(PR48_BASELINE_TRACKS),
            "track_status_counts": PR48_BASELINE_STATUS_COUNTS,
            "physical_curves": PR48_BASELINE_TRACKS,
        },
        "physical_curve_recovery": physical_curve_recovery,
        "physical_curve_identity_complete": physical_curve_identity_complete,
        "physical_curve_recovery_complete": physical_curve_recovery_complete,
        "current_track_details": current_track_details,
        "baseline": {
            "track_count": len(baseline_tracks),
            "track_status_counts": baseline_counts,
            "point_count": len(baseline_points),
            "legend_validation_region": list(LEGEND_VALIDATION_REGION),
            "legend_region_point_count": baseline_legend_points,
            "legend_region_points_by_track": baseline_legend_by_track,
        },
        "current": {
            "track_count": len(current_tracks),
            "track_ids": [track["track_id"] for track in current_tracks],
            "point_count": len(current_points),
            "track_status_counts": current_counts,
            "legend_region_point_count": current_legend_points,
            "legend_region_points_by_track": current_legend_by_track,
            "source_pixel_integrity": integrity,
        },
        "legend_exclusion": legend,
        "comparison": {
            "track_count_delta": len(current_tracks) - len(baseline_tracks),
            "status_count_delta": {
                status: current_counts.get(status, 0) - baseline_counts.get(status, 0)
                for status in sorted(set(baseline_counts) | set(current_counts))
            },
            "legend_region_points_removed": baseline_legend_points - current_legend_points,
            "legend_region_points_zero": current_legend_points == 0,
        },
        "artifacts": [
            "current_v5_output/01_original.png",
            "current_v5_output/02_candidate_mask.png",
            "current_v5_output/03_reconstructed_trajectories.png",
            "current_v5_output/04_all_series_overlay.png",
            "current_v5_output/05_legend_exclusion_overlay.png",
            "current_v5_output/all_series_digitized.csv",
            "current_v5_output/trajectory_inventory.csv",
            "current_v5_output/trajectory_diagnostics.json",
            "current_v5_output/index.html",
        ],
    }
    (output / "REAL_IMAGE_VALIDATION_SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report = [
        "# V5 F04-P01 real-image validation",
        "",
        f"- Verdict: **{summary['result']}**",
        f"- Implementation commit: {summary['implementation_commit']}",
        f"- Original image SHA256: {source_sha}",
        f"- Image size: {image_size[0]} × {image_size[1]} px",
        f"- Plot box: {PLOT_BOX} (default detector parameters)",
        f"- Baseline tracks/statuses: {len(baseline_tracks)} / {json.dumps(baseline_counts, sort_keys=True)}",
        f"- Current tracks/statuses: {len(current_tracks)} / {json.dumps(current_counts, sort_keys=True)}",
        f"- PR #45 T1 baseline: 4 tracks / {json.dumps(PR45_BASELINE_STATUS_COUNTS, sort_keys=True)}",
        f"- Four physical curve identities mapped exactly once: {physical_curve_identity_complete}",
        f"- All four curves reached candidate review: {physical_curve_recovery_complete}",
        "| Curve | PR #45 reported coverage / points / status | PR #48 reported coverage / points / status | T8 plot-width X coverage / points / status |",
        "|---|---:|---:|---:|",
        *[
            f"| {name} | "
            f"{(str(item['baseline_reported_coverage_percent']) + '%') if item['baseline_reported_coverage_percent'] is not None else 'not reported'} / "
            f"{item['baseline_point_count']} / {item['baseline_status']} | "
            f"{item['pr48_reported_coverage_percent']}% / {item['pr48_point_count']} / {item['pr48_status']} | "
            f"{(str(item['current_plot_width_x_coverage_percent']) + '%') if 'current_plot_width_x_coverage_percent' in item else 'not recovered'} / "
            f"{item.get('current_point_count', item.get('current_point_counts'))} / "
            f"{item.get('current_status', item.get('current_track_ids'))} |"
            for name, item in physical_curve_recovery.items()
        ],
        "",
        "T8 reports the detector's plot-width-normalized X coverage separately; it is not equated with the historical per-curve recovery percentages.",
        f"- Baseline legend ROI candidate points: {baseline_legend_points}",
        f"- Current legend ROI candidate points: {current_legend_points}",
        f"- Legend-region false candidates reduced to zero: {current_legend_points == 0}",
        f"- Track-count delta: {len(current_tracks) - len(baseline_tracks):+d}",
        f"- Legend exclusion boxes: {json.dumps(accepted_boxes)}",
        f"- Legend exclusion diagnostics: {json.dumps(legend, ensure_ascii=False, sort_keys=True)}",
        f"- Source pixel integrity: {json.dumps(integrity, sort_keys=True)}",
        "",
        "## Published outputs",
        "",
        *[f"- {path}" for path in summary["artifacts"]],
        "",
        "Review candidates are hypotheses only, not accepted scientific curves.",
    ]
    (output / "REAL_IMAGE_VALIDATION_REPORT.md").write_text(
        "\n".join(report) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
