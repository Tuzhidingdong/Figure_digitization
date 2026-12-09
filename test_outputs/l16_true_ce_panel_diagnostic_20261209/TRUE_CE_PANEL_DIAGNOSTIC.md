# L16 - True CE subpanel diagnostic (why Panel a failed calibration while non-CE subpanels leaked)

**Source:** L14 official run output, Figure_digitization @ `4d180cfda0ef244ffa6e0f63d80320310f5e825d` (V5.3.4 main candidate), profile `example_azib_ce`.
**Scope:** read-only analysis of the L14 JSON for 3 composite CE main figures - `aenm MAIN_FIG_P7_04` (12 auto-frames), `cej MAIN_FIG_P5_01` (7), `acsami MAIN_FIG_P6_05` (2) - plus a read-only OCR rerun on the saved panel crops.
**Evidence branch:** `report/l16-true-ce-panel-diagnostic-20261209` (base `4d180cf`). **Date:** 2026-12-09.

## 0. Verdict

1. **No sub-panel mapping exists.** Every `auto-frame-XX` has `label = None`; no artifact stores which caption clause (`a)`, `b)`, …) it corresponds to. Because the panels inherit the figure-level `MATCHED`, all of them are processed and exported. Only 3 figures are involved, but 12 + 7 + 2 = 21 sub-regions all flow into the CE bundle.
2. **The true CE panels fail on different axes.** `aenm` CE region (auto-frame-05): X calibrated from cycle ticks, **Y has no numeric ticks at all**. `cej` CE region (auto-frame-02, OCR title `Coulombic efficiency (%)`): Y calibrated, **X has a single tick**. `acsami` CE region (auto-frame-01/02): Y tick numbers are read (`120/90/60/30`) but rejected - inside the plot box in frame-01, and killed by the monotonic consensus in frame-02.
3. **The constant-Y series are the plot frame, not curves.** `cej auto-frame-05 v5_TR01` (240 points) is constant `pixel_y = 196` with plot-box bottom 199 (3 px above); `auto-frame-07 v5_TR01` (739 points) is constant `pixel_y = 147` with bottom 151 (4 px above). Both calibrate to constant voltages (-0.0977 V, -0.1977 V).

## 1. Q1 - Sub-panel correspondence and leak reason

### 1.1 Auto-frame inventory (L14)

| Figure | Panel | bbox (figure px) | plot_box (panel px) | label | Series / exported | X cal | Y cal |
|---|---|---|---:|---:|---|---:|---|---|
| aenm P7_04 | auto-frame-01 | [437, 19, 890, 368] | [54, 57, 391, 340] | None | 6 / 6 | - | - |
| | auto-frame-02 | [770, 154, 924, 368] | [19, 34, 139, 205] | None | 5 / 5 | - | - |
| | auto-frame-03 | [902, 143, 1360, 457] | [7, 45, 260, 269] | None | 6 / 6 | - | - |
| | auto-frame-04 | [373, 120, 563, 608] | [24, 70, 173, 418] | None | 7 / 7 | - | **CALIBRATED** |
| | **auto-frame-05** | [108, 210, 379, 530] | [32, 46, 231, 274] | None | 2 / 2 | **CALIBRATED** | **none** |
| | auto-frame-06 | [537, 226, 881, 561] | [9, 52, 291, 312] | None | 9 / 9 | - | - |
| | auto-frame-07 | [128, 334, 571, 509] | [58, 25, 418, 150] | None | 2 / 2 | **CALIBRATED** | **CALIBRATED** (right, 0.1/0.0 V) |
| | auto-frame-08 | [770, 350, 930, 547] | [19, 9, 139, 166] | None | 10 / 10 | - | - |
| | auto-frame-09 | [434, 539, 1060, 786] | [75, 24, 543, 210] | None | 5 / 5 | - | - |
| | auto-frame-10 | [434, 641, 1060, 858] | [75, 31, 543, 186] | None | 4 / 4 | **CALIBRATED** | - |
| | auto-frame-11 | [902, 659, 1365, 925] | [36, 38, 260, 228] | None | 2 / 2 | - | - |
| | auto-frame-12 | [61, 893, 759, 1201] | [69, 44, 499, 264] | None | 2 / 2 | **CALIBRATED** | **CALIBRATED** |
| cej P5_01 | **auto-frame-01** | [934, 22, 1288, 290] | [42, 38, 304, 230] | None | 8 / 8 | none | none |
| | **auto-frame-02** | [0, 16, 648, 364] | [38, 50, 348, 298] | None | 4 / 4 | none | **CALIBRATED** |
| | auto-frame-03 | [978, 276, 1337, 556] | [44, 40, 318, 240] | None | 1 / 1 | - | - |
| | auto-frame-04 | [295, 370, 957, 594] | [79, 32, 575, 192] | None | 1 / 1 | - | **CALIBRATED** |
| | auto-frame-05 | [581, 462, 1236, 694] | [45, 33, 329, 199] | None | 2 / 2 | **CALIBRATED** | **CALIBRATED** |
| | auto-frame-06 | [887, 753, 1337, 1040] | [24, 41, 410, 246] | None | 6 / 6 | **CALIBRATED** | **CALIBRATED** |
| | auto-frame-07 | [0, 849, 941, 1025] | [122, 25, 910, 151] | None | 3 / 3 | **CALIBRATED** | **CALIBRATED** |
| acsami P6_05 | **auto-frame-01** | [4, 0, 185, 294] | [21, 29, 152, 250] | None | 4 / 4 | **CALIBRATED** | none |
| | **auto-frame-02** | [0, 0, 1256, 715] | [90, 29, 1222, 636] | None | 9 / 9 | none | none |

### 1.2 Which auto-frame is the real CE Panel (a)?

No stored mapping exists, so this is content-based (short OCR tokens, not visual inspection):

- **aenm P7_04 → auto-frame-05** is the most CE-consistent region: OCR titles `average CE: 99`, `average CE: 97`, `5 mA cm² 1 mAh`, `Cycle number`, and X ticks 500-2000 cycles. `auto-frame-07` also carries an `average CE: 97.8 %` annotation, but its Y anchors are `0.1 / 0.0 V` (a voltage panel). `auto-frame-04` is the rate-capability panel (`Potential`, `50 mA cm-2`, `9.7 %`); `auto-frame-11` is the SEM panel (`5 μm`); `auto-frame-12` is long-term cycling (`50 mA cm⁻² 1 mAh cm⁻²`, `Cycle number`, 0 to -0.5 V).
- **cej P5_01 → auto-frame-02**: OCR title `Coulombic efficiency (%)`.
- **acsami P6_05 → auto-frame-01/02**: OCR title `Coulombic efficiency`, `Avg.CE: 99.3%`; frame-02 is the whole-figure region that contains frame-01.

### 1.3 Why the non-CE sub-panels were not filtered

The prefilter matches the **figure** caption (aenm evidence carries `panel_label=A` for CE, `D` for rate capability, `E` for SEM; acsami `A` for CE). But:

1. `scheduler._profile_panel_label` (`scheduler.py:296-302`) only accepts a single-letter panel ID; `auto-frame-01` deliberately returns `None`.
2. `scheduler._filter_inherited_panel_caption` (`scheduler.py:305-355`) then returns `SUBCAPTION_LABEL_UNRESOLVED` when the panel inherits the figure caption and has no letter label (`scheduler.py:341-342`).
3. The inherited `MATCHED` status is kept, so the panel is selected (`scheduler.py:438-442`).
4. `matched_panel_ids` is empty in every matched figure of the run, and the run report says `matched_panels = 0`. The figure-level `matched_panel_labels` (A/D/E) are never propagated to the auto-frame regions.

Result: all 12/7/2 auto-frames are processed and exported into the CE causal bundle regardless of which caption clause they belong to.

## 2. Q2 - Where the true CE panels get stuck

| CE panel | plot_detection | X anchors | Y anchors | calibration_errors | trace_specification | V5 output |
|---|---|---|---|---|---|---|
| aenm auto-frame-05 | frame OK (plot box [32,46,231,274]) | 4: 500, 1000, 1500, 2000 | **none** | `y: At least two numeric anchors are required` | READY, `raster_color_connected_path` | 178 points, geometry only |
| cej auto-frame-02 | frame OK | **1**: `0` | Y anchors exist for some series | `x: At least two numeric anchors are required` | READY, `V5_GLOBAL_MULTITRACK_RASTER` | 206 points, Y calibrated, X not |
| acsami auto-frame-01 | frame OK | 2: `0`, `100` | **none stored** (OCR reads 120/90/60/30 at x 64-73, inside box [21,29,152,250]) | `y: At least two numeric anchors are required` | READY, raster path | 25 points |
| acsami auto-frame-02 | frame OK | none | **none stored** (OCR reads 120/90/60/30 at x 68-73, left margin of box [90,29,1222,636]) | `x` and `y` | READY, raster path | 2,564 points |

**Why the non-CE panels succeed:** their axes carry plain numeric tick labels that OCR reads cleanly in the margins - overpotential `0.1 / 0.0 / -0.1` (aenm frame-07, cej frame-05 Y-right), time `1200 / 1500` (cej frame-05 X), current `10..60` (cej frame-07 X). CE panels instead have sparse `%` ticks that are either not recognised (`aenm`), drawn inside the frame (`acsami` frame-01), or broken by a spurious token (`acsami` frame-02).

**Line-level targets**

- `axis_text.py:99-108` - Y labels are only accepted outside the plot box. `acsami` Y ticks at x≈64-73 with `x0=21` are rejected although they are perfect OCR (`120/90/60/30`, confidence 1.0). Use the axis spine, not the plot-box edge, for the margin, or allow a band inside the edge.
- `axis_text.py:131-136` + `_robust_monotonic_subset` - a single spurious `00` token (confidence 0.57) at the top of the Y column can defeat monotonic consensus. Drop low-confidence tokens first / choose the longest monotonic subset.
- `axis_text.py` X-margin path - `cej` CE panel yields a single X token; OCR of small cycle labels needs a lower confidence floor or a wider bottom margin.
- `pipeline.py:1445-1454` - native numeric axis anchors are only used when `crop_mapping.coordinate_space == PDF_PAGE_POINTS`; for source-image crops `native_axis_evidence` is always `None`, so PDF text can never rescue a missed OCR tick.
- `trajectory.py:1438` `detect_monotonic_raster_trajectories` - no rejection of tracks with zero vertical variance that hug the frame (see §3).

## 3. Q3 - Confirm the `Y_CONSTANT` horizontal lines

| Series | Points | pixel_y | plot_box bottom (y1) | Distance | Calibrated y |
|---|---:|---:|---:|---:|---:|
| cej auto-frame-05 v5_TR01 | 240 | **196.0** (constant) | 199 | **3 px above** | -0.0977 V |
| cej auto-frame-07 v5_TR01 | 739 | **147.0** (constant) | 151 | **4 px above** | -0.1977 V |

Both are perfectly horizontal tracks a few pixels above the bottom edge of the plot box, i.e. the axis/zero-reference frame stroke being tracked as a trajectory. `trajectory.py:1438-1481` validates the plot box but never rejects tracks that overlap the frame, and `pipeline.py:1358-1390` turns every returned track into a series without such a check. Target: reject components whose bbox touches the plot-box border (within ~2% of the shorter side) or whose y-span is 0.

## 4. Priority fix list for online development

1. **Panel-to-clause mapping / no blind inheritance** - `scheduler.py:296-302`, `341-342`, `438-442`: either map auto-frame regions to caption clause labels using content evidence (axis titles, tick ranges) or stop inheriting a figure-level CE match to every sub-region. This is the leak root cause.
2. **Y tick acceptance** - `axis_text.py:99-108` (inside-band labels), `131-136` (monotonic subset), and OCR recall for `%` axes (aenm CE has no Y numbers at all).
3. **X tick recall for CE panels** - `cej` CE panel has one X token.
4. **Native text rescue** - `pipeline.py:1445-1454` never uses PDF text for image-space crops.
5. **Frame-hugging track rejection** - `trajectory.py:1438` + `pipeline.py:1358-1390`.

## 5. Method and limitations

- Read-only: `panel_layout.json`, `digitization.json`, `causal_ready_bundle.json`, `profile_prefilter_audit.json` of the L14 run, plus a read-only RapidOCR 3.10 rerun on the saved panel crops.
- Auto-frame-to-caption mapping is inferred from short OCR tokens because no artifact stores it; it is not visually verified.
- OCR reruns can differ from the run's own OCR by a few pixels.

## 6. Integrity

- No project source, test or config was modified; the L14 output was read-only; no PDF, image or body text is committed.
- Original workspace remains externally managed by the Owner; `stash@{0}` is unchanged.
