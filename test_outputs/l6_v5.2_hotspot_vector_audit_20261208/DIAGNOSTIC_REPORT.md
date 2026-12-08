# L6 diagnostic report — V5.2 8× CPU hotspot and 0/75 vector rejection causes

**Task:** lightweight, read-only profiling of the V5.2 integration branch to pinpoint the line-level causes of (A) the 8× single-paper CPU regression and (B) the 0/75 MAIN-figure vector candidates.
**Tested version:** PR #49 `feat/v5.2-corpus-ready-integration-20261207` @ `699b8aaae5f62ec9348e2ec638a3dc92caadcc26`.
**Evidence branch:** `report/l6-v5.2-hotspot-vector-audit-20261208` (created from the locked SHA).
**Date:** 2026-12-08. **Platform:** Windows (win32), Python 3.13.9 (Anaconda), pypdfium2 5.13.0, Pillow 12.0.0, numpy 2.2.6.

## 0. Headline

| Question | Answer |
|---|---|
| Which function eats the CPU? | **`detect_plot_box_candidates`** at `src/scientific_figure_data/plot_region.py:129` — **219.65 s of a 228.17 s run (96.3%)**, called **102 times** by `detect_panel_regions` (`panel_segmentation.py:118`). |
| What inside it? | The **quadratic horizontal-pair × vertical-pair loop** at `plot_region.py:290-293` (4 `ndarray.mean()` per pair → **1,668,732 mean calls**, ≈4×10⁵ pair evaluations derived) and the **per-candidate RGB interior reductions** at `plot_region.py:315-322` / `420-427` (**26,456 `max` + 23,497 `min` calls = 166.3 s cum**), plus the **O(n²) dedup** at `plot_region.py:470-476` (**1,069,462 IoU calls**). |
| Why 0/75 vector candidates? | **Not the geometric gates.** Of 388 native `PATH` objects on the 75 MAIN-figure pages: **350 (90.2%) are fill-only** (`stroke_enabled=False`), **7 (1.8%) are stroked but filled** (`fill_mode=1`), and the remaining **31 (8.0%) are 2-point solid rules/ticks** → all 31 subpaths die at `min_segments=7`. **Zero subpaths ever reach the width / inside-fraction / thin-line / frame gates.** Identical with the y-flipped (correct) bbox. |
| Why no vector series in the product path? | Across all **751 series** of the L5 run, **0 had `plot_bbox_pdf` and 0 had any `vector_selection`**: `choose_vector_paths()` was never called. Vector selection is unreachable while `crop_mapping` is in source-image pixels (`pipeline.py:1404-1406`, `807-830`). |

## 1. Method

- Locked V5.2 worktree `_worktrees/pr49_corpus_rebenchmark_20261208` @ `699b8aa…`, imported via `PYTHONPATH=<worktree>\src`. Probe scripts live outside the repository in a scratch directory; no project file was modified.
- **Probe A (CPU):** a fresh output directory, then `cProfile.runcall(process_paper, <staging input>, 10.1002_adfm.201804975, <fresh output>, <L5 defaults>)` with `ocr=False`, render scale 1.5, memory soft/hard 1434/1843 MiB, temp-disk 2048 MiB. The paper is the worst L5 regression (L2 5 s → L5 497 s, **99.4×**; `10.1002_sus2.70102` is second at **27.5×**). The stats dump was ranked by `cumtime` and `tottime`.
- **Probe B (vector):** exactly the 75 MAIN figures, figure bboxes and native page evidence used by the L5 recheck (`vector_candidate_recheck.py` logic: `source_media_asset_metadata.bbox` for all 75). Each gate of `vector_path_candidates()` was re-walked by an instrumented mirror of the source; the mirror's accepted count equals the real function on **75/75 figures** (0 candidates). The same walk was repeated with the bbox y-flipped into PDF page space.

## 2. Probe A — CPU profile (1 paper, OCR off)

Run: **228.17 s** under cProfile, `COMPLETED_WITH_REVIEW` / `NEEDS_REVIEW`, 22 figures, 57 panels, 62 series. (The L5 batch wall for the same paper was 497 s; absolute seconds differ with batch conditions, the hotspot shares are the finding.)

### 2.1 Top 25 by cumulative time

| Rank | Function | Location | Calls | Tottime (s) | Cumtime (s) |
|---|---|---|---|---:|---:|
| 1 | process_paper | src/scientific_figure_data/pipeline.py:2335 | 1 | 0.025 | 228.171 |
| 2 | detect_panel_regions | src/scientific_figure_data/panel_segmentation.py:118 | 5 | 0.106 | 223.046 |
| 3 | detect_plot_box_candidates | src/scientific_figure_data/plot_region.py:129 | 102 | 9.855 | 219.653 |
| 4 | \<method 'reduce' of 'numpy.ufunc' objects\> | ~:0 | 1723086 | 180.195 | 180.195 |
| 5 | \<method 'max' of 'numpy.ndarray' objects\> | ~:0 | 26456 | 0.097 | 83.415 |
| 6 | _amax | numpy/_core/_methods.py:42 | 26456 | 0.033 | 83.318 |
| 7 | \<method 'min' of 'numpy.ndarray' objects\> | ~:0 | 23497 | 0.102 | 82.893 |
| 8 | _amin | numpy/_core/_methods.py:46 | 23497 | 0.035 | 82.790 |
| 9 | \<method 'mean' of 'numpy.ndarray' objects\> | ~:0 | 1668732 | 1.536 | 29.827 |
| 10 | _mean | numpy/_core/_methods.py:118 | 1668761 | 6.411 | 28.292 |
| 11 | \<method 'astype' of 'numpy.ndarray' objects\> | ~:0 | 25990 | 6.587 | 6.587 |
| 12 | _count_reduce_items | numpy/_core/_methods.py:76 | 1668761 | 5.176 | 5.877 |
| 13 | \<built-in method builtins.any\> | ~:0 | 24250 | 0.190 | 4.810 |
| 14 | \<genexpr\> | src/scientific_figure_data/plot_region.py:473 | 1072150 | 0.521 | 4.614 |
| 15 | intersection_over_union | src/scientific_figure_data/plot_region.py:461 | 1069462 | 2.404 | 4.093 |
| 16 | save | PIL/Image.py:2457 | 112 | 0.003 | 3.431 |
| 17 | _save | PIL/PngImagePlugin.py:1307 | 112 | 0.004 | 3.378 |
| 18 | _save | PIL/ImageFile.py:629 | 112 | 0.002 | 3.368 |
| 19 | _encode_tile | PIL/ImageFile.py:657 | 112 | 0.003 | 3.365 |
| 20 | \<method 'encode' of 'ImagingEncoder' objects\> | ~:0 | 2543 | 3.003 | 3.003 |
| 21 | \<built-in method builtins.max\> | ~:0 | 12269448 | 2.049 | 2.050 |
| 22 | _extract_panel | src/scientific_figure_data/pipeline.py:1041 | 57 | 0.017 | 1.393 |
| 23 | load | PIL/ImageFile.py:274 | 437 | 0.015 | 1.223 |
| 24 | \<method 'decode' of 'ImagingDecoder' objects\> | ~:0 | 1117 | 1.127 | 1.127 |
| 25 | build_panel_comparison_sheet | src/scientific_figure_data/reconstruction.py:214 | 1 | 0.004 | 1.049 |

Top 10 by tottime: `numpy.ufunc.reduce` 180.195 s (1,723,086 calls), `detect_plot_box_candidates` 9.855 s, `ndarray.astype` 6.587 s, `_mean` 6.411 s, `_count_reduce_items` 5.176 s, `ImagingEncoder.encode` 3.003 s, `intersection_over_union` 2.404 s, `builtins.max` 2.049 s, `ndarray.mean` 1.536 s, `ImagingDecoder.decode` 1.127 s.

### 2.2 Attribution to exact source lines

`detect_plot_box_candidates` accounts for **96.3%** of the run; its only caller is `detect_panel_regions` (5 calls, 223.05 s = 97.8%), called from `process_paper` at `pipeline.py:2586`. The 102 candidate-detector calls are 5 full-figure preflights (`panel_segmentation.py:244`) plus **97 regional standard/relaxed scans** (`panel_segmentation.py:599` and `614`, driven by the overlapping scan windows built at `558-575`). Average cost: **2.15 s per call**.

Inside the detector (function-level profile mapped onto the source structure):

| Source lines | Operation | Evidence in the profile |
|---|---|---|
| `plot_region.py:290-293` | 4 full-slice `axis_ink/vertical_ink[...] .mean()` per horizontal×vertical pair | **1,668,732 `ndarray.mean` calls**; at 4 per pair this is ≈4.2×10⁵ pair evaluations (derived). `mean` = 29.8 s cum. |
| `plot_region.py:315-322` and `420-427` | `interior.astype(np.int16)` then `interior.max(axis=2) - interior.min(axis=2)` per surviving pair | **26,456 `max` + 23,497 `min` calls = 166.3 s cum (72.9% of the run)**; `astype` 25,990 calls = 6.6 s. Each reduction averages ≈3.2 ms over large RGB interiors. |
| `plot_region.py:470-476` | quadratic dedup of candidate boxes | **1,069,462 `intersection_over_union` calls** (4.1 s) from the generator at `473`; implies candidate lists of ~O(100) per call. |
| `plot_region.py:350-452` | open-axis corner recovery | `contiguous_segments` 0.22 s; not a driver. |

So the 99.4× regression is explained by **repeated raster frame scanning**: `detect_plot_box_candidates` is executed ~20 times per segmented figure over overlapping regions, and each execution performs a quadratic pair loop with per-pair numpy reductions over multi-megapixel arrays. Nothing else in the pipeline comes close (next non-numpy entry: `_extract_panel` 1.39 s cum).

## 3. Probe B — 0/75 vector rejection histogram

75 MAIN figures (4 papers per publisher), all with a native page artifact, all using `media_asset_metadata.bbox`, all page rotation 0. 388 native `PATH` objects in total.

### 3.1 Ordered gate histogram

| Gate (in `vector_path_candidates` order) | Objects / subpaths | Share | Notes |
|---|---:|---:|---|
| non-PATH objects (not counted as paths) | 47,495 | — | TEXT/IMAGE/FORM |
| `segments_truncated` | 0 | 0% | none truncated |
| `stroke_enabled != True` | **350** | **90.2% of paths** | all `False`; `None`: 0 |
| `fill_mode != 0` | **7** | **1.8%** | all `1`; `None`: 0 |
| `alpha == 0` | 0 | 0% | |
| `_parsed_subpaths is None` | **0** | 0% | no unsupported segment type, no pending-Bezier failure |
| passed object gates | 31 | 8.0% | |
| subpaths produced | 31 | 100% | |
| `closed == True` | 0 | 0% | |
| `len(clean) < min_segments (7)` | **31** | **100% of subpaths** | all have exactly **2 points**; 3–6 points: 0 |
| `width <= plot_width * 0.12` | 0 | 0% | never reached |
| `_inside_fraction < 0.85` | 0 | 0% | never reached |
| thin horizontal / vertical line | 0 / 0 | 0% | never reached |
| frame horizontal / vertical | 0 / 0 | 0% | never reached |
| **accepted candidates** | **0** | | verified against the real function 75/75 |

Short-subpath detail requested by the task: **31 short subpaths, length histogram {2: 31, 3: 0, 4: 0, 5: 0, 6: 0}; dashed 0, solid 31 → dashed share 0%.** The 31 surviving strokes are 2-point solid marks: full-width horizontal rules (e.g. `adfm` y≈742.8–743.8, `sus2` y≈51.7–52.7) and short axis ticks. The 7 stroked-but-filled objects are 5-segment beige rectangles (`stroke_rgba=[222,217,201,255]`) in `10.1039_d4cc06288d`. Only **22/75** figures contain any stroked `PATH` at all.

### 3.2 Coordinate-system spot check (3 highest-stroke figures)

| Paper / figure | Page H | Figure bbox (upstream) | IMAGE bounds_pdf | Overlap direct | Overlap y-flipped |
|---|---:|---|---|---:|---:|
| sus2 / MAIN_FIG_P4_02 | 799.37 | [53.89, 34.98, 558.13, 442.26] | [59.89, 363.11, 552.13, 758.39] | 0.200 | **1.000** |
| sus2 / MAIN_FIG_P7_04 | 799.37 | [53.89, 35.07, 557.89, 447.27] | [59.89, 358.10, 551.89, 758.30] | 0.223 | **1.000** |
| advs / MAIN_FIG_P3_01 | 782.36 | [45.52, 26.52, 549.76, 541.29] | [51.52, 247.08, 543.76, 749.84] | 0.585 | **1.000** |

**Confirmed:** the upstream figure bbox uses a **top-left origin** (PyMuPDF convention) while PDFium native geometry is **bottom-left PDF page space**; `y' = page_height − y` makes the bbox coincide exactly with the embedded image. The product pipeline already performs this flip for plot boxes (`pipeline.py:825-830`, `crop_top_pdf = page_height − coords[1]/scale`), but any harness that feeds a figure bbox straight into `vector_path_candidates()` (as the L5 recheck did) is comparing the wrong half of the page. In this corpus the correction does not change the outcome: the walk with the y-flipped bbox produces the **same** counts and still 0 candidates, because every rejection happens before any bbox-dependent gate.

### 3.3 Why the vector path yields nothing

1. **The figures are raster.** After the y-flip, 54/75 figure bboxes contain an embedded `IMAGE` object with ≥0.99 overlap, 3 with 0.5–0.9, 18 with none (text/table-like regions). Plot curves live in the raster pixels, not in native PDF paths.
2. **Native paths are text glyphs and furniture.** 90.2% of `PATH` objects are fill-only (glyph outlines), 1.8% are stroked+filled decorations, and the remaining 8.0% are 2-point solid rules/ticks. There is no stroked multi-point curve path anywhere on these 75 figure pages.
3. **The gates are not the bottleneck.** `_parsed_subpaths` returned successfully for every stroked object (0 failures); no subpath even reached the width/inside/frame checks. Lowering `min_segments` would only turn axis ticks/rules into fake series.
4. **The product path never invokes the selector.** In the L5 run, 0/751 series had `plot_bbox_pdf` and 0 had a `vector_selection` record: `vector_requested` is false everywhere because `_plot_box_to_pdf` returns `None` when `crop_mapping["coordinate_space"]` is `SOURCE_IMAGE_PIXELS` (`pipeline.py:807-830`, `1404-1406`, `1944-1956`).

## 4. Fix targets for online development

**CPU (highest value first):**

1. `src/scientific_figure_data/plot_region.py:290-293` — replace the 4 per-pair slice `.mean()` calls with integral images (prefix sums of `axis_ink` / `vertical_ink` computed once), and prune pair candidates by aspect ratio and minimum area *before* computing any side coverage. This is the largest single source of numpy calls.
2. `src/scientific_figure_data/plot_region.py:315-322` and `420-427` — the global `chroma` plane already exists at `plot_region.py:220-222`; slice it for the interior test instead of recomputing `rgb.max(axis=2) − rgb.min(axis=2)` (and the `.astype(np.int16)`) for every pair. Optionally evaluate chroma on a downsampled interior. Measured cost of these reductions: 166.3 s.
3. `src/scientific_figure_data/plot_region.py:470-476` — replace the O(n²) dedup with a sort-and-sweep or grid-bucketed comparison; it currently performs 1.07M IoU evaluations.
4. `src/scientific_figure_data/panel_segmentation.py:558-575` — the 8 overlapping column windows × up to 2 y-bands generate heavily overlapping scan regions; deduplicate/merge regions and cap how many times the same area is re-analyzed.
5. `src/scientific_figure_data/panel_segmentation.py:599-620` — the relaxed pass re-decodes and re-analyzes the same temporary PNG after the standard pass finds nothing. Reuse the decoded image/ink mask (or merge both threshold sets into one pass). 102 detector calls per paper = 5 preflight + 97 standard/relaxed regional scans.

**Vector:**

6. `src/scientific_figure_data/pipeline.py:1404-1406` with `807-830` — decide explicitly whether native vector extraction is in scope for these papers. Today it is unreachable because PDF-space plot boxes are never produced when the crop mapping is in source-image pixels (0/751 series). If in scope, derive the plot box in PDF space from the page figure bbox + panel geometry, as the render-fallback branch at `pipeline.py:2702-2738` already does.
7. `src/scientific_figure_data/vector_paths.py:258` — do **not** relax `min_segments` (or the other gates) for this corpus: the only stroked, unfilled native paths are 2-point ticks/rules; the missing input is stroked vector curves, not a threshold.
8. Any benchmark or caller that feeds an upstream figure bbox directly into `vector_path_candidates()` must first convert the top-left-origin bbox to PDF space (`y' = page_height − y`), as in `pipeline.py:825-830`.

## 5. Limitations

- Probe A profiles one paper (`10.1002_adfm.201804975`, the worst 99.4× case). The `sus2` 27.5× case was not profiled separately; it shares the same segmentation call chain.
- cProfile reports function-level costs; the line-level attribution above is derived from call counts and the source structure (marked "derived" where it is an inference).
- cProfile adds overhead; absolute seconds differ from the L5 batch wall time (228 s vs 497 s for the same paper), so shares rather than seconds are the robust result.
- Probe B uses the same 16-paper corpus; 54/75 figures are raster-backed, so the 0/75 conclusion is a statement about this corpus.
- The y-flip counterfactual changes only bbox-dependent gates; it cannot rescue paths rejected earlier for style or length.

## 6. Integrity

- No project source, test or config file was modified. Only git worktrees were added, and all probe scripts ran from a scratch directory outside the repository.
- The paper corpus was read-only; no PDF or full-paper screenshot is committed. Absolute local roots are omitted or sanitized in the evidence.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51` with `stash@{0}` intact.
