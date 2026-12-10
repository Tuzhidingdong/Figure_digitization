# L20b - Pixel forensics: why Nano Letters and Chem. Commun. CE figures fail plot-frame detection

**Scope**: read-only inspection of the L20 V5.3.7 RC output
`C:\Users\Administrator\AppData\Local\Temp\opencode\l20_20261210\output\v537_rc_acceptance_20261210\standard_deep_temp_run_01\papers`
(implementation `0a276907ef29808ad439161db61a4dde656286ca`) and the L9 input preprocessing package. No source, test or configuration was modified. No PDF, full text or screenshot is included.

**Figures**: `AZIB-CE-03` (`10.1021_acs.nanolett.2c02514`) `MAIN_FIG_P20_05`; `AZIB-CE-05` (`10.1039_d3cc03147k`) `MAIN_FIG_P3_04` and `MAIN_FIG_P3_05`.

All projections below are exact counts from the saved images. `H` = longest contiguous horizontal dark run (row, x range, length, fraction of image width); `V` = the same for the longest vertical run.

---

## 1. AZIB-CE-03 - `MAIN_FIG_P20_05` (Nano Letters)

### 1.1 Size and recorded plot detection

| Variant | Image size (W,H) | `plot_detection` |
|---|---|---|
| parent `MAIN_FIG_P20_05.png` | (1336, 977) | - |
| `auto-01` | (1336, 611) | `NEEDS_REVIEW` / `MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES`, `horizontal_candidates=0`, `vertical_candidates=1`, boxes `[111,316,769,574]`, `[119,316,494,480]`, `[119,316,694,480]`, `[119,316,494,563]`, source `RELAXED_178_THRESHOLD_AMBIGUOUS`, `dominance_rejected=NO_UNAMBIGUOUS_DOMINANT_FRAME` |
| `auto-02` | (1336, 366) | same reason, `horizontal_candidates=0`, `vertical_candidates=5`, boxes `[118,28,762,281]`, `[417,28,762,276]`, `[118,107,762,276]`, `[417,107,762,276]` |

`plot_box` is `None` for both panels.

### 1.2 Dark-pixel projections

| Variant | Threshold | Longest H run | Longest V run | rows >=50% | cols >=50% |
|---|---|---|---:|---:|---:|
| parent | <=165 | row 887, x 110-770, 661 (49.5%) | col 1295, y 612-897, 286 (29.3%) | 0 | 0 |
| parent | <=178 | row 887, x 110-771, 662 (49.6%) | col 1295, y 612-897, 286 (29.3%) | 0 | 0 |
| parent | <=200 | row 887, x 110-771, 662 (49.6%) | col 1295, y 612-898, 287 (29.4%) | 0 | 0 |
| parent | <=220 | row 887, x 109-771, 663 (49.6%) | col 1295, y 611-898, 288 (29.5%) | 0 | 0 |
| `auto-01` | <=165 | row 317, x 111-768, 658 (49.3%) | col 961, y 308-566, 259 (42.4%) | 0 | 0 |
| `auto-01` | <=178 | row 317, x 111-768, 658 (49.3%) | col 119, y 315-573, 259 (42.4%) | 0 | 0 |
| `auto-01` | <=200 | row 563, x 112-772, 661 (49.5%) | col 119, y 315-573, 259 (42.4%) | 0 | 0 |
| `auto-01` | <=220 | row 563, x 111-772, 662 (49.6%) | col 961, y 307-566, 260 (42.6%) | 0 | 0 |
| `auto-02` | <=165 | row 276, x 110-770, 661 (49.5%) | col 1295, y 1-286, 286 (78.1%) | 0 | 6 |
| `auto-02` | <=178 | row 276, x 110-771, 662 (49.6%) | col 1295, y 1-286, 286 (78.1%) | 0 | 7 |
| `auto-02` | <=200 | row 276, x 110-771, 662 (49.6%) | col 1295, y 1-287, 287 (78.4%) | 0 | 8 |
| `auto-02` | <=220 | row 276, x 109-771, 663 (49.6%) | col 1295, y 0-287, 288 (78.7%) | 0 | 12 |

### 1.3 Which failure class?

**Multi-subplot interference, not brightness and not thin lines.**

- The lines are already dark at `<=165` (661 px run); raising the threshold to 220 adds only 2 px. `luminance > 178` is **not** the cause.
- The lines are not thin/anti-aliased away: contiguous runs of 661 px exist.
- It is not pure scatter / no axis: long horizontal and vertical lines exist.
- The horizontal line spans only ~50% of the image width, so no row reaches `minimum_side_coverage = 0.62` (`plot_region.py:370`) -> `horizontal_candidates = 0`. `auto-02` has 6-12 full-height vertical lines, i.e. several side-by-side subplot spines inside one panel crop. The panel crop (a horizontal half of the figure) still contains 2+ subplots.

### 1.4 Read-only probes

| Probe | parent | `auto-01` | `auto-02` |
|---|---|---|---|
| `detect_plot_box` at 165 / 178 / 200 / 220 | all `MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES` | all multiple | all multiple |
| `detect_plot_box_candidates` default / relaxed / very relaxed | 12 / 11 / 2 | 6 / 3 / 0 | 4 / 7 / 5 |

No threshold produces a unique frame. Relaxing brightness alone cannot fix this; the panel must be split.

### 1.5 Native vector paths

`page_0020_native.json`: 101 objects (87 TEXT, 12 PATH, 2 IMAGE). All 12 PATHs are closed 5-segment rectangles (`MOVE_TO` + 4x `LINE_TO`): one large `[72,381,540,720]` (468x339 PDF pt, a plausible plot frame) and 11 stacked bands ~470x14 PDF pt at y = 367, 346, 325, ... 160. `plot_region.py` never reads native objects (it is raster-only), and `vector_paths.py` uses PATH objects only as trace candidates while explicitly excluding "plot-frame edges, and grid-like lines" (`vector_paths.py:226`). So the native rectangle cannot rescue frame detection.

### 1.6 Fix recommendation

- Split multi-subplot horizontal bands in `panel_segmentation.py` (or allow `detect_plot_box` to return the union frame when several parallel frames share the same outer bounds).
- `plot_region.py:370/374`: when multiple parallel spines exist, the 0.62 side-coverage threshold on the full crop rejects every subplot; either evaluate each subplot window separately or lower the threshold only when the retained line is one of several parallel, evenly spaced frames.
- Optionally seed the frame from the native closed rectangle `[72,381,540,720]` via a new native hint in `pipeline.py` (read-only finding; no code change in this task).

---

## 2. AZIB-CE-05 - `MAIN_FIG_P3_04` (Chem. Commun.)

### 2.1 Size and recorded plot detection

| Variant | Image size (W,H) | `plot_detection` |
|---|---|---|
| parent `MAIN_FIG_P3_04.png` | (619, 657) | - |
| `auto-01` | (619, 262) | `NEEDS_REVIEW` / `NO_UNAMBIGUOUS_RECTANGULAR_FRAME`, `horizontal_candidates=0`, `vertical_candidates=0`, source `RELAXED_178_THRESHOLD_NO_CANDIDATE`, `candidate_detection_reason=NO_PLOT_FRAME_CANDIDATE_PASSED_GEOMETRY` |
| `auto-02` | (619, 395) | sibling skipped (`SKIPPED_NON_TARGET_SIBLING_PANEL`) |

`plot_box` is `None`.

### 2.2 Dark-pixel projections

| Variant | Threshold | Longest H run | Longest V run | rows >=50% | cols >=50% |
|---|---|---|---:|---:|---:|
| parent | <=165 | row 262, x 78-581, 504 (81.4%) | col 82, y 262-408, 147 (22.4%) | 60 | 0 |
| parent | <=178 | row 403, x 78-582, 505 (81.6%) | col 82, y 262-408, 147 (22.4%) | 61 | 0 |
| parent | <=200 | row 403, x 77-582, 506 (81.7%) | col 82, y 262-408, 147 (22.4%) | 61 | 0 |
| parent | <=220 | row 262, x 77-582, 506 (81.7%) | col 67, y 49-217, 169 (25.7%) | 63 | 0 |
| `auto-01` | <=165 | row 75, x 168-305, 138 (22.3%) | col 319, y 19-43, 25 (9.5%) | 0 | 0 |
| `auto-01` | <=178 | row 75, x 168-305, 138 (22.3%) | col 362, y 120-217, 98 (37.4%) | 0 | 0 |
| `auto-01` | <=200 | row 214, x 65-306, 242 (39.1%) | col 305, y 80-215, 136 (51.9%) | 0 | 3 |
| `auto-01` | <=220 | row 49, x 359-600, 242 (39.1%) | col 67, y 49-217, 169 (64.5%) | 0 | 6 |
| `auto-02` | <=165 | row 0, x 78-581, 504 (81.4%) | col 82, y 0-146, 147 (37.2%) | 60 | 0 |
| `auto-02` | <=178 | row 141, x 78-582, 505 (81.6%) | col 82, y 0-146, 147 (37.2%) | 61 | 0 |
| `auto-02` | <=200 | row 141, x 77-582, 506 (81.7%) | col 82, y 0-146, 147 (37.2%) | 61 | 0 |
| `auto-02` | <=220 | row 0, x 77-582, 506 (81.7%) | col 82, y 191-338, 148 (37.5%) | 63 | 0 |

### 2.3 Which failure class?

**Multi-row subplot interference plus light/thin vertical axes (both).**

- The parent has 60-63 rows with a >=50%-width horizontal line: this is a stacked multi-row figure, not one plot. Vertical lines never reach 50% of the height (22-26%), so no row/column pair forms a full rectangle.
- `auto-01`: at 165 the horizontal line is only 22% of the width and the vertical line 9.5%; the vertical line reaches 52% only at threshold 200. The axis ink here is in the **178-200** range, i.e. lighter than the relaxed 178 threshold.
- Not pure scatter: long horizontal lines exist. Not a closed frame: vertical support is short.

### 2.4 Read-only probes

| Probe | parent | `auto-01` | `auto-02` |
|---|---|---|---|
| `detect_plot_box` 165 | `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` | `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` | `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` |
| 178 | same | same | `MULTIPLE_SIMILAR_PLOT_FRAME_CANDIDATES` |
| 200 | same | **`PROVISIONAL_PLOT_BOX` `[68,49,305,214]`, sides top 0.99 / bottom 1.00 / left 0.92 / right 0.98** | multiple |
| 220 | same | `PROVISIONAL_PLOT_BOX` `[68,50,599,214]`, sides 0.91 / 0.91 / 1.00 / 0.98 | multiple |
| candidates default / relaxed / very relaxed | 0 / 0 / 11 | 0 / 0 / 7 | 0 / 0 / 9 |

So for `auto-01` a **unique clean frame exists at threshold 200** with side coverage 0.92-1.00; the 178 fallback is simply too strict for this figure. The parent remains ambiguous at every threshold because it contains several stacked plots.

### 2.5 Native vector paths

`page_0003_native.json`: 223 objects (211 TEXT, 2 PATH, 7 FORM, 3 IMAGE). The 2 PATHs are closed thin rectangles `[42.0,352.5,292.5,355.0]` and `[302.8,406.0,553.3,408.5]` (249x1.5 PDF pt each) - they look like horizontal axis rules/underlines, not a complete frame. They are not consumed by `plot_region.py`; `vector_paths.py` would treat them as grid-like/frame edges and exclude them (`vector_paths.py:226`).

### 2.6 Fix recommendation

- `plot_region.py:692` (`dark = luminance <= 178.0` in the relaxed candidate pass): make the fallback threshold adaptive - if 178 yields no candidate and 200 yields exactly one continuous frame with all side coverages >= 0.90, accept it (as the probe shows for `auto-01`).
- `plot_region.py:370/374`: the 0.62 side-coverage gate is applied to the full crop; for multi-row panels, segment rows first (the parent has 60+ long horizontal lines).
- `panel_segmentation.py`: split `MAIN_FIG_P3_04` into its stacked subplots instead of one 619x262 top band.

---

## 3. AZIB-CE-05 - `MAIN_FIG_P3_05` (Chem. Commun.)

### 3.1 Size and recorded plot detection

| Variant | Image size (W,H) | `plot_detection` |
|---|---|---|
| parent = whole-figure panel `1` | (1506, 93) | `NEEDS_REVIEW` / `NO_UNAMBIGUOUS_RECTANGULAR_FRAME`, `horizontal_candidates=0`, `vertical_candidates=0`, source `RELAXED_178_THRESHOLD_NO_CANDIDATE`, `candidate_detection_reason=IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES` |

### 3.2 Dark-pixel projections

| Threshold | Longest H run | Longest V run | rows >=50% | cols >=50% |
|---|---|---|---|---:|---:|
| <=165 | row 12, x 159-662, 504 (33.5%) | col 911, y 0-38, 39 (41.9%) | 0 | 0 |
| <=178 | row 12, x 159-662, 504 (33.5%) | col 911, y 0-38, 39 (41.9%) | 0 | 0 |
| <=200 | row 12, x 158-662, 505 (33.5%) | col 911, y 0-38, 39 (41.9%) | 0 | 0 |
| <=220 | row 12, x 158-663, 506 (33.6%) | col 911, y 0-38, 39 (41.9%) | 0 | 0 |

### 3.3 Which failure class?

**Neither brightness nor anti-aliasing: the image is a 93-px-tall strip below the hard minimum height.**

`detect_plot_box_candidates()` returns at `plot_region.py:633-639` when `original_width < 100 or original_height < 100`; here `H = 93 < 100`, so it returns `IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES` before any line analysis. The projections also show no full axis (33% width, 42% height, dark fraction 5-8%), consistent with a thin multi-panel row rather than a single plot.

### 3.4 Read-only probes

| Probe | Result |
|---|---|
| `detect_plot_box` at 165 / 178 / 200 / 220 | all `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` |
| `detect_plot_box_candidates` default / relaxed / very relaxed | all return the early `IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES` (no candidates) |

No threshold can fix this; the 100-px guard is hit first.

### 3.5 Native vector paths

The same `page_0003_native.json` applies (the figure is on that page). It has 2 thin closed PATH rectangles (axis-rule-like) but no complete frame; `plot_region.py` does not consume native objects.

### 3.6 Fix recommendation

- Do not simply lower the 100-px guard. Either split the 1506x93 strip into sub-images that are each >=100 px in both dimensions before frame detection, or classify it as a non-plot strip (`IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES` is arguably the correct conservative answer).
- If the strip is a real row of small CE plots, `panel_segmentation.py` should emit each sub-plot separately (each would then be large enough).

---

## 4. Cross-figure summary

| Figure | Size (parent) | Axis dark at 165? | Axis full-length? | Recorded reason | Root cause | Threshold probe |
|---|---|---|---|---|---|---|
| NL `P20_05` | 1336x977 | yes | no (~50% width, multiple spines) | `MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES` | multi-subplot interference | no unique frame at any threshold |
| CC `P3_04` | 619x657 | partially (auto-01 needs ~200) | no (vertical 22%) | `NO_UNAMBIGUOUS_RECTANGULAR_FRAME` | multi-row + light/thin axes | unique frame at 200 for auto-01: `[68,49,305,214]` |
| CC `P3_05` | 1506x93 | n/a | no | `IMAGE_TOO_SMALL_FOR_PLOT_FRAME_CANDIDATES` | image height 93 < 100 hard guard (`plot_region.py:633`) | none possible |

## 5. Integrity

- Read-only: no project source, test or configuration was modified. This branch only adds `test_outputs/l20b_zero_point_frame_forensics_20261210/`.
- `FRAME_PROBES.json` contains only numeric projections and probe results (no image data, no paper text).
- No PDF, full text or screenshot is committed.
- The original workspace and `stash@{0}` were not touched.
