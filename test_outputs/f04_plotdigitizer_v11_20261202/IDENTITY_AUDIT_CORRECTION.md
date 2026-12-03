# IDENTITY_AUDIT_CORRECTION.md

## Fourth-review correction

The reviewer's third finding identified a remaining logical gap: Series 3's 107 points were marked `MATCH` for the red-dashed target but were only colour matches. This fourth correction addresses that.

### What was wrong
- Series 3's 107 points at cols 136-432, rows 91-139 were marked `MATCH` for the red-dashed target.
- These points trace physical red ink (colour match) but the target is specifically red-dashed; the red dashed physical trajectory is a separate dashed line above the continuous lower red trajectory.
- A colour-only match is not a match to the target red-dashed identity.

### What was fixed
- Status changed from `MATCH` to `COLOR_MATCH_STYLE_UNRESOLVED`.
- Added separate dimensions for (a) physical-ink correspondence, (b) colour correspondence, (c) line-style/curve identity.
- Series 1 and Series 3 confirmed non-overlapping (median distance 43 px in physical region).
- Second gray curve: my pixel-level analysis does not confirm a second lighter-gray dashed curve in the physical region. Series 4's 4 points (cols 150-180, rows 120-141) are too sparse and ambiguous to assign to any gray curve.

### Key findings
- Series 3: `COLOR_MATCH_STYLE_UNRESOLVED` (107 points trace physical red ink but dashed identity unresolved).
- Series 1 and Series 3 track different red curves (median distance 43 px).
- No evidence of a second gray curve in the physical region.
- Series 4's 4 points are too sparse/ambiguous to assign to any gray curve.
- Overall result: **FAIL/PARTIAL** (no complete identity reliably separated).

### What was wrong
- The second-review audit claimed rows 221-233 (red) and 271-309 (gray) were physical dashed curves.
- In fact those rows contain the in-plot legend: a line/curve sample followed by a text label, repeated for four entries.
- As a result, the tool's lower-portion points were labeled MATCH/MISMATCH/UNCERTAIN against non-existent 'bottom dashed curves'.

### Corrected legend detection
- Legend bounding box: columns 216-455, rows 218-310.
- Row 1: red solid sample + 'Modified Cu' (y~220-235).
- Row 2: red dashed samples + 'Modified Cu with Zn' (y~245-260).
- Row 3: gray solid sample + 'Normal Cu' (y~270-285).
- Row 4: gray dashed sample (faint) + 'Normal Cu with Zn' (y~295-309).
- Any extracted point inside the legend box is now classified `LEGEND_CONTAMINATION`.

### Corrected physical curves
- Red physical curves: columns 134-433, rows 90-143 (top region).
- Gray physical curve: columns 134-288, rows 91-282 (descending).

### Result
- Series 1: 83/102 points legend contamination (81%).
- Series 2: 67/109 points legend contamination (61%).
- Series 4: 63/79 points legend contamination (80%).
- Series 3: mostly physical red ink (107/147) but solid-vs-dashed unresolved.
- Overall result is **FAIL/PARTIAL**, now correctly attributed to legend contamination plus unresolved solid-vs-dashed identity.
