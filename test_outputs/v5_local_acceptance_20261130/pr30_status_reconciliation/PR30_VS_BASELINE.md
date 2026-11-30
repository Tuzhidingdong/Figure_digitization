# PR30 vs baseline V5 — real-image F04 comparison

Baseline: `test_outputs/v5_local_acceptance_20261130/baseline_reproduction/f04_run` (same image, same plot box `85 51 457 327`, default parameters).
PR30: `test_outputs/v5_local_acceptance_20261130/pr30_status_reconciliation/f04_run`.

## Conclusion

**VERDICT: PASS** — this is a **diagnostics-only repair**: selection, track IDs, point coordinates, per-track status labels and review status are bit-for-bit unchanged. Only status **indexing/serialization** changed.

| Property | Result | Evidence |
|---|---|---|
| Track IDs (order + set) | PASS | both `TR01..TR12` in identical order |
| Per-track status mapping | UNCHANGED | 12/12 identical; changed IDs: none |
| Review status (`eligible_for_review`, `review_reason`, count) | PASS | review candidates 2 vs 2; all per-track review fields identical |
| Selected nodes / flow | PASS | `flow_diagnostics` identical: selected_node_count=996, transition_edges=25804, objective=1125.92466, node_disjoint=True |
| Point coordinates (exact CSV) | PASS | 996/996 rows identical across all 12 shared columns; only column added = `status` |
| Diagnostics JSON geometry (`segments`, `point_records`) | PASS | all 12 tracks byte-identical |
| Inventory CSV | PASS | identical header and all 12 rows |
| Parameters / image metadata / candidate counts / note | PASS | all compared fields identical |

## What actually changed (status indexing/serialization only)

- `rejected_candidate_track_ids` narrowed from **10** tracks (baseline incorrectly listed every non-review track) to **3** tracks (`TR08`, `TR11`, `TR12`) — exactly the `REJECTED_WEAK_PATH` tracks.
- New top-level lists: `candidate_review_track_ids` (`TR01`, `TR10`), `unresolved_fragment_track_ids` (7 tracks), `non_review_candidate_track_ids` (10 tracks).
- New `track_status_counts` and `track_status_semantics`, also `artifact_summary.track_status_counts`.
- New per-point `status` column in `all_series_digitized.csv` (996 rows, values match each track's diagnostic status).
- All raster/overlay/HTML artifacts are byte-identical (SHA256 verified): 18/20 shared files identical; the only differing files are the two that carry status serialization (`trajectory_diagnostics.json`, `all_series_digitized.csv`) plus the expected `artifact_summary.output_dir` path.

## Field-level diff of `trajectory_diagnostics.json`

- Keys added in PR30 (5): `candidate_review_track_ids`, `non_review_candidate_track_ids`, `track_status_counts`, `track_status_semantics`, `unresolved_fragment_track_ids`.
- Keys removed: none.
- Existing keys changed: `rejected_candidate_track_ids` (10 -> 3) and `artifact_summary` (added `track_status_counts`, `output_dir` differs by design). Non-status existing keys changed: none.
- `tracks` list exactly identical: **True**.

`diagnostics_only_repair` = **True**.
