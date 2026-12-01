# AI-ChartParser Bakeoff Evidence (Issue #41)

## Scope / Rules (DO NOT violate)
- FIXED input image only (no substitution). No prior V5 results, candidate masks, old CSV/JSON, tool outputs, overlays, trajectories, or human coordinates fed to the model as priors.
- Legend labels used ONLY as post-hoc identification labels:
  - "Normal Cu" = gray solid
  - "Normal Cu with Zn" = gray dashed
- DO NOT modify Figure_digitization source/tests/config/Skill/workflow/PRs.
- DO NOT modify any algorithm/model/source code.
- Thin runner/adapter ONLY for calling/format-conversion/evidence gathering — no image enhancement, segmentation, tracking, or threshold-finding algorithms.
- Model mask/coords default class = `MODEL_PREDICTED`, NOT `DIRECT_SOURCE_PIXEL`.
- Mark missing/uncertain segments; do NOT interpolate to force two curves.

## Input image (verified BEFORE use)
- Path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` — VERIFIED MATCH
- Size: 460 x 365 (WxH), mode RGB, 55,016 bytes
- Plot box (half-open [x0,y0,x1,y1], top-left origin): (85, 51, 457, 327)

## Tool under test: AI-ChartParser / ChartParser
- Official source: https://github.com/ywking/ChartParser
- Clone URL: `https://github.com/ywking/ChartParser`
- Clone destination: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue41\ai_chartparser\`
- HEAD SHA: `1ce7ee206b4b97fefdce265fbab22de6373988a7` (branch main, commit "update", 2025-12-23 13:53:48 +0800)
- Tag/release: NONE (`git describe --tags` → fatal: No names found)
- LICENSE: NONE — no LICENSE* file present in repo root (not recorded; no license text found)
- Paper citation (README): Yang et al., "AI-ChartParser: A Method For Extracting Experimental Data From Curve Charts in Academic Papers", Computer Graphics Forum, e70146, 2025, Wiley.

## Environment / dependencies
- OS: Windows (win32), PowerShell
- Python: 3.13.9
- torch: 2.7.1+cu118  (CUDA available: True, CUDA version 11.8)
- torchvision: 0.22.1+cu118
- numpy: 2.2.6, scipy: 1.16.3, pillow: 12.0.0, opencv: present, tqdm: 4.69.0, imageio: 2.37.2, scipy: 1.16.3
- NOTE: README requires Python 3.7 + PyTorch 1.7+ + torchvision 0.8+. LOCAL ENV IS A MAJOR VERSION MISMATCH (Python 3.13.9 vs 3.7; torch 2.7.1 vs 1.7; torchvision 0.22.1 vs 0.8). No requirements.txt present in repo.
- `yacs` (required by lib.config): NOT pre-installed; installed via `python -m pip install yacs` (v0.1.8) as an environment fix, NOT a source change.
- `gdown` (used only to fetch weights): installed via pip v6.5.2 for download only.

## Model weights (official source)
- Weights source (README "weight" section): Google Drive `https://drive.google.com/file/d/1P8i5cR8pr9ncKjaIzksrnViRZje6zf6C/view?usp=sharing`
- Default weights path in tools/demo.py: `weights/epoch-19.pth`
- Downloaded file: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue41\ai_chartparser\weights\epoch-19.pth`
- Size: 949,941,190 bytes (~906 MB; Google Drive virus-scan warning page, confirm=t)
- SHA256: `06f8cd58e9a46e1a66a13bb6c982671ade3b903eec6c430adfc45378ebdeba87`
- (No upstream checksum published by repo; checksum recorded locally for provenance only.)

## Model architecture (read-only inspection, lib/models/Chartparser.py)
- YOLOP-derived multi-head model: outputs (det_out, hm, ll_seg_out)
- det_class = 8 (detection: Y_title, chart_title, x_title, x_trick, y_trick, legend_marker, legend_txt, ...)
- key_points_class = 1
- num_seg_class = 2  ("线类别：曲线和背景" = curve vs background) -> ll_seg_out is a BINARY curve/background segmentation, NOT a solid-vs-dashed separator
- Line segmentation head: index 40, Conv [32, 2, 3, 1] (2 channels)
- names = [str(i) for i in range(det_class)] (numeric class names only)
- No per-series style (solid/dashed) separation head exists in the model.

## Known blockers / caveats (pre-run)
1. NO LICENSE file in repo.
2. No requirements.txt; README pins Python 3.7 / torch 1.7 / torchvision 0.8 — local env is Python 3.13.9 / torch 2.7.1 / torchvision 0.22.1.
3. `tools2` directory is ABSENT from the repo, but `tools/demo.py` does top-level imports:
     `from tools2.decode_heatmap import decode_hm, show_heatmap, decode_line`
     `from tools2.dataparsing import *`
   These are unconditional top-level imports -> `import demo` / `python tools/demo.py` will raise ModuleNotFoundError unless tools2 is present. NOT created by me (no source modification allowed).
4. Model produces ONE binary curve mask (curve vs background). It cannot, by architecture, separate "gray solid" from "gray dashed" into two distinct series. Expect merged curve pixels at best.
5. Trained on Chart2019 synthetic/colored charts; generalization to grayscale academic-paper figure is untested/uncertain.

## Evidence dir
`E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_graycurve_model_bakeoff_20261201\ai_chartparser\`
  logs/        command logs (stdout/stderr, exit codes, durations)
  raw_outputs/ raw model exports (masks, probability maps, JSON/CSV)
  overlays/    overlay images (direct-source vs model-inferred points distinguished)
  README.md    this file

## Runs (EXECUTED)

### AUTO — verdict: BLOCKED
- Command: `python tools/demo.py` (official demo entry point, repo root)
- Exit code: 1, duration ~10.5s
- Log: `logs/auto_run3.log`
- Blocker: `ModuleNotFoundError: No module named 'tools2'` at `tools/demo.py:34` (unconditional top-level imports of absent `tools2` module). Official demo cannot be imported/run; no inference on target image by the official tool.
- Missing runtime deps installed (env setup only, no source change): yacs, opencv-python-headless, prefetch_generator.
- Version mismatch: README pins Python 3.7/torch 1.7/torchvision 0.8; local env Python 3.13.9/torch 2.7.1+cu118/torchvision 0.22.1. CUDA available: True.
- Result: `auto_result.json`

### Supplementary direct model forward (NOT the official demo; blocked above)
- Thin runner loaded official model (`lib.models.get_net` + checkpoint `weights/epoch-19.pth`) and ran one forward pass on the original image to test whether the checkpoint operates under local torch/CUDA.
- torch 2.7.1+cu118, CUDA=True; model loaded OK; forward OK in 1.61s; 3 outputs; `ll_seg_out` tensor `(1,2,512,512)` = 2-class curve/background mask.
- Raw outputs: `raw_outputs/ll_seg_curve_prob.npy`, `raw_outputs/ll_seg_curve_mask.png`, `logs/direct_model_run.json`, `raw_outputs/component_analysis.json`
- Overlays: `overlays/overlay_model_vs_source.png`, `overlays/overlay_model_mask_only.png`, `overlays/overlay_direct_source_only.png`

### GUIDED — verdict: NOT_RUN
- No documented supported guided interactive mode; README CLI `--source` flow maps to `detect()` which `__main__` never calls (runs hardcoded `single_img_demo` on `pictures/20.png`). Demo blocked by missing `tools2`.
- Result: `guided_result.json`

## Two-gray-curve separation result
NOT ACHIEVED. The model has a single curve/background segmentation head (`_C.num_seg_class=2`, line-seg head index 40, Conv [32,2,3,1], 2 channels) and produces ONE merged curve mask. There is NO solid-vs-dashed separation head, so it cannot recover "Normal Cu" (gray solid) and "Normal Cu with Zn" (gray dashed) as two distinct series.

## Pixel provenance summary (PIXEL_PROVENANCE_AUDIT.csv)
- All model mask coords = MODEL_PREDICTED (direct_source_ratio=0.0, model_predicted_ratio=1.0). No coord treated as DIRECT_SOURCE_PIXEL.
- Direct-source gray curve pixels in plot box: 2086 (25 components >=20px).
- Model-predicted curve pixels in plot box: 3740 (57 components >=20px).
- Overlap: 591; model-only: 3149; source-only (missed): 1495.
- Model precision vs source-gray: 0.158; recall: 0.283.
- Model detections contaminated by plot frame/axes (top border y~52-56, left border x~85-88, bottom axis y~270-312).

## Recommendation
DO NOT ADOPT for this task. Official demo is non-functional as-shipped (missing `tools2`), and even with the model loaded directly it yields a single merged curve mask with poor precision/recall and cannot separate the two gray curves. Needs validation / do not rely on for recovering two grayscale series.

