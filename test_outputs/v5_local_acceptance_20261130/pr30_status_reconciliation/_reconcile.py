"""Build the PR30 per-track status reconciliation (read-only on all outputs)."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation")
OUT = EV / "f04_run"

d = json.loads((OUT / "trajectory_diagnostics.json").read_text(encoding="utf-8-sig"))
tracks = d["tracks"]

# --- per-track indices from every source -------------------------------------
json_by_id = {t["track_id"]: t for t in tracks}

with (OUT / "trajectory_inventory.csv").open(newline="", encoding="utf-8-sig") as f:
    inv_rows = list(csv.DictReader(f))
inv_by_id = {r["track_id"]: r for r in inv_rows}
inv_status_cols = [c for c in inv_rows[0] if "status" in c.lower()] if inv_rows else []

with (OUT / "all_series_digitized.csv").open(newline="", encoding="utf-8-sig") as f:
    series_rows = list(csv.DictReader(f))
series_status_cols = [c for c in series_rows[0] if "status" in c.lower()] if series_rows else []
series_by_id = defaultdict(list)
for r in series_rows:
    series_by_id[r["track_id"]].append(r)

# --- all status-like fields / lists actually present -------------------------
status_like_keys = sorted(
    k for k, v in d.items()
    if ("status" in k.lower() or "review" in k.lower() or "reject" in k.lower()
        or "unresolved" in k.lower()) and not isinstance(v, (dict, list))
)
list_keys_of_interest = sorted(
    k for k, v in d.items()
    if isinstance(v, list) and v and all(isinstance(x, str) and x.startswith("TR") for x in v)
)
status_maps = {
    k: d[k] for k in d
    if isinstance(d[k], dict) and "status" in k.lower()
}

# --- expected membership derived strictly from per-track JSON status ---------
def ids_with_status(status):
    return sorted(t["track_id"] for t in tracks if t["status"] == status)

expected = {
    "candidate_review_track_ids": ids_with_status("CANDIDATE_REVIEW"),
    "unresolved_fragment_track_ids": ids_with_status("UNRESOLVED_FRAGMENT_PATH"),
    "rejected_candidate_track_ids": ids_with_status("REJECTED_WEAK_PATH"),
    "non_review_candidate_track_ids": sorted(
        t["track_id"] for t in tracks if t["status"] != "CANDIDATE_REVIEW"
    ),
}

# --- full 12-row matrix ------------------------------------------------------
matrix = []
for t in tracks:
    tid = t["track_id"]
    inv = inv_by_id.get(tid, {})
    pts = series_by_id.get(tid, [])
    pt_statuses = sorted({p[c] for p in pts for c in series_status_cols})
    matrix.append({
        "track_id": tid,
        "json_tracks_status": t["status"],
        "json_tracks_eligible_for_review": t["eligible_for_review"],
        "json_tracks_review_reason": t["review_reason"],
        "inventory_status": inv.get("status"),
        "inventory_eligible_for_review": inv.get("eligible_for_review"),
        "all_series_status_values": pt_statuses,
        "all_series_point_count": len(pts),
        "membership": {
            k: (tid in set(d.get(k, []))) for k in list_keys_of_interest
        },
        "point_count_json": t["point_count"],
        "point_count_inventory": inv.get("point_count"),
    })

# --- verification checks -----------------------------------------------------
checks = {}

def record(name, ok, detail):
    checks[name] = {"result": "PASS" if ok else "FAIL", "detail": detail}

# lists strictly derived from per-track status (set equality, order noted)
list_checks = {}
for key, exp in expected.items():
    actual = d.get(key, [])
    list_checks[key] = {
        "actual": actual,
        "expected_from_status": exp,
        "set_equal": set(actual) == set(exp),
        "order_equal": actual == exp,
        "counts_match": len(actual) == len(exp),
    }
record(
    "lists_strictly_derived_from_per_track_status",
    all(v["set_equal"] and v["counts_match"] for v in list_checks.values()),
    list_checks,
)

unresolved = set(d.get("unresolved_fragment_track_ids", []))
rejected = set(d.get("rejected_candidate_track_ids", []))
record(
    "no_unresolved_track_in_rejected_list",
    not (unresolved & rejected),
    {"unresolved": sorted(unresolved), "rejected": sorted(rejected),
     "intersection": sorted(unresolved & rejected)},
)

non_review = set(d.get("non_review_candidate_track_ids", []))
all_non_review = {t["track_id"] for t in tracks if t["status"] != "CANDIDATE_REVIEW"}
record(
    "non_review_list_covers_all_non_review_tracks",
    non_review == all_non_review,
    {"non_review_list_count": len(non_review), "actual_non_review_tracks": sorted(all_non_review),
     "missing": sorted(all_non_review - non_review), "extra": sorted(non_review - all_non_review)},
)

tc = d.get("track_status_counts", {})
astc = d.get("artifact_summary", {}).get("track_status_counts", {})
recount = Counter(t["status"] for t in tracks)
record(
    "all_counts_sum_to_12",
    (sum(tc.values()) == 12 and sum(astc.values()) == 12 and len(tracks) == 12
     and len(inv_rows) == 12 and sum(recount.values()) == 12
     and len(set(t["track_id"] for t in tracks)) == 12),
    {
        "track_status_counts": tc, "track_status_counts_sum": sum(tc.values()),
        "artifact_summary_track_status_counts": astc,
        "artifact_summary_sum": sum(astc.values()),
        "json_tracks_len": len(tracks), "inventory_rows": len(inv_rows),
        "recount_from_tracks": dict(recount),
        "top_level_status_count_matches_recount": dict(tc) == dict(recount),
        "artifact_summary_count_matches_recount": dict(astc) == dict(recount),
    },
)

# cross-artifact status consistency
status_cross = []
for row in matrix:
    ok = (row["json_tracks_status"] == row["inventory_status"]
          and row["all_series_status_values"] in ([row["json_tracks_status"]], []))
    status_cross.append({"track_id": row["track_id"], "consistent": ok,
                         "json": row["json_tracks_status"],
                         "inventory": row["inventory_status"],
                         "series": row["all_series_status_values"]})
record(
    "status_consistent_across_json_inventory_and_series_csv",
    all(x["consistent"] for x in status_cross),
    status_cross,
)

# eligible_for_review strictly tracks CANDIDATE_REVIEW
elig = [{"track_id": t["track_id"],
         "eligible": t["eligible_for_review"],
         "expected": t["status"] == "CANDIDATE_REVIEW",
         "consistent": t["eligible_for_review"] == (t["status"] == "CANDIDATE_REVIEW")}
        for t in tracks]
record("eligible_for_review_strictly_from_status", all(x["consistent"] for x in elig), elig)

# every track appears in some list, and lists are mutually consistent partitions
all_listed = set()
for k in list_keys_of_interest:
    all_listed |= set(d.get(k, []))
record(
    "every_track_id_present_in_at_least_one_status_list",
    all_listed == {t["track_id"] for t in tracks},
    {"listed": sorted(all_listed), "tracks": sorted(t["track_id"] for t in tracks)},
)

result = {
    "source_artifacts": {
        "trajectory_diagnostics.json": str(OUT / "trajectory_diagnostics.json"),
        "trajectory_inventory.csv": str(OUT / "trajectory_inventory.csv"),
        "all_series_digitized.csv": str(OUT / "all_series_digitized.csv"),
    },
    "inspection": {
        "diagnostics_top_level_keys": list(d.keys()),
        "status_like_scalar_keys": status_like_keys,
        "track_id_list_keys": list_keys_of_interest,
        "status_maps": status_maps,
        "flow_diagnostics_status": d.get("flow_diagnostics", {}).get("status"),
        "track_level_status_like_keys": sorted(
            k for k in (tracks[0] if tracks else {})
            if any(s in k.lower() for s in ("status", "review", "reason", "policy", "verified"))
        ),
        "inventory_status_columns": inv_status_cols,
        "all_series_status_columns": series_status_cols,
        "all_series_status_column_present": bool(series_status_cols),
        "track_keys": list(tracks[0].keys()) if tracks else [],
        "artifact_summary": d.get("artifact_summary"),
    },
    "track_status_counts": tc,
    "artifact_summary_track_status_counts": astc,
    "matrix": matrix,
    "checks": checks,
    "overall": "PASS" if all(c["result"] == "PASS" for c in checks.values()) else "FAIL",
}

(EV / "status_reconciliation.json").write_text(
    json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
print("OVERALL:", result["overall"])
for name, c in checks.items():
    print(f"  {c['result']}: {name}")
print("\nWrote", EV / "status_reconciliation.json")
