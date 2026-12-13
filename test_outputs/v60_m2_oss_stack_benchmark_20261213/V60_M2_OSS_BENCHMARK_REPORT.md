# V6.0-M2 - open-source document / subfigure / chart extraction benchmark

**Source**: `main` @ `9280fef49470852d7f93f8ba7f0226bb735f39a5` (detached worktree, 40-char SHA verified)
**Isolation**: all candidate packages were installed into a dedicated venv under the C: temp area; the main
Python environment and the project were not modified.
**Sample**: 5 B1 papers, original Main + SI PDFs. 9/9 available PDFs re-hashed and matched against the B1
recorded SHA256; `B1-P17` has no SI PDF upstream.

Redaction: anonymous IDs, package names, counts and numeric bboxes only (JSON strings <= 120 characters).
No PDF, full text or screenshot is included. Structured data: `V60_M2_BENCHMARK_SUMMARY.json`.

---

## Benchmark A - Main/SI figure + caption extraction

### A1. Docling 2.158.0 (MIT project, CPU, models auto-downloaded from HuggingFace)

| Paper-PDF | Pages | Pictures | Tables | Seconds |
|---|---:|---:|---:|---:|
| B1-P01-main | 11 | 28 | 0 | 52.9 |
| B1-P01-SI | 35 | 24 | 3 | 167.3 |
| B1-P08-main | 5 | 0 | 0 | 7.2 |
| B1-P08-SI | 25 | 25 | 0 | 71.3 |
| B1-P09-main | 4 | 0 | 0 | 6.5 |
| B1-P09-SI | 24 | 29 | 3 | 100.5 |
| B1-P11-main | 16 | 9 | 0 | 59.3 |
| B1-P11-SI | 30 | 27 | 1 | 130.2 |
| B1-P17-main | 14 | 9 | 0 | 59.6 |

Total 151 picture regions, 654.7 s, peak RSS 1,836.8 MiB. No install or model-download error.

### A2. DocLayout-YOLO 0.0.4 + PyMuPDF (AGPL-3.0 code, Apache-2.0 weights, CPU, 110 dpi)

| Paper-PDF | Pages | Figures | Captions | Paired <= 30 pt | Raster / vector figures | Seconds |
|---|---:|---:|---:|---:|---|---:|
| B1-P01-main | 11 | 5 | 5 | 5 | 5 / 0 | 22.3 |
| B1-P01-SI | 35 | 23 | 23 | 23 | 22 / 4 | 63.2 |
| B1-P08-main | 5 | 0 | 0 | 0 | 0 / 0 | 9.0 |
| B1-P08-SI | 25 | 25 | 27 | 25 | 25 / 0 | 52.0 |
| B1-P09-main | 4 | 0 | 0 | 0 | 0 / 0 | 7.6 |
| B1-P09-SI | 24 | 30 | 31 | 30 | 30 / 0 | 45.2 |
| B1-P11-main | 16 | 6 | 6 | 6 | 6 / 0 | 32.5 |
| B1-P11-SI | 30 | 27 | 27 | 27 | 27 / 0 | 54.0 |
| B1-P17-main | 14 | 6 | 6 | 6 | 6 / 0 | 28.8 |

122 figures, **100% caption pairing** for every figure with a caption nearby, 314.6 s, peak RSS 986 MiB.
Vector drawings inside figure boxes are almost absent: SI figures of B1-P08/P09/P11 are **100% raster**
(0 vector), so the `svgdigitizer` route does not apply to them; only B1-P01-SI has 4 vector figures.

### A3. SI recovery vs the existing preprocessed package

| Paper | Preprocessed SI image assets | Docling pictures | DocLayout figures |
|---|---:|---:|---:|
| B1-P08 | 0/24 | 25 | 25 |
| B1-P09 | 0/29 | 29 | 30 |
| B1-P11 | 0/27 | 27 | 27 |

Both open-source stacks recover the SI figures that the current upstream preprocessing loses.

---

## Benchmark B - subfigure splitting and (a)/(b)/(c) labels

- **DocLayout-YOLO does not split subfigures**: on B1-P17 page 5 it returns **one** figure box
  `[55.7, 23.1, 510.5, 630.5]` covering both side-by-side subplots (B1-P01 page 5: also one box). It has no
  subfigure-label class, so no `(a)/(b)/(c)` mapping.
- **EXSCLAIM 2.5.2**: installs from PyPI, but import fails on this Windows / Python 3.13 environment with
  `NameError: name 'Run' is not defined` at `exsclaim/db/models.py:158` (unresolved sqlmodel forward
  reference). It cannot be run without patching the package.
- **SimCFS / `figure-separator`**: not distributed on PyPI (`No matching distribution found`).

**Conclusion**: no ready-to-use open-source subfigure splitter was verifiable here. DocLayout alone cannot
replace `panel_segmentation.py`, and it does not preserve the X-axis strip better than the current panel
splitter on the B1-P17 case (it returns the whole merged figure).

---

## Benchmark C - axis and curve extraction stack on Windows CPU

| Component | Installable | Weights | Windows pitfalls | Latency | License |
|---|---|---|---|---|---|
| Docling | yes (pip, no compile) | auto HF download | none seen | 7-167 s/PDF | MIT (project) |
| DocLayout-YOLO | yes (pip, no compile) | HF `.pt` 40.7 MB | none seen | 9-63 s/PDF | AGPL-3.0 code / Apache-2.0 weights |
| svgdigitizer | yes (0.16.1) | none (geometry) | none seen | sub-second/SVG | LGPL-3.0 (project) |
| PyMuPDF vector direct | yes (bundled wheels) | none | none | ms/page | AGPL-3.0 or commercial |
| LineFormer | no PyPI package | GitHub only | `mmcv`/`mmdet` must build with MSVC on Windows | unknown | check upstream |
| ChartOCR | no PyPI package | GitHub only | legacy Caffe/TF stack | unknown | check upstream |
| Plot2Spec | no PyPI package | GitHub research code | none verified | unknown | check upstream |
| EXSCLAIM | pip yes | YOLO checkpoints from upstream server | import fails on py3.13 | unknown | not declared |

`mmcv 2.2.0` and `mmdet 3.3.0` exist on PyPI, but recent `mmcv` has no official Windows CPU wheels and
requires a local CUDA/MSVC build - high risk for a Windows headless deployment.

---

## Windows feasibility scoring (1-5)

| Stack | Extraction | Subfigure | Windows | Speed | Overall |
|---|---:|---:|---:|---:|---:|
| DocLayout-YOLO + PyMuPDF | 5 | 1 | 5 | 4 | **4** |
| Docling | 4 | 1 | 5 | 2 | 3 |
| svgdigitizer (vector only) | 3 | 1 | 4 | 5 | 3 |
| EXSCLAIM | 1 | 1 | 1 | 1 | 1 |

## V6.0 architecture recommendation

1. **Adopt DocLayout-YOLO + PyMuPDF as the upstream figure/SI locator**: it recovers 25/25, 30/29 and
   27/27 SI figures on B1-P08/P09/P11, pairs 100% of captions, runs in ~5 min for 9 PDFs at < 1 GiB, and
   needs no compiler on Windows.
2. **Keep Docling as a secondary extractor** for tables/captions: richer document model but 1.8 GiB peak
   and 11 min for the same 9 PDFs.
3. **Do not replace panel segmentation with DocLayout**: it returns the whole merged figure for B1-P17.
   Either vendor EXSCLAIM's subfigure YOLOs after fixing the Python 3.13 import, or keep the current splitter.
4. **svgdigitizer is only a vector route**: SI figures in this corpus are raster, so raster axis/curve
   extraction remains necessary.

## Integrity

- Candidate packages were installed only in an isolated temp venv; the main Python environment, project
  source/tests/config and the original workspace were not modified.
- `V60_M2_BENCHMARK_SUMMARY.json` contains anonymous IDs, package names, counts and short diagnostics only
  (max string 106). No paper text, title or absolute local path.
- The original workspace and `stash@{0}` were not touched.
