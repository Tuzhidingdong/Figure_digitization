# B14e - remaining-6-papers probe: color-ink binarization, embedded fallback, full SI, pair matching

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: C: isolated venv (rapidocr 3.10.1, opencv 5.1.0, doclayout-yolo cached weights, PyMuPDF, Pillow)
**Constraints honoured**: no 20-paper pipeline rerun, no VLM / `opencode` CLI call, sources read-only

Redaction: anonymous IDs, figure file names, counts and timings only (single strings <= 120).
No paper text, caption, axis label text or OCR text is reproduced.

---

## Method

Cross-boundary strips (10% inside to 32% outside each sub-panel edge), 44 px line upscaling,
adjacent-pair matching and RapidOCR Rec-only (4 threads) as in B14d, with three upgrades:

1. **Colour-ink binarization**: `ink = np.max(255 - rgb, axis=2) > 40` replaces grayscale Otsu, so coloured
   secondary Y-axis titles are not broken into fragments; the row-projection noise floor is kept.
2. **Embedded-image fallback**: if a paper has no Main figure records, DocLayout-YOLO is tried first; if it
   returns 0 regions, embedded bitmaps are extracted with `page.get_images(full=True)` and filtered to
   `width >= 200 and height >= 200`.
3. **Full SI supplement** for zero-hit papers: SI PDF embedded images (all, no cap), or - for a `.zip` SI -
   read-only extraction to a temp directory, scan of `.png/.jpg/.gif/.webp`, then deletion of the temp directory.

Strict patterns: `coulombic efficiency`, `CE (%)`, `CE %` (no bare `%`, no bare `CE`).
240 s hard breaker.

## Per-paper results

`ms/call` is not instrumented separately here; the pure Rec-only cost measured for this engine
configuration in B14c was 19.9 ms per call.

| Paper | Image source | Images | Sub-panels | Rec calls | Seconds | Main hits (side) | SI scan (hits) | Near `coulomb`/`efficien`/`faradaic` |
|---|---|---:|---:|---:|---:|---|---|---|
| B1-P02 (negative control) | EXTRACTED_FIGURES | 7 | 36 | 226 | 18.64 | 0 | SI PDF, 23 images, 286 calls, 11.29 s (**0**) | 0 / 0 / 0 |
| B1-P03 | NO_USABLE_IMAGES (YOLO 0, embedded 0) | 0 | 0 | 0 | 29.90 | 0 | no SI | 0 / 0 / 0 |
| B1-P04 | EXTRACTED_FIGURES | 5 | 29 | 186 | 8.24 | 0 | no SI | 0 / 0 / 0 |
| B1-P05 | EXTRACTED_FIGURES | 9 | 45 | 244 | 17.56 | 0 | SI PDF, 12 images, 256 calls, 8.08 s (**0**) | 0 / 0 / 0 |
| B1-P07 | EXTRACTED_FIGURES | 10 | 71 | 456 | 29.00 | 0 | SI zip, 21 images, 460 calls, 37.16 s (**0**), temp cleaned | 0 / 0 / 0 |
| B1-P14 | EXTRACTED_FIGURES | 4 | 27 | 186 | 14.16 | 0 | no SI | 0 / 1 / 0 |
| B1-P16 | EXTRACTED_FIGURES | 5 | 36 | 184 | 7.28 | **1 (LEFT)** | SI PDF not scanned (Main hit) | 1 / 1 / 0 |
| **Total** | - | **40** | **244** | **1,482 Main + 1,002 SI = 2,484** | **182.34** | **1 paper** | - | - |

- **240 s breaker: not triggered** (182.34 s; all 7 papers completed).
- **CE localization: 1/7 papers** (`B1-P16`, LEFT). Both a single line and an adjacent pair matched there:
  **1 single hit + 1 pair hit**. All other papers: 0 pair hits.
- **`B1-P02` negative control: 0 false positives** in Main and SI.
- **`B1-P03`**: DocLayout-YOLO found 0 figure regions and the Main PDF contains **0 embedded images**
  (verified with PyMuPDF `get_images`), so no Main image exists to scan. This is a property of the file.
- **SI supplement**: all 3 zero-hit SI-bearing papers were fully scanned (P02, P05, P07); the zip
  temp directory was removed after the scan. `B1-P14` has no SI and `B1-P16` had a Main hit.

## Verdicts

| Criterion | Verdict |
|---|---|
| Colour-ink binarization | executed |
| Embedded-image fallback | ran; `B1-P03` has 0 embedded images |
| SI full scan incl. zip | PASS (P02, P05, P07), zip temp cleaned |
| Pair matching | 1 pair hit (`B1-P16`) |
| Main CE recall | **1/7 papers** |
| `B1-P02` negative control | 0 false positives |
| 240 s breaker | not triggered |
| **Overall** | **CONDITIONAL GO** - the generic SI/zip path works; Main CE recall remains low |

## Deliverables

- `B14E_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 7 Main + 3 SI PDF hashes, the `B1-P07` SI zip hash and the report hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Worktree at the locked SHA: `9886cfcc88c60c495e2e3faa63e920feaffa6eab`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
