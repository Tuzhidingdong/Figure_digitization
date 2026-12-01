# Fetch Log — Kato WACV 2022 (chart-synthesizer + paper)

## Environment
- Working dir: `E:\Zinc_batters_datas\Figure_digitization`
- Isolated clone dir: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue41\kato_wacv2022\`
- Evidence dir: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_graycurve_model_bakeoff_20261201\kato_wacv2022\`
- Platform: win32 / PowerShell

## 1. Clone chart-synthesizer

Command:
```
git clone https://github.com/rakutentech/chart-synthesizer.git chart-synthesizer
```

Output: clone succeeded; directory `chart-synthesizer/` created.

Verification commands and output:

```
git log -1 --format="%H %ai %s"
865fe73659d56ed69a2317018d34e0adc658e244 2021-10-28 16:47:46 +0900 Initial commit
```

```
git remote -v
origin	https://github.com/rakutentech/chart-synthesizer.git (fetch)
origin	https://github.com/rakutentech/chart-synthesizer.git (push)
```

```
ls
README.md  LICENSE  Pipfile  Pipfile.lock  requirements.txt  synthesize_bar_charts.py  synthesize_line_charts.py  synthesize_pie_charts.py  assets/
```

```
ls assets/
hbar1.png hbar2.png hbar3.png line1.png line2.png line3.png pie1.png pie2.png pie3.png vbar1.png vbar2.png vbar3.png
```

License: Apache License 2.0 (full text in `LICENSE`, 202 lines).

## 2. Paper availability

Landing page (HTML, fetched via webfetch):
https://openaccess.thecvf.com/content/WACV2022/html/Kato_Parsing_Line_Chart_Images_Using_Linear_Programming_WACV_2022_paper.html

Content captured: title, authors (Hajime Kato, Mitsuru Nakazawa, Hsuan-Kung Yang, Mark Chen, Björn Stenger), venue WACV 2022 pp. 2109-2118, abstract describing semantic segmentation + graph + min-cost-flow line tracing, related material links (pdf, supplemental zip), bibtex.

PDF direct fetch:
https://openaccess.thecvf.com/content/WACV2022/papers/Kato_Parsing_Line_Chart_Images_Using_Linear_Programming_WACV_2022_paper.pdf
- webfetch: unsupported content type `application/pdf` (not retrieved as text).
- curl.exe download: initiated in background (status pending at time of logging; PDF binary, not needed for feasibility determination since paper is a method description, not code).

Supplemental:
https://openaccess.thecvf.com/content/WACV2022/supplemental/Kato_Parsing_Line_Chart_WACV_2022_supplemental.zip
- Not fetched (zip binary; supplemental typically contains additional figures/tables, not inference code).

## 3. Search for inference implementation / pretrained weights

Web search queries run:
- "Kato WACV 2022 Parsing Line Chart Images inference code github pretrained weights"
- "chart-synthesizer OR Kato WACV 2022 line chart parsing inference model github release weights"

Results: only the chart-synthesizer repo (synthetic data generator) and paper citations. No rakutentech inference repo, no pretrained weights, no releases/tags found.

SYN dataset page referenced in README:
https://rit.rakuten.com/data_release/
- Returned 503 (ai.rakuten.com) when fetched; could not verify dataset contents.

## 4. Repo contents confirmed (synthesis only)

`requirements.txt`: cycler, fonttools, kiwisolver, matplotlib==3.5.1, numpy, opencv-python, packaging, pillow, pyparsing, python-dateutil, scipy, six, tqdm — all chart-rendering dependencies, no ML/training/inference frameworks.

`synthesize_line_charts.py` (lines 1-80): imports matplotlib, numpy, scipy, sqlite3 (Japanese Wordnet DB for random text), PIL — generates random line charts with solid/dashed/dash-dot/dotted styles. Confirmed generation-only.

No `train.py`, `inference.py`, `model.py`, `weights/*.pth|*.pt|*.onnx|*.ckpt`, `demo.py`, `predict.py`, or CLI entry point found in the clone.

## 5. Conclusion (from fetch log)

- Clone URL recorded: https://github.com/rakutentech/chart-synthesizer.git
- Commit SHA: 865fe73659d56ed69a2317018d34e0adc658e244
- License: Apache 2.0
- Inference code: NOT present
- Pretrained weights: NOT present / NOT downloadable
- Real-image I/O interface: NOT documented
- Runs on real image: NOT possible (synthetic generator only)
