# PR #45 local acceptance (L3) - Windows headless

- **PR**: [#45](https://github.com/Tuzhidingdong/Figure_digitization/pull/45) `[V5] Add generic in-plot legend detection and hard exclusion mask`
- **Feature branch**: `feat/v5-inplot-legend-mask-20261207`
- **Locked HEAD**: `198d21f4b87da4286f4c306ee134dbf32a527475` (verified before running)
- **Base**: `fix/v5-status-fail-closed-20261130` @ `3f0951715fe7fd792817b1020c3dc69032148f18`
- **Acceptance worktree**: `E:\Zinc_batters_datas\_worktrees\pr45_local_acceptance_20261207` (detached at the locked HEAD)
- **Import path**: `PYTHONPATH=<worktree>\src`
- **Run date**: 2026-12-07 (local, UTC+8), headless; no GUI was launched.

## Environment

- Python 3.13.9 (Anaconda, `D:\Software\Anacoda`), pytest 8.4.2, ruff 0.12.0 (`python -m ruff`), numpy 2.2.6, scipy 1.16.3, matplotlib 3.10.6, Pillow 12.0.0, opencv 5.1.0.
- The host Python does not have the project's optional OCR extra (`rapidocr`, `onnxruntime`). The F04 validator requires OCR, so `rapidocr 3.10.0` and `onnxruntime 1.32.0` were installed with `pip install --target` into
  `C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps` (outside the repository) and used only via `PYTHONPATH` for the validator run. **No system package, repository file, source, test or configuration was modified.**

## 1. Automated verification

| # | Check | Command (in the acceptance worktree) | Result |
|---|---|---|---|
| 1 | compileall | `python -m compileall -q src tests scripts` | **PASS** (exit 0) |
| 2 | Ruff, changed Python files | `python -m ruff check scripts/validate_v5_f04_real_image.py src/scientific_figure_data/legend_mask.py src/scientific_figure_data/trajectory.py tests/test_legend_mask.py` | **PASS** - `All checks passed!` (exit 0) |
| 3 | Focused tests | `python -m pytest -q tests/test_legend_mask.py tests/test_trajectory_reconstruction.py` | **PASS** - 28 passed (exit 0) |
| 4 | Full suite | `python -m pytest -q` | **PASS** - 245 passed, 1 skipped (246 total; exit 0) |
| 5 | F04 real image | `python scripts/validate_v5_f04_real_image.py --out test_outputs/l3_pr45_acceptance/f04_real_image` | **PASS** (exit 0) |

Note: `pyproject.toml` already sets `addopts = "-q"`, so the literal `-q` commands run as `-qq` and pytest omits its final summary line. The counts above are from the progress output (28 dots; 245 dots + 1 `s`) and exit code 0.

## 2. F04-P01 real-image acceptance

### 2.1 Source identity

| Copy | SHA256 | Match |
|---|---|---|
| Canonical original `.../panels/F04-P01/01_original.png` | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` | **yes** |
| `f04_real_image/01_original_source.png` (downloaded baseline) | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` | **yes** |
| `f04_real_image/current_v5_output/01_original.png` | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` | **yes** |

Image size 460 x 365; plot box `(85, 51, 457, 327)`; default detector parameters.

### 2.2 Legend validation region

The F04-specific validation ROI is the half-open legend box `[216, 218, 455, 310)` (used only post hoc by the validator, not by production detection).

| Metric | Baseline | Current |
|---|---:|---:|
| Candidate points in the legend ROI | 578 | **0** |
| Independent recount from `current_v5_output/all_series_digitized.csv` | - | **0** |

Accepted exclusion boxes (half-open `[x0, y0, x1, y1)`) and the tool's removed-pixel counts:

| Box | Area (px) | Pixels removed (tool) | Dark ink in box (independent) | Physical-curve mask px inside (independent) | Nearest physical curve (px) |
|---|---:|---:|---:|---:|---:|
| `[214, 209, 377, 245]` | 5,868 | 1,250 | 930 | **0** | 60.73 (dark gray solid) |
| `[214, 236, 452, 268]` | 7,616 | 1,597 | 1,179 | **0** | 67.45 (dark gray solid) |
| `[214, 259, 365, 295]` | 5,436 | 1,035 | 752 | **0** | 72.28 (dark gray solid) |
| `[215, 286, 439, 318]` | 7,168 | 1,471 | 1,056 | **0** | 78.85 (dark gray solid) |
| **Sum / union** | union 26,088 | **5,353** | - | **0** | - |

The four boxes overlap pairwise (1,467 / 1,359 / 1,350 px), so the 5,353 removed-pixel sum is not a union count. All OCR text rows and paired swatches are inside the legend area; for the four accepted rows the candidate confidence is 0.90-0.96 and the OCR confidence is 0.96-0.99.

### 2.3 Does the legend exclusion damage physical curve pixels?

**No.**

- The four physical curve masks of the F04 audit (red solid 798 px, red dashed 77 px, dark gray solid 314 px, light gray dashed 98 px; same mask rule as the Issue #43 audit) have **zero** pixels inside any exclusion box.
- The nearest physical-curve pixel to any box is **60.73 px** (dark gray solid), so neither curve ink nor its anti-aliasing halo can be clipped.
- `05_legend_exclusion_overlay.png` differs from the original in 4,236 px (bbox `[214, 209, 451, 317]`); **0** changed pixels lie outside the union of the exclusion boxes, i.e. the overlay paints exactly the exclusion regions and nothing else.
- No track point lies inside an exclusion box (0 for all four boxes).

### 2.4 Source-pixel invariants

- `source_pixel_integrity`: `status=PASS`, `node_disjoint=true`, `generated_pixels=0`, `interpolated_pixels=0`.
- All four tracks: `source_points_are_mask_members=true`, `source_pixel_policy=ONE_REAL_SOURCE_PIXEL_PER_ACTIVE_COLUMN`.

## 3. Four-track identity audit

Identity was assigned independently from the original image: each track point was matched to the four physical curve masks (red solid, red dashed, dark gray solid, light gray dashed) using the same mask rule as the Issue #43 audit. It was **not** assigned from the tool's own colour labels. For each track the table gives the best-matching mask, the median nearest distance to it, the fraction of track points within 2 px and the fraction of the curve mask covered within 2 px.

| track_id | status | physical identity | x range | y range | points | median dist | points within 2 px | curve coverage | median RGB | tool style candidate | confidence | path score |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|
| TR01 | **CANDIDATE_REVIEW** | **Red solid** (Modified Cu) | 134-433 | 91-142 | 297 | 0.00 px | 100% | 100% | (250,120,123) | SOLID_WITH_OCCLUSION_CANDIDATE | 0.9700 | 528.42 |
| TR02 | **REJECTED_WEAK_PATH** | **Dark gray solid** (Normal Cu) | 158-211 | 99-182 | 52 | 0.00 px | 100% | 50.6% | (117,118,117) | SOLID_WITH_OCCLUSION_CANDIDATE | 0.6189 | 73.28 |
| TR03 | **UNRESOLVED_FRAGMENT_PATH** | **Light gray dashed** (Normal Cu with Zn) | 134-198 | 94-177 | 38 | 0.00 px | 78.9% | 67.3% | (200,198,198) | DISCONTINUOUS_UNRESOLVED | 0.1398 | 22.90 |
| TR04 | **CANDIDATE_REVIEW** | **Red dashed** (Modified Cu with Zn) | 134-181 | 95-99 | 31 | 0.00 px | 100% | 74.0% | (253,174,175) | DASHED_CANDIDATE | 0.5631 | 23.53 |

Each track is clearly separated from the other three masks (next-best median distance: TR01 14.32 px, TR02 15.15 px, TR03 7.07 px, TR04 14.76 px). Track point total: 297 + 52 + 38 + 31 = 418, matching `REAL_IMAGE_VALIDATION_SUMMARY.json`.

### 3.1 Review-gate outcome

- **Passed the review gate (2)**: red solid (TR01, `COHERENT_SOLID_PATH`) and red dashed (TR04, `PERIODIC_DASH_PATTERN`).
- **Did not pass the review gate (2)**:
  1. **Dark gray solid - Normal Cu** -> `TR02`, `REJECTED_WEAK_PATH`, reason **`INSUFFICIENT_COVERAGE_OR_SUPPORT`**. It has 52 points over x 158-211 (x coverage 0.1452) and covers only 50.6% of the dark-gray mask, with confidence 0.6189 and path score 73.28.
  2. **Light gray dashed - Normal Cu with Zn** -> `TR03`, `UNRESOLVED_FRAGMENT_PATH`, reason **`GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR`**. It has 38 points in 8 segments over x 134-198 (x coverage 0.1747); gap lengths `[3,4,5,7,1,6,1]`, gap CV 0.5617, dash periodicity 0.101, confidence 0.1398, path score 22.90.

So the two gray curve identities (dark gray solid and light gray dashed) are exactly the two without a review-passing track; both red identities have one. This is a path-quality limitation for the gray curves, not a legend-mask failure - the legend exclusion is what reduced the track set from 12 to 4 and removed all 578 legend-ROI false points.

## 4. Deliverables

- `LOCAL_ACCEPTANCE_REPORT.md` (this file)
- `ACCEPTANCE_SUMMARY.json`
- `f04_real_image/` - full validator output: baseline diagnostics and CSV, `REAL_IMAGE_VALIDATION_REPORT.md`, `REAL_IMAGE_VALIDATION_SUMMARY.json`, and `current_v5_output/` with `01_original.png`, `02_candidate_mask.png`, `03_reconstructed_trajectories.png`, `04_all_series_overlay.png`, **`05_legend_exclusion_overlay.png`**, `all_series_digitized.csv`, `trajectory_inventory.csv`, `trajectory_diagnostics.json`, per-track overlays and `index.html`.
- `EVIDENCE_SHA256.txt`

## 5. Integrity

No project source, test or configuration file was modified. The acceptance worktree tracked tree is unchanged at the locked HEAD; only generated `test_outputs/` evidence was added and committed on the evidence branch. The original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51` with `stash@{0}` intact.
