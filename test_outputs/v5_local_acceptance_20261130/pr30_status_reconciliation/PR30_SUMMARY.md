# Issue #33 Windows acceptance — PR30 test executor summary

Worktree: `E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr30` (SHA `cb6dfcce8a578f134c576156fe5083890a220ec9`)
Evidence dir: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation`
Python: `D:\Software\Anacoda\python.exe` (3.13.9), Ruff 0.12.0.
`PYTHONPATH` set to `...\pr30\src` for every Python launch; import verified to resolve inside pr30/src (see `environment_and_import.txt`).

## Command results (full stdout+stderr and exit codes in the linked logs)

| # | Check | Command (exact argv) | Exit | Duration | Result |
|---:|---|---|---:|---:|---|
| 1 | Byte-compile | `python -m compileall -q src tests` | 0 | 486 ms | **PASS** |
| 2 | Targeted lint | `python -m ruff check src/scientific_figure_data/trajectory.py tests/test_trajectory_reconstruction.py` | 1 | 270 ms | **FAIL** |
| 3 | Broad lint | `python -m ruff check --select E4,E7,E9,F821 src tests` | 1 | 317 ms | **FAIL** |
| 4 | Targeted tests | `python -m pytest -q tests/test_trajectory_reconstruction.py -p no:cacheprovider` | 1 | 7,915 ms | **FAIL** |
| 5 | Full suite | `python -m pytest -q -p no:cacheprovider` | 1 | 215,334 ms | **FAIL** |
| 6 | Real-image run | `python _runner.py trace-image <F04 image> --plot-box 85 51 457 327 --out <evidence>\f04_run` | 0 | 2,006 ms | **PASS** |
| 7 | Status reconciliation | read-only analysis of PR30 output (7 invariants) | n/a | n/a | **PASS** (7/7) |
| 8 | PR30 vs baseline | read-only diff of PR30 vs baseline V5 output | n/a | n/a | **PASS** |

Logs: `cmd_01_compileall.log`, `cmd_02_ruff_targeted.log`, `cmd_03_ruff_broad.log`,
`cmd_04_pytest_targeted.log`, `cmd_05_pytest_full.log`, `f04_run_meta.log`, `f04_run_stdout.log`.

## Test summaries

- **Targeted pytest:** 12 tests collected → **11 passed, 1 failed**. Failure:
  `tests/test_trajectory_reconstruction.py::test_four_mixed_paths_are_independently_traced`
  asserts `len(candidates) == 4` but receives **5** (`candidate_review_track_ids` =
  `TR01..TR05`). Reproduced identically in the full suite.
- **Full pytest:** 219 tests collected (verified by `--collect-only`) → **217 passed, 1 skipped, 1 failed**;
  the single failure is the same test. The `-q` final count line was not present in the
  captured stream, so pass/skip/fail counts were derived from the progress markers
  (72 + 72 + 70+1s+1F + 3 = 219) and cross-checked against `--collect-only` (219).
- **Ruff (both invocations):** one error, `tests/test_trajectory_reconstruction.py:14:1: E402`
  (module-level import placed after `pytest.importorskip("PIL.ImageDraw")`). `trajectory.py` itself
  is clean. Both lint checks therefore exit 1.

## Status reconciliation (deliverable 7) — PASS

Machine-readable: `status_reconciliation.json`; human-readable: `STATUS_MATRIX.md` (full 12-row matrix).
All 12 tracks reconciled across `trajectory_diagnostics.json` (`tracks[].status`), `trajectory_inventory.csv`
(`status`, `eligible_for_review`) and `all_series_digitized.csv` (per-point `status` column **is present**, 996 rows).

| Invariant | Result |
|---|---|
| All four ID lists strictly derived from per-track status | PASS |
| No UNRESOLVED track in `rejected_candidate_track_ids` | PASS |
| `non_review_candidate_track_ids` covers all 10 non-review tracks | PASS |
| All counts sum to 12 (top-level, artifact-summary, recomputed, JSON rows, inventory rows, list union) | PASS |
| Status consistent across JSON / inventory / per-point series CSV | PASS |
| `eligible_for_review` strictly derived from status | PASS |
| Every track appears in at least one status list | PASS |

Counts: `CANDIDATE_REVIEW`=2, `UNRESOLVED_FRAGMENT_PATH`=7, `REJECTED_WEAK_PATH`=3 (sum 12).
`rejected_candidate_track_ids` = `TR08`, `TR11`, `TR12` only.

## Baseline comparison (deliverable 8) — PASS

Machine-readable: `pr30_vs_baseline.json`; human-readable: `PR30_VS_BASELINE.md`.

- Track IDs: identical (`TR01..TR12`, same order).
- Per-track status labels: **unchanged, 12/12** (baseline already carried the three-way status).
- Review status (`eligible_for_review`, `review_reason`, review candidate count = 2): unchanged.
- Selected nodes / flow: identical (`selected_node_count`=996, `transition_edges`=25804,
  `objective`=1125.92466, `node_disjoint`=True).
- Coordinates: 996/996 `all_series_digitized.csv` rows identical across all 12 shared columns;
  diagnostics `segments`/`point_records` byte-identical for all 12 tracks; inventory CSV identical.
- Only changes are status indexing/serialization: `rejected_candidate_track_ids` narrowed 10 → 3,
  four new top-level status lists/counts added, and a per-point `status` column added to the series CSV.
- **Explicit conclusion: PASS — diagnostics-only repair; no change to selection, coordinates, IDs,
  per-track status values, or review status.**

## Overall acceptance verdict

**MIXED — do not treat as an unconditional PASS.** The status-reconciliation and baseline-comparison
deliverables pass, and compilation plus the real-image run succeed. However, checks 2–5 **FAIL**:
both Ruff invocations exit 1 on E402, and both pytest invocations exit 1 on
`test_four_mixed_paths_are_independently_traced`. No check was skipped, blocked, or left unrun.
