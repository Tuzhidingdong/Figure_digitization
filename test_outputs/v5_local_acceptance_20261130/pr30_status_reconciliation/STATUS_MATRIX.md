# PR30 F04 — Status Reconciliation Matrix (12 tracks)

Source: `f04_run/trajectory_diagnostics.json`, `f04_run/trajectory_inventory.csv`, `f04_run/all_series_digitized.csv`. Read-only analysis; default parameters, single real-image run.

## Per-track matrix

| Track | diag `tracks[].status` | `eligible_for_review` | `review_reason` | inventory `status` | inventory `eligible_for_review` | all-series point `status` values | inventory points | candidate_review | unresolved_fragment | rejected_candidate | non_review |
|---|---|---|---|---|---|---|---:|:---:|:---:|:---:|:---:|
| TR01 | `CANDIDATE_REVIEW` | True | `COHERENT_SOLID_PATH` | `CANDIDATE_REVIEW` | True | `CANDIDATE_REVIEW` | 297 | Y | - | - | - |
| TR02 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 141 | - | Y | - | Y |
| TR03 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 140 | - | Y | - | Y |
| TR04 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 83 | - | Y | - | Y |
| TR05 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 76 | - | Y | - | Y |
| TR06 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 57 | - | Y | - | Y |
| TR07 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 56 | - | Y | - | Y |
| TR08 | `REJECTED_WEAK_PATH` | False | `INSUFFICIENT_COVERAGE_OR_SUPPORT` | `REJECTED_WEAK_PATH` | False | `REJECTED_WEAK_PATH` | 52 | - | - | Y | Y |
| TR09 | `UNRESOLVED_FRAGMENT_PATH` | False | `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR` | `UNRESOLVED_FRAGMENT_PATH` | False | `UNRESOLVED_FRAGMENT_PATH` | 38 | - | Y | - | Y |
| TR10 | `CANDIDATE_REVIEW` | True | `PERIODIC_DASH_PATTERN` | `CANDIDATE_REVIEW` | True | `CANDIDATE_REVIEW` | 31 | Y | - | - | - |
| TR11 | `REJECTED_WEAK_PATH` | False | `INSUFFICIENT_COVERAGE_OR_SUPPORT` | `REJECTED_WEAK_PATH` | False | `REJECTED_WEAK_PATH` | 13 | - | - | Y | Y |
| TR12 | `REJECTED_WEAK_PATH` | False | `INSUFFICIENT_COVERAGE_OR_SUPPORT` | `REJECTED_WEAK_PATH` | False | `REJECTED_WEAK_PATH` | 12 | - | - | Y | Y |

## Inspectable status-like fields and lists actually present

- Diagnostics top-level keys (21): `status`, `method`, `experimental`, `plot_box`, `image_size`, `estimated_background_rgb`, `candidate_pixel_count`, `candidate_run_count`, `review_candidate_count`, `non_review_candidate_track_ids`, `candidate_review_track_ids`, `rejected_candidate_track_ids`, `unresolved_fragment_track_ids`, `track_status_counts`, `track_status_semantics`, `tracks`, `flow_diagnostics`, `parameters`, `source_pixel_integrity`, `note`, `artifact_summary`.
- Status-like scalar keys: `review_candidate_count`, `status`.
- Track-ID list keys: `candidate_review_track_ids`, `non_review_candidate_track_ids`, `rejected_candidate_track_ids`, `unresolved_fragment_track_ids`.
- `trajectory_inventory.csv` status columns: `status`.
- `all_series_digitized.csv` status columns: `status` (present: **True** — per-point status is serialized).
- Status maps: `track_status_semantics`; counts: top-level `track_status_counts` and `artifact_summary.track_status_counts`.
- Other status-like fields: `flow_diagnostics.status` = `PASS`; track-level status-like keys: `eligible_for_review`, `review_reason`, `source_pixel_policy`, `status`.

## Status counts

| Source | CANDIDATE_REVIEW | UNRESOLVED_FRAGMENT_PATH | REJECTED_WEAK_PATH | Sum |
|---|---:|---:|---:|---:|
| `track_status_counts` | 2 | 7 | 3 | 12 |
| `artifact_summary.track_status_counts` | 2 | 7 | 3 | 12 |

## Verification checks

| Check | Result |
|---|---|
| `lists_strictly_derived_from_per_track_status` | **PASS** |
| `no_unresolved_track_in_rejected_list` | **PASS** |
| `non_review_list_covers_all_non_review_tracks` | **PASS** |
| `all_counts_sum_to_12` | **PASS** |
| `status_consistent_across_json_inventory_and_series_csv` | **PASS** |
| `eligible_for_review_strictly_from_status` | **PASS** |
| `every_track_id_present_in_at_least_one_status_list` | **PASS** |

**Overall reconciliation: PASS**

Notes on the checks:
- Each of the four ID lists equals exactly the set of track IDs implied by `tracks[].status` (`CANDIDATE_REVIEW` / `UNRESOLVED_FRAGMENT_PATH` / `REJECTED_WEAK_PATH` / all non-`CANDIDATE_REVIEW`). Order also matches track order.
- `unresolved_fragment_track_ids ∩ rejected_candidate_track_ids` is empty.
- `non_review_candidate_track_ids` contains all 10 non-review tracks (7 unresolved + 3 rejected).
- All counts (top-level, artifact summary, recomputed from tracks, JSON track rows, inventory rows, union of ID lists) equal 12.
- Status is consistent across diagnostics, inventory CSV and every per-point row of the digitized series CSV.
