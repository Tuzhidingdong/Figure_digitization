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

After bounded path selection, dashed fragments separated by a gap beyond the
flow-link limit may be associated only when their endpoint geometry supports a
continuation and the best match is reciprocal and unambiguous. Periodicity,
colour and run width are supporting checks, not sufficient reasons to join.
Confirmed joins remain explicit in diagnostics and are excluded from the
within-fragment dash-gap regularity calculation while their original gap is
preserved in the segments and `continuation_gaps_columns`. Competing matches remain separate; ambiguity is recorded in
`fragment_association.status == "AMBIGUOUS"`, while the authoritative track
status remains `UNRESOLVED_FRAGMENT_PATH`. No source pixels are added, moved
or assigned twice.

After bounded path selection, dashed fragments separated by a gap
beyond the flow-link limit may be associated only when endpoint geometry and
reciprocal best-match evidence support a continuation. In addition, the
terminal dash of the source fragment and the initial dash of the target
fragment must each be at least 0.65 of that fragment's median interior dash
length. A truncated boundary dash is evidence against continuation even when
endpoint extrapolation is close. Such a pair is refused as
`INCOMPLETE_BOUNDARY_DASH_RUN`; the incomplete fragment remains a separate
unresolved path, not a review candidate. This uses each fragment's observed
run-length distribution, not a fixed gap size, image identity, fixture
coordinate, or fragment ID.

## Track status and diagnostic field semantics

The per-track `tracks[].status` field is authoritative and has exactly three
values:

- `CANDIDATE_REVIEW`: eligible for human review; not accepted as a scientific
  measurement.
- `UNRESOLVED_FRAGMENT_PATH`: evidence is retained, but association or
  classification is unresolved. It is not rejected.
- `REJECTED_WEAK_PATH`: evidence is insufficiently supported and excluded
  from human review.

Association ambiguity remains visible in
`tracks[].fragment_association.status == "AMBIGUOUS"` and review metadata;
the top-level track status remains `UNRESOLVED_FRAGMENT_PATH`. No separate
top-level association status is emitted.

The three status-specific ID lists are exact indexes of these values:
`candidate_review_track_ids`, `unresolved_fragment_track_ids`, and
`rejected_candidate_track_ids`. They classify each track exactly once.
`non_review_candidate_track_ids` remains a compatibility grouping of
unresolved plus rejected IDs; it is not a rejection list.

`track_status_counts` and `artifact_summary.track_status_counts` count
every track by authoritative status. JSON track records, ID lists, counts,
inventory CSV, per-point status in `all_series_digitized.csv`, and the HTML
inventory must agree. Counts sum to the number of tracks.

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
irregular fragments, long-gap dashed continuation, nearby distinct dashed
paths, ambiguous continuation rejection, and node-disjoint global selection. Synthetic success is
not evidence of successful extraction from an unseen real figure.
