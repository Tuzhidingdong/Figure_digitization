# L22b - Forensic dump: the 3 remaining blockers in L22

**Scope**: read-only inspection of the L22 V5.3.9 RC output (`PR #89` @ `5652a74`) for the three blockers that
keep papers out of `READY_FOR_CAUSAL_REVIEW`. No source, test or configuration was modified. No PDF, full text
or screenshot is included. Raw numbers and diagnostics are in `L22B_DIAGNOSTICS.json`.

---

## 1. Chem. Commun. `AZIB-CE-05` / `MAIN_FIG_P3_04 / auto-01` - why no Y calibration?

### Geometry

| Field | Value |
|---|---|
| Crop `(W, H)` | `(619, 262)` |
| `panel_layout.plot_box` | `None` (not propagated) |
| Effective plot frame (from `plot_detection`) | `[68, 80, 306, 214]` |
| Margins from the frame | left `68`, top `80`, right `313`, bottom `48` |

### Y-axis evidence

- Rescue: attempted `y`, strip bbox `[16, 75, 154, 219]`, upscale `3.0`, `tile_count=1`, `tiling=NONE`, **12 OCR records**.
- `y_left`: `ROBUST_LINEAR_CONSENSUS_SELECTED`, **6 selected / 6 eligible**, `column_selection=VERTICAL_COLUMN_SELECTED`, **0 outliers**.
- `y_right`: `ROBUST_LINEAR_CONSENSUS_SELECTED`, **6 selected / 6 eligible**, `column_selection=VERTICAL_COLUMN_SELECTED`, 0 outliers.
- Both sides yield essentially the same anchors:
  - LEFT `100@76, 80@104, 60@131.5, 40@159.5, 20@187, 0@214`
  - RIGHT `100@76, 80@104, 60@131.5, 40@159.5, 20@186.5, 0@213.5`
- `y_calibration` is nevertheless `None` for the series because **two Y sides are calibrated** and
  `y_axis_side` is `UNASSIGNED` -> `AMBIGUOUS_DUAL_Y_AXIS_SERIES_ASSOCIATION` (`pipeline.py:2456-2457` and `2561-2564`).

### Read-only OCR probe (left region, 20 px white border, 3x)

Reads `120` (0.99999), `100` (0.99998), `80` (0.99999), `60` (0.99999), `40` (0.87233), `20` (1.0), `0` (0.99937)
at `x ~52-59`, `y 49-214`.

### Answer

The Y ticks **are inside the strip**, OCR **did read them**, and they were **not rejected** by column alignment or
linear consensus (both sides selected 6 anchors). The blocker is the **dual-side association ambiguity** at the
calibration step. This is a pure bookkeeping failure: the two Y axes are the same numeric axis within 0.5 px.

**Fix (`pipeline.py:2453-2464`, `2557-2564`)**: when LEFT and RIGHT calibrations are numerically equivalent
(same value set and slope/intercept within ~1%), select LEFT deterministically instead of reporting
`AMBIGUOUS_DUAL_Y_AXIS_SERIES_ASSOCIATION`; only keep the ambiguity when the two sides genuinely differ.

---

## 2. ACSAMI `AZIB-CE-04` / `MAIN_FIG_P6_05 / auto-frame-02` - why Y uncalibrated and 48 conflicts?

### 2a Y axis vs the successful X axis

| Field | X (success) | Y left (failure) |
|---|---|---|
| status | `ROBUST_LINEAR_CONSENSUS_SELECTED` | `AMBIGUOUS_SLOPE_SCALE_COMPETITION` |
| input / eligible / selected | 12 / 12 / **7** | 11 / 10 / **0** |
| consensus fraction | 1.0 (min 0.65) | 0.0 (min 0.65) |
| disambiguation | `PRIMARY_FRAME_SPAN_DOMINANCE`, basis `PIXEL_SPAN_DOMINANCE` | `None`, basis `None` |
| scale clusters | 2: slope 2.748 (7 pts, span 655, cov 0.579, spine 17.07); slope 0.696 (5 pts, span 345, cov 0.305, spine 15.5) | 2: slope -0.572 (5 pts, span 209.5, cov 0.345, spine 17.1); slope -0.00162 (5 pts, span 246, cov 0.405, spine 23.73) |

The Y diagnostic has `axis_span_pixels=607`, `spine_pixel=90`, `geometry_selection.selected_index=null`.
It is blocked inside **`_primary_frame_scale_selection` (`axis_text.py:189-304`)** by both branches:

- **Branch A (`axis_text.py:268-274`)**: broadest `coverage_fraction = 0.405 < 0.45` -> fail
  (and span ratio `246 / 209.5 = 1.174 < 1.35`).
- **Branch B (`axis_text.py:288-296`)**: `distance_gap = 23.73 - 17.1 = 6.63` but
  `required_gap = max(12, 607 * 0.08) = 48.56` -> fail.

The two Y scales are different physical quantities (CE `0-120%` and voltage `-0.2..0.2 V`) that happen to share
one column. The selector demands decisive frame geometry before choosing one; here neither scale is geometrically
dominant, so it correctly stays fail-closed and `_select_vertical_column`'s 10 anchors never become a Y calibration.

**Fix**: for Y, prefer a scale by physical plausibility (CE scale when the target is CE) or by the axis-title side,
and expose both scales as separate alternatives; do not require a 48.6 px spine gap on a 607 px axis.

### 2b Caption subclause binding

- The caption has **5 `_PANEL_MARKER` clauses**.
- Only clause 0 (`the Coulombic efficiency (CE)`) passes `target_selection` (caption-include + y-axis patterns).
  Clause 1 (`charge-discharge cycle curves, and`) matches only `x_axis_patterns`; clauses 2-4 match nothing.
- Because exactly **one** clause matched, `extract_profile_matched_caption_clauses` takes the
  `len(matched_clauses) == 1` branch and returns **`PROFILE_MATCHED_SUBCLAUSE`** (`condition_binding.py:284-285`).
  The `OCR_DISAMBIGUATED_SUBCLAUSE` branch (`condition_binding.py:286-293`) is only reached with **more than one**
  matched clause, so it is not a failure - it simply does not apply here.
- Panels: `auto-frame-01` label `A`, `auto-frame-02` label `B`; `panel_caption_clause_provenance` is not stored in
  the bundle for either panel (traceability gap).

### 2c The 48 condition conflicts

They are figure-level `areal_capacity`, `current_density` and `cell_configuration` values with several competing
numbers in the same figure (e.g. `1 mAh cm-2`, `5 mA cm-2`, `Zn||Cu`). They are independent of the caption
subclause: the clause only supplies the CE identity, not those numeric values.

---

## 3. Nano Letters `AZIB-CE-03` / `MAIN_FIG_P20_05` - why was the split not performed?

### Panel records

| panel_id | bbox | plot_box | `failed_panel_plot_frame_split` |
|---|---|---|---|
| `auto-01` | `[0, 0, 1336, 611]` | `None` | absent |
| `auto-02` | `[0, 611, 1336, 977]` | `None` | absent |
| `1` (SI P12_04) | `None` | `None` | absent |
| `1` (SI P17_10) | `None` | `None` | absent |

The split diagnostics are **not persisted** anywhere in the NL output (searched every JSON/MD/CSV/TXT); only
`panels` is written to `panel_layout.json`.

### Replay of `_split_failed_panel_plot_frames` on the saved crops

| Step | `auto-01` | `auto-02` |
|---|---|---|
| `detect_plot_box` | `NEEDS_REVIEW` / `MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES` | same |
| raw candidates at 178 | 15 | 24 |
| pass `min(side_coverage) >= 0.90` | **0** | **0** |
| raw candidates at 200 | 15 | 24 |
| pass `min(side_coverage) >= 0.90` | **0** | **0** |
| pooled (IoU-dedup) | **0** | **0** |
| blocked at | `panel_segmentation.py:199` (`len(pooled_candidates) < 2`) | same |

The independence test (`panel_segmentation.py:212-216`, IoU >= 0.10 or containment) is **never reached**.

### Answer

The split dies at **`panel_segmentation.py:167`**: `if min(side_coverage.values()) < 0.90: continue`.
Both panels are mosaics of several side-by-side subplots; each candidate frame is open or partial, so no candidate
has all four sides at >= 0.90 (at either 178 or 200). With zero pooled candidates the code exits at line 199.

**Fix**: the 0.90 four-sided bar is too strict for multi-subplot panels where frames are open/partial - consider
0.70-0.80 with uniqueness and `_frame_side_support` continuity, or seed the split from the native closed PATH
rectangles (`page_0020_native.json` has 12 closed rectangles, including `[72,381,540,720]`). Also persist
`failed_panel_plot_frame_split` diagnostics so this is auditable from the output.

---

## 4. Cross-cutting conclusion

None of the three blockers is an OCR availability problem: the tokens are read at high confidence in all three
cases. The precise blockers are (1) dual-Y-side bookkeeping, (2) multi-scale competition in
`_primary_frame_scale_selection`, and (3) the 0.90 side-coverage filter in the fallback subplot splitter.
`READY_FOR_CAUSAL_REVIEW` remains **2 / 13**.

## 5. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l22b_remaining_three_blockers_20261210/`.
- `L22B_DIAGNOSTICS.json` contains only coordinates, short OCR text, scores and diagnostics (no image data,
  no paper text).
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
