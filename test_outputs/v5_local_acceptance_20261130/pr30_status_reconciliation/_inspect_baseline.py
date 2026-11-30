import csv, json
from pathlib import Path
base = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\baseline_reproduction\f04_run")
pr = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation\f04_run")
for label, p in (("BASELINE", base), ("PR30", pr)):
    print(f"\n=== {label} diagnostics top-level keys ===")
    d = json.loads((p/"trajectory_diagnostics.json").read_text(encoding="utf-8-sig"))
    print(list(d.keys()))
    print("  track_status_counts:", d.get("track_status_counts"))
    print("  artifact_summary:", d.get("artifact_summary"))
    print("  candidate_review_track_ids:", d.get("candidate_review_track_ids"))
    print("  rejected_candidate_track_ids:", d.get("rejected_candidate_track_ids"))
    print("  unresolved_fragment_track_ids:", d.get("unresolved_fragment_track_ids"))
    print("  non_review_candidate_track_ids:", d.get("non_review_candidate_track_ids"))
    print("  flow_diagnostics:", d.get("flow_diagnostics"))
    print("  review_candidate_count:", d.get("review_candidate_count"))
    for fn in ("trajectory_inventory.csv", "all_series_digitized.csv"):
        with (p/fn).open(newline="", encoding="utf-8-sig") as f:
            r = csv.reader(f); h = next(r); rows = list(r)
        print(f"  {fn}: header={h}")
        print(f"    rows={len(rows)} first={rows[0] if rows else None}")
