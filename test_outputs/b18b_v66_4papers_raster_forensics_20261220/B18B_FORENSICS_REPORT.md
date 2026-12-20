# B18b - production raster axis scan forensics for the 4 Main-only papers

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `dc860f48bbb74c5162763e8f4bccb47422b0c5f5` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Samples**: `B1-P07`, `B1-P12`, `B1-P14`, `B1-P20` - Main PDF SHA256 4/4 verified against the B11/B18 evidence
**Constraints honoured**: no pipeline rerun, no VLM / `opencode` CLI call, sources read-only, probe scripts not committed
**Probe cost**: 37.19 s for the production scans (90 s breaker, not triggered)

Redaction: anonymous IDs, figure file names, counts, pixel numbers and short OCR tokens only
(each token <= 80 characters). No caption, body text, local path or credential is included.

---

## Question 1 - does production enter `_profile_raster_axis_scan`?

| Paper | `_layout_requires_deferred_profile_filter` | Figures | `image_available` with `layout_temp_root=None` | Pre-match reasons |
|---|---|---:|---:|---|
| B1-P07 | **True** | 10 | **0 / 10** | CAPTION_INCLUDE_PATTERN_REQUIRED, EXCLUDED_BY_PROFILE_PATTERN |
| B1-P12 | **True** | 7 | **0 / 7** | CAPTION_INCLUDE_PATTERN_REQUIRED, EXCLUDED_BY_PROFILE_PATTERN |
| B1-P14 | **True** | 4 | **0 / 4** | CAPTION_INCLUDE_PATTERN_REQUIRED |
| B1-P20 | **True** | 4 | **0 / 4** | CAPTION_INCLUDE_PATTERN_REQUIRED |

- The deferred filter is True for all four (a Main PDF exists and the raster title fallback is enabled),
  so the scheduler prefilter is skipped and the full pipeline runs.
- The exported `figure_inventory.json` has `image_path = null` for every figure, so
  `_source_figure_image_path(paper_dir, figure, None)` returns None and `image_available = False`.
- **Exact interception point**: `pipeline.py:5233-5249` - the `image_available` term at line 5247 keeps
  the raster branch closed when no layout temp image exists. With the production layout temp root the
  images exist, which is why the scans below were run with the input-package Main PNGs as
  `resolved_image_path`.
- No figure reaches `match_target_figure` as MATCHED before the raster stage; all are
  `CAPTION_INCLUDE_PATTERN_REQUIRED` or `EXCLUDED_BY_PROFILE_PATTERN`.

## Question 2 - why B1-P12 / B1-P20 hit RIGHT in B14c but 0 in production

Production `_profile_raster_axis_scan(..., max_recognition_calls=320)` + `_match_raster_axis_strip_profile`:

| Paper / image | Status | Calls | Strip count | CE-like tokens in `sided_y_texts` |
|---|---|---:|---:|---|
| B1-P12 / MAIN_MAIN_FIG_P11_05.png | SCANNED (whole-image fallback) | 39 | - | none |
| B1-P12 / MAIN_MAIN_FIG_P12_06.png | NO_TEXT | 0 | - | none |
| B1-P12 / MAIN_MAIN_FIG_P14_07.png | SCANNED (structure-aware) | 200 | - | LEFT: `Capacitance retention (%)` variants |
| B1-P12 / MAIN_MAIN_FIG_P5_01.png | SCANNED (fallback) | 10 | - | none |
| B1-P12 / MAIN_MAIN_FIG_P6_02.png | SCANNED (fallback) | 6 | - | none |
| B1-P12 / MAIN_MAIN_FIG_P7_03.png | SCANNED (structure-aware) | 38 | - | none |
| B1-P12 / MAIN_MAIN_FIG_P9_04.png | SCANNED (structure-aware) | 99 | - | none |
| B1-P20 / MAIN_MAIN_FIG_P4_01.png | SCANNED (structure-aware) | 61 | - | none |
| B1-P20 / MAIN_MAIN_FIG_P5_02.png | SCANNED (fallback) | 6 | - | none |
| B1-P20 / MAIN_MAIN_FIG_P5_03.png | SCANNED (fallback) | 8 | - | none |
| B1-P20 / MAIN_MAIN_FIG_P7_04.png | SCANNED (fallback) | 6 | - | none |

- The scan runs and the Rec-only OCR reads real axis titles (`Capacitance retention (%)` on P12), so
  the recognizer is not the bottleneck.
- **Exact difference vs B14c**: B14c cut strips over the **full sub-panel height**, while production
  `_strip_specs` (axis_strip_ocr.py:246-261) limits every vertical strip to
  `[y0 - 0.15h, y1 + 0.15h]` around the **plot box**. The CE titles on P12/P20 lie outside that band,
  so they are never imaged. The 320-call cap was not reached (max 200) and every image was found.
- No `_match_raster_axis_strip_profile` rejection occurred: there was simply no CE token to feed it.

## Question 3 - B1-P14 `MAIN_MAIN_FIG_P15_04.png` panel 4

- Panel bbox: `(344, 381, 1005, 675)`; plot box local: `(80, 42, 581, 252)`; right vertical strip
  absolute: `(875, 391, 1005, 665)`.
- Recognized CE tokens (RIGHT side, 270 degrees):

| Tier | Token |
|---|---|
| TIER_1_PANEL_LOCAL | `ilombic efficiency (%)` |
| TIER_2_FULL_IMAGE | `lombic efficiency (%)` |
| TIER_2 pair | `lombic efficiency (%) Voltage (V)9` |

- The strip's vertical range is `391..665` = plot box `-15% / +15%` of its height (31.5 px each way).
  The Panel bottom is 675, so only **10 px** remain unused inside the Panel, and the token keeps losing
  one more prefix character per narrower tier (`ilombic` -> `lombic`).
- In the 270-degree view the missing prefix is at the rotated-left edge, which is the **bottom of the
  original strip**. **Diagnosis: the strip is too short at the bottom.** Needed margin: the remaining
  10 px to the Panel bottom plus roughly 30-40 px more (three missing characters at the observed cap
  height), i.e. about **40-50 px extra** below the plot box.

## Question 4 - B1-P07 CE label position and orientation

| Image | Calls | Tiers (count) | CE-like tokens |
|---|---:|---|---|
| MAIN_MAIN_FIG_P15_06.png | 103 | TIER_1 90/270 34, TIER_2 90/270 34, **TIER_3_TOP 0 deg 15** | none |
| MAIN_MAIN_FIG_P19_08.png | 144 | TIER_1 33, TIER_2 40, **TIER_3_TOP 0 deg 20** | none |

- No `%` / `eff` / `coul` / `CE` token appears in any side or tier, including the 0-degree top strips.
- The CE labels are **horizontal** (B11b showed all 7 vector CE lines are non-rotated) and sit in the
  mid-height figure body, not on the right-side vertical axis and not in the top band. The
  `TIER_3_TOP` strips only cover `[y0 - 0.15h, y0 + 0.10h]`, so a mid-figure horizontal CE label is
  outside every strip. It is neither a vertical right-axis title nor a top-edge horizontal label.

## Minimal fix suggestions

1. `axis_strip_ocr.py:246-261` - stop clipping the vertical strips to the Panel bbox and extend
   `vertical_top/vertical_bottom` from 15% to at least the full Panel height (this alone would have
   recovered the P14 prefix and likely the P12/P20 titles).
2. Add a 0-degree **mid-height** left/right strip (not only `TIER_3_TOP`) for horizontal CE labels such
   as those in P07.
3. `pipeline.py:5247` - when the figure image only exists in the layout temp root, make
   `_source_figure_image_path` resolve it so `image_available` is True for these VEC/rendered figures.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: 0 findings.
