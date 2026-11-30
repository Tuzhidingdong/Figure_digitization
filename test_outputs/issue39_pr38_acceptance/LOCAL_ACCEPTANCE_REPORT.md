# Issue #39 — independent Windows acceptance of PR #38 fail-closed status hardening

Test-only validation. No implementation source, test, doc, workflow, config, threshold or
algorithm was edited, formatted, patched, tuned, regenerated, cherry-picked, rebased or
committed locally. Failures would be preserved verbatim; none of the required checks failed.

## 0. Verdict matrix

| Check | Verdict |
|---|---|
| Exact SHA / stacked base ancestry / isolation / imports | PASS |
| Original workspace and stash unchanged | PASS |
| 8 required commands + 1 targeted regression command | PASS (all exit 0) |
| A. exact fail-closed probe (`_track_status_counts`, `_track_status_summary`) | PASS |
| A. supplemental missing / non-string status | PASS (both rejected) |
| A. valid three-status input unchanged | PASS |
| A. checked-in `-k undeclared_top_level_status` test | PASS (1/1) |
| B. status partition and artifact consistency (fixture + real F04) | PASS |
| C. PR #35 behavior preserved | PASS |
| F04-P01 exact original-image regression | PASS |

## 1. Locked code, ancestry and isolation

- Repo/PR: `Tuzhidingdong/Figure_digitization`, PR #38 (hardening), parent PR #35.
- Pinned HEAD: `3f0951715fe7fd792817b1020c3dc69032148f18`.
  `refs/pull/38/head` and `refs/heads/fix/v5-status-fail-closed-20261130` both matched before testing.
- Stacked base: `d4bb910b2956dabc5a206ead89c9cc225a5ff0f9`.
  `git merge-base --is-ancestor <base> <head>` exit code **0**; merge-base equals the base.
  Stack contains four commits: `e4897df`, `0d350a0`, `9cb144f`, `3f09517`.
  PR diff vs base touches `.github/workflows/windows-ci.yml`, `src/.../trajectory.py`,
  `tests/test_trajectory_reconstruction.py` (34 insertions, 4 deletions).
- Detached worktree: `E:\Zinc_batters_datas\_worktrees\pr38_local_acceptance_20261130`,
  HEAD at pinned SHA, tracked modifications 0 before and after.
- Imports (with `PYTHONPATH` set to this worktree's `src` for every command):
  `...\pr38_local_acceptance_20261130\src\scientific_figure_data\__init__.py`,
  `...\src\scientific_figure_data\trajectory.py`,
  `...\src\scientific_figure_data\trajectory_association.py`.
- Original workspace before/after: branch `feature/task-plan-v2.1`, HEAD
  `7e8f98928461d27d6db681ff98acbfea8a395f51`, tracked modifications 0, six untracked entries
  unchanged, `stash@{0}: On main: pre-PR22 local STATUS.md update 2026-11-23` intact.
  No checkout/reset/clean/stash/cherry-pick/rebase or test command in the original tree.
- Fresh output directory `test_outputs/issue39_pr38_acceptance/f04_real_image`; no prior
  Issue #33/#36 or F04 output overwritten.

Environment: Python 3.13.9 (Anaconda), `Windows-11-10.0.26200-SP0`, Ruff 0.12.0 via
`python -m ruff` (standalone `ruff` not on PATH — substitution recorded), pytest 8.4.2.

## 2. Commands (complete stdout/stderr in `logs/`, UTC start/end, exit code, duration)

| # | Command | Exit | Duration | Result |
|---|---|---:|---:|---|
| 1 | `python -c "import sys, platform; print(sys.version); print(platform.platform())"` | 0 | 0.327 s | PASS |
| 2 | `python -m compileall -q src tests` | 0 | 0.870 s | PASS |
| 3 | `python -m pytest -q tests/test_trajectory_reconstruction.py` | 0 | 8.619 s | PASS — 15 dots, 0 failures |
| 4 | `python -m pytest -q tests/test_trajectory_association.py` | 0 | 2.587 s | PASS — 11 dots |
| 5 | `python -m pytest -q` | 0 | 196.235 s | PASS — 232 passed, 1 skipped, 233 total |
| 6 | `python -m ruff check src/scientific_figure_data/trajectory.py tests/test_trajectory_reconstruction.py` | 0 | 0.111 s | `All checks passed!` |
| 7 | `python -m ruff check src/scientific_figure_data/trajectory_association.py tests/test_trajectory_association.py` | 0 | 0.103 s | `All checks passed!` |
| 8 | `python scripts/validate_v5_f04_real_image.py --out <...>/f04_real_image` | 0 | 2.425 s | PASS |
| 9 | `python -m pytest -q tests/test_trajectory_reconstruction.py -k undeclared_top_level_status` | 0 | 3.052 s | PASS — 1 dot |

Exact argv/cwd/timestamps/log paths: `commands_meta.json`. Summary lines are suppressed by
`addopts=-q` + CLI `-q` (`-qq`); counts were derived from complete progress lines.

## 3. A. Fail-closed regression — PASS

Exact sequence from Issue #36, using this pinned source (`targeted_checks_results.json`):

```python
tracks = [
    {"track_id": "TR01", "status": "CANDIDATE_REVIEW"},
    {"track_id": "TR99", "status": "UNDECLARED_TEST_STATUS"},
]
```

| Probe | Result |
|---|---|
| `_track_status_counts(tracks)` | **ValueError**: `Undeclared track status 'UNDECLARED_TEST_STATUS' for track 'TR99'; expected one of: CANDIDATE_REVIEW, REJECTED_WEAK_PATH, UNRESOLVED_FRAGMENT_PATH` — mentions both status and track |
| `_track_status_summary(tracks)` | same **ValueError**, no partial summary returned |
| dynamic count bucket | none created — fail closed |
| supplemental: missing `status` | rejected (`KeyError: 'status'`) |
| supplemental: non-string `status=123` | rejected (`ValueError` naming value and track) |
| valid three-status input | exactly three declared buckets `{CANDIDATE_REVIEW:1, UNRESOLVED_FRAGMENT_PATH:1, REJECTED_WEAK_PATH:1}` with unchanged ID lists |
| checked-in regression test `-k undeclared_top_level_status` | PASS (1/1, exit 0) |

## 4. B. Status partition and artifact consistency — PASS

On the real F04 current output: all statuses are among the three declared values; candidate /
unresolved / rejected ID lists pairwise disjoint and their union equals all 12 track IDs;
non-review IDs equal unresolved ∪ rejected (10 tracks); unresolved tracks never appear in
rejected; counts `{CANDIDATE_REVIEW:2, UNRESOLVED_FRAGMENT_PATH:7, REJECTED_WEAK_PATH:3}` sum to
12 and agree with `track_status_counts`, `artifact_summary.track_status_counts`, inventory CSV
and all 996 point-CSV rows; fragment-association detail remains nested metadata with no fourth
top-level status. The synthetic valid-three-status summary in Section 3 independently confirms
the same partition rule.

## 5. C. PR #35 algorithm behavior preserved — PASS

| Check | Actual |
|---|---|
| four-path fixture review candidates | **4** — 2 SOLID_CANDIDATE + 2 DASHED_CANDIDATE |
| confirmed continuations | **1**, `continuation_gaps_columns=[23]` |
| false gap-22 pair | refused with `INCOMPLETE_BOUNDARY_DASH_RUN`, geometry error 0.11 px, slope delta 0.00102 |
| boundary evidence | 8 px vs 18 px interior, ratio **0.44444 < 0.65** |
| incomplete path | `UNRESOLVED_FRAGMENT_PATH`, not review-eligible |
| nearby distinct dashed fixture | 2 confirmed independent tracks, both gap 23, 546/546 unique coordinates |
| ambiguous fixture | 4 fragments `AMBIGUOUS`, 0 merges, 0 continuation breaks |
| helper internal-gap input | `ValueError` containing "contiguous source stroke" |
| helper ↔ detector | helper not in `sys.modules` after importing trajectory; no source reference in `trajectory.py` or `cli.py` |

## 6. F04-P01 exact original-image regression — PASS

The checked-in script downloaded the original image and baseline CSV/JSON from
`report/v5-local-acceptance-20261130` (Issue #33 evidence), not a screenshot/overlay/recompressed
copy. SHA256 `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`, 460 × 365,
plot box `(85, 51, 457, 327)`, detector defaults, no tuning.

- TR01–TR12 IDs identical to frozen baseline; all **996** point coordinates identical;
- flow `selected_node_count=996`, `transition_edges=25804`, `objective=1125.92466` — identical;
- `source_pixel_integrity` PASS, `node_disjoint=true`, 0 generated, 0 interpolated;
- independent audit (`independent_f04_audit.json`): 996 unique coordinates / 0 duplicates, 0 points
  outside recomputed original mask, 0 RGB mismatches, 996/996 verified, HTML offline (4,578 B,
  0 external URLs, 0 scripts, 16 local images), overlays 460 × 365, combined == all-series;
- status distribution 2 review / 7 unresolved / 3 rejected, fully reconciled across JSON,
  inventory CSV and point CSV;
- all source, mask, combined/per-track overlays, CSV, JSON and HTML present under `f04_real_image/`.

Review candidates are hypotheses only — not accepted scientific measurements. Four accepted
curves are neither expected nor claimed.

## 7. Evidence integrity

`EVIDENCE_SHA256.txt` contains SHA256 for every published evidence file. After publishing, the
evidence branch will contain **only** `test_outputs/issue39_pr38_acceptance/`; staged paths
exclude `src/`, `tests/`, `docs/`, `.github/workflows/`, and all configuration.

## 8. Scope statement

Software/test execution evidence only. All required checks PASS; no local source edit, PR
retarget, merge, ready-state change or Issue close. Nothing was tuned to force a result.
