# PR #48 local acceptance (L4) - Windows headless

- **PR**: [#48](https://github.com/Tuzhidingdong/Figure_digitization/pull/48) `[V5] Add achromatic luminance layering and conservative fragment association`
- **Feature branch**: `feat/v5-gray-split-and-association-20261207`
- **Locked HEAD**: `3ab859fcece013ac3d5e51d396ea0daacb1e94db` (verified before running)
- **Base**: `feat/v5-inplot-legend-mask-20261207` @ `198d21f4b87da4286f4c306ee134dbf32a527475` (PR #45 HEAD)
- **Acceptance worktree**: `E:\Zinc_batters_datas\_worktrees\pr48_local_acceptance_20261207` (detached at the locked HEAD)
- **Import path**: `PYTHONPATH=<worktree>\src` plus the L3-verified OCR target `C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`
- **Run date**: 2026-12-07 (local, UTC+8), headless; no GUI was launched.

## Environment

Python 3.13.9 (Anaconda), pytest 8.4.2, ruff 0.12.0 (`python -m ruff`), numpy 2.2.6, scipy 1.16.3, matplotlib 3.10.6, Pillow 12.0.0, opencv 5.1.0. The optional OCR extra is not installed in the host Python; the L3 temporary `--target` directory (`rapidocr 3.10.0` + `onnxruntime 1.32.0`, outside the repository) was reused only via `PYTHONPATH`. No system package, source, test or configuration was modified.

## 1. Automated verification

| # | Check | Command (in the acceptance worktree) | Result |
|---|---|---|---|
| 1 | compileall | `python -m compileall -q src tests scripts` | **PASS** (exit 0) |
| 2 | Ruff, changed Python files | `python -m ruff check scripts/validate_v5_f04_real_image.py src/scientific_figure_data/trajectory.py tests/test_trajectory_reconstruction.py` | **PASS** - `All checks passed!` (exit 0) |
| 3 | Focused tests | `python -m pytest -q tests/test_legend_mask.py tests/test_trajectory_reconstruction.py tests/test_trajectory_association.py` | **PASS** - 46 passed (exit 0) |
| 4 | Full suite | `python -m pytest -q` | **PASS** - 252 passed, 1 skipped (253 total; exit 0) |
| 5 | F04 real image | `python scripts/validate_v5_f04_real_image.py --out test_outputs/l4_pr48_acceptance/f04_real_image` | **PASS_WITH_UNRESOLVED_PHYSICAL_CURVE** (exit 0) |

As in L3, `pyproject.toml` sets `addopts = "-q"`, so the literal `-q` runs as `-qq` and pytest omits its summary line; counts are from the progress output (46 dots; 252 dots + 1 `s`) and exit code 0.

## 2. F04-P01 acceptance and hard invariants

| Item | Result |
|---|---|
| Original SHA256 (`.../panels/F04-P01/01_original.png`, `01_original_source.png`, `current_v5_output/01_original.png`) | all `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` - **match** |
| Legend validation ROI `[216,218,455,310)` candidate points | **0** (baseline 578; independent recount from the current points CSV: **0**) |
| `source_pixel_integrity` | **PASS** |
| `node_disjoint` | **true** |
| `generated_pixels` | **0** |
| `interpolated_pixels` | **0** |
| Tracks / status counts | 4 / `3 CANDIDATE_REVIEW + 1 UNRESOLVED_FRAGMENT_PATH + 0 REJECTED_WEAK_PATH` (PR #45 baseline: `2/1/1`) |
| Points | 381 (PR #45: 418) |
| Validator verdict | `PASS_WITH_UNRESOLVED_PHYSICAL_CURVE` |
| Four physical identities mapped exactly once | true |
| All four curves reached candidate review | **false** |

Legend exclusion boxes are identical to L3: `[214,209,377,245]`, `[214,236,452,268]`, `[214,259,365,295]`, `[215,286,439,318]`; `pixels_removed_total=5353`.

**No physical curve pixels are hit by the exclusion boxes** (independent check with the four F04 physical masks): 0 mask pixels inside every box, nearest physical curve 60.73 px away, and all 4,236 changed pixels of `05_legend_exclusion_overlay.png` lie inside the boxes (0 outside). All track points are `ONE_REAL_SOURCE_PIXEL_PER_ACTIVE_COLUMN` mask members.

## 3. Four-curve delta audit: PR #45 (L3) vs PR #48 (L4)

Track IDs are reassigned between runs, so the comparison is by **physical identity**, independently established from the original image masks (not from tool colours).

| Physical curve | PR45 track / status / points / x range / coverage | PR48 track / status / points / x range / coverage | Delta |
|---|---|---|---|
| **Red solid** (Modified Cu) | TR01 / CANDIDATE_REVIEW / 297 / 134-433 / 100% | TR01 / CANDIDATE_REVIEW / 297 / 134-433 / 100% | unchanged |
| **Red dashed** (Modified Cu with Zn) | TR04 / CANDIDATE_REVIEW / 31 / 134-181 / 74.0% | TR02 / CANDIDATE_REVIEW / 39 / 134-198 / 87.0% | **improved**: +8 points, +13.0 pp coverage, x extended to 198 |
| **Dark gray solid** (Normal Cu) | TR02 / **REJECTED_WEAK_PATH** / 52 / 158-211 / 50.6% | TR04 / **UNRESOLVED_FRAGMENT_PATH** / 15 / 158-186 / **23.2%** | status less severe, but **-37 points and -27.4 pp coverage** (capture regressed) |
| **Light gray dashed** (Normal Cu with Zn) | TR03 / **UNRESOLVED_FRAGMENT_PATH** / 38 / 134-198 / 67.3% | TR03 / **CANDIDATE_REVIEW** / 30 / 134-183 / 67.3% | **review status improved**, coverage unchanged, -8 points / shorter x range |

All four tracks have median nearest-mask distance 0.00 px to their assigned identity, and each identity is the unique best match (next-best median distance 7.71-21.47 px).

### 3.1 The two gray curves

- **Separation** (median distance from a gray track to the other gray mask; 0 points within 2 px of the other gray curve in both PRs):
  - PR45: dark track -> light mask 15.15 px; light track -> dark mask 15.46 px.
  - PR48: dark track -> light mask 21.47 px; light track -> dark mask 17.68 px.
  - Separation improved modestly in both directions.
- **Dark gray solid (Normal Cu)**: in PR48 it is `IDENTIFIED_UNRESOLVED_FRAGMENT` (fragment association `ASSOCIATION_PARTIAL_UNRESOLVED`, engine `trajectory_association`, 1 accepted fragment group of 3 source fragments, 0 unmatched, 2 orphan singletons). Its status is no longer `REJECTED_WEAK_PATH`, but it covers only 23.2% of the dark-gray mask (73 of 314 px) versus 50.6% in PR45. **The status is more honest/less severe, but the coverage is clearly worse.**
- **Light gray dashed (Normal Cu with Zn)**: in PR48 it is `CANDIDATE_REVIEW` (`DASHED_CANDIDATE`, dash periodicity 0.429) instead of `UNRESOLVED_FRAGMENT_PATH`. The coverage of the light-gray mask is unchanged at 67.3%, but it has 8 fewer points and its x range shrank from 134-198 to 134-183.

So of the two grey curves, only the light gray dashed one now passes the review gate; the dark gray solid one remains unresolved and was captured less completely than in PR45. The PR itself reports this honestly (`All four curves reached candidate review: False`).

## 4. Convergence-zone audit (top region cols 200-300, rows 88-102)

| Run | Track | Zone points | Nearest-mask distribution | Non-identity points | Ambiguous (margin <= 1 px) | Min margin |
|---|---|---:|---|---:|---:|---:|
| PR45 | TR01 red solid | 98 | redSolid 98 | 0 | 23 | 1.0 px |
| PR45 | TR02 dark gray | 9 | darkGraySolid 9 | 0 | 0 | 3.0 px |
| PR48 | TR01 red solid | 98 | redSolid 98 | 0 | 23 | 1.0 px |

No track point in the convergence zone is nearest to a curve other than its own identity in either run; there is no `non-identity` run at all. The red-solid track has 23 points where the margin to the second curve is <= 1 px, but it never switches, and the gray tracks in PR48 do not enter the convergence zone (0 points each), i.e. the tracker stays conservative and does not claim the merged gray/red region. This matches the convergence-region caution recorded in the Issue #43 audit.

## 5. Deliverables

- `LOCAL_ACCEPTANCE_REPORT.md` (this file)
- `ACCEPTANCE_SUMMARY.json`
- `f04_real_image/` - full validator output: baseline diagnostics/CSV, `REAL_IMAGE_VALIDATION_REPORT.md`, `REAL_IMAGE_VALIDATION_SUMMARY.json`, and `current_v5_output/` with all overlays (including `05_legend_exclusion_overlay.png`), `all_series_digitized.csv`, `trajectory_inventory.csv`, `trajectory_diagnostics.json`, per-track overlays and `index.html`.
- `EVIDENCE_SHA256.txt`

## 6. Integrity

No project source, test or configuration file was modified. The acceptance worktree tracked tree is unchanged at the locked HEAD; only generated `test_outputs/` evidence was added and committed on the evidence branch. The original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51` with `stash@{0}` intact.
