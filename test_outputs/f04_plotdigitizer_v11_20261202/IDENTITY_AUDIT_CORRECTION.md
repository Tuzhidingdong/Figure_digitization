# IDENTITY_AUDIT_CORRECTION.md

## Corrected issue

The first audit used calibrated data-x direction to describe left/right. The visible x-axis labels increase left-to-right, while the tool's fitted x calibration decreases left-to-right, so those labels were not valid for segment location. Segment locations are now reported as original-image pixel columns/rows.

## Status definition

- `MATCH`: the segment follows the target physical curve (same color and line style).
- `MISMATCH`: the segment follows a different physical curve or non-target ink.
- `UNCERTAIN`: no reliable correspondence to original ink.

## Corrected result

No four-way identity is confirmed. `Series 1`, `Series 2`, and `Series 4` are mismatched overall. `Series 3` is unreliable/uncertain overall. The two gray curves are not reliably distinguished.

## Legend audit

No legend text or legend line samples were identified in the image. The top red strokes are curve ink. `Series 4` top points lie on red solid ink and are treated as color/series contamination, not legend contamination.
