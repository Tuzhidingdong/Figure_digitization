# File Inventory — chart-synthesizer (rakutentech)

Clone: https://github.com/rakutentech/chart-synthesizer.git
Commit: `865fe73659d56ed69a2317018d34e0adc658e244` (2021-10-28, "Initial commit")
License: Apache License 2.0

## Top-level files (non-.git)

| Path | Size | Purpose |
|---|---|---|
| `LICENSE` | 11,560 bytes | Apache License 2.0 |
| `README.md` | 15,731 bytes | Synthetic-data generator docs (bar/pie/line charts) |
| `Pipfile` | 222 bytes | Pipenv dependency spec |
| `Pipfile.lock` | 20,515 bytes | Locked dependencies |
| `requirements.txt` | 720 bytes | matplotlib==3.5.1, numpy, opencv-python, scipy, pillow, ... |
| `synthesize_bar_charts.py` | 26,121 bytes | Synthetic vertical/horizontal bar chart generator |
| `synthesize_line_charts.py` | 29,499 bytes | Synthetic line chart generator (solid/dashed/dash-dot/dotted) |
| `synthesize_pie_charts.py` | 19,577 bytes | Synthetic pie chart generator |
| `.gitignore` | 11 bytes | Git ignore |
| `.pylintrc` | 176 bytes | Linter config |

## `assets/` (example renders, 12 PNG files)

| Path | Size |
|---|---|
| `assets/vbar1.png` | 22,602 |
| `assets/vbar2.png` | 32,343 |
| `assets/vbar3.png` | 14,904 |
| `assets/hbar1.png` | 23,597 |
| `assets/hbar2.png` | 21,232 |
| `assets/hbar3.png` | 21,021 |
| `assets/pie1.png` | 19,022 |
| `assets/pie2.png` | 43,187 |
| `assets/pie3.png` | 20,172 |
| `assets/line1.png` | 91,908 |
| `assets/line2.png` | 63,403 |
| `assets/line3.png` | 49,889 |

## `.git/` (version control internals — not part of the deliverable)

Contains standard git objects, refs, hooks, config. Default branch: `main`. No releases, no tags.

## What is ABSENT (confirmed)

- No `train.py`, `inference.py`, `predict.py`, `demo.py`, or CLI entry point
- No `model.py`, `network.py`, `segmentation.py`, or neural network definition
- No `min_cost_flow.py`, `linear_programming.py`, or solver
- No `weights/`, `checkpoints/`, `*.pth`, `*.pt`, `*.onnx`, `*.ckpt`, or any pretrained model artifacts
- No documentation of input image size, calibration, or output format for parsing real images
- No command that parses a real photo/scanned chart image

## Conclusion

The repository is exclusively a **synthetic chart data generator**. It produces PNG images + JSON annotations for training/evaluation. It is **not** a complete inference implementation and contains **no pretrained weights**.
