# IDENTITY_AUDIT_CORRECTION.md

## Third-review correction

The reviewer's second finding was **correct**: the legend is drawn inside the plot box, and the earlier audit misclassified the legend as 'physical dashed curves'. This third correction retracts that error.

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
