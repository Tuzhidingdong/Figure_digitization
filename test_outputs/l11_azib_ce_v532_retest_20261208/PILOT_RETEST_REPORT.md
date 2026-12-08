# L11 - 5-paper AZIB CE retest on V5.3.2 (PR #61) vs the L9 baseline

**Tested version:** PR #61 `feat/v5.3.2-ce-ready-integration-20261208` @ `7039c91c0f615c923860496c6efaaf3d9fac10ea` (remote head verified).
**Profile:** `configs/profiles/example_azib_ce.yaml` of the tested version (fingerprint `3adefec8…`; it changed since L9, see §3).
**Input:** the same 5 L7 papers (`AZIB-CE-01`…`05`) and upstream packages as L9; all 5 PDF SHA256 re-verified against the L7 manifest (5/5).
**Run:** `run --input-root <staging_in> --output-root <standard_long_temp_out> --all --ocr --profile example_azib_ce.yaml`, OCR on, workers 1, render scale 1.5. The output root is a 67-character deep temp path, deliberately the same class that produced the 283-character overlay path and `WinError 3` in L9.
**Evidence branch:** `report/l11-azib-ce-v532-retest-20261208` (base `7039c91`). **Date:** 2026-12-08.

## 0. Verdict

**MAX_PATH: fixed and verified.** The identical long-path workload that failed 2/5 papers in L9 now processes **5/5 papers with 0 failures** (91.1 s, 579.2 MiB peak parent+worker RSS).

**CE quality: partially improved, not closed.** V5.3.2 fixes several L9 blockers, but none of the 5 papers yet produces a calibrated CE curve set with a causal-ready panel.

| Dimension | L9 (V5.3.1 RC) | L11 (V5.3.2) | Change |
|---|---:|---:|---|
| Papers processed / failed | 5 / 0 (short root) | **5 / 0 (long root)** | MAX_PATH fixed |
| Matched figures (prefilter) | 8 / 117 | **12 / 117** | +4 |
| Fully skipped papers | 1 | 1 | = |
| Digitization series | 27 | **32** | +5 |
| Non-empty series | 9 | 9 | = |
| Digitization points | 2,589 | **2,590** | +1 |
| Causal bundle panels | 16 | **21** | +5 |
| Causal bundle series | 27 | **46** | +19 (14 marker series) |
| Causal bundle points | 2,589 | **2,595** | +6 (marker points) |
| Missing curves | 18 | **26** | +8 |
| Causal-ready panels | **0 / 16** | **0 / 21** | still none |
| X-calibrated series (non-marker) | 4 | **3** | −1 |
| Y-calibrated series (non-marker) | **0** | **5** | +5 (all CEJ) |
| Condition conflicts (`CONFLICTING_EVIDENCE`) | 32 | **0** | resolved |

## 1. MAX_PATH verification (T16 class)

| | L9 first attempt | L11 |
|---|---|---|
| Output root | standard long temp root (66 chars) | standard long temp root (67 chars) |
| Overlay destination path class | ~283 chars | ~284 chars |
| `LongPathsEnabled` | 0 | 0 |
| Papers failed with `WinError 3` | **2/5** (ACSAMI, Nano Letters) | **0/5** |
| Papers processed | 3/5 | **5/5** |

PR #61 adds an extended-length path helper (`scheduler.py:25-52`, threshold 240 chars, `\\?\` prefix; used at `444` and in `link_or_copy` at `453-468`). Both papers that previously died while staging deep supplementary PNGs now complete and export causal bundles.

## 2. Per-paper retest vs L9

| Pilot | Paper | Matched figures L9 → L11 | Causal series / points L9 → L11 | Notes |
|---|---|---|---|---|
| AZIB-CE-01 | 10.1002_aenm.202303971 | 0 → **0** | 0/0 → 0/0 | still fully skipped (§4.1) |
| AZIB-CE-02 | 10.1016_j.cej.2024.154795 | 1 → 1 | 7/0 → **18/5** | Y calibration now 5/7; only marker points exported |
| AZIB-CE-03 | 10.1039_d3cc03147k | 1 → **5** | 1/0 → **6/0** | CE Figure 3 now in scope, but plot region unresolved |
| AZIB-CE-04 | 10.1021_acsami.4c15737 | 1 → 1 | 13/2589 → **16/2590** | raster curves unchanged; 3 marker series added; X calibration lost |
| AZIB-CE-05 | 10.1021_acs.nanolett.2c02514 | 5 → 5 | 6/0 → 6/0 | plot region still unresolved |

## 3. What improved (measured)

1. **Long-path staging** - verified above.
2. **Prefilter / figure selection.** Matched figures rose 8 → 12. The RSC paper now matches its CE figure (`MAIN_FIG_P3_04/05`). The updated profile uses the plural-tolerant pattern `(?i)coulombic\s+efficienc(?:y|ies)` and NFKC normalization (confirmed by direct call: `eﬃciency` → `efficiency`, `efficiencies` preserved).
3. **Y calibration is no longer 0.** CEJ went from 0/7 X and 0/7 Y calibrated in L9 to **3/7 X and 5/7 Y calibrated** in L11 (robust confidence-aware monotonic consensus in `axis_text.py`). The geometry-only branch now also records the real calibration objects instead of hard-coding null.
4. **Marker series reach the causal bundle.** L11 bundles contain **14 `DIRECT_MARKER_CENTROID` series** (11 CEJ, 3 ACSAMI) carrying **6 points**; L9 had 0. Curve status now distinguishes `AVAILABLE` (14) from `NO_EXTRACTED_TRACE` (13) and `CANONICAL_POINTS_FILE_MISSING` (7).
5. **Condition conflicts resolved.** `CONFLICTING_EVIDENCE` fell from 32 to 0: electrolyte concentration 20 `REPORTED` / 26 `NOT_REPORTED`, temperature 16 `REPORTED` / 29 `NOT_REPORTED` / 1 `EXPLICIT_ABSENT`. Source levels now include `SERIES` 1 and `FIGURE` 3 (still no `PANEL`).

## 4. What remains blocked

### 4.1 AZIB-CE-01 is still fully skipped - now only because of a whole-caption exclusion
Its CE Figure 4 caption mentions "SEM image" for panel e, so the profile's `(?i)\bSEM\b` caption-exclude pattern drops the entire figure (34/34 figures skipped, 25 `NO_POSITIVE_PATTERN_MATCHED`, 9 `EXCLUDED_BY_PROFILE_PATTERN`). The ligature issue is no longer the cause (NFKC verified). Exclusion should be applied per panel or only when it dominates the caption.

### 4.2 Nano Letters: plot region still unresolved
The reason changed from `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` (0 horizontal / 1 vertical) to **`MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES`** (e.g. 4 candidate boxes on `auto-01`, 0 horizontal candidates; 2 boxes and 5 vertical on `auto-02`). No plot box is selected, so X/Y calibration is never attempted and all 6 series remain `NO_SUPPORTED_TRACE_SPECIFICATION`.

### 4.3 RSC d3cc: correct figure selected, still no trace
All 6 panels are `PLOT_REGION_UNRESOLVED` with `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` (e.g. `MAIN_FIG_P3_04` auto-01: 0 horizontal / 0 vertical; auto-02: 5 horizontal / 1 vertical; diagnostic `RELAXED_178_THRESHOLD_NO_CANDIDATE`). 0 points.

### 4.4 CEJ: still geometry-only
All 7 series remain `PLOT_REGION_GEOMETRY_ONLY` / `GEOMETRY_ONLY_SPECIFICATION_NO_TRACE_IDENTITY` with `PIXEL_GEOMETRY_ONLY` numeric mapping; color detection is still ambiguous. The bundle's 5 CEJ points come from marker candidates, not from the 7 CE series.

### 4.5 ACSAMI: X calibration regressed 4 → 0
L9 had 4 series with `CALIBRATED_NUMERIC` X; L11 has none. The new robust selector rejects the L9 anchors `[(74,0), (85.5,0), (159.5,100)]` because two different pixels carry the same value 0 (`NO_ROBUST_LINEAR_CONSENSUS`, minimum consensus 0.7). This is stricter and arguably more correct than the old fit (rmse 5.84 px), but it is a coverage regression. Y remains 0/13 because the Y tick labels are still inside the plot box.

### 4.6 Condition binding quality
Although conflicts are gone, the attached values can be wrong: ACSAMI CE series receive `temperature = 65 °C`, `source_level = PAPER`, from a paper-level span - very likely a synthesis/drying temperature, not the CE measurement temperature. `cycle_count`, `current_density`, `areal_capacity`, `voltage_window` and `series_condition` are `NOT_REPORTED` for all 46 series. `PANEL`-level binding remains unexercised (0).

### 4.7 Minor
`condition_binding.py:299` emits `FutureWarning: Possible set difference at position 79/59` from a regex character class during the run.

## 5. Acceptance of T16 + T17 + T18 + T19

Partially accepted. The path robustness and marker-export work are demonstrated on real papers, and calibration/condition handling improved measurably (Y 0 → 5, conflicts 32 → 0). The CE-ready milestone is **not** met: 0/21 panels are causal-ready, 1/5 papers is still fully filtered out, 3/5 papers still produce no calibrated CE points, and the only paper with substantial raster points has no Y calibration. Remaining top blockers: whole-caption exclusion, plot-frame detection on open/light axes, trace identity for chromatic multi-family plots, and paper-level condition over-attachment.

## 6. Method

- Detached worktree `_worktrees/pr61_azib_ce_retest_20261208` @ `7039c91`; `PYTHONPATH=<worktree>/src;<external RapidOCR 3.10 directory>`.
- Input: the L9 staging packages (same L7 five papers; PDF hashes re-verified 5/5).
- Output root: a standard deep temp path (67 chars) so the task-profile overlay reproduces the MAX_PATH class; no short-path workaround.
- Comparisons read L9 (`<L9_OUTPUT>`) and L11 (`<L11_OUTPUT>`) JSON only; OCR/label probes were read-only reruns on saved crops.

## 7. Limitations

- One run per version, OCR on CPU, 1 worker; L9 and L11 ran under different engine and profile versions, so the deltas mix engine fixes and profile changes (the profile fingerprint changed `e28bbefd…` → `3adefec8…`).
- CE figures are raster artwork; curve-level verification is text/metadata based, not visual.
- The L9 baseline was measured with a short output root, L11 with a long one; the long path is proven to work but may add minor I/O overhead.

## 8. Integrity

- No project source, test or config file was modified. The corpus and packages were read-only; no PDF, full text or screenshot is committed.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
