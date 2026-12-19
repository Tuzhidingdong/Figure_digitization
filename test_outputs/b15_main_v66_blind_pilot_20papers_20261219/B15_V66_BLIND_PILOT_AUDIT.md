# B15 - main V6.6 blind pilot (20 papers): V6.5/V6.6 axis strip OCR regression and purity audit

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `83f7d02c6a344a9cde57255d97362a7d0ca062e4` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: fresh input and output directories; the same 20 blind papers, Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11/B12 `EVIDENCE_SHA256.txt`
**Environment**: isolated C: venv, standard editable install (no shim)
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker, no VLM

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Run

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 10 / 10 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Elapsed | **4,808.5 s** (240.4 s per paper) |
| Peak RSS | **1,371.9 MiB** |

## 1. Global funnel B1 -> B6 -> B11/B12 -> B15

| Metric | B1 | B6 | B11/B12 | **B15 (V6.6)** |
|---|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | **10** |
| Physical-curve papers | 1 | 4 | 5 | **7** |
| READY papers | 1 | 4 | 5 | **6** |
| READY panels | 2 | 5 | 8 | **12** |
| Physical series | 13 | 29 | 33 | **58** |
| Physical points | 531 | 2,899 | 3,803 | **11,130** |
| SI X-calibrated series | - | 18 | 23 | **35** |
| SI both-axis series | - | 6 | 11 | **12** |
| SI READY panels | - | 1 | 4 | **4** |
| Flagged series | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | **0** |

**CE recall on the real denominator**: 10 CE candidate papers / **16** real CE papers = **62.5%**
(B11/B12: 8/16 = 50%). Two newly matched papers: `B1-P06` and `B1-P10`.

## 2. V6.5 + V6.6 axis match check

| Metric | Value |
|---|---:|
| `VECTOR_AXIS_TITLE_MATCH` figures | **2** (both `B1-P10`) |
| `VECTOR_AXIS_PAGE_FALLBACK` figures | **2** |
| `RASTER_AXIS_TITLE_MATCH` figures | **0** |
| `target_y_axis_side` at figure level | RIGHT 3, LEFT 1 |
| `target_y_axis_side` at series level | RIGHT 63, LEFT 2 |
| Figure match reasons | caption include required 371, positive pattern 18, excluded 41, axis title side 2, vector axis title 2 |

### The eight key recall targets

| Paper | Match reason | Side | Panels | Both-cal series | Physical points | READY | Not-READY blocker |
|---|---|---|---:|---:|---:|---:|---|
| B1-P06 | AXIS_TITLE_SIDE_MATCH | RIGHT | 2 | 10 | 3,204 | **2** | - |
| B1-P07 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P10 | VECTOR_AXIS_TITLE_MATCH | LEFT + RIGHT | 4 | 9 | 3,162 | **3** | - |
| B1-P12 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P13 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P14 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P16 | none | - | 0 | 0 | 0 | 0 | prefilter skip |
| B1-P20 | none | - | 0 | 0 | 0 | 0 | prefilter skip |

Two of the eight were recalled. The other six still produce no Panel at all.

### The four confirmed true negatives

| Paper | `RASTER_AXIS_TITLE_MATCH` false positives | READY |
|---|---:|---:|
| B1-P02 | 0 | 0 |
| B1-P03 | 0 | 0 |
| B1-P04 | 0 | 0 |
| B1-P05 | 0 | 0 |

Red line (0 READY): **PASS**.

Note: on the older 10-paper A-class list the zero-recall condition no longer holds - `B1-P06` and
`B1-P10` are now READY, which is the intended V6.6 recall gain; the red line of this dispatch applies
to the 4 confirmed true negatives above.

## 3. Zero regression and purity

### READY retention

| Baseline | Required | Retained | Result |
|---|---:|---:|---|
| B11/B12 READY Panels | 8 | **6** | **FAIL** |
| B14a `B1-P10` READY Panels | 3 | **3** | PASS |

Lost Panels:
- `B1-P18/MAIN_FIG_P10_04/auto-frame-05`: still in `panel_layout.json`, but 0 series in `digitization.json`
  and absent from the bundle (B11: 2 series / 47 points / READY).
- `B1-P19/MAIN_FIG_P8_05/auto-frame-02`: now `NO_REPORTED_CONDITIONS`
  (`reported_condition_slot_count` 22 -> 0; 11 series / 1,395 points remain).

### New READY Panels (3)

| Paper / Panel | Target side | Series side | Y range | X monotonic | Reported | `cell_configuration` | Plausibility |
|---|---|---|---:|---:|---:|---|---|
| B1-P01 / MAIN_FIG_P4_02 / af11 | RIGHT | **LEFT** | 0.387..29.836 | yes | 14 | UV/Vis | **SUSPECT** - left series in a right-target Panel, Y fits absorbance |
| B1-P06 / MAIN_FIG_P7_06 / af08 | RIGHT | RIGHT | 44.997..101.119 | yes | 20 | CONFLICTING_EVIDENCE | CE-like (0-110) |
| B1-P06 / MAIN_FIG_P7_06 / af09 | RIGHT | RIGHT | 62.451..88.530 | yes | 4 | CONFLICTING_EVIDENCE | CE-like but 2-anchor X fit [1500, 2000] |

### Purity

- **0 flagged series**, **0 fake READY** (all 12 READY Panels have `reported >= 1`).
- **X monotonicity**: 59/59 dual-axis series non-decreasing, 0 violations.
- **2-anchor X calibrations: 11 (B11: 3; 8 new)** - 6 on `B1-P01/af11` with anchors [0, 100],
  1 on `B1-P06/af09` [1500, 2000], 1 on `B1-P09/SI_FIG_P12_14/af05` [0, 20]; the 3 old ones remain in
  `B1-P11/af02`. The 6-series [0, 100] fit is the weakest new calibration.
- `OCR_BELOW_PANEL_FALLBACK`: 0 series, 0 diagnostics; X anchor sources OCR 57, UNRESOLVED 301,
  OCR_AXIS_MARGIN_STRIP 1.
- No `sfd-panel-segmentation-*` directory remains in the output tree or the C: temp root.

### 24 F1 targets

X recovered 9, both axes 2, READY 2 (G1 1, G2 1, G5 0); exact Panel present 22. Unchanged aggregate
from B11, `G2` still 1/10.

## Verdicts

| Criterion | Verdict |
|---|---|
| CE recall (real denominator 16) | **62.5%** (10/16), up from 50% |
| Physical series / points | **58 / 11,130**, up from 33 / 3,803 |
| READY Panel retention (8 required) | **FAIL** (6/8; `B1-P18/af05`, `B1-P19/af02` lost) |
| `B1-P10` 3/3 retention | **PASS** |
| Four true negatives | **PASS** (0 raster matches, 0 READY) |
| New READY plausibility | 2 CE-like, **1 suspect** (`B1-P01/af11`) |
| Purity | 0 flagged, 0 fake READY, X monotonic 59/59, but 11 two-anchor fits |
| 0 failures / retries / skips, no `BrokenProcessPool`, no cleanup error | **PASS** |
| **Overall** | **CONDITIONAL GO** - recall and curve totals rose, but 2 of 8 READY Panels were lost and one new READY is suspect |

## Deliverables

- `B15_SUMMARY.json` - redacted structured evidence.
- `B15_READY_SAMPLE_REDACTED.json` - the 12 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20 + SI 12 PDF hashes and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
