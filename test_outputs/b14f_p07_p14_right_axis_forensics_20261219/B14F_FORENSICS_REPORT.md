# B14f - right-axis forensics for B1-P07 and B1-P14

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: C: isolated venv (rapidocr 3.10.1, opencv 5.1.0, PyMuPDF, Pillow)
**Constraints honoured**: only `B1-P07` and `B1-P14`, no SI, no pipeline rerun, no VLM / `opencode` CLI

Redaction: anonymous IDs, figure file names and short OCR tokens only (each token <= 40 characters;
long text is never stored).

---

## Method

- Main images of the two papers (`B1-P07` 10, `B1-P14` 4), geometric sub-panels via
  `detect_panel_regions(ocr_rows=None)`.
- Right bands per sub-panel: **A** = 10% inside .. 32% outside, **B_WIDE** = 10% inside .. 48% outside,
  plus **B_EDGE** = the image's rightmost 15%.
- Colour-ink binarization, 44 px line upscaling, RapidOCR Rec-only (4 threads), strips rotated 90/270.
- 60 s hard breaker.

## Primary results

| Paper | Main images | Sub-panels | Rec calls | Seconds | CE-like short strings |
|---|---:|---:|---:|---:|---:|
| B1-P14 | 4 | 27 | 254 | 15.88 | 2 (A and B_WIDE, same text) |
| B1-P07 | 10 | 71 | 602 | 32.54 | **0** |
| **Total** | **14** | **98** | **856** | **48.45** | **2** |

Breaker: **not triggered** (48.45 s of 60 s).

### B1-P14 - the `efficien` fragment

| Figure | Sub-panel | Group | Angle | Exact short OCR string |
|---|---:|---|---:|---|
| MAIN_MAIN_FIG_P15_04.png | 4 | A | 270 | `ulombic efficiency (%)` |
| MAIN_MAIN_FIG_P15_04.png | 4 | B_WIDE | 270 | `ulombic efficiency (%)` |

**Diagnosis: cut-off prefix, not a spelling error.** The word `efficiency` is complete; the leading
`Co` of `Coulombic` is missing because the strip's inner edge clips the start of the horizontal axis
title (the same result in both band widths confirms it is a clipping boundary, not a recognition slip).

### B1-P07 - searches in both groups

No rotated strip (A, B_WIDE or B_EDGE, 90 or 270) produced a short string containing `%`, `eff`,
`coul` or a standalone `CE` token: **0 entries out of 602 calls**.

Supplementary upright (0 degree) reading of the same right bands (separate invocation, 592 calls,
29.89 s, completed) produced only these CE-ish tokens:

| Figure | Sub-panel | Group | Exact short OCR string |
|---|---:|---|---|
| MAIN_MAIN_FIG_P5_02.png | 1 | B_EDGE | `as (%)` |
| MAIN_MAIN_FIG_P5_02.png | 2 | A | `as (%)` |
| MAIN_MAIN_FIG_P5_02.png | 2 | B_WIDE | `as (%)` |
| MAIN_MAIN_FIG_P5_02.png | 2 | B_EDGE | `as (%)` |
| MAIN_MAIN_FIG_P10_03.png | 2 | A | `59.2%` |
| MAIN_MAIN_FIG_P10_03.png | 2 | B_WIDE | `59.2%20.` |
| MAIN_MAIN_FIG_P15_06.png | 7 | B_WIDE | `SDBS-1:85%` |
| MAIN_MAIN_FIG_P15_06.png | 7 | B_WIDE | `CTAB-1:55%` |

**Diagnosis: horizontal layout with partial clipping, not glyph confusion.** No `coulomb` or
`efficiency` token appears upright either; the recurring `as (%)` is a tail fragment of a longer
horizontal string whose beginning lies left of the scanned band, and the other entries are tick or
legend values. The CE wording is horizontal, so the 90/270 rotated reader is structurally blind to it.

## Timing

| Invocation | Seconds | Breaker |
|---|---:|---|
| Primary A/B/B_EDGE rotated probe | 48.45 | not triggered |
| Supplementary upright probe | 29.89 | not triggered |

## Verdicts

| Criterion | Verdict |
|---|---|
| B1-P14 fragment cause | **CUT_OFF_PREFIX** (`ulombic efficiency (%)`, no `Co`) |
| B1-P07 cause | **HORIZONTAL_LAYOUT + partial clipping** (0 rotated entries; upright tails only) |
| Glyph misrecognition | not supported by any entry |
| 60 s breaker | respected in both invocations |

## Deliverables

- `B14F_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 2 Main PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Worktree at the locked SHA: `9886cfcc88c60c495e2e3faa63e920feaffa6eab`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
