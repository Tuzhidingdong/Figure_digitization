# L10 micro-diagnostic on L9 CE figures - Y calibration and marker extractor

**Source run:** L9 official run (short staging root, sanitized here as `<L9_OUTPUT>`), V5.3.1 RC PR #56 @ `c714ebb8c32bc2d06fb0754e3f5dc9cb6413d02b`, profile `example_azib_ce`, OCR on.
**Papers examined:** `AZIB-CE-02` (`10.1016_j.cej.2024.154795`, `MAIN_FIG_P5_01`), `AZIB-CE-04` (`10.1021_acsami.4c15737`, `MAIN_FIG_P6_05`), `AZIB-CE-05` (`10.1021_acs.nanolett.2c02514`, `MAIN_FIG_P20_05`).
**Method:** read-only parsing of L9 JSON plus a read-only OCR rerun on the saved panel crops (external RapidOCR 3.10, same engine as the run). No source, test or config was modified.
**Evidence branch:** `report/l10-ce-calibration-marker-audit-20261208` (base `c714ebb`). **Date:** 2026-12-08.

## 0. Headline

1. **Y calibration 0/13 is not an OCR failure.** OCR reads the Y tick numbers at confidence 1.0 in all three papers. They are discarded by two rules: the margin-only classifier (`axis_text.py:99-108`) rejects Y labels that lie *inside* the detected plot box, and the all-or-nothing monotonic filter (`axis_text.py:131-136`) throws away every anchor when one token is spurious or misread.
2. **`AZIB-CE-02` is geometry-only because no trace identity and no axis semantics were established:** color detection is ambiguous (`MULTIPLE_CHROMATIC_FAMILIES`, purity 0.514), the chart family is `UNCLASSIFIED`, and X/Y calibration are both `UNRESOLVED`.
3. **`AZIB-CE-05` is unresolved because no plot frame was found:** `NO_UNAMBIGUOUS_RECTANGULAR_FRAME`, 0 horizontal and 1 vertical candidate. The horizontal axis line is missed by the single-frame detector's dark threshold (max row coverage 0.5404 at 165 vs the required 0.62; 0.851 at 178).
4. **T11 did trigger, but produced only overlap-uncertain markers.** 5 marker-series candidates with 6 points total (4 in CEJ, 1 in ACSAMI) plus 9 overlap-only candidates; every candidate is `DENSE_OVERLAP_UNCERTAIN`. None reach the causal bundle because marker candidates are stored only in `extra.marker_series_candidates` and are never turned into series records.

## 1. Q1 - Why is Y calibration 0/13?

### AZIB-CE-04 (ACSAMI, 13 series in 2 panels) - the "0/13"

| Panel | Series | Plot box (panel px) | OCR X anchors | OCR Y-left anchors | OCR Y-right anchors | X cal | Y cal |
|---|---:|---|---|---|---|---|---|
| auto-frame-01 | 4 | [21, 29, 152, 250] | 3: 0@74, 0@85.5, 100@159.5 | **0** | **0** | CALIBRATED_NUMERIC (rmse 5.84) | **null** |
| auto-frame-02 | 9 | [90, 29, 1222, 636] | 0 | **0** | **0** | null | **null** |

`calibration_errors.y = "ValueError: At least two numeric anchors are required for linear calibration"` (`calibration.py:12`); `y_axis_calibrations = {}`; `y_axis_text_color_association = NOT_EVALUATED`; `series_axis_assignment = UNRESOLVED`.

**The OCR rerun proves the numbers exist.** On `auto-frame-01` OCR returns `120` @ (64.5, 63.5), `90` @ (68.5, 116.0), `60` @ (68.5, 168.5), `30` @ (68.5, 220.5) - four monotonic Y ticks, confidence 1.0. Their x centre (64.5-68.5) is **inside** the plot box (`x0 = 21`). `extract_numeric_axis_anchors()` only accepts a Y-left label when `x0 - margin_x <= cx < x0` (`axis_text.py:99-103`) and a Y-right label when `x1 < cx <= x1 + margin_x` (`104-108`), so all four are dropped. The same function call reproduces the stored evidence exactly (X anchors [73.5, 85.5, 160], Y-left/right empty).

On `auto-frame-02` OCR returns `120` @ (68, 63.5) and `90` @ (72.5, 115.5) - both correctly in the left margin - plus a spurious low-confidence `00` @ (27, 35) (confidence 0.57). Sorted by pixel the values are 0, 120, 90, which fails `_monotonic_anchors()` (`axis_text.py:36-49`), so `axis_text.py:131-136` sets the whole Y list to `[]`.

**Answer:** not "OCR read nothing", not "<2 tick numbers in the image", not `AMBIGUOUS_DUAL_Y_AXIS` (never evaluated). It is the plot-box-relative margin rule plus the all-or-nothing monotonic filter.

### AZIB-CE-02 (CEJ, 7 series)

`axis_text_evidence` is absent from the geometry-only metadata (`pipeline.py:2209-2237` does not record it), `axis_calibration_status = {x: UNRESOLVED, y: UNRESOLVED}`, `axis_calibration_evidence_available = {x: false, y: false}`, both calibration errors are "At least two numeric anchors". The OCR rerun on `auto-frame-01` (plot box [42, 38, 304, 230]) reads four Y-left numbers at confidence 1.0: `0.2`@y101.5, `0.0`@y133, `0.4`@y197.5, `0.2`@y230.5. They are geometrically valid Y-left candidates but their values are non-monotonic (0.2, 0.0, 0.4, 0.2 - OCR misreads), so `_monotonic_anchors()` rejects all four and the result is `NO_CONFIDENT_NUMERIC_TICKS`. No X tick numbers were read in this panel.

### AZIB-CE-05 (Nano Letters)

`plot_box_pixels = null` for both main panels, so calibration is never attempted: `plot_detection = {status: NEEDS_REVIEW, reason: NO_UNAMBIGUOUS_RECTANGULAR_FRAME, horizontal_candidates: 0, vertical_candidates: 1}` and `axis_label_evidence = {status: NOT_RUN, reason: OCR_EVIDENCE_OR_PLOT_REGION_UNAVAILABLE}`. The OCR rerun nevertheless reads a left Y column (`102, 100, 98, 96, ...`) and a right Y column (`0.6, 0.4, 0.2, ...`) on the panel.

## 2. Q2 - Why are the 7 CEJ series `PLOT_REGION_GEOMETRY_ONLY`?

Exact field values (identical for all 7 series):

| Field | Value |
|---|---|
| `trace_specification.status` | `READY` |
| `specification.specification_type` | `PLOT_REGION_GEOMETRY_ONLY` |
| `specification.numeric_mapping_status` | `PIXEL_GEOMETRY_ONLY` |
| `specification.trace_identification_status` | `NOT_ESTABLISHED` |
| `specification.color_family_status` | `NEEDS_REVIEW` |
| `specification.chart_family` | `UNCLASSIFIED` |
| trace reason (from the geometry-only branch) | `GEOMETRY_AVAILABLE_BUT_TRACE_IDENTITY_OR_AXIS_SEMANTICS_UNRESOLVED` |
| metadata `reason` | `GEOMETRY_ONLY_SPECIFICATION_NO_TRACE_IDENTITY` |
| `color_detection.status` / `reason` | `NEEDS_REVIEW` / `MULTIPLE_CHROMATIC_FAMILIES` (4,348 saturated px, dominant 2,236 px, purity 0.514) |
| `chart_family_classification` | `chart_family = UNCLASSIFIED`, `status = NEEDS_REVIEW`, `confidence = null` |
| `axis_label_evidence` | `x_label = "MZnSO4"` (garbled OCR), `y_left_label = null`, `y_right_label = null`; Y candidate lists empty |
| `plot_detection` | `null` |

**Answer:** the trace gate requires an established trace identity and usable axis semantics. Color detection found several chromatic families without a dominant one, and neither axis calibrated, so the specification degraded to `PLOT_REGION_GEOMETRY_ONLY` (branch `pipeline.py:2209-2237`) instead of a color trace.

## 3. Q3 - Why are the 2 Nano Letters main panels `PLOT_REGION_UNRESOLVED`?

| Field | Value |
|---|---|
| Panel segmentation | `PROVISIONAL_GEOMETRY_SPLIT`, provenance `AUTO_RASTER_WHITESPACE_SEGMENTATION` (2 panels) |
| `plot_detection` | `{status: NEEDS_REVIEW, reason: NO_UNAMBIGUOUS_RECTANGULAR_FRAME, horizontal_candidates: 0, vertical_candidates: 1}` |
| `plot_box` / `plot_frame_bbox_pixels` | `null` / `null` |
| `color_detection` | `null` |
| `trace_specification` | `NEEDS_REVIEW`, reason `PLOT_REGION_UNRESOLVED` |
| `axis_label_evidence` | `NOT_RUN` (`OCR_EVIDENCE_OR_PLOT_REGION_UNAVAILABLE`) |

Measured dark-pixel coverage of the saved panel (`MAIN_FIG_P20_05_auto-01.png`, 1336x611):

| Dark threshold | Max row coverage | Max column coverage | Rows >= 0.62 | Cols >= 0.62 |
|---|---:|---:|---:|---:|
| 165 (used by `detect_plot_box`, `plot_region.py:10`) | 0.5404 | 0.7954 | **0** | 1 |
| 178 (used by `detect_plot_box_candidates`, `plot_region.py:223`) | 0.8510 | 0.7971 | **1** | 1 |

**Answer:** not an aspect-ratio or area rejection - those gates are never reached. The single-frame detector requires at least two horizontal and two vertical dark lines at its 0.62 coverage; at its 165 threshold the horizontal axis line is simply too light (0.5404). `detect_plot_box()` (`plot_region.py:7-125`) also has no open L-axis fallback, even though `detect_plot_box_candidates()` does.

## 4. Q4 - Did the T11 marker extractor trigger?

**Yes on 7 CEJ panels and 2 ACSAMI panels; no on Nano Letters** (no plot box, so `pipeline.py:2876` skips it). Source: `pipeline.py:2854-2971`, candidates stored at `2908`/`2941` and written at `3296`.

| Paper | Panels invoked | Marker series (`DIRECT_MARKER_CENTROID`) | Marker points | Overlap-only candidates | Status |
|---|---:|---:|---:|---:|---|
| AZIB-CE-02 | 7 | **4** (1+2+1+1 points) | **5** | 7 | all `DENSE_OVERLAP_UNCERTAIN` |
| AZIB-CE-04 | 2 | **1** (1 point) | **1** | 2 | all `DENSE_OVERLAP_UNCERTAIN` |
| AZIB-CE-05 | 0 | 0 | 0 | 0 | not invoked |
| **Total** | **9** | **5** | **6** | **9** | |

Overlap regions per panel go up to 50 (ACSAMI `auto-frame-02`); the extractor reports every marker candidate as `DENSE_OVERLAP_UNCERTAIN`, and the point counts are 1-2 per series because overlapping markers cannot be separated. Legend exclusion ran (`NO_LEGEND_PAIR_FOUND`, `NO_IN_PLOT_TEXT_ROWS`, or `LEGEND_EXCLUSION_DETECTED`) and `marker_extraction_diagnostics` is empty.

**Why they are not in `causal_ready_bundle.json`:** marker candidates are appended only to `marker_series_candidates` and stored in `digitization.json.extra` (`pipeline.py:2908, 2941, 3296`). They are never converted into catalog series records, and `export_causal_ready_bundle()` iterates catalog series only (`exporter.py:663-666`). No marker point can therefore appear in the bundle, regardless of its quality.

## 5. Fix targets for online development

| Priority | Location | Problem | Suggested fix |
|---|---|---|---|
| P0 | `src/scientific_figure_data/axis_text.py:99-108` | Y numeric labels just inside the plot box are discarded | Derive the Y margin from the detected axis spine / plot frame edge (not the plot-box edge), or accept labels within a small band inside the edge and disambiguate by font size / alignment |
| P0 | `axis_text.py:36-49` and `131-136` | One bad token zeroes every anchor | Drop low-confidence tokens first, then keep the longest monotonic subsequence instead of all-or-nothing |
| P1 | `plot_region.py:7-125` (threshold at `10`, row/col candidates at `42-49`) | Horizontal axis missed at 165 (0.5404 vs 0.62) while 178 gives 0.851; no open-axis fallback | Align the threshold with `detect_plot_box_candidates` (`plot_region.py:223`) or make it adaptive; add the L-axis corner path to `detect_plot_box` |
| P1 | `pipeline.py:2209-2237` | Geometry-only branch drops `axis_text_evidence` and hardcodes `x_calibration/y_calibration = null` even when calibration objects exist | Record the evidence and real calibration status in this branch |
| P1 | `pipeline.py:1499-1502` + `2756-2804` | OCR axis evidence depends on panel-localized OCR rows; X ticks were absent in 6/7 CEJ panels | Investigate the full-figure OCR -> panel localization for tick labels (offsets, clipping) |
| P2 | `pipeline.py:2854-2971`, `2908`, `2941`, `3296` | Marker candidates never become series | If T11 is meant to feed the causal bundle, register marker candidates as series records (or export them as a separate artifact); improve overlap separation instead of emitting 1-2 point series |
| P2 | `pipeline.py:1913-1943` / color detection | `MULTIPLE_CHROMATIC_FAMILIES` with purity 0.514 blocks trace identity | Rank families by continuity along the x axis, not only pixel share |

## 6. Method and limitations

- All JSON fields were read from the L9 official short-root run; nothing was re-digitized.
- The OCR reruns used the saved panel crops and the same external RapidOCR 3.10 stack; results can differ slightly from the run's OCR (e.g. token centres by <1 px), but the reproduced `extract_numeric_axis_anchors()` output matched the stored evidence for the probed panels.
- The marker audit is based on the run's stored candidates and diagnostics, not on a visual re-inspection of the audit PNGs.
- Axis labels are quoted only as short tokens; no figure image, caption or body text is included.

## 7. Integrity

- No project source, test or config file was modified; the L9 output was read-only.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
