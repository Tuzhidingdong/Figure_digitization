# B14a - V6.5-T2: B1-P10 vector page fallback segmentation retest and contact-sheet OCR probe

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: isolated C: venv, standard editable install (no shim), native scheduler, 1 worker
**Constraints honoured**: no 20-paper rerun, no VLM or `opencode` inference call, sources read-only

Redaction: anonymous IDs, figure file names, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Part 1 - `B1-P10` end-to-end retest (PR #131)

Sample: `B1-P10` only. Main PDF SHA256 matches the dispatch value; SI PDF matches the
manifest/B13a value.

| Metric | Value |
|---|---:|
| Papers | 1 |
| Failed / retried | 0 / 0 |
| Elapsed | 463.5 s |
| Peak RSS | 1,213.5 MiB |
| Temp cleanup | succeeded |

### 1.1 VEC figures and exported source

| Item | B13a (`7dcd710`) | **B14a (`9886cfc`)** |
|---|---|---|
| `VEC_MAIN_P41_01` / `VEC_MAIN_P42_01` | present | **present** |
| `source` in the export | absent | **`VECTOR_AXIS_PAGE_FALLBACK` for both** |
| `target_y_axis_side` | LEFT / RIGHT | LEFT / RIGHT |
| Extra `VEC_*` figures | 0 | **0** |

### 1.2 Sub-panel segmentation

| Figure | B13a Panels | **B14a Panels** |
|---|---:|---:|
| VEC_MAIN_P41_01 | 1 (whole figure) | **2** (`auto-frame-04`, `auto-frame-07`) |
| VEC_MAIN_P42_01 | 1 (whole figure) | **3** (`auto-frame-02`, `auto-frame-05`, `auto-frame-07`) |

### 1.2 Curves and READY

| Figure / Panel | Series | Points | Both-calibrated | Y range | X monotonic | READY | Reported |
|---|---:|---:|---:|---|---:|---|---:|
| VEC_MAIN_P41_01 / auto-frame-07 | 4 | 756 | 2 | 41.449..108.546 | yes | **READY_FOR_CAUSAL_REVIEW** | 4 |
| VEC_MAIN_P42_01 / auto-frame-02 | 3 | 1,059 | 2 | 92.548..95.381 | yes | **READY_FOR_CAUSAL_REVIEW** | 3 |
| VEC_MAIN_P42_01 / auto-frame-07 | 7 | 1,347 | 5 | 6.338..36.616 | yes | **READY_FOR_CAUSAL_REVIEW** | 7 |
| VEC_MAIN_P41_01 / auto-frame-04 | 1 | 0 | 0 | - | - | no | 1 |
| VEC_MAIN_P42_01 / auto-frame-05 | 11 | 0 | 0 | - | - | no | 11 |

- 3 new READY Panels (B13a: 0), 9 both-calibrated series and 3,162 points from the two fallback figures.
- All three Y ranges are CE-like (within 0-110) and all calibrated series are X-monotonic.
- The two non-READY Panels fail with `CURVES_MISSING_OR_UNCALIBRATED`; their series have no X/Y calibration
  status and no numeric points (0), so no calibration error code is recorded - the curves are simply absent.

### 1.4 Temp directory cleanup

No `sfd-panel-segmentation-*` directory remains in the run output tree or in the C: temp root.

---

## Part 2 - scheme C contact-sheet OCR on the 9 Main-only raster sets (180 s breaker)

9 papers, Main images only (`extracted_figures/MAIN`), `min(w, h) >= 120`, at most 12 images per paper
(51 images). Per image `detect_panel_regions(ocr_rows=None)` (<= 8 sub-panels, whole image when not
split), left/right 18% strips at height <= 500, rotated 90/270, tiled on white 2400x2400 sheets with
16 px gaps, exactly **one RapidOCR call per sheet**.

| Paper | Main images | Sub-panels | Sheets = OCR calls | Seconds | Hit figures | Hit sides | Status |
|---|---:|---:|---:|---:|---:|---|---|
| B1-P02 | 7 | 36 | 2 | 42.36 | 0 | - | COMPLETED |
| B1-P03 | 0 | 0 | 0 | 0.01 | 0 | - | COMPLETED |
| B1-P05 | 9 | 45 | 2 | 44.97 | 0 | - | COMPLETED |
| B1-P06 | 6 | 38 | 2 | 35.50 | **1** | **RIGHT** | COMPLETED |
| B1-P07 | 10 | 71 | 2 | 50.80 | 0 | - | COMPLETED |
| B1-P12 | 5 | 21 | 1 | 23.29 | 0 | - | PARTIAL (breaker) |
| B1-P13, B1-P14, B1-P20 | - | - | - | - | - | - | NOT RUN (breaker) |
| **Total** | - | - | **9** | **196.9** | **1** | - | **breaker at 196.9 s** |

- **Circuit breaker: triggered.** Budget 180 s; the loop stopped at 196.9 s because segmentation and the
  last in-flight OCR call cannot be preempted. It was never allowed to grow towards the B11b 70 minutes.
- Scheme C reaches its goal of **2 OCR calls per paper** (2 sheets each for 5-10 Main images), roughly
  25 s per paper including geometry.
- One CE hit: `B1-P06` `MAIN_MAIN_FIG_P7_06.png` sub-panel 7, RIGHT strip at both 90 and 270
  (B11b had only a FULL-image hit for this paper, so the strip localization is new evidence).
- `B1-P02` negative control: 0 hits, as expected.
- `B1-P13` (the other known raster-positive paper) was not reached within the budget, so recall is
  confirmed only for `B1-P06`.

---

## Verdicts

| Criterion | Verdict |
|---|---|
| Part 1: `source = VECTOR_AXIS_PAGE_FALLBACK` preserved | **PASS** |
| Part 1: no extra `VEC_*` false figures | **PASS** (0) |
| Part 1: sub-panel segmentation on the rendered crops | **PASS** (2 and 3 Panels vs 1 in B13a) |
| Part 1: curves / READY | **IMPROVED** (3 READY, 9 dual-axis series, 3,162 points; 2 Panels still uncalibrated) |
| Part 1: temp cleanup | **PASS** (no residual directories) |
| Part 2: 180 s breaker | **triggered at 196.9 s** (5-6 papers covered) |
| Part 2: OCR calls per paper | **PASS** (2 sheets) |
| Part 2: CE localization | **1 hit** (`B1-P06`, RIGHT); `B1-P02` 0; `B1-P13` not reached |
| **Overall** | **GO for PR #131 on B1-P10**; contact-sheet OCR is viable per paper but needs a larger budget for 9 papers |

## Deliverables

- `B14A_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 10 Main + 1 SI PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
