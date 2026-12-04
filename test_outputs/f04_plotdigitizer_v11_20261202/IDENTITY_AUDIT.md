# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit (corrected, fifth review)

This audit uses only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold tuning, project-prior curve, or point editing was used.

## Source re-verification
- Path: `.../panels/F04-P01/01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (match=True)
- Size: 460 x 365
- Plot box (xyxy, half-open, origin top-left): `(85, 51, 457, 327)`

## Error corrected from the fourth review
The fourth review claimed only ONE gray curve exists in the physical region and used a rectangular-window mean RGB (near white) to dismiss the second curve. **That statement is retracted.** The reviewer was correct: the source image contains a second, separate gray trajectory. A window mean RGB cannot disprove a curve because most pixels in any rectangular window are background.

## Physical curve map (four trajectories, restored)
Segment masks were rebuilt by per-row ink runs plus spatial separation, not window means.

| # | Curve | Target identity | Extent (cols, rows) | Evidence |
|---|---|---|---|---|
| 1 | Red solid | Modified Cu | cols 134-433, rows 90-143 | continuous arc; exactly one ink run per row over rows 99-143 |
| 2 | Red dashed | Modified Cu with Zn | cols 134-201, rows 93-99 | separate left arc with isolated runs/gaps (e.g. row 96 has runs 151-160 and 171-179 with a gap at 161-170) |
| 3 | Gray solid (dark) | Normal Cu | cols 120-458, rows 50-353 | continuous dark (r<160) descending curve |
| 4 | Gray dashed (light) | Normal Cu with Zn | cols 134-288, rows 91-177 | separate LIGHT strand spatially between the red and dark-gray curves, with gaps; at row 120 the three strands are red x=151, light x=165, dark x=183 (spatially distinct, not anti-aliasing of one line) |

Evidence image: `IDENTITY_AUDIT_CURVEMAP.png` (red solid, orange = red dashed, dark = gray solid, blue = light gray dashed, plus extracted points).

## Legend (unchanged)
Legend is inside the plot box, bottom-right: columns 216-455, rows 218-310, four rows (red solid / red dashed / gray solid / gray dashed samples plus text). Points inside this box remain `LEGEND_CONTAMINATION`.

## Evaluation dimensions
Three dimensions per segment: (a) physical-ink correspondence, (b) colour correspondence, (c) line-style / curve identity (solid vs dashed, and which of the four physical trajectories).

Status values: `MATCH` (on the target physical curve), `MISMATCH` (on a different physical curve or wrong colour ink), `UNCERTAIN` (no reliable ink correspondence), `LEGEND_CONTAMINATION` (inside legend box).

## Per-series, per-segment findings (pixel columns/rows)

| Series | Tool color | Target identity | Pixel segment (cols, rows) | Points | Status |
|---|---|---|---|---:|---|
| Series 1 | #f99c9d | Modified Cu (red solid) | 152-196, 94-99 | 12 | MISMATCH |
| Series 1 | #f99c9d | Modified Cu (red solid) | 134-204, 95-141 | 5 | MATCH |
| Series 1 | #f99c9d | Modified Cu (red solid) | 136-138, 118-119 | 2 | UNCERTAIN |
| Series 1 | #f99c9d | Modified Cu (red solid) | legend box 216-455, 218-310 | 83 | LEGEND_CONTAMINATION |
| Series 2 | #808384 | Normal Cu (gray solid) | 134-212, 99-282 | 40 | MATCH |
| Series 2 | #808384 | Normal Cu (gray solid) | 218-220, 217-217 | 2 | UNCERTAIN |
| Series 2 | #808384 | Normal Cu (gray solid) | legend box 216-455, 218-310 | 67 | LEGEND_CONTAMINATION |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 136-432, 91-139 | 107 | MISMATCH |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 260-366, 138-199 | 38 | UNCERTAIN |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | legend box 216-455, 218-310 | 2 | LEGEND_CONTAMINATION |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 150-248, 92-141 | 4 | MATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 178-180, 120-127 | 2 | MISMATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 216-272, 91-96 | 10 | MISMATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | legend box 216-455, 218-310 | 63 | LEGEND_CONTAMINATION |

## Series 4 candidate points: per-point nearest-ink evidence
Per-point nearest distance in pixels to each physical curve mask (0 = on ink).

| Point (col,row) | red solid | red dashed | gray solid (dark) | gray dashed (light) | Nearest |
|---|---:|---:|---:|---:|---|
| (150,141) | 11.2 | 43.7 | 19.9 | 0.0 | lightGrayDashed (0.0 px) |
| (152,137.5) | 10.5 | 40.5 | 19.5 | 0.5 | lightGrayDashed (0.5 px) |
| (178,127.5) | 20.7 | 31.5 | 0.5 | 14.5 | darkGraySolid (0.5 px) |
| (180,120.67) | 15.8 | 24.7 | 2.0 | 11.4 | darkGraySolid (2.0 px) |

- Two of the four candidate points ((150,141) and (152,137.5)) lie ON the light-gray dashed curve (0.0-0.5 px).
- The other two ((178,127.5) and (180,120.67)) lie on the dark-gray SOLID curve (0.5-2.0 px), not on the dashed curve.
- Crops: `IDENTITY_AUDIT_S4_POINT_*.png`.

## Series 1 coordinate jump
Series 1's physical-region points split cleanly:
- (198,95), (200,96), (202,96), (204,96) on the red solid arc (0-1 px).
- (192,94), (194,94), (196,94), (178,95), (180,95), (156,96), (158,96), (172,96), (152,96), (154,96), (174,99), (176,99) on the red DASHED curve (0-3 px).
- (134,142) on the red solid arc's lower end (0.5 px).
- (136,119), (138,118) are ~11 px from any red ink: a spurious jump, `UNCERTAIN`.
- Crop: `IDENTITY_AUDIT_SERIES1_JUMP.png`.

## Series 1 vs Series 3
Series 1 and Series 3 do not overlap in the physical region (median nearest distance 43 px). They are not duplicated tracks of one curve.

## Summary conclusions
- `Series 1` (`#f99c9d`, target Modified Cu red solid): 12 on redDashed; 5 on redSolid; 2 on OFF; 83 legend. Overall **MISMATCH (12 of 19 physical points on the wrong red curve; 83% legend)**.
- `Series 2` (`#808384`, target Normal Cu gray solid): 40 on darkGraySolid; 2 on OFF; 67 legend. Overall **PARTIAL (40 points correctly on the gray solid curve, but 61% legend)**.
- `Series 3` (`#f87b7e`, target Modified Cu with Zn red dashed): 107 on redSolid; 38 on OFF; 2 legend. Overall **MISMATCH (all 107 physical points on the red solid curve, target is red dashed)**.
- `Series 4` (`#a4a4a4`, target Normal Cu with Zn gray dashed): 4 on lightGrayDashed; 2 on darkGraySolid; 10 on redSolid; 63 legend. Overall **FAIL (only 4 points on the light-gray dashed target; 2 on dark-gray solid; 10 on red ink; 63 legend)**.

## Gray solid vs gray dashed
Two distinct physical gray trajectories exist and are now mapped: the dark-gray SOLID curve (cols 120-458, rows 50-353) and the light-gray DASHED curve (cols 134-288, rows 91-177). The tool did NOT separate them: Series 2 traced the dark solid curve and also 67 legend points; Series 4 produced only 4 points on the light-gray dashed curve, 2 on the dark solid curve, 10 on red ink and 63 legend points. The light-gray dashed curve (`Normal Cu with Zn`) was only fragmentarily captured (4 points). Status: **not reliably separated / FAIL**.

## Tool success vs physical curve tracking
- The tool produced four series (`AUTO` exit 0).
- It did not correctly trace four independent physical curves end-to-end.
- Series 1, Series 2 and Series 4 are dominated by in-plot LEGEND contamination.
- Series 3 traced the wrong red curve (solid instead of dashed) for its target identity.
- No series was manually labeled, seeded, edited, or guided by project priors. No extracted points were moved or edited.

## Overlay mapping
- `IDENTITY_AUDIT_OVERLAY.png` / `IDENTITY_AUDIT_CURVEMAP.png`: orange = legend-contaminated points; blue/green/magenta/orange = per-series physical points; yellow box = legend region; small dots = physical curve masks.
- `IDENTITY_AUDIT_S4_POINT_*.png`: 29x29 crops around each Series 4 candidate point, 8x zoom.
- `IDENTITY_AUDIT_SERIES1_JUMP.png`: cols 128-220, rows 88-110, showing Series 1's split.
