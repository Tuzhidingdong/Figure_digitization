# B14d - structure-aware OCR v2 probe: cross-boundary strips, 44 px lines, adjacent pair matching (6 papers)

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: C: isolated venv (rapidocr 3.10.1, opencv 5.1.0, doclayout-yolo cached weights, PyMuPDF, Pillow)
**Constraints honoured**: no 20-paper pipeline rerun, no VLM / `opencode` CLI call, sources read-only

Redaction: anonymous IDs, figure file names, counts and timings only (single strings <= 120).
No paper text, caption, axis label text or OCR text is reproduced.

---

## Method

- Main images from `extracted_figures/MAIN` (skip SI and `min(w, h) < 120`, at most 12 per paper).
- `B1-P03` has no Main figure records, so `DocLayoutYoloPyMuPdfBackend(dpi=200)` was run on its Main PDF
  first and its figure regions were used (the whole page was never fed to panel segmentation).
- `detect_panel_regions(image, ocr_rows=None)` (pure geometry, <= 8 sub-panels, whole image when not split).
- Cross-boundary strips per sub-panel: `LEFT` = 10% inside to 32% outside the left edge,
  `RIGHT` = 10% inside to 32% outside the right edge, native resolution, full height.
- Strips rotated 90/270, Otsu-binarized, cut by row projection into compact single-line bands
  (column-trimmed, 5 px padding); bands under 40 px high are bicubic-upscaled to **44 px** with a
  5 px white border.
- Every band is read once with `RapidOCR(use_det=False, use_cls=False, use_rec=True,
  intra_op_num_threads=4)` and the strict profile patterns (`coulombic efficiency`, `CE (%)`, `CE %`)
  are applied to each line **and to each adjacent pair** `line[i] + " " + line[i+1]`.
- 180 s hard breaker. SI supplement only for zero-hit papers with an SI PDF, after all Main scans.

## Per-paper results

`ms/call` is the per-paper upper bound `1000 * seconds / rec_calls` (it includes segmentation); the pure
Rec-only recognition measured for the same engine configuration in B14c was 19.9 ms.

| Paper | Main images | Sub-panels | Line crops | Rec calls | ms/call (upper) | Seconds | Hit figures | Hit sides | Single / Pair hits | SI supplement | Near fragments (`coulomb` / `efficien` / `faradaic`) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| B1-P02 (negative control) | 7 | 36 | 252 | 252 | 72.5 | 18.28 | 0 | - | 0 / 0 | 12 images, 246 calls, 49.49 s, 0 hits | 0 / 0 / 0 |
| B1-P03 | 0 | 0 | 0 | 0 | - | 32.49 | 0 | - | 0 / 0 | no SI PDF | 0 / 0 / 0 |
| B1-P05 | 9 | 45 | 266 | 266 | 67.6 | 17.97 | 0 | - | 0 / 0 | 12 images, 162 calls, 8.93 s, PARTIAL | 0 / 0 / 0 |
| B1-P07 | 10 | 71 | 476 | 476 | 63.9 | 30.41 | 0 | - | 0 / 0 | no SI PDF | 0 / 0 / 0 |
| B1-P13 | 6 | 37 | 206 | 206 | 46.7 | 9.61 | **1** | **RIGHT** | **1 / 0** | skipped (Main hit) | 1 / 1 / 0 |
| B1-P14 | 4 | 27 | 212 | 212 | 63.2 | 13.39 | 0 | - | 0 / 0 | no SI PDF | 0 / 1 / 0 |
| **Total** | **36** | **216** | **1,412** | **1,412** | - | **180.6** (with SI) | **1 paper** | RIGHT | **1 / 0** | - | - |

Additional counters: 682 of the 1,412 Main line crops were upscaled to 44 px; total Rec-only calls
including the SI supplement: **1,820**.

### B1-P03 layout fallback

`DocLayoutYoloPyMuPdfBackend` was loaded and run on all Main pages (32.5 s including model load).
It detected only titles and plain text - **0 figure regions** - so 0 Main images were scanned.
This is a real property of that Main PDF, not a filter artifact.

### Breaker

The `breaker` field in the result JSON is **not** set, but the 180 s budget was in fact exhausted
during the SI supplement scan of `B1-P05` (that scan is marked `PARTIAL_CIRCUIT_BREAKER` at 180.6 s).
No paper that still needed work remained afterwards: `B1-P13` already had a Main hit and the other
SI-bearing papers were done.

### Negative control

`B1-P02`: **0 false positives** in both the Main scan (252 calls) and the SI scan (246 calls).

### Pair matching

**0 pair hits** - the only hit (`B1-P13`, RIGHT) came from a single line, so adjacent-line
concatenation added nothing on this set.

## Verdicts

| Criterion | Verdict |
|---|---|
| Cross-boundary strips + 44 px upscaling | executed (682 upscaled lines) |
| Main CE hits | **1/6 papers** (`B1-P13`, RIGHT) |
| Single vs pair matching | 1 vs 0 |
| SI supplement | 2 scans (P02 complete, P05 partial), 0 hits |
| Near-miss diagnosis | `B1-P14` has one `efficien` fragment without `coulomb`; all other 0-hit papers have none |
| `B1-P02` negative control | 0 false positives |
| **Overall** | **CONDITIONAL GO** - the v2 cropping runs in budget, but CE recall remains low |

## Deliverables

- `B14D_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 6 Main + 3 SI PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Worktree at the locked SHA: `9886cfcc88c60c495e2e3faa63e920feaffa6eab`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
