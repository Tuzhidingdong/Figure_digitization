import json
from pathlib import Path
out = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation\f04_run")
d = json.loads((out / "trajectory_diagnostics.json").read_text(encoding="utf-8-sig"))
print("=== artifact_summary ===")
print(json.dumps(d.get("artifact_summary"), indent=2, ensure_ascii=False))
print("\n=== flow_diagnostics keys ===")
print(list(d.get("flow_diagnostics", {}).keys()))
print("\n=== all tracks: id/status/eligible/review_reason ===")
for t in d["tracks"]:
    print(f"  {t['track_id']}: status={t['status']} eligible={t['eligible_for_review']} reason={t['review_reason']} points={t['point_count']}")
print("\n=== note ===")
print(d.get("note"))
