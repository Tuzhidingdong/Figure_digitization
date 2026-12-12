# Scientific Figure Data

An independent downstream tool for turning existing chem-literature outputs into traceable, queryable scientific figure data.

## Current implementation boundary — V5.3.4 RC

The V5.3.4 candidate is based on PR #66 at `97cbe9a4a09f0f21dfb3e2db6958a71db12825e4`, with T25 follow-up work isolated on `release/v5.3.4-main-candidate-20261209`. It includes the generic Task Profile funnel, deterministic four-level condition binding, marker extraction, unit-preserving named captures, series identity contrasts, and L6 plot-region performance work. This is a Draft candidate, not a production-readiness or release claim.

The extraction kernel is **domain-independent**. Domain/task-specific figure selection, chart morphology, and condition vocabulary are supplied by an external Task Profile. The default route is deterministic and uses **zero LLM/VLM calls**. The downstream handoff is a structured causal-ready bundle containing original curve points, their data-object identity, four-level experimental-condition bindings, and within-panel contrast groups.

The pre-T25 L13 acceptance on PR #66 was a conditional pass: 427/427 reported condition values retained units and 21 contrast variables were activated, but one calibrated panel with zero reported conditions was incorrectly marked READY, and the profile matched 33 rather than 23 figures because non-target plots entered the CE workflow. T25 adds the zero-reported-condition readiness guard and an opt-in caption-only admission gate. The five-paper acceptance must be rerun on the T25 candidate; the historical L13 results do not validate this candidate. The earlier V2.1 corpus, indexing, review, and export capabilities remain part of the wider pipeline rather than a separate competing runtime.

## Install

Python 3.11 or newer is required.

    python -m pip install -e .
    # PDF rendering and native text/vector evidence:
    python -m pip install -e ".[pdf]"
    # PDF + raster figure extraction:
    python -m pip install -e ".[pdf,images]"
    # Optional PDF backend comparison spike:
    python -m pip install -e ".[pdf-spike]"
    # Development:
    python -m pip install -e ".[dev]"

No GPU or LLM is required. OCR is optional and is not installed by the default package. To enable local single-thread CPU OCR, install `.[ocr]` and pass `--ocr`.

## Quick start

    sfd scan --corpus-csv PATH_TO_CHEM_LITERATURE_OUTPUTS/research_corpus_paired.csv --corpus-root PATH_TO_CHEM_LITERATURE_OUTPUTS --input-root PATH_TO_CHEM_LITERATURE_OUTPUTS/runs/preprocessed --output-root PATH_TO_SFD_DATA
    sfd run --all --corpus-csv PATH_TO_CHEM_LITERATURE_OUTPUTS/research_corpus_paired.csv --corpus-root PATH_TO_CHEM_LITERATURE_OUTPUTS --input-root PATH_TO_CHEM_LITERATURE_OUTPUTS/runs/preprocessed --output-root PATH_TO_SFD_DATA --workers 1 --temp-disk-limit 2048 --min-free-disk-mb 256 --min-free-memory-mb 512
    sfd status --output-root PATH_TO_SFD_DATA
    sfd query --output-root PATH_TO_SFD_DATA --technique CV
    sfd export --output-root PATH_TO_SFD_DATA --format csv --out ml-export

For the current Chem-Literature output layout, the authoritative handoff is research_corpus_paired.csv. Pass --corpus-root as the working directory used by upstream run_workflow.py; preprocessing_path and MAIN PDF paths are resolved against that root, while package directories must remain under --input-root. The adapter uses evidence_index.json.paper_id as the canonical identity, accepts only the audited package version 1.1.0, and verifies package media and MAIN PDF SHA256 values. The same CSV/root arguments are accepted by `sfd run`. The older directory-only scan mode remains available for non-CSV fixtures. See docs/UPSTREAM_CONTRACT.md and docs/RUNTIME_CONTRACT.md. Use --dry-run before a first corpus run. Existing upstream files are read-only. Input and output roots must be disjoint: neither directory may contain the other. The CLI and direct scheduler API reject same-root, nested-output, and ancestor-output layouts before writing.

## V5.3.4 Task Profiles and causal-ready handoff

### Standard profile-driven run

```bash
sfd run --input-root INPUT_ROOT --output-root OUTPUT_ROOT --all --ocr --profile PATH_OR_NAME
```

`--profile` accepts an external YAML/JSON file path or a file name resolved under `configs/profiles/`. For example:

- `configs/profiles/example_azib_ce.yaml` — cycle-resolved coulombic-efficiency plots.
- `configs/profiles/example_catalysis_kinetics.yaml` — normalized concentration versus reaction time.

Omit `--ocr` when local OCR is not required. OCR is an optional local text-recognition stage; it is not an LLM/VLM service. The standard profile-driven path does not call remote models and does not infer discipline-specific rules from the core implementation.

### External Task Profile contract

Every profile must validate against [`schemas/task_profile.schema.json`](schemas/task_profile.schema.json) (JSON Schema 2020-12). The schema is the source of truth; do not add undocumented fields. A profile defines:

- `profile_id`, `version`, and optional `description`.
- `target_selection`: regular-expression arrays for caption include/exclude, X/Y-axis hints, and expected units, plus optional boolean `require_caption_match` (default `false`). When enabled, at least one caption include pattern must match the caption body; axis hints and expected units alone cannot admit a Figure/Panel.
- `chart_morphology`: the required booleans `continuous_line`, `marker_line`, `scatter`, and `dual_y_allowed`.
- `condition_slots`: unique `slot_name`, `value_type`, `unit_patterns`, `extraction_regexes`, `inheritance_scope` (`paper`, `figure`, `panel`, `series`, or `none`), `required`, and `explicit_absent_patterns`.

Patterns are executable regular expressions and are validated fail-closed. Numeric extraction patterns should use named `value` and `unit` capture groups; legacy positional captures remain supported. An explicit-absence pattern must match an actual statement of absence; a slot with no matching reported or explicit-absence evidence remains `NOT_REPORTED`. Keep sample-specific names, paper-specific values, and domain vocabulary in the external profile, not in the kernel.

### `causal_ready_bundle.json` contract

Each processed or profile-audited paper may contain `causal_ready_bundle.json`. Its top-level contract includes `schema_version`, `bundle_type=CAUSAL_READY_FIGURE_DATA`, `extraction_method=DETERMINISTIC_RULES_ONLY`, `llm_vlm_dependency=false`, `condition_binding_levels=[PAPER, FIGURE, PANEL, SERIES]`, `condition_status_contract`, run filters, panel/series/point counts, missing-curve count, and `panels`.

Each panel records `paper_id`, `figure_id`, `panel_id`, a stable `panel_contrast_group_id`, `shared_controls`, `contrast_variables`, `unresolved_variables`, `causal_readiness`, and its series. Each series carries:

- `data_object`: series/measurement identity, label, technique/domain, subject links, and measurement links.
- `conditions`: `rule_bound_conditions`, linked experiment conditions, unresolved paper conditions, and linked synthesis processes.
- `raw_curve`: original canonical X/Y values, raw labels/values, pixel coordinates, point order, path-segment and Y-axis mapping evidence, point count, and source CSV row/file references.
- `trace_provenance`: extraction method/status, QC and review states, metadata, Y-axis side, and source digitization path.

The deterministic condition statuses are `REPORTED`, `EXPLICIT_ABSENT`, `NOT_REPORTED`, and `CONFLICTING_EVIDENCE`. The latter three are not interchangeable: explicit absence requires matching source text; not reported means no supported statement was found; conflicting evidence means the same scope contains incompatible assertions. Lower-level Figure/Panel/Series evidence overrides inherited higher-level values according to the slot's declared inheritance scope. Same-Panel comparisons are split into shared controls, confirmed contrast variables, or unresolved variables; incomplete/conflicting evidence is never promoted to a confirmed contrast.

For marker-enabled profiles, direct point provenance is `DIRECT_MARKER_CENTROID`. Overlapping/ambiguous marker regions are retained as `DENSE_OVERLAP_UNCERTAIN`, not forced into a point or curve. Source marker coordinates remain auditable; the extractor reports zero generated and zero interpolated pixels. The causal bundle preserves original reconstructed curve values and does not add derived metrics, smoothing, interpolation, normalization, or automatic scientific harmonization.

The bundle is a structured handoff for downstream causal review, not a claim that every curve or condition is scientifically accepted.

A panel is `READY_FOR_CAUSAL_REVIEW` only when it has at least one valid numerically calibrated curve, at least one `REPORTED` condition slot, every `required: true` slot is resolved, and no condition has `CONFLICTING_EVIDENCE`. A panel with zero reported slots must be `NOT_READY_UNRESOLVED_CONDITIONS` with reason `NO_REPORTED_CONDITIONS`, even when it contains calibrated curves or object-identity contrasts. Keep QC, review, unresolved identity, and compatibility flags intact.

## Commands

- scan: discover papers and write immutable input snapshots.
- run: process eligible papers, with --resume, --failed-only, --paper-id, --dry-run and resource controls. Resume rechecks input, implementation, profile/QC and bundle fingerprints; intact unchanged papers are skipped before a worker starts.
- status/report: inspect job state and run metrics.
- query: filter indexed papers, entities, techniques, and domains.
- export: produce CSV/JSON plus an export manifest with compatibility warnings. Export schema 1.2 is one row per digitized point and carries paper/figure/panel/series IDs, point order, reconstructed axis values, explicit raw-value copies, units, pixel coordinates, error-bar fields, series-level sample/entity links, experimental conditions, evidence/QC/review provenance and comparability warnings. JSON retains numeric types; CSV follows text-cell semantics. Per-axis dimensional standardization is opt-in: standardized columns are populated only for explicitly requested conversions supported by the deterministic factor table; original values and units are preserved, unsupported requests remain unresolved, and reference-electrode conversions remain separate. Compatibility remains `NOT_HARMONIZED`—the exporter never silently merges units, reference scales, capacity bases, cell scopes, or PFAS metrics.
- review list: find review-required series.
- review apply --patch PATCH_PATH: apply a hash-matched review patch as a new version.
- index rebuild: recreate SQLite from canonical paper artifacts.
- validate: validate canonical artifacts and source immutability snapshots.
- benchmark: evaluate the frozen V2.1 Gold Benchmark manifest and blind-held-out metrics; returns NOT_EVALUATED if the coverage floor or held-out metrics are missing.

## Streaming and resource behavior

The default worker count is one. Within a worker, pages and figures are pulled lazily; no internal image queue is created. PDF pages are rendered on demand and released immediately. If multiple workers are explicitly enabled, the scheduler dispatch queue is bounded. Workers write paper-level artifacts and the parent process serializes SQLite writes.

A compact cross-page context index is built from existing main/SI text and extracted tables. Its cache is keyed by source content fingerprints: unchanged inputs reuse the prior JSON/SQLite index, while changed inputs invalidate and rebuild it. Visual resources remain page/figure scoped. If the text context exceeds the in-memory budget, a SQLite-backed lookup is used. The `--temp-disk-limit` (default 2048 MiB) is applied separately to each paper's evidence/native-evidence plus context-index footprint and to the run-scoped SFD scratch directory; these are separate limits, not an accumulated shared budget. The scheduler redirects spawned workers' `TEMP`, `TMP` and `TMPDIR` to a unique subdirectory under `OUTPUT_ROOT/.sfd-runtime-tmp`, samples its peak regular-file bytes, reports Worker isolation and cleanup status, and removes the run folder after workers stop. Series CSVs and version backups remain in the paper-output footprint and are protected by the free-disk guard. This is scoped SFD temporary-file accounting, not a scan of other applications' global Windows temp folders. Before each new paper is dispatched, the scheduler checks free space on the output filesystem. When free space falls below `--min-free-disk-mb` (default 256 MiB) or available system memory falls below `--min-free-memory-mb` (default 512 MiB), it stops dispatching, lets active work finish, and records the pause reason and observed resource values in `run_report.json`. Use `--resume` after freeing resources; set a threshold to `0` only to disable that guard.

## Important limitations

- The five-paper AZIB CE end-to-end pilot is the current V5.3.4 real-paper acceptance activity. The RC is not considered release-ready until that review and its evidence are complete.
- Marker-line and scatter extraction are available when enabled by an external Task Profile. Dense or ambiguous overlaps remain `DENSE_OVERLAP_UNCERTAIN`; they are not silently split, interpolated, or promoted to accepted scientific observations.
- The native PDF object inventory is evidence, not a universal vector digitizer. Unsupported vector/raster shapes, uncertain axes, ambiguous trace identity, and incomplete conditions must remain review-required.
- Automated QC remains provisional until calibrated against user-approved, human-annotated real figures. A green synthetic or Windows CI run proves software behavior and compatibility, not point-level scientific accuracy.
- Compatibility remains explicit and conservative. Do not automatically merge incompatible units, reference scales, capacity bases, cell scopes, analyte metrics, or experimental conditions.

The corpus report records parent/worker CPU time, mean core use, sampled parent-plus-worker peak RSS, free disk and available memory, per-paper evidence/context-index storage, algorithm/profile/QC fingerprints and zero default LLM tokens. Its disk footprint fields are scoped estimates, not full OS temporary-directory accounting or a substitute for target-PC profiling.

See docs/ for the input contract, storage model, backend spike protocol, and Windows usage. See STATUS.md for implementation and acceptance evidence.

## V5.3.4 acceptance and release boundary

The RC implements the generic profile-driven workflow, deterministic causal-ready export, marker extraction, and plot-region performance improvements. Implementation is distinct from scientific validation: automatic series remain review/QC-labeled, and unresolved axes, identities, marker overlaps, or conditions must not be guessed. The five-paper CE pilot and target-Windows evidence are release gates; no production accuracy claim is made from synthetic tests alone.

The profile-enabled marker extractor supports direct marker-centroid observations and explicit dense-overlap uncertainty. Other chart families or difficult cases without validated extractors remain review-required. Heatmaps and other specialized image-reconstruction paths remain outside this RC's accepted scope.

`run_report.json` publishes completed/review-required/failed/blocked/retried counts, discovered/eligible/skipped totals, failure reasons, throughput, resource observations, and algorithm/profile/QC fingerprints.



The repository implements the conservative P0 workflow and its evidence, persistence, review, query, and export paths. **Implementation is not the same as scientific validation:** automatic outputs remain `PROVISIONAL_UNCALIBRATED` until axis/point accuracy, QC thresholds, and domain semantics are benchmarked against user-approved real PDFs with human annotations. No real-paper accuracy claim is made by the current synthetic CI suite.

P0 automation is restricted to low-ambiguity one-dimensional traces with explicit figure/axis evidence. Non-monotonic CV/EIS raster traces, marker-dependent curve identity, ambiguous same-colour branches, overlapping curves, uncertain axes, and unresolved scientific identities must remain `NEEDS_REVIEW` unless a separately validated extractor is available.

P1 is planned expansion for tables, bar/scatter charts, error bars, marker classification, difficult curve separation, and schema-mapped scalar observations. P2 remains experimental/deferred for heatmaps, advanced LC-MS/MS, and specialized image reconstruction. Neither P1 nor P2 is claimed complete. Release/production readiness remains blocked on the frozen Task Plan's real-paper benchmark, target-Windows resource, licensing/SBOM, source-integrity, and manual review acceptance gates.


`run_report.json` publishes explicit counts for `completed_papers`, `review_required_papers`, `permanently_failed_papers`, `blocked_review_locked_papers` and `retried_papers` in addition to the underlying job-state counts. It also records discovered/eligible/skipped totals, failure-reason distribution, throughput, RSS, run-scoped SFD temporary disk peak, and algorithm/profile/QC fingerprints.
