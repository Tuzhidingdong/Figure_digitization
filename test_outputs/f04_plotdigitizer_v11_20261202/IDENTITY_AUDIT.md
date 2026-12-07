# F04-P01 Plot Digitizer v1.1 AUTO Series Identity Audit (corrected, seventh review)

This audit uses only the original F04-P01 image and the tool's exported data/pixel points. No manual tracing, seed, threshold tuning, project-prior curve, or point editing was used.

## Source re-verification
- Path: `.../panels/F04-P01/01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (match=True)
- Size: 460 x 365
- Plot box (xyxy, half-open, origin top-left): `(85, 51, 457, 327)`

## Seventh-review correction (Series 4 idx 9-10 reclassified UNCERTAIN)
The sixth review assigned idx 9 `(246,92)` and idx 10 `(248,92)` to the light-gray dashed group by the nearest-mask rule (0.0 px vs 1.0 px to red solid). The seventh review re-examined the original pixels: **the assignment is retracted and both points are now `UNCERTAIN`.**

At y=92 the source row is a pale-red/gray anti-aliasing blend: the neutral light-gray strand is at y=91 (mean R-G -1.9/-1.2, mean chroma 4.7/5.1) and the saturated red arc is at y=93 (mean R-G +121.5/+123.0). The y=92 row is pale red: mean R-G +29.7/+33.7 (row range +3..+62 / +12..+63), mean chroma 31.0/35.0 - not neutral gray. The light-gray mask (`r >= 180` and >6 px from dark gray) does not exclude pale-red antialiasing, so its 0.0 px hit is a threshold artifact, not proof of light-gray identity. The original pixels do **not** unambiguously establish the light-gray strand.

### Raw local RGB / chroma and distances to all four masks

| idx | (col,row) | center RGB | chroma | R-G | y=91 row mean RGB | y=92 row mean RGB | y=93 row mean RGB |
|---|---|---|---:|---:|---|---|---|
| 9 | (246,92) | (201, 177, 175) | 26 | 24 | (229.1, 231.0, 230.7) | (212.6, 182.9, 181.9) | (243.0, 121.5, 122.9) |
| 10 | (248,92) | (199, 169, 168) | 31 | 30 | (224.8, 226.0, 225.8) | (207.8, 174.1, 173.1) | (242.3, 119.3, 120.3) |

| idx | red solid | red dashed | dark gray solid | light gray dashed | nearest light-gray mask px | classification |
|---|---:|---:|---:|---:|---|---|
| 9 | 1.00 | 45.04 | 23.35 | 0.00 | (246, 92) | **UNCERTAIN** |
| 10 | 1.00 | 47.04 | 25.32 | 0.00 | (248, 92) | **UNCERTAIN** |

8x nearest-zoom crops with the candidate masks shown separately: `IDENTITY_AUDIT_S4_POINT_9_246_92.png`, `IDENTITY_AUDIT_S4_POINT_10_248_92.png`.

## Point-accounting correction (sixth review, retained)
All groups are reported with explicit original point indices from `cli_auto/internal_series_pixel_points.json`. Each point is assigned to exactly one group; the counts sum to 79 for Series 4 (and to 102 / 109 / 147 for Series 1 / 2 / 3).

## Mask rule (axes no longer counted as curve ink)
masks restricted to interior data window x in [100,450), y in [85,320) (plot frame/borders and y-axis tick labels at x<120 excluded), legend box excluded; gray solid = gray pixels with r<160; gray dashed = gray pixels with r>=180 more than 6 px from any dark-gray pixel.

## Physical curve map (four trajectories)

| # | Curve | Target identity | Extent (cols, rows) | Mask px |
|---|---|---|---|---:|
| 1 | Red solid | Modified Cu | cols 134-433, 90-143 | 798 |
| 2 | Red dashed | Modified Cu with Zn | cols 134-201, 93-99 | 77 |
| 3 | Gray solid (dark) | Normal Cu | cols 134-223, 96-284 | 314 |
| 4 | Gray dashed (light) | Normal Cu with Zn | cols 134-288, 91-177 | 98 |

Dark-gray solid extent is cols 134-223, rows 96-284 (plot frame/axes excluded).

### Top convergence zone (flagged as ambiguous)
Around cols 200-300, rows 88-102 all four curves are adjacent and anti-aliased. In this zone, nearest-curve distances are not decisive, and assignments there are stated explicitly with all distances.

## Legend (unchanged box; half-open boundary)
Legend is inside the plot box: columns 216-455, rows 218-310 (half-open). Points inside this box are `LEGEND_CONTAMINATION` and were not modified.

Series 2 idx 40-41 are at y ~= 217.67, i.e. just **outside** the half-open legend box (y >= 218). They are therefore **not** legend contamination; they are off-curve / near-legend boundary and remain `UNCERTAIN`.

## Evaluation dimensions
(a) physical-ink correspondence, (b) colour correspondence, (c) line-style / curve identity (which of the four physical trajectories).

Status values: `MATCH`, `MISMATCH`, `UNCERTAIN`, `LEGEND_CONTAMINATION`.

## Disjoint per-series partitioning (original point indices)

### Series 1 - tool colour #f99c9d, target: Modified Cu (red solid), n=102

| Group | Points | Point indices | Bounding box (cols, rows) | Status |
|---|---:|---|---|---|
| redSolid | 5 | 0, 15-18 | 134-204, 95-141 | MATCH |
| UNCERTAIN | 2 | 1-2 | 136-138, 118-119 | UNCERTAIN |
| redDashed | 12 | 3-14 | 152-196, 94-99 | MISMATCH |
| LEGEND_CONTAMINATION | 83 | 19-101 | 218-444, 224-254 | LEGEND_CONTAMINATION |

### Series 2 - tool colour #808384, target: Normal Cu (gray solid), n=109

| Group | Points | Point indices | Bounding box (cols, rows) | Status |
|---|---:|---|---|---|
| darkGraySolid | 40 | 0-39 | 134-212, 99-282 | MATCH |
| UNCERTAIN | 2 | 40-41 | 218-220, 217-217 | UNCERTAIN |
| LEGEND_CONTAMINATION | 67 | 42-108 | 222-430, 275-306 | LEGEND_CONTAMINATION |

### Series 3 - tool colour #f87b7e, target: Modified Cu with Zn (red dashed), n=147

| Group | Points | Point indices | Bounding box (cols, rows) | Status |
|---|---:|---|---|---|
| redSolid | 107 | 0-60, 67-68, 79-82, 98-102, 109-110, 114-146 | 136-432, 91-139 | MISMATCH |
| UNCERTAIN | 38 | 61-66, 69-72, 75-78, 83-97, 103-108, 111-113 | 260-366, 138-199 | UNCERTAIN |
| LEGEND_CONTAMINATION | 2 | 73-74 | 284-288, 228-228 | LEGEND_CONTAMINATION |

### Series 4 - tool colour #a4a4a4, target: Normal Cu with Zn (gray dashed), n=79

| Group | Points | Point indices | Bounding box (cols, rows) | Status |
|---|---:|---|---|---|
| lightGrayDashed | 2 | 0-1 | 150-152, 137-141 | MATCH |
| darkGraySolid | 2 | 2-3 | 178-180, 120-127 | MISMATCH |
| redSolid | 10 | 4-8, 11-13, 19-20 | 216-272, 91-96 | MISMATCH |
| UNCERTAIN | 2 | 9-10 | 246-248, 92-92 | UNCERTAIN |
| LEGEND_CONTAMINATION | 63 | 14-18, 21-78 | 260-430, 228-306 | LEGEND_CONTAMINATION |

All partitions are disjoint and complete (each point appears in exactly one group).

## Series 4 full disjoint partition

| Group | Point indices | n |
|---|---|---:|
| lightGrayDashed | 0-1 | 2 |
| darkGraySolid | 2-3 | 2 |
| redSolid | 4-8, 11-13, 19-20 | 10 |
| UNCERTAIN | 9-10 | 2 |
| LEGEND_CONTAMINATION | 14-18, 21-78 | 63 |

Sum = 79 (matches the raw array length): 2 lightGrayDashed + 2 darkGraySolid + 10 redSolid + 2 UNCERTAIN + 63 LEGEND_CONTAMINATION = 79.

## Series 1 coordinate jump (index-based)

| Group | Point indices | n |
|---|---|---:|
| redSolid | 0, 15-18 | 5 |
| UNCERTAIN | 1-2 | 2 |
| redDashed | 3-14 | 12 |
| LEGEND_CONTAMINATION | 19-101 | 83 |

Series 1 and Series 3 do not overlap in the physical region (median nearest distance 43 px).

## Summary conclusions
- `Series 1` (`#f99c9d`, target Modified Cu red solid): 5 redSolid + 2 UNCERTAIN + 12 redDashed + 83 LEGEND_CONTAMINATION = 102. Overall **MISMATCH (12 of 19 physical points on the wrong red curve; 81% legend contamination)**.
- `Series 2` (`#808384`, target Normal Cu gray solid): 40 darkGraySolid + 2 UNCERTAIN + 67 LEGEND_CONTAMINATION = 109. Overall **PARTIAL (40 points on the gray-solid curve, but 61% legend contamination)**.
- `Series 3` (`#f87b7e`, target Modified Cu with Zn red dashed): 107 redSolid + 38 UNCERTAIN + 2 LEGEND_CONTAMINATION = 147. Overall **MISMATCH (all 107 physical points on the red solid curve; target is red dashed)**.
- `Series 4` (`#a4a4a4`, target Normal Cu with Zn gray dashed): 2 lightGrayDashed + 2 darkGraySolid + 10 redSolid + 2 UNCERTAIN + 63 LEGEND_CONTAMINATION = 79. Overall **FAIL (only 2 points on the light-gray dashed target; 2 uncertain; 63 legend)**.

## Gray solid vs gray dashed
Two distinct physical gray trajectories exist and are mapped (dark solid cols 134-223, rows 96-284; light dashed cols 134-288, rows 91-177). The tool did not separate them: Series 2 traced the dark solid curve partially, and Series 4 produced only 2 definite points on the light dashed curve (plus 2 uncertain). Status: **not reliably separated / FAIL**.

## Tool success vs physical curve tracking
- Four series produced (`AUTO` exit 0), but no series traced a complete physical curve.
- Series 1, 2 and 4 are dominated by in-plot legend contamination.
- Series 3 traced the wrong red curve for its target identity.
- Series 4's light-gray dashed target received only 2 definite points.
- No series was manually labeled, seeded, edited, or guided by project priors. No extracted points were moved or edited.

## Overlay mapping
- `IDENTITY_AUDIT_CURVEMAP.png`: four physical curve masks + extracted points + legend box.
- `IDENTITY_AUDIT_S4_POINT_*.png`: 29x29 crops (8x zoom) at Series 4 candidate points; idx 9/10 crops show each candidate mask separately.
- `IDENTITY_AUDIT_SERIES1_JUMP.png`: cols 128-220, rows 88-110.
