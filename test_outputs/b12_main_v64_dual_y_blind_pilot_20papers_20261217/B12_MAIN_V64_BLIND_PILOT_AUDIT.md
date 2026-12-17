# B12 - main V6.4 blind pilot (20 papers): vector dual-Y axis override acceptance

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `783b0836e4e20b7063d787672a33d42efeff31ba` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: the same 20 blind papers `B1-P01..B1-P20`, copied into a fresh input directory; Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11 `EVIDENCE_SHA256.txt`
**Environment**: isolated C: venv, standard `pip install -e ".[pdf,images,ocr,layout-yolo]"` (no shim)
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Run

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 12 / 8 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Elapsed | **4,038.8 s** (201.9 s per paper) |
| Peak RSS | **1,520.9 MiB** |
| B11 comparison | 3,926.3 s / 1,429.4 MiB (+112.5 s, +91.5 MiB) |

## A. Global funnel B1 -> B6 -> B9 -> B10 -> B11 -> B12

| Metric | B1 | B6 | B9 | B10 | B11 | **B12 (V6.4)** |
|---|---:|---:|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | 8 | 8 | **8** |
| Physical-curve papers | 1 | 4 | 4 | 5 | 5 | **5** |
| READY papers | 1 | 4 | 4 | 4 | 5 | **5** |
| READY panels | 2 | 5 | 7 | 7 | 8 | **8** |
| Physical series | 13 | 29 | 32 | 39 | 33 | **33** |
| Physical points | 531 | 2,899 | 3,697 | 4,039 | 3,803 | **3,803** |
| SI X-calibrated series | - | 18 | 22 | 22 | 23 | **23** |
| SI both-axis series | - | 6 | 10 | 10 | 11 | **11** |
| SI READY panels | - | 1 | 3 | 3 | 4 | **4** |
| Flagged series | 0 | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | 0 | **0** |

The B12 funnel is identical to B11 in every metric: no gain, no loss.

## B. V6.4 vector dual-Y axis override (core acceptance)

### B.1 The six vector targets

`vector_axis_scan_used` was exercised, but no CE axis title ever reached `match_target_figure` with a vector hint.

| Paper | SI PDF | Prefilter status | Vector scan figures | `VECTOR_AXIS_TITLE_MATCH` | `target_y_axis_side` | Panels | Dual-axis series / points | READY |
|---|---|:--|---:|---:|---|---:|---:|---|
| B1-P05 | yes | DEFERRED | 36 / 36 | **0** | none | 0 | 0 / 0 | no |
| B1-P07 | no | SKIPPED_OUT_OF_PROFILE_SCOPE (10 figures) | 10 / 10 | **0** | none | 0 | 0 / 0 | no |
| B1-P10 | yes | DEFERRED | 30 / 30 | **0** | none | 0 | 0 / 0 | no |
| B1-P12 | no | SKIPPED_OUT_OF_PROFILE_SCOPE (7 figures) | 7 / 7 | **0** | none | 0 | 0 / 0 | no |
| B1-P14 | no | SKIPPED_OUT_OF_PROFILE_SCOPE (4 figures) | 4 / 4 | **0** | none | 0 | 0 / 0 | no |
| B1-P20 | no | SKIPPED_OUT_OF_PROFILE_SCOPE (4 figures) | 4 / 4 | **0** | none | 0 | 0 / 0 | no |

- All six were released without error (0 failed); the four papers without an SI PDF (`B1-P07/P12/P14/P20`) pass the scheduler without an SI-related failure.
- `vector_axis_scan_used = true` is recorded in `figure_inventory.json` for every figure of the deferred papers
  (`B1-P05` 36, `B1-P10` 30, `B1-P02` 32, `B1-P06` 21, `B1-P13` 40), so the scan itself runs.
- `target_y_axis_side` never appears - neither in the prefilter audit nor in any series metadata of the 20 bundles.

### B.2 Exact blocker per paper

Direct page-coverage diagnostics (vector CE titles vs inventory figure records, Main PDF):

| Paper | CE title pages | CE pages without a figure record | CE hints inside the figure bbox |
|---|---|---|---:|
| B1-P05 | 3, 10, 13 | 3, 13 | **0** |
| B1-P07 | 15, 19 | none | **0** |
| B1-P10 | 41, 42 | 41, 42 | **0** |
| B1-P12 | 1, 2, 3, 8, 12, 13, 15 | 1, 2, 3, 8, 13, 15 | **0** |
| B1-P14 | 1, 5, 8, 13, 15 | 1, 5, 8, 13 | **0** |
| B1-P20 | 1, 3, 5 | 1, 3 | **0** |
| B1-P02 | none | none | **0** |

Two stacked causes, in order:
1. **Page-coverage gap**: the figure inventory has no record on the pages that carry CE plots (5 of 6 papers).
2. **bbox filter**: even on a CE page that has a figure record, the CE axis title centre lies outside the figure bbox expanded by 24 pt, so `_profile_vector_axis_hints` returns no CE hint. `match_target_figure` then keeps its caption-based reason (`CAPTION_INCLUDE_PATTERN_REQUIRED` or `EXCLUDED_BY_PROFILE_PATTERN`) and never reaches `VECTOR_AXIS_TITLE_MATCH`.

Neither the PDF path nor the page number is missing: both resolve for every scanned figure.

### B.3 The other four A-class papers

| Paper | Prefilter | Vector matches | Panels | READY | Note |
|---|---|---:|---:|---|---|
| B1-P02 | DEFERRED | 0 | 0 | no | no CE vector title at all - true negative, consistent with B11b |
| B1-P03 | SKIPPED (0 figures) | 0 | 0 | no | raster CE text only (B11b R-OCR); invisible to the vector layer |
| B1-P06 | DEFERRED | 0 | 0 | no | raster CE text only (B11b R-OCR, FULL) |
| B1-P13 | DEFERRED | 0 | 0 | no | raster CE text only (B11b R-OCR) |

### B.4 Global vector statistics

| Metric | Value |
|---|---:|
| Total `VECTOR_AXIS_TITLE_MATCH` figures | **0** |
| `target_y_axis_side` distribution | **{}** (none) |
| Figures with `vector_axis_scan_used` in deferred papers | 159 / 159 |
| Total run time | 4,038.8 s (B11 3,926.3 s, +2.9%) |
| Per-paper mean | 201.9 s (B11 196.3 s) |

## C. Zero regression and purity

- **B11's 8 READY Panels: 8/8 retained** (same paper/figure/Panel IDs; no new READY Panel).
- **A-class non-CE papers: 10/10 zero READY**.
- **0 flagged series**, **0 fake READY** (all 8 READY Panels have `reported >= 1`).
- **X monotonicity**: 31/31 dual-axis series non-decreasing, 0 violations.
- **2-anchor fits**: 3 series in `B1-P11/auto-frame-02` share anchors 40 and 200 - unchanged from B11, no new fit.
- `OCR_BELOW_PANEL_FALLBACK`: 0 series, 0 diagnostics (unchanged); X anchor sources UNRESOLVED 137 / OCR 24.
- 24 F1 targets: X 9, both 2, READY 2 (unchanged from B11).

### READY plausibility (no new READY Panel; the 8 retained ones)

| Paper | Figure | Panel | Series Y side | Target side | X range | Y range | `cell_configuration` | Reported slots |
|---|---|---|---|---|---:|---|---|---:|
| B1-P01 | MAIN_FIG_P5_03 | auto-frame-01 | LEFT | none | 545.896..783.744 | 10.232..76.355 | NOT_REPORTED | 3 |
| B1-P09 | SI_FIG_P13_15 | auto-frame-01 | LEFT | none | 72.189..381.227 | 95.581..98.372 | CONFLICTING_EVIDENCE | 4 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-02 | LEFT | none | 153.423..407.871 | 41.359..97.282 | NOT_REPORTED | 8 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-03 | RIGHT | none | 16.775..2192.882 | 0.13..97.216 | NOT_REPORTED | 10 |
| B1-P11 | SI_FIG_P19_18 | auto-single-frame | LEFT | none | 1.886..1000.522 | 10.055..90.163 | REPORTED | 2 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-03 | LEFT | none | 252.767..1388.971 | 25.474..108.0 | REPORTED | 24 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-05 | LEFT | none | 1108.097..1440.411 | 2.069..37.011 | REPORTED | 7 |
| B1-P19 | MAIN_FIG_P8_05 | auto-frame-02 | LEFT | none | 150.286..1179.135 | 24.497..103.012 | CONFLICTING_EVIDENCE | 22 |

All Y ranges are inside the CE-like 0-110 scale; none looks like a left-axis voltage (-1..2 V) or capacity (mAh) curve,
and all 8 Panels are X-monotonic. No Y-axis unit is recorded (`y_axis_units` empty), so the check is range-based.

## Verdicts

| Criterion | Verdict |
|---|---|
| A. Funnel | **unchanged vs B11** (no gain, no loss) |
| B. V6.4 vector dual-Y activation | **FAIL** - 0 matches, 0 `target_y_axis_side`, 0 rescued Panels in 6/6 targets |
| C. Zero regression / purity | **PASS** - 8/8 READY retained, 0 fake READY, 0 flagged, 31/31 X-monotonic |
| **Overall** | **NO-GO** for the V6.4 vector dual-Y activation; the extraction pipeline itself is regression-clean |

### Recommended next step for V6.4

Feed the vector scan from a page-level text inventory instead of the tight figure bbox (or expand the region to the
page margins), and create figure records for the CE pages that currently have none. Both changes are upstream of
`match_target_figure`; without them the axis-title override cannot fire regardless of the profile patterns.

## Deliverables

- `B12_SUMMARY.json` - redacted structured evidence (max string 92).
- `B12_READY_SAMPLE_REDACTED.json` - the 8 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20/20 + SI 12/12 PDF hashes and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
