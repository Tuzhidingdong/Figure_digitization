"""READ-ONLY adapter: baseline F04 fragments -> PR32 trajectory_association helper.

Runs with cwd = pr32 worktree and PYTHONPATH = <pr32>/src so the helper under
test is the frozen PR32 source. Only reads the baseline diagnostics JSON; never
writes to inputs and never runs the detector.
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter
from pathlib import Path

from scientific_figure_data import trajectory_association as ta

DIAG = Path(
    r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130"
    r"\baseline_reproduction\f04_run\trajectory_diagnostics.json"
)
EVIDENCE = Path(
    r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130"
    r"\pr32_fragment_association"
)
OUT = EVIDENCE / "f04_fragments"
TARGET_TRACKS = ["TR02", "TR03", "TR04", "TR05", "TR06", "TR07", "TR09"]


def jdump(obj, path):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads(DIAG.read_text(encoding="utf-8"))
    tracks = {t["track_id"]: t for t in data["tracks"]}
    manifest = {
        "adapter": "f04_adapter.py",
        "helper_module_file": ta.__file__,
        "helper_api": ["associate_fragments", "AssociationConfig"],
        "diagnostics_input": str(DIAG),
        "diagnostics_input_sha256": None,
        "target_tracks": TARGET_TRACKS,
        "fragment_id_scheme": "<source_track_id>_s<segment_index:02d>",
        "point_schema": {
            "x": "segment point pixel_x",
            "y": "segment point pixel_y",
            "width": "matching point_record.source_run_width",
            "rgb": "matching point_record.source_rgb",
            "provenance": (
                "source_track_id, segment_index, source_point_index, pixel_x, pixel_y, "
                "source_rgb, source_run_width, mean_contrast, peak_contrast (extra keys "
                "preserved verbatim by the helper)"
            ),
        },
    }
    import hashlib

    manifest["diagnostics_input_sha256"] = hashlib.sha256(DIAG.read_bytes()).hexdigest()

    fragments = []          # all source fragments (one per segment)
    submitted = []          # helper-eligible fragments (len(points) >= 2)
    unmapped = []
    mapping_stats = {"mapped_points": 0, "unmapped_points": 0, "duplicate_point_records": 0}
    node_counter = Counter()

    for tid in TARGET_TRACKS:
        track = tracks[tid]
        records = track["point_records"]
        rec_map = {}
        for r in records:
            key = (r["pixel_x"], r["pixel_y"])
            if key in rec_map:
                mapping_stats["duplicate_point_records"] += 1
            rec_map[key] = r
        for si, seg in enumerate(track["segments"]):
            fid = f"{tid}_s{si:02d}"
            pts = []
            frag_unmapped = []
            for pi, (x, y) in enumerate(seg):
                key = (int(x), int(y))
                node_counter[key] += 1
                rec = rec_map.get(key)
                if rec is None:
                    frag_unmapped.append({"fragment_id": fid, "source_point_index": pi,
                                          "pixel_x": x, "pixel_y": y})
                    unmapped.append({"fragment_id": fid, "source_point_index": pi,
                                     "pixel_x": x, "pixel_y": y,
                                     "source_track_id": tid, "segment_index": si})
                    continue
                pts.append({
                    "x": int(rec["pixel_x"]),
                    "y": int(rec["pixel_y"]),
                    "width": float(rec["source_run_width"]),
                    "rgb": [float(c) for c in rec["source_rgb"]],
                    "source_track_id": tid,
                    "segment_index": si,
                    "source_point_index": pi,
                    "pixel_x": int(rec["pixel_x"]),
                    "pixel_y": int(rec["pixel_y"]),
                    "source_rgb": list(rec["source_rgb"]),
                    "source_run_width": rec["source_run_width"],
                    "mean_contrast": rec.get("mean_contrast"),
                    "peak_contrast": rec.get("peak_contrast"),
                })
                mapping_stats["mapped_points"] += 1
            eligible = len(pts) >= 2 and len(frag_unmapped) == 0
            reason = ("OK" if eligible else
                      "UNMAPPED_POINTS" if frag_unmapped else
                      "SINGLE_POINT_SEGMENT_HELPER_REQUIRES_2")
            frag = {
                "fragment_id": fid,
                "source_track_id": tid,
                "segment_index": si,
                "source_segment_index": si,
                "source_segment_point_count": len(seg),
                "helper_point_count": len(pts),
                "eligible_for_helper": eligible,
                "eligibility_reason": reason,
                "x0": pts[0]["x"] if pts else None,
                "x1": pts[-1]["x"] if pts else None,
                "y0": pts[0]["y"] if pts else None,
                "y1": pts[-1]["y"] if pts else None,
                "unmapped_points": frag_unmapped,
                "points": pts,
            }
            fragments.append(frag)
            if eligible:
                submitted.append({"fragment_id": fid, "points": pts})

    mapping_stats["unmapped_points"] = len(unmapped)
    manifest["source_fragment_count"] = len(fragments)
    manifest["helper_submitted_fragment_count"] = len(submitted)
    manifest["non_submitted_single_point_fragments"] = [
        f["fragment_id"] for f in fragments if not f["eligible_for_helper"]]
    manifest["node_overlap_fragments"] = [k for k, v in node_counter.items() if v > 1]
    jdump(manifest, OUT / "adapter_manifest.json")
    jdump({"unmapped_points": unmapped, "mapping_stats": mapping_stats},
          OUT / "unmapped_points.json")

    # Call the PR32 helper conservatively with its documented default config.
    call_record = {
        "call": "associate_fragments(fragments)",
        "config": None,
        "config_effective": None,
        "input_fragment_count": len(submitted),
        "exception": None,
        "result_schema_version": None,
        "result_status": None,
    }
    result = None
    try:
        result = ta.associate_fragments(submitted)
        call_record["config_effective"] = result["association_diagnostics"]["config"]
        call_record["result_schema_version"] = result["schema_version"]
        call_record["result_status"] = result["status"]
    except Exception as exc:  # keep the failure machine-readable, do not mask it
        call_record["exception"] = {"type": type(exc).__name__, "message": str(exc)}
    jdump(call_record, OUT / "helper_call.json")

    groups_out = []
    accepted = []
    refused = []
    provenance_check = {
        "submitted_point_count": sum(len(f["points"]) for f in submitted),
        "output_point_count": None,
        "output_points_identical_to_submitted_in_emission_order": None,
        "output_points_identical_to_submitted_when_sorted_by_provenance": None,
        "output_order_differs_from_input_order": None,
        "output_fragment_ids": [],
        "all_submitted_fragments_present": None,
    }
    if result is not None:
        diag = result["association_diagnostics"]
        for g in result["grouped_paths"]:
            seg_ids = [s["fragment_id"] for s in g["segments"]]
            groups_out.append({
                "track_id": g["track_id"],
                "status": g["status"],
                "association_status": g["association_status"],
                "line_style_candidate": g["line_style_candidate"],
                "source_fragment_ids": g["source_fragment_ids"],
                "segment_fragment_ids": seg_ids,
                "source_track_ids": sorted({fid.split("_s")[0] for fid in seg_ids}),
                "n_segments": len(seg_ids),
                "confidence": g["confidence"],
                "classification_evidence": g["classification_evidence"],
                "accepted_edges": [
                    {"source_fragment_id": e["source_fragment_id"],
                     "target_fragment_id": e["target_fragment_id"],
                     "decision": e["decision"],
                     "cost": e["cost"],
                     "confidence": e["confidence"],
                     "competing_alternatives": e["competing_alternatives"],
                     "best_cost_margin": e["best_cost_margin"]}
                    for e in g["association_evidence"]
                ],
                "segment_point_counts": [len(s["points"]) for s in g["segments"]],
            })
        for p in diag["proposed_associations"]:
            row = {
                "source_fragment_id": p["source_fragment_id"],
                "target_fragment_id": p["target_fragment_id"],
                "decision": p["decision"],
                "refusal_reasons": p.get("refusal_reasons", []),
                "cost": p["cost"],
                "confidence": p["confidence"],
                "decision_rule": p["decision_rule"],
                "competing_alternatives": p["competing_alternatives"],
                "best_cost_margin": p["best_cost_margin"],
                "features": p["features"],
            }
            (accepted if p["decision"] == "ACCEPTED" else refused).append(row)
        def prov_key(p):
            return (p.get("source_track_id"), p.get("segment_index"),
                    p.get("source_point_index"))

        out_points = [p for g in result["grouped_paths"] for s in g["segments"] for p in s["points"]]
        in_points = [dict(p) for f in submitted for p in f["points"]]
        provenance_check["output_point_count"] = len(out_points)
        provenance_check["output_points_identical_to_submitted_in_emission_order"] = (
            out_points == in_points)
        provenance_check["output_points_identical_to_submitted_when_sorted_by_provenance"] = (
            sorted(out_points, key=prov_key) == sorted(in_points, key=prov_key))
        provenance_check["output_order_differs_from_input_order"] = (
            out_points != in_points and
            provenance_check["output_points_identical_to_submitted_when_sorted_by_provenance"])
        provenance_check["output_fragment_ids"] = sorted(
            s["fragment_id"] for g in result["grouped_paths"] for s in g["segments"])
        provenance_check["all_submitted_fragments_present"] = (
            sorted(provenance_check["output_fragment_ids"]) == sorted(f["fragment_id"] for f in submitted))
        jdump(result, OUT / "helper_full_result.json")
    else:
        diag = {}

    results = {
        "step": "Step 3 - READ-ONLY adapter on real baseline F04 fragments",
        "helper_module_file": ta.__file__,
        "helper_call": call_record,
        "mapping_stats": mapping_stats,
        "unmapped_points": unmapped,
        "source_fragments": [
            {k: v for k, v in f.items() if k != "points"} for f in fragments],
        "source_fragments_with_points": fragments,
        "diagnostics_summary": diag,
        "grouped_paths": groups_out,
        "accepted_associations": accepted,
        "refused_or_rejected_associations": refused,
        "provenance_check": provenance_check,
        "note": (
            "Single-point source segments are preserved as source fragments but are not "
            "submitted to the helper because its input contract requires >=2 points per "
            "fragment. No fragments were merged and no 4-curve target was forced."
        ),
    }
    jdump(results, EVIDENCE / "f04_association_results.json")
    jdump(results, OUT / "f04_association_results.json")

    # CSV deliverables
    with (OUT / "fragments.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["fragment_id", "source_track_id", "segment_index", "source_segment_point_count",
                    "helper_point_count", "eligible_for_helper", "eligibility_reason",
                    "x0", "x1", "y0", "y1"])
        for f in fragments:
            w.writerow([f["fragment_id"], f["source_track_id"], f["segment_index"],
                        f["source_segment_point_count"], f["helper_point_count"],
                        f["eligible_for_helper"], f["eligibility_reason"],
                        f["x0"], f["x1"], f["y0"], f["y1"]])
    with (OUT / "points.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["fragment_id", "source_track_id", "segment_index", "source_point_index",
                    "x", "y", "width", "rgb", "source_run_width", "source_rgb",
                    "mean_contrast", "peak_contrast"])
        for f in fragments:
            for p in f["points"]:
                w.writerow([f["fragment_id"], f["source_track_id"], f["segment_index"],
                            p["source_point_index"], p["x"], p["y"], p["width"],
                            json.dumps(p["rgb"]), p["source_run_width"],
                            json.dumps(p["source_rgb"]), p["mean_contrast"], p["peak_contrast"]])
    with (OUT / "groups.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["group_track_id", "status", "association_status", "line_style_candidate",
                    "source_fragment_ids", "source_track_ids", "n_segments",
                    "segment_fragment_ids", "segment_point_counts", "confidence",
                    "classification_rule", "accepted_edge_ids"])
        for g in groups_out:
            w.writerow([g["track_id"], g["status"], g["association_status"],
                        g["line_style_candidate"], "|".join(g["source_fragment_ids"]),
                        "|".join(g["source_track_ids"]), g["n_segments"],
                        "|".join(g["segment_fragment_ids"]),
                        "|".join(map(str, g["segment_point_counts"])), g["confidence"],
                        g["classification_evidence"].get("classification_rule"),
                        "|".join(f'{e["source_fragment_id"]}->{e["target_fragment_id"]}'
                                 for e in g["accepted_edges"])])
    def assoc_rows(rows, path):
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["source_fragment_id", "target_fragment_id", "decision", "refusal_reasons",
                        "cost", "confidence", "decision_rule", "competing_source_side",
                        "competing_target_side", "margin_source_side", "margin_target_side",
                        "features_json"])
            for p in rows:
                w.writerow([p["source_fragment_id"], p["target_fragment_id"], p["decision"],
                            "|".join(p["refusal_reasons"]), p["cost"], p["confidence"],
                            p["decision_rule"],
                            "|".join(p["competing_alternatives"]["source_side"]),
                            "|".join(p["competing_alternatives"]["target_side"]),
                            p["best_cost_margin"]["source_side"],
                            p["best_cost_margin"]["target_side"],
                            json.dumps(p["features"], sort_keys=True)])
    assoc_rows(accepted, OUT / "accepted_associations.csv")
    assoc_rows(refused, OUT / "refused_associations.csv")

    # Short HTML review page
    css = "<style>body{font-family:Consolas,monospace;font-size:12px} table{border-collapse:collapse} td,th{border:1px solid #aaa;padding:3px 6px}</style>"
    def table(headers, rows):
        h = "<tr>" + "".join(f"<th>{x}</th>" for x in headers) + "</tr>"
        b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        return f"<table>{h}{b}</table>"
    html = ["<!doctype html><html><head><meta charset='utf-8'><title>PR32 F04 fragments</title>", css,
            "</head><body>", "<h2>PR32 F04 fragment association (read-only adapter)</h2>",
            f"<p>Helper: {ta.__file__}</p>",
            f"<p>Fragments: {len(fragments)} total / {len(submitted)} submitted; "
            f"unmapped points: {len(unmapped)}; groups: {len(groups_out)}</p>"]
    html.append("<h3>Groups</h3>")
    html.append(table(["group", "status", "style", "fragments", "confidence"],
                      [[g["track_id"], g["status"], g["line_style_candidate"],
                        ", ".join(g["source_fragment_ids"]), g["confidence"]] for g in groups_out]))
    html.append("<h3>Accepted associations</h3>")
    html.append(table(["source", "target", "cost", "margin(src/dst)"],
                      [[p["source_fragment_id"], p["target_fragment_id"], p["cost"],
                        f'{p["best_cost_margin"]["source_side"]}/{p["best_cost_margin"]["target_side"]}']
                       for p in accepted]))
    html.append("<h3>Refused associations (first 40)</h3>")
    html.append(table(["source", "target", "reasons", "cost"],
                      [[p["source_fragment_id"], p["target_fragment_id"],
                        ", ".join(p["refusal_reasons"]), p["cost"]] for p in refused[:40]]))
    html.append("</body></html>")
    (OUT / "f04_fragments_review.html").write_text("\n".join(html), encoding="utf-8")

    print(json.dumps({
        "helper_module": ta.__file__,
        "source_fragments": len(fragments),
        "submitted_fragments": len(submitted),
        "unmapped_points": len(unmapped),
        "groups": len(groups_out),
        "accepted_edges": len(accepted),
        "refused_pairs": len(refused),
        "exception": call_record["exception"],
        "provenance_check": provenance_check,
        "diagnostics_summary": diag,
    }, indent=2))


if __name__ == "__main__":
    main()
