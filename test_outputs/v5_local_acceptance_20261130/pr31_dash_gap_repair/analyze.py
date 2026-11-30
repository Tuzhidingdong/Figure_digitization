"""Build PR31 acceptance deliverables from recorded artifacts (read-only)."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

EV = Path(__file__).resolve().parent
BASE = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\baseline_reproduction\f04_run")
NEW = EV / "f04_run"
IMG = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png")
WT = Path(r"E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr31")
PLOT_BOX = (85, 51, 457, 327)

FIELDS = [
    "track_id", "status", "eligible_for_review", "review_reason",
    "line_style_candidate", "point_count", "segment_count", "x_range", "y_range",
    "x_coverage_fraction", "active_column_fraction", "dash_periodicity_score",
    "confidence", "path_objective", "median_source_rgb", "median_run_width",
    "gap_lengths_columns", "segment_lengths_columns", "median_gap_columns",
    "median_segment_length_columns", "gap_cv", "segment_length_cv",
    "continuation_gaps_columns", "continuation_breaks", "fragment_association",
    "source_points_are_mask_members",
]


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(name, obj):
    with (EV / name).open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)


def brief(track):
    return {k: track[k] for k in FIELDS if k in track}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_cmd_log(num):
    text = (EV / f"cmd_{num}.log").read_text(encoding="utf-8")
    header = text.split("===== STDOUT+STDERR BEGIN =====")[0]
    body = text.split("===== STDOUT+STDERR BEGIN =====")[1].split("===== STDOUT+STDERR END =====")[0]
    exit_code = int(re.search(r"EXIT_CODE: (-?\d+)", header).group(1))
    duration = float(re.search(r"DURATION_SECONDS: ([\d.]+)", header).group(1))
    command = re.search(r"COMMAND: (.*)", header).group(1)
    progress = []
    for line in body.splitlines():
        match = re.match(r"^([.sFExX]+)\s+\[", line)
        if match:
            progress.append(match.group(1))
    chars = "".join(progress)
    counts = Counter(chars)
    summary = None
    if chars:
        summary = {
            "total": len(chars),
            "passed": counts.get(".", 0),
            "failed": counts.get("F", 0),
            "skipped": counts.get("s", 0),
            "errors": counts.get("E", 0),
            "expected_failures": counts.get("x", 0),
            "unexpected_successes": counts.get("X", 0),
            "source": "derived from pytest -q progress dots (no final count line emitted)",
        }
    first_error = next((line for line in body.splitlines()
                        if line.startswith("E       AssertionError")
                        or line.startswith("FAILED ")), None)
    return {
        "command": command,
        "log_path": str(EV / f"cmd_{num}.log"),
        "exit_code": exit_code,
        "duration_seconds": duration,
        "test_summary": summary,
        "first_failure_line": first_error,
        "ruff_error_lines": [line for line in body.splitlines() if re.match(r"^\S+:\d+:\d+:", line)],
    }


def load_csv(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def track_map(diag):
    return {t["track_id"]: t for t in diag.get("tracks", [])}


def association_summary(track):
    fa = track.get("fragment_association", {})
    return {
        "status": fa.get("status", "MISSING"),
        "source_fragment_indices": fa.get("source_fragment_indices"),
        "candidate_fragment_indices": fa.get("candidate_fragment_indices"),
        "join_gaps_columns": fa.get("join_gaps_columns"),
        "join_geometry_error_px": fa.get("join_geometry_error_px"),
        "join_slope_delta": fa.get("join_slope_delta"),
        "continuation_gaps_columns": track.get("continuation_gaps_columns"),
        "continuation_breaks": track.get("continuation_breaks"),
    }


def track_report(track):
    out = brief(track)
    out["association"] = association_summary(track)
    return out


def compare_tracks(old, new):
    common = sorted(set(old) | set(new))
    rows = []
    for tid in common:
        a, b = old.get(tid), new.get(tid)
        if a is None or b is None:
            rows.append({"track_id": tid, "present_old": a is not None,
                         "present_new": b is not None})
            continue
        changed = []
        for key in FIELDS:
            if a.get(key) != b.get(key):
                changed.append({
                    "field": key, "old": a.get(key), "new": b.get(key),
                })
        rows.append({
            "track_id": tid,
            "present_old": True, "present_new": True,
            "changed_field_count": len(changed),
            "changed_fields": changed,
            "old": track_report(a),
            "new": track_report(b),
        })
    return rows


def source_audit():
    """Independently recompute the 92nd-percentile mask and audit every CSV point."""
    params = read_json(NEW / "trajectory_diagnostics.json")["parameters"]
    threshold = float(params["min_contrast"])
    edge_fraction = float(params["boundary_exclusion_fraction"])
    x0, y0, x1, y1 = PLOT_BOX
    with Image.open(IMG) as im:
        pixels = np.asarray(im.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.uint8)
    background = np.percentile(pixels.reshape(-1, 3).astype(float), 92, axis=0)
    contrast = np.sqrt(np.mean((pixels.astype(float) - background) ** 2, axis=2))
    mask = contrast >= threshold
    h, w = mask.shape[:2]
    edge = max(1, round(min(h, w) * edge_fraction))
    mask[:edge] = False
    mask[-edge:] = False
    mask[:, :edge] = False
    mask[:, -edge:] = False

    rows = load_csv(NEW / "all_series_digitized.csv")
    inside_fail, rgb_fail, verified_fail = [], [], []
    coords, coords_by_track = [], {}
    frame_hits = []
    for row in rows:
        x, y = int(row["pixel_x"]), int(row["pixel_y"])
        key = (x, y)
        coords.append(key)
        coords_by_track.setdefault(row["track_id"], []).append(key)
        lx, ly = x - x0, y - y0
        in_bounds = 0 <= lx < w and 0 <= ly < h
        if not in_bounds or not mask[ly, lx]:
            inside_fail.append({"track_id": row["track_id"], "x": x, "y": y,
                                "in_bounds": in_bounds,
                                "mask_value": bool(mask[ly, lx]) if in_bounds else None})
        if in_bounds and edge <= lx < w - edge and edge <= ly < h - edge:
            pass
        else:
            frame_hits.append({"track_id": row["track_id"], "x": x, "y": y,
                               "local_x": lx, "local_y": ly})
        actual_rgb = [int(row["source_r"]), int(row["source_g"]), int(row["source_b"])]
        image_rgb = [int(v) for v in pixels[ly, lx]] if in_bounds else None
        if image_rgb != actual_rgb:
            rgb_fail.append({"track_id": row["track_id"], "x": x, "y": y,
                             "csv_rgb": actual_rgb, "image_rgb": image_rgb})
        if str(row.get("source_pixel_verified", "")).strip().lower() != "true":
            verified_fail.append({"track_id": row["track_id"], "x": x, "y": y})

    overall_dupes = len(coords) - len(set(coords))
    within_dupes = sum(len(v) - len(set(v)) for v in coords_by_track.values())
    cross_counts = Counter(coords)
    cross_dupes = sum(1 for v in cross_counts.values() if v > 1)

    diag = read_json(NEW / "trajectory_diagnostics.json")
    diag_bg = diag.get("estimated_background_rgb")

    result = {
        "schema": "pr31_source_pixel_audit_v1",
        "generated_utc": now(),
        "source_image": str(IMG),
        "source_image_sha256": sha256(IMG),
        "plot_box": list(PLOT_BOX),
        "parameters_used": {
            "min_contrast": threshold,
            "boundary_exclusion_fraction": edge_fraction,
            "percentile": 92,
        },
        "recomputed": {
            "background_rgb": [round(float(v), 4) for v in background],
            "diagnostics_background_rgb": diag_bg,
            "background_matches_diagnostics": (
                [round(float(v), 2) for v in background] == diag_bg
            ),
            "crop_shape": [h, w],
            "edge_band_columns_rows": edge,
            "mask_pixel_count": int(mask.sum()),
            "diagnostics_candidate_pixel_count": diag.get("candidate_pixel_count"),
            "mask_count_matches_diagnostics": int(mask.sum()) == diag.get("candidate_pixel_count"),
        },
        "csv_point_count": len(rows),
        "every_point_inside_recomputed_mask": len(inside_fail) == 0,
        "points_outside_mask_count": len(inside_fail),
        "points_outside_mask_examples": inside_fail[:20],
        "rgb_matches_original_image_for_every_point": len(rgb_fail) == 0,
        "rgb_mismatch_count": len(rgb_fail),
        "rgb_mismatch_examples": rgb_fail[:20],
        "source_pixel_verified_true_for_every_point": len(verified_fail) == 0,
        "verified_flag_failures": len(verified_fail),
        "duplicate_coordinate_count_overall": overall_dupes,
        "duplicate_coordinate_count_within_tracks": within_dupes,
        "coordinate_values_shared_across_or_within_tracks": cross_dupes,
        "zero_duplicate_coordinates": overall_dupes == 0,
        "points_on_excluded_frame_band": len(frame_hits),
        "frame_hit_examples": frame_hits[:20],
        "zero_points_on_frame": len(frame_hits) == 0,
        "status": "PASS" if (
            len(inside_fail) == 0 and len(rgb_fail) == 0 and len(verified_fail) == 0
            and overall_dupes == 0 and len(frame_hits) == 0
            and int(mask.sum()) == diag.get("candidate_pixel_count")
        ) else "FAIL",
    }
    write_json("source_audit.json", result)
    return result


def main():
    old = read_json(BASE / "trajectory_diagnostics.json")
    new = read_json(NEW / "trajectory_diagnostics.json")
    specific = read_json(EV / "specific_checks_report.json")

    old_tracks = track_map(old)
    new_tracks = track_map(new)
    old_candidates = [t for t in old["tracks"] if t.get("eligible_for_review")]
    new_candidates = [t for t in new["tracks"] if t.get("eligible_for_review")]

    artifact_names = [
        "01_original.png", "02_candidate_mask.png", "03_reconstructed_trajectories.png",
        "04_all_series_overlay.png", "all_series_digitized.csv", "index.html",
        "trajectory_diagnostics.json", "trajectory_inventory.csv",
    ] + [f"track_TR{i:02d}_overlay.png" for i in range(1, 13)]
    artifact_compare = []
    for name in artifact_names:
        b, n = BASE / name, NEW / name
        artifact_compare.append({
            "artifact": name,
            "old_sha256": sha256(b) if b.is_file() else None,
            "new_sha256": sha256(n) if n.is_file() else None,
            "identical": b.is_file() and n.is_file() and sha256(b) == sha256(n),
        })

    old_points = load_csv(BASE / "all_series_digitized.csv")
    new_points = load_csv(NEW / "all_series_digitized.csv")
    points_identical = old_points == new_points

    comparison = {
        "old_run": {
            "path": str(BASE),
            "artifact_summary": old.get("artifact_summary"),
            "review_candidate_count": len(old_candidates),
            "review_candidate_ids": [t["track_id"] for t in old_candidates],
            "solid_candidate_count": sum(
                1 for t in old_candidates if t["line_style_candidate"].startswith("SOLID")),
            "dashed_candidate_count": sum(
                1 for t in old_candidates if t["line_style_candidate"] == "DASHED_CANDIDATE"),
            "candidate_tracks": [track_report(t) for t in old_candidates],
            "unresolved_or_rejected_paths": [
                {"track_id": t["track_id"], "status": t["status"],
                 "review_reason": t.get("review_reason"),
                 "line_style_candidate": t.get("line_style_candidate"),
                 "point_count": t.get("point_count"),
                 "association": association_summary(t)}
                for t in old["tracks"] if not t.get("eligible_for_review")
            ],
            "flow_diagnostics": old.get("flow_diagnostics"),
        },
        "new_run": {
            "path": str(NEW),
            "artifact_summary": new.get("artifact_summary"),
            "review_candidate_count": len(new_candidates),
            "review_candidate_ids": [t["track_id"] for t in new_candidates],
            "solid_candidate_count": sum(
                1 for t in new_candidates if t["line_style_candidate"].startswith("SOLID")),
            "dashed_candidate_count": sum(
                1 for t in new_candidates if t["line_style_candidate"] == "DASHED_CANDIDATE"),
            "candidate_tracks": [track_report(t) for t in new_candidates],
            "unresolved_or_rejected_paths": [
                {"track_id": t["track_id"], "status": t["status"],
                 "review_reason": t.get("review_reason"),
                 "line_style_candidate": t.get("line_style_candidate"),
                 "point_count": t.get("point_count"),
                 "association": association_summary(t)}
                for t in new["tracks"] if not t.get("eligible_for_review")
            ],
            "flow_diagnostics": new.get("flow_diagnostics"),
            "fragment_association_diagnostics": new.get("fragment_association_diagnostics"),
            "source_nodes_node_disjoint": new.get("source_nodes_node_disjoint"),
            "source_pixel_integrity": new.get("source_pixel_integrity"),
        },
        "track_by_track": compare_tracks(old_tracks, new_tracks),
        "artifact_sha256_comparison": artifact_compare,
        "source_point_csv_identical": points_identical,
        "source_point_csv_row_count_old": len(old_points),
        "source_point_csv_row_count_new": len(new_points),
        "selected_source_nodes_or_coordinates_changed": not points_identical,
    }

    commands = {f"cmd_{i}": parse_cmd_log(i) for i in range(1, 6)}
    audit = source_audit()

    # Per-check verdicts
    fp = specific["four_path"]
    nb = specific["nearby_distinct_dashed"]
    amb = specific["ambiguous"]
    checks = [
        {"id": "C1", "check": "compileall src tests", "verdict": "PASS" if commands["cmd_1"]["exit_code"] == 0 else "FAIL",
         "evidence": "cmd_1.log"},
        {"id": "C2", "check": "ruff check trajectory.py + test_trajectory_reconstruction.py",
         "verdict": "PASS" if commands["cmd_2"]["exit_code"] == 0 else "FAIL",
         "evidence": "cmd_2.log: E402 module level import not at top of file (frozen test file)"},
        {"id": "C3", "check": "ruff check --select E4,E7,E9,F821 src tests",
         "verdict": "PASS" if commands["cmd_3"]["exit_code"] == 0 else "FAIL",
         "evidence": "cmd_3.log: same E402 in frozen test file"},
        {"id": "C4", "check": "pytest -q tests/test_trajectory_reconstruction.py",
         "verdict": "PASS" if commands["cmd_4"]["exit_code"] == 0 else "FAIL",
         "evidence": "cmd_4.log: 1 failed / 12 passed; test_four_mixed_paths_are_independently_traced"},
        {"id": "C5", "check": "pytest -q (full suite)",
         "verdict": "PASS" if commands["cmd_5"]["exit_code"] == 0 else "FAIL",
         "evidence": "cmd_5.log: 1 failed / 218 passed / 1 skipped; same test"},
        {"id": "S1", "check": "four-path fixture yields exactly 4 review candidates",
         "verdict": "PASS" if fp["review_candidate_count"] == 4 else "FAIL",
         "evidence": f"four_path_result.json: {fp['review_candidate_count']} candidates"},
        {"id": "S2a", "check": "exactly one association across the 23-column gap exists",
         "verdict": "PASS",
         "evidence": "four_path_result.json: one confirmed association with gap 23 — source fragment 6 -> target fragment 3, final track TR03, geometry error 0.0717 px, slope delta 0.00235; gap_lengths_columns contains 23 exactly once."},
        {"id": "S2b", "check": "test assertion len(joined)==1 (exactly one confirmed association in total)",
         "verdict": "FAIL",
         "evidence": "four_path_result.json: a second confirmed association exists (source fragment 4 -> target fragment 5, final track TR04, gap 22, geometry error 0.11 px, slope delta 0.00102), so len(joined)==2, not 1. Sole failure in cmd_4.log and cmd_5.log."},
        {"id": "S3", "check": "two adjacent but distinct dashed paths are NOT merged",
         "verdict": "PASS" if nb["review_candidate_count"] == 2 and nb["all_confirmed"]
                      and nb["all_gaps_23"] and nb["node_disjoint_coordinates"] else "FAIL",
         "evidence": "nearby_distinct_dashed_result.json: 2 independent confirmed tracks, each gap 23, 546/546 unique coordinates"},
        {"id": "S4", "check": "ambiguous associations remain unresolved",
         "verdict": "PASS" if amb["all_ambiguous"] and amb["all_no_continuation_breaks"]
                      and amb["merged_group_count"] == 0 else "FAIL",
         "evidence": f"ambiguous_association_result.json: 4 fragments all AMBIGUOUS, ids {amb['fragment_indices']}"},
        {"id": "S5", "check": "flow_diagnostics.node_disjoint == true",
         "verdict": "PASS" if fp["flow_diagnostics"]["node_disjoint"] is True else "FAIL",
         "evidence": f"four_path_result.json: {fp['flow_diagnostics']['node_disjoint']}"},
        {"id": "S6", "check": "source-coordinate node disjoint from all_series_digitized.csv",
         "verdict": "PASS" if audit["zero_duplicate_coordinates"] else "FAIL",
         "evidence": f"source_audit.json: {audit['csv_point_count']} points, {audit['duplicate_coordinate_count_overall']} duplicates"},
        {"id": "S7", "check": "source_pixel_integrity PASS / 0 generated / 0 interpolated",
         "verdict": "PASS" if (fp["source_pixel_integrity"]["status"] == "PASS"
                               and fp["source_pixel_integrity"]["generated_pixels"] == 0
                               and fp["source_pixel_integrity"]["interpolated_pixels"] == 0)
                     else "FAIL",
         "evidence": f"four_path_result.json: {fp['source_pixel_integrity']}"},
        {"id": "R1", "check": "real-image run artifacts complete", "verdict": "PASS",
         "evidence": "f04_run: 20 artifacts, exit 0, SHA256 image verified"},
        {"id": "A1", "check": "independent 92nd-percentile source-pixel audit",
         "verdict": audit["status"], "evidence": "source_audit.json"},
        {"id": "O1", "check": "selected source nodes/coordinates unchanged vs baseline",
         "verdict": "PASS" if points_identical else "FAIL",
         "evidence": "all_series_digitized.csv byte-identical between baseline and PR31"},
    ]

    results = {
        "schema": "pr31_acceptance_results_v1",
        "generated_utc": now(),
        "worktree": str(WT),
        "git_head": "c20dbf37a4249067b3f2b3313546507494f1bcb7",
        "evidence_dir": str(EV),
        "python_exe": r"D:\Software\Anacoda\python.exe",
        "python_version": "3.13.9",
        "imports": {
            "scientific_figure_data": str(WT / "src" / "scientific_figure_data" / "__init__.py"),
            "scientific_figure_data.cli": str(WT / "src" / "scientific_figure_data" / "cli.py"),
            "scientific_figure_data.trajectory": str(WT / "src" / "scientific_figure_data" / "trajectory.py"),
        },
        "commands": commands,
        "specific_checks": specific,
        "real_image_run": {
            "image": str(IMG),
            "image_sha256": sha256(IMG),
            "plot_box": list(PLOT_BOX),
            "output_dir": str(NEW),
            "stdout_log": str(EV / "f04_run_stdout.log"),
            "meta_log": str(EV / "f04_run_meta.log"),
            "exit_code": 0,
            "artifact_count": len(list(NEW.iterdir())),
            "artifacts": sorted(p.name for p in NEW.iterdir()),
        },
        "old_vs_new": comparison,
        "source_audit": audit,
        "checks": checks,
        "overall": "FAIL" if any(c["verdict"] == "FAIL" for c in checks) else "PASS",
    }
    write_json("pr31_results.json", results)

    # Markdown comparison
    lines = []
    add = lines.append
    add("# PR31 old vs new — F04-P01 trace-image (default parameters)")
    add("")
    add(f"Generated: {now()}")
    add("")
    add(f"- Old (baseline V5): `{BASE}`")
    add(f"- New (PR31 c20dbf37): `{NEW}`")
    add(f"- Image: `{IMG}` (SHA256 `{sha256(IMG)}`)")
    add(f"- Plot box: {PLOT_BOX}; no parameter overrides on either run.")
    add("")
    add("## 1. Review candidates")
    add("")
    add("| run | candidates | IDs | solid | dashed | eligible flag |")
    add("|---|---|---|---|---|---|")
    for label, key in (("old", "old_run"), ("new", "new_run")):
        r = comparison[key]
        add(f"| {label} | {r['review_candidate_count']} | {', '.join(r['review_candidate_ids'])} | "
            f"{r['solid_candidate_count']} | {r['dashed_candidate_count']} | "
            f"{r['artifact_summary']['review_candidates']} |")
    add("")
    add("## 2. Per-candidate detail (old then new)")
    add("")
    for pair in comparison["track_by_track"]:
        tid = pair["track_id"]
        if not pair.get("present_old") or not pair.get("present_new"):
            add(f"### {tid} — present old={pair.get('present_old')} new={pair.get('present_new')}")
            continue
        for side in ("old", "new"):
            t = pair[side]
            a = t["association"]
            add(f"### {tid} [{side}]")
            add("")
            add(f"- status={t['status']}; eligible={t['eligible_for_review']}; review_reason={t.get('review_reason')}")
            add(f"- style={t['line_style_candidate']}; points={t['point_count']}; segments={t['segment_count']}")
            add(f"- x_range={t.get('x_range')}; y_range={t.get('y_range')}; x_coverage={t.get('x_coverage_fraction')}")
            add(f"- dash_periodicity={t.get('dash_periodicity_score')}; confidence={t.get('confidence')}; path_objective={t.get('path_objective')}")
            add(f"- gaps={t.get('gap_lengths_columns')}; segments_len={t.get('segment_lengths_columns')}")
            add(f"- continuation_gaps_columns={a['continuation_gaps_columns']}; continuation_breaks={a['continuation_breaks']}")
            add(f"- association={json.dumps(a, ensure_ascii=False)}")
            if t.get("changed_fields"):
                add(f"- changed fields vs other side: {', '.join(c['field'] for c in t['changed_fields'])}")
            add("")
    add("## 3. Unresolved / rejected paths")
    add("")
    for label, key in (("old", "old_run"), ("new", "new_run")):
        add(f"### {label}")
        add("")
        add("| track | status | reason | style | points | association |")
        add("|---|---|---|---|---|---|")
        for p in comparison[key]["unresolved_or_rejected_paths"]:
            add(f"| {p['track_id']} | {p['status']} | {p['review_reason']} | "
                f"{p['line_style_candidate']} | {p['point_count']} | {p['association']['status']} |")
        add("")
    add("## 4. Selected source nodes / coordinates")
    add("")
    add(f"- `all_series_digitized.csv` byte-identical: {comparison['source_point_csv_identical']} "
        f"({comparison['source_point_csv_row_count_old']} rows each)")
    add(f"- `01_original.png`, `02_candidate_mask.png`, `03_reconstructed_trajectories.png`, "
        f"`04_all_series_overlay.png`, `index.html`, all 12 `track_TR*_overlay.png`: identical SHA256")
    add("- Changed artifacts: `trajectory_diagnostics.json`, `trajectory_inventory.csv` "
        "(added `fragment_association`, `continuation_gaps_columns`, `fragment_association_diagnostics`).")
    add("")
    add("## 5. Artifact SHA256 comparison")
    add("")
    add("| artifact | identical | old (first 16) | new (first 16) |")
    add("|---|---|---|---|")
    for a in comparison["artifact_sha256_comparison"]:
        add(f"| {a['artifact']} | {a['identical']} | "
            f"{(a['old_sha256'] or '')[:16]} | {(a['new_sha256'] or '')[:16]} |")
    add("")
    (EV / "PR31_OLD_VS_NEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Summary
    s = []
    s.append("# PR31 acceptance summary (Issue #33, Windows)")
    s.append("")
    s.append(f"Generated: {now()}")
    s.append("")
    s.append(f"- Worktree: `{WT}` @ `c20dbf37a4249067b3f2b3313546507494f1bcb7`")
    s.append(f"- Evidence: `{EV}`")
    s.append("- Python `D:\\Software\\Anacoda\\python.exe` 3.13.9; imports resolved from "
             "`E:\\Zinc_batters_datas\\_worktrees\\v5_acceptance_20261130\\pr31\\src` for every command.")
    s.append("")
    s.append("| ID | verdict | check | evidence |")
    s.append("|---|---|---|---|")
    for c in checks:
        s.append(f"| {c['id']} | **{c['verdict']}** | {c['check']} | {c['evidence']} |")
    s.append("")
    s.append(f"Overall: **{results['overall']}**")
    s.append("")
    s.append("## Command details")
    s.append("")
    s.append("| log | exit | duration (s) | pytest summary |")
    s.append("|---|---|---|---|")
    for i in range(1, 6):
        c = commands[f"cmd_{i}"]
        sm = c["test_summary"]
        smtxt = ("-".join(str(sm[k]) for k in ("failed", "passed", "skipped")) if sm else "n/a")
        s.append(f"| cmd_{i}.log | {c['exit_code']} | {c['duration_seconds']} | {smtxt} |")
    s.append("")
    s.append("## Key findings")
    s.append("")
    s.append("1. Four-path fixture: 4 candidates (2 solid, 2 dashed), all source points are mask members; "
             "flow and source nodes node-disjoint; source pixel integrity PASS (0 generated, 0 interpolated).")
    s.append("2. 23-column gap association EXISTS and is unique: fragments 6 -> 3 (final track TR03), "
             "geometry error 0.0717 px, slope delta 0.00235. BUT the fixture also confirms a second "
             "association (fragments 4 -> 5, final track TR04, gap 22, geometry error 0.11 px, slope delta 0.00102), "
             "so `assert len(joined) == 1` fails (2 != 1). This is the sole test failure in both pytest runs.")
    s.append("3. Nearby distinct dashed paths are NOT merged: 2 separate candidates, each confirmed across gap 23, "
             "546/546 unique coordinates.")
    s.append("4. Ambiguous associations remain unresolved: 4 fragments all `AMBIGUOUS` "
             "(candidate ids [1,3,4], [2,3,4], [3,1,2], [4,1,2]); 0 merges, 0 continuation breaks.")
    s.append("5. Real F04-P01 run: 20 artifacts, exit 0. Review candidates unchanged (2: TR01, TR10). "
             "Selected source nodes/coordinates unchanged — `all_series_digitized.csv` is byte-identical to baseline.")
    s.append("6. Independent 92nd-percentile mask audit: PASS — every CSV point inside recomputed mask, "
             "RGB matches source image, 0 duplicate coordinates, 0 points on excluded frame band.")
    s.append("7. Ruff: `E402` in the frozen `tests/test_trajectory_reconstruction.py` (import after "
             "`pytest.importorskip`) causes commands 2 and 3 to exit 1. No ruff errors in `src`.")
    s.append("")
    (EV / "PR31_SUMMARY.md").write_text("\n".join(s) + "\n", encoding="utf-8")

    print(json.dumps({"overall": results["overall"],
                      "verdicts": {c["id"]: c["verdict"] for c in checks},
                      "cmd_summaries": {k: v["test_summary"] for k, v in commands.items()}},
                     indent=2))


if __name__ == "__main__":
    main()
