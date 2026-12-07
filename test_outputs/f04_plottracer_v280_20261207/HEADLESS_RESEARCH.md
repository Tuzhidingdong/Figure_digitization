# Headless digitizer comparison (static research only; no new installs)

Owner directive: `2026-12-07T09:35:48Z`. All statements below are from official READMEs, release notes, project documentation or the cited paper. "Measured" means the project publishes a reproducible benchmark; "self-reported" means a number in the project README without an independently reproduced run here. Nothing in this table was executed on this host.

| Tool | Exact source / release | Documented headless entrypoint | OS / Python constraints | Same-colour solid/dashed separation | Legend inside plot | Relevance to F04 four curves |
|---|---|---|---|---|---|---|
| **Katalyst Nord PlotTracer v2.8.0** | https://github.com/katalystnord/plottracer/releases/tag/v2.8.0 ; tag `v2.8.0` | **None documented.** README describes an Electron desktop app; `package.json` scripts are `start`/`ui:electron`/`ui:dist:*`/tests only. Code search for `headless`, `CLI`, `batch` in the repo returned 0 results each. The v2.8 MCP agent is enabled through Settings and drives the visible window; it was explicitly out of scope. | Windows x64 NSIS `.exe`; no Python | v2.6 `Find lines` separates same-colour lines and reports Places to check; v2.7 auto-extract distinguishes line style; v2.5 `Mask an area` covers an in-plot legend | Yes (`Mask an area`) | Best **feature** fit for F04, but GUI-only; Owner STOP cancelled the GUI test, so no result. |
| **SMTG-Bham/plottracer 0.2.0** (PyPI `plottracer`) | https://github.com/SMTG-Bham/plottracer ; https://pypi.org/project/plottracer/ | Yes: `plottracer <image> -p ... -l ... -o out.csv`; batch over `plots/*.png`; Python API via `plottracer.cli:main`. Published reproducible benchmark scripts under `benchmarks/` | **Linux only**, **Python ≥ 3.14** (`pyproject.toml`; classifier `Operating System :: POSIX :: Linux`); deps numpy, opencv-python | Yes: `-n N` auto-lists curves; `-c RRGGBB:STYLE` with `solid`, `dashed`, `dotted`, `dashdot`; greyscale example `-c 000000:solid -c 000000:dashed -c 000000:dotted` | Yes: legend expected in image, may be inside plot area; `--mask X0,Y0,X1,Y1` repeatable (bottom-left origin) | **Strongest headless fit** for F04's two red and two gray curves. Local execution **BLOCKED**: host is Windows with Python 3.13.9 and no install was authorized. Note dashed gaps are filled with interpolated points, so measured-ink vs derived points must be separated in any audit. |
| **RayanA07/LinePilot v2.16** | https://github.com/RayanA07/LinePilot ; arXiv:2609.19377 ; release `v2.16` | Yes from source: `py digitizer.py graph.png`, `py digitizer_batch_cli.py figures/`, `digitize_image()` Python API; GUI `Digitizer.exe` also exists | Windows/macOS prebuilt; from source **Python 3.12 + Tesseract** | Documented as **colour-based** curve recovery (`--color R,G,B`); no documented style-based separation of two curves sharing one colour | Not documented as a first-class in-plot legend mask | Has a real benchmark (DigitizerBench, 2,980 synthetic images) and headless CLI, but its colour-per-curve model does not directly address F04's two-red/two-gray style pairs. Not installed (Python 3.12/Tesseract absent; no install approval). |
| **somnai-dreams/unplot** | https://github.com/somnai-dreams/unplot | Yes: headless Python library `extract(...)` and TypeScript port | Python + browser/TS; MIT | Vector PDF: separates by stroke style/colour. Raster: by hue or shape prior | **Documented gap**: "legends drawn over curves" and "many identically-styled curves ... can merge overlapping ones" | Its documented limitations are exactly F04's hard parts (raster PNG, in-plot legend, same-colour solid/dashed pair). Weak fit despite true headless operation. Not installed. |
| **Plot2Spectra** | RSC Digital Discovery 2022, DOI 10.1039/d1dd00036e | Paper-described two-stage model; no verified general-purpose CLI found | Not established on this host | Authors' own measured line-style RMSE: solid 0.009, dashed 0.022, dash-dot 0.016, dotted 0.026; 195/200 plot lines detected | Not established | Evidence that line style can be handled, but spectra-specific, self-reported and not reproduced here. |

## Distinction between proven capability and marketing

- **Proven / reproducible here by documentation inspection**: SMTG-Bham/plottracer publishes `benchmarks/run.py` and `score.py` with pinned commit `45db93d`, SHA-verified datasets and a numeric F1 table over 202 public charts (automatic 0.322 overall). This is a real, reproducible protocol, although not specific to same-colour style pairs.
- **Proven in a paper, not reproduced here**: LinePilot's DigitizerBench (FPC-NRMSE 0.672 full / 0.081 lite) and Plot2Spectra's per-style RMSE.
- **Self-reported in README, no independent reproduction here**: PlotTracer's CHART-Info scores and SMTG's "within 0.005 of y-axis range in 98% of columns" on synthetic style plots. These are project claims, not acceptance evidence for F04.
- **Explicitly unverified**: any claim that a tool would solve F04's four curves. No headless tool was run on the fixed source image, so no four-curve identity result is asserted.

## Reproducible commands for a future authorized environment (not run here)

```bash
# SMTG-Bham/plottracer on Linux + Python 3.14 (requires explicit Owner approval)
uv tool install plottracer
plottracer 01_original_source.png \
  -p -0.9,0 -p 0.3,0 -p -0.9,-15 \
  -l <x1px>,<y1px> -l <x2px>,<y2px> -l <x3px>,<y3px> \
  -n 4 --mask 216,55,455,147 --preview F04-preview.png -o F04.csv
```
Pixel coordinates must be taken from the fixed image with bottom-left origin; they are deliberately left as placeholders because no calibration was performed in this task. The mask rectangle is the Issue #44 in-plot legend box (cols 216–455, rows 218–310 in top-left origin) converted to bottom-left origin for a 365 px tall image.
