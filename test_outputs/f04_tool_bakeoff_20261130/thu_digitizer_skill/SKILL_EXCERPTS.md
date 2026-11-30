# SKILL.md / reference excerpts (paths + exact line numbers)

All paths are relative to the cloned repo root at commit
`0700dfbd12b13aae681643786b383328833b0e1a`
(`C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\thu_digitizer\thu-digitizer`).
Quotes are short; line numbers are from the 1-based `read` output. These are
**documented capabilities**, not results tested on F04-P01.

---

## 1. Continuous curves

`SKILL.md:145-170` — "Research-grade raster trace candidate (continuity mode)":
> 147: "For a line, time-series, ROC/PR, survival, or fitted-curve panel whose visible
> 148: stroke is continuous enough to follow, use the continuity candidate in
> 149: `scripts/digitize_line_chart.py` rather than relying on one-pixel-per-sample
> 150: colour lookup"
> 161: "This route fits an affine calibration in transformed value space (including
> 162: `log10`), accepts additional tick anchors, scores anti-aliased colour softly,
> 163: and follows the lowest-cost continuous path across candidate runs."
> 164-165: "It records coverage, jumps, support, per-sample pixel/value uncertainty,
> and explicit gap statuses. A blank or occluded span remains missing; it is never
> interpolated to make a complete table."
> 166-167: "Horizontal borders, gridlines, legends, crossings and same-colour
> annotations still require a verified ROI and a series-level review."
> 168-170: "The implementation is a candidate until the held-out raster benchmark
> and a matched WebPlotDigitizer comparison pass the promotion gates; the legacy
> `sample` mode remains available for backward-compatible runs."

`SKILL.md:198-215` — "Deterministic sampled line extraction": line samples at
user-supplied `--sample-values`, `--series name=#hex`, `--color-tolerance`,
optional pale `--error-color`; "Run the bundled script after axis calibration.
Pixel coordinates use the original raster, with `(0, 0)` at the upper-left."
(line 200).

`SKILL.md:341-343` — "Limits of v0.1": "a continuity-aware raster line candidate"
is listed alongside "calibrated colour-distinct lines plus pale error bars";
"For bars, OCR-heavy images, nonlinear or unsupported coordinates, **overlapping
series**, or unverified vector paths, retain the same evidence/refusal gates and
do not claim stable automation without dedicated held-out evidence."

`scripts/extractor_registry.py:37-51` — route `raster_line_color` is
`"validated_local_stable"` with implementation `scripts/digitize_line_chart.py`
and recovered representation "Visible colour-distinct curve samples, or
continuity-traced visible spans with support/gap uncertainty, plus separately
visible pale error intervals." Non-recoverable: "Hidden spans, source model
parameters, and raw observations."

`scripts/extractor_registry.py:102-118` — route `raster_complex_line_candidate`
("Complex line/step/fit composite"; multi_line, time_series, roc_curve,
survival_curve, scatter_with_fit, ...) has maturity
`"candidate_or_not_implemented_by_variant"` and **`implementation = None`**
(lines 117-118). There is no shipped implementation for complex multi-line.

`references/research-quality-baseline.md:79` — continuous-curve metrics:
"Pointwise normalized MAE/RMSE/P95 plus interpolation/integral error, endpoint
error, and missing-span rate."

---

## 2. Raw pixels / original-raster coordinate invariant

`SKILL.md:33-37` — "Original-raster coordinate invariant":
> 35: "Measure every raster against the exact original file recorded by SHA-256,
> width, and height. Keep all pixel coordinates in `original_raster_pixels`.
> Never measure a chat preview, thumbnail, browser screenshot, resized copy,
> enlarged crop, overlay, or recreation; use enlargement only for review. Refuse
> a source-contract mismatch instead of estimating a scale factor."

`SKILL.md:310` — quality gate: "Reject any raster measurement whose input hash or
dimensions differ from its original-pixel source contract."

`SKILL.md:287` (scatter-overlay route): "make a nearest-neighbour enlarged crop for
pixel review. Nearest-neighbour enlargement is evidence review, not new image
information."

`SKILL.md:113` — "Treat points, curves, rectangles, boxes, colour cells, error
bars, legends, and annotations as separate visible grammars before assembling
chart semantics."

---

## 3. Provenance / evidence audit

`SKILL.md:25-31` — "Evidence-bound adaptive execution":
> 27: "Keep source identity, original-pixel measurement, calibrated coordinates,
> non-invention, ambiguity labels, and review evidence as hard requirements."
> 29: "Preserve every deterministic report unchanged; never rewrite a failed
> script result as successful."

`SKILL.md:51-58` (PDF route): "Keep original PDF coordinates, coordinate-derived
values, display labels, calibration residuals, accepted/rejected path counts, and
a centre-ring overlay." (line 55)

`references/report-and-evolution.md:3-15` — "Required extraction evidence":
"Input-file hash and raster dimensions" (7); "Plot bounds and two calibration
anchors per linear axis" (9); "CSV values, JSON report, and an overlay or
reproduction" (10); "the applicable completeness evidence: a declared-slot
coverage ledger with standard reason codes, a compact-scatter residual audit, or
an explicit reason that neither applies" (13); "**Do not call an estimate an
extraction when it lacks pixel evidence. `not_extracted` is a valid and preferred
result.**" (15)

`references/weak-model-execution.md:7-28` — mandatory five-stage loop:
"Inventory the visible grammar" (9); "Lock exclusions before detection" (13);
"Run the registered primary detector ... Preserve the source hash, dimensions,
exact parameters, deterministic run ID, CSV, report, and overlay" (17-18);
"Run the family completeness check ... A residual pass may block authorization;
it must never add values" (20-24); "Review at original resolution" (26-28).

`references/weak-model-execution.md:30-48` — standard reason codes incl.
`visible_geometry_supported`, `no_supported_geometry`, `ambiguous_geometry`,
`calibration_geometry_conflict`, `occluded`/`fused`/`below_resolution`,
`not_drawn`, `unsupported_route`, `detector_residual`,
`source_contract_mismatch`; "Do not collapse these codes into generic
`not_extracted`." (47-48)

`references/report-and-evolution.md:37-47` — promotion loop: "Never auto-promote a
rule from a single image. Do not send benchmark images or corrections to remote
services unless the user explicitly authorizes it." (47)

---

## 4. Calibration

`SKILL.md:296-298` — quality gates: "Require two verified ticks per axis. For
nonlinear axes, stop and use a calibrated transform; do not apply a linear
mapping."

`SKILL.md:161-162` — continuity route "fits an affine calibration in transformed
value space (including `log10`), accepts additional tick anchors".

`SKILL.md:111` — "Locate plot bounds and the required axis anchors. Use OCR only
to propose labels; verify selected ticks against pixels or PDF geometry."

`references/vector-pdf-chart-extraction.md:33-37` — "Linear axis: fit
`value = a * coordinate_pt + b` from two or more ticks and save residuals. Log
axis: fit `log10(value) = a * coordinate_pt + b`, then convert with
`value = 10 ** (...)`. Nonlinear, broken, categorical, or uncertain axes: stop..."
Printed-label vs coordinate-derived values kept separate (line 39).

`references/unified-routing.md:62-67` — distinguishes `log10` (raw positive
values on a log axis) from `displayed_log10` (printed values already logarithms).

`SKILL.md:120` — histogram extractor takes "two x-axis calibration points, two
y-axis calibration points"; output "is calibrated bin edges and heights, not the
original raw observations."

---

## 5. Legend handling

`SKILL.md:113` — legends are a separate visible grammar (see §2 above).

`SKILL.md:250` — "When a legend or decorative swatch shares a series colour inside
the plot ROI, pass one or more visually verified `exclude_regions` (CLI:
`--exclude-region left,top,right,bottom`). The report must retain every excluded
component and the exclusion rectangles. Never use exclusion regions merely to
remove inconvenient candidate bars, and refuse when a legend cannot be separated
from plotted geometry."

`SKILL.md:56` / `SKILL.md:299` — PDF route: "Any ambiguous marker, legend, panel,
tick, or transform: use the calibrated raster workflow or return
`low_confidence`/`not_extracted`"; "exclude legend marks ... before accepting a
coordinate-derived value."

`SKILL.md:166-167` — "legends ... still require a verified ROI and a series-level
review" for continuity-mode lines.

`references/vector-pdf-chart-extraction.md:28-31` — "A separately excluded legend
ROI. Legend dots can be geometrically identical to plotted points."; produce an
overlay and "visually check that no legend symbol is ringed".

`references/official-source-data-validation.md:53` — "Exclude or separately label
legend symbols, decorative marks, rejected PDF paths, clipped points, and
unmatched source rows."

`references/research-quality-baseline.md:19,76` — legend association is a separate
layer; metric "legend-to-series macro-F1".

---

## 6. Dash / solid distinction

**No documented first-class solid-vs-dashed series-encoding capability was found.**
All dash/solid mentions are incidental:

`references/marker-line-candidate.md:16-23` — "Failure addressed": "A same-colour
**dashed reference line** can therefore become the next selected cluster and keep
the trace latched to the reference line." The candidate "Penalizes thin/low-fill
line-like evidence" (line 28). Dashes are treated as something to *avoid*, not as
a series attribute to decode.

`scripts/candidate_digitize_marker_line.py:165-167` — "Pixel amount and
two-dimensional support dominate continuity. This is what prevents a one-pixel
anti-aliased **dash** from beating a marker merely because the dash is closer to
the previously selected row." Lines 180-184 add a `structure_line_like` penalty
and extra penalty near reference lines.

`SKILL.md:304` — quality gate: "Keep **series colors distinct** from gridlines,
fills, and error bars. Sample a representative interior pixel, not an
anti-aliased edge." Series identity is keyed by colour, not by dash pattern
(`--series name=#RRGGBB`, `SKILL.md:209-212` and `:158`).

`scripts/recreate_line_figure.py:188,205-216` and
`scripts/build_gallery_evidence.py:244` — dash/solid appears only on the
*recreation/rendering* side (`line_style`, `dashes`), e.g. "The solid and dashed
model curves are reconstructed from the reported breakpoint/asymptote...".

`scripts/test_candidate_digitize_marker_line.py:54` —
`test_global_path_prefers_compact_markers_over_same_colour_reference_dashes`
confirms the design intent: prefer markers over same-colour dashes.

**Implication for F04-P01:** a red-solid vs red-dashed pair (and grey-solid vs
grey-dashed) cannot be separated by this Skill's colour-keyed series model; there
is no documented detection of stroke dash pattern as a discriminative feature,
and the documented quality gate explicitly wants distinct series colours. This
must be validated — not assumed — before any reuse.
