# PR31 acceptance summary (Issue #33, Windows)

Generated: 2026-11-30T08:51:37.730040+00:00

- Worktree: `E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr31` @ `c20dbf37a4249067b3f2b3313546507494f1bcb7`
- Evidence: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr31_dash_gap_repair`
- Python `D:\Software\Anacoda\python.exe` 3.13.9; imports resolved from `E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr31\src` for every command.

| ID | verdict | check | evidence |
|---|---|---|---|
| C1 | **PASS** | compileall src tests | cmd_1.log |
| C2 | **FAIL** | ruff check trajectory.py + test_trajectory_reconstruction.py | cmd_2.log: E402 module level import not at top of file (frozen test file) |
| C3 | **FAIL** | ruff check --select E4,E7,E9,F821 src tests | cmd_3.log: same E402 in frozen test file |
| C4 | **FAIL** | pytest -q tests/test_trajectory_reconstruction.py | cmd_4.log: 1 failed / 12 passed; test_four_mixed_paths_are_independently_traced |
| C5 | **FAIL** | pytest -q (full suite) | cmd_5.log: 1 failed / 218 passed / 1 skipped; same test |
| S1 | **PASS** | four-path fixture yields exactly 4 review candidates | four_path_result.json: 4 candidates |
| S2a | **PASS** | exactly one association across the 23-column gap exists | four_path_result.json: one confirmed association with gap 23 — source fragment 6 -> target fragment 3, final track TR03, geometry error 0.0717 px, slope delta 0.00235; gap_lengths_columns contains 23 exactly once. |
| S2b | **FAIL** | test assertion len(joined)==1 (exactly one confirmed association in total) | four_path_result.json: a second confirmed association exists (source fragment 4 -> target fragment 5, final track TR04, gap 22, geometry error 0.11 px, slope delta 0.00102), so len(joined)==2, not 1. Sole failure in cmd_4.log and cmd_5.log. |
| S3 | **PASS** | two adjacent but distinct dashed paths are NOT merged | nearby_distinct_dashed_result.json: 2 independent confirmed tracks, each gap 23, 546/546 unique coordinates |
| S4 | **PASS** | ambiguous associations remain unresolved | ambiguous_association_result.json: 4 fragments all AMBIGUOUS, ids [[1, 3, 4], [2, 3, 4], [3, 1, 2], [4, 1, 2]] |
| S5 | **PASS** | flow_diagnostics.node_disjoint == true | four_path_result.json: True |
| S6 | **PASS** | source-coordinate node disjoint from all_series_digitized.csv | source_audit.json: 996 points, 0 duplicates |
| S7 | **PASS** | source_pixel_integrity PASS / 0 generated / 0 interpolated | four_path_result.json: {'status': 'PASS', 'node_disjoint': True, 'generated_pixels': 0, 'interpolated_pixels': 0} |
| R1 | **PASS** | real-image run artifacts complete | f04_run: 20 artifacts, exit 0, SHA256 image verified |
| A1 | **PASS** | independent 92nd-percentile source-pixel audit | source_audit.json |
| O1 | **PASS** | selected source nodes/coordinates unchanged vs baseline | all_series_digitized.csv byte-identical between baseline and PR31 |

Overall: **FAIL**

## Command details

| log | exit | duration (s) | pytest summary |
|---|---|---|---|
| cmd_1.log | 0 | 0.275 | n/a |
| cmd_2.log | 1 | 0.14 | n/a |
| cmd_3.log | 1 | 0.197 | n/a |
| cmd_4.log | 1 | 6.086 | 1-12-0 |
| cmd_5.log | 1 | 206.406 | 1-218-1 |

## Key findings

1. Four-path fixture: 4 candidates (2 solid, 2 dashed), all source points are mask members; flow and source nodes node-disjoint; source pixel integrity PASS (0 generated, 0 interpolated).
2. 23-column gap association EXISTS and is unique: fragments 6 -> 3 (final track TR03), geometry error 0.0717 px, slope delta 0.00235. BUT the fixture also confirms a second association (fragments 4 -> 5, final track TR04, gap 22, geometry error 0.11 px, slope delta 0.00102), so `assert len(joined) == 1` fails (2 != 1). This is the sole test failure in both pytest runs.
3. Nearby distinct dashed paths are NOT merged: 2 separate candidates, each confirmed across gap 23, 546/546 unique coordinates.
4. Ambiguous associations remain unresolved: 4 fragments all `AMBIGUOUS` (candidate ids [1,3,4], [2,3,4], [3,1,2], [4,1,2]); 0 merges, 0 continuation breaks.
5. Real F04-P01 run: 20 artifacts, exit 0. Review candidates unchanged (2: TR01, TR10). Selected source nodes/coordinates unchanged — `all_series_digitized.csv` is byte-identical to baseline.
6. Independent 92nd-percentile mask audit: PASS — every CSV point inside recomputed mask, RGB matches source image, 0 duplicate coordinates, 0 points on excluded frame band.
7. Ruff: `E402` in the frozen `tests/test_trajectory_reconstruction.py` (import after `pytest.importorskip`) causes commands 2 and 3 to exit 1. No ruff errors in `src`.

