# B11b - dual-Y-axis vector and rotated-OCR probe over 10 A-class blind papers

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `586299535955e92573e681952995669124ce073e` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: 10 A-class blind papers Main PDF SHA256 re-verified against the B11 `EVIDENCE_SHA256.txt` and the canonical manifest: **10/10 match**
**Constraints honoured**: no 20-paper pipeline rerun, no VLM / `opencode` CLI call, sources read-only,
no PDF, body text, screenshot, local path or credential in this evidence.

Redaction: anonymous IDs, figure file names, rule names, counts and timings only (single strings <= 120).
No paper title, caption or axis label text is reproduced; axis labels are represented only by
category names.

---

## Method

- **Probe 1 (vector)**: `fitz` `page.get_text("dict")` over every page of each Main PDF and of the SI PDF
  when present (5 of 10 papers have an SI PDF). Text lines are matched against CE semantics
  (`Coulombic efficiency` full name, or `CE` with a percent sign). For each hit: document source, page,
  writing direction (`abs(dir[1]) > 0.5` = rotated 90/270), side of the figure area
  (`LEFT` / `RIGHT` / `UNKNOWN`, from the union of image or drawing bboxes on that page), and whether
  other horizontal text on the same page mentions CE.
- **Probe 2 (rotated OCR)**: only for papers without any vector hit. Raster figures from
  `extracted_figures` and the supplementary image folders are filtered to usable sizes, then the left
  and right 28% strips and the full image are rotated 90/270 and passed once through RapidOCR.
  Embedded images of DOCX SI files would be handled the same way; none of the 10 papers has a DOCX SI.
  A `.zip` SI is only listed, never extracted.
- **Probe 3**: per-paper classification `V-RIGHT` / `V-LEFT` / `R-OCR` / `NONE`, left-axis quantity
  categories (keyword categories observed in left-side vector text on CE pages), and timing.

## Per-paper classification

| Paper | Class | Vector CE titles (sides) | Rotated-OCR hits (figures, sides) | Left-axis categories |
|---|---|---|---|---:|
| B1-P02 | **NONE** | 0 | 0 of 42 images | - |
| B1-P03 | **R-OCR** | 0 | 1 figure, RIGHT + FULL | - |
| B1-P05 | **V-RIGHT** | 2 (LEFT, RIGHT) | - | Voltage |
| B1-P06 | **R-OCR** | 0 | 1 figure, FULL only | - |
| B1-P07 | **V-RIGHT** | 7 (LEFT, RIGHT) | - | Capacity, Current, Time, Voltage |
| B1-P10 | **V-RIGHT** | 9 (LEFT, RIGHT; 4 rotated) | - | Capacity, Current, Time, Voltage |
| B1-P12 | **V-RIGHT** | 4 (LEFT, RIGHT) | - | Capacity, Voltage |
| B1-P13 | **R-OCR** | 0 | 5 figures, RIGHT + FULL | - |
| B1-P14 | **V-LEFT** | 2 (LEFT only) | - | Capacity, Current |
| B1-P20 | **V-RIGHT** | 1 (RIGHT only) | - | Capacity |

**Counts**: V-RIGHT **5**, V-LEFT **1**, R-OCR **3**, NONE **1**.

Notes:
- `B1-P07` has a same-page LEFT+RIGHT co-occurrence (`MAIN-p8`) - the only true dual-axis page in the set.
  Across pages, both sides appear in `B1-P05`, `B1-P07`, `B1-P10`, `B1-P12`.
- `B1-P10` is the only paper with genuinely rotated vector Y-axis titles (4 hits on two pages).
- The 21 non-rotated vector hits are horizontal CE labels; side assignment still worked on every hit page.
- Same-page caption CE hint: **0 of 25** vector hits. Captions on the axis page do not repeat CE wording,
  so a caption gate would be counter-productive.
- `B1-P07`'s SI archive: 1 zip, 22 entries, extensions `.gif`, `.webp` - listed read-only, not extracted.
- The left-axis categories are co-occurrence keywords, not a strict axis parse; `Capacity` is the most
  frequent partner, then `Voltage`, `Current`, `Time`.

## Vector vs rotated-OCR recall and cost

| Layer | Papers hit | Figures hit | Time (s) | Per paper (s) |
|---|---:|---:|---:|---:|
| Probe 1 vector | **6 / 10** | 25 title hits | **21.2** | **2.1** |
| Probe 2 rotated OCR (4 fallback papers) | **3 / 4** | 7 | **4,178.2** | **1,044.5** |
| Combined | **9 / 10** | - | **4,199.4** | **419.9** |

- Vector-only recall is 60%; the rotated OCR rescues 3 of the 4 remaining papers (75%), overall 9/10.
- Rotated OCR cost: 858 OCR calls, mean **4.87 s per call**. Full-image rotations dominate the cost;
  strips are cheaper but were not separated in this run. Mean over all 10 papers: probe 1 2.1 s,
  probe 2 417.8 s, combined 419.9 s.
- The only vector-less paper with no OCR hit is `B1-P02` (42 scanned images) - classified NONE.
- `B1-P06` is R-OCR only through full-image rotation (no LEFT/RIGHT strip hit), i.e. weak evidence.

## V6.4 architecture recommendations

1. **Vector-first is the cheap decisive layer**: 21.2 s for 10 papers, 6/10 hits, and it yields sides and
   rotation without any image work. Always run it before raster analysis.
2. **Do not ship the current rotated-OCR fallback unchanged**: 69.6 min for 4 papers is not a usable
   pre-scan. Restrict to narrow edge strips (<= 15% width), downscale to <= 800 px height, cap the number
   of images per paper and cache by image hash. Full-image rotations should be dropped or last-resort.
3. **Treat `FULL`-only OCR hits as weak**: only strip-side hits should count as axis evidence.
4. **Do not gate on caption text**: 0 of 25 vector hits had a same-page caption CE hint.
5. **Aggregate sides per paper, not per page**: same-page LEFT+RIGHT co-occurrence is rare (1 page),
   while per-paper side aggregation is stable.
6. **The A-class context matters**: 9 of these 10 prefilter-skipped papers actually contain CE axis
   evidence in the PDF. A vector-text pre-scan would recover CE relevance that the caption prefilter
   misses, so it fits V6.4 as a general front layer.
7. **Dual-Y schema**: CE appears on either side (5 V-RIGHT, 1 V-LEFT), so the architecture should not
   hard-code CE as right-only; `Capacity` / `Voltage` are the most frequent partners on the left.

## Verdicts

| Question | Answer |
|---|---|
| Does the vector layer alone find CE axes in the 10 A-class papers? | **6/10** |
| Does rotated-strip OCR add vector-missed papers? | **3/4 fallback papers** (7 figures; RIGHT for 2, FULL-only for 1) |
| Is there a paper with no CE evidence at all? | **1** (`B1-P02`) |
| Is the current OCR fallback affordable as a V6.4 pre-scan? | **No** (1,044.5 s per fallback paper) |

## Deliverables

- `B11B_PROBE_SUMMARY.json` - redacted structured evidence (max string 84).
- `EVIDENCE_SHA256.txt` - the 10 Main PDF hashes and the report file hashes.

## Integrity

- Read-only: no project source, test or configuration was modified; no pipeline rerun; no VLM or
  `opencode` CLI call.
- Worktree at the locked SHA: `586299535955e92573e681952995669124ce073e`.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
