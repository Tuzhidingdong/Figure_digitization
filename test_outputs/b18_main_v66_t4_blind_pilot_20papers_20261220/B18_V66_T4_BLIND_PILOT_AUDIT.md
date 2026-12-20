# B18 - main V6.6-T4 blind pilot (20 papers): deferred gate and two-tier vertical strips

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `dc860f48bbb74c5162763e8f4bccb47422b0c5f5` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: fresh input and output directories; the same 20 blind papers, Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11/B17 `EVIDENCE_SHA256.txt`
**Environment**: isolated C: venv, standard editable install (no shim)
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker, no VLM

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Run

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 7 / 13 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Elapsed | **5,803.2 s** (290.2 s per paper) |
| Peak RSS | **1,442.9 MiB** |

The elapsed time is **above the expected 4,500-5,500 s band** (+303 s, +5.5%), but far below B17's
9,028.9 s.

## 1. Global funnel B1 -> B6 -> B11/B12 -> B15 -> B16 -> B17 -> B18

| Metric | B1 | B6 | B11/B12 | B15 | B16 | B17 | **B18 (V6.6-T4)** |
|---|---:|---:|---:|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | 10 | 9 | 11 | **12** |
| Physical-curve papers | 1 | 4 | 5 | 7 | 6 | 12 | **8** |
| READY papers | 1 | 4 | 5 | 6 | 6 | 9 | **7** |
| READY panels | 2 | 5 | 8 | 12 | 10 | 22 | **17** |
| Physical series | 13 | 29 | 33 | 58 | 48 | 115 | **84** |
| Physical points | 531 | 2,899 | 3,803 | 11,130 | 7,670 | 20,140 | **17,528** |
| SI X-calibrated series | - | 18 | 23 | 35 | 23 | 59 | **57** |
| SI both-axis series | - | 6 | 11 | 12 | 11 | 39 | **37** |
| SI READY panels | - | 1 | 4 | 4 | 4 | 9 | **8** |
| Flagged series | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | 0 | 0 | **0** |

**CE recall on the real denominator**: 12 / 16 = **75%** (B17 68.75%).

## 2. V6.6-T4 fixes

### Fix 1 - deferred gate

| Paper | `RASTER_AXIS_TITLE_MATCH` false positives | READY | Figure decisions |
|---|---:|---:|---|
| B1-P02 | 0 | 0 | 32/32 REJECTED_BY_TASK_PROFILE |
| B1-P03 | 0 | 0 | 0 figures |
| B1-P04 | 0 | **0** | 6/6 REJECTED_BY_TASK_PROFILE |
| B1-P05 | 0 | 0 | 35/36 REJECTED_BY_TASK_PROFILE (1 none) |

The B17 `B1-P04` false READY is **eliminated**, and unmatched figures are rejected by the profile
instead of being digitized blindly. **PASS** on purity; the elapsed check is 5,803.2 s vs the
4,500-5,500 s band (**above**).

### Fix 2 - two-tier vertical strips

| Metric | Value |
|---|---:|
| `RASTER_AXIS_TITLE_MATCH` figures | **9** (`B1-P01` 1, `B1-P06` 1, `B1-P10` 1, `B1-P13` 2, `B1-P16` 1, `B1-P18` 2, `B1-P19` 1) |
| `VECTOR_AXIS_TITLE_MATCH` / `VECTOR_AXIS_PAGE_FALLBACK` figures | **2 / 2** |
| `target_y_axis_side` at figure level | RIGHT 8, LEFT 2, BOTH 1 |
| `target_y_axis_side` at series level | RIGHT 62, LEFT 23 |

The eight key targets:

| Paper | Figure match reasons | VECTOR / RASTER figures | `target_y_axis_side` | Panels | Dual-axis series | Physical points | READY | Precise reason codes when not recalled |
|---|---|---|---:|---:|---:|---:|---:|---|
| B1-P06 | caption 13, excluded 8, **RASTER 1** | 0 / 1 | RIGHT 1 | 2 | 10 | 3,204 | **2** | - (recovered) |
| B1-P07 | caption 5, excluded 5 | 0 / 0 | - | 0 | 0 | 0 | 0 | `CAPTION_INCLUDE_PATTERN_REQUIRED` |
| B1-P10 | caption 28, excluded 1, **VECTOR 2, RASTER 1** | 2 / 1 | LEFT 2, RIGHT 1 | 11 | 20 | 3,632 | **4** | - |
| B1-P12 | caption 6, excluded 1 | 0 / 0 | - | 0 | 0 | 0 | 0 | `CAPTION_INCLUDE_PATTERN_REQUIRED` |
| B1-P13 | caption 35, excluded 3, **RASTER 2** | 0 / 2 | RIGHT 2 | 2 | 11 | 2,178 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` |
| B1-P14 | caption 4 | 0 / 0 | - | 0 | 0 | 0 | 0 | `CAPTION_INCLUDE_PATTERN_REQUIRED` |
| B1-P16 | caption 15, excluded 3, **RASTER 1** | 0 / 1 | RIGHT 1 | 2 | 1 | 412 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` |
| B1-P20 | caption 4 | 0 / 0 | - | 0 | 0 | 0 | 0 | `CAPTION_INCLUDE_PATTERN_REQUIRED` |

- **`B1-P06` recovered: 2 READY** (target >= 2) - **PASS**.
- Raster hits for the requested papers: `P10` 1, `P12` 0, `P13` 2, `P14` 0, `P16` 1, `P20` 0.

## 3. Zero regression and purity

### READY retention (all IDs checked)

| Baseline | Required | Retained |
|---|---:|---:|
| B11/B12 | 8 | **8** (`B1-P01/P5_03/af01`, `B1-P09/P13_15/af01`, `B1-P11/P16_15/af02`, `B1-P11/P16_15/af03`, `B1-P11/P19_18/single`, `B1-P18/P10_04/af03`, `B1-P18/P10_04/af05`, `B1-P19/P8_05/af02`) |
| B1-P10 | 2 | **2** (`VEC_MAIN_P41_01/af07`, `VEC_MAIN_P42_01/af02`) |

### Side guard

`TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` still triggers on exactly **2 Panels**, both
`NOT_READY_PROFILE_PANEL_GATE`: `B1-P01/MAIN_FIG_P4_02/af11` (the UV/Vis suspect) and
`B1-P10/VEC_MAIN_P42_01/af07`. **PASS**.

### READY plausibility (17 Panels, 7 new)

Every READY Panel has Y inside 0-110, is X-monotonic and has `reported >= 1`; no voltage, capacity or
absorbance signature appears (the one such suspect, `B1-P01/af11`, remains gated).

| New READY Panel | Series side | Target | Y range | X monotonic | Reported |
|---|---|---|---:|---:|---:|
| B1-P01/SI_FIG_P30_22/af02 | RIGHT | RIGHT | 97.414..101.846 | yes | 6 |
| B1-P01/SI_FIG_P30_22/af03 | RIGHT | RIGHT | 56.634..100.664 | yes | 6 |
| B1-P06/MAIN_FIG_P7_06/af08 | RIGHT | RIGHT | 44.997..101.119 | yes | 20 |
| B1-P06/MAIN_FIG_P7_06/af09 | RIGHT | RIGHT | 62.451..88.53 | yes | 4 |
| B1-P10/SI_01_FIG_P0021_001/af04 | LEFT | LEFT | 5.214..75.982 | yes | 7 |
| B1-P10/SI_01_FIG_P0021_001/af07 | LEFT | LEFT | 96.021..96.765 | yes | 4 |
| B1-P18/MAIN_FIG_P65_47/single | RIGHT | RIGHT | 14.244..62.332 | yes | 4 |

The 10 retained Panels keep their B17 ranges and remain monotonic.

### Purity counters

- **0 flagged series**, **0 fake READY**.
- X monotonicity: **86/86** dual-axis series non-decreasing.
- **2-anchor X calibrations**: 12 dual-axis fits, all attributed:
  `B1-P01/M4_02/af11` 6 x [0, 100] (gated), `B1-P01/SI_P30_22/af02` 2 x [400, 500] (READY),
  `B1-P06/M7_06/af09` 1 x [1500, 2000] (READY), `B1-P11/P16_15/af02` 3 x [40, 200] (READY).
  Ten further 2-anchor X fits exist on non-READY Panels: `B1-P10/SI_P21/af05` 6 x [80, 100] and
  `B1-P11/P16_15/af01` 4 x [200, 40].
- `OCR_BELOW_PANEL_FALLBACK`: 0 series; X anchor sources OCR 73, UNRESOLVED 247, AXIS_MARGIN_STRIP 1.
- No `sfd-panel-segmentation-*` directory remains in the output tree or the C: temp root.

### 24 F1 targets

X recovered 9, both axes 2, READY 2 (G1 1, G2 1, G5 0); exact Panel present 23. Unchanged.

## Verdicts

| Criterion | Verdict |
|---|---|
| Fix 1: true negatives 0 raster / 0 READY, P04 eliminated | **PASS** |
| Fix 1: unmatched figures REJECTED_BY_TASK_PROFILE | **PASS** |
| Fix 1: elapsed in 4,500-5,500 s | **FAIL** (5,803.2 s) |
| Fix 2: B1-P06 >= 2 READY | **PASS** (2) |
| Fix 2: raster hits P10/P12/P13/P14/P16/P20 | 1 / 0 / 2 / 0 / 1 / 0 |
| B11/B12 8/8 READY retained | **PASS** |
| B1-P10 2/2 READY retained | **PASS** |
| Side guard intercepts both Panels | **PASS** |
| Purity (0 flagged, 0 fake READY, X monotonic 86/86) | **PASS** |
| 0 failures / retries / skips, no `BrokenProcessPool`, no cleanup error | **PASS** |
| **Overall** | **CONDITIONAL GO** - every red line passes; total elapsed is 5.5% above the expected band |

## Deliverables

- `B18_SUMMARY.json` - redacted structured evidence.
- `B18_READY_SAMPLE_REDACTED.json` - the 17 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20 + SI 12 PDF hashes and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
