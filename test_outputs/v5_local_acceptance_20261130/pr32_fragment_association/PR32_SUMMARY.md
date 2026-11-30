# PR32 Windows acceptance - executor summary

Worktree: `E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr32` (SHA `e8f284a391f858119cc4914fc525bd0bf3fe5a21`).

Evidence dir: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr32_fragment_association`.

| Step | Status | Key result |
|---|---|---|
| 0_environment_and_import | **PASS** | Python D:\Software\Anacoda\python.exe 3.13.9; PYTHONPATH=<pr32>/src; scientific_figure_data.__file__ and trajectory_association.__file__ both resolve inside pr32/src (see environment_and_import.txt). |
| 1_byte_identity_baseline_vs_pr32 | **PASS** | Both required files SHA256-identical across pr32 and baseline. |
| 2.1_compileall | **PASS** | Exit 0, no stdout/stderr (compileall -q). |
| 2.2_pytest_trajectory_association | **PASS** | 10 tests collected, 10 passed (progress '..........'); exit 0. No final summary line because pyproject addopts='-q' plus CLI '-q' = '-qq'. |
| 2.3_pytest_trajectory_reconstruction | **FAIL** | 11 tests collected, 1 failed, 10 passed (progress '..F........'). FAILED tests/test_trajectory_reconstruction.py::test_four_mixed_paths_are_independently_traced at line 77: assert len(candidates)==4 produced 5 eligible candidates. The test file and trajectory.py are byte-identical to baseline; all other source .py files are identical too (only new trajectory_association.py differs), so this is a pre-existing detector/environment failure, not introduced by the adapter. |
| 2.4_ruff_targeted | **FAIL** | 5 errors E731 (lambda assignment) in tests/test_trajectory_association.py lines 31, 54, 73, 74, 160. Zero findings in src/scientific_figure_data/trajectory_association.py. |
| 2.5_ruff_broad_select | **FAIL** | 6 errors: the same 5 E731 in tests/test_trajectory_association.py plus 1 E402 (module-level import not at top) at tests/test_trajectory_reconstruction.py:11. |
| 3_readonly_f04_fragment_adapter | **PASS** | 116 source fragments -> 80 submitted; 591 points mapped / 0 unmapped; 63 groups; 17 accepted; 1175 refused; all groups unresolved = True; four curves forced = False |
| 4_deliverables_written | **PASS** | logs/, environment_and_import.txt, byte_identity.json, commands_meta.json, f04_fragments/ (JSON+CSV+HTML), f04_association_results.json, PR32_F04_ADAPTER.md, pr32_results.json, PR32_SUMMARY.md. |

Statuses used: PASS / FAIL / BLOCKED / NOT_RUN. No step was BLOCKED or NOT_RUN.

## Command detail

| Command | Exit | Duration ms | Test summary |
|---|---:|---:|---|
| `python -m compileall -q src tests` | 0 | 113.662 | Exit 0, no stdout/stderr (compileall -q). |
| `python -m pytest -q tests/test_trajectory_association.py` | 0 | 2796.267 | 10 tests collected, 10 passed (progress '..........'); exit 0. No final summary line because pyproject addopts='-q' plus CLI '-q' = '-qq'. |
| `python -m pytest -q tests/test_trajectory_reconstruction.py` | 1 | 5575.92 | 11 tests collected, 1 failed, 10 passed (progress '..F........'). FAILED tests/test_trajectory_reconstruction.py::test_four_mixed_paths_are_independently_traced at line 77: assert len(candidates)==4 produced 5 eligible candidates. The test file and trajectory.py are byte-identical to baseline; all other source .py files are identical too (only new trajectory_association.py differs), so this is a pre-existing detector/environment failure, not introduced by the adapter. |
| `python -m ruff check src/scientific_figure_data/trajectory_association.py tests/test_trajectory_association.py` | 1 | 128.25 | 5 errors E731 (lambda assignment) in tests/test_trajectory_association.py lines 31, 54, 73, 74, 160. Zero findings in src/scientific_figure_data/trajectory_association.py. |
| `python -m ruff check --select E4,E7,E9,F821 src tests` | 1 | 123.176 | 6 errors: the same 5 E731 in tests/test_trajectory_association.py plus 1 E402 (module-level import not at top) at tests/test_trajectory_reconstruction.py:11. |

Note: `pyproject.toml` sets `addopts = "-q"`; combining with CLI `-q` yields pytest `-qq`, which suppresses the trailing `N passed` line. Counts above are derived from the progress lines and FAILED entries; full stdout/stderr is in `logs/`.

## Key findings

- Import isolation verified: the helper loaded from pr32/src for every Python command.
- Both required files are SHA256-identical between pr32 and baseline.
- F04 adapter completed with the default conservative config: 591 points mapped 1:1, 0 unmapped, 0 node overlaps, 555 submitted points preserved with provenance.
- 17 accepted associations and 1175 refused pairs; all 63 groups remain `UNRESOLVED_FRAGMENT_PATH` / `DISCONTINUOUS_UNRESOLVED`. No four-curve grouping was forced.
- 36 single-point source segments were retained as fragments but not submitted (helper requires >= 2 points per fragment).
- The reconstruction test failure and ruff violations are pre-existing issues in files identical to baseline (or test-only lint issues), not defects introduced by the new helper module.
- No source, test, config, Skill, doc or parameter was edited; no commit/push/merge; no other worktree touched. The only untracked byproducts are `__pycache__` directories created by the required compileall/pytest commands.

Full machine-readable results: `pr32_results.json`. Full F04 report: `PR32_F04_ADAPTER.md`.
