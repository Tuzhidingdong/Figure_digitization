from __future__ import annotations

import argparse
import base64
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request

from scientific_figure_data.trajectory import write_trajectory_artifacts


REPOSITORY = "Tuzhidingdong/Figure_digitization"
EVIDENCE_REF = "report/v5-local-acceptance-20261130"
EVIDENCE_ROOT = "test_outputs/v5_local_acceptance_20261130"
SOURCE_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/01_original.png"
BASELINE_CSV_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/all_series_digitized.csv"
BASELINE_DIAGNOSTICS_PATH = f"{EVIDENCE_ROOT}/baseline_reproduction/f04_run/trajectory_diagnostics.json"
EXPECTED_SOURCE_SHA256 = "11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73"
PLOT_BOX = (85, 51, 457, 327)

# Post-hoc regression audit only; never imported by the production detector.
LEGEND_VALIDATION_REGION = (216, 218, 455, 310)


def _download_evidence(path: str, destination: Path) -> None:
    encoded_ref = EVIDENCE_REF.replace("/", "%2F")
    url = (
        f"https://api.github.com/repos/{REPOSITORY}/contents/{path}"
        f"?ref={encoded_ref}"
    )
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Figure-digitization-V5-real-image-validation",
        },
    )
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
    return dict(Counter(track["status"] for track in tracks))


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
        "result": "PASS",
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
