# Conservative trajectory-fragment association (experimental)

## Purpose and boundary

This module is an independently testable proposal stage for paths that the
raster detector has already extracted. It is not connected to the detector or
the production pipeline. It does not change path selection, add pixels, fill
gaps, smooth points, or calibrate axes. Its input is a set of source-pixel
fragments with stable IDs; its output is a set of grouped hypotheses and
machine-readable evidence.

## Input and preservation contract

Each input item contains fragment_id and points. Every point contains
consecutive integer x columns (no internal gaps), integer y, positive width,
and source RGB. A fragment is exactly one contiguous observed source stroke;
callers must split a track with an internal empty column into separately
identified fragments before association. Empty columns are never counted as
observed stroke length. Duplicate source coordinates across fragments are also
rejected because association must preserve the detector's node-disjoint assignment. Each
output segments entry contains the original fragment ID and a verbatim copy
of its original point records. A grouped track is therefore a list of source
segments, never a flattened or interpolated point chain.

## Evidence model

For a candidate continuation from fragment A to fragment B, where B begins to
the right of A, the stage records:

- horizontal gap columns, endpoint Euclidean distance, fragment lengths, and
  the gap-to-shorter-fragment-length ratio;
- A's locally fitted end tangent and B's locally fitted start tangent;
- A's end-tangent extrapolation to B's first x coordinate and the vertical
  residual from that prediction to B's first point;
- local curvature disagreement, estimated from changes in adjacent local
  slopes near the two endpoints;
- median source RGB distance and relative median run-width difference;
- source/target fragment lengths and each normalised cost contribution.

Default hard refusals are: non-forward direction, gap above 40 columns,
vertical extrapolation residual above 4 px, tangent disagreement above 28°,
curvature disagreement above 0.75, RGB distance above 55, or relative run-width
difference above 0.75. The surviving features are combined with fixed weights:

| Feature | Weight |
| --- | ---: |
| Horizontal gap | 0.18 |
| Endpoint extrapolation residual | 0.25 |
| Tangent disagreement | 0.20 |
| Curvature disagreement | 0.10 |
| Source RGB distance | 0.15 |
| Run-width difference | 0.12 |

A pair must also have total cost no greater than 0.62. A link is accepted only
when it is the unique best outgoing continuation of A and the unique best
incoming predecessor of B, with at least 0.08 cost separation from the next
alternative at both ends. Nearest endpoint distance alone is never sufficient.
Ties, forks, merges, and non-reciprocal matches remain separate unresolved
records. The diagnostics preserve the alternatives and explicit refusal
reasons.

The stage is bounded to 500 input fragments and 10,000 forward, gap-bounded
candidate pairs per call. Overlapping, backward, and out-of-range pairs are
skipped before they consume the candidate-pair scoring budget.

## Solid occlusion versus dashed strokes

The stage classifies a grouped chain only after associations are resolved.

- DASHED_CANDIDATE requires at least three distinct fragments, positive gaps,
  gap coefficient of variation at most 0.55, segment-length coefficient of
  variation at most 0.60, and median gap/segment-length ratio from 0.20 to 1.80.
- SOLID_WITH_OCCLUSION_CANDIDATE requires at least two fragments, every
  fragment at least 12 columns long, positive gaps, and median gap/segment-length
  ratio at most 0.25.
- Two short fragments, irregular distributions, and all chains that satisfy
  neither rule remain UNRESOLVED_FRAGMENT_PATH.

Each fragment remains a separate entry in segments, including for dashed
chains. This preserves the observed dash and occlusion boundaries exactly.

## Output diagnostics

association_diagnostics.proposed_associations includes the two fragment IDs,
feature vector, fixed-cost score, confidence proxy (1 - cost), competing
alternatives on both ends, best-cost margins, decision, and refusal reasons.
Each grouped track includes source fragment IDs, source segments, accepted-link
evidence, classification measurements, classification rule, and the
conservative status. These are review hypotheses, not scientifically accepted
curves. The confidence proxy is a ranking diagnostic, not a calibrated
probability.

## Non-goals

No automatic panel detection, line-family assignment, detector integration,
parameter tuning against F04-P01, source-pixel generation, interpolation,
bridging, smoothing, morphology, or scientific accuracy claim is made here.
