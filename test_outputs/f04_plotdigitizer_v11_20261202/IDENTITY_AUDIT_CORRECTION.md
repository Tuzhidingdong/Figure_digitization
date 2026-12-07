# IDENTITY_AUDIT_CORRECTION.md

## Seventh-review correction (Series 4 idx 9-10 -> UNCERTAIN)

### Reviewer point
A 1 px nearest-mask difference is not robust identity evidence where the mask is threshold-derived and the red and light-gray curves merge visually. idx 9 `(246,92)` and idx 10 `(248,92)` must be `UNCERTAIN` unless the source pixels unambiguously establish the light-gray strand.

### Evidence from the original pixels
At both points y=92 is the transition row between the neutral strand at y=91 and the saturated red arc at y=93:

| idx | center RGB | chroma | R-G | y=91 R-G | y=92 R-G | y=93 R-G |
|---|---|---:|---:|---|---|---|
| 9 | (201, 177, 175) | 26 | 24 | -8..9 | 3..62 | 96..138 |
| 10 | (199, 169, 168) | 31 | 30 | -8..9 | 12..63 | 100..138 |

| idx | red solid | red dashed | dark gray solid | light gray dashed |
|---|---:|---:|---:|---:|
| 9 | 1.00 | 45.04 | 23.35 | 0.00 |
| 10 | 1.00 | 47.04 | 25.32 | 0.00 |

The y=92 pixels are pale red (mean R-G +29.7/+33.7, row range +3..+62 / +12..+63), not neutral gray. The light-gray mask rule (`r >= 180` and >6 px from dark gray) does not exclude pale-red antialiasing, so the 0.0 px light-gray hit is a threshold artifact. Identity is not unambiguous -> `UNCERTAIN`.

### Series 4 partition after this review
| Group | Point indices | n |
|---|---|---:|
| lightGrayDashed | 0-1 | 2 |
| darkGraySolid | 2-3 | 2 |
| redSolid | 4-8, 11-13, 19-20 | 10 |
| UNCERTAIN | 9-10 | 2 |
| LEGEND_CONTAMINATION | 14-18, 21-78 | 63 |
| **total** | 0-78 | **79** |

Partition: 2 lightGrayDashed + 2 darkGraySolid + 10 redSolid + 2 UNCERTAIN + 63 LEGEND_CONTAMINATION = 79.

## Seventh-review correction (Series 2 idx 40-41 explanation)

Status stays `UNCERTAIN`, but the CSV explanation is corrected: idx 40-41 are at `(218,217.67)` and `(220,217.67)`, i.e. **y ~= 217.67**, which is just outside the half-open legend box starting at `y=218`. They are **off-curve / near-legend boundary**, not legend contamination.

## Sixth-review correction (disjoint index-based accounting, retained)

Every group is reported with the original point indices from `cli_auto/internal_series_pixel_points.json`. Each point is assigned to exactly one group, and the counts sum exactly to the raw array lengths (102 / 109 / 147 / 79). Dark-gray solid extent is `cols 134-223, rows 96-284` (plot frame/axes excluded).

### Mask rule
masks restricted to interior data window x in [100,450), y in [85,320) (plot frame/borders and y-axis tick labels at x<120 excluded), legend box excluded; gray solid = gray pixels with r<160; gray dashed = gray pixels with r>=180 more than 6 px from any dark-gray pixel.

### Conclusion
**FAIL/PARTIAL**, unchanged. The seventh review changes only audit classifications and explanations; no extracted point was moved, resampled, deleted or edited.
