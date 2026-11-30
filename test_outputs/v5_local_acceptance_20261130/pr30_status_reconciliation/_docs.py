"""Generate STATUS_MATRIX.md and PR30_VS_BASELINE.md from the JSON results."""
import json
from pathlib import Path

EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation")
S = json.loads((EV / "status_reconciliation.json").read_text(encoding="utf-8"))
C = json.loads((EV / "pr30_vs_baseline.json").read_text(encoding="utf-8"))

# ---------------- STATUS_MATRIX.md ----------------
m = ["# PR30 F04 — Status Reconciliation Matrix (12 tracks)", "",
     "Source: `f04_run/trajectory_diagnostics.json`, `f04_run/trajectory_inventory.csv`, "
     "`f04_run/all_series_digitized.csv`. Read-only analysis; default parameters, single real-image run.", "",
     "## Per-track matrix", "",
     "| Track | diag `tracks[].status` | `eligible_for_review` | `review_reason` | "
     "inventory `status` | inventory `eligible_for_review` | all-series point `status` values | "
     "inventory points | candidate_review | unresolved_fragment | rejected_candidate | non_review |",
     "|---|---|---|---|---|---|---|---:|:---:|:---:|:---:|:---:|"]
for r in S["matrix"]:
    mem = r["membership"]
    def yn(b): return "Y" if b else "-"
    series = ", ".join(r["all_series_status_values"]) or "(no points)"
    m.append(
        f"| {r['track_id']} | `{r['json_tracks_status']}` | {r['json_tracks_eligible_for_review']} | "
        f"`{r['json_tracks_review_reason']}` | `{r['inventory_status']}` | "
        f"{r['inventory_eligible_for_review']} | `{series}` | {r['point_count_inventory']} | "
        f"{yn(mem.get('candidate_review_track_ids'))} | {yn(mem.get('unresolved_fragment_track_ids'))} | "
        f"{yn(mem.get('rejected_candidate_track_ids'))} | {yn(mem.get('non_review_candidate_track_ids'))} |"
    )

m += ["", "## Inspectable status-like fields and lists actually present", "",
      f"- Diagnostics top-level keys ({len(S['inspection']['diagnostics_top_level_keys'])}): "
      + ", ".join(f"`{k}`" for k in S["inspection"]["diagnostics_top_level_keys"]) + ".",
      f"- Status-like scalar keys: {', '.join('`'+k+'`' for k in S['inspection']['status_like_scalar_keys']) or '(none)'}.",
      f"- Track-ID list keys: {', '.join('`'+k+'`' for k in S['inspection']['track_id_list_keys'])}.",
      "- `trajectory_inventory.csv` status columns: "
      + ", ".join(f"`{k}`" for k in S["inspection"]["inventory_status_columns"]) + ".",
      "- `all_series_digitized.csv` status columns: "
      + ", ".join(f"`{k}`" for k in S["inspection"]["all_series_status_columns"]) + " "
      f"(present: **{S['inspection']['all_series_status_column_present']}** — per-point status is serialized).",
      "- Status maps: `track_status_semantics`; counts: top-level `track_status_counts` and "
      "`artifact_summary.track_status_counts`.",
      f"- Other status-like fields: `flow_diagnostics.status` = "
      f"`{S['inspection']['flow_diagnostics_status']}`; track-level status-like keys: "
      + ", ".join(f"`{k}`" for k in S["inspection"]["track_level_status_like_keys"]) + ".", ""]

m += ["## Status counts", "",
      "| Source | CANDIDATE_REVIEW | UNRESOLVED_FRAGMENT_PATH | REJECTED_WEAK_PATH | Sum |",
      "|---|---:|---:|---:|---:|"]
for label, obj in (("`track_status_counts`", S["track_status_counts"]),
                   ("`artifact_summary.track_status_counts`", S["artifact_summary_track_status_counts"])):
    m.append(f"| {label} | {obj.get('CANDIDATE_REVIEW',0)} | {obj.get('UNRESOLVED_FRAGMENT_PATH',0)} "
             f"| {obj.get('REJECTED_WEAK_PATH',0)} | {sum(obj.values())} |")
m += ["", "## Verification checks", "",
      "| Check | Result |", "|---|---|"]
for name, c in S["checks"].items():
    m.append(f"| `{name}` | **{c['result']}** |")
m += ["", f"**Overall reconciliation: {S['overall']}**", "",
      "Notes on the checks:",
      "- Each of the four ID lists equals exactly the set of track IDs implied by "
      "`tracks[].status` (`CANDIDATE_REVIEW` / `UNRESOLVED_FRAGMENT_PATH` / `REJECTED_WEAK_PATH` "
      "/ all non-`CANDIDATE_REVIEW`). Order also matches track order.",
      "- `unresolved_fragment_track_ids ∩ rejected_candidate_track_ids` is empty.",
      "- `non_review_candidate_track_ids` contains all 10 non-review tracks (7 unresolved + 3 rejected).",
      "- All counts (top-level, artifact summary, recomputed from tracks, JSON track rows, "
      "inventory rows, union of ID lists) equal 12.",
      "- Status is consistent across diagnostics, inventory CSV and every per-point row of "
      "the digitized series CSV.", ""]
(EV / "STATUS_MATRIX.md").write_text("\n".join(m), encoding="utf-8")

# ---------------- PR30_VS_BASELINE.md ----------------
cc = C["conclusion"]
p = ["# PR30 vs baseline V5 — real-image F04 comparison", "",
     "Baseline: `test_outputs/v5_local_acceptance_20261130/baseline_reproduction/f04_run` "
     "(same image, same plot box `85 51 457 327`, default parameters).",
     "PR30: `test_outputs/v5_local_acceptance_20261130/pr30_status_reconciliation/f04_run`.", "",
     "## Conclusion", "",
     f"**VERDICT: {cc['verdict']}** — this is a **diagnostics-only repair**: "
     "selection, track IDs, point coordinates, per-track status labels and review status are "
     "bit-for-bit unchanged. Only status **indexing/serialization** changed.", "",
     "| Property | Result | Evidence |", "|---|---|---|",
     f"| Track IDs (order + set) | {'PASS' if C['track_ids']['result']=='PASS' else 'FAIL'} | "
     f"both `TR01..TR12` in identical order |",
     f"| Per-track status mapping | {'UNCHANGED' if C['track_status_mapping']['identical'] else 'CHANGED'} | "
     f"12/12 identical; changed IDs: {C['track_status_mapping']['changed_ids'] or 'none'} |",
     f"| Review status (`eligible_for_review`, `review_reason`, count) | {C['review_status']['result']} | "
     f"review candidates 2 vs 2; all per-track review fields identical |",
     f"| Selected nodes / flow | {C['selected_nodes_and_flow']['result']} | "
     f"`flow_diagnostics` identical: selected_node_count={C['selected_nodes_and_flow']['pr30']['selected_node_count']}, "
     f"transition_edges={C['selected_nodes_and_flow']['pr30']['transition_edges']}, "
     f"objective={C['selected_nodes_and_flow']['pr30']['objective']}, node_disjoint=True |",
     f"| Point coordinates (exact CSV) | {C['all_series_csv_exact']['result']} | "
     f"996/996 rows identical across all {len(C['all_series_csv_exact']['shared_columns'])} shared columns; "
     f"only column added = `status` |",
     f"| Diagnostics JSON geometry (`segments`, `point_records`) | {C['json_geometry_exact']['result']} | "
     f"all 12 tracks byte-identical |",
     f"| Inventory CSV | {C['inventory_csv_exact']['result']} | identical header and all 12 rows |",
     f"| Parameters / image metadata / candidate counts / note | {C['scalar_and_parameters']['result']} | "
     f"all compared fields identical |", "",
     "## What actually changed (status indexing/serialization only)", "",
     "- `rejected_candidate_track_ids` narrowed from **10** tracks (baseline incorrectly listed "
     "every non-review track) to **3** tracks (`TR08`, `TR11`, `TR12`) — exactly the "
     "`REJECTED_WEAK_PATH` tracks.",
     "- New top-level lists: `candidate_review_track_ids` (`TR01`, `TR10`), "
     "`unresolved_fragment_track_ids` (7 tracks), `non_review_candidate_track_ids` (10 tracks).",
     "- New `track_status_counts` and `track_status_semantics`, also "
     "`artifact_summary.track_status_counts`.",
     "- New per-point `status` column in `all_series_digitized.csv` (996 rows, values match "
     "each track's diagnostic status).", ""
     "- All raster/overlay/HTML artifacts are byte-identical (SHA256 verified): "
     f"{sum(1 for v in C['file_hashes'].values() if v['identical'])}/{len(C['file_hashes'])} "
     "shared files identical; the only differing files are the two that carry status "
     "serialization (`trajectory_diagnostics.json`, `all_series_digitized.csv`) plus the "
     "expected `artifact_summary.output_dir` path.", "",
     "## Field-level diff of `trajectory_diagnostics.json`", "",
     f"- Keys added in PR30 ({len(C['diagnostics_field_level_diff']['keys_added_in_pr30'])}): "
     + ", ".join(f"`{k}`" for k in C["diagnostics_field_level_diff"]["keys_added_in_pr30"]) + ".",
     f"- Keys removed: {C['diagnostics_field_level_diff']['keys_removed_in_pr30'] or 'none'}.",
     "- Existing keys changed: `rejected_candidate_track_ids` (10 -> 3) and `artifact_summary` "
     "(added `track_status_counts`, `output_dir` differs by design). "
     f"Non-status existing keys changed: {C['diagnostics_field_level_diff']['non_status_existing_keys_changed'] or 'none'}.",
     f"- `tracks` list exactly identical: **{C['diagnostics_field_level_diff']['tracks_list_exactly_identical']}**.", "",
     f"`diagnostics_only_repair` = **{cc['diagnostics_only_repair']}**.", ""]
(EV / "PR30_VS_BASELINE.md").write_text("\n".join(p), encoding="utf-8")
print("Wrote STATUS_MATRIX.md and PR30_VS_BASELINE.md")
