# Windows acceptance — V5 repairs #27/#28/#29 (Issue #33)

Test-only validation. No algorithm/source/test/Skill/config/Task Plan/STATUS modification, no
parameter tuning, no PR merge or close, no push to any development branch. Only test reports,
logs, diagnostics, CSV, overlays and HTML are published, on an independent evidence branch.

## 0. Verdict summary

| Area | Verdict |
|---|---|
| Locked SHAs and isolation | **PASS** |
| Original workspace untouched | **PASS** |
| F04-P01 input provenance | **PASS** (SHA of original not previously recorded — documented) |
| Baseline C1 original test | **FAIL** (10 passed / 1 failed: 5 review candidates vs 4) |
| Baseline C2 test-patch reproduction | **FAIL** as expected, but **6 vs 4**, not the issue's predicted 5 vs 4 |
| Historical fixture reproduction | **PASS** (5 review candidates, original fixture) |
| PR #30 status semantics / reconciliation | **PASS** (7/7) |
| PR #30 lint + tests | **FAIL** (E402; 11 passed/1 failed targeted; 217 passed/1 skipped/1 failed full) |
| PR #30 vs baseline diagnostics-only | **PASS** (12/12 status labels, 996 coordinates, IDs and flow unchanged) |
| PR #31 dash-gap repair | **MIXED / FAIL overall** (4 candidates PASS, gap-23 association PASS, but a second gap-22 confirmation breaks `len(joined)==1`; lint/tests fail) |
| PR #31 real-image rerun | **PASS** (2 review candidates, no confirmed associations, coordinates unchanged) |
| PR #32 helper tests | **MIXED** (association 10/10 PASS; reconstruction 10 passed/1 failed; lint FAIL) |
| PR #32 real-fragment read-only adapter | **PASS** (116 fragments, 591 points, 17 accepted / 1175 refused, all unresolved) |
| Cross-PR status contract | **BLOCKED** (integration blocker) |
| Cross-PR same-file hunks | **BLOCKED** (manual integration required) |

Nothing is reported as PASS when it failed or was not run.

## 1. Locked code versions and isolation

| Role | SHA | Verified against |
|---|---|---|
| V5 baseline | `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7` | `refs/pull/26/head`, `refs/heads/feat/trajectory-reconstruction-v5-20261127` |
| PR #30 / repair 3 (`#29`) | `cb6dfcce8a578f134c576156fe5083890a220ec9` | `refs/pull/30/head`, `refs/heads/fix/v5-track-status-semantics` |
| PR #31 / repair 1 (`#27`) | `c20dbf37a4249067b3f2b3313546507494f1bcb7` | `refs/pull/31/head`, `refs/heads/fix/v5-dash-gap-split-duplicate` |
| PR #32 / repair 2 (`#28`) | `e8f284a391f858119cc4914fc525bd0bf3fe5a21` | `refs/pull/32/head`, `refs/heads/feat/v5-conservative-fragment-association` |
| Test-only patch | `87f5171d9fbf2e6bc16056e0f5442a526ac873a8` | commit object; applies only to `tests/test_trajectory_reconstruction.py` |

All four SHAs matched exactly before any test. Four separate detached worktrees were created
under `E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\` (`baseline`, `pr30`, `pr31`,
`pr32`), one SHA each; no branch switching or cherry-picking between them.

Original workspace before and after: branch `feature/task-plan-v2.1`, HEAD
`7e8f98928461d27d6db681ff98acbfea8a395f51`, tracked modifications **0**, identical six
untracked entries, `stash@{0}` intact. Only `git fetch origin --prune` was run there, plus new
files under the already-untracked `test_outputs/`.

Python: `D:\Software\Anacoda\python.exe`, 3.13.9; Ruff 0.12.0; pytest 8.4.2. For every command
`PYTHONPATH` was set to the current worktree's `src`; each workstream recorded the absolute
module path proving `scientific_figure_data` (and `trajectory_association` for PR #32) loaded
from its own worktree, never the old editable install. `sfd` is not on PATH, so the real runs
used `scientific_figure_data.cli:main` via a runner; this is recorded in each run meta log.
See `env/environment.json` and each workstream's `environment_and_import.txt`.

## 2. F04-P01 input (Section E)

- Path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- 460 × 365, 55,016 bytes, SHA256 `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`
- Path matches the historical `trace_run_meta.json` exactly; the historical output copy
  `01_original.png` is byte-identical. The historical report did **not** record an input SHA,
  so no direct historical hash-to-hash comparison is possible — documented, not guessed.
- `--plot-box 85 51 457 327`, default parameters throughout (including `max_gap_columns=12`),
  no overrides, one fresh output directory per run.
- See `env/INPUT_PROVENANCE.md`. No `BLOCKED_NO_VERIFIABLE_F04_P01_SOURCE`.

## 3. Baseline (Sections C1/C2)

| Item | Result |
|---|---|
| `pytest -q tests/test_trajectory_reconstruction.py` (unpatched baseline) | exit 1, 10 passed / 1 failed (`..F........`); `test_four_mixed_paths_are_independently_traced`: 5 review candidates vs expected 4 |
| Baseline F04 run | exit 0, 1.244 s, 12 tracks, 2 review candidates (TR01, TR10), 996 points |
| Historical report/script availability | report + `repro_failure.txt` + `trace_run_meta.json` found locally in the PR #25 publication worktree; original `repro_failure.py` still available in temp logs |
| Historical fixture reproduction | exit 0, **5** review candidates (TR01–TR05) — see `c2_historical_fixture.log` |
| Test-only patch `87f5171…` applied to baseline | `git apply` exit 0, no algorithm source applied |
| Patched single test | exit 1, **`assert 6 == 4`** — the issue predicted 5 vs 4; actual is **6 vs 4**, reported verbatim |
| Patch reversed | `git apply -R` exit 0; worktree restored (only `__pycache__` left) |

The patched fixture differs from the historical fixture: it uses
`_dash_with_one_extended_gap`, producing 6 review candidates rather than 5. These two results
are kept strictly separate.

## 4. PR #30 — status semantics (Section D)

Commands and results (full logs in `pr30_status_reconciliation/`):

| Command | Exit | Result |
|---|---:|---|
| `python -m compileall -q src tests` | 0 | PASS |
| `python -m ruff check src/scientific_figure_data/trajectory.py tests/test_trajectory_reconstruction.py` | 1 | FAIL — `tests/test_trajectory_reconstruction.py:14:1: E402` |
| `python -m ruff check --select E4,E7,E9,F821 src tests` | 1 | FAIL — same E402 |
| `python -m pytest -q tests/test_trajectory_reconstruction.py` | 1 | FAIL — 11 passed / 1 failed (`test_four_mixed_paths_are_independently_traced`: 5 vs 4) |
| `python -m pytest -q` | 1 | FAIL — 219 collected: 217 passed, 1 skipped, 1 failed (same test) |
| F04 run | 0 | PASS — 20 artifacts, 2.006 s |

Status reconciliation **PASS (7/7)** — see `STATUS_MATRIX.md`, `status_reconciliation.json`:
- per-track counts `CANDIDATE_REVIEW=2`, `UNRESOLVED_FRAGMENT_PATH=7`, `REJECTED_WEAK_PATH=3` (sum 12);
- `candidate_review_track_ids=[TR01,TR10]`;
- `unresolved_fragment_track_ids=[TR02,TR03,TR04,TR05,TR06,TR07,TR09]`;
- `rejected_candidate_track_ids=[TR08,TR11,TR12]`;
- `non_review_candidate_track_ids` = all 10 non-review tracks;
- all four lists derived strictly from `tracks[].status`; no unresolved track in rejected list;
  counts agree in JSON `track_status_counts`, `artifact_summary.track_status_counts`, inventory
  CSV and the per-point `status` column of `all_series_digitized.csv` (996 rows).

Baseline comparison **PASS** (`PR30_VS_BASELINE.md`, `pr30_vs_baseline.json`): all 12 track IDs,
status labels, review status, 996 point coordinates (byte-identical CSV), flow
(`selected_node_count=996`, `transition_edges=25804`, `objective=1125.92466`) and geometry
unchanged. Only status indexing/serialization changed: baseline's `rejected_candidate_track_ids`
incorrectly contained all 10 non-review tracks; PR #30 narrows it to 3 and adds the four status
lists, counts, semantics and per-point status column. **Diagnostics-only repair confirmed.**

PR #30 overall: **MIXED** — deliverables pass, but lint and both pytest runs fail.

## 5. PR #31 — long-gap dashed repair (Section C/E)

| Command | Exit | Result |
|---|---:|---|
| `python -m compileall -q src tests` | 0 | PASS |
| targeted Ruff | 1 | FAIL — E402 in frozen test file |
| broad Ruff | 1 | FAIL — same E402; no errors in `src` |
| `pytest -q tests/test_trajectory_reconstruction.py` | 1 | FAIL — 12 passed / 1 failed: `assert len(joined) == 1` got 2 |
| `pytest -q` (full) | 1 | FAIL — 218 passed, 1 skipped, 1 failed (220 total), same test |

Specific checks (`pr31_results.json`, `specific_checks_report.json`):

| Check | Verdict | Evidence |
|---|---|---|
| Four-path fixture → 4 review candidates | PASS | TR01/TR02 solid, TR03/TR04 dashed, all points mask members |
| Exactly one 23-column gap association exists | PASS | fragment 6 → fragment 3, final TR03, gap 23, geometry error 0.0717 px, slope delta 0.00235 |
| `len(joined)==1` (only one confirmed association in total) | **FAIL** | a second confirmation exists: fragment 4 → fragment 5, final TR04, gap 22, geometry error 0.11 px, slope delta 0.00102 |
| Adjacent distinct dashed paths not merged | PASS | 2 independent confirmed tracks, each gap 23; 546/546 unique coordinates |
| Ambiguous associations stay unresolved | PASS | 4 fragments all `AMBIGUOUS`, ids `[1,3,4] [2,3,4] [3,1,2] [4,1,2]`; 0 merges, 0 breaks |
| `flow_diagnostics.node_disjoint` | PASS | true |
| `source_nodes_node_disjoint` | PASS | true |
| CSV coordinate disjointness | PASS | 996 points, 0 duplicate `(x,y)` |
| `source_pixel_integrity` | PASS | PASS / 0 generated / 0 interpolated |
| Independent source audit | PASS | 996/996 inside recomputed mask, RGB match, 0 on excluded frame band (`source_audit.json`) |

Real F04 run (`f04_run/`, 20 artifacts, exit 0, 1.904 s): old vs new — review candidates
**unchanged at 2 (TR01 solid, TR10 dashed)** in baseline and PR #31; same 10 unresolved/rejected
paths with identical reasons (8× `GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR`, 2×
`INSUFFICIENT_COVERAGE_OR_SUPPORT`). New diagnostics only add `fragment_association` and
`continuation_gaps_columns`; **no confirmed associations on the real image**
(`NO_ASSOCIATIONS_REQUIRED`). Point CSV, original/mask/overlays/index and all 12 track overlays
are byte-identical — selection and coordinates did not change. Full detail in `PR31_OLD_VS_NEW.md`.

PR #31 overall: **FAIL** (extra gap-22 confirmation plus E402 and both pytest exits 1); all
functional dash-gap, disjointness and pixel-integrity checks pass.

## 6. PR #32 — conservative fragment association (Section F)

| Check | Verdict | Evidence |
|---|---|---|
| Byte identity of `trajectory.py` and `test_trajectory_reconstruction.py` vs baseline | PASS | SHA256 `303D16D8…` and `567C3C7C…` identical; `byte_identity.json` |
| `compileall -q src tests` | PASS | exit 0 |
| `pytest -q tests/test_trajectory_association.py` | PASS | 10/10 |
| `pytest -q tests/test_trajectory_reconstruction.py` | FAIL | 10 passed / 1 failed (5 vs 4) — pre-existing, file byte-identical to baseline |
| targeted Ruff | FAIL | 5 × E731 in `tests/test_trajectory_association.py`; zero findings in `trajectory_association.py` |
| broad Ruff | FAIL | same 5 E731 + 1 E402 in reconstruction test |
| Read-only F04 adapter | PASS | see below |

Adapter (`f04_fragments/`, `f04_association_results.json`, `PR32_F04_ADAPTER.md`), using the
**baseline** `trajectory_diagnostics.json` read-only, never re-running the detector or editing
helper/detector code:
- 116 source segments from TR02–TR07 and TR09 → 116 fragments `<track>_s<index>` preserving
  source track ID + segment index;
- 80 fragments with ≥2 points submitted; 36 single-point fragments retained but not submitted
  per helper contract;
- 591/591 points mapped from `point_records` to `x/y/width/rgb`, 0 unmapped, 0 duplicates,
  0 node overlaps; helper `PASS`, `node_disjoint=true`, all 555 emitted points preserve provenance;
- **17 accepted associations, 1175 refused pairs, 63 groups**; 7 refused pairs had competing
  alternatives (ambiguous forks);
- **every group remains `UNRESOLVED_FRAGMENT_PATH` / `DISCONTINUOUS_UNRESOLVED`** — no
  four-curve outcome was forced; cross-track edges (e.g. `TR03_s01→TR06_s03`) reported as-is.

PR #32 overall: **MIXED**.

## 7. Cross-PR compatibility (Section G) — BLOCKED

`cross_pr_compatibility/CROSS_PR_COMPATIBILITY.md` plus `status_contract_probe.json`:

- PR #31 can emit `UNRESOLVED_FRAGMENT_ASSOCIATION` (`trajectory.py` lines 914–916), but PR #30's
  `_TRACK_STATUS_SEMANTICS` declares only three statuses and `unresolved_fragment_track_ids`
  matches only `UNRESOLVED_FRAGMENT_PATH`. Programmatic probe with PR #30's own
  `_track_status_summary()` shows such a track appears in `track_status_counts` (undeclared key)
  and in `non_review_candidate_track_ids`, but **not** in `unresolved_fragment_track_ids`,
  `rejected_candidate_track_ids`, or the semantics map. → **BLOCKED**, integration blocker.
- PR #30 and PR #31 both modify the same three files. Hunk-level analysis (in the report)
  identifies required integration in status assignment, status summary insertion,
  inventory/CSV field writers, the test file append at baseline line 192, and the docs insert
  at line 37. → **BLOCKED**, manual integration required.
- PR #32 touches only new files and is byte-identical for the two protected files → PASS (no overlap).
- No implementation change was made; no combined branch was tested or merged.

## 8. Deliverables index

```
test_outputs/v5_local_acceptance_20261130/
  LOCAL_ACCEPTANCE_REPORT.md          (this file)
  ACCEPTANCE_SUMMARY.json             (machine-readable)
  env/                                (workspace check, input provenance, environment.json)
  baseline_reproduction/              (C1/C2 logs, patch, f04_run/, records)
  pr30_status_reconciliation/         (commands, logs, STATUS_MATRIX, comparison, f04_run/)
  pr31_dash_gap_repair/               (commands, logs, specific checks, audit, f04_run/)
  pr32_fragment_association/          (commands, logs, adapter, f04_fragments/)
  cross_pr_compatibility/             (compatibility report + probe JSON)
```

All stdout/stderr are preserved in full logs with exit codes and durations; no result is
summarised only by its last line.

## 9. Scope statement

This is software/test execution evidence only. Review candidates are hypotheses, not accepted
scientific curves. No algorithm was developed or repaired locally; no parameter was changed to
force 2 solid + 2 dashed results; no PR was merged, closed, or pushed to; no Draft state changed.
