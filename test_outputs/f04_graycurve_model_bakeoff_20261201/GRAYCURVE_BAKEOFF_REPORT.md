# GRAYCURVE_BAKEOFF_REPORT — Issue #41: Local validation of grayscale curve digitizers on F04-P01

## Scope and role

This is a **tester-only** task. No Figure_digitization source, test, config, workflow, Skill, Task Plan, STATUS, BAT, or existing PR was modified. No algorithm code was developed, no model was trained, no parameter search was performed to fit F04-P01, and no algorithm/model source code was changed. Results below are software/tool capability evidence, **not** scientific acceptance; no tool output is declared a validated measurement.

## Fixed input (verified)

| Field | Value |
|-------|-------|
| Image path | `test_outputs/v2.1_real_paper_10.1002_adfm.75805_direct_root/curve_extraction_pilot_v1/panels/F04-P01/01_original.png` |
| SHA256 (expected and measured) | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` |
| Dimensions | 460 × 365 (W×H), mode RGB, 55,016 bytes |
| Plot box | `[85, 51, 457, 327]`, half-open `[x0,y0,x1,y1]`, top-left origin |
| Target series (post-hoc labels only) | Normal Cu = gray solid; Normal Cu with Zn = gray dashed |

SHA256 was verified against the expected value **before** every tool run. No prior V5 results, candidate masks, old CSV/JSON, tool outputs, overlays, trajectories, or human coordinates were supplied to any tool as priors. No image was uploaded to a third-party service; all runs were local.

## Evaluated tools

Three tools/candidates were evaluated, each in an isolated temp directory with dependencies installed locally (no admin rights, no PATH/registry/system-default changes):

| Tool | Version / commit | License | Entry mode |
|------|------------------|---------|------------|
| AI-ChartParser / ChartParser | HEAD `1ce7ee206b4b97fefdce265fbab22de6373988a7` (2025-12-23), no tag/release | NONE (no LICENSE file) | Python/CUDA (torch 2.7.1+cu118) |
| PlotDigitizer (anadb) | HEAD `91a68a02b3b1983f42eac8d719babe6e68629a65` (2026-08-25), v0.1.0 | NONE (no LICENSE file) | Python CLI + FastAPI GUI |
| Kato WACV 2022 | N/A (no inference repo found); synthetic-data generator `chart-synthesizer` commit `865fe73659d56ed69a2317018d34e0adc658e244` | Apache 2.0 (synthetic-data generator only) | N/A |

## Results summary

| Tool | AUTO | GUIDED | Two gray curves separated? | Direct-source ratio | Verdict |
|------|------|--------|----------------------------|---------------------|---------|
| AI-ChartParser | BLOCKED (demo cannot import/run — missing `tools2`) | NOT_RUN | NO — single merged curve/background mask, no solid-vs-dashed head | 0.000 | **DO NOT ADOPT** |
| PlotDigitizer (anadb) | ran — 3 ambiguous gray bins, NOT separated | ran — 2 curves but **only via hardcoded F04-specific `--color`** | YES in GUIDED only | 0.000 | **do-not-adopt automatic / needs-validation guided** |
| Kato WACV 2022 | NOT_AVAILABLE — no inference code or weights | NOT_RUN | NO — no implementation exists | 0.000 | **do-not-adopt** |

## Tool-by-tool findings

### AI-ChartParser / ChartParser
- **Environment:** torch 2.7.1+cu118 with CUDA available; however README pins Python 3.7 / torch 1.7 / torchvision 0.8 — local env (Python 3.13.9 / torch 2.7.1 / torchvision 0.22.1) is a major version mismatch. No `requirements.txt` in repo. Missing runtime deps installed (env setup only): `yacs`, `opencv-python-headless`, `prefetch_generator`.
- **AUTO:** `python tools/demo.py` exits with `ModuleNotFoundError: No module named 'tools2'` at `tools/demo.py:34` — unconditional top-level imports of an absent `tools2` module. The official demo **cannot be imported or run**, so no inference on the target image was performed by the official tool.
- **Supplementary direct model forward:** A thin runner loaded the official model (`lib.models.get_net` + `weights/epoch-19.pth`, 949,941,190 bytes fetched from the README's Google Drive link) and ran one forward pass successfully under torch 2.7.1+CUDA (1.61 s), producing `ll_seg_out` tensor `(1, 2, 512, 512)` — a **single binary curve/background mask**.
- **Two-gray separation:** NOT ACHIEVED. Model has `num_seg_class=2` (curve vs background) and produces ONE merged mask. No solid-vs-dashed separation head exists.
- **Precision vs source-gray:** 0.158; **recall:** 0.283. Model detections contaminated by plot frame/axes (top border y≈52–56, left border x≈85–88, bottom axis y≈270–312).
- **Provenance:** All model mask coords = `MODEL_PREDICTED` (direct_source_ratio=0.0). Nothing treated as `DIRECT_SOURCE_PIXEL`.
- **Verdict:** DO NOT ADOPT. Demo non-functional as-shipped (missing `tools2`); even with the model loaded directly it yields a single merged mask with poor precision/recall and **cannot separate the two gray curves**.

### PlotDigitizer (anadb)
- **Gray mechanism (read from source `curve_extractor.py`):** 8 gray value bins (v=0.25–0.90); bins with >60% column overlap are merged into one series. No dashed-vs-solid pattern analysis. Separation by gray value requires user-supplied target RGB (`--color`) = F04-specific hardcoding.
- **AUTO:** exit 0, 3.15 s. Canvas auto-detected (85,51,458,328) ✓. Produces **5 curves** — 3 gray bins (`v094`, `v115`, `v136`) + 2 colored curves (`rgb248…`, `rgb249…`, likely legend/text, not target curves). Total 2500 points. **Two-gray separation: NO.** Gray bins merge automatically; two target curves are not recovered as distinct series.
- **GUIDED:** exit 0, 0.59 s. Used tool's own configurable aid `--color 115,115,115` (solid-like, 719 source px, spans 99% width → Normal Cu) and `--color 136,136,136` (dashed-like, 896 source px, spans 53% width with gaps → Normal Cu with Zn), tolerance 25. **Two-gray separation: YES, but only via hardcoded F04-specific target RGB.** This violates the criterion of not hardcoding F04-specific RGB/coordinates.
- **Provenance:** All 500 output points per series = `MODEL_PREDICTED(spline)`; direct-source ratio for delivered CSV = 0%. Independent direct-source pixel evidence in `PIXEL_PROVENANCE_AUDIT.csv`. Missing/uncertain segments NOT interpolated.
- **Caveat:** Tesseract OCR engine not installed → axis OCR fails, axes default to normalized [0,1] not real units.
- **Verdict:** do-not-adopt for automatic two-gray-curve recovery; needs-validation for manual-guided use only.

### Kato WACV 2022 ("Parsing Line Chart Images Using Linear Programming")
- **Paper:** WACV 2022, pp. 2109-2118, authors Hajime Kato, Mitsuru Nakazawa, Hsuan-Kung Yang, Mark Chen, Bjorn Stenger. HTML landing page confirmed; paper is a method description (semantic segmentation → graph → min-cost-flow line tracing), **not** an implementation artifact.
- **Reference repo:** `rakutentech/chart-synthesizer` (commit `865fe73659d56ed69a2317018d34e0adc658e244`, Apache 2.0). README explicitly states it is a **synthetic-data generator** (PNG + JSON annotations used for the paper), **not** a complete inference implementation. Contains `synthesize_line_charts.py`, `synthesize_bar_charts.py`, `synthesize_pie_charts.py`, `assets/` (12 example PNG renders), `requirements.txt` (matplotlib, numpy, opencv-python, scipy, pillow — chart-rendering deps only, no ML/inference frameworks).
- **Assets check:** `code_exists=false`, `weights_available=false`, `weights_downloadable=false`, `io_interface_documented=false`, `runs_on_real_image=false`, `runs_on_synthetic_only=true`, `min_cost_flow_solver=false`, `segmentation_network_code=false`, `training_script=false`.
- **Missing assets:** complete inference code, pretrained weights, min-cost-flow/LP solver integration, documented I/O interface, runnable command on real image, downloadable weights with checksums.
- **Verdict:** NOT_AVAILABLE / do-not-adopt. The pipeline would need to be developed from scratch before engineering validation on F04-P01.

## Consolidated pixel provenance

`PIXEL_PROVENANCE_AUDIT.csv` at the evidence root unifies all tool results (10 rows):

| Tool | Mode | Series | Direct-source px in plot box | Model-output px | Direct-source ratio | Provenance class | Separable? |
|------|------|--------|------------------------------|-----------------|---------------------|------------------|------------|
| AI-ChartParser | AUTO | Normal Cu (gray solid) | 2086 | 3740 | 0.000 | MODEL_PREDICTED | NO — merged mask |
| AI-ChartParser | AUTO | Normal Cu with Zn (gray dashed) | 2086 | 3740 | 0.000 | MODEL_PREDICTED | NO — same merged mask |
| PlotDigitizer | GUIDED | Normal Cu (hint RGB115) | 1164 | 0 | 2.328 | MODEL_PREDICTED(spline) | YES — via hardcoded RGB |
| PlotDigitizer | GUIDED | Normal Cu with Zn (hint RGB136) | 1625 | 0 | 3.250 | MODEL_PREDICTED(spline) | YES — via hardcoded RGB |
| PlotDigitizer | AUTO | curve_gray_v094 (gray) | 11 | 0 | 0.022 | MODEL_PREDICTED(spline) | NO — ambiguous bin |
| PlotDigitizer | AUTO | curve_gray_v115 (gray) | 270 | 0 | 0.540 | MODEL_PREDICTED(spline) | NO — ambiguous bin |
| PlotDigitizer | AUTO | curve_gray_v136 (gray) | 574 | 0 | 1.148 | MODEL_PREDICTED(spline) | NO — ambiguous bin |
| Kato WACV 2022 | N/A | Normal Cu | 0 | 0 | 0.000 | MODEL_PREDICTED | NO — no implementation |
| Kato WACV 2022 | N/A | Normal Cu with Zn | 0 | 0 | 0.000 | MODEL_PREDICTED | NO — no implementation |

Counts can exceed 100% of output points because direct_source_px counts distinct image pixels while output points are spline-resampled positions. All non-direct categories are excluded from any "direct source pixel" claim. Missing/uncertain segments were **not** interpolated to force two curves.

## Overall verdict

**DO NOT ADOPT any evaluated tool for automatic two-gray-curve recovery on F04-P01.**

| Question | Answer |
|----------|--------|
| Can Normal Cu (gray solid) and Normal Cu with Zn (gray dashed) be recovered separately from the original F04-P01 by any evaluated tool **automatically**? | **NO.** No tool separates them automatically. AI-ChartParser outputs one merged mask; PlotDigitizer AUTO merges gray bins; Kato has no inference implementation. |
| Can they be recovered **with guidance**? | PlotDigitizer GUIDED recovers two curves, but **only via F04-specific hardcoded target RGB** (`--color 115,115,115` / `136,136,136`), which violates the no-hardcoding criterion and is not generic. |
| Are output points traceable to raw source pixels? | **No.** All tool outputs are `MODEL_PREDICTED` or `MODEL_PREDICTED(spline)` — model-inferred spline positions, not raw source pixels. Direct-source ratios are 0.0 for delivered outputs. |
| Are tools contaminated by legend/text/axes? | Yes — AI-ChartParser detections overlap plot frame/axes; PlotDigitizer AUTO emits colored curves likely from legend/text. |
| Is any tool worth entering engineering validation? | **PlotDigitizer guided** is the closest candidate but requires per-figure manual color picking and does not meet the automatic/generic criterion. AI-ChartParser and Kato should not be adopted. |

## Recommendation

**Needs further development.** None of the three evaluated tools can be directly reused for reliable gray-solid vs gray-dashed separation on F04-P01:
- AI-ChartParser: demo non-functional; merged mask; no solid/dashed head.
- PlotDigitizer: automatic mode merges gray bins; guided mode requires per-figure hardcoded RGB.
- Kato WACV 2022: no inference implementation or pretrained weights exist.

PlotDigitizer guided is the closest component but must be paired with an external source-pixel provenance filter and does not meet the automatic criterion. Any adoption would require building the solid-vs-dashed separation and provenance tracing from scratch.

## Evidence files

| File | Purpose |
|------|---------|
| `GRAYCURVE_BAKEOFF_SUMMARY.json` | Machine-readable results (this report in JSON) |
| `PIXEL_PROVENANCE_AUDIT.csv` | Per-tool/source provenance for each series (10 rows) |
| `SOURCE_PROVENANCE.json` | Input image SHA256, dimensions, plot box |
| `EVIDENCE_SHA256.txt` | SHA256 of all evidence files |
| `ai_chartparser/` | Full AI-ChartParser evidence (logs, raw outputs, overlays, audit CSV) |
| `plotdigitizer_anadb/` | Full PlotDigitizer evidence (logs, raw exports, overlays, audit CSV) |
| `kato_wacv2022/` | Kato feasibility evidence (fetch log, file inventory, feasibility JSON) |
