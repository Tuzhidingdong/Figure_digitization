# IDENTITY_AUDIT_CORRECTION.md

## Fifth-review correction (second gray curve restored)

### What was wrong in the fourth review
- The fourth review stated there is only ONE gray physical curve and used a rectangular-window mean RGB (244,242,242 over cols 150-180, rows 120-141) to dismiss the reviewer's second gray curve.
- That method is invalid: most pixels in a rectangular window are white background, so the mean is near white even when a thin dashed curve passes through it.
- That statement is **retracted**.

### What is now established
There are FOUR physical trajectories, confirmed by per-row ink runs and spatial separation:
1. Red solid (Modified Cu): cols 134-433, rows 90-143 - continuous arc.
2. Red dashed (Modified Cu with Zn): cols 134-201, rows 93-99 - separate left arc with gaps.
3. Gray solid, dark (Normal Cu): cols 120-458, rows 50-353 - continuous dark curve.
4. Gray dashed, light (Normal Cu with Zn): cols 134-288, rows 91-177 - separate light strand between the red and dark-gray curves, with gaps.

Spatial proof that the light strand is a separate curve and not anti-aliasing of the dark curve: at row 120 the three strands sit at col 151 (red), col 165 (light gray) and col 183 (dark gray), i.e. ~18 px apart.

### Series 4 candidate points (per-point evidence)
| Point | red solid | red dashed | gray solid (dark) | gray dashed (light) | Nearest |
|---|---:|---:|---:|---:|---|
| (150,141) | 11.2 | 43.7 | 19.9 | 0.0 | lightGrayDashed |
| (152,137.5) | 10.5 | 40.5 | 19.5 | 0.5 | lightGrayDashed |
| (178,127.5) | 20.7 | 31.5 | 0.5 | 14.5 | darkGraySolid |
| (180,120.67) | 15.8 | 24.7 | 2.0 | 11.4 | darkGraySolid |

Two of the four points lie on the light-gray dashed curve; two lie on the dark-gray solid curve.

### Reclassification
- Series 3: 107 points all on the red SOLID curve -> `MISMATCH` (was `COLOR_MATCH_STYLE_UNRESOLVED`).
- Series 1: split into 12 points on red dashed (`MISMATCH`), 5 on red solid (`MATCH`), 2 off-curve (`UNCERTAIN`).
- Series 2: 40 points on the dark-gray solid curve (`MATCH`), 67 legend.
- Series 4: 4 points on the light-gray dashed curve (`MATCH`, partial), 2 on dark-gray solid (`MISMATCH`), 10 on red ink (`MISMATCH`), 63 legend.

### Conclusion
**FAIL/PARTIAL.** The four physical trajectories are now correctly mapped, but the tool traced only fragments: Series 2 captured the gray solid curve partially, Series 4 captured only 4 points of the gray dashed curve, Series 3 traced the wrong red curve, and Series 1/2/4 are dominated by legend contamination. None of the four complete identities was reliably separated.
