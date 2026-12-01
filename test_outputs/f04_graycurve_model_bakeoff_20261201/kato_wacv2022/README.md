# Kato WACV 2022 Model Bake-off Evidence — Feasibility Check (Issue #41)

## Scope
Tester feasibility check for the **Kato et al., "Parsing Line Chart Images Using Linear Programming"** (WACV 2022).
Goal: determine whether there is a directly runnable complete inference implementation, pretrained weights, license, and I/O interface.
**No source/tests/config/Skill/workflow/PRs of Figure_digitization were modified.**
**No training, no reproduction, no reimplementation of the paper or min-cost-flow.**

## Repo identity (reference code / synthetic-data generator)

| Field | Value |
|---|---|
| Name | chart-synthesizer |
| Owner | rakutentech (Rakuten Institute of Technology) |
| Clone URL | https://github.com/rakutentech/chart-synthesizer.git |
| Commit SHA | `865fe73659d56ed69a2317018d34e0adc658e244` (2021-10-28, "Initial commit") |
| License | Apache License 2.0 |
| Cloned at | `C:/Users/Administrator/AppData/Local/Temp/opencode/issue41/kato_wacv2022/chart-synthesizer` |
| Stars/Forks | 7 stars, 1 fork, 0 releases, 0 tags |

## Paper identity

| Field | Value |
|---|---|
| Title | Parsing Line Chart Images Using Linear Programming |
| Authors | Hajime Kato, Mitsuru Nakazawa, Hsuan-Kung Yang, Mark Chen, Björn Stenger |
| Venue | WACV 2022, pp. 2109-2118 |
| PDF | https://openaccess.thecvf.com/content/WACV2022/papers/Kato_Parsing_Line_Chart_Images_Using_Linear_Programming_WACV_2022_paper.pdf |
| Landing page (HTML) | https://openaccess.thecvf.com/content/WACV2022/html/Kato_Parsing_Line_Chart_Images_Using_Linear_Programming_WACV_2022_paper.html |
| Supplemental | https://openaccess.thecvf.com/content/WACV2022/supplemental/Kato_Parsing_Line_Chart_WACV_2022_supplemental.zip |

## What the repo actually contains (verified from clone)

- `synthesize_bar_charts.py` — synthetic vertical/horizontal bar chart generator
- `synthesize_line_charts.py` — synthetic **line chart generator** (PNG + JSON annotations)
- `synthesize_pie_charts.py` — synthetic pie chart generator
- `assets/` — 12 example PNG renders (bar/pie/line)
- `LICENSE` — Apache 2.0
- `requirements.txt` / `Pipfile` / `Pipfile.lock` — synthesis deps (matplotlib, opencv-python, numpy, scipy, pillow, ...)
- `README.md` — documents synthesis only; states "This repository contains scripts to synthesize ... charts as pairs of images (PNG) and their annotations (JSON), which are used for the WACV2022 paper"

There is **no inference code**, **no model definition**, **no pretrained weights**, **no training script**, **no min-cost-flow solver**, and **no CLI for parsing real images** in this repository.

## Key distinction (explicit)

- **Paper**: describes a semantic-segmentation + graph + min-cost-flow line-tracing pipeline for recovering line-chart data from images. This is a method description, not a runnable artifact.
- **chart-synthesizer repo**: a SYNTHETIC DATA GENERATOR only (line/bar/pie charts -> PNG + JSON annotations). It is NOT an inference model and NOT a chart parser.
- **Complete inference implementation**: NOT found in any rakutentech repo checked. No downloadable pretrained weights found.

## Feasibility verdict

**NOT_AVAILABLE** — No complete inference implementation, no pretrained weights, no documented real-image I/O interface, and no runnable command exists for this method today. Only synthetic-data generation scripts are publicly available.

## Missing assets to enter engineering validation

1. Complete inference code (image -> parsed line chart) — MISSING
2. Pretrained model weights (segmentation network) — MISSING / not downloadable
3. Min-cost-flow / linear programming solver integration — MISSING
4. Documented input/output interface (image size, calibration, output format) — MISSING
5. Runnable command on real photo/scanned chart — MISSING (runs on synthetic only, if at all)
6. License compatibility review for any third-party weights — N/A (no weights found)

## Recommendation
**do-not-adopt** for direct reuse. The chart-synthesizer synthetic-data scripts could be reused as a data-source for benchmarking, but the Kato WACV 2022 inference pipeline itself would need to be developed from scratch (or sourced from another implementation) before engineering validation on F04-P01.
