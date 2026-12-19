# B14b - structure-aware OCR probe: Nemotron Graphic Elements + RapidOCR Rec-only

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `9886cfcc88c60c495e2e3faa63e920feaffa6eab` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Environment**: C: isolated venv (torch 2.15.0+cpu, onnxruntime 1.32.0, rapidocr 3.10.1), model cached under the C: temp area
**Constraints honoured**: no 20-paper pipeline rerun, no VLM / `opencode` CLI call, sources read-only

Redaction: anonymous IDs, figure file names, class names, counts and timings only (single strings <= 120).
No paper text, caption, axis label text or OCR text is reproduced.

---

## Stage 0 - Windows CPU feasibility gate (PASS)

| Item | Value |
|---|---|
| Model | `nvidia/nemotron-graphic-elements-v1` (YOLOX, 5.4e7 parameters) |
| Runtime | PyTorch **2.15.0+cpu**, `torch.cuda.is_available() = False` |
| Device selected | `cpu` |
| Model load | 1.1 s |
| Single-image inference | **2,659.5 ms / 2,618.3 ms** (two runs, 1024x1024 input) |
| Peak working set | **1,032.1 MiB** |

No GPU, TensorRT or MSVC build was required: the official package is pure PyTorch and runs on Windows CPU.

## Stage 1 - 9-paper probe (300 s breaker)

Main images from `extracted_figures/MAIN` (skip SI, skip `min(w, h) < 120`, at most 12 per paper).
`B1-P03` has no Main figure records, so its Main PDF was opened with PyMuPDF: no usable embedded
images were found and 10 pages were rendered at 150 dpi instead (recorded as `PDF_RENDERED_PAGES`).

| Paper | Main images | Method | `y_title` | `x_title` | `xlabel` | `ylabel` | Rec-only calls | Seconds | Hit figures | Hit sides |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| B1-P02 | 7 | EXTRACTED_FIGURES | 16 | 17 | 119 | 102 | 32 | 19.67 | 0 | - |
| B1-P03 | 10 | PDF_RENDERED_PAGES | 0 | 2 | 1 | 1 | 0 | 29.18 | 0 | - |
| B1-P05 | 9 | EXTRACTED_FIGURES | 10 | 11 | 92 | 90 | 19 | 25.67 | 0 | - |
| B1-P06 | 6 | EXTRACTED_FIGURES | 7 | 11 | 89 | 63 | 14 | 17.54 | 0 | - |
| B1-P07 | 10 | EXTRACTED_FIGURES | 10 | 4 | 103 | 95 | 19 | 28.52 | 0 | - |
| B1-P12 | 5 | EXTRACTED_FIGURES | 11 | 17 | 88 | 60 | 20 | 15.87 | 0 | - |
| B1-P13 | 6 | EXTRACTED_FIGURES | 11 | 11 | 67 | 60 | 22 | 18.07 | 0 | - |
| B1-P14 | 4 | EXTRACTED_FIGURES | 11 | 16 | 82 | 102 | 22 | 11.28 | 0 | - |
| B1-P20 | 4 | EXTRACTED_FIGURES | 7 | 11 | 80 | 58 | 14 | 11.06 | 0 | - |
| **Total** | **61** | - | **83** | **100** | **721** | **631** | **162** | **178.0** | **0** | - |

- **300 s breaker: not triggered** (178.0 s used, 9/9 papers completed, 0 uncompleted).
- **Rec-only cost: 21.8 ms per recognition** over 162 calls
  (`use_det=False`, `use_cls=False`, `use_rec=True`, `intra_op_num_threads=4`).
- Strict matching used exactly the profile patterns: `coulombic efficiency`, `CE (%)`, `CE %`
  (no bare `%` and no bare `CE`; `faradaic efficiency` is not in the profile).
- **CE axis hits: 0 in 9 papers**, so no LEFT/RIGHT side was recorded.
  `B1-P02` negative control: **0 false positives**.

### Why zero hits - Rec-only yield diagnostic (`B1-P06`, counts only)

| Metric | Value |
|---|---:|
| `y_title` boxes | 7 (all vertical) |
| Rec-only calls | 14 |
| Non-empty recognized texts | **14 / 14** |
| Texts containing `efficien` | 0 |
| Texts containing `coulomb` | 0 |
| Texts with a standalone `CE` token | 0 |
| Strict CE matches | 0 |

The detector and the Rec-only recognizer both work (every crop returned text at ~22 ms), but the
recognized `y_title` contents on this set do not contain CE wording. Recall for CE axis titles is
therefore **0/9** - a model/target limitation, not a crash or a timeout.

## Verdicts

| Criterion | Verdict |
|---|---|
| Stage 0 CPU gate | **PASS** |
| Stage 1 breaker | not triggered (178.0 s of 300 s) |
| Detection counts | `y_title` 83, `x_title` 100, `xlabel` 721, `ylabel` 631 |
| Rec-only throughput | **21.8 ms/call** |
| CE axis recall | **0/9** papers |
| Negative control `B1-P02` | 0 false positives |
| **Overall** | **CONDITIONAL GO** - fast and feasible on CPU, but zero CE-title recall on this set |

## Deliverables

- `B14B_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 9 Main PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Worktree at the locked SHA: `9886cfcc88c60c495e2e3faa63e920feaffa6eab`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
