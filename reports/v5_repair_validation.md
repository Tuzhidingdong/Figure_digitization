# Issue 34 — integrated V5 repair validation

## Frozen inputs

- Implementation branch: `fix/v5-dash-association-status-integration-20261130`
- Frozen base: `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7`
- PR #30 status semantics: `cb6dfcce8a578f134c576156fe5083890a220ec9`
- PR #31 dashed continuation: `c20dbf37a4249067b3f2b3313546507494f1bcb7`
- PR #32 standalone helper: `e8f284a391f858119cc4914fc525bd0bf3fe5a21`
- Issue #33 acceptance evidence remains read-only.

## Design changes

1. Long-gap matching compares the terminal/initial dash run with the median interior run length of the same fragment. A boundary run below 0.65 is refused as `INCOMPLETE_BOUNDARY_DASH_RUN`; this is not keyed to a particular gap size, image, coordinate, or fragment ID.
2. A fragment with incomplete boundary evidence remains separate and unresolved. Association ambiguity is metadata; the canonical top-level status set remains `CANDIDATE_REVIEW`, `UNRESOLVED_FRAGMENT_PATH`, and `REJECTED_WEAK_PATH`.
3. Status lists/counts, inventory CSV, point CSV status, and artifact summary derive from `tracks[].status`.
4. PR #32 remains independent of the detector. Its helper rejects internal empty columns and counts only observed source points as stroke length.
5. PR #30 status serialization and PR #31 dash/ambiguity regressions are combined; known E402/E731 lint issues are corrected.

## Validation

The Windows Python 3.11–3.13 matrix runs compileall, focused Ruff checks, both focused pytest suites, and the full test suite. A dedicated Windows job re-fetches the exact F04-P01 source image from the read-only Issue #33 evidence branch, verifies its SHA256, reruns plot box `85 51 457 327` with default detector parameters, reconciles track IDs/coordinates/flow and status outputs against the frozen baseline, then uploads overlays/CSV/JSON/HTML as artifact `v5-f04-real-image-validation`.

**Current status: PENDING_GITHUB_ACTIONS.** No pass is claimed until the workflow completes. See `v5_repair_validation.json`.
