# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit (corrected, third review)

This audit uses only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold tuning, project-prior curve, or point editing was used.

## Source re-verification
- Path: `.../panels/F04-P01/01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (match=True)
- Size: 460 x 365
- Plot box (xyxy, half-open, origin top-left): `(85, 51, 457, 327)`

## Coordinate correction
- All segment locations are original-image pixel columns/rows.
- The tool's fitted x calibration decreases left-to-right and is inconsistent with the visible x-axis labels, so calibrated x values are not used for left/right audit locations.

## Legend location (corrected - this is the key correction)
The legend is drawn **inside** the plot box, in the bottom-right corner. This was the reviewer's point and it is confirmed. The legend contains four rows of a line/curve sample followed by its text label:

| Row | Sample | Text | Closest pixel bands |
|---|---|---|---|
| 1 | red solid | Modified Cu | sample x218-254 y228-230; text x259-446 y220-235 |
| 2 | red dashed | Modified Cu with Zn | dashes x218-249 y253-255; text x259-446 y245-260 |
| 3 | gray solid | Normal Cu | sample x218-254 y278-280; text x259-395 y270-285 |
| 4 | gray dashed | Normal Cu with Zn | text x259-432 y295-309 (dash sample faint) |

The legend bounding box used for point classification is columns 216-455, rows 218-310 (half-open, origin top-left). Every extracted point inside this box is classified `LEGEND_CONTAMINATION`.

## Physical curves (corrected, fourth review)
The physical data curves are confined to the top-left of the plot box:
- Red physical curves: (a) continuous lower red trajectory (cols 134-204, rows 94-141) and (b) dashed upper red trajectory (cols 259-432, rows 91-99). These are two distinct red curves; Series 1 and Series 3 do not overlap (median distance 43 px in the physical region).
- Gray physical curve: descending from (288,91) to (137,272), columns 134-288, rows 91-282. My pixel-level analysis identifies ONE gray curve in this region. The reviewer's claim of a second lighter-gray dashed curve is not confirmed by my analysis: the area cols 150-180, rows 120-141 (where Series 4's 4 points fall) is predominantly empty (mean RGB 244,242,242) with no visible gray ink. Series 4's 4 points are too sparse and ambiguous to assign to any gray curve.
- The earlier audit's claim that rows 221-233 and 271-309 are 'physical dashed curves' was **wrong**: those rows are the in-plot legend.

## Status definitions (fourth review: separate dimensions)
Each segment is now evaluated along three dimensions:
- **Physical-ink correspondence**: does the segment follow any physical ink in the image?
- **Colour correspondence**: does the ink colour match the target series colour (red vs gray)?
- **Line-style / curve identity**: does the segment match the target solid-vs-dashed identity?

Status values:
- `MATCH`: physical-ink + colour correspondence; line-style identity still unresolved (tool exports no style).
- `COLOR_MATCH_STYLE_UNRESOLVED`: colour correspondence present, but line-style/curve identity cannot be confirmed (e.g. Series 3's 107 points trace physical red ink but the target is specifically red-dashed; the red dashed trajectory is a separate dashed line above the continuous lower red trajectory).
- `MISMATCH`: physical-ink correspondence present, but wrong colour (e.g. gray series on red ink).
- `UNCERTAIN`: no reliable ink correspondence (predicted/interpolated/off-curve).
- `LEGEND_CONTAMINATION`: point falls inside the in-plot legend box (text/line samples), not on a physical curve.

## Per-series, per-segment findings (pixel columns/rows)

| Series | Tool color | Target identity | Pixel segment (cols, rows) | Points | Status |
|---|---|---|---|---:|---|
| Series 1 | #f99c9d | Modified Cu (red solid) | 134-204, 94-141 | 17 | MATCH |
| Series 1 | #f99c9d | Modified Cu (red solid) | 136-138, 118-119 | 2 | UNCERTAIN |
| Series 1 | #f99c9d | Modified Cu (red solid) | 218-444, 224-254 | 83 | LEGEND_CONTAMINATION |
| Series 2 | #808384 | Normal Cu (gray solid) | 134-206, 100-282 | 37 | MATCH |
| Series 2 | #808384 | Normal Cu (gray solid) | 218-220, 217-217 | 2 | UNCERTAIN |
| Series 2 | #808384 | Normal Cu (gray solid) | 208-212, 99-99 | 3 | MISMATCH |
| Series 2 | #808384 | Normal Cu (gray solid) | 222-430, 275-306 | 67 | LEGEND_CONTAMINATION |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 136-432, 91-139 | 107 | COLOR_MATCH_STYLE_UNRESOLVED |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 260-366, 138-199 | 38 | UNCERTAIN |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 284-288, 228-228 | 2 | LEGEND_CONTAMINATION |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 216-272, 91-96 | 12 | MISMATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 150-180, 120-141 | 4 | MATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 260-430, 228-306 | 63 | LEGEND_CONTAMINATION |

## Summary conclusions
- `Series 1` (`#f99c9d`): 17 points on a physical red curve; 83 points (81%) on the in-plot red legend. Overall **LEGEND_CONTAMINATION dominant / FAIL**.
- `Series 2` (`#808384`): 37 points on the physical gray curve; 67 points (61%) on the in-plot gray legend. Overall **LEGEND_CONTAMINATION dominant / FAIL**.
- `Series 3` (`#f87b7e`): 107 points trace physical red ink (colour match) but line-style identity is `COLOR_MATCH_STYLE_UNRESOLVED` — the target is red-dashed but the points follow the continuous lower red trajectory; the red dashed physical trajectory is a separate dashed line above it. 38 off-curve, 2 on legend text. Overall **COLOR_MATCH_STYLE_UNRESOLVED**.
- `Series 4` (`#a4a4a4`): 63 points (80%) on the in-plot legend (mostly 'Normal Cu with Zn' text); only 4 on a physical gray curve and 12 on the wrong (red) ink. Overall **LEGEND_CONTAMINATION dominant / FAIL**.

## Gray solid vs gray dashed
Not reliably distinguished. `Series 2` and `Series 4` both trace the gray **legend** text rather than two separate physical gray curves. My pixel-level analysis identifies ONE gray curve in the physical region (descending from (288,91) to (137,272)). The reviewer's claim of a second lighter-gray dashed curve is not confirmed: the area cols 150-180, rows 120-141 (where Series 4's 4 points fall) is predominantly empty (mean RGB 244,242,242) with no visible gray ink. Series 4's 4 points are too sparse and ambiguous to assign to any gray curve. Status: **UNCERTAIN (not demonstrated)**.

## Tool success vs physical curve tracking
- The tool did output four series (`AUTO` ran successfully).
- The tool did **not** correctly trace four independent physical curves end-to-end. It traced the in-plot legend text as if those glyphs were lower dashed curves, and it did not demonstrate solid-vs-dashed separation.
- This is a **legend-contamination failure**, not merely a colour-separation failure.

## Overlay mapping
- `IDENTITY_AUDIT_OVERLAY.png`: original image + all extracted points. Orange = legend-contaminated points; blue/green/magenta/cyan = per-series physical points. Yellow box = legend region.
- `IDENTITY_AUDIT_LEGEND_CROP.png`: zoom on the legend region showing extracted points falling on legend text/samples.
- Per-series crops: `IDENTITY_AUDIT_SERIES*_SEG_*.png`.
- No extracted points were moved, resampled, deleted, or edited.
