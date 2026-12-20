# B16 - main V6.6-T2 blind pilot (20 papers): strip full coordinates, READY restore, side guard

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `cbe15b77fe9e263428d7141935912481cb02e923` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: fresh input and output directories; the same 20 blind papers, Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11/B15 `EVIDENCE_SHA256.txt`
**Environment**: isolated C: venv, standard editable install (no shim)
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker, no VLM

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Run

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 11 / 9 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Elapsed | **4,950.1 s** (247.5 s per paper) |
| Peak RSS | **1,363.8 MiB** |

## 1. Global funnel B1 -> B6 -> B11/B12 -> B15 -> B16

| Metric | B1 | B6 | B11/B12 | B15 | **B16 (V6.6-T2)** |
|---|---:|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | 10 | **9** |
| Physical-curve papers | 1 | 4 | 5 | 7 | **6** |
| READY papers | 1 | 4 | 5 | 6 | **6** |
| READY panels | 2 | 5 | 8 | 12 | **10** |
| Physical series | 13 | 29 | 33 | 58 | **48** |
| Physical points | 531 | 2,899 | 3,803 | 11,130 | **7,670** |
| SI X-calibrated series | - | 18 | 23 | 35 | **23** |
| SI both-axis series | - | 6 | 11 | 12 | **11** |
| SI READY panels | - | 1 | 4 | 4 | **4** |
| Flagged series | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | **0** |

**CE recall on the real denominator**: 9 / 16 = **56.25%** (B11/B12 50%, B15 62.5%).

## 2. V6.6-T2 fixes

### Fix 1 - full strip coordinates and `RASTER_AXIS_TITLE_MATCH` passthrough

| Metric | Value |
|---|---:|
| `RASTER_AXIS_TITLE_MATCH` figures | **1** (`B1-P01/MAIN_FIG_P4_02`, side RIGHT) |
| `VECTOR_AXIS_PAGE_FALLBACK` / `VECTOR_AXIS_TITLE_MATCH` figures | **2** (both `B1-P10`) |
| `target_y_axis_side` at figure level | RIGHT 2, LEFT 1 |
| `target_y_axis_side` at series level | RIGHT 24, LEFT 2 |

The eight key targets:

| Paper | Match reason | Side | Panels | Dual-axis series | Physical points | READY | Not-READY blocker |
|---|---|---|---:|---:|---:|---:|---|
| B1-P06 | none | - | 0 | 0 | 0 | 0 | prefilter skip (B15 had 2 READY) |
| B1-P07 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P10 | VECTOR_AXIS_TITLE_MATCH | LEFT + RIGHT | 5 | 9 | 3,162 | **2** | - |
| B1-P12 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P13 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P14 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P16 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P20 | none | - | 0 | 0 | 0 | 0 | prefilter skip |

Only 1 of the 8 targets is recalled; `B1-P06` lost the match it had in B15.

### Fix 2 - old READY restoration

| Baseline | Required | Retained | Result |
|---|---:|---:|---|
| B11/B12 READY Panels | 8 | **8** | **PASS** - `B1-P18/af05` and `B1-P19/af02` are restored |
| B14a `B1-P10` READY Panels | 3 | **2** | af07 is gone, intercepted by the side guard |
| B15 `B1-P06` READY Panels | 2 | **0** | no figure matched; 0 Panels for that paper |

### Fix 3 - opposite-side series guard

`TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` (exporter.py:295-302) triggered on **2 Panels**, both
`NOT_READY_PROFILE_PANEL_GATE`:

| Paper | Figure | Panel | B15 state |
|---|---|---|---|
| B1-P01 | MAIN_FIG_P4_02 | auto-frame-11 | was READY with a LEFT UV/Vis series under a RIGHT target |
| B1-P10 | VEC_MAIN_P42_01 | auto-frame-07 | same target/series mismatch |

The B15 suspect `B1-P01/af11` is **intercepted** and no longer READY: **PASS**.

## 3. True negatives, purity and READY plausibility

### Four confirmed true negatives

| Paper | `RASTER_AXIS_TITLE_MATCH` false positives | READY |
|---|---:|---:|
| B1-P02 | 0 | 0 |
| B1-P03 | 0 | 0 |
| B1-P04 | 0 | 0 |
| B1-P05 | 0 | 0 |

Red line (0 READY): **PASS**.

### The 10 READY Panels

| Paper | Figure | Panel | Series side | Y range | X monotonic | Reported |
|---|---|---|---|---|---:|---:|
| B1-P01 | MAIN_FIG_P5_03 | af01 | LEFT | 10.232..76.355 | yes | 3 |
| B1-P09 | SI_FIG_P13_15 | af01 | LEFT | 95.581..98.372 | yes | 4 |
| B1-P10 | VEC_MAIN_P41_01 | af07 | LEFT | 41.449..85.591 | yes | 4 |
| B1-P10 | VEC_MAIN_P42_01 | af02 | RIGHT | 92.548..95.381 | yes | 3 |
| B1-P11 | SI_FIG_P16_15 | af02 | LEFT | 41.359..97.282 | yes | 8 |
| B1-P11 | SI_FIG_P16_15 | af03 | RIGHT | 0.13..97.216 | yes | 10 |
| B1-P11 | SI_FIG_P19_18 | auto-single-frame | LEFT | 10.055..90.163 | yes | 2 |
| B1-P18 | MAIN_FIG_P10_04 | af03 | LEFT | 25.474..108.0 | yes | 24 |
| B1-P18 | MAIN_FIG_P10_04 | af05 | LEFT | 2.069..37.011 | yes | 7 |
| B1-P19 | MAIN_FIG_P8_05 | af02 | LEFT | 24.497..103.012 | yes | 22 |

All Y ranges are inside the CE 0-110 interval (no voltage, capacity or absorbance pattern), all are
X-monotonic and all have `reported >= 1`. **0 fake READY**, **0 flagged series**.

- X monotonicity: **46/46** dual-axis series non-decreasing.
- 2-anchor X calibrations: **9** (B11: 3) - 6 on `B1-P01/af11` with anchors [0, 100] (the Panel is now
  gated), 3 unchanged in `B1-P11/af02`.
- `OCR_BELOW_PANEL_FALLBACK`: 0 series, 0 diagnostics; X anchor sources OCR 40, UNRESOLVED 156,
  OCR_AXIS_MARGIN_STRIP 1.
- No `sfd-panel-segmentation-*` directory remains in the output tree or the C: temp root.

### 24 F1 targets

X recovered 9, both axes 2, READY 2 (G1 1, G2 1, G5 0); exact Panel present 23. Unchanged from B11.

## Verdicts

| Criterion | Verdict |
|---|---|
| Fix 1: RASTER / VECTOR passthrough | **PARTIAL** - 1 raster figure (B1-P01), 2 vector fallback figures (B1-P10); 1/8 key targets recalled |
| Fix 2: B11/B12 8/8 restored | **PASS** |
| Fix 2: B1-P10 3/3 | **PARTIAL** (2/3; the third is correctly gated) |
| Fix 2: B1-P06 2/2 | **FAIL** (0/2; 0 Panels) |
| Fix 3: side guard | **PASS** (B1-P01/af11 intercepted; 2 Panels with the reason code) |
| Four true negatives | **PASS** |
| Purity | **PASS** (0 flagged, 0 fake READY, X monotonic 46/46) |
| 0 failures / retries / skips, no `BrokenProcessPool`, no cleanup error | **PASS** |
| **Overall** | **CONDITIONAL GO** - the old READY set is restored and the guard works, but P06 recall was lost and the 2-anchor fits remain |

## Deliverables

- `B16_SUMMARY.json` - redacted structured evidence.
- `B16_READY_SAMPLE_REDACTED.json` - the 10 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20 + SI 12 PDF hashes and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
