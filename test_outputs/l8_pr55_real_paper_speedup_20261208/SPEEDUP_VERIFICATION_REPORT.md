# L8 - Real-paper speedup and equivalence verification of PR #55 (T13)

**Task:** verify on the slowest real Wiley paper (`10.1002_adfm.201804975`) the actual speedup and output equivalence of PR #55 (T13) relative to V5.2.
**Tested version:** PR #55 `perf/v5.3-plot-region-hotspot-fix-20261208` @ `12784b045eea30db8c5ea6bdd521499fad62f128` (remote head verified). V5.2 base `699b8aaae5f62ec9348e2ec638a3dc92caadcc26` is an ancestor of the tested SHA.
**Input:** the same preprocessed package as L5/L6; main PDF SHA256 `dae2302235812899572bc048e35e2a9b4c6454162ff5a7fb84499330b9adf082` (re-verified, matches the task).
**Parameters:** identical to L5 Run 1 - `ocr=False`, `workers=1`, render scale 1.5, memory soft/hard 1434/1843 MiB, temp-disk 2048 MiB.
**Evidence branch:** `report/l8-pr55-real-paper-speedup-20261208` (base `12784b0`). **Date:** 2026-12-08.

## 0. Verdict

**PASS - the performance regression on this paper is resolved.** Three un-profiled runs of `process_paper` on PR #55 took **16.286 / 13.605 / 14.107 s (median 14.107 s)** versus **497 s on L5 (V5.2)** - a **30.5-36.5× speedup (35.2× at the median)** - with **121.9 MB** sampled peak RSS versus 162.5 MB (−25.0%). Output content is equivalent to L5: 22 figures, 57 panels, 62 series, **0** panel-bbox differences and **0** series differences. The median is far below the 30 s threshold, so no second profile was needed.

## 1. Timing and memory: L2 vs L5 vs PR #55

| Metric | L2 (PR #38) | L5 (V5.2) | PR #55 (T13) | PR #55 vs L5 |
|---|---:|---:|---:|---:|
| Wall time, this paper | 5 s | 497 s | **16.286 s** (run 1) / **13.605 s** / **14.107 s**; median **14.107 s** | **30.5×** (run 1), **35.2×** (median), range 30.5-36.5× |
| Peak RSS | 147.8 MB | 162.5 MB | **121.8 / 121.9 / 122.9 MB** sampled (median 121.9); Windows peak working set 131.5 / 131.2 / 133.4 MB | **−25.0%** (sampled) |
| Figures | 22 | 22 | 22 | = |
| Panels | 51 | 57 | 57 | = |
| Series | 53 | 62 | 62 | = |
| Outcome | NEEDS_REVIEW | NEEDS_REVIEW | NEEDS_REVIEW (`COMPLETED_WITH_REVIEW`) | = |

PR #55 is still ~2.8× slower than the L2 implementation on this paper (14.1 s vs 5 s), but the 99.4× L5 regression is gone. For context, the L6 cProfile run of V5.2 on the same paper took 228.17 s (profiled, overhead included); the un-profiled L5 batch wall was 497 s, so batch and standalone conditions clearly vary - the speedup range above uses the official L5 number, and against the L6 standalone profile it would still be ~16×.

## 2. Output equivalence

Compared file by file against the L5 output of the same paper (`digitization.json`, `figure_inventory.json`, `panel_layout.json`):

| Check | Result |
|---|---|
| Figure count / IDs | 22 / 22, ID sets identical |
| Panel count | 57 / 57 |
| Panel bbox coordinates per figure | **57/57 identical, 0 differences** |
| Series count | 62 / 62 |
| Series identity fields (`series_id`, `figure_id`, `panel_id`, `extraction_method`, `extraction_status`, `points_count`, `qc_status`, `review_state`) | **62/62 identical, 0 differences** |
| `algorithm_version` | `2.1.0` in both |
| `input_fingerprint` | identical (`e103fad6…`) |
| `stage_fingerprint` | differs (`69086fe9…` vs `b26b1cba…`) - see below |

**Stage-fingerprint difference (explained, not a content difference).** `processing_stage_state()` hashes the input fingerprint, algorithm version, algorithm implementation fingerprint, profile configuration, QC thresholds, overrides and options. Recomputing the payload from each worktree reproduces both recorded values exactly (`69086fe9…` from the V5.2 worktree, `b26b1cba…` from the PR #55 worktree). The only differing component is `algorithm_implementation_fingerprint` (`17474de6…` vs `63869e6e…`), which is a hash of the source files - it must change when `plot_region.py` / `panel_segmentation.py` are optimized. Profile configuration, overrides (empty) and options are identical. There is no data-level difference.

## 3. Hotspot status

Median wall time **14.107 s ≤ 30 s**, so per the task rule the regression is declared resolved and no additional cProfile was run. The branch commit history shows the optimization work (`06044d0 Optimize plot-region raster reductions and spatial deduplication`, `9ce1e7a Reuse in-memory crops for standard and relaxed panel scans`, plus exactness and high-resolution regression tests); the per-commit contribution to the speedup was not measured here.

## 4. Method

- Detached worktree `_worktrees/pr55_perf_verify_20261208` at `12784b0`; imports forced through `PYTHONPATH=<worktree>\src`.
- `process_paper` called directly on `10.1002_adfm.201804975` with the L5 Run-1 options; a fresh output directory per repetition (no cache reuse).
- Wall time = `time.perf_counter()` around `process_paper`; RSS sampled every 0.2 s from the process, plus the Windows process-lifetime peak working set.
- Equivalence compared with a script against the L5 batch output; all scratch directories and scripts live outside the repository.

## 5. Limitations

- One paper (the worst L5 case), three timing repetitions.
- The L5 wall time comes from the batch scheduler run while PR #55 was measured standalone; the L6 standalone V5.2 profile (228 s, with profiler overhead) suggests batch conditions inflate the L5 number. The speedup conclusion holds under either baseline.
- RSS definitions differ slightly between the L5 harness (0.5 s tree sampling) and this run (0.2 s sampling plus peak working set); both directions (sampled and peak) show PR #55 below L5.
- No SI figures are opened by the pipeline, so the run covers MAIN figures only, as in L5.

## 6. Integrity

- No project source, test or config file was modified; only git worktrees were added. The corpus was read-only; no PDF or paper screenshot is committed.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
