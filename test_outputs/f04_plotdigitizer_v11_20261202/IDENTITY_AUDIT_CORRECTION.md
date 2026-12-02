# IDENTITY_AUDIT_CORRECTION.md

## Second-review correction

The second review asserted that rows y?228, 253, 279, and 304 are legend strokes/text inside the plot box. The source image was re-checked. No legend text components or legend line samples were identified inside or outside the plot box. The components at rows 221-233 and 271-309 are physical dashed curves.

## Legend check

- Outside-plot dark components are axis labels/ticks only.
- Inside-plot bottom components are physical dashed curves spanning columns 219-370 (red) and 218-432 (gray).
- No extracted point is classified as `LEGEND_CONTAMINATION`.

## Status correction

- `MATCH`: segment follows the target physical curve.
- `MISMATCH`: segment follows another physical curve or non-target ink.
- `UNCERTAIN`: no reliable correspondence to original ink.
- Bottom segments are split into on-curve and off-curve portions.
- Series 3 has only two points on the target red dashed curve; this is not a continuous trace.
