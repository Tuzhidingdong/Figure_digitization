# L2 corpus pilot benchmark — 16 real papers (Wiley / ACS / RSC / Elsevier)

**Task:** local-execution, headless, read-only pilot over real paper PDFs to measure vector/raster mix,
caption-funnel compression and per-paper cost before a thousand-paper batch.
**Locked source:** PR #38 commit `3f0951715fe7fd792817b1020c3dc69032148f18` (detached worktree, `PYTHONPATH=<worktree>/src`).
**Evidence branch:** `report/corpus-pilot-benchmark-20261207`.
**Date:** 2026-12-07.

## 0. Headline

| Question | Measured answer |
|---|---|
| Papers processed | **16/16** (4 Wiley, 4 ACS, 4 RSC, 4 Elsevier); 248 PDF pages; 32.91 MB of PDF |
| Crashes / timeouts | **0** |
| Job outcome | **16/16 `NEEDS_REVIEW`** — no paper reached an accepted state |
| Series produced | 823, all **`UNRESOLVED`**, reason **`NO_SUPPORTED_TRACE_SPECIFICATION`** (823/823) |
| MAIN figures classified (n=75) | **VECTOR 15 (20.0%)**, **RASTER 8 (10.7%)**, **MIXED 36 (48.0%)**, **UNKNOWN 16 (21.3%)** |
| Figures with a conservative vector-trace candidate | **0/75 (0%)** |
| Caption funnel | 180 figures → **55** target-keyword figures (**3.27×**); 695 panels → **277** (**2.51×**, 39.9% retained) |
| Per-paper wall time | mean **22.5 s**, median **9 s**, **P95 101.75 s**, max **146 s** |
| Peak memory (process tree) | mean **147.1 MB**, P95/max **219.6 MB** (soft limit is 1434 MB) |
| Throughput | **2.643 papers/min** at `workers=1`; 363.3 s for the batch |

**Bottom line:** upstream parsing, figure/panel inventory and scheduling work on real publisher PDFs with
no crashes, at ~150–220 MB and ~22 s/paper. But the default no-OCR pipeline resolves **zero** series, and
panel segmentation is noisy. The corpus is cheap to parse; the extraction-resolution stage is the gate.

## 1. Method

- **Corpus root:** the Owner's local paper corpus (`papers_pdf`; the only local real-paper corpus covering
  all four requested publishers). Paths are written as `<CORPUS_ROOT>` here.
- **Corpus selection:** from the Chem-Literature preprocessed packages of those PDFs, 4 papers per
  publisher were chosen deterministically by evenly spaced index over the alphabetically sorted list of
  packages whose `inventory.main_pdf` exists and whose SHA256 matches the recorded value. No cherry-picking
  by topic, size or expected result. Full list and SHA256 are in `PER_PAPER_SUMMARY.csv`.
- **Run:** the real pipeline, not a reimplementation:
  `sfd run --input-root <staged 16 packages> --output-root <out> --all`
  via `python -m scientific_figure_data` with `PYTHONPATH` pointing at the locked worktree.
- **Default parameters kept:** `--workers 1`, `--max-attempts 2`, memory soft/hard limits
  1434/1843 MiB, render scale 1.5, temp-disk budget 2048 MiB, **OCR off** (the default).
- **Environment:** Windows (win32), Python 3.13.9 (Anaconda). `pypdfium2`, Pillow, NumPy, PyYAML and psutil
  are installed; `rapidocr`/`onnxruntime` are **not**, so OCR could not have run and is reported as not tested.
- **Modules exercised by this run:** `pdf_backend` (PDFium native object inventory and rendering),
  `context_index` (per-paper text index), `panel_segmentation` (raster panel split),
  `vector_paths` (native vector path preselection in `_extract_panel` and again in this analysis),
  `scheduler` (`run_corpus`, `JobLedger`, process pool, resource guards).

## 2. Corpus

`<CORPUS_ROOT>/<filename>.pdf`; SHA256 prefix shown, full hash in `PER_PAPER_SUMMARY.csv`.

| # | Publisher | Paper ID (DOI form) | PDF filename | Pages | MB | SHA256 (16) |
|---|---|---|---|---|---|---|
| 1 | Wiley | 10.1002/adfm.201804975 | `10_1002_adfm_201804975.pdf` | 8 | 3.65 | `dae2302235812899` |
| 2 | Wiley | 10.1002/advs.202522394 | `10_1002_advs_202522394.pdf` | 14 | 6.72 | `01aa36368814669c` |
| 3 | Wiley | 10.1002/bte2.20250083 | `10_1002_bte2_20250083.pdf` | 9 | 2.50 | `eb09c5a9e6cfdbaa` |
| 4 | Wiley | 10.1002/sus2.70102 | `10_1002_sus2_70102.pdf` | 13 | 3.91 | `a35f9963835602e4` |
| 5 | ACS | 10.1021/accountsmr.5c00326 | `10_1021_accountsmr_5c00326.pdf` | 8 | 0.56 | `79db4433958a618c` |
| 6 | ACS | 10.1021/acsami.4c07239 | `10_1021_acsami_4c07239.pdf` | 7 | 0.54 | `55fb84a610e0fb69` |
| 7 | ACS | 10.1021/acsomega.2c07322 | `10_1021_acsomega_2c07322.pdf` | 8 | 0.56 | `4d4bfbcff51ca4a5` |
| 8 | ACS | 10.1021/polymscitech.4c00034 | `10_1021_polymscitech_4c00034.pdf` | 7 | 0.26 | `30f3211417125263` |
| 9 | RSC | 10.1039/c6ra23261b | `10_1039_c6ra23261b.pdf` | 8 | 0.62 | `7b7243378ae206ac` |
| 10 | RSC | 10.1039/d4cc06288d | `10_1039_d4cc06288d.pdf` | 4 | 1.96 | `73973d60fb586193` |
| 11 | RSC | 10.1039/d5sc02326b | `10_1039_d5sc02326b.pdf` | 6 | 0.82 | `ba429238a62de18a` |
| 12 | RSC | 10.1039/d6ta02858f | `10_1039_d6ta02858f.pdf` | 13 | 1.62 | `0abf613e4e459295` |
| 13 | Elsevier | 10.1016/j.actbio.2026.06.025 | `10_1016_j_actbio_2026_06_025.pdf` | 67 | 5.39 | `809c50cb60923962` |
| 14 | Elsevier | 10.1016/j.ensm.2024.103580 | `10_1016_j_ensm_2024_103580.pdf` | 34 | 1.93 | `357699bb16b38106` |
| 15 | Elsevier | 10.1016/j.jcis.2025.139652 | `10_1016_j_jcis_2025_139652.pdf` | 33 | 1.67 | `f6316a857d92242a` |
| 16 | Elsevier | 10.1016/j.xphs.2021.08.003 | `10_1016_j_xphs_2021_08_003.pdf` | 9 | 0.20 | `0de0463f524b722c` |

All 16 PDFs were verified read-only; none was copied into this evidence directory.

## 3. Input features and vector/raster mix

Totals from the pipeline: **180 figures**, **695 panels**, **823 series**.

| Publisher | Papers | Figures | Panels | Series | MAIN V / R / M / U | SI figures |
|---|---|---|---|---|---|---|
| Wiley | 4 | 43 | 253 | 349 | 4 / 3 / 15 / 4 | 17 |
| ACS | 4 | 42 | 48 | 48 | 0 / 0 / 0 / 1 | 41 |
| RSC | 4 | 68 | 177 | 209 | 2 / 5 / 3 / 11 | 47 |
| Elsevier | 4 | 27 | 217 | 217 | 9 / 0 / 18 / 0 | 0 |
| **Total** | **16** | **180** | **695** | **823** | **15 / 8 / 36 / 16** | **105** |

### Classification rule (and its limits)

Only MAIN-document figures can be classified because the locked pipeline opens the MAIN PDF only
(105 SI figures, 58.3%, are inventoried but never opened for native evidence). For each MAIN figure the
figure bbox in PDF page space (upstream media-asset bbox when present, else the upstream figure bbox)
was intersected with native PDF objects:

- IMAGE only → **RASTER**; PATH only → **VECTOR**; both → **MIXED**; neither → **UNKNOWN**.
- TEXT objects are excluded. Axis frames, ticks and rules are PATH objects, so **MIXED overstates truly
  mixed scientific content**: a raster plot with vector axes lands in MIXED.

### Result

- **44/75 MAIN figures (58.7%)** contain at least one embedded raster image; **51/75 (68%)** contain
  vector path objects.
- **0/75 MAIN figures (0%)** yield a `vector_paths.vector_path_candidates()` hit. The preselector
  deliberately rejects Bezier segments, multi-subpath objects, closed shapes and axis-like lines, so this
  is a **lower bound on direct zero-error vector extraction**, not proof that no vector curves exist.
  Typical vector plots are drawn with Bezier segments, which this preselector refuses.

## 4. Caption funnel

Target filter: electrochemistry/LSV/CV terms. Long forms are case-insensitive
(`linear sweep voltammetr`, `cyclic voltammetr`, `electrochemical impedance`, `galvanostatic`,
`chronoamperometr`, `chronopotentiometr`, `voltammogram`, `charge-discharge`, `polarization`,
`electrochem`); the acronyms `CV`, `CVs`, `LSV`, `EIS`, `GCD` match only as upper-case whole tokens.

| Stage | Figures | Panels |
|---|---|---|
| All figures | 180 | 695 |
| Target-keyword figures | **55** (30.6%) | **277** (39.9%) |
| Compression ratio | **3.27×** | **2.51×** |

Per publisher, target-keyword figures: ACS 14, RSC 22, Wiley 15, Elsevier 4. The funnel is a
counterfactual over captions, not a change to the pipeline's routing.

### Manual spot check of 3 papers (Caption-to-Panel matching)

Method: for every MAIN figure, compare the panel letters enumerated in the caption with the panel count
from `panel_layout.json`.

| Paper | MAIN figures checked | Exact | Over-split | Under-split | Upstream false positive | Unverifiable |
|---|---|---|---|---|---|---|
| 10.1002/adfm.201804975 | 5 | 3 | 0 | 1 | 1 | 0 |
| 10.1039/c6ra23261b | 8 | 2 | 2 | 1 | 3 | 0 |
| 10.1016/j.jcis.2025.139652 | 8 | 1 | 2 | 0 | 2 | 3 |
| **Total** | **21** | **6** | **4** | **2** | **6** | **3** |

Examples of each error type:
- **Exact:** adfm Fig. 2 (a–e, 5 panels), Fig. 3 (a–e, 5), Fig. 4 (a–f, 6); c6ra Fig. 4 (A–D, 4).
- **Over-split (误报):** c6ra Fig. 2 is one cyclic-voltammetry plot with four curves but produced
  **4 panels**; c6ra Fig. 5 (A–C) produced **9**; jcis Fig. 1 (a,b) produced **4**; jcis Fig. 3 (a–d)
  produced **10**.
- **Under-split (漏报):** c6ra Fig. 3 (A,B) was kept as **1** panel; adfm Fig. 1 caption enumerates
  a–g but only **5** panels were detected.
- **Upstream false positive:** body-text snippets (e.g. "Fig. S7† shows…", "Figure 2c exhibits…") are
  present in the upstream figure inventory as figures; segmentation then produced up to 13 panels for
  them. This is a caption/inventory problem upstream of segmentation, not a segmenter bug.

## 5. Performance and stability

Per-paper (wall time from job events; peak RSS sampled at 0.5 s over the process tree, attributed by job
window):

| Paper | Pub | Pages | Figures | Panels | Wall s | Peak MB |
|---|---|---|---|---|---|---|
| 10.1002_adfm.201804975 | W | 8 | 22 | 51 | 5 | 147.8 |
| 10.1002_advs.202522394 | W | 14 | 6 | 56 | 33 | 160.5 |
| 10.1002_bte2.20250083 | W | 9 | 9 | 89 | **146** | **219.6** |
| 10.1002_sus2.70102 | W | 13 | 6 | 57 | 12 | 219.6 |
| 10.1016_j.actbio.2026.06.025 | E | 67 | 13 | 102 | 87 | 218.2 |
| 10.1016_j.ensm.2024.103580 | E | 34 | 6 | 50 | 8 | 156.4 |
| 10.1016_j.jcis.2025.139652 | E | 33 | 8 | 65 | 32 | 174.2 |
| 10.1016_j.xphs.2021.08.003 | E | 9 | 0 | 0 | 0 | 71.9 |
| 10.1021_accountsmr.5c00326 | A | 8 | 0 | 0 | 1 | 84.9 |
| 10.1021_acsami.4c07239 | A | 7 | 15 | 15 | 1 | 104.0 |
| 10.1021_acsomega.2c07322 | A | 8 | 7 | 13 | 1 | 104.0 |
| 10.1021_polymscitech.4c00034 | A | 7 | 20 | 20 | 1 | 98.1 |
| 10.1039_c6ra23261b | R | 8 | 16 | 54 | 12 | 159.4 |
| 10.1039_d4cc06288d | R | 4 | 22 | 49 | 10 | 156.0 |
| 10.1039_d5sc02326b | R | 6 | 22 | 22 | 1 | 114.0 |
| 10.1039_d6ta02858f | R | 13 | 8 | 52 | 10 | 164.7 |

- Run total **363.3 s** for 16 papers, **2.643 papers/min**, combined CPU 346.6 s (0.954 cores average).
- Wall time: mean 22.5 s, median 9 s, **P95 101.75 s**, max 146 s.
- Peak RSS: mean 147.1 MB, **P95 = max 219.6 MB**; the run-level peak parent+worker was 219.6 MB,
  well below the 1434 MiB soft limit. No memory-pressure pause occurred.
- Disk per paper: mean **5.33 MB**; peak single paper **20.7 MB** (total 85.26 MB). Peak context index
  0.5 MB, peak paper evidence 15.52 MB.
- **OCR threads:** OCR was not enabled (default) and the OCR stack is not installed on this host;
  **0 OCR threads**. The observed peak of 17 threads per process comes from PDFium/native rendering, not OCR.
- **Failures:** none. Two packages (`accountsmr`, `xphs`) had zero figures in their upstream inventory;
  every other job ended `NEEDS_REVIEW` rather than `COMPLETED`.

## 6. Top 3 bottlenecks

1. **Extraction resolution gate (dominant).** 823/823 series are `UNRESOLVED` with
   `NO_SUPPORTED_TRACE_SPECIFICATION`, and 0/75 MAIN figures produce a conservative vector-trace
   candidate. Parsing and routing succeed, but with default parameters (no OCR) nothing reaches a
   resolved trace. This is the difference between "processed" and "digitized".
2. **Panel segmentation quality and cost.** 695 panels from 180 figures (3.86/figure, max 13 in one
   figure). Single multi-curve plots are over-split, composite (A)/(B) figures are under-split, and
   upstream body-text "figures" generate bogus panels. Panel count is what drives the 146 s outlier
   (9 figures → 89 panels).
3. **Runtime heavy tail.** Median 9 s vs P95 101.75 s vs max 146 s (16× median). Runtime follows
   figure/panel complexity, not PDF length: a 67-page paper took 87 s while a 9-page paper took 146 s.
   Planning with the mean alone will under-provision the tail.

## 7. Resource estimate for a 1,000-paper batch

Scaling the measured means (not a guarantee; 16 papers is a small sample):

| Resource | Per paper (measured mean) | 1,000 papers |
|---|---|---|
| Wall time, 1 worker | 22.5 s (median 9 s, P95 102 s) | **~6.3 h** at measured throughput; **~28 h** if every paper were at P95 |
| Wall time, 4 workers | — | ~1.6 h by throughput, ~7 h at P95 |
| Peak RSS per worker | 147 MB mean / 220 MB max | 4 workers ≈ **0.6–0.9 GB** total |
| Figures | 11.25 | ~11,250 |
| Panels | 43.4 | ~43,400 |
| Series | 51.4 | ~51,400 |
| Output disk | 5.33 MB | **~5.3 GB** (20.7 GB if every paper hit the observed 20.7 MB peak) |

The memory figure is comfortable for 4 workers; the wall-time tail and the 0-series-resolved gate are the
real risks, not memory.

## 8. Limitations and honest caveats

- 16 papers from one local corpus; 4 per publisher. Not a 1,000-paper measurement.
- Vector/raster classification is a bbox-intersection heuristic. Axes are paths, so MIXED is an upper
  bound on genuinely mixed figures; 16 MAIN figures were UNKNOWN (no objects inside the recorded bbox).
- SI figures (105/180) are never opened by the locked pipeline, so half the figure inventory has no
  native classification and no vector potential measurement.
- OCR was not tested (not installed). Caption text came from upstream extraction.
- Wall time comes from second-resolution job events; RSS is sampled every 0.5 s and attributed to a
  paper by its job time window, so adjacent papers could smear by up to one sample.
- The caption funnel uses a keyword regex, not the pipeline's semantic routing.

## 9. Integrity

- Read-only on the paper corpus; no PDF was uploaded, copied into evidence, or modified.
- No project source, test, config, Skill, workflow, BAT, Task Plan or STATUS file was modified.
- No global dependency installed. No change to the locked worktree beyond running the pipeline.
- Only sanitized statistics are committed on `report/corpus-pilot-benchmark-20261207`; no paper PDF and
  no full-paper screenshot is included. Absolute local roots are written as `<CORPUS_ROOT>`/`<WORKTREE>`.
