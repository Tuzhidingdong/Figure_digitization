# Issue #36 — independent Windows acceptance of PR #35 (test-only)

No implementation source, tests, docs, workflow, config, threshold or algorithm was edited,
formatted, patched, tuned, regenerated, cherry-picked, rebased or committed locally. Failing
checks are preserved verbatim. No PR merge, ready-for-review change, or Issue close.

## 0. Verdict matrix

| Check | Verdict |
|---|---|
| Exact SHA lock / worktree isolation / imports | PASS |
| Original workspace and stash unchanged | PASS |
| `python -c version/platform` | PASS |
| `compileall -q src tests` | PASS |
| `pytest -q tests/test_trajectory_reconstruction.py` | PASS (14/14) |
| `pytest -q tests/test_trajectory_association.py` | PASS (11/11) |
| `pytest -q` full | PASS (231 passed, 1 skipped, 232 total) |
| `ruff check trajectory.py + test_trajectory_reconstruction.py` | PASS |
| `ruff check trajectory_association.py + test_trajectory_association.py` | PASS |
| checked-in F04 validation script | PASS |
| A. four candidates / gap-23 / gap-22 refusal / boundary evidence / unresolved | PASS |
| B. nearby distinct + ambiguous fixtures, node/source uniqueness | PASS |
| C. canonical status contract on real F04 output | PASS |
| C. undeclared-status probe must fail closed | **FAIL** |
| D. helper internal-gap input contract + detector disconnection | PASS |
| F04-P01 exact-image regression (IDs, 996 coordinates, flow, statuses) | PASS |

## 1. Locked code and isolation

- Repository: `Tuzhidingdong/Figure_digitization`; PR #35; branch
  `fix/v5-dash-association-status-integration-20261130`.
- Pinned HEAD tested: `d4bb910b2956dabc5a206ead89c9cc225a5ff0f9`.
  `git ls-remote` confirmed both `refs/pull/35/head` and the branch head equal this SHA before
  testing; the evidence branch was created from the same SHA.
- Other locked revisions noted in the issue: first passing Windows CI
  `57d52903661244b0fb1716114fbc1441efea4bc3`; frozen baseline
  `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7`; prior findings Issue #33.
- Detached worktree: `E:\Zinc_batters_datas\_worktrees\pr35_local_acceptance_20261130`,
  HEAD at pinned SHA, tracked modifications 0 at start and end.
- Imports verified (with `PYTHONPATH` set to this worktree's `src` in every shell):
  - `E:\Zinc_batters_datas\_worktrees\pr35_local_acceptance_20261130\src\scientific_figure_data\__init__.py`
  - `...\src\scientific_figure_data\trajectory.py`
  - `...\src\scientific_figure_data\trajectory_association.py`
- Original workspace before/after: branch `feature/task-plan-v2.1`, HEAD
  `7e8f98928461d27d6db681ff98acbfea8a395f51`, tracked modifications 0, identical six untracked
  entries, `stash@{0}: On main: pre-PR22 local STATUS.md update 2026-11-23` intact.
  No checkout/reset/clean/stash/cherry-pick/rebase or test command was run there.

Environment: Python `3.13.9 | packaged by Anaconda, Inc.`, platform `Windows-11-10.0.26200-SP0`,
Ruff 0.12.0 (invoked as `python -m ruff check` because standalone `ruff` is not on PATH —
substitution recorded), pytest 8.4.2.

## 2. Commands (full stdout/stderr in `logs/`, with UTC start/end, exit code, duration)

| # | Command | Exit | Duration | Result |
|---|---|---:|---:|---|
| 1 | `python -c "import sys, platform; print(sys.version); print(platform.platform())"` | 0 | 0.137 s | PASS |
| 2 | `python -m compileall -q src tests` | 0 | 0.464 s | PASS |
| 3 | `python -m pytest -q tests/test_trajectory_reconstruction.py -p no:cacheprovider` | 0 | 5.912 s | PASS — 14 dots, 0 failures |
| 4 | `python -m pytest -q tests/test_trajectory_association.py -p no:cacheprovider` | 0 | 2.888 s | PASS — 11 dots, 0 failures |
| 5 | `python -m pytest -q -p no:cacheprovider` | 0 | 207.149 s | PASS — 231 passed, 1 skipped, 232 total |
| 6 | `python -m ruff check src/scientific_figure_data/trajectory.py tests/test_trajectory_reconstruction.py` | 0 | 0.130 s | `All checks passed!` |
| 7 | `python -m ruff check src/scientific_figure_data/trajectory_association.py tests/test_trajectory_association.py` | 0 | 0.115 s | `All checks passed!` |
| 8 | `python scripts/validate_v5_f04_real_image.py --out <worktree>/test_outputs/issue36_pr35_acceptance/f04_real_image` | 0 | 2.668 s | PASS |

Exact argv, cwd, UTC timestamps and log paths are in `commands_meta.json`. Summary lines are
suppressed by `addopts=-q` plus CLI `-q` (`-qq`), so counts were derived from the complete
progress lines and recorded.

## 3. A. False join / intended long-gap join — PASS

Independently reproduced the checked-in four-path fixture with the checked-in helpers (no
expectation changed); evidence in `targeted_checks_results.json` → `A_four_path`:

| Check | Actual |
|---|---|
| review candidates | **4**, styles 2 × SOLID_CANDIDATE + 2 × DASHED_CANDIDATE; all source pixels mask members |
| confirmed continuations | **1**, `continuation_gaps_columns == [23]` |
| false gap-22 pair | 1 refused entry, fragments 4 → 5, `refusal_reason = INCOMPLETE_BOUNDARY_DASH_RUN`, geometry error 0.11 px, slope delta 0.00102 |
| boundary evidence | source boundary run **8** px vs reference/interior median **18** px, ratio **0.44444** < 0.65 threshold; target boundary run 18 (ratio 1.0) |
| incomplete path | exactly 1, status `UNRESOLVED_FRAGMENT_PATH`, `eligible_for_review = false` |
| disjointness / pixels | `flow_diagnostics.node_disjoint=true`, `source_nodes_node_disjoint=true`, integrity PASS, 0 generated, 0 interpolated |

## 4. B. Adjacent and ambiguous dashed paths — PASS

- Nearby distinct fixture: **2** review candidates, both `GEOMETRIC_CONTINUATION_CONFIRMED`,
  both `continuation_gaps_columns = [23]`; 546/546 unique coordinates; node-disjoint true.
- Ambiguous fixture fed directly to `_associate_dashed_path_fragments`: `merged_group_count=0`,
  `ambiguous_fragment_count=4`, all four statuses `AMBIGUOUS`, all `continuation_breaks=[]`.

## 5. C. Canonical status contract — PASS except fail-closed probe FAIL

On the real F04 current output (`f04_real_image/current_v5_output`):

- all track statuses are among the three declared values; the three ID lists are pairwise
  disjoint, their union equals all 12 track IDs;
- 7 unresolved tracks are all in `unresolved_fragment_track_ids` and none in rejected;
- `non_review_candidate_track_ids` equals unresolved ∪ rejected (10 tracks);
- `track_status_counts` = `artifact_summary.track_status_counts` = counts recomputed from
  `tracks[].status` = `{CANDIDATE_REVIEW:2, UNRESOLVED_FRAGMENT_PATH:7, REJECTED_WEAK_PATH:3}`,
  summing to 12;
- inventory CSV statuses and all 996 point-CSV row statuses match the JSON statuses exactly.

**Fail-closed probe — FAIL (honest result).** Calling `_track_status_summary()` with a synthetic
track `{"track_id":"TR99","status":"UNDECLARED_TEST_STATUS"}` raised **no exception**. It silently
added an undeclared bucket `UNDECLARED_TEST_STATUS: 1` to `track_status_counts`, put `TR99` in
`non_review_candidate_track_ids`, and omitted it from all three named status lists. The
currently pinned implementation therefore does **not** satisfy the requested hardening; no
code was changed locally. This is recorded as a FAIL, not a PASS or NOT_RUN.

## 6. D. Standalone helper input contract — PASS

- A fragment with an internal missing x column raises
  `ValueError: fragment sparse-source-stroke must be one contiguous source stroke; split internal x gaps into separately identified fragments`
  — clear and explicit; empty columns are rejected before being counted as observed points or
  stroke length.
- Existing conservative association cases, ambiguity refusal, provenance preservation and
  node-disjoint output are covered by the 11/11 association test run in Section 2.
- Detector disconnection: after importing only `scientific_figure_data.trajectory`, the
  `trajectory_association` module is **not** in `sys.modules`; neither `trajectory.py` nor
  `cli.py` mentions `trajectory_association` in source. PASS.

## 7. F04-P01 exact original-image regression — PASS

The checked-in script downloaded the original image and baseline CSV/JSON from
`report/v5-local-acceptance-20261130` (the Issue #33 evidence branch), not a screenshot, overlay
or recompressed copy. Source SHA256
`11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`, 460 × 365, plot box
`(85, 51, 457, 327)`, detector defaults, no tuning.

- track IDs: identical to frozen baseline (TR01–TR12);
- point coordinates: identical, 996 points;
- flow: `selected_node_count=996`, `transition_edges=25804`, `objective=1125.92466` — identical
  to baseline;
- `source_pixel_integrity`: PASS, `node_disjoint=true`, 0 generated, 0 interpolated;
- independent audit (`independent_f04_audit.json`): 996 unique coordinates / 0 duplicates,
  0 points outside the recomputed original mask, 0 RGB mismatches, 996/996
  `source_pixel_verified=True`;
- status distribution 2 review / 7 unresolved / 3 rejected, with JSON, inventory CSV and point
  CSV fully reconciled;
- `index.html` 4,578 B, 0 external URLs, 0 scripts, all 16 images local; all overlays 460 × 365;
  combined and all-series overlays byte-identical;
- all source, mask, combined/per-track overlays, CSV, JSON and HTML artifacts are under
  `f04_real_image/` (26 files, including `current_v5_output/`).

The expected result is **not** four accepted curves; review candidates remain hypotheses, not
accepted scientific measurements.

## 8. Scope statement

All checks are software/test execution evidence. One FAIL is preserved (undeclared-status
fail-closed probe). No implementation was modified, no parameter tuned, no PR merged or marked
ready, and this Issue is not closed.
