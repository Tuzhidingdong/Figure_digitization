# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit (corrected, second review)

This audit uses only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold tuning, project-prior curve, or point editing was used.

## Source re-verification
- Path: `.../panels/F04-P01/01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (match=True)
- Size: 460 x 365
- Plot box (xyxy, half-open, origin top-left): `(85, 51, 457, 327)`
- Re-verification artifacts: `IDENTITY_AUDIT_SOURCE_CHECK.png`, `IDENTITY_AUDIT_SOURCE_PROVENANCE_RECHECK.json`

## Coordinate correction
- All segment locations are original-image pixel columns/rows.
- The tool's fitted x calibration (`x axis: 1.14162 .. -0.356041`) decreases left-to-right and is inconsistent with the visible x-axis labels, which increase left-to-right from approximately `-0.9` at x?140 to approximately `+1.8` at x?452.
- Therefore, calibrated x values are retained as tool output but are not used for left/right audit locations.

## Physical curve mapping used for identity
- Red solid curve: top red ink from approximately `(411,91)` to `(137,138)` ? target `Modified Cu` (red solid).
- Red dashed curve: bottom red ink at rows 221-233, columns 219-370 ? target `Modified Cu with Zn` (red dashed).
- Gray solid curve: steep gray ink from approximately `(210,99)` to `(135,284)` ? target `Normal Cu` (gray solid).
- Gray dashed curve: bottom gray ink at rows 271-309, columns 218-432 ? target `Normal Cu with Zn` (gray dashed).

## MATCH / MISMATCH / UNCERTAIN / LEGEND_CONTAMINATION definition
- `MATCH`: the extracted segment follows the target physical curve (same color and line style).
- `MISMATCH`: the extracted segment follows a different physical curve or non-target ink.
- `UNCERTAIN`: no reliable correspondence to original ink (predicted, interpolated, spurious, or off-curve).
- `LEGEND_CONTAMINATION`: reserved for points demonstrably on legend strokes/text. No point is classified this way in this audit (see legend check below).

## Legend check
- No legend text components were identified inside or outside the plot box. Outside-plot dark components are axis labels/ticks only.
- The components at rows 221-233 and 271-309 are physical dashed curves, not legend entries: they are continuous dashed curves spanning columns 219-370 and 218-432, respectively.
- The thin horizontal strokes at rows 228, 253, 279, and 304 are curve strokes, not legend line samples or text.
- Therefore, no extracted point is classified as `LEGEND_CONTAMINATION`.

## Per-series, per-segment findings (pixel columns/rows)

| Series | Tool color | Target identity | Pixel segment (cols, rows) | Status | Explanation | Confidence |
|---|---|---|---|---|---|---|
| Series 1 | #f99c9d | Modified Cu (red solid) | cols 134-204, rows 94-119 | MATCH | Follows the top red solid curve. | MEDIUM |
| Series 1 | #f99c9d | Modified Cu (red solid) | cols 228-324, rows 225-240 | MISMATCH | Follows the bottom red dashed curve, not the target red solid curve (23 points). | MEDIUM |
| Series 1 | #f99c9d | Modified Cu (red solid) | cols 218-444, rows 241-254 | UNCERTAIN | Off-curve/spurious points; median nearest red ink ~20.6 px (58 points). | LOW |
| Series 2 | #808384 | Normal Cu (gray solid) | cols 134-213, rows 98-285 | MATCH | Follows the steep gray solid curve. | MEDIUM |
| Series 2 | #808384 | Normal Cu (gray solid) | cols 218-430, rows 271-309 | MISMATCH | Follows the bottom gray dashed curve, not the target gray solid curve. | MEDIUM |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 154-432, rows 91-118 | MISMATCH | Follows the top red solid curve, not the target red dashed curve. | MEDIUM |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 136-366, rows 120-200 | UNCERTAIN | Off-curve/predicted points; median nearest red ink ~37.5 px (47 points). | LOW |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | cols 284-288, row 228 | MATCH | Two points lie on the bottom red dashed curve; not a continuous trace. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 216-272, rows 91-96 | MISMATCH | Points lie on top red solid strokes (red-ink contamination), not the target gray dashed curve. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 150-180, rows 121-141 | MISMATCH | Follows the steep gray solid curve, not the target gray dashed curve. | MEDIUM |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 260-286, rows 228-277 | UNCERTAIN | Off-curve points above the bottom gray dashed curve (11 points). | LOW |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | cols 288-430, rows 284-306 | MATCH | Follows the bottom gray dashed curve. | MEDIUM |

## Summary conclusions
- `Series 1` (`#f99c9d`): mixed. The left segment matches `Modified Cu` (red solid); the lower segment contains 23 points on the red dashed curve and 58 off-curve/spurious points. Overall **MISMATCH**.
- `Series 2` (`#808384`): mixed. The upper/left segment matches `Normal Cu` (gray solid); the lower segment follows `Normal Cu with Zn` (gray dashed). Overall **MISMATCH**.
- `Series 3` (`#f87b7e`): mostly follows the non-target top red solid curve, includes an unreliable middle segment, and has only two points on the target red dashed curve. Overall **UNCERTAIN/MISMATCH**.
- `Series 4` (`#a4a4a4`): mixed. The top points are contaminated by red solid ink, the middle follows the non-target gray solid curve, the lower segment has 11 off-curve points and 48 points on the target gray dashed curve. Overall **MISMATCH/PARTIAL**.

## Gray solid vs gray dashed
The two gray series are color-binned separately, but their identities as `Normal Cu` (gray solid) versus `Normal Cu with Zn` (gray dashed) are **not reliably confirmed**. `Series 2` and `Series 4` both contain segments that follow the other gray curve, and `Series 4` contains red-ink contamination and off-curve points. Status: **UNCERTAIN/PARTIAL**.

## Tool success vs physical curve tracking
- The tool did output four series (`AUTO` ran successfully).
- The tool did not correctly trace four independent physical curves end-to-end. Every series contains at least one mismatched, contaminated, off-curve, or extremely short segment.

## Legend check
- No legend text components were identified inside or outside the plot box.
- The bottom components at rows 221-233 and 271-309 are physical dashed curves, not legend entries.
- No extracted point is classified as `LEGEND_CONTAMINATION`.

## Overlay mapping
- `IDENTITY_AUDIT_OVERLAY.png` starts from the original source image and draws the tool's `pixel_points` in human audit colors (blue/green/magenta/cyan), distinct from tool colors.
- No extracted points were moved, resampled, deleted, or edited; only color-coded rendering and legend annotation were added.
- Pixel-column ranges in this CSV/MD are the authoritative segment locations.
