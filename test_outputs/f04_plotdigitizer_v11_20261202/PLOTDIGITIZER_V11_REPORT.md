# Plot Digitizer v1.1 same-colour separation test — F04-P01 (Issue #42)

## Conclusion (honest)

**Final recommendation: 需进一步验证 / not ready for direct reuse for this F04-P01 grayscale-solid-vs-dashed task.**

- **GUI**: attempted, **FAILED_TO_START** in this environment (PySide6 QtWidgets DLL load failure). No GUI export/screenshot produced.
- **CLI AUTO (`separate-same-colour-curves` default)**: ran successfully (exit 0). Produced 4 series with 2 red-like and 2 gray-like colors. **No solid/dashed style labels were exported** (`style` empty for all series). Therefore, identity of the two gray series as "Normal Cu (gray solid)" vs "Normal Cu with Zn (gray dashed)" **cannot be confirmed from tool outputs alone**.
- **CLI `--no-separate` control**: ran successfully (exit 0). Also produced 4 series with similar color bins but different counts/order; no style labels. Control does not demonstrate a clear, validated improvement for the target gray solid/dashed identity problem.
- **Coordinate provenance**: exported CSV/JSON contain calibrated data coordinates, not raw image pixels. Tool-internal `pixel_points` exist in pipeline objects but are not exported by CLI; they are algorithm-extracted trace positions, not verified direct-source ink pixels. No direct-source-pixel proof.
- **Not scientific acceptance.** This is a tester-only third-party tool evaluation on one fixed image.

## What was tested

- Upstream repo: https://github.com/shashwotpaudel/plotdigitizer
- PR: https://github.com/shashwotpaudel/plotdigitizer/pull/1
- Branch: `separate-same-colour-curves`
- Pinned commit: `f94b58b0b54ea552248d80daaef76b193e547259`
- Commit verified: yes (local clone HEAD matches).
- Status: **experimental/unmerged PR branch, not an official stable release**.

## Fixed input verification

- Source: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (expected `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`, match=True)
- Size: 460x365 (match=True)
- Plot box (xyxy, half-open, origin top-left): [85, 51, 457, 327]
- No V5/TR01-TR12/996-point/Issue #40 outputs, masks, overlays, trajectories, or human coordinates were used as priors.

Target identities for audit (not confirmed by tool):
1. Modified Cu — red solid
2. Modified Cu with Zn — red dashed
3. Normal Cu — gray solid
4. Normal Cu with Zn — gray dashed

## Environment / install

- OS: win32
- Host Python available: 3.13.9 (Anaconda). Python 3.11/3.12 not found via `python3.11`/`py` launcher; 3.13.9 satisfies upstream `requires-python >=3.11` but is not the lowest/common 3.11/3.12 baseline. Recorded, not changed.
- Isolated clone: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue42\plotdigitizer`
- Isolated venv: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue42\plotdigitizer\.venv` (Python 3.13.9)
- Install: `python -m pip install -e <clone>` (exit 0). No admin/global install.
- Key packages: plotdigitizer 1.1, numpy 2.4.4, opencv-python-headless 4.14.0.94, matplotlib 3.11.2, PySide6-Essentials 6.12.1, Pillow 13.0.0.
- Upstream tests: `pytest tests -q --ignore=tests/test_ui.py` => **559 passed, 8 skipped, 0 failed**; `tests/test_ui.py` had Qt collection/import issue in this env.
- Upstream license: MIT (`LICENSE` present).

## GUI run

- Command: `plotdigitizer-gui "<F04-P01 original>"`
- Result: **FAILED_TO_START**
- Stderr: `ImportError: DLL load failed while importing QtWidgets: [DLL load error text was corrupted in the original report; see gui/stderr.log]`
- Artifacts: `gui/run_record.json`, `gui/stdout.log`, `gui/stderr.log`, `gui/README.md`
- No GUI screenshots/exports possible because GUI did not start. Not silently skipped.

## CLI AUTO (default same-colour separation)

- Command: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue42\plotdigitizer\.venv\Scripts\plotdigitizer.exe E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png -o E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_plotdigitizer_v11_20261202\cli_auto\F04-P01.csv --json --device cpu`
- Exit: 0, duration: 1.912s
- UTC: 2026-12-02T03:52:36.183539+00:00 .. 2026-12-02T03:52:38.095713+00:00
- Logs: `cli_auto/stdout.log`, `cli_auto/stderr.log`
- Outputs: `cli_auto/F04-P01.csv`, `cli_auto/F04-P01.json`

Detected series:

| # | name | color | style | mode | n_points | x range |
|---:|---|---|---|---|---:|---|
| 1 | Series 1 | #f99c9d | (empty) | curve | 102 | -0.3037..0.9443 |
| 2 | Series 2 | #808384 | (empty) | curve | 109 | -0.2473..0.9443 |
| 3 | Series 3 | #f87b7e | (empty) | curve | 147 | -0.2554..0.9363 |
| 4 | Series 4 | #a4a4a4 | (empty) | curve | 79 | -0.2473..0.8799 |

Observations:
- 4 series detected; 2 red-ish (`#f99c9d`, `#f87b7e`) and 2 gray-ish (`#808384`, `#a4a4a4`).
- All `style` fields are empty in export; CLI stdout also labels them as `curve` with no solid/dashed marker. **Cannot confirm solid vs dashed identity.**
- Warnings: ["x axis: ignored 1 tick label(s) that did not fit the scale - check them before exporting", "y axis: ignored 1 tick label(s) that did not fit the scale - check them before exporting"]
- Calibration confidences: frame 1.00, x 0.95, y 0.79.

## CLI control (`--no-separate`)

- Command: `C:\Users\Administrator\AppData\Local\Temp\opencode\issue42\plotdigitizer\.venv\Scripts\plotdigitizer.exe E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png -o E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_plotdigitizer_v11_20261202\cli_no_separate_control\F04-P01.csv --json --device cpu --no-separate`
- Exit: 0, duration: 1.46s
- Logs/outputs: `cli_no_separate_control/*`

Detected series:

| # | name | color | style | mode | n_points | x range |
|---:|---|---|---|---|---:|---|
| 1 | Series 1 | #f99c9d | (empty) | curve | 138 | -0.3037..0.9443 |
| 2 | Series 2 | #a4a4a4 | (empty) | curve | 122 | -0.2473..0.9443 |
| 3 | Series 3 | #808384 | (empty) | curve | 104 | -0.2473..0.9443 |
| 4 | Series 4 | #f87b7e | (empty) | curve | 145 | -0.2554..0.9363 |

Control comparison:
- Same number of series (4) and similar color bins.
- Different point counts and series ordering.
- No solid/dashed style labels exported.
- Control does not provide evidence that AUTO correctly separated gray solid vs gray dashed; it only shows both modes produce 4 color-binned series.

## Identity / separation audit (corrected, seventh review)

Coordinate note: segment locations are original-image pixel columns/rows. Calibrated x is not used for left/right.

### Correction from the seventh review
Series 4 idx 9 `(246,92)` and idx 10 `(248,92)` are reclassified `UNCERTAIN` (previously light-gray dashed by nearest mask). At y=92 the source row is a pale-red/gray antialiasing blend (mean R-G +29.7/+33.7) between the neutral strand at y=91 and the red arc at y=93; the light-gray mask hit at 0.0 px is threshold leakage because `r >= 180` does not exclude pale red. Distances: red solid 1.0 px, red dashed 45.0/47.0 px, dark gray solid 23.3/25.3 px, light gray dashed 0.0 px. The pixels do not unambiguously establish the light-gray strand.

### Mask rule
masks restricted to interior data window x in [100,450), y in [85,320) (plot frame/borders and y-axis tick labels at x<120 excluded), legend box excluded; gray solid = gray pixels with r<160; gray dashed = gray pixels with r>=180 more than 6 px from any dark-gray pixel.

### Physical curve map (four trajectories)

| # | Curve | Target identity | Extent (cols, rows) |
|---|---|---|---|
| 1 | Red solid | Modified Cu | cols 134-433, 90-143 |
| 2 | Red dashed | Modified Cu with Zn | cols 134-201, 93-99 |
| 3 | Gray solid (dark) | Normal Cu | cols 134-223, 96-284 |
| 4 | Gray dashed (light) | Normal Cu with Zn | cols 134-288, 91-177 |

### Disjoint per-series partitioning

| Series | Group | Point indices | n | Status |
|---|---|---|---:|---|
| Series 1 | redSolid | 0, 15-18 | 5 | MATCH |
| Series 1 | UNCERTAIN | 1-2 | 2 | UNCERTAIN |
| Series 1 | redDashed | 3-14 | 12 | MISMATCH |
| Series 1 | LEGEND_CONTAMINATION | 19-101 | 83 | LEGEND_CONTAMINATION |
| Series 2 | darkGraySolid | 0-39 | 40 | MATCH |
| Series 2 | UNCERTAIN | 40-41 | 2 | UNCERTAIN |
| Series 2 | LEGEND_CONTAMINATION | 42-108 | 67 | LEGEND_CONTAMINATION |
| Series 3 | redSolid | 0-60, 67-68, 79-82, 98-102, 109-110, 114-146 | 107 | MISMATCH |
| Series 3 | UNCERTAIN | 61-66, 69-72, 75-78, 83-97, 103-108, 111-113 | 38 | UNCERTAIN |
| Series 3 | LEGEND_CONTAMINATION | 73-74 | 2 | LEGEND_CONTAMINATION |
| Series 4 | lightGrayDashed | 0-1 | 2 | MATCH |
| Series 4 | darkGraySolid | 2-3 | 2 | MISMATCH |
| Series 4 | redSolid | 4-8, 11-13, 19-20 | 10 | MISMATCH |
| Series 4 | UNCERTAIN | 9-10 | 2 | UNCERTAIN |
| Series 4 | LEGEND_CONTAMINATION | 14-18, 21-78 | 63 | LEGEND_CONTAMINATION |

- Series 4 partition: 2 lightGrayDashed + 2 darkGraySolid + 10 redSolid + 2 UNCERTAIN + 63 LEGEND_CONTAMINATION = 79. Index 9/10 are `UNCERTAIN`; only idx 0-1 are definite light-gray dashed points.
- Series 2 indices 40-41 are at y ~= 217.67, outside the half-open legend box (y >= 218): off-curve / near-legend boundary, not legend contamination; status `UNCERTAIN`.
- Series 3's 107 physical points all lie on the red SOLID arc (0-0.5 px); target is red dashed -> `MISMATCH`.
- Series 1 splits into 12 points on red dashed (`MISMATCH`), 5 on red solid (`MATCH`), 2 off-curve (`UNCERTAIN`).
- `LEGEND_CONTAMINATION` retained for all points inside the legend box.
- No extracted points were moved, resampled, deleted, or edited. No algorithm changes or re-digitization.
- Evidence: `IDENTITY_AUDIT_CURVEMAP.png`, `IDENTITY_AUDIT_S4_POINT_*.png` (idx 9/10 crops show each candidate mask separately), `IDENTITY_AUDIT_SERIES1_JUMP.png`.

## Coordinate / pixel provenance

- **CSV/JSON exports**: calibrated data coordinates (x,y) after axis calibration. Not raw image pixels.
- **Tool-internal pixel_points**: available in pipeline `Series.pixel_points` (col,row), exported for audit as `cli_auto/internal_series_pixel_points.json`; these are algorithm-extracted trace positions.
- **No direct-source-pixel proof**: we cannot prove each point is a direct original ink pixel from the exported/tool-internal trace alone. `PIXEL_PROVENANCE_AUDIT.csv` contains heuristic labels (`NEAREST_SOURCE_PIXEL_MATCH` or `PREDICTED`) based on local RGB proximity; heuristic only, not proof. `DIRECT_SOURCE_PIXEL` was **not** claimed.
- **No interpolation/resampling by tester**. Tool may internally resample/simplify; exported points are tool outputs.

## Files

- `PLOTDIGITIZER_V11_REPORT.md` (this report)
- `SUMMARY.json`
- `SOURCE_PROVENANCE.json`
- `PIXEL_PROVENANCE_AUDIT.csv`
- `EVIDENCE_SHA256.txt`
- `gui/` run record + logs
- `cli_auto/` command metadata, stdout/stderr, CSV/JSON, internal pixel points, audit overlay
- `cli_no_separate_control/` command metadata, stdout/stderr, CSV/JSON, audit overlay

## Final recommendation

**需进一步验证 (needs further validation).** Not direct reuse for automatic grayscale solid/dashed separation on F04-P01. The CLI runs and produces 4 series, but exported metadata does not confirm gray solid vs gray dashed identity, GUI could not be validated here, and coordinates are not direct-source-pixel provenance. Any reuse would require manual identity verification and pixel-provenance validation on target figures.
