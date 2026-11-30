# Experimental raster trajectory reconstruction

This is an isolated experimental path-discovery command. It does not replace
or change the regular `sfd scan` / `sfd run` processing pipeline.

## Usage

    sfd trace-image panel.png --plot-box X0 Y0 X1 Y1 --out trajectory_review

The plot box uses original-image pixel coordinates in x0, y0, x1, y1 order.
Normalized fractions from 0 to 1 are also accepted. The output directory must
be empty or absent. It contains an offline HTML review page, source and mask
images, combined and per-track overlays, point CSV, inventory CSV and JSON
diagnostics.

## Current experimental method

The detector extracts vertical foreground runs independently in each image
column. It estimates a local undirected tangent from the contrast structure
tensor, then builds a directed acyclic transition graph between runs in
successive columns. A successive-shortest-path min-cost-flow solver selects
node-disjoint paths jointly. Each source run has unit capacity, and residual
edges allow later augmentations to reroute earlier choices instead of consuming
nodes by sequential greedy peeling.

Transition costs account for horizontal gaps, local tangent disagreement,
source-colour differences and run-width differences. The solver is bounded by
node and edge budgets and returns `NEEDS_REVIEW` instead of attempting an
unbounded graph.

Each path is described separately from its review classification. Solid paths
use a continuous-path gate. Discontinuous paths are only promoted to review
candidates when segment lengths and gaps show a sufficiently regular dash
pattern; irregular fragment collections remain
`UNRESOLVED_FRAGMENT_PATH`. Short periodic candidates can therefore be
reviewed without lowering the solid-line minimum point threshold.

## Track status and diagnostic field semantics

The per-track `tracks[].status` value is authoritative:

- `CANDIDATE_REVIEW`: eligible for human review. This is not acceptance as a
  scientifically valid measurement.
- `UNRESOLVED_FRAGMENT_PATH`: source evidence is retained, but the path cannot
  be confidently associated or classified. It is **not rejected**.
- `REJECTED_WEAK_PATH`: the path has insufficient support and is excluded
  from human review.

The status-specific ID lists are exact indexes of those statuses:
`candidate_review_track_ids` contains only `CANDIDATE_REVIEW` IDs,
`unresolved_fragment_track_ids` contains only `UNRESOLVED_FRAGMENT_PATH`
IDs, and `rejected_candidate_track_ids` contains only
`REJECTED_WEAK_PATH` IDs.

For compatibility with consumers of the previous broad grouping,
`non_review_candidate_track_ids` retains the old meaning: every track not
eligible for review, including both unresolved and genuinely rejected tracks.
It must not be interpreted as a rejection list; new consumers should use the
three status-specific lists above.

`track_status_counts` counts every track by its
authoritative status; its values must sum to the number of entries in
`tracks`. Any future status value is retained as its own count rather than
silently folded into another category.

`trajectory_inventory.csv` records one authoritative status per track.
`all_series_digitized.csv` repeats that status on every point row so point
exports do not lose the review disposition. The JSON track records, top-level
ID lists, status counts, CSVs, and artifact summary must agree.

## Data integrity and limits

No morphology, interpolation, smoothing or gap filling is applied. Every
exported coordinate is an original source-image pixel. Dash and occlusion gaps
remain explicit independent segments. Node-disjoint selection prevents one
source run from being assigned to two reconstructed paths, but does not prove
that a path is a true scientific series.

All tracks remain review hypotheses, not accepted scientific measurements.
The command exports pixel coordinates only and performs no OCR or scientific
axis calibration. Plot-box selection is supplied by the caller and is not
automatically resolved by this command. It is intentionally not connected to
the default paper-processing pipeline while local real-image testing is
pending.

The synthetic test suite covers separate solid paths, dashed paths, crossings,
legend swatches, blank plots, source-pixel integrity, short periodic dashes,
irregular fragments, and node-disjoint global selection. Synthetic success is
not evidence of successful extraction from an unseen real figure.
