# Original workspace check (Section A.1)

Recorded from `E:\Zinc_batters_datas\Figure_digitization` before and after all acceptance work.

| Item | Before | After |
|---|---|---|
| `git rev-parse --show-toplevel` | `E:/Zinc_batters_datas/Figure_digitization` | to be filled in final report |
| Branch | `feature/task-plan-v2.1` | to be filled in final report |
| HEAD | `7e8f98928461d27d6db681ff98acbfea8a395f51` | to be filled in final report |
| `git status --short` | 6 untracked entries (`.agents/`, two `review/` paths, `src/.../__pycache__/`, `test_outputs/`, `tests/__pycache__/`) | to be filled in final report |
| Tracked modifications | 0 | to be filled in final report |
| `stash@{0}` | `On main: pre-PR22 local STATUS.md update 2026-11-23` | to be filled in final report |

Actions taken in the original workspace: `git fetch origin --prune` only, plus creation of new
evidence files under the already-untracked `test_outputs/`. No `reset`, `checkout`, `stash`,
`clean`, `pull`, branch switch, or edit of tracked files was performed.

Four detached worktrees were created under
`E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\` (`baseline`, `pr30`, `pr31`, `pr32`),
one SHA each; no branch switching occurred inside them. The PR #30/#31 source trees were never
mixed or cherry-picked. The only patch applied to the baseline worktree was the test-only patch
from commit `87f5171d9fbf2e6bc16056e0f5442a526ac873a8`, applied with `git apply` for the C2
reproduction and immediately reversed with `git apply -R`; it was never committed or pushed.
