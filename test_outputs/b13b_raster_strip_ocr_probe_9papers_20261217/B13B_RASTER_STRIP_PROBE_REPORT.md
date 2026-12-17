# B13b - narrow edge-strip rotated OCR probe on 9 Main-only raster sets

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `7dcd7104a3460c6c9718b8d4ad9211aff33d12d2` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Mode**: read-only probe, no pipeline rerun, no VLM or `opencode` inference call
**Strict match regex**: `(?i)coulombic\s+efficienc(?:y|ies)|\bCE\s*(?:\(\s*%\s*\)|%)` (no bare `%`, no bare `CE`)
**Hard circuit breaker**: 300 s wall clock per script run

Redaction: anonymous IDs, figure file names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

## Sample lock

9 papers: `B1-P02` (negative control), `B1-P03`, `B1-P05`, `B1-P06`, `B1-P07`, `B1-P12`, `B1-P13`,
`B1-P14`, `B1-P20` (`B1-P10` excluded). Main PDF SHA256 re-checked against the B11b
`EVIDENCE_SHA256.txt` and the canonical manifest: **9/9 match**. Only Main images are scanned
(`extracted_figures/MAIN`), SI images are skipped, icons with `min(w, h) < 120 px` are skipped and
each paper is capped at 12 Main images (51 images in total).

## M1 - full-image outer narrow strips (left/right 15%, height <= 800, rotate 90/270)

| Paper | Main images | OCR calls | Seconds | Hit figures | Hit sides | Status |
|---|---:|---:|---:|---:|---|---|
| B1-P02 | 7 | 28 | 131.72 | 0 | - | COMPLETED |
| B1-P03 | 0 | 0 | 0.00 | 0 | - | COMPLETED (no Main image) |
| B1-P05 | 9 | 36 | 156.24 | 0 | - | COMPLETED |
| B1-P06 | 6 | 2 | 10.52 | 0 | - | PARTIAL (breaker) |
| B1-P07, B1-P12, B1-P13, B1-P14, B1-P20 | - | - | - | - | - | NOT RUN (breaker) |
| **Total measured** | - | **66** | **298.5** | **0** | - | breaker at **300.6 s** |

## M2 - geometric sub-panels first, then sub-panel narrow strips (left/right 18%, height <= 600, rotate 90/270)

The combined script hit the 300 s breaker during M1, so M2 was measured in a separate run with its
own 300 s breaker (same conditions, `detect_panel_regions(ocr_rows=None)`, at most 8 sub-panels per image).

| Paper | Main images | Sub-panels | OCR calls | Seconds | Hit figures | Hit sides | Status |
|---|---:|---:|---:|---:|---:|---|---|
| B1-P02 | 7 | 21 | 69 | 300.65 | 0 | - | PARTIAL (breaker) |
| other 8 papers | - | - | - | - | - | - | NOT RUN (breaker) |
| **Total measured** | - | **21** | **69** | **300.65** | **0** | - | breaker at **302.7 s** |

## M1 vs M2

| Metric | M1 | M2 |
|---|---:|---:|
| Papers covered within 300 s | 3 full + 1 partial | 1 partial |
| OCR calls within 300 s | 66 | 69 |
| Seconds per OCR call | ~4.5 | ~4.4 |
| CE hits | **0** | **0** |
| Calls per Main image | 4 | ~10 (4 per sub-panel, ~2.5 sub-panels per image) |

- **The 300 s breaker was triggered in both runs** and was respected (300.6 s and 302.7 s).
- RapidOCR costs about 4.4-4.7 s per call even on narrow, downscaled strips, so the budget covers only
  2-3 papers. M2 multiplies calls by the sub-panel count and is therefore the slower scheme.
- **No CE hit was found in any strip.** No positive paper (`B1-P13` had raster hits in B11b) was
  reached, so recall is not demonstrated - only the cost is.

## B2 model listing (`opencode models`, read-only, 0 inference calls)

- The command succeeded and lists 100+ model IDs across providers, including 30 `opencode-go` IDs.
- The listing exposes **no pricing and no image-input metadata**, so no candidate can be filtered on
  those properties from the CLI output alone.
- Verified free vision-capable candidate: `opencode-go/subq-savant-1.4-free` (vision support known
  from the harness). No other ID can be confirmed as image-capable from this listing.

## Verdicts

| Criterion | Verdict |
|---|---|
| 300 s breaker respected | **PASS** (both runs) |
| M1 strip OCR recall | **not demonstrated** (0 hits in 2 scanned papers) |
| M2 sub-panel strip OCR recall | **not demonstrated** (0 hits in 1 scanned paper) |
| Cost as a V6.4/V6.5 pre-scan | **NO-GO** - ~4.5 s per OCR call, 300 s covers 2-3 papers |
| Negative control `B1-P02` | 0 hits, as expected |

## Deliverables

- `B13B_SUMMARY.json` - redacted structured evidence.
- `EVIDENCE_SHA256.txt` - the 9 Main PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified; no pipeline rerun.
- Worktree at the locked SHA: `7dcd7104a3460c6c9718b8d4ad9211aff33d12d2`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
