# L12 - 5-paper AZIB CE pilot on V5.3.3 RC (PR #65) vs the L9/L11 baselines

**Tested version:** PR #65 `feat/v5.3.3-rc-multitrack-ce-20261208` @ `0e404f10d3fd1d7423a0763751c17d4af8f69d7a` (remote head verified).
**Profile:** `configs/profiles/example_azib_ce.yaml` of the tested version (fingerprint `e9a6f3eb…`).
**Input:** the same 5 L7 papers (`AZIB-CE-01`…`05`) and upstream packages as L9/L11; all 5 PDF SHA256 values re-verified against the L7 manifest (5/5).
**Run:** `run --input-root <staging_in> --output-root <standard_long_temp_out> --all --ocr --profile example_azib_ce.yaml`, OCR on, workers 1, render scale 1.5. The output root is the standard deep temp path (67 chars), keeping the MAX_PATH class under test.
**Evidence branch:** `report/l12-azib-ce-v533-retest-20261209` (base `0e404f1`). **Date:** 2026-12-09.

## 0. Verdict

**The pipeline runs end-to-end on 5/5 papers with 0 failures on the long path, and extraction volume/condition recall improved by an order of magnitude - but the causal-ready milestone is still not reached: 0 of 65 panels are causal-ready.**

| Dimension | L9 (V5.3.1 RC) | L11 (V5.3.2) | **L12 (V5.3.3 RC)** |
|---|---:|---:|---:|
| Papers processed / failed | 5 / 0 | 5 / 0 | **5 / 0** |
| Run elapsed | 63.2 s | 91.1 s | **275.4 s** |
| Peak parent+worker RSS | 740.3 MiB | 579.2 MiB | **581.8 MiB** |
| Prefilter matched figures | 8 / 117 | 12 / 117 | **23 / 117** |
| Fully skipped papers | 1 | 1 | **0** |
| Digitization series | 27 | 32 | **225** |
| Non-empty series | 9 | 9 | **186** |
| Digitization points | 2,589 | 2,590 | **20,317** |
| X-calibrated series | 4 | 3 | **41** |
| Y-calibrated series (numeric/relative) | 0 | 5 | **34** |
| Series with **both** axes calibrated | 0 | 3 | **15** (12 non-empty) |
| Causal bundle panels / series / points | 16 / 27 / 2,589 | 21 / 46 / 2,595 | **65 / 284 / 20,329** |
| **Causal-ready panels** | **0** | **0** | **0 / 65** |
| Condition source levels (PAPER/FIGURE/PANEL/SERIES) | 46 / 1 / 0 / 0 | 33 / 3 / 0 / 1 | **362 / 208 / 12 / 0** |

## 1. Per-paper results (L12)

| Pilot | Paper | Matched figures | Series / non-empty / points | Both axes | Causal panels / series / points |
|---|---|---|---:|---:|---:|
| AZIB-CE-01 | 10.1002_aenm.202303971 | 4 | 119 / 109 / 10,051 | 4 | 26 / 144 / 10,052 |
| AZIB-CE-02 | 10.1016_j.cej.2024.154795 | 2 | 36 / 34 / 5,051 | 11 | 10 / 53 / 5,059 |
| AZIB-CE-03 | 10.1039_d3cc03147k | 6 | 28 / 21 / 1,527 | 0 | 11 / 34 / 1,528 |
| AZIB-CE-04 | 10.1021_acsami.4c15737 | 3 | 33 / 22 / 3,688 | 0 | 9 / 44 / 3,690 |
| AZIB-CE-05 | 10.1021_acs.nanolett.2c02514 | 8 | 9 / 0 / 0 | 0 | 9 / 9 / 0 |

Compared with L11, AZIB-CE-01 is no longer skipped (L11: 0 matched, whole paper dropped), and AZIB-CE-03/04/02 now produce points.

## 2. What improved

1. **Sub-caption filtering / prefilter recall (T20).** 23 figures matched vs 12 in L11 and 8 in L9; the previously dropped paper (AZIB-CE-01) now matches 4 figures, including its CE Figure 4 (`MAIN_FIG_P7_04`). Condition binding now reaches `FIGURE` 208 and `PANEL` 12 instances (L11: 3 and 0), and `current_density` is `REPORTED` 77 times (L11: 0).
2. **V5 multi-track engine (T22).** 123 series and 10,983 points were produced by `V5_GLOBAL_MULTITRACK_RASTER` across 5 figures (e.g. 56 series on `aenm` `MAIN_FIG_P2_01`, 24 on `cej` `MAIN_FIG_P5_01`, 21 on `d3cc` `MAIN_FIG_P2_03`).
3. **More calibrated traces.** 41 X-calibrated and 34 Y-calibrated series (15 with both, 12 non-empty) vs 3 and 5 in L11.
4. **Long-path stability:** 5/5 on the standard deep output root, 0 failures (same MAX_PATH class verified in L11).

## 3. What remains blocked

1. **No causal-ready panel (0/65).** Every panel keeps at least one unresolved slot. The dominant blocker is `cycle_count`: 153 `CONFLICTING_EVIDENCE`, 130 `NOT_REPORTED`, only 1 `REPORTED` across 284 series. It is a `required: true` slot, so a single unresolved value blocks readiness for the whole panel. `series_condition` is `NOT_REPORTED` for all 284 series; `current_density` has 108 conflicts and 99 missing.
2. **The CE figures themselves are far from fully calibrated.**
   - `AZIB-CE-01` `MAIN_FIG_P7_04`: 60 series / 6,694 points but only 10 X and 11 Y calibrated; 737 of 6,694 bundle points have an assigned Y and 1,265 have a numeric X.
   - `AZIB-CE-02` `MAIN_FIG_P5_01`: 25 series / 2,829 points, 11 X / 16 Y; 2,056 bundle points have assigned Y.
   - `AZIB-CE-04` `MAIN_FIG_P6_05`: 13 series / 2,589 points, 4 X / **0 Y**.
   - `AZIB-CE-03` `MAIN_FIG_P3_04/05`: 3 series, **0 points** (`NO_UNAMBIGUOUS_RECTANGULAR_FRAME`).
   - `AZIB-CE-05` `MAIN_FIG_P20_05`: 2 series, **0 points** (`MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES`, 0 horizontal candidates).
3. **Target precision dropped.** The profile also matched non-CE figures: `aenm` `MAIN_FIG_P2_01` (57 series / 3,357 points, 0 calibrated), `cej` `MAIN_FIG_P9_03` (11 / 2,222), `acsami` `MAIN_FIG_P2_01` and `P3_02`, `d3cc` `MAIN_FIG_P2_03` (22 / 1,527, 0 calibrated). These inflate the totals; roughly half of the 20,317 digitization points come from figures that are not the locked CE targets.
4. **Condition quality.** Bound numeric values often lose their unit (`unit: null`, e.g. `current_density = 1`), because the profile regexes use unnamed capture groups. Paper-level over-attachment persists: `AZIB-CE-04` series still bind `temperature = 65 °C` (PAPER) and `voltage_window = 0.8 V` (PAPER).
5. **No confirmed contrast variables.** `contrast_variables` is empty in every panel; `shared_controls` exist (e.g. `areal_capacity` for AZIB-CE-01, `electrolyte_concentration` for AZIB-CE-02, `temperature`/`voltage_window` for AZIB-CE-04), but no modified-vs-control comparison is confirmed.

## 4. Assessment of T20 / T21 / T22

- **T20 (sub-caption filtering and condition recall): partially effective.** The whole-caption false drop is gone (AZIB-CE-01 now processed; `PANEL`-level binding exists for the first time), but `cycle_count` recall is still near zero and the broader matching admits non-CE figures.
- **T21 (main frame and shared origin): not effective on the two blocked CE figures.** `AZIB-CE-03` and `AZIB-CE-05` still fail plot-region detection with 0 horizontal frame candidates; both remain at 0 points.
- **T22 (V5 multi-track engine in main): active and productive.** It produced 123 series / 10,983 points, but on this corpus much of that lands on non-CE figures, and only a minority of its series carry both axis calibrations.

## 5. Fix targets

1. `cycle_count` is the x-axis variable of a CE-vs-cycle plot; requiring it as a fixed condition blocks every panel. Either make it non-required, or bind it as an axis range instead of a scalar condition.
2. Name capture groups (`value`/`unit`) in the profile regexes so bound conditions keep units.
3. Tighten figure selection: require CE caption evidence **and** a cycle-like x-axis hint, or rank and cap matched figures per paper, to stop non-CE figures inflating the output.
4. Plot-frame detection for the two blocked CE figures (open/light axes, 0 horizontal candidates) remains the gate for AZIB-CE-03/05.
5. Y calibration for the raster CE figure (`AZIB-CE-04` 0/13).
6. Scope paper-level conditions to the measurement context; `temperature = 65 °C` is still attached to CE series.

## 6. Limitations

- One run per version; OCR on CPU, 1 worker. L9/L11/L12 use different engine and profile versions, so deltas mix engine fixes and profile changes (profile fingerprints `e28bbefd` → `3adefec8` → `e9a6f3eb`).
- CE figures are raster artwork; curve identity was not visually verified.
- "Both axes calibrated" counts metadata status, not correctness of the calibration.
- The run took 275 s vs 91 s in L11 because it processed 23 matched figures instead of 12.

## 7. Integrity

- No project source, test or config file was modified; the corpus and packages were read-only; no PDF, full text or screenshot is committed.
- The original worktree is not at the L9/L11-locked SHA any more: it is currently `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208` @ `991601c9cdac82dc379fa574aa6158ce4f90b0b5` (externally moved between tasks, not by this session). `stash@{0}` is unchanged.
