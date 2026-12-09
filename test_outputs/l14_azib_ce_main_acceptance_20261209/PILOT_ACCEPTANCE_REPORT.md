# L14 - Final pre-main acceptance on PR #67 (release/v5.3.4-main-candidate) vs L13

**Tested version:** PR #67 `release/v5.3.4-main-candidate-20261209` @ `4d180cfda0ef244ffa6e0f63d80320310f5e825d` (remote head verified).
**Profile:** `configs/profiles/example_azib_ce.yaml` of the tested version (fingerprint `c9f6c750…`; changed again since L13, see §3.1).
**Input:** the same 5 L7 papers (`AZIB-CE-01`…`05`) and upstream packages as L9-L13; all 5 PDF SHA256 re-verified against the L7 manifest (5/5).
**Run:** `run --input-root <staging_in> --output-root <standard_long_temp_out> --all --ocr --profile example_azib_ce.yaml`, OCR on, workers 1, render scale 1.5, standard deep temp output root (MAX_PATH class).
**Evidence branch:** `report/l14-azib-ce-main-acceptance-20261209` (base `4d180cf`). **Date:** 2026-12-09.

## 0. Gate verdict

**CONDITIONAL PASS - precision and units pass, but the stated readiness criterion regressed to zero.**

| Gate criterion | L13 | L14 | Result |
|---|---:|---:|---|
| `READY_FOR_CAUSAL_REVIEW` panels | 1 / 104 | **0 / 30** | **FAIL as stated** (the L13 ready panel was itself empty of conditions) |
| Unit preservation on REPORTED conditions | 427 / 427 | **131 / 131 (100%)** | **PASS** |
| Precision (locked CE targets / matched figures) | 5 / 33 = 15% | **5 / 10 = 50%** | **PASS** |
| Contrast variables / shared controls | 21 / 95 | **5 / 28** | partial (fewer, but concentrated) |

All 5 locked CE target figures are matched and extracted with the same content as L12/L13, but the Nano Letters and RSC CE figures still produce **0 points**, and the ACSAMI CE figure still has **Y 0/13**.

## 1. Run level

| Metric | L13 (V5.3.4 RC) | **L14 (PR #67)** |
|---|---:|---:|
| Papers processed / failed | 5 / 0 | **5 / 0** |
| Job states | 5 NEEDS_REVIEW | 5 NEEDS_REVIEW |
| Elapsed | 359.6 s | **102.4 s** |
| Peak parent+worker RSS | 516.0 MiB | **447.6 MiB** |
| Prefilter matched figures | 33 / 117 | **10 / 117** |
| Fully skipped papers | 0 | 0 |
| Digitization series / non-empty / points | 394 / 327 / 31,335 | **107 / 86 / 12,112** |
| X / Y calibrated series | 63 / 137 | **25 / 27** (15 with both, 12 non-empty) |
| Causal bundle panels / series / points | 104 / 494 / 31,358 | **30 / 133 / 12,118** |
| Missing curves | 148 | **42** |

## 2. Per-paper acceptance detail

| Pilot | Paper | Matched figs (L14) | Series / points | Causal panels / series / points | Contrast | Units / with unit |
|---|---|---:|---:|---:|---:|---:|
| AZIB-CE-01 | 10.1002_aenm.202303971 | 1 (`MAIN_FIG_P7_04`) | 60 / 6,694 | 12 / 72 / 6,694 | 0 | 72 / 72 |
| AZIB-CE-02 | 10.1016_j.cej.2024.154795 | 1 (`MAIN_FIG_P5_01`) | 25 / 2,829 | 7 / 36 / 2,834 | 4 | 36 / 36 |
| AZIB-CE-03 | 10.1039_d3cc03147k | 4 (incl. `P3_04`, `P3_05`) | 5 / 0 | 5 / 5 / 0 | 0 | 3 / 3 |
| AZIB-CE-04 | 10.1021_acsami.4c15737 | 1 (`MAIN_FIG_P6_05`) | 13 / 2,589 | 2 / 16 / 2,590 | 1 | 16 / 16 |
| AZIB-CE-05 | 10.1021_acs.nanolett.2c02514 | 3 (`P20_05` + 2 SI) | 4 / 0 | 4 / 4 / 0 | 0 | 4 / 4 |

## 3. Detailed findings

### 3.1 Precision recovered by strict caption admission
Matched figures fell 33 → 10, and all 5 locked CE targets are still matched (5/5 recall): `aenm P7_04`, `cej P5_01`, `nanolett P20_05`, `acsami P6_05`, `d3cc P3_04/P3_05`. The profile now sets `require_caption_match: true` and adds CE-vs-cycle specific patterns, and the prefilter reports the new `CAPTION_INCLUDE_PATTERN_REQUIRED` skip reason for 91 figures. The 5 non-target matches are SI figures. This is the precision recovery L13 lacked.

### 3.2 CE target extraction is unchanged
For all five locked CE figures the series/point/calibration numbers are **identical to L12 and L13**: `aenm P7_04` 60 series / 6,694 pts / X10 Y11; `cej P5_01` 25 / 2,829 / X11 Y16; `acsami P6_05` 13 / 2,589 / X4 **Y0**; `nanolett P20_05` 2 / 0; `d3cc P3_04+P3_05` 3 / 0. No T24/T25 change moved the CE figures themselves.

### 3.3 Readiness regressed by count
L14 has **0/30** ready panels. L13's single ready panel (`MAIN_FIG_P2_02/auto-frame-08`) had no bound conditions, no contrast and all slots `NOT_REPORTED`, so losing it is arguably a correction rather than a true regression - but it also means **no panel currently demonstrates causal readiness**. Readiness distribution: `NOT_READY_UNRESOLVED_CONDITIONS` 28, `NOT_READY_UNCALIBRATED_CURVES` 2.

### 3.4 Contrast activation shrank
Contrast variables 21 → 5 (`cej` 4, `acsami` 1), shared controls 95 → 28. The strict admission removes the non-CE figures that used to carry most contrasts, so the remaining contrast evidence is thinner but attached to the actual CE targets.

### 3.5 Units remain fixed
131/131 REPORTED conditions carry a unit (L13: 427/427). No unit regression.

### 3.6 Persisting CE blockers
`nanolett P20_05` and `d3cc P3_04/P3_05` still have no points (plot region unresolved, unchanged from L10-L13); `acsami P6_05` still has no Y calibration; `aenm`/`cej` have substantial points but only 10-11 X and 11-16 Y calibrated series out of 60/25.

## 4. Recommendation for the `main` merge decision

The release candidate is safe on units and precision, and the CE target content is byte-equivalent to the previous RC. Whether it passes depends on the readiness criterion: **as written (`READY_FOR_CAUSAL_REVIEW` panels > 0) it does not pass (0/30)**. If that criterion is interpreted substantively (a CE panel with resolved conditions and a confirmed contrast), neither L13 nor L14 passes. Recommend either explicitly waiving the readiness criterion for this release or blocking until CE panels can bind conditions.

## 5. Method and limitations

- Detached worktree `_worktrees/pr67_pre_main_acceptance_20261209` @ `4d180cf`; `PYTHONPATH=<worktree>/src;<external RapidOCR 3.10>`.
- One run; OCR on CPU, 1 worker. L13/L14 use different profile versions (`746118d4` → `c9f6c750`), so deltas mix profile and engine changes.
- CE figures are raster artwork; curve identity was not visually verified. "With unit" counts the unit field, not value correctness.
- The original worktree has been externally moved since the earlier tasks (currently `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208` @ `991601c`); this session did not touch it. `stash@{0}` is unchanged.
