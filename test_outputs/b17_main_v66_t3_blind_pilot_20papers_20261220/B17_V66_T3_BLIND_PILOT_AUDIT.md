# B17 - main V6.6-T3 blind pilot (20 papers): raster axis OCR scheduling and antialiasing

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `c31b8176f6a88967c87897651c065e80c0c1d898` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: fresh input and output directories; the same 20 blind papers, Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11/B16 `EVIDENCE_SHA256.txt`
**Environment**: isolated C: venv, standard editable install (no shim)
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker, no VLM

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Run

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 3 / 17 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Elapsed | **9,028.9 s** (451.4 s per paper) |
| Peak RSS | **1,292.0 MiB** |

## 1. Global funnel B1 -> B6 -> B11/B12 -> B15 -> B16 -> B17

| Metric | B1 | B6 | B11/B12 | B15 | B16 | **B17 (V6.6-T3)** |
|---|---:|---:|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | 10 | 9 | **11** |
| Physical-curve papers | 1 | 4 | 5 | 7 | 6 | **12** |
| READY papers | 1 | 4 | 5 | 6 | 6 | **9** |
| READY panels | 2 | 5 | 8 | 12 | 10 | **22** |
| Physical series | 13 | 29 | 33 | 58 | 48 | **115** |
| Physical points | 531 | 2,899 | 3,803 | 11,130 | 7,670 | **20,140** |
| SI X-calibrated series | - | 18 | 23 | 35 | 23 | **59** |
| SI both-axis series | - | 6 | 11 | 12 | 11 | **39** |
| SI READY panels | - | 1 | 4 | 4 | 4 | **9** |
| Flagged series | 0 | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | 0 | **0** |

**CE recall on the real denominator**: 11 / 16 = **68.75%** (B16 56.25%).

## 2. V6.6-T3 key recall check

### Axis matches

| Metric | Value |
|---|---:|
| `VECTOR_AXIS_TITLE_MATCH` figures | **2** (`B1-P10`) |
| `VECTOR_AXIS_PAGE_FALLBACK` figures | **2** |
| `RASTER_AXIS_TITLE_MATCH` figures | **9** (B16: 1) |
| `target_y_axis_side` at figure level | RIGHT 8, LEFT 2, BOTH 1 |
| `target_y_axis_side` at series level | RIGHT 54, LEFT 23 |

Raster-matched figures by paper: `B1-P01` 2, `B1-P10` 1, `B1-P13` 2, `B1-P16` 1, `B1-P18` 2, `B1-P19` 1.

### The eight key targets

| Paper | Figure match reasons | VECTOR / RASTER figures | `target_y_axis_side` | Panels | Dual-axis series | Physical points | READY | Precise reason code when not recalled |
|---|---|---|---:|---:|---:|---:|---:|---|
| B1-P06 | caption include 13, excluded 8 | 0 / 0 | - | 0 | 0 | 0 | 0 | `CAPTION_INCLUDE_PATTERN_REQUIRED` / `EXCLUDED_BY_PROFILE_PATTERN` |
| B1-P07 | caption include 5, excluded 5 | 0 / 0 | - | 55 | 10 | 212 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` 54, `NO_REPORTED_CONDITIONS` 33 |
| B1-P10 | caption 28, excluded 1, **RASTER 1, VECTOR 2** | 2 / 1 | LEFT 2, RIGHT 1 | 11 | 20 | 3,632 | **4** | - |
| B1-P12 | caption include 6, excluded 1 | 0 / 0 | - | 11 | 0 | 0 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` 11 |
| B1-P13 | caption 35, excluded 3, **RASTER 2** | 0 / 2 | RIGHT 2 | 2 | 11 | 2,178 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` 1, `NO_REPORTED_CONDITIONS` 2 |
| B1-P14 | caption include 4 | 0 / 0 | - | 12 | 24 | 2,727 | **2** | - |
| B1-P16 | caption 15, excluded 3, **RASTER 1** | 0 / 1 | RIGHT 1 | 2 | 1 | 412 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` |
| B1-P20 | caption include 4 | 0 / 0 | - | 10 | 1 | 1 | 0 | `CURVES_MISSING_OR_UNCALIBRATED` 10, `NO_REPORTED_CONDITIONS` 8 |

Specific confirmations:
- **`B1-P06` is NOT recovered**: 0 READY (target was >= 2), 0 Panels - the paper stays out of the CE candidate set.
- **`B1-P07/P12/P14/P20` now enter the pipeline**: the prefilter reports `fully_skipped_papers = 0`, all four have bundles (55 / 11 / 12 / 10 Panels). The no-SI prefilter skip is gone.
- **Raster axis matches** for `P12/P13/P14/P16/P20`: 0 / **2** / 0 / **1** / 0. Only `P13` and `P16` matched, and neither reached READY.

## 3. Zero regression and purity

### READY retention (all IDs checked)

| Baseline | Required | Retained | IDs |
|---|---:|---:|---|
| B11/B12 | 8 | **8** | `B1-P01/P5_03/af01`, `B1-P09/P13_15/af01`, `B1-P11/P16_15/af02`, `B1-P11/P16_15/af03`, `B1-P11/P19_18/single`, `B1-P18/P10_04/af03`, `B1-P18/P10_04/af05`, `B1-P19/P8_05/af02` |
| B1-P10 | 2 | **2** | `VEC_MAIN_P41_01/af07`, `VEC_MAIN_P42_01/af02` |

### Side guard

`TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` still triggers on the same **2 Panels**, both
`NOT_READY_PROFILE_PANEL_GATE`: `B1-P01/MAIN_FIG_P4_02/af11` (the B15 UV/Vis suspect) and
`B1-P10/VEC_MAIN_P42_01/af07`. **PASS**.

### Four confirmed true negatives

| Paper | `RASTER_AXIS_TITLE_MATCH` false positives | READY |
|---|---:|---:|
| B1-P02 | 0 | 0 |
| B1-P03 | 0 | 0 |
| B1-P04 | 0 | **1** (`MAIN_FIG_P10_02/af03`) |
| B1-P05 | 0 | 0 |

**Red line (0 READY) violated by `B1-P04`.** The Panel has 3 calibrated series, Y 1.424..93.393,
X 1.75..9.937, X-monotonic, 1 reported slot and no target side; its Y span is numerically CE-like but
the paper is a confirmed true negative, so this is a false READY from the regular path (not from a
raster match).

### New READY Panels (12) - plausibility

| Paper / Panel | Series side | Target | X range | Y range | X mono | Reported | `cell_configuration` | Assessment |
|---|---|---|---:|---:|---:|---:|---|---|
| P01 / SI_P30_22 / af02 | RIGHT | RIGHT | 365.979..497.938 | 97.414..101.846 | yes | 6 | NOT_REPORTED | CE-like, 2-anchor X [400, 500] |
| P01 / SI_P30_22 / af03 | RIGHT | RIGHT | 2.637..491.847 | 56.634..100.664 | yes | 6 | NOT_REPORTED | CE-like |
| **P04 / MAIN_P10_02 / af03** | **RIGHT** | none | 1.75..9.937 | 1.424..93.393 | yes | 1 | NOT_REPORTED | **false READY** (true negative) |
| P10 / SI_P21 / af04 | LEFT | LEFT | 18.345..220.124 | 5.214..75.982 | yes | 7 | NOT_REPORTED | CE-like |
| P10 / SI_P21 / af07 | LEFT | LEFT | 1.888..9.826 | 96.021..96.765 | yes | 4 | NOT_REPORTED | CE-like |
| P14 / MAIN_P9_02 / sub-01 | RIGHT | none | 970.089..999.911 | 25.505..94.48 | yes | 22 | NOT_REPORTED | CE-like Y, very narrow X |
| P14 / MAIN_P9_02 / sub-02 | RIGHT | none | 970.08..997.34 | 25.865..94.135 | yes | 26 | NOT_REPORTED | CE-like Y, very narrow X |
| P17 / MAIN_P11_06 / auto-06 | LEFT | none | 3.572..968.155 | 35.166..83.692 | yes | 4 | REPORTED (`Zn//MnO2`) | CE-like |
| P17 / MAIN_P3_01 / af06 | LEFT | none | 0.313..1.392 | 28.892..88.983 | yes | 6 | NOT_REPORTED | CE-like Y, narrow X |
| P17 / MAIN_P6_03 / auto-05 | LEFT | none | 1044.366..1045.376 | 8.106..31.742 | yes | 3 | NOT_REPORTED | CE-like Y, degenerate X |
| P18 / MAIN_P65_47 / single | RIGHT | RIGHT | 4.289..1784.901 | 14.244..62.332 | yes | 4 | REPORTED (`Zn//PANI`) | CE-like |
| P18 / SI_P49_42 / single | RIGHT | RIGHT | 3.836..1785.763 | 14.346..62.37 | yes | 4 | REPORTED (`Zn//PANI`) | CE-like, duplicate of the Main Panel |

Every new READY Panel has a Y range inside 0-110, is X-monotonic and has `reported >= 1`; no voltage,
capacity or absorbance signature was found (the one such suspect, `B1-P01/af11`, is still gated).

### Purity counters

- **0 flagged series**, **0 fake READY**.
- X monotonicity: **125/125** dual-axis series non-decreasing.
- **2-anchor X calibrations: 11** (B11: 3) - 6 on the gated `B1-P01/MAIN_FIG_P4_02/af11` [0, 100],
  2 on the new READY `B1-P01/SI_FIG_P30_22/af02` [400, 500], 3 unchanged in `B1-P11/af02` [40, 200].
- `OCR_BELOW_PANEL_FALLBACK`: **1 series** (`B1-P04`) - the first activation in any pilot; X anchor
  sources OCR 109, UNRESOLVED 942, OCR_AXIS_MARGIN_STRIP 1.
- No `sfd-panel-segmentation-*` directory remains in the output tree or the C: temp root.

### 24 F1 targets

X recovered 9, both axes 2, READY 2 (G1 1, G2 1, G5 0); exact Panel present 23. Unchanged from B11.

## Verdicts

| Criterion | Verdict |
|---|---|
| `B1-P06` recovery (>= 2 READY) | **FAIL** (0) |
| No-SI papers enter the pipeline | **PASS** (fully skipped 0; P07/P12/P14/P20 have bundles) |
| Raster axis matches (P12/P13/P14/P16/P20) | 0 / 2 / 0 / 1 / 0 (9 figures overall) |
| B11/B12 8/8 READY retained | **PASS** |
| B1-P10 2/2 READY retained | **PASS** |
| Side guard still intercepts both Panels | **PASS** |
| Four true negatives 0 READY | **FAIL** (`B1-P04` 1 READY) |
| Purity (0 flagged, 0 fake READY, X monotonic) | **PASS** (125/125) |
| 0 failures / retries / skips, no `BrokenProcessPool`, no cleanup error | **PASS** |
| **Overall** | **NO-GO** - a confirmed true negative became READY; every other check improved |

## Deliverables

- `B17_SUMMARY.json` - redacted structured evidence.
- `B17_READY_SAMPLE_REDACTED.json` - the 22 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20 + SI 12 PDF hashes and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.

