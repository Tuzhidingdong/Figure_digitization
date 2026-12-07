# SMTG-Bham/plottracer 0.2.0 — F04-P01 Linux headless benchmark

**Execution status: BLOCKED before installation and before Run A / Run B.**  
**Adoption decision: 仅借鉴思路；暂不封装为可选后端。**  
**Date:** 2026-12-07  
**Evidence branch:** `report/f04-smtg-plottracer-linux-20261207`  
**Base:** `main @ 1a2466f1bfb9ec311d2573fec05ae7444be8cd01`

## 1. Executive result

The fixed input was fetched from the specified source branch and its dimensions and SHA-256 were independently verified. The available Linux sandbox has Python 3.13.5, not the required standard CPython 3.14. Provisioning CPython 3.14 failed because the sandbox cannot resolve external hosts. The package was not installed, `plottracer --help` could not execute, and neither extraction run was launched.

This is an **environment BLOCK**, not an algorithm FAIL. There are no PlotTracer-exported points to audit. No curve-identity claims, contamination counts, dash-gap interpolation counts, or overlays are fabricated. All four physical curves remain NOT TESTED.

Static inspection of the exact v0.2.0 release also identified two conflicts in the requested Run B parameters (Section 6).

## 2. Fixed source image provenance

| Item | Verified value |
|---|---|
| Repository | `Tuzhidingdong/Figure_digitization` |
| Source branch | `report/pr38-local-acceptance-20261130` |
| Source path | `test_outputs/issue39_pr38_acceptance/f04_real_image/01_original_source.png` |
| GitHub blob SHA | `130be743b72cf10e09e94fd7740fc21a40875c57` |
| PNG dimensions from IHDR | `460 × 365 px` |
| Computed SHA-256 | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` |
| Expected SHA-256 | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` |
| Match | **YES** |

The source image was fetched for provenance verification and visual inspection only. It was not uploaded to another service and is not duplicated in this evidence directory.

## 3. Environment and installation

| Check | Result |
|---|---|
| OS/runtime | Linux x86_64; kernel `6.18.64` |
| Available Python | `3.13.5` |
| Required Python | `>=3.14`, standard (non-free-threaded) CPython |
| uv | `0.10.0` |
| `python3.14 --version` | command not found; exit 127 |
| `uv python install 3.14` | exit 1; Python build download failed after retries because DNS could not resolve the GitHub host |
| Network | `pypi.org` and GitHub Python-build host unavailable from this sandbox |
| Isolated Python 3.14 venv | NOT CREATED |
| `plottracer==0.2.0` install | NOT ATTEMPTED; interpreter prerequisite and package-index access unavailable |
| `plottracer --help` | command not found; exit 127 |

The exact version and error output is preserved in `ENVIRONMENT/STATUS.md`. No system-wide install, dependency install, GUI process, or background service was started.

### 3.1 Release metadata and licence (static source verification)

- Project: [SMTG-Bham/plottracer](https://github.com/SMTG-Bham/plottracer)
- Exact release: [v0.2.0](https://github.com/SMTG-Bham/plottracer/releases/tag/v0.2.0), release commit `b46ba8fafae2d69252b7e82f535037cbd39675fc`
- PyPI: [plottracer 0.2.0](https://pypi.org/project/plottracer/), published 2026-11-26
- Declared licence: **LGPL-3.0-or-later**
- Declared platform/Python: Linux only; `requires-python >=3.14`
- PyPI-published sdist SHA-256: `48d22356f1a2e79d7504330cf7a558b462d7bd659b8c6efb106cf1b23cf2183d`. The archive was not downloaded in this run, so this checksum is recorded from PyPI metadata, not locally re-verified.

### 3.2 Dependency snapshot (static; not installed)

The release `pyproject.toml` declares this runtime tree:

```text
plottracer==0.2.0
├── numpy>=2.3.3
└── opencv-python>=4.10.0.84
    └── numpy
```

The v0.2.0 source `uv.lock` has 44 package records for its Linux/Python 3.14 resolution, including development, test, OCR and PDF extras. Locked core versions include `numpy==2.5.4`, `opencv-python==5.0.0.93`, and `plottracer==0.2.0`. This is a static lockfile snapshot, **not** an installed dependency tree; no package installation or runtime dependency-tree command ran.

## 4. CLI capability inspection (source/docs only)

The official v0.2.0 source and README document:

- `-n / --series N`: select N curves automatically by colour, then style, and print corresponding selector suggestions.
- `-c / --colour RRGGBB[:STYLE]`: repeat explicit colour/style selectors; accepted styles include `solid`, `dashed`, `dotted`, `dashdot`, and `markers`.
- `--mask X0,Y0,X1,Y1`: exclude a rectangular region.
- `-p` and `-l`: repeat at least three data-coordinate / pixel-coordinate reference pairs for non-interactive calibration. Without explicit locations, the CLI defaults to clicking reference points. Default automatic axis reading requires the OCR extra.
- `-o`, `--metadata`, `--preview`, `--classes`: CSV, metadata JSON, preview image, and object-classification image outputs.

The actual `plottracer --help` output is not available because the CLI was not installed. This static option inventory is not a captured help transcript.

## 5. Run A — default, no mask

**Status: NOT EXECUTED (BLOCKED BEFORE CLI INVOCATION).**

No Python 3.14 venv or `plottracer` executable exists. There is no valid execution command, CLI stdout/stderr, exit status, CSV, metadata JSON, preview, classes image, or exported point set. See `RUN_A/STATUS.md`.

## 6. Run B — legend mask and explicit selectors

**Status: NOT EXECUTED (BLOCKED BEFORE CLI INVOCATION).**

Static inspection of the exact v0.2.0 parser reveals two important parameter issues:

1. **`-n` and `-c` are mutually exclusive.** In `src/plottracer/cli.py`, `-n/--series` and `-c/--colour` are added to the same `argparse.mutually_exclusive_group()`. A single command cannot contain both `-n 4` and repeated `-c ...`. The documented pattern is a discovery invocation with `-n 4`, followed by a separate explicit-selector invocation with `-c` and no `-n`.
2. **Mask origin is bottom-left.** v0.2.0 documents and implements mask coordinates from the bottom-left. The specified rectangle `216,218,455,310` therefore maps to top-left image rows approximately `55–147`, cutting through the upper physical-curve/convergence area rather than the visible legend. For the 460×365 source, the top-left legend rectangle `x=216..455, y=218..310` converts to CLI coordinates `--mask 216,55,455,147`.

This conversion is a static geometry check, not an executed mask. The supplied mask was not run, and the converted form is a recommendation for a future authorised rerun, not a silent parameter substitution. No RGB selectors were sampled or invented.

## 7. Four-curve identity and pixel provenance

| Target curve | Run A | Run B | Identity result |
|---|---|---|---|
| Modified Cu — red solid | NOT TESTED | NOT TESTED | Not established |
| Modified Cu with Zn — red dashed | NOT TESTED | NOT TESTED | Not established |
| Normal Cu — dark-gray solid | NOT TESTED | NOT TESTED | Not established |
| Normal Cu with Zn — light-gray dashed | NOT TESTED | NOT TESTED | Not established |

The requested classes are `DIRECT_SOURCE_PIXEL`, `INTERPOLATED_DASH_GAP`, `LEGEND_CONTAMINATION`, `CROSS_CURVE_MISMATCH`, and `UNCERTAIN`.

**No class counts can be asserted.** There are no exported points to map into the original raster, so all five classes are **NOT ASSESSABLE**, not zero. `PIXEL_PROVENANCE_AUDIT.csv` contains only a status row and no point rows. No continuity, identity swaps, legend contamination, gaps, bridges, or shared tracks were tested. The original CSV/JSON exports and point overlays are unavailable.

## 8. Decision

**裁决：仅借鉴思路；暂不封装为可选无头后端。**

The package has a genuine Linux CLI and its source models curves by colour and line style, so its series-selection and style-classification approach is relevant to F04. However, actual F04 extraction quality, four-series separation, legend exclusion and point provenance remain unmeasured. The runtime/license constraints are known, and the Run B syntax/coordinates require correction. Adopting it as a backend without a successful benchmark would be unsupported.

This is **not** a performance FAIL and does not prove the tool unsuitable. No integration PR was created.

## 9. Evidence inventory and omissions

Committed in this directory: this report, `SOURCE_PROVENANCE.json`, environment attempt logs, Run A/Run B not-executed logs, `PIXEL_PROVENANCE_AUDIT.csv`, and `EVIDENCE_SHA256.txt`.

Intentionally **not generated**, because there are no native outputs:

- Run A / Run B raw CSV or metadata JSON
- `OVERLAY_RUN_A.png` and `OVERLAY_RUN_B.png`
- per-point provenance rows and curve-identity statistics

Creating these without tool exports would fabricate evidence.

## 10. Scope and safety

The original image was not modified or copied into this branch; no external cloud digitization service was used. No PlotTracer desktop app, GUI, popup, MCP agent, daemon, or service was launched. No system-wide software was installed. No project source, tests, Skill, config, workflow, BAT, Task Plan, STATUS, or existing PR was changed. No integration PR was created and no merge was performed. The only repository write is this evidence-only commit under `test_outputs/f04_smtg_plottracer_linux_20261207/`.

## 11. References

- [PyPI plottracer 0.2.0](https://pypi.org/project/plottracer/)
- [v0.2.0 GitHub release](https://github.com/SMTG-Bham/plottracer/releases/tag/v0.2.0)
- [v0.2.0 pyproject.toml](https://github.com/SMTG-Bham/plottracer/blob/v0.2.0/pyproject.toml)
- [v0.2.0 CLI source](https://github.com/SMTG-Bham/plottracer/blob/v0.2.0/src/plottracer/cli.py)
- [v0.2.0 mask implementation](https://github.com/SMTG-Bham/plottracer/blob/v0.2.0/src/plottracer/masks.py)
- [v0.2.0 README](https://github.com/SMTG-Bham/plottracer/blob/v0.2.0/README.md)
