# B2b - V5.4.1 X-axis calibration and SI zero-point forensics

**Source**: `feat/v5.4.0-t63-target-figure-recall-20261212` @ `9fdd089089cf08efbed353a8246bcd021b6a6fd0`
**Data**: read-only reuse of the B2 run outputs (`B1-P01..B1-P20`) plus in-memory single-panel diagnosis on
the saved panel crops. No full 20-paper rerun, no source/test/config change.

Redaction: only anonymous paper IDs, numeric OCR tokens with pixel positions, rule names and short
diagnostic phrases are quoted (<= 120 characters). No paper text, title, PDF or screenshot is included.

Structured data: `B2B_FORENSICS_SUMMARY.json`.

---

## Target 1 (highest priority): why X never calibrates on `B1-P01` and `B1-P17`

Both panels calibrate Y from the left tick column but get **0 X anchors**. The X pipeline is:

1. `axis_text.py:1067` - `margin_y = max(8, plot_height * 0.22)`;
2. `axis_text.py:1086` - keep a token only if `y1 - margin_y <= cy <= y1 + margin_y` (`in_bottom_band`);
3. `axis_text.py:934` - `_select_horizontal_tick_row` keeps one dominant horizontal row;
4. `axis_text.py:908` + `1172-1173` - `_horizontal_row_aligned`; if false, `x_values = []`;
5. `axis_text.py:311` - `_robust_monotonic_subset` needs at least 2 ordered items;
6. `axis_text.py:723-726` - `status = NO_ROBUST_LINEAR_CONSENSUS`;
7. `calibration.py:9-12` - `fit_linear_axis` raises `At least two numeric anchors...`.

### `B1-P01` - X tick row falls just outside the bottom search band

| Item | Value |
|---|---|
| Plot box pixels | `[68, 26, 656, 157]` |
| Actual left-subplot bottom spine (dark-row scan) | `y = 110` |
| X tick row (OCR) | `y = 124.5-125.0` |
| X search band | `128.18 .. 185.82` (y1=157, margin_y=28.82) |
| Gap between band top and tick row | **3.18 px** |
| Valid X ticks after filtering | **0** |
| X calibration | `null` (0/9 series) |
| Y calibration | `CALIBRATED_NUMERIC` (7/9 series, LEFT) |

X tick row OCR tokens: `0` (x=112.5, y=124.5), `100` (182.0, 125.0), `200` (250.5, 124.5),
`300` (319.0, 125.0), `400` (388.0, 124.5).

Numeric tokens that do fall in the band: `0.6` (x=94.2, y=156.0) and `0.4` (x=525.0, y=173.0) - unrelated
labels that share no row. `_select_horizontal_tick_row` rejects both, `_horizontal_row_aligned` is false,
`x_values` is cleared, and the final status is `NO_ROBUST_LINEAR_CONSENSUS`.

**Root cause**: the detected plot box bottom (`157`) is ~47 px below the true X spine (`110`). The band
starts below the real X tick row, so a perfectly good numeric tick row is never considered.

### `B1-P17` - crop is truncated below the bottom spine and two subplots are merged

| Item | Value |
|---|---|
| Plot box pixels | `[170, 48, 1263, 287]` |
| Frame top / bottom spine (dark-row scan) | `y = 49` / `y = 320` |
| Image height | 335 px (only ~14 px below the bottom spine) |
| Subplot separators (dark-column scan) | `x = 788-789` and `891-892` |
| X search band | `234.42 .. 339.58` |
| Valid X ticks after filtering | **0** |
| X calibration | `null` (0/10 series) |
| Y calibration | `CALIBRATED_NUMERIC` (6/10 series) |

Numeric tokens in the band: `0.2` (x=871.0, y=265.5) and `0.0` (x=871.0, y=304.5). Both sit at the same
x pixel - they are the right subplot's Y tick labels, not an X row. They are rejected, `x_values` is
cleared, and the status is `NO_ROBUST_LINEAR_CONSENSUS`. Persisted diagnostics agree:
`input_count = 0`, X evidence empty, and the shared-origin step kept 3/4 candidates after dropping a Y-axis
copy of `0.0` at (871, 305) with reason `OFF_X_AXIS_BASELINE`.

**Root cause**: the panel crop cuts the figure at 335 px while the bottom spine is at 320 px, so the X tick
labels are clipped; the surviving numeric tokens in the band belong to the adjacent subplot's Y axis.

### Target 1 fix direction
Align the plot box bottom to the detected bottom spine (not the x-label text), and reject/repair boxes whose
bottom is far from the nearest long horizontal frame line. For multi-subplot crops, split by the vertical
separators before axis OCR.

---

## Target 2: SI whole-figure panels with 0 points (`B1-P08`, `B1-P09`, `B1-P11`)

All **9** zero-point SI panels share one state:

| Field | Value |
|---|---|
| `ocr_status` | `NOT_RUN` / `NO_SAVED_PANEL_IMAGE` |
| `trace_specification` | `NEEDS_REVIEW` / `SOURCE_IMAGE_UNAVAILABLE` |
| `reason` | `NO_SUPPORTED_TRACE_SPECIFICATION` |
| `plot_box_pixels` | `null` |

Panels: `B1-P08` 1 (`SI_FIG_P20_19/1`), `B1-P09` 2 (`SI_FIG_P12_14/1`, `SI_FIG_P13_15/1`),
`B1-P11` 6 (`SI_FIG_P13_12`, `P16_15`, `P18_17`, `P19_18`, `P21_20`, `P28_27`).

**Shared root cause**: the preprocessed package provides the SI figure bbox but **no SI figure image
asset**, so no panel crop can be saved. Evidence:
- scan of all 20 staged packages: **0 SI figure media assets** vs 160 non-SI (MAIN) figure assets;
- the upstream package itself (before staging) has 0 figure assets for the 24 SI figures of `B1-P08`;
- SI embedded images exist in `supplementary/...` but are not linked to figure IDs.

Exact code path:
- `pipeline.py:3929` - `is_main_pdf_figure` (SI is false);
- `pipeline.py:4105` - `panel_path = _safe_local_file(... figure.image_path)` -> `None`;
- `pipeline.py:4106` - `saved_crop = None`;
- `pipeline.py:4152-4157` - PDF bbox fallback is gated on `is_main_pdf_figure`;
- `pipeline.py:4255-4259` - `ocr_status = NOT_RUN / NO_SAVED_PANEL_IMAGE`;
- `trace_spec.py:115-116` - `if not image_path.is_file(): SOURCE_IMAGE_UNAVAILABLE`;
- `trajectory.py:1489-1491` - same guard returns `tracks: []`.

Not a segmentation, plot-box or tracing bug: the failure is before all of them, at image sourcing.
**Fix direction**: link `supplementary/.../embedded_images` to figure IDs by page/bbox, or render SI figure
bboxes from the SI PDF (the MAIN-only fallback is the precise gate to relax).

---

## Target 3: `B1-P15` - physical curves but no READY panel

`B1-P15` produced 7 physical series / 342 points in `MAIN_FIG_P4_03/auto-frame-01` (8 series total).

| Panel | Readiness | Reasons | Reported slots |
|---|---|---|---:|
| `MAIN_FIG_P4_03/auto-frame-01` | `NOT_READY_UNRESOLVED_CONDITIONS` | `NO_REPORTED_CONDITIONS` | 0 |
| `MAIN_FIG_P4_03/auto-frame-02` | `NOT_READY_UNRESOLVED_CONDITIONS` | `NO_REPORTED_CONDITIONS`, `CURVES_MISSING_OR_UNCALIBRATED` | 0 |
| `SI_FIG_P12_15/1` | `NOT_READY_UNRESOLVED_CONDITIONS` | `NO_REPORTED_CONDITIONS`, `CURVES_MISSING_OR_UNCALIBRATED` | 0 |

Slot states on the physical panel: every slot is `NOT_REPORTED` except
`cell_configuration = CONFLICTING_EVIDENCE` (which does not count as reported). This is a **condition
binding gap**, not a calibration gate - the axes are calibrated.

---

## Priority for V5.4.1

1. **Plot-box bottom alignment** to the true X spine (`B1-P01`, `B1-P17`, and the X-only frames in `B1-P18`).
2. **SI figure image sourcing** (`B1-P08`, `B1-P09`, `B1-P11`; one fix covers 9 panels).
3. **Condition binding** on calibrated panels (`B1-P15` and the condition gap in `B1-P18`).

## Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/b2b_v541_calib_and_si_forensics_20261212/`.
- In-memory diagnosis used the already-saved panel crops and the T63 source; nothing was written into the
  original workspace.
- `B2B_FORENSICS_SUMMARY.json` contains anonymous IDs, numbers, pixel positions and rule names only
  (max string 92). No paper text and no absolute local path.
- `stash@{0}` was not touched.
