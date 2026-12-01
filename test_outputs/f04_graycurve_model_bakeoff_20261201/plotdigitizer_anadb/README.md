# PlotDigitizer (anadb) bake-off evidence — Issue #41, F04-P01 gray-curve recovery

**Tester role:** subagent in local tool bake-off. Evidence dir:
`E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_graycurve_model_bakeoff_20261201\plotdigitizer_anadb\`

**Input image (verified BEFORE use):**
- Path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` — MATCHED
- Size: 460 x 365 (W x H) — MATCHED
- Plot box used for analysis: (85, 51, 458, 328) half-open [x0,y0,x1,y1], top-left origin
- Legend labels (post-hoc identification ONLY, never fed as priors): Normal Cu = gray solid; Normal Cu with Zn = gray dashed

---

## Tool identity

- Source: https://github.com/anadb/PlotDigitizer
- Clone dir: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue41\plotdigitizer_anadb\plotdigitizer_repo`
- Clone URL: `https://github.com/anadb/PlotDigitizer.git`
- HEAD commit: `91a68a02b3b1983f42eac8d719babe6e68629a65` (subject: "Add optional custom curve colour to guide extraction", 2026-08-25)
- Branch: `main`
- Package version: `0.1.0` (pyproject.toml)
- **License: NO LICENSE file present in repo** (unlicensed / not specified)
- Real executable entry points (pyproject `[project.scripts]`):
  - `plot_digitizer = "plot_digitizer.cli:main"`  (CLI)
  - `plot_digitizer_web = "plot_digitizer.web.app:main"` (FastAPI web GUI, `uv run plot_digitizer_web`, http://127.0.0.1:8000)
- How to run (CLI): `uv run plot_digitizer --image <png> [--output <csv>] [--plot] [--verbose] [--color rrggbb ...]`
- Requires Python >=3.13. Build backend: hatchling.

## Dependencies (pyproject.toml)

| Package | Version installed (this env) | Purpose |
|---|---|---|
| Pillow | 12.0.0 | Image loading |
| numpy | 2.2.6 | Array ops |
| scipy | 1.16.3 | Smoothing spline (`UnivariateSpline`) |
| matplotlib | 3.10.6 | Optional result plot |
| pytesseract | 0.3.13 | Axis OCR (Python binding only) |
| opencv-python-headless | 5.1.0.95 | CV extraction method |
| fastapi / uvicorn / python-multipart | installed | Web GUI |
| **Tesseract OCR engine** | **NOT installed** | Axis OCR falls back gracefully to default [0,1] |

Python used: `D:\Software\Anacoda\python.exe` 3.13.9. `uv` is NOT installed; package deps installed via `pip` into the Anaconda environment. `PYTHONPATH` set to the repo root so `plot_digitizer` imports resolve.

## Grayscale / gray-range merging mechanism (READ from source)

`plot_digitizer/curve_extractor.py`, `_segment_by_color()`, lines 172–207:

1. Canvas converted to HSV; saturated foreground (`sat > sat_threshold`, `v > 0.15`) grouped into hue bins.
2. **Separate achromatic (gray) pass:** `gray_fg = (s < 0.15) & (v > 0.25) & (v < 0.90)` — i.e. grays with value in [0.25, 0.90] (~64–229), excluding near-black axes/text (`v<=0.25`) and near-white background (`v>=0.90`).
3. **8 gray value bins** across v=0.25–0.90 (bin width ~0.08125 in v, ~21 gray levels). Bin centers approx. v = 74, 95, 116, 136, 157, 178, 198, 219.
4. Each gray bin kept only if it spans >= `min_col_coverage` (default 0.20) of canvas columns.
5. **Merge rule:** gray bins with >60% column overlap are merged into ONE series (`combined |= ...`). Label format `curve_gray_v<VVV>`.
6. Colored curves use label `curve_h<bin>_rgb<RRR><GGG><BBB>`.
7. `--n-curves N` keeps top-N by pixel count. `--color <rgb>` (repeatable) switches to target-color matching (one mask per target RGB, Euclidean distance <= `--color-tolerance`, default 40), bypassing hue/gray binning.

**Key question — can gray solid & dashed be output as TWO DIFFERENT series WITHOUT hardcoding F04-specific RGB/thresholds/coords?**
- Automatic: NO guarantee. Two gray curves spanning similar x-ranges have >60% column overlap → merged into one series. AUTO produced 3 gray series (v094/v115/v136) but these are gray-BIN slices, not semantically separated solid vs dashed; and two bins can merge if column overlap >60%.
- Guided (`--color`): YES, but ONLY by supplying specific target RGB values — i.e. hardcoding F04-specific RGB. Not "without hardcoding."
- There is no dashed-vs-solid pattern analysis; separation is purely by gray value.

## Blocker classification

None fatal. Tool installs, launches, and exports. Caveats:
- Tesseract OCR engine absent → axis OCR fails → axes default to [0,1] (normalized data, not real units). Must supply `--x-range/--y-range` for real calibration.
- No LICENSE file in repo.
- `uv` not available; installed deps via pip manually.

## Runs

### AUTO (native default/automatic mode)
- Command: `python -m plot_digitizer.cli --image <SRC> --output <auto>/F04-P01_auto.csv --plot --verbose`
- Exit code: 0 | Duration: 3.15 s processing (5.4 s wall)
- Canvas auto-detected: (85, 51, 458, 328) — matches supplied plot box ✓
- Axis calibration: OCR failed (no tesseract engine) → default [0,1] for both axes. X: (85, 0.0, 458, 1.0); Y: (51, 1.0, 328, 0.0). Data coords are normalized [0,1], NOT real values.
- Color segments found: 5 → Curves found: 5 (method=naive)
- Series: `curve_gray_v094` (500 pts), `curve_gray_v115` (500), `curve_gray_v136` (500), `curve_h00_rgb248162159` (500), `curve_h17_rgb249151155` (500). Total 2500 points.
- **Two-gray-curve separation (AUTO):** NOT reliably achieved. Three gray bin-series emitted; no semantic solid/dashed split; gray bins risk merging (>60% col overlap). Two of the 5 series are actually colored (pinkish rgb248/249), not gray — likely legend/text/anti-aliasing, not the two target curves.
- Files: `auto/AUTO_run.log`, `auto/F04-P01_auto.csv`, `auto/F04-P01_auto_digitized.png` (archived `raw_exports/auto_result.csv`, `auto_digitized.png`)

### GUIDED (tool's own configurable aid — `--color`)
- Command: `python -m plot_digitizer.cli --image <SRC> --output <guided>/F04-P01_guided.csv --plot --verbose --color 115,115,115 --color 136,136,136 --color-tolerance 25`
- Exit code: 0 | Duration: 0.59 s processing (2.5 s wall)
- Manual actions: selected two target grays (115 and 136) from image gray-level inspection, tolerance 25. Presented as GUIDED, never as automatic.
- Color segments found: 2 → Curves found: 2
- Series: `curve_hint00_rgb115115115` (500 pts, 719 source px, 369/373 cols = 99% width → full-span solid curve), `curve_hint01_rgb136136136` (500 pts, 896 source px, 199/373 cols = 53% width → partial/gapped, consistent with a dashed curve).
- **Two-gray-curve separation (GUIDED):** YES — exactly 2 gray series output. But REQUIRED hardcoding target RGB (115, 136) = F04-specific; not reproducible generically without per-figure color picking. The 136 series spans only ~53% of columns (gaps → dashed-like) while 115 spans ~99% (solid-like), consistent with legend mapping Normal Cu = solid (full span), Normal Cu with Zn = dashed (gapped). This mapping is post-hoc inference from the image, not a ground-truth label.
- Files: `guided/GUIDED_run.log`, `guided/F04-P01_guided.csv`, `guided/F04-P01_guided_digitized.png` (archived `raw_exports/guided_result.csv`, `guided_digitized.png`)

## Pixel provenance audit

Rule applied: model/mask coords default class = `MODEL_PREDICTED`, NOT `DIRECT_SOURCE_PIXEL`, even if on the pixel grid. Only `DIRECT_SOURCE_PIXEL` if provably original-image pixels with RGB/gray evidence.

- Tool output CSV points are spline-resampled (`UnivariateSpline`, 500 evenly spaced samples per curve) → **ALL 500 output points per series are `MODEL_PREDICTED`; direct-source ratio for delivered CSV = 0/500 = 0%.**
- `PIXEL_PROVENANCE_AUDIT.csv` (root of evidence dir) lists, per series: target gray, tolerance, direct-source pixel count in original canvas, columns spanned, col fraction, output points, direct_source_px/output_points (evidence density, not 1:1 mapping), provenance class.

| Series | Mode | Target gray | Direct-source px (canvas) | Cols spanned / frac | Output pts | Provenance class |
|---|---|---|---|---|---|---|
| curve_hint00_rgb115115115 | GUIDED | 115 | 1164 | 371 / 0.995 | 500 | MODEL_PREDICTED(spline) |
| curve_hint01_rgb136136136 | GUIDED | 136 | 1625 | 224 / 0.600 | 500 | MODEL_PREDICTED(spline) |
| curve_gray_v094 | AUTO | 95 | 11 | 10 / 0.027 | 500 | MODEL_PREDICTED(spline) |
| curve_gray_v115 | AUTO | 116 | 270 | 108 / 0.290 | 500 | MODEL_PREDICTED(spline) |
| curve_gray_v136 | AUTO | 136 | 574 | 138 / 0.370 | 500 | MODEL_PREDICTED(spline) |

Missing/uncertain segments: NOT interpolated to force two curves. AUTO's v094 bin has only 11 direct-source px (edge artifact, unreliable). GUIDED's gray-136 series spans only ~60% of columns (gaps = dashed) — treated as present-but-partial, not forced.

## Overlays

- `overlays/guided_provenance.png`: original image background with direct-source gray pixels (semi-transparent dots) and model spline output (line) for both guided series, distinguished by color + legend.
- Tool-generated digitized plots archived in `raw_exports/`.

## Verdict

- Tool identity: PlotDigitizer (anadb), v0.1.0, commit `91a68a02`, CLI entry `plot_digitizer.cli:main`, web GUI `plot_digitizer.web.app:main`. No LICENSE file.
- AUTO: RAN (exit 0). Emits 3 gray bin-series + 2 colored; does NOT reliably separate two gray curves as solid vs dashed; gray bins merge if >60% column overlap. Axes default to [0,1] (no tesseract).
- GUIDED: RAN (exit 0) via `--color`; outputs exactly 2 gray series. Requires hardcoding F04-specific target RGB — fails the "without hardcoding F04-specific RGB" criterion.
- Two-gray-curve separation: automatic = NO; guided = YES but only via per-figure color hardcoding.
- Pixel provenance: all delivered points MODEL_PREDICTED (spline); direct-source ratio 0 for CSV outputs.
- Recommendation: **needs-validation / do-not-adopt for automatic two-gray-curve recovery.** The tool can isolate two gray curves only with user-supplied target colors (guided), which is figure-specific hardcoding and not a general automatic solution. Combine only with manual color-picking per figure; do not rely on automatic mode for gray solid/dashed separation.
