# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit (corrected)

This audit corrects the coordinate direction and segment-status inconsistencies identified in review. It uses only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold, project-prior curve, or point editing was used.

## Source re-verification
- Path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (match=True)
- Size: 460 x 365
- Plot box (xyxy, half-open, origin top-left): `(85, 51, 457, 327)`
- Re-verification artifact: `IDENTITY_AUDIT_SOURCE_CHECK.png`, `IDENTITY_AUDIT_SOURCE_PROVENANCE_RECHECK.json`

## Coordinate correction
- All segment locations below are reported as **original-image pixel columns/rows** (`col,row`), not calibrated data coordinates.
- The tool's fitted x calibration (`x axis: 1.14162 .. -0.356041` from frame x=85..457) decreases left-to-right and is inconsistent with the visible x-axis labels, which increase left-to-right from approximately `-0.9` at x?140 to approximately `+1.8` at x?452.
- Therefore `cli_auto/F04-P01.json` calibrated x values must not be used to define left/right. The CSV/JSON remain calibrated data coordinates, but audit locations use pixel columns.

## Physical curve mapping used for identity
- Red solid curve: top red ink from approximately `(411,91)` down-left to `(137,138)` ? target `Modified Cu` (red solid).
- Red dashed curve: bottom red ink at rows 221-233, columns 260-368 ? target `Modified Cu with Zn` (red dashed).
- Gray solid curve: steep gray ink from approximately `(210,99)` down-left to `(135,284)` ? target `Normal Cu` (gray solid).
- Gray dashed curve: bottom gray ink at rows 271-309, columns 218-432 ? target `Normal Cu with Zn` (gray dashed).

## MATCH / MISMATCH / UNCERTAIN definition
- `MATCH`: the extracted segment follows the target physical curve in the original image (same color and line style).
- `MISMATCH`: the extracted segment follows a different physical curve or non-target ink.
- `UNCERTAIN`: no reliable correspondence to original ink; includes predicted, interpolated, spurious, or unclassified segments.

## Per-series, per-segment findings (pixel columns/rows)

| Series | Tool color | Target identity | Pixel segment (cols, rows) | Status | Explanation | Confidence |
|---|---|---|---|---|---|---|
| Series 1 | #f99c9d | Modified Cu (red solid) | cols 134-204, rows 94-119 | MATCH | Follows the top red solid curve. | MEDIUM |
| Series 1 | #f99c9d | Modified Cu (red solid) | cols 218-444, rows 225-254 | MISMATCH | Follows the bottom red dashed curve, not the target red solid curve. | MEDIUM |
| Series 2 | #808384 | Normal Cu (gray solid) | cols 134-213, rows 98-285 | MATCH | Follows the steep gray solid curve. | MEDIUM |
| Series 2 | #808384 | Normal Cu (gray solid) | cols 218-430, rows 271-309 | MISMATCH | Follows the bottom gray dashed curve, not the target gray solid curve. | MEDIUM |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 154-432, rows 91-118 | MISMATCH | Follows the top red solid curve, not the target red dashed curve. | MEDIUM |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 136-366, rows 120-200 | UNCERTAIN | Median nearest-ink distance is large (red ~37.5 px); points are not reliably on original red ink and include predicted/interpolated or spurious positions. | LOW |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 284-288, rows 228-228 | MATCH | Follows the bottom red dashed curve. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 216-272, rows 91-96 | MISMATCH | Points lie on/near the top red solid strokes (nearest red ink ~1 px, gray ink ~2.5 px); not the target gray dashed curve. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 150-180, rows 121-141 | MISMATCH | Follows the steep gray solid curve, not the target gray dashed curve. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 260-430, rows 228-306 | MATCH | Follows the bottom gray dashed curve. | MEDIUM |

## Summary conclusions
- `Series 1` (`#f99c9d`): mixed. The left segment matches `Modified Cu` (red solid), but the right segment follows `Modified Cu with Zn` (red dashed). Overall **MISMATCH**.
- `Series 2` (`#808384`): mixed. The upper/left segment matches `Normal Cu` (gray solid), but the lower/right segment follows `Normal Cu with Zn` (gray dashed). Overall **MISMATCH**.
- `Series 3` (`#f87b7e`): mostly follows the non-target top red solid curve, includes an unreliable predicted/interpolated middle segment, and only two points reach the target bottom red dashed curve. Overall **UNCERTAIN/MISMATCH**.
- `Series 4` (`#a4a4a4`): mixed. The top points are contaminated by red solid ink, the middle follows the non-target gray solid curve, and only the lower segment follows `Normal Cu with Zn` (gray dashed). Overall **MISMATCH**.

## Gray solid vs gray dashed
The two gray series are color-binned separately, but their identities as `Normal Cu` (gray solid) versus `Normal Cu with Zn` (gray dashed) are **not reliably confirmed**. Series 2 and Series 4 both contain segments that follow the other gray curve, and Series 4 contains red-ink contamination. Status: **UNCERTAIN**.

## Tool success vs physical curve tracking
- The tool did output four series (`AUTO` ran successfully).
- The tool did not correctly trace four independent physical curves end-to-end. Every series contains at least one mismatched, contaminated, or unreliable segment.

## Legend contamination audit
- No legend text or legend line samples were identified outside the plot box. Outside-plot dark components are axis labels/ticks only.
- Inside the plot box, the top horizontal red strokes at columns 216-412, rows 91-96 are part of the top red solid curve ink (contiguous with the diagonal red ink at columns 137-182, rows 102-138 through anti-aliased/gapped stroke segments), not legend entries.
- `Series 4` points at columns 216-272, rows 91-96 lie on/near those red strokes. This is color/series misassignment or extraction contamination, not legend contamination.
- `Series 3` middle points at columns 136-366, rows 120-200 are not reliably on original red ink and are treated as predicted/interpolated rather than legend strokes.

## Overlay mapping
- `IDENTITY_AUDIT_OVERLAY.png` starts from the original source image and draws the tool's `pixel_points` in human audit colors (blue/green/magenta/cyan), distinct from tool colors.
- No extracted points were moved, resampled, deleted, or edited; only color-coded rendering and legend annotation were added.
- Pixel-column ranges in this CSV/MD are the authoritative segment locations.
