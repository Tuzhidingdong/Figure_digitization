# IDENTITY_AUDIT_CORRECTION.md

## Sixth-review correction (disjoint index-based accounting)

### Problem reported
The fifth-review table used bounding boxes only. Series 4's `lightGrayDashed` group (cols 150-248, rows 92-141) had a bounding rectangle that geometrically contained the `darkGraySolid` group (cols 178-180, rows 121-128), so the table looked like it double-counted 2 points. The groups were disjoint, but the presentation was not traceable.

### Fix
Every group is now reported with the **original point indices** from `cli_auto/internal_series_pixel_points.json`. Each point is assigned to exactly one group, and the counts sum exactly to the raw array lengths (102 / 109 / 147 / 79).

### Series 4 disjoint partition
| Group | Point indices | n |
|---|---|---:|
| lightGrayDashed | 0-1, 9-10 | 4 |
| darkGraySolid | 2-3 | 2 |
| redSolid | 4-8, 11-13, 19-20 | 10 |
| LEGEND_CONTAMINATION | 14-18, 21-78 | 63 |
| **total** | 0-78 | **79** |

### Ambiguous points idx 9, 10
| idx | (col,row) | red solid | light-gray dashed |
|---|---|---:|---:|
| 9 | (246.0,92.0) | 1.0 | 0.0 |
| 10 | (248.0,92.0) | 1.0 | 0.0 |

These sit in the top convergence zone (cols 200-300, rows 88-102) where the red arc and light-gray strand are adjacent and anti-aliased. Assigned to light-gray dashed by the nearest-curve rule. Alternative reading (assign to red): **2 light-gray dashed + 2 dark-gray solid + 12 red + 63 legend = 79**. Both readings recorded; conclusion unchanged.

### Mask rule correction
masks restricted to interior data window x in [100,450), y in [85,320) (plot frame/borders and y-axis tick labels at x<120 excluded), legend box excluded; gray solid = gray pixels with r<160; gray dashed = gray pixels with r>=180 more than 6 px from any dark-gray pixel.

Dark-gray solid extent corrected from `cols 120-458, rows 50-353` (which was the plot frame/axes) to `cols 134-223, rows 96-284`.

### Conclusion
**FAIL/PARTIAL**, unchanged. The correction is about traceable, disjoint accounting, not a different verdict.
