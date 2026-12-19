# B14c - sub-panel left/right strips + pixel-row line crops with RapidOCR Rec-only (9 papers)

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: C: isolated venv (rapidocr 3.10.1, opencv 5.1.0, PyMuPDF, Pillow)
**Constraints honoured**: no 20-paper pipeline rerun, no VLM / `opencode` CLI, no `nemotron` load, sources read-only

Redaction: anonymous IDs, figure file names, counts and timings only (single strings <= 120).
No paper text, caption, axis label text or OCR text is reproduced.

---

## Method

1. Main images only (`extracted_figures/MAIN`), skip SI, skip `min(w, h) < 120`, at most 12 per paper.
   `B1-P03` has no Main figure records, so 10 Main PDF pages were rendered at 150 dpi with PyMuPDF.
2. `detect_panel_regions(image, ocr_rows=None)` (pure geometry, <= 8 sub-panels; whole image when not split).
3. For every sub-panel: `LEFT` and `RIGHT` strips of 20% width, full height, native resolution.
4. Each strip is rotated 90 and 270, then Otsu-binarized and cut by row projection into compact
   single-line horizontal text bands (column-trimmed, 5 px padding, bands under 8 px or with fewer than
   30 ink pixels dropped).
5. Every band is read once with `RapidOCR(use_det=False, use_cls=False, use_rec=True,
   intra_op_num_threads=4)` and matched against the profile patterns
   (`coulombic efficiency`, `CE (%)`, `CE %`; no bare `%`, no bare `CE`).
6. 180 s hard circuit breaker.

## Per-paper results

Mean Rec-only recognition over the whole run: **19.9 ms** (1,846 calls).

| Paper | Main images | Sub-panels | Non-empty line crops | Rec-only calls | Seconds | Hit figures | Hit sides | Status |
|---|---:|---:|---:|---:|---:|---:|---|---|
| B1-P02 (negative control) | 7 | 36 | 230 | 230 | 20.14 | 0 | - | COMPLETED |
| B1-P03 | 10 (rendered pages) | 10 | 38 | 38 | 27.51 | 0 | - | COMPLETED |
| B1-P05 | 9 | 45 | 244 | 244 | 17.33 | 0 | - | COMPLETED |
| B1-P06 | 6 | 38 | 262 | 262 | 14.27 | **1** | **RIGHT** | COMPLETED |
| B1-P07 | 10 | 71 | 402 | 402 | 27.44 | 0 | - | COMPLETED |
| B1-P12 | 5 | 21 | 178 | 178 | 9.33 | **1** | **RIGHT** | COMPLETED |
| B1-P13 | 6 | 37 | 214 | 214 | 8.60 | 0 | - | COMPLETED |
| B1-P14 | 4 | 27 | 172 | 172 | 12.80 | 0 | - | COMPLETED |
| B1-P20 | 4 | 13 | 106 | 106 | 4.59 | **1** | **RIGHT** | COMPLETED |
| **Total** | **61** | **297** | **1,846** | **1,846** | **142.03** | **3 papers** | RIGHT | - |

- **180 s breaker: not triggered** (142.0 s, 9/9 papers completed, 0 uncompleted).
- **CE localization: 3/9 papers** (`B1-P06`, `B1-P12`, `B1-P20`), all on the RIGHT side.
- **`B1-P02` negative control: 0 false positives.**
- Every cropped band was non-empty by construction (blank rows were filtered before counting), and the
  Rec-only recognizer returned text for all 1,846 calls without an exception.
- The per-paper split of the recognition time was not recorded separately; the global measured mean is
  19.9 ms per call and the per-paper "Seconds" column includes segmentation.

## Comparison with the earlier strip probes

| Scheme | Calls | Budget used | Hit papers | Notes |
|---|---:|---:|---:|---|
| B13b M1 (single strips, det+rec) | 66 | 300 s breaker hit | 0 | ~4.5 s per call |
| B13b M2 (sub-panel strips, det+rec) | 69 | 300 s breaker hit | 0 | one paper only |
| B14a scheme C (contact sheets) | 9 | 180 s breaker hit | 1 (`B1-P06`) | 2 calls per paper |
| **B14c (row crops + Rec-only)** | **1,846** | **142 s, no breaker** | **3** | **19.9 ms per call** |

The Rec-only path is two orders of magnitude cheaper per crop than full detection+recognition, so the
whole 9-paper set fits in the budget with fine-grained row crops.

## Verdicts

| Criterion | Verdict |
|---|---|
| 180 s breaker | not triggered (142.0 s) |
| Rec-only cost | **19.9 ms** per recognition |
| CE hits | **3/9 papers**, all RIGHT |
| Negative control `B1-P02` | 0 false positives |
| **Overall** | **GO** for this probe design - it fits the budget and localizes CE to the RIGHT strip |

## Deliverables

- `B14C_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 9 Main PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Worktree at the locked SHA: `9886cfcc88c60c495e2e3faa63e920feaffa6eab`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
