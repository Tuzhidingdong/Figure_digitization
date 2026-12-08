# V5.2 corpus rebenchmark (L5) — 16 real papers vs the L2 baseline

**Task:** re-run the identical 16-paper corpus (4 Wiley / 4 ACS / 4 RSC / 4 Elsevier) on the V5.2 integration branch and quantify the real-paper effect of T5 (vector Bezier / multi-subpath + default geometry specification) and T6 (body-text rejection + panel anti-over-split).
**Tested version:** PR #49 `feat/v5.2-corpus-ready-integration-20261207` @ `699b8aaae5f62ec9348e2ec638a3dc92caadcc26`.
**Baseline:** L2 `report/corpus-pilot-benchmark-20261207` @ `42cb0c46f50dc8cf2217d0b6957b37e9f3688e51`.
**Evidence branch:** `report/v5.2-corpus-rebenchmark-20261208`. **Date:** 2026-12-08.

## 0. Headline

| Metric | L2 (PR #38) | L5 (V5.2, PR #49) | Delta |
|---|---|---|---|
| Papers / crashes / timeouts | 16 / 0 / 0 | 16 / 0 / 0 | = |
| Job outcome | 16 `NEEDS_REVIEW` | 16 `NEEDS_REVIEW` | = |
| Figures | 180 | **180** | 0 |
| Panels | 695 | **530** | **−165 (−23.7%)** |
| Series | 823 | 751 | −72 |
| `NO_SUPPORTED_TRACE_SPECIFICATION` | **823/823 (100%)** | **414/751 (55.1%)** | **−409 (−44.9 pp)** |
| Non-empty series (points > 0) | 0 (0%) | **12 (1.6%)** | +12 |
| Vector-extracted series | 0 | **0** | 0 |
| Vector candidate figures (same 75 MAIN inputs) | 0/75 | **0/75** | 0 |
| Body-text figures rejected | 0 | **0** (Run 1, OCR off) / **2** (Run 2) | +2 |
| Wall mean / median / P95 / max | 22.5 / 9 / 101.75 / 146 s | **181.5 / 36 / 674.25 / 921 s** | **8.07× mean** |
| Run elapsed (16 papers) | 363.3 s | **2907.2 s (48.5 min)** | **8.0×** |
| Combined CPU | 346.6 s | 2817.7 s | 8.13× |
| Peak RSS (run) | 219.6 MB | 188.8 MB | −30.8 MB |
| Throughput | 2.643 papers/min | **0.33 papers/min** | 0.12× |

**Bottom line:** V5.2 cuts panels by 23.7% and more than halves the no-trace share, producing the first 12 non-empty series, but it is **8× slower** and still produces **zero vector-extracted series**. T5 shows no realized benefit on this corpus; T6 is partially effective but unstable.

## 1. Method

- Locked PR #49 SHA checked out in a detached worktree `_worktrees/pr49_corpus_rebenchmark_20261208`; imports forced through `PYTHONPATH=<worktree>\src`.
- The 16 PDFs are the L2 corpus; all 16 SHA256 re-verified identical to L2 before running.
- The 16 upstream preprocessed packages are the same L2 staging input. `sfd run --all` with L2-identical defaults: `workers=1`, `max_attempts=2`, render scale 1.5, memory soft/hard 1434/1843 MiB, temp budget 2048 MiB, **OCR off**.
- Run 2 enables OCR with the external temporary OCR directory `rapidocr 3.10.0 + onnxruntime 1.32.0` mounted on `PYTHONPATH` (no global install).
- Wall time = `JOB_STARTED` → terminal job event; RSS = process-tree sample every 0.5 s attributed by job window.

## 2. Run 1 (OCR off, 16 papers): L2 vs L5

### 2.1 Per publisher

| Publisher | Papers | Wall L2 → L5 | Ratio | Panels L2 → L5 | Series L2 → L5 |
|---|---|---|---|---|---|
| Wiley | 4 | 196 → **2340 s** | **11.9×** | 253 → 176 | 349 → 334 |
| Elsevier | 4 | 127 → 465 s | 3.7× | 217 → 182 | 217 → 182 |
| RSC | 4 | 33 → 93 s | 2.8× | 177 → 127 | 209 → 181 |
| ACS | 4 | 4 → 6 s | 1.5× | 48 → 45 | 48 → 54 |

Wiley papers account for **80.5%** of V5.2 runtime. The slowdown is CPU-bound (`average_cpu_cores` 0.969), not I/O.

### 2.2 Cost drivers

Across the 16 papers, wall time correlates with the raster area of the upstream figure crops (Spearman **0.85**, 31.64 s per figure megapixel; 91.78 MP total) and with native vector path volume (Spearman **0.78** on path segments, 0.80 on path objects; 4,656 segments total). PDF page count is a poor predictor (67-page paper 192 s vs 9-page paper 921 s).

### 2.3 T5 — vector Bezier / multi-subpath candidates

| Measurement | L2 | L5 |
|---|---|---|
| Figures with `vector_path_candidates()` hits (same 75 MAIN figures, bboxes, native evidence) | 0/75 | **0/75** |
| `VECTOR_POLYLINE_VERTEX` candidates | 0 | 0 |
| `VECTOR_BEZIER_SAMPLED` candidates | 0 | 0 |
| Series extracted as `PDFIUM_NATIVE_VECTOR_POLYLINE` | 0 | 0 |
| Series extracted as `PDFIUM_NATIVE_VECTOR_BEZIER_SAMPLED` | 0 | 0 |

The V5.2 preselector is Bezier-aware and multi-subpath aware, but on this corpus it still finds no candidate even with `flatness_tolerance_pdf=0.5`. **T5 produced no measurable benefit here.** This is a statement about this corpus and these bboxes, not proof that T5 cannot help elsewhere.

### 2.4 T6 — body-text rejection and panel anti-over-split

- Explicit body-text rejection is **OCR-gated**: Run 1 records 0 rejections because `classify_figure_region()` needs OCR text rows. Run 2 records **2** rejected figures (`jcis` `MAIN_FIG_P9_04`, `MAIN_FIG_P12_05`); the supplementary 16-paper OCR aggregate records 3.
- Even without the explicit gate, body-text figures shrank in Run 1: 13→1, 12→1, 7→3, 8→2, 10→1, 9→1 panels.
- Total panels fell 695→530, but the manual audit below shows the change is uneven: several real multi-panel figures now split to the **12-panel cap**.

## 3. Manual audit of the 3 L2 papers (per MAIN figure)

Panel counts: L2 → L5 no-OCR → L5 OCR. "Expected" is inferred from caption panel letters; truncated captions are marked n/v (no verdict).

| Paper | Figure | Expected | L2 | L5 no-OCR | L5 OCR | Verdict |
|---|---|---|---|---|---|---|
| adfm | MAIN_FIG_P2_01 | a–g (7) | 5 | 3 | 3 | regressed (under-split) |
| adfm | MAIN_FIG_P3_02 | a–e (5) | 5 | 12 | 12 | regressed (cap) |
| adfm | MAIN_FIG_P4_03 | body text | 13 | 1 | 1 | improved |
| adfm | MAIN_FIG_P5_04 | a–e (5) | 5 | 12 | 12 | regressed (cap) |
| adfm | MAIN_FIG_P6_05 | a–f (6) | 6 | 12 | 12 | regressed (cap) |
| c6ra | MAIN_FIG_P3_01 | 1 CV plot, 4 curves | 4 | 4 | 4 | unchanged (over-split) |
| c6ra | MAIN_FIG_P3_02 | single schematic | 1 | 1 | 1 | exact |
| c6ra | MAIN_FIG_P4_03 | body text | 12 | 1 | 1 | improved |
| c6ra | MAIN_FIG_P5_04 | body text | 7 | 3 | 1 | improved |
| c6ra | MAIN_FIG_P5_05 | (A)(B) | 1 | 1 | 1 | unchanged (under-split) |
| c6ra | MAIN_FIG_P6_06 | body text | 8 | 2 | 2 | improved |
| c6ra | MAIN_FIG_P6_07 | (A–D) | 4 | 4 | 4 | exact |
| c6ra | MAIN_FIG_P7_08 | (A–C) | 9 | 3 | 3 | improved |
| jcis | MAIN_FIG_P5_01 | Scheme 1 | 1 | 1 | 1 | exact (single) |
| jcis | MAIN_FIG_P7_02 | (a,b) | 4 | 2 | 8 | improved no-OCR, regressed OCR |
| jcis | MAIN_FIG_P9_03 | n/v | 10 | 12 | 5 | no verdict |
| jcis | MAIN_FIG_P9_04 | body text | 9 | 1 | 0 rejected | improved |
| jcis | MAIN_FIG_P12_05 | body text | 10 | 1 | 0 rejected | improved |
| jcis | MAIN_FIG_P13_06 | (a–d) | 10 | 4 | 6 | improved, OCR less than no-OCR |
| jcis | MAIN_FIG_P15_07 | n/v | 12 | 11 | 8 | no verdict |
| jcis | MAIN_FIG_P19_08 | n/v | 9 | 9 | 6 | no verdict |

No-OCR verdict summary over the 21 MAIN figures: **improved 9, regressed 4, unchanged exact 3, unchanged problematic 2, no verdict 3**. With OCR, `jcis` Fig. 1 regresses (2→8) while the body-text rejections become explicit.

## 4. Run 2 (OCR on, exactly the 3 audit papers)

| Metric | Value |
|---|---|
| Papers | 3 (adfm, c6ra, jcis) |
| Run elapsed | **445.3 s**, 0.404 papers/min, 431.6 s CPU |
| Wall per paper (no-OCR → OCR) | adfm **497 → 252 s**; c6ra **22 → 70 s**; jcis **85 → 121 s** |
| Total for the 3 papers | 604 s → **443 s (−27%)** |
| Memory per paper (no-OCR → OCR) | adfm 162.5 → **327.4 MB**; c6ra 130.2 → **677.4 MB**; jcis 156.7 → **499.8 MB** |
| Run peak RSS (scheduler report) | **560.8 MB** (sampler max 677.4 MB; different sampling) |
| X axis `CALIBRATED_NUMERIC` | **16/131 series (12.2%)** |
| Y axis calibrated (numeric or relative) | **16/131 series (12.2%)** |
| Extracted provisional series | 2 |
| Non-empty series | 3 |
| Vector series | **0** |
| Body-text figures rejected | **2** |

OCR is **not a uniform time cost**: it made the hardest paper 245 s *faster* by improving segmentation, while adding 36–48 s to the two smaller ones. Its real cost is **memory: 2–5× RSS**, up to ~677 MB per paper.

Supplementary OCR observation (not the specified Run 2): a first OCR invocation mistakenly covered all 16 staged papers. Aggregate: 1855.6 s vs 2907.2 s no-OCR (−36%), peak 746.8 MB, 743 series, 105 extracted, 126 non-empty (17%), 16,049 points, X calibrated 203 (27.3%), Y calibrated 274 (36.9%). This is reported only as extra context; the official Run 2 is the exact 3-paper run above.

## 5. Verdict on T5 and T6

- **T5: no measurable benefit on this corpus.** 0/75 candidate figures, 0 vector-extracted series in Run 1 and Run 2. The Bezier/multi-subpath capability exists but is not reached by these figure bboxes/plot boxes.
- **T6: partially effective, not stable.** Body-text handling clearly improves (explicit rejections with OCR; panel collapse without it) and some composite figures improve (9→3, 10→4, 4→2). But several real figures regress to the 12-panel cap, and OCR moves some counts in the wrong direction. Panel total is lower, but lower is not automatically more correct.

## 6. Remaining Top 3 bottlenecks

1. **Runtime scaling (8× regression).** 48.5 min for 16 papers, 80.5% of it on 4 Wiley papers. Cost tracks raster figure area (0.85) and vector segment volume (0.78); a 4-worker batch would still need ~12.6 h per 1,000 papers.
2. **Trace identity resolution.** 55.1% of series still have `NO_SUPPORTED_TRACE_SPECIFICATION` and 43.1% are `PLOT_REGION_GEOMETRY_ONLY`; only 1.6% are non-empty without OCR (2.3% on the 3-paper OCR probe), and **no vector series** are extracted. OCR axis calibration is only ~12% on the probe.
3. **OCR memory and segmentation instability.** OCR raises per-paper RSS to ~327–677 MB (run peak 560.8–746.8 MB) with no consistent time saving, and panel counts remain unstable (12-panel cap cases, OCR-induced regressions). SI figures (105/180) are still never opened.

## 7. Thousand-paper resource estimate (V5.2)

| Resource | Per paper (measured) | 1,000 papers |
|---|---|---|
| Wall, no OCR | 181.5 s mean | **~50.4 h** at 1 worker; **~12.6 h** at 4 workers |
| Wall, OCR (3-paper probe) | 148.4 s mean | ~41.2 h at 1 worker; ~10.3 h at 4 workers |
| Peak RSS per worker, no OCR | 190 MB max | 4 workers ≈ 0.8 GB |
| Peak RSS per worker, OCR | up to ~677 MB | 4 workers ≈ 2.7 GB (memory-bound; free RAM was ~3.5 GB) |
| Output disk | 4.99 MB mean (19.8 MB peak) | **~5 GB** (~20 GB worst case) |
| Figures / panels / series | 11.25 / 33.1 / 46.9 | ~11,250 / ~33,100 / ~46,900 |

Relative to L2 (~6.3 h at 1 worker), V5.2 costs about **8× more time** for the same corpus. The OCR trade-off is a memory-for-quality trade, not a time saving.

## 8. Limitations and deviations

- 16 papers from one local corpus, 4 per publisher; not a 1,000-paper measurement.
- Wall time comes from second-resolution job events; RSS is sampled at 0.5 s and attributed by job window. The OCR run's scheduler peak (560.8 MB) and sampler peak (677.4 MB) differ because of sampling method.
- OCR ran from an external temporary directory (rapidocr 3.10.0 / onnxruntime 1.32.0); no global install and no download (models were bundled).
- One OCR invocation mistakenly covered all 16 papers; the specified Run 2 was then executed exactly on the 3 papers. The 16-paper OCR aggregate is labelled supplementary.
- Vector/raster content mix was not re-classified for V5.2 (the 180 figures are identical); the T5 comparison is the preselector recheck plus actual extraction methods.
- No failures or timeouts occurred, so there are no tracebacks to report.

## 9. Integrity

- No project source, test or config file was modified; only worktrees were added.
- The paper corpus was opened read-only; no PDF or full-paper screenshot is committed. Absolute local roots appear as placeholders.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
