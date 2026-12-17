# B13a - V6.5-T1 vector axis page fallback: 2-paper smoke

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `7dcd7104a3460c6c9718b8d4ad9211aff33d12d2` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: isolated C: venv, standard editable install (no shim), native scheduler, 1 worker
**Parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none` (same as B12, no VLM)

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

## Sample lock

| Paper | Role | Main PDF SHA256 | SI |
|---|---|---|---|
| B1-P10 | positive | matches the dispatch value | present, matches the manifest |
| B1-P07 | negative control | matches the dispatch value | absent as expected |

## Run

| Metric | Value |
|---|---:|
| Papers | 2 |
| Completed / completed with review | 1 / 1 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Workers | 1 |
| Elapsed | **278.8 s** (139.4 s per paper) |
| Peak RSS | **1,208.9 MiB** |
| Read-only cleanup | succeeded |

## 1. B1-P10 positive case

### 1.1 Fallback figures

| Item | VEC_MAIN_P41_01 | VEC_MAIN_P42_01 |
|---|---|---|
| Page | 41 | 42 |
| `target_y_axis_side` | **LEFT** | **RIGHT** |
| `profile_match_reason` | **VECTOR_AXIS_TITLE_MATCH** | **VECTOR_AXIS_TITLE_MATCH** |
| `vector_axis_scan_used` | true | true |
| `profile_layout_decision` | DETERMINISTIC_PROFILE_MATCH | DETERMINISTIC_PROFILE_MATCH |
| Extra `VEC_*` figures in the paper | 0 | 0 |

Both expected IDs exist and no other `VEC_*` figure was created - no horizontal body text was
mistaken for an axis page. The internal `source` value is **not preserved in the exported
artifacts** (the string `VECTOR_AXIS_PAGE_FALLBACK` appears in no output file), but the IDs, page
numbers, page-region bbox and axis hints match the fallback constructor.

### 1.2 Saved crop via PDF page render

| Item | VEC_MAIN_P41_01 | VEC_MAIN_P42_01 |
|---|---|---|
| Evidence image | `evidence/VEC_MAIN_P41_01_1.png` | `evidence/VEC_MAIN_P42_01_1.png` |
| Size (bytes) | 152,181 | 158,839 |
| `evidence_image_path` in panel layout | present | present |
| `bbox_provenance` | FIGURE_BBOX_FALLBACK | FIGURE_BBOX_FALLBACK |
| `NO_SAVED_PANEL_IMAGE` | **no** | **no** |

### 1.3 Downstream output

| Item | VEC_MAIN_P41_01 | VEC_MAIN_P42_01 |
|---|---:|---:|
| Panels cut | 1 (whole figure, not segmented) | 1 (whole figure, not segmented) |
| Series | 1 | 1 |
| Dual-axis physical series / points | **0 / 0** | **0 / 0** |
| READY | no | no |
| Readiness | NOT_READY_UNCALIBRATED_CURVES | NOT_READY_PROFILE_PANEL_GATE |
| Readiness reasons | CURVES_MISSING_OR_UNCALIBRATED | NON_TARGET_PANEL_AXIS_MISMATCH, CURVES_MISSING_OR_UNCALIBRATED |
| Reported condition slots | 1 | 1 |

Exact calibration failure codes:
- **X**: `INSUFFICIENT_NUMERIC_ANCHORS` (`ValueError: At least two numeric anchors are required for linear calibration`), 0 anchors, `axis_text_evidence = null`.
- **Y**: `INSUFFICIENT_NUMERIC_ANCHORS`, 0 anchors.
- `series_axis_assignment = UNRESOLVED` (no side available) - this is the P42 `NON_TARGET_PANEL_AXIS_MISMATCH` gate: the figure targets the RIGHT axis but no Y axis could be assigned.
- OCR itself succeeded on the rendered crop (163 and 63 records), so the failure is anchor selection, not missing pixels.

## 2. B1-P07 negative control

| Item | Value |
|---|---:|
| `VEC_*` fallback figures | **0** |
| Prefilter status | SKIPPED_OUT_OF_PROFILE_SCOPE |
| Inventory figures skipped | 10 |
| Horizontal CE vector lines (B11b probe) | 7 |
| False-positive fallback figures | **0** |
| SI error | none (no SI PDF) |

The fallback only considers **rotated** text lines, so the 7 horizontal CE lines are ineligible by
construction; the run confirms zero false positives.

## 3. Runtime and purity

- 278.8 s, 1,208.9 MiB peak RSS, 0 failed, 0 retried, 0 `BrokenProcessPool`, no read-only cleanup error.
- **No new READY Panel** in this smoke (the two fallback figures are both not READY), so there is no
  new Y-range or X-monotonicity claim to audit.

## Verdicts

| Criterion | Verdict |
|---|---|
| `VEC_MAIN_P41_01` / `VEC_MAIN_P42_01` created with LEFT / RIGHT | **PASS** |
| Saved crop through the PDF page render fallback | **PASS** for both |
| Downstream dual-axis series / points / READY | **FAIL** (0 / 0 / 0; X and Y `INSUFFICIENT_NUMERIC_ANCHORS`) |
| Negative control B1-P07 | **PASS** (0 `VEC_*`) |
| **Overall** | **CONDITIONAL GO** - page fallback and side targeting work; curve calibration on the fallback Panels is still empty |

## Deliverables

- `B13A_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - B1-P10 / B1-P07 Main PDF hashes, B1-P10 SI hash and report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
