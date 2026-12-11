# L23b - Forensic replay: why Nano Letters `P20_05` returned `failed_panel_plot_frame_split = null` under T48

**Scope**: read-only inspection of the L23 V5.3.10 RC output (`PR #92` @ `42d7ab4`) for
`AZIB-CE-03` / `10.1021_acs.nanolett.2c02514` / `MAIN_FIG_P20_05`. No source, test or configuration was
modified. No PDF, full text or screenshot is included. Full numeric detail is in `L23B_DIAGNOSTICS.json`.

---

## 1. Step-by-step replay of `detect_panel_regions` and `_split_failed_panel_plot_frames`

### 1.1 Which return branch did the real run take?

Recorded in `figure_inventory.json` (`panel_segmentation`):

| Field | Value |
|---|---|
| status | `PROVISIONAL_PANELS_DETECTED` |
| reason | **`BROAD_WHITESPACE_GUTTERS_AFTER_OCR_MASK`** |
| image_size | `[1336, 977]` |
| panel_count | `2` |
| panel_budget_source | `CAPTION_PANEL_LABELS` |
| caption_panel_labels | `A`, `H` |
| OCR layout evidence | `APPLIED`, masked ink 88,568 px, 136 OCR rows |

So the run took the main raster-whitespace branch, not the ultrawide-strip branch. `_split_failed_panel_plot_frames`
was still invoked: every panel in `panel_layout.json` carries the key `failed_panel_plot_frame_split`, but its
value is `null`:

| panel_id | bbox | plot_box | `failed_panel_plot_frame_split` |
|---|---|---|---|
| `auto-01` | `[0, 0, 1336, 611]` | `None` | `null` |
| `auto-02` | `[0, 611, 1336, 977]` | `None` | `null` |
| `1` (SI P12_04) | `None` | `None` | `null` |
| `1` (SI P17_10) | `None` | `None` | `null` |

**Why `null` and not a reason**: in `panel_segmentation.py`, the failure path
`if len(nms_selected) < 2: updated_panels.append(panel); continue` (lines 292-294) does **not** append a diagnostics
record. Diagnostics are only appended on the success path (lines ~390-407, `candidate_count` / `nms_selected_count` /
`selected_tier` / `selected_candidate_tiers`). A failed split is therefore indistinguishable from "not attempted".

Note: my in-memory `detect_panel_regions(MAIN_MAIN_FIG_P20_05.png)` replay without OCR rows or caption took a
different branch (`MULTIPLE_PLOT_FRAME_CANDIDATES`, 12 panels), so the recorded run above is the authoritative
branch answer; the replay is only used for the split internals below.

### 1.2 Replay of the T48 split logic

For both panels `detect_plot_box(crop)` returns `NEEDS_REVIEW` / `MULTIPLE_RELAXED_PLOT_FRAME_CANDIDATES`, so the
split code is entered. Candidate pools at 178 and 200 (full rows in the JSON):

| Step | `auto-01` | `auto-02` |
|---|---|---|
| raw candidates at 178 | 15 | 24 |
| raw candidates at 200 | 15 | 24 |
| Tier 1 (`min_side >= 0.72`, `mean >= 0.82`, `bottom >= 0.82`, `left >= 0.82`) | **0** | **0** |
| Tier 2 (`bottom >= 0.82`, `left >= 0.82`, area 0.06-0.70, aspect 0.25-4.5) | **0** | **4** |
| pooled after IoU >= 0.50 dedup | 0 | 4 |
| greedy NMS (IoU >= 0.10 or containment) | 0 | **1** |
| blocked at | `panel_segmentation.py:292` | `panel_segmentation.py:292` |

- `auto-01`: no candidate reaches Tier 1 or Tier 2. The best `left` support is 0.7955 (`[62,112,441,244]`) and the
  best `bottom` is 0.9261, but no single box has both at >= 0.82. The pool is empty -> NMS 0 -> line 292.
- `auto-02`: the 4 Tier 2 boxes are all right-edge frames `[932,28,1213,281]`, `[932,78,1280,281]`,
  `[932,107,1213,281]`, `[932,135,1280,281]` with `bottom=1.0`, `left=1.0`. They overlap/nest each other, so the
  greedy NMS at IoU >= 0.10 keeps exactly **1** -> line 292.

**Precise answer**: not the Tier filter alone - `auto-01` dies at the tier gates, `auto-02` dies in NMS. Both are
stopped by the `len(nms_selected) < 2` check at **`panel_segmentation.py:292`**.

---

## 2. Do the 12 native closed rectangles in `page_0020_native.json` correspond to subplot frames?

Mapping: figure image bbox in PDF points `[65.76, 65.76, 546.24, 417.0]` (from
`figure_inventory.source_media_asset_metadata.bbox`), image `1336 x 977` -> scale `2.7806` px/pt (x) and `2.7816`
px/pt (y), with PDF y flipped.

| object_index | PDF bounds | mapped image bbox (clipped) | width x height (px) | aspect | area % | classification |
|---|---|---|---:|---:|---:|---|
| 3 | `[72,381,540,720]` | `[17.35, 0.0, 1318.65, 100.14]` | 1301 x 943 | 1.38 | 9.98% | page-level, mostly outside the figure |
| 5 | `[120.48,353.4,542.16,367.2]` | `[152.15, 138.52, 1324.66, 176.91]` | 1172 x 38 | 30.55 | 3.45% | thin horizontal band |
| 8,14,22,30,36,52,58,68,80 | `[72, y, 542.16, y+13.8]` | x `17.35-1324.66`, y `195.9-752.7` | 1307 x 38 | 33.8-34.1 | 3.85-3.88% each | thin horizontal band |
| 88 | `[72,146.4,474.24,160.2]` | `[17.35, 714.31, 1135.8, 752.69]` | 1118 x 38 | 29.14 | 3.29% | thin horizontal band |

**Answer: no.** 11 of the 12 closed PATH rectangles are ~38-px-tall, nearly full-width horizontal bands stacked at a
~58 px pitch (table rules or text-line boxes), and the 12th is a page-level rectangle that extends far above the
figure bbox. `subplot_frame_like = 0`: none has a subplot-like area (5-90%) and aspect (0.2-5.0) while staying
inside the image. They cannot be used as native vector frame hints for splitting.

---

## 3. Fix recommendations (code-line level)

| # | Location | Change |
|---|---|---|
| F1 | `panel_segmentation.py:292-294` | Record a diagnostics entry before `continue` (e.g. `{"panel_id": ..., "status": "NO_INDEPENDENT_FRAMES", "candidate_count": len(pooled_candidates), "tier1_count": ..., "nms_selected_count": len(nms_selected)}`) so a failed split is auditable instead of `null`. |
| F2 | `panel_segmentation.py:218-242` | The tier gates assume a bottom-left axis. For right-edge plots use the best supported adjacent side pair (e.g. bottom+right) instead of always bottom+left, and/or score candidates by the graded coverage instead of hard `>=0.82` gates. `auto-02`'s 4 frames have `bottom=1.0`, `left=1.0` but are then all NMS-suppressed, so F3 matters more. |
| F3 | `panel_segmentation.py:93-113` (`greedy_nms`) | IoU >= 0.10 (or containment) collapses a family of nested right-edge frames to one. Use IoU >= 0.30-0.50 for NMS, or first cluster candidates per spatial region and keep the strongest per cluster, so nested distractors do not consume the whole pool. |
| F4 | `panel_segmentation.py:162-242` | The same frame is re-detected at many nearby offsets (e.g. 24 boxes around one right-edge axis). Adding a pre-NMS spatial dedup (IoU >= 0.50 already exists) with a tighter center-distance rule would reduce the pool before tiering. |
| F5 | `panel_segmentation.py:39` (`vector_frame_boxes` is a parameter of `detect_panel_regions`) | The native rectangle hint hook already exists, but `page_0020`'s rectangles are table rules, not frames - so no gain here. It remains the right hook for papers whose native layer has real axis frames. |

No change is recommended to the saved panel geometry for this figure: the OCR-mask segmentation (`2 panels`,
caption budget `A/H`) is consistent with the recorded evidence; the missing piece is the failed-frame split.

## 4. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l23b_nanolett_t48_forensics_20261210/`.
- `L23B_DIAGNOSTICS.json` contains only coordinates, side-coverage fractions, candidate counts and diagnostics
  (no image data, no paper text).
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
