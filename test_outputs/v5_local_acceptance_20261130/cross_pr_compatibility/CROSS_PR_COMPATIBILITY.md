# Cross-PR compatibility review (report only — no code changed)

Scope: frozen baseline `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7`, PR #30
`cb6dfcce8a578f134c576156fe5083890a220ec9`, PR #31
`c20dbf37a4249067b3f2b3313546507494f1bcb7`, PR #32
`e8f284a391f858119cc4914fc525bd0bf3fe5a21`.

## G1. Status-contract incompatibility — **BLOCKED (integration blocker)**

Evidence: `status_contract_probe.json` (produced by calling PR #30's own
`_track_status_summary()` with a probe track carrying PR #31's emitted status).

- PR #31 `src/scientific_figure_data/trajectory.py` lines 914–916 set
  `status = "UNRESOLVED_FRAGMENT_ASSOCIATION"` when a dashed-fragment association is ambiguous.
- PR #30 `_TRACK_STATUS_SEMANTICS` (lines 10–20) declares only three statuses:
  `CANDIDATE_REVIEW`, `UNRESOLVED_FRAGMENT_PATH`, `REJECTED_WEAK_PATH`.
- PR #30 `unresolved_fragment_track_ids` (lines 47–50) matches **only** the exact string
  `UNRESOLVED_FRAGMENT_PATH`.
- Probe result for track TR03 with status `UNRESOLVED_FRAGMENT_ASSOCIATION`:

| Check | Result |
|---|---|
| appears in `track_status_counts` | **yes** (unknown key, count 1) |
| appears in `unresolved_fragment_track_ids` | **no** |
| appears in `non_review_candidate_track_ids` | **yes** |
| appears in `rejected_candidate_track_ids` | **no** |
| has declared `track_status_semantics` entry | **no** |

Consequence: after combining PR #30 + PR #31, ambiguous-association tracks fall into an
undeclared status count bucket and are **not** listed as unresolved, despite being neither
review nor rejected. This breaks the invariant "all non-review tracks are classified into a
declared status bucket" for the combined branch. Do **not** merge until the status contract is
extended. This is report-only; no implementation change was made.

## G2. Same-file overlap and required hunk integration — **BLOCKED (manual integration required)**

PR #30 and PR #31 both modify all three of the same files relative to the frozen baseline:
`src/scientific_figure_data/trajectory.py`, `tests/test_trajectory_reconstruction.py`,
`docs/experimental_raster_trajectory_tracker.md`.

Hunk headers (`git diff -U0` against baseline, baseline-line → new-line):

### `src/scientific_figure_data/trajectory.py`
- PR #30: `-9,0 +10,46`; `-491 +537,4`; `-496 +545,4`; `-502 +554,4`;
  `-508,0 +564`; `-513,0 +570`; `-519 +576,4`; `-533,0 +594`; `-536 +597`;
  `-604,2 +664,0`; `-617 +676`; `-664,0 +724`; `-681 +741`; `-709 +769`;
  `-754,0 +815`.
- PR #31: `-365 +365,339` (new association helper inserted); `-372,2 +710`;
  `-375 +712,3`; `-378,0 +718,6`; `-382 +727`; `-384,2 +729,2`; `-398 +743`;
  `-408,3 +753,3`; `-424 +769`; `-450 +795,2`; `-466 +811,0`; `-535,0 +881,4`;
  `-540 +889,10`; `-556,2 +914,5`; `-579,0 +941,2`; `-607,0 +971,5`;
  `-618,0 +987,2`; `-636,2 +1006,3`; `-638,0 +1010`; `-691,0 +1064`;
  `-741,0 +1115,6`.

Required integration points (baseline coordinates):
1. `-491…-519` (PR #30 status assignment) vs PR #31's new status branch at `-540…+889` and
   `-556…-579` → the two status-assignment chains must be merged, with PR #31's
   `UNRESOLVED_FRAGMENT_ASSOCIATION` precedence preserved **and** PR #30's status semantics.
2. `-533…-536` (PR #30 status summary insertion) vs PR #31 `-535,0 +881,4` → adjacent/overlapping
   insertion in `detect_monotonic_raster_trajectories` return payload.
3. `-664…-709` (PR #30 inventory/CSV fields) vs PR #31 `-691,0 +1064` and `-741,0 +1115,6`
   (association fields in inventory/CSV) → column lists and row writers must be unified; both
   add fields to `inventory_fields` / point fields and to `index.html` table generation.
4. PR #30's new module-level `_TRACK_STATUS_SEMANTICS` / helpers at `-9,0 +10,46` must be
   reconciled with PR #31's new helper inserted at `-365 +365,339` (no textual overlap, but
   both change the module's public surface).

### `tests/test_trajectory_reconstruction.py`
- PR #30: `-2,0 +3,3`; `-192,0 +196,104` (appends status-semantics tests).
- PR #31: `-70 +70,3`; `-81,0 +84,9`; `-192,0 +204,65` (appends long-gap/ambiguity regressions).
Both append at baseline line 192 → **direct conflict**; the two appended test blocks (104 and
65 lines) must be merged, and PR #31's fixture modification at line 70/81 retained.

### `docs/experimental_raster_trajectory_tracker.md`
- PR #30: `-37,0 +38,33`; PR #31: `-37,0 +38,10` and `-55 +65,2`.
Both insert at line 37 → **direct conflict**; documentation sections must be merged.

PR #32 touches only new files (`docs/trajectory_fragment_association.md`,
`src/scientific_figure_data/trajectory_association.py`,
`tests/test_trajectory_association.py`) and is byte-identical to baseline for the two protected
files, so it has no textual overlap with #30/#31.

## Verdict

| Item | Verdict |
|---|---|
| G1 status contract | **BLOCKED** |
| G2 same-file hunk integration | **BLOCKED** |
| PR #32 overlap with #30/#31 | PASS (no overlap) |
| Any fix applied locally | none — report only |
