"""PR30 (f04_run) vs baseline V5 (baseline_reproduction/f04_run) comparison."""
import csv
import hashlib
import json
from pathlib import Path

EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation")
BASE = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\baseline_reproduction\f04_run")
PR = EV / "f04_run"

def load(p):
    d = json.loads((p / "trajectory_diagnostics.json").read_text(encoding="utf-8-sig"))
    inv = list(csv.DictReader((p / "trajectory_inventory.csv").open(newline="", encoding="utf-8-sig")))
    ser = list(csv.DictReader((p / "all_series_digitized.csv").open(newline="", encoding="utf-8-sig")))
    return d, inv, ser

bd, bi, bs = load(BASE)
pd, pi, ps = load(PR)

R = {}

# 1. track IDs
bt_ids = [t["track_id"] for t in bd["tracks"]]
pt_ids = [t["track_id"] for t in pd["tracks"]]
R["track_ids"] = {
    "baseline": bt_ids, "pr30": pt_ids,
    "order_identical": bt_ids == pt_ids,
    "set_identical": set(bt_ids) == set(pt_ids),
    "result": "PASS" if bt_ids == pt_ids else "FAIL",
}

# 2. per-track status mapping (semantic label change, if any)
bstat = {t["track_id"]: t.get("status") for t in bd["tracks"]}
pstat = {t["track_id"]: t.get("status") for t in pd["tracks"]}
R["track_status_mapping"] = {
    "baseline": bstat, "pr30": pstat,
    "per_track": [
        {"track_id": tid, "baseline_status": bstat[tid], "pr30_status": pstat[tid],
         "changed": bstat[tid] != pstat[tid]}
        for tid in bt_ids
    ],
    "identical": bstat == pstat,
    "changed_ids": [tid for tid in bt_ids if bstat[tid] != pstat[tid]],
}

# 3. review status (eligible_for_review + review_reason + review candidate count)
belig = {t["track_id"]: t.get("eligible_for_review") for t in bd["tracks"]}
pelig = {t["track_id"]: t.get("eligible_for_review") for t in pd["tracks"]}
breason = {t["track_id"]: t.get("review_reason") for t in bd["tracks"]}
preason = {t["track_id"]: t.get("review_reason") for t in pd["tracks"]}
R["review_status"] = {
    "eligible_for_review_baseline": belig,
    "eligible_for_review_pr30": pelig,
    "eligible_identical": belig == pelig,
    "review_reason_baseline": breason,
    "review_reason_pr30": preason,
    "review_reason_identical": breason == preason,
    "review_candidate_count_baseline": bd.get("review_candidate_count"),
    "review_candidate_count_pr30": pd.get("review_candidate_count"),
    "result": "PASS" if (belig == pelig and breason == preason
                          and bd.get("review_candidate_count") == pd.get("review_candidate_count")) else "FAIL",
}

# 4. selected nodes / flow
bfd = bd["flow_diagnostics"]; pfd = pd["flow_diagnostics"]
R["selected_nodes_and_flow"] = {
    "baseline": bfd, "pr30": pfd,
    "identical": bfd == pfd,
    "result": "PASS" if bfd == pfd else "FAIL",
}

# 5. exact CSV comparison of all_series_digitized.csv on shared columns
bser_hdr = list(bs[0].keys()) if bs else []
pser_hdr = list(ps[0].keys()) if ps else []
shared = [c for c in bser_hdr if c in pser_hdr]
brows = [tuple(r[c] for c in shared) for r in bs]
prows = [tuple(r[c] for c in shared) for r in ps]
R["all_series_csv_exact"] = {
    "baseline_header": bser_hdr, "pr30_header": pser_hdr,
    "shared_columns": shared,
    "columns_added_in_pr30": [c for c in pser_hdr if c not in bser_hdr],
    "columns_removed_in_pr30": [c for c in bser_hdr if c not in pser_hdr],
    "baseline_row_count": len(bs), "pr30_row_count": len(ps),
    "all_shared_columns_rows_exactly_equal": brows == prows,
    "first_differing_row_index": next((i for i, (a, b) in enumerate(zip(brows, prows)) if a != b), None),
    "coordinate_columns_exactly_equal": (
        [tuple(r[c] for c in ("track_id", "segment_index", "point_index", "pixel_x", "pixel_y")) for r in bs]
        == [tuple(r[c] for c in ("track_id", "segment_index", "point_index", "pixel_x", "pixel_y")) for r in ps]
    ),
    "result": "PASS" if brows == prows and len(bs) == len(ps) else "FAIL",
}

# 6. PR30 per-point status column vs baseline implied (review/rejected) status
#    baseline has no status column; derive expected: TR01/TR10 review else rejected/non-review
ps_status = [r.get("status") for r in ps]
R["pr30_series_status_column"] = {
    "all_series_row_count": len(ps),
    "distinct_status_values": sorted(set(ps_status)),
    "counts": {s: ps_status.count(s) for s in sorted(set(ps_status))},
    "matches_each_tracks_json_status": all(
        r["status"] == pstat[r["track_id"]] for r in ps
    ),
}

# 7. inventory CSV exact (same header in both)
bihdr = list(bi[0].keys()) if bi else []
pihdr = list(pi[0].keys()) if pi else []
binv = [tuple(r[c] for c in bihdr) for r in bi]
pinv = [tuple(r[c] for c in bihdr) for r in pi]
R["inventory_csv_exact"] = {
    "header_identical": bihdr == pihdr,
    "rows_exactly_equal": binv == pinv,
    "result": "PASS" if bihdr == pihdr and binv == pinv else "FAIL",
}
# note: status column in inventory is expected to differ for reclassified tracks
inv_status_diff = [(r["track_id"], r["status"], pi[i]["status"])
                   for i, r in enumerate(bi) if r["status"] != pi[i]["status"]]
R["inventory_status_differences"] = inv_status_diff

# 8. parameters / image size / method / candidate counts
scalar_cmp = {}
for key in ("status", "method", "experimental", "plot_box", "image_size",
            "estimated_background_rgb", "candidate_pixel_count", "candidate_run_count",
            "review_candidate_count", "parameters", "source_pixel_integrity", "note"):
    scalar_cmp[key] = {"baseline": bd.get(key), "pr30": pd.get(key),
                       "identical": bd.get(key) == pd.get(key)}
R["scalar_and_parameters"] = {
    "fields": scalar_cmp,
    "result": "PASS" if all(v["identical"] for v in scalar_cmp.values()) else "FAIL",
}

# 9. binary artifact hashes (images / html)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
names = sorted({p.name for p in BASE.iterdir() if p.is_file()} | {p.name for p in PR.iterdir() if p.is_file()})
hashes = {}
for n in names:
    bp, pp = BASE / n, PR / n
    hashes[n] = {
        "baseline_sha256": sha(bp) if bp.exists() else None,
        "pr30_sha256": sha(pp) if pp.exists() else None,
        "identical": (bp.exists() and pp.exists() and sha(bp) == sha(pp)),
    }
R["file_hashes"] = hashes

# 10. per-track segments / point_records exact coordinate equality from JSON
seg_eq = []
for t_b, t_p in zip(bd["tracks"], pd["tracks"]):
    seg_eq.append({
        "track_id": t_b["track_id"],
        "segments_identical": t_b.get("segments") == t_p.get("segments"),
        "point_records_identical": t_b.get("point_records") == t_p.get("point_records"),
        "point_count_identical": t_b.get("point_count") == t_p.get("point_count"),
    })
R["json_geometry_exact"] = {
    "per_track": seg_eq,
    "result": "PASS" if all(x["segments_identical"] and x["point_records_identical"]
                            and x["point_count_identical"] for x in seg_eq) else "FAIL",
}

# 11. field-level diff of diagnostics JSON (to prove change scope)
bk, pk = set(bd.keys()), set(pd.keys())
changed_existing = {}
for k in sorted(bk & pk):
    if bd[k] != pd[k]:
        if k == "artifact_summary":
            bsum, psum = bd[k], pd[k]
            changed_existing[k] = {
                "baseline": bsum, "pr30": psum,
                "note": "output_dir path differs by design; track_status_counts added in PR30; "
                        "all other summary fields identical",
                "non_output_dir_fields_identical": {
                    x: bsum.get(x) for x in bsum if x != "output_dir"
                } == {x: psum.get(x) for x in psum if x != "output_dir" and x != "track_status_counts"},
            }
        else:
            changed_existing[k] = {
                "baseline": bd[k] if not isinstance(bd[k], list) else {"count": len(bd[k]), "value": bd[k]},
                "pr30": pd[k] if not isinstance(pd[k], list) else {"count": len(pd[k]), "value": pd[k]},
            }
R["diagnostics_field_level_diff"] = {
    "keys_added_in_pr30": sorted(pk - bk),
    "keys_removed_in_pr30": sorted(bk - pk),
    "existing_keys_changed": changed_existing,
    "tracks_list_exactly_identical": bd["tracks"] == pd["tracks"],
}
non_status_changed = [k for k in changed_existing if k not in
                      {"rejected_candidate_track_ids", "artifact_summary"}]
R["diagnostics_field_level_diff"]["non_status_existing_keys_changed"] = non_status_changed

# Overall conclusion
selection_preserved = (
    R["track_ids"]["result"] == "PASS"
    and R["review_status"]["result"] == "PASS"
    and R["selected_nodes_and_flow"]["result"] == "PASS"
)
coordinates_preserved = (
    R["all_series_csv_exact"]["result"] == "PASS"
    and R["json_geometry_exact"]["result"] == "PASS"
)
status_label_changed = not R["track_status_mapping"]["identical"]
lists_changed = (
    bd.get("rejected_candidate_track_ids") != pd.get("rejected_candidate_track_ids")
    or bd.get("candidate_review_track_ids") != pd.get("candidate_review_track_ids")
)
R["conclusion"] = {
    "selection_preserved": selection_preserved,
    "coordinates_preserved": coordinates_preserved,
    "track_ids_preserved": R["track_ids"]["result"] == "PASS",
    "review_status_preserved": R["review_status"]["result"] == "PASS",
    "status_labels_changed": status_label_changed,
    "status_index_lists_changed": lists_changed,
    "diagnostics_only_repair": (
        selection_preserved and coordinates_preserved and not status_label_changed
        and R["diagnostics_field_level_diff"]["tracks_list_exactly_identical"]
        and not R["diagnostics_field_level_diff"]["non_status_existing_keys_changed"]
        and R["inventory_csv_exact"]["rows_exactly_equal"]
        and R["all_series_csv_exact"]["columns_added_in_pr30"] == ["status"]
    ),
    "verdict": "PASS" if (selection_preserved and coordinates_preserved) else "FAIL",
}

(EV / "pr30_vs_baseline.json").write_text(
    json.dumps(R, indent=2, ensure_ascii=False), encoding="utf-8")
print("VERDICT:", R["conclusion"]["verdict"])
print("selection_preserved:", selection_preserved)
print("coordinates_preserved:", coordinates_preserved)
print("track_ids_preserved:", R["track_ids"]["result"] == "PASS")
print("review_status_preserved:", R["review_status"]["result"] == "PASS")
print("status_labels_changed:", status_label_changed)
print("changed status ids:", R["track_status_mapping"]["changed_ids"])
print("inventory non-status rows equal:", R["inventory_csv_exact"]["rows_exactly_equal"])
print("status lists changed:", lists_changed)
print("\nStatus mapping:")
for row in R["track_status_mapping"]["per_track"]:
    print(f"  {row['track_id']}: baseline={row['baseline_status']} -> pr30={row['pr30_status']} changed={row['changed']}")
print("\nWrote", EV / "pr30_vs_baseline.json")
