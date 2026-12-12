---
name: scientific-figure-data-skill
description: >
  Downstream, offline, evidence-first extraction of numerical scientific figure data
  from existing chem-literature paper outputs. Supports corpus-scale Windows processing,
  reviewable digitization artifacts, scientific series/entity/condition indexing, and ML export.
---

# Scientific Figure Data Skill

## Role

This is an independent downstream Skill. It consumes existing chem-literature outputs and source PDFs; it does not modify, rename, move, or delete upstream files.

The Skill converts Figure/Panel records and scientific plots into numerical Series with source evidence. It is not an autonomous research agent and must not invent measurements or scientific interpretations.

## V5.3.4 generic profile-driven and causal workflow

The Skill's core is domain-independent. Use an external Task Profile to supply target-selection expressions, chart morphology, and condition-slot vocabulary. The default extraction/condition-binding route is deterministic and **zero LLM/VLM by default**. OCR is a separate optional local stage enabled only by the user with `--ocr`. The optional generic `target_selection.require_caption_match` boolean defaults to `false`; when enabled, at least one caption include regex must match, and axis/expected-unit hints cannot independently admit a target.

Standard run:

```bash
sfd run --input-root INPUT_ROOT --output-root OUTPUT_ROOT --all --ocr --profile PATH_OR_NAME
```

`--profile` accepts a YAML/JSON path or a file name under `configs/profiles/`. The two cross-domain examples are `configs/profiles/example_azib_ce.yaml` and `configs/profiles/example_catalysis_kinetics.yaml`. Author profiles against `schemas/task_profile.schema.json` (JSON Schema 2020-12); the loader validates supported fields and regex expressions fail-closed.

A valid profile contains `profile_id`, `version`, `target_selection` (caption include/exclude, X/Y-axis, expected-unit regex arrays, and optional require_caption_match), `chart_morphology` (the four required booleans `continuous_line`, `marker_line`, `scatter`, `dual_y_allowed`), and `condition_slots` (unique slot name, value type, unit/extraction regexes, inheritance scope, required flag, and explicit-absence regexes). Numeric extraction regexes should prefer named value and unit groups; positional legacy captures remain supported. The profile funnel filters out-of-scope Figure/Panel targets before expensive extraction. Do not add profile-specific vocabulary to the kernel.

### Causal-ready handoff

The per-paper `causal_ready_bundle.json` is a machine-readable downstream handoff, not a replacement for canonical source artifacts. Its root identifies `CAUSAL_READY_FIGURE_DATA`, `DETERMINISTIC_RULES_ONLY`, `llm_vlm_dependency=false`, the four binding levels `PAPER → FIGURE → PANEL → SERIES`, the condition status contract, filters, counts, and panel records.

Each panel contains a stable `panel_contrast_group_id`, paper/figure/panel identity, `shared_controls`, `contrast_variables`, `unresolved_variables`, `causal_readiness`, and per-series entries. Each series includes a `data_object` identity with subject/measurement links; `conditions` with rule-bound and linked experiment/synthesis evidence; `raw_curve` with original X/Y values, raw values/labels, pixel coordinates, point order, path segment/Y-axis mapping evidence, counts, and source file/CSV-row references; and `trace_provenance` with extraction, QC, review, metadata, and source-digitization references.

Condition binding uses `REPORTED`, `EXPLICIT_ABSENT`, `NOT_REPORTED`, and `CONFLICTING_EVIDENCE`. Explicit absence requires positive source-text evidence; no match is `NOT_REPORTED`; contradictory evidence at a scope is `CONFLICTING_EVIDENCE`. A lower-level assertion overrides inherited higher-level evidence only according to its declared scope.

A panel is `READY_FOR_CAUSAL_REVIEW` only if it has at least one valid calibrated curve, at least one `REPORTED` condition slot, every `required: true` slot is resolved, and there is no `CONFLICTING_EVIDENCE`. Zero `REPORTED` slots force `NOT_READY_UNRESOLVED_CONDITIONS` with reason `NO_REPORTED_CONDITIONS`; calibrated curves or object-identity contrasts cannot bypass this gate. Shared controls and contrasts are assigned only when the compared conditions are fully known; otherwise the variable stays unresolved.

The standalone marker extractor records `DIRECT_MARKER_CENTROID` for direct marker observations and `DENSE_OVERLAP_UNCERTAIN` for ambiguous overlaps. Do not coerce ambiguous regions into points. Original curve/marker coordinates are retained; no interpolation, generated pixels, smoothing, normalization, or derived metrics are introduced by the causal export.

## Non-negotiable operating rules

1. Zero LLM tokens by default. Do not call an LLM or remote service. OCR is a local optional computer-vision/text-recognition feature, not an LLM. Only run OCR when the user explicitly enables --ocr.
2. Do not silently call paid models or fall back to paid models. The implementation does not require a model provider.
3. Preserve original values, source units, pixel coordinates, PDF page, figure/panel identity, source hashes, algorithm version, axis calibration evidence, and QC status.
4. Never infer a sample/entity link from a weak name match. Keep unresolved links UNASSIGNED / UNKNOWN and route them to review.
5. Do not treat a PDF vector path as a scientific trace merely because it is a path. It may be an axis, grid line, border, marker, glyph, or decorative graphic.
6. CV/EIS traces are ordered paths. Never sort their points by X. A non-monotonic trace requires an explicit ordered path or a validated dedicated extractor.
7. A numeric axis requires at least two explicit numeric anchors. An unnumbered spectral intensity axis must remain relative/arbitrary, not be presented as absolute signal.
8. Keep y_axis_side=UNASSIGNED when dual-axis association is uncertain.
9. Do not convert reference-electrode potentials from labels alone. If required electrolyte, filling solution/concentration, temperature, pH, conversion formula, and formula evidence are incomplete, retain the raw value and mark REFERENCE_CONVERSION_UNRESOLVED.
10. Do not collapse Battery gravimetric/areal/volumetric capacity or half-cell/full-cell scope. Do not equate PFAS parent removal, defluorination, fluoride release, and mineralization. Preserve <LOD / <LOQ as censored values, never zero.
11. All automatic QC thresholds are provisional until calibrated with user-approved, annotated real papers.
12. Do not overwrite REVIEWED_ACCEPTED results unless the user explicitly passes --force-recompute-reviewed; always retain the previous run.

## Hardware and streaming defaults

Target environment: Windows 10/11, 8 GB RAM, 4 logical CPU cores, no dedicated GPU.

- Default to --workers 1.
- Pull pages and panels sequentially with lazy processing.
- Render only the page/panel currently required; close the page and bitmap immediately after use.
- Save each panel's point batch to one panel_series.csv; keep paper metadata in JSON.
- SQLite is a rebuildable index and has one writer (the parent scheduler only).
- Keep the cross-page MAIN/SI text index compact; spill to a paper-local SQLite context index when the memory budget is exceeded.
- Avoid loading all papers or all image pixels into memory.
- If an optional dependency is unavailable, report the missing feature and continue with the remaining work where possible.

## Standard workflow

### 1. Discover and fingerprint upstream papers

    sfd scan --input-root INPUT_ROOT --output-root OUTPUT_ROOT

The output root must be separate from and outside the upstream input root. A corpus manifest stream stores per-paper input snapshots. Source artifacts are SHA256-hashed incrementally.

### 2. Preview and process

    sfd run --all --input-root INPUT_ROOT --output-root OUTPUT_ROOT --dry-run
    sfd run --all --input-root INPUT_ROOT --output-root OUTPUT_ROOT

Useful modes:

    sfd run --resume --input-root INPUT_ROOT --output-root OUTPUT_ROOT
    sfd run --failed-only --input-root INPUT_ROOT --output-root OUTPUT_ROOT
    sfd run --paper-id PAPER_ID --input-root INPUT_ROOT --output-root OUTPUT_ROOT

Keep --workers 1 on a normal office workstation. Increase workers only after measuring RAM and native-library stability on the target computer.

### 3. Inspect status and validate artifacts

    sfd status --output-root OUTPUT_ROOT
    sfd report --output-root OUTPUT_ROOT
    sfd validate --output-root OUTPUT_ROOT --input-root INPUT_ROOT

### 4. Query and export

    sfd query --output-root OUTPUT_ROOT --paper-id PAPER_ID
    sfd query --output-root OUTPUT_ROOT --technique CV --domain battery
    sfd query --output-root OUTPUT_ROOT --entity "Sample A"
    sfd query --output-root OUTPUT_ROOT --analyte PFOA
    sfd export --output-root OUTPUT_ROOT --out EXPORT_DIR --format csv
    sfd export --output-root OUTPUT_ROOT --out EXPORT_DIR --reviewed-only

The export manifest must keep review/QC flags and warn about incompatible or unresolved units, reference scales, metric bases, or conditions. Never merge scientifically incomparable series automatically.

Dimensional standardization is opt-in per series through `standardization.x_target_unit` and/or `standardization.y_target_unit` in the downstream digitization override. Only exact conversions in the deterministic unit-factor table may populate standardized export columns. Preserve all original values/units, report separate per-axis statuses and method/evidence IDs, and leave unsupported conversions unresolved. Do not infer target units or harmonize records automatically. Reference-electrode scale conversions are not dimensional conversions and must remain separate.

### 5. Review and apply corrections

Open review_helper.html in a local browser, select the paper output folder, inspect the source crop and traced overlay, and export a Review Patch JSON. Then:

    sfd review apply --output-root OUTPUT_ROOT --patch PATCH_PATH --dry-run
    sfd review apply --output-root OUTPUT_ROOT --patch PATCH_PATH

A patch must match the current digitization.json SHA256. A stale patch is rejected as PATCH_CONFLICT_STALE_BASE; never silently overwrite a changed base.

The reviewer can correct the technique and X/Y axis labels; these edits trigger deterministic chart-family reclassification from the reviewed fields and retained native text evidence. The reviewer may also explicitly choose a chart family (NON_MONOTONIC_CURVE, SPECTRUM, TIME_SERIES, or UNCLASSIFIED), but must provide a short evidence/rationale note. The previous classification and revision history are retained. Panel summaries, the SQLite query index, and canonical bundle hashes are updated with the accepted patch. A manual family selection records no numeric confidence score.

### 6. Rebuild the catalog

    sfd index rebuild --output-root OUTPUT_ROOT

The SQLite catalog can be rebuilt from canonical per-paper artifacts; do not treat a bundle snapshot as the only source of truth.

## PDF and extraction limits

The native PDF object inventory is evidence, not a universal vector digitizer. Select and validate vector/raster extraction behavior on representative PDFs before production use. Keep CV/EIS path order, preserve source coordinates and segment boundaries, and do not infer a scientific trace from an arbitrary vector path.

For Task Profiles enabling `marker_line` or `scatter`, the standalone marker extractor may return source-pixel centroid candidates. `DIRECT_MARKER_CENTROID` is explicit provenance; dense/multiple peaks or mixed-color overlaps are retained as `DENSE_OVERLAP_UNCERTAIN`. Never split an ambiguous component merely to increase point count. The extractor must not generate, interpolate, smooth, or move source pixels.

Continuous-curve candidates, marker points, and their uncertainty/status remain separate evidence. Unsupported vector paths, non-monotonic traces without a validated ordered extractor, uncertain axes, dense crossings, and ambiguous sample identities remain `NEEDS_REVIEW`. A direct pixel extraction does not imply calibrated numeric axes or scientific acceptance.

## External Task Profiles

### V5.3.4 T25 release-candidate safeguards

The pre-T25 L13 acceptance on PR #66 demonstrated 427/427 reported conditions with units and 21 contrast variables, but also exposed one false READY panel whose condition slots were all NOT_REPORTED, and target precision fell from 23 to 33 matched figures. T25 adds a generic zero-reported-condition readiness guard, an opt-in caption-only admission gate, and a narrower external CE profile. These changes do not alter the kernel's domain neutrality. The five-paper run must be repeated on the candidate; prior L13 counts are historical evidence, not validation of the T25 candidate.


The kernel is domain-neutral. Do not hardcode battery, catalysis, PFAS, or any one paper's terminology as production selection logic. Put the relevant vocabulary in external YAML/JSON Task Profiles validated by `schemas/task_profile.schema.json`.

Cross-domain examples:

- `configs/profiles/example_azib_ce.yaml`
- `configs/profiles/example_catalysis_kinetics.yaml`

Profile authors must define the required identity/version, deterministic target-selection regexes, four chart-morphology booleans, and typed condition slots. Slot scopes are `paper`, `figure`, `panel`, `series`, or `none`. An explicit-absence regex must match actual absence language; never interpret an empty search result as explicit absence. Invalid profiles or regexes fail closed.

## Execution tracking and governance

- The frozen user-owned requirements baseline is TASK_PLAN_v1.4.1.md. Do not edit it.
- Record implementation and acceptance evidence in STATUS.md.
- Do not claim completion of a criterion based only on a synthetic test. Real-paper acceptance requires user-approved PDFs and human-annotated reference points/anchors.
- Do not publish a release without explicit user approval.

## Extraction acceptance boundary

The V5.3.4 RC includes profile-driven target selection, deterministic four-level condition binding, causal-ready panel export, and marker extraction. These are implemented capabilities, not blanket scientific acceptance. Keep `PROVISIONAL_UNCALIBRATED`, `NEEDS_REVIEW`, source provenance, unresolved variables, and compatibility warnings intact until real-paper annotations support a stronger status.

The five-paper AZIB CE pilot, target-Windows validation, source-integrity evidence, licensing/SBOM checks, and manual scientific review remain release gates. Synthetic tests and Windows CI do not prove point-level accuracy. Do not publish a release or claim production readiness until the user-owned acceptance gates are explicitly passed.



P0 code paths are implemented conservatively, but their scientific accuracy is not yet validated against annotated real papers. Treat automatic results as `PROVISIONAL_UNCALIBRATED`; unsupported or ambiguous traces must remain `NEEDS_REVIEW`. Synthetic CI verifies software behavior, not point-level scientific accuracy.

P1 planned scope: tables, bar/scatter plots, error bars, marker classification and more difficult curve separation. P2 experimental/deferred scope: heatmaps, advanced LC-MS/MS and specialized image reconstruction. Do not describe P1/P2 as supported production features or claim production readiness until the frozen Task Plan's real-paper, target-Windows, licensing, integrity and manual-review gates are accepted.
