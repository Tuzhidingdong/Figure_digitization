# L19 - Forensic audit: why the axis-margin strip OCR failed on the 3 true CE panels in L18

**Scope**: read-only inspection of the L18 V5.3.6 RC output
`C:\Users\Administrator\AppData\Local\Temp\opencode\l18_20261209\output\v536_rc_acceptance_20261209\standard_deep_temp_run_01\papers`
(implementation commit `2875e3c314ebc79606d00079ad49aab60b945284`). No source, test or configuration was modified. No PDF, full text or screenshot is included.

**Artifacts audited per panel**: `panel_layout.json`, `digitization.json`, `evidence/*_native.json`, the saved panel crop, and the parent figure image in the L9 input package. Raw OCR tokens and probes are in `AXIS_TOKENS_DUMP.json`.

**Summary of the 4 panels**

| AZIB / panel | Missing axis | Numbers in the image? | Why the axis was not calibrated | Root cause class |
|---|---|---|---|---|
| CE-02 CEJ `MAIN_FIG_P5_01/auto-frame-02` | X | Yes (0, 500, 1000) | X strip ends at x=359; 500/1000 are at x~369/618; the only in-strip `0` was OCR'd as `0+` at 0.64 | **strip geometry** (plot box right edge) |
| CE-01 AENM `MAIN_FIG_P7_04/auto-frame-05` | Y | Yes, but outside the crop | Y tick labels are at source x~102; the panel crop starts at x=108 | **panel crop too tight** |
| CE-04 ACSAMI `MAIN_FIG_P6_05/auto-frame-01` | Y | Yes (120, 90, 60, 30, 0) | Y strip is only 26 px wide (x 0-26); labels are at x~65 near the inner spine x~85 | **strip geometry** (plot box uses outer frame) |
| CE-04 ACSAMI `MAIN_FIG_P6_05/auto-frame-02` | X and Y | Yes (two scales on each axis) | Robust consensus rejected them: two different axis scales share one candidate pool | **consensus scale mixing** |

---

## 1. AZIB-CE-02 - `10.1016_j.cej.2024.154795` - `MAIN_FIG_P5_01 / auto-frame-02` (X missing, Y OK)

### 1.1 Crop and plot-box geometry

| Field | Value |
|---|---|
| Saved crop `(W, H)` | `(648, 348)` |
| `plot_box_pixels = (x0, y0, x1, y1)` | `(38, 50, 348, 298)` |
| Margins | left `38`, top `50`, right `300`, bottom `50` |

The X tick numbers are **not** cropped out of the crop image, but they are outside the plot-box-derived strip:

- The bottom axis row `y=298` is a continuous dark run from **x=113 to x=647**, while `plot_box` ends at `x1=348`. The plot box right edge is therefore inconsistent with the real axis extent.
- The read-only probe on the crop (20 px white border, 3x) reads, in panel-crop coordinates: `0` at `(103.8, 297.2)` conf 0.994, `500` at `(369.4, 319.0)` conf 0.998, `1000` at `(618.4, 319.0)` conf 0.9999. The X rescue strip is `x in [27, 359]`, so `500` and `1000` cannot be seen by it.
- Y tick labels from the same probe (`100/75/50/25` at x~92-98) are inside `x0=38`, which is why Y calibration succeeds.

### 1.2 Strip OCR output

- X strip bbox: `[27, 278, 359, 348]` (from `axis_margin_strip_bbox_pixels`).
- Rescued tokens (all): `0+` conf **0.64075** at `(111.8, 296.9)`, `à` conf **0.7862** at `(118.9, 317.3)`.
- No numeric token with confidence >= 0.90 was produced. The `0` was read as `0+` below the 0.90 axis threshold; `500`/`1000` are outside the strip.
- `x_calibration` is `None` for all 6 CEJ series; `y_calibration` is `CALIBRATED_NUMERIC` for 4 series.
- **Traceability gap**: the CEJ V5-multitrack series metadata does not persist `axis_text_evidence` or `axis_margin_strip_ocr_rescue_diagnostics` (only `y_axis_calibrations`, `series_axis_assignment`, `ocr_status`, `profile_ocr_evidence`), although the rescued OCR rows are persisted. There is therefore no stored x `outliers`/`column_selection` record for this panel.

### 1.3 Native PDF text

- `page_0005_native.json`: 1,063 TEXT objects, **46 numeric** (fragmented glyphs such as `0`, `5`, `1`, and some multi-glyph strings such as `400`, `1800`).
- `native_axis_evidence` was **never attempted**: `crop_mapping.coordinate_space = SOURCE_IMAGE_PIXELS` and there are no `crop_left_pdf` / `crop_top_pdf` keys, so `_plot_box_to_pdf()` returns `None` (`pipeline.py:1188-1218`), and the native gate at `pipeline.py:2321` requires `plot_bbox_pdf` plus `PDF_PAGE_POINTS`.
- Secondary limitation: `extract_native_numeric_axis_anchors()` parses each TEXT object independently, so a tick label split into several glyph objects is not reassembled.

### 1.4 Read-only probe

- Probe A (crop + 20 px white border + 3x): reads the X ticks `0` (0.994), `500` (0.998), `1000` (0.9999) and the Y ticks `100/75/50/25` (~0.9999).
- Probe B (parent strip `[18,289,368,424]` + 10 px border + 3x): only `0` (0.672), `51` (0.772), `0.2` (0.999), `(c)` (0.9996) - the strip still stops at source x=368, so 500/1000 stay outside.
- Conclusion: the digits are readable; the failure is the strip/plot-box width, not OCR quality.

**Root cause**: `plot_box` right edge is an internal line (348) instead of the axis end (~647), so `_run_axis_margin_strip_ocr()` builds a strip that stops at x=359.

---

## 2. AZIB-CE-01 - `10.1002_aenm.202303971` - `MAIN_FIG_P7_04 / auto-frame-05` (Y missing, X OK)

### 2.1 Crop and plot-box geometry

| Field | Value |
|---|---|
| Saved crop `(W, H)` | `(271, 320)` |
| `plot_box_pixels` | `(32, 46, 231, 274)` |
| Margins | left `32`, top `46`, right `40`, bottom `46` |

**Yes - the Y tick digits are already cut off by `panel_segmentation`.**

- The crop is `[108, 210, 379, 530]` in the parent image.
- The strongest left vertical ink run in the crop is at `x=7-15` (0.878), i.e. the real left spine is near the crop's left edge, not at `x=32`.
- The parent-image probe finds the Y tick labels at **source x~102**, while the crop starts at **source x=108** - the labels are about 6 px outside the crop.

### 2.2 Strip OCR output

- Y strip bbox: `[0, 38, 39, 282]`; `record_count = 0` - **nothing was read at all** (not a confidence or consensus rejection).
- `y_left` diagnostics: `column_selection = NO_DOMINANT_VERTICAL_COLUMN`, `_robust_monotonic_subset = NO_ROBUST_LINEAR_CONSENSUS`, 0 selected.
- X diagnostics: 4 anchors `500/1000/1500/2000` at pixels `58.5/108/158/207`, consensus selected 4/4; X calibration is `CALIBRATED_NUMERIC`.
- `calibration_errors = {"y": "ValueError: At least two numeric anchors are required for linear calibration"}`.

### 2.3 Native PDF text

- `page_0007_native.json`: 105 TEXT objects, **16 numeric** (mostly single glyphs).
- Not attempted, for the same `crop_mapping` reason as panel 1 (no PDF origin; `coordinate_space=SOURCE_IMAGE_PIXELS`), `pipeline.py:1188-1218` and `2321`.

### 2.4 Read-only probe

- Probe A (crop + 20 px border + 3x): only the X labels are recovered (`500`, `1000`, `1500 2000 2500`, `Cycle number`); no Y tick numbers.
- Probe B (parent strip `[30,236,165,504]` + 10 px border + 3x): reads the Y ticks `100` (0.988), `98` (1.0), `96` (1.0), `94` (0.641), `92` (1.0), `06` (1.0) and `Coulombic efficiency (%)` (0.963).
- Conclusion: the Y labels exist just outside the crop; a wider crop would expose them.

**Root cause**: the panel crop is ~6 px too narrow on the left; the Y strip then only sees the area right of the labels and OCR returns nothing.

---

## 3. AZIB-CE-04 - `10.1021_acsami.4c15737` - `MAIN_FIG_P6_05 / auto-frame-01` (Y missing, X OK)

### 3.1 Crop and plot-box geometry

| Field | Value |
|---|---|
| Saved crop `(W, H)` | `(181, 294)` |
| `plot_box_pixels` | `(21, 29, 152, 250)` |
| Margins | left `21`, top `29`, right `29`, bottom `44` |

The Y tick digits are **inside the crop** (probe A reads them), so this is not a crop-loss case. The geometry problem is that `plot_box` follows an **outer frame** at x~23 while the real inner Y axis spine is at `x~85` (vertical ink run `84-87`, 0.891); the Y tick labels sit at `x~65`, between the two.

### 3.2 Strip OCR output

- Y strip bbox: `[0, 21, 26, 258]` (only 26 px wide), `record_count = 1`:
  `ulombic` conf 0.99956 at `(15.3, 210.2)` - a fragment of the rotated axis title, not a tick.
- `y_left` diagnostics: `column_selection = NO_DOMINANT_VERTICAL_COLUMN`, consensus `NO_ROBUST_LINEAR_CONSENSUS`, 0 selected.
- X diagnostics: 2 anchors `0@85.5`, `100@159.5`; consensus selected 2/2 and the shared-origin duplicate `0` was disambiguated. X calibration is `CALIBRATED_NUMERIC`.

### 3.3 Native PDF text

- `page_0006_native.json`: 811 TEXT objects, **51 numeric**.
- Not attempted, same `crop_mapping` reason (`pipeline.py:1188-1218`, `2321`).

### 3.4 Read-only probe

- Probe A (crop + 20 px border + 3x): reads `120` (1.0), `90` (1.0), `60` (1.0), `30` (1.0), `0` (0.9997), `100` (0.99997) and `Coulombic efficiency` / `(%)` / `Avg.CE`. In crop coordinates the `120` token is at `(64.5, 63.2)`.
- Probe B (parent strip `[0,9,50,270]` + border + 3x): only `oulombic efficiency (%)`.
- Conclusion: a white border and a wider strip recover the numeric Y ticks from the crop itself.

**Root cause**: the rescue strip is derived from `plot_box` (outer frame) and is only 26 px wide, so it misses the label column at x~65; the numeric labels were never in the strip.

---

## 4. AZIB-CE-04 - `10.1021_acsami.4c15737` - `MAIN_FIG_P6_05 / auto-frame-02` (X and Y missing)

### 4.1 Crop and plot-box geometry

| Field | Value |
|---|---|
| Saved crop `(W, H)` | `(1256, 715)` |
| `plot_box_pixels` | `(90, 29, 1222, 636)` |
| Margins | left `90`, top `29`, right `34`, bottom `79` |

No cropping problem: the Y labels (`120, 90, 60, 30, 0` and `0.2, 0.1, 0.0, -0.1, -0.2`) and X labels (`0, 300, ... 1800` and `0, 60, ... 240`) are all inside the plot area.

### 4.2 Strip OCR output

- Y strip `[0, 8, 130, 657]`: 19 records, including `(%)` 0.9996, `Av` 0.9986, `2` 0.99997, `0.0` 0.99999.
- X strip `[50, 587, 1256, 715]`: 20 records, including `-0.2` 0.9995, `-0.2+` 0.9824, `5 mA cm²` 0.915, `1 mAh cm²` 0.941, `10 mA cm²` 0.994, `10 mAh cm²` 0.949.
- `y_left`: `column_selection = VERTICAL_COLUMN_SELECTED`, but consensus `NO_ROBUST_LINEAR_CONSENSUS` with outliers `120, 90, 60, 30, 0` **and** `0.2, 0.1, 0.0, -0.1, -0.2` (plus a low-confidence `0.0`).
- `x`: consensus `NO_ROBUST_LINEAR_CONSENSUS` with outliers `0, 300, 600, 900, 1200, 1500, 1800` **and** `0, 60, 120, 180, 240`.
- So the numbers were **read at high confidence and then rejected by the robust consensus**, because two different axis scales are mixed in the same candidate pool. With `minimum_consensus_fraction = 0.65` (`axis_text.py:312`), the best X scale has 7/12 = 58% and the best Y scale has 5/10 = 50%, so neither can win.

### 4.3 Native PDF text

- `page_0006_native.json`: 51 numeric objects. Not attempted, same `crop_mapping` reason.

### 4.4 Read-only probe

Not needed: OCR already returns the digits; the failure is downstream in the consensus selector.

**Root cause**: multi-scale candidate mixing in `_robust_monotonic_subset()`; a single-line consensus over all labels cannot reach 65%.

---

## 5. Fix plan (code-line level)

| # | File / lines | Change |
|---|---|---|
| F1 | `pipeline.py:68-86` (`_run_axis_margin_strip_ocr`) | Derive strip bounds from the detected axis-line extent, not from `plot_box`: X strip should extend to the longest bottom-axis run (CEJ row 298 runs to x=647) and Y strip should extend from the image edge to the inner spine (ACSAMI frame-01 inner spine x~85). Add white padding around the strip before OCR. |
| F2 | `pipeline.py:75-86` | For Y, `horizontal_pad = 0.22*plot_width` and `inner_x = 0.035*plot_width` gave a 26-px strip on a 131-px plot. Widen to cover the label gutter (e.g. `0 .. x0 + 0.25*plot_width`) and cap at the crop. |
| F3 | `plot_region.py::detect_plot_box` (frame selection) / `panel_segmentation.py` (crop bbox) | Correct the upstream geometry: CEJ right edge 348 -> ~647; AENM crop left edge 108 -> <=102; ACSAMI frame-01 use the inner spine (~85) instead of the outer frame (~23). Without this, F1/F2 can only work around the wrong box. |
| F4 | `axis_text.py:189-390` (`_robust_monotonic_subset`), especially the pair loop `229-231` and `minimum_consensus_fraction = 0.65` at `312` | Pre-cluster eligible anchors by local slope consistency and evaluate each cluster separately; accept only a single unambiguous winning cluster (otherwise keep fail-closed). This recovers `0/300/.../1800` (7 points) and `120/90/60/30/0` (5 points) without accepting scattered labels. |
| F5 | `pipeline.py:1188-1218` (`_plot_box_to_pdf`), `2281-2283`, `2321-2330` | Populate `crop_left_pdf` / `crop_top_pdf` (and `coordinate_space=PDF_PAGE_POINTS`) so the native text layer can be reached; currently auto-frame `crop_mapping` is `SOURCE_IMAGE_PIXELS` only, so native rescue is silently skipped. |
| F6 | `axis_text.py::extract_native_numeric_axis_anchors` (`842-980`) | Merge adjacent native TEXT glyph objects into one tick string before `_parse_numeric`; the native layer stores `0`, `5`, `1` as separate objects. |
| F7 | `pipeline.py:3281-3287` | Propagate `axis_text_evidence` and `axis_margin_strip_ocr_rescue_diagnostics` to V5-multitrack series metadata (CEJ has the rescue tokens but not the diagnostics). |

## 6. Integrity

- No project source, test or configuration was modified; this branch only adds `test_outputs/l19_axis_rescue_forensics_20261209/`.
- No PDF, full text or screenshot is committed. `AXIS_TOKENS_DUMP.json` contains only coordinates, short OCR text, confidence values and diagnostics (longest string 131 chars, a local output path).
- The original workspace and `stash@{0}` were not touched.
