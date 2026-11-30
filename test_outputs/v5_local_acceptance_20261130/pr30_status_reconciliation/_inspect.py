import csv
import json
from pathlib import Path

out = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation\f04_run")

print("=== trajectory_diagnostics.json TOP-LEVEL KEYS ===")
d = json.loads((out / "trajectory_diagnostics.json").read_text(encoding="utf-8-sig"))
for k, v in d.items():
    kind = type(v).__name__
    n = len(v) if isinstance(v, (list, dict)) else ""
    print(f"  {k}: {kind} ({n})")

print("\n=== track[0] KEYS ===")
tracks = d.get("tracks", [])
if tracks:
    for k, v in tracks[0].items():
        kind = type(v).__name__
        n = len(v) if isinstance(v, (list, dict)) else ""
        print(f"    {k}: {kind} ({n})")

print("\n=== LIST-VALUED TOP-LEVEL KEYS (full contents) ===")
for k, v in d.items():
    if isinstance(v, list) and not any(isinstance(x, (dict, list)) for x in v):
        print(f"  {k} ({len(v)}): {v}")

print("\n=== DICT-VALUED TOP-LEVEL KEYS containing 'status' or 'count' ===")
for k, v in d.items():
    if isinstance(v, dict) and ("status" in k.lower() or "count" in k.lower()):
        print(f"  {k}: {v}")

for fn in ("trajectory_inventory.csv", "all_series_digitized.csv"):
    print(f"\n=== {fn} ===")
    with (out / fn).open(newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        header = next(r)
        print("  HEADER:", header)
        rows = list(r)
        print("  ROW COUNT:", len(rows))
        print("  FIRST ROW:", rows[0] if rows else None)
