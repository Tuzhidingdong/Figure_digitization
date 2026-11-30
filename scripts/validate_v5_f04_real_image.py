from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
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


def _read_coordinates(path: Path) -> list[tuple[str, int, int]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return sorted(
            (row["track_id"], int(row["pixel_x"]), int(row["pixel_y"]))
            for row in csv.DictReader(stream)
        )


def _read_inventory_statuses(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as stream:
        return {row["track_id"]: row["status"] for row in csv.DictReader(stream)}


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
    baseline_coordinates = _read_coordinates(baseline_csv)
    write_trajectory_artifacts(source, PLOT_BOX, output / "current_v5_output")
    diagnostics_path = output / "current_v5_output" / "trajectory_diagnostics.json"
    inventory_path = output / "current_v5_output" / "trajectory_inventory.csv"
    point_csv_path = output / "current_v5_output" / "all_series_digitized.csv"
    diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8"))
    current_coordinates = _read_coordinates(point_csv_path)

    track_ids = [track["track_id"] for track in diagnostics["tracks"]]
    track_statuses = {
        track["track_id"]: track["status"] for track in diagnostics["tracks"]
    }
    declared = diagnostics["track_status_semantics"]
    counts = dict(Counter(track_statuses.values()))
    if set(track_statuses.values()) - set(declared):
        raise AssertionError("A track emitted an undeclared status")
    if counts != diagnostics["track_status_counts"]:
        raise AssertionError("track_status_counts does not match tracks[].status")
    if counts != diagnostics["artifact_summary"]["track_status_counts"]:
        raise AssertionError("artifact_summary counts do not reconcile")
    if sum(counts.values()) != len(track_ids):
        raise AssertionError("Status counts do not sum to the number of tracks")

    expected_lists = {
        "candidate_review_track_ids": {
            key for key, value in track_statuses.items() if value == "CANDIDATE_REVIEW"
        },
        "unresolved_fragment_track_ids": {
            key for key, value in track_statuses.items() if value == "UNRESOLVED_FRAGMENT_PATH"
        },
        "rejected_candidate_track_ids": {
            key for key, value in track_statuses.items() if value == "REJECTED_WEAK_PATH"
        },
    }
    for key, expected in expected_lists.items():
        if set(diagnostics[key]) != expected:
            raise AssertionError(f"{key} does not match tracks[].status")
    expected_non_review = (
        expected_lists["unresolved_fragment_track_ids"]
        | expected_lists["rejected_candidate_track_ids"]
    )
    if set(diagnostics["non_review_candidate_track_ids"]) != expected_non_review:
        raise AssertionError("non_review_candidate_track_ids is not unresolved plus rejected")

    inventory_statuses = _read_inventory_statuses(inventory_path)
    if inventory_statuses != track_statuses:
        raise AssertionError("Inventory CSV statuses do not match JSON statuses")
    with point_csv_path.open(encoding="utf-8", newline="") as stream:
        point_rows = list(csv.DictReader(stream))
    if any(row["status"] != track_statuses[row["track_id"]] for row in point_rows):
        raise AssertionError("Point CSV statuses do not match JSON statuses")

    baseline_track_ids = sorted(track["track_id"] for track in baseline_diagnostics["tracks"])
    current_track_ids = sorted(track_ids)
    if baseline_track_ids != current_track_ids:
        raise AssertionError("Track IDs changed relative to the frozen baseline")
    coordinates_match = baseline_coordinates == current_coordinates
    if not coordinates_match:
        raise AssertionError("Source point coordinates changed relative to the frozen baseline")

    baseline_flow = baseline_diagnostics["flow_diagnostics"]
    current_flow = diagnostics["flow_diagnostics"]
    flow_keys = ("selected_node_count", "transition_edges", "objective")
    flow_match = all(
        baseline_flow.get(key) == current_flow.get(key) for key in flow_keys
    )
    if not flow_match:
        raise AssertionError("Path-selection flow changed relative to the frozen baseline")

    summary = {
        "schema_version": "1.0",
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
            "track_ids": baseline_track_ids,
            "point_coordinate_count": len(baseline_coordinates),
            "flow_diagnostics": {key: baseline_flow.get(key) for key in flow_keys},
        },
        "current": {
            "track_ids": current_track_ids,
            "point_coordinate_count": len(current_coordinates),
            "track_status_counts": counts,
            "source_pixel_integrity": diagnostics.get("source_pixel_integrity"),
            "flow_diagnostics": {key: current_flow.get(key) for key in flow_keys},
        },
        "reconciliation": {
            "track_ids_identical": baseline_track_ids == current_track_ids,
            "source_coordinates_identical": coordinates_match,
            "flow_diagnostics_identical": flow_match,
            "status_contract_reconciled": True,
            "inventory_and_point_csv_statuses_reconciled": True,
        },
        "artifacts": [
            "current_v5_output/01_original.png",
            "current_v5_output/02_candidate_mask.png",
            "current_v5_output/03_reconstructed_trajectories.png",
            "current_v5_output/04_all_series_overlay.png",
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
        f"- Implementation commit: `{summary['implementation_commit']}`",
        f"- Original image SHA256: `{source_sha}`",
        f"- Image size: {image_size[0]} × {image_size[1]} px",
        f"- Plot box: `{PLOT_BOX}` (default detector parameters)",
        f"- Track IDs identical to frozen baseline: **{summary['reconciliation']['track_ids_identical']}**",
        f"- Source coordinates identical to frozen baseline: **{coordinates_match}** ({len(current_coordinates)} points)",
        f"- Flow diagnostics identical to frozen baseline: **{flow_match}**",
        f"- Status counts: `{json.dumps(counts, sort_keys=True)}`",
        "",
        "## Published outputs",
        "",
        *[f"- `{path}`" for path in summary["artifacts"]],
        "",
        "Review candidates are hypotheses only, not accepted scientific curves.",
    ]
    (output / "REAL_IMAGE_VALIDATION_REPORT.md").write_text(
        "\n".join(report) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
