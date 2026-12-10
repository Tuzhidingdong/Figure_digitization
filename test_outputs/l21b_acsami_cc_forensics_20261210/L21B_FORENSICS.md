# L21b - Forensics: ACSAMI frame-01 "regression" and Chem. Commun. P3_04 <=200 non-trigger

**Scope**: read-only comparison of the L20 (`PR #79` @ `0a27690`) and L21 (`PR #84` @ `2732be9`) local outputs for
`10.1021_acsami.4c15737 / MAIN_FIG_P6_05 / auto-frame-01` and `10.1039_d3cc03147k / MAIN_FIG_P3_04 / auto-01`.
No source, test or configuration was modified. No PDF, full text or screenshot is included.

---

## 1. ACSAMI `MAIN_FIG_P6_05 / auto-frame-01`

### Conclusion

**The reported regression does not reproduce.** L20 and L21 have identical per-series calibration metadata for
this panel:

| Run | Dual (X+Y) | Y-only | None |
|---|---:|---:|---:|
| L20 (`0a27690`) | 1 | 3 | 1 |
| L21 (`2732be9`) | 1 | 3 | 1 |

- The dual series keeps `x_calibration = CALIBRATED_NUMERIC` with anchors `0@85.5, 100@159.5` in **both** runs.
- The Y anchors are `12/9/6/3` in both runs: L20 pixels `63.8 / 115.4 / 168.2 / 220.4`, L21 pixels
  `64.0 / 115.67 / 168.67 / 220.83`. The small shift is the only effect of the 2.5 -> 3.0 upscale change.

### Rescue evidence

| Field | L20 | L21 |
|---|---|---|
| Rescue status | `CALIBRATION_RESCUED` | `CALIBRATION_RESCUED` |
| New Y ticks | 4 | 4 |
| Y strip bbox | `[0,21,68,258]` | `[0,21,68,258]` |
| Strip OCR records | 5 | 5 |
| Upscale | 2.5 | 3.0 |
| Tiling | n/a | `tile_count=1`, `tiling=NONE` |
| Y tokens | `12` 0.99998, `9` 0.99831, `6` 0.99996, `3` 0.99997 | `12` 0.99999, `9` 0.99957, `6` 0.99998, `3` 0.99999 |
| Y consensus | 4 selected / 5 eligible, outlier `120` (`NON_MONOTONIC_OR_NONLINEAR_OUTLIER`) | identical |

### Code delta PR #79 -> PR #84 (`pipeline.py::_run_axis_margin_strip_ocr`, line 50)

- `upscale` 2.5 -> **3.0** (`pipeline.py:56`).
- Tiling was added (`pipeline.py:97-119`), but it only applies when `aspect_ratio > 4.0` (`:102`). The ACSAMI Y
  strip aspect ratio is `68 / 237 = 0.287`, so it is a **single tile** - tiling is not involved.
- `ImageEnhance.Contrast(...).enhance(1.8)` was **removed**; the strip is now grayscale + 20 px white padding
  (`pipeline.py:201`) before scaling.

### Verdict

The removal of `Contrast(1.8)` and the tiling change did **not** lose the rescued Y ticks - the Y calibration is
still present with the same values. The apparent L20 -> L21 regression is a **metric mismatch between two
reports**, not a bundle change: the L20 table listed calibration-status groups ("1 dual + 3 Y"), while the L21
table's `calibrated series` column counts series that have numeric `(x, y)` point pairs (0 in both runs).
No fix is needed for the Y rescue; the remaining gap for this panel is X calibration on the 3 Y-only series.

---

## 2. Chem. Commun. `MAIN_FIG_P3_04 / auto-01`

### Panels produced in L21

| panel_id | bbox | crop (W,H) | plot_box | plot_detection |
|---|---|---|---|---|
| `auto-01` | `[0,0,619,262]` | `(619,262)` | `None` | `NEEDS_REVIEW` / `NO_UNAMBIGUOUS_RECTANGULAR_FRAME`, `horizontal_candidates=0`, `vertical_candidates=0`, source `RELAXED_178_THRESHOLD_NO_CANDIDATE`, `candidate_detection_reason=NO_PLOT_FRAME_CANDIDATE_PASSED_GEOMETRY` |
| `auto-02` | `[0,262,619,657]` | `(619,395)` | `None` | not run - `SKIPPED_NON_TARGET_SIBLING_PANEL` |

### Why `RELAXED_200_THRESHOLD_FALLBACK` did not trigger

`relaxed_200_fallback()` is called at `plot_region.py:515` when the 178 pass returns zero candidates. It returns
`None` because of the four-sided support test at **`plot_region.py:355-367`** (per-side minimum `0.90` at
**line 363**): the 200-luminance candidate pass returns **7 candidates**, and **none** has all four sides >= 0.90.

Best per-side coverage across the 7 candidates:

| Side | Best value | Required |
|---|---:|---:|
| top | 0.338 | 0.90 |
| bottom | 0.669 | 0.90 |
| left | 0.552 | 0.90 |
| right | 0.664 | 0.90 |

So the flow is: `plot_region.py:515` -> `relaxed_200_fallback` -> candidates filtered by `has_strong_four_sided_support` (`355-367`) -> empty list -> `return None` at **`plot_region.py:391-392`** -> original `RELAXED_178_THRESHOLD_NO_CANDIDATE` result is preserved.

The candidate detector's side coverage is a 3-row integral mean (`_integral_mean(axis_integral, top-1, top+2, left, right)`), which dilutes a thin axis line. The earlier L20b probe that found a clean `[68,49,305,214]` frame at luminance 200 used the **strict** `detect_plot_box(dark_threshold=200)` path (single-row coverage, 0.62 threshold), which is a different code path from the candidate detector used by T41. That is why the L20b result is not reachable by this fallback.

### Fix recommendation

- `plot_region.py:355-367`: for the 200-luminance fallback, either lower the four-side bar (e.g. 0.60) when exactly one candidate is unique and continuous, or compute side support as the max over the 3-row band instead of the mean, so thin axes are not diluted.
- Alternatively, when the candidate-based 200 pass has no strong candidate, fall back to the strict 200-threshold ranking and accept only a unique frame with side coverage >= 0.62 (the L20b path), keeping the same fail-closed rule when it is ambiguous.
- `panel_segmentation.py`: `P3_04` is a multi-row figure; splitting it into its real subplots would remove the ambiguity at the source.

## 3. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l21b_acsami_cc_forensics_20261210/`.
- `L21B_DIAGNOSTICS.json` contains only coordinates, short OCR text, confidence values and diagnostics
  (longest string 186 chars, a local file path). No image data and no paper text.
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
