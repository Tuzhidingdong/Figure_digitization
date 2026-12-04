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

## Identity / separation audit (corrected, fifth review)

Coordinate note: segment locations are original-image pixel columns/rows. Calibrated x is not used for left/right.

### Correction from the fourth review

The fourth review's statement that only ONE gray physical curve exists is **retracted**. It was based on a rectangular-window mean RGB, which cannot disprove a thin dashed curve (most window pixels are background). The source image contains **four** physical trajectories.

### Physical curve map (four trajectories)

| # | Curve | Target identity | Extent (cols, rows) |
|---|---|---|---|
| 1 | Red solid | Modified Cu | cols 134-433, rows 90-143 |
| 2 | Red dashed | Modified Cu with Zn | cols 134-201, rows 93-99 |
| 3 | Gray solid (dark) | Normal Cu | cols 120-458, rows 50-353 |
| 4 | Gray dashed (light) | Normal Cu with Zn | cols 134-288, rows 91-177 |

The light-gray strand is a separate curve, not anti-aliasing: at row 120 the strands are at col 151 (red), col 165 (light gray) and col 183 (dark gray).

### Per-series classification

| Series | Tool color | Target identity | Pixel segment (cols, rows) | Points | Status |
|---|---|---|---|---:|---|
| Series 1 | #f99c9d | Modified Cu (red solid) | 152-196, 94-99 | 12 | MISMATCH |
| Series 1 | #f99c9d | Modified Cu (red solid) | 134-204, 95-141 | 5 | MATCH |
| Series 1 | #f99c9d | Modified Cu (red solid) | 136-138, 118-119 | 2 | UNCERTAIN |
| Series 1 | #f99c9d | Modified Cu (red solid) | legend box 216-455, 218-310 | 83 | LEGEND_CONTAMINATION |
| Series 2 | #808384 | Normal Cu (gray solid) | 134-212, 99-282 | 40 | MATCH |
| Series 2 | #808384 | Normal Cu (gray solid) | 218-220, 217-217 | 2 | UNCERTAIN |
| Series 2 | #808384 | Normal Cu (gray solid) | legend box 216-455, 218-310 | 67 | LEGEND_CONTAMINATION |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 136-432, 91-139 | 107 | MISMATCH |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | 260-366, 138-199 | 38 | UNCERTAIN |
| Series 3 | #f87b7e | Modified Cu with Zn (red dashed) | legend box 216-455, 218-310 | 2 | LEGEND_CONTAMINATION |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 150-248, 92-141 | 4 | MATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 178-180, 120-127 | 2 | MISMATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | 216-272, 91-96 | 10 | MISMATCH |
| Series 4 | #a4a4a4 | Normal Cu with Zn (gray dashed) | legend box 216-455, 218-310 | 63 | LEGEND_CONTAMINATION |

- Series 3's 107 physical points all lie on the red SOLID curve (nearest red-solid distance 0-0.5 px); its target is red dashed, so this is a `MISMATCH` (was `COLOR_MATCH_STYLE_UNRESOLVED`).
- Series 1 splits into 12 points on red dashed (`MISMATCH`), 5 on red solid (`MATCH`), 2 off-curve (`UNCERTAIN`).
- Series 4: 4 points on the light-gray dashed curve (partial `MATCH`), 2 on dark-gray solid (`MISMATCH`), 10 on red ink (`MISMATCH`), 63 legend.
- Series 4 candidate points: (150,141) and (152,137.5) are on the light-gray dashed curve (0.0-0.5 px); (178,127.5) and (180,120.67) are on the dark-gray solid curve (0.5-2.0 px).
- `LEGEND_CONTAMINATION` retained for all points inside the legend box (cols 216-455, rows 218-310).
- No extracted points were moved, resampled, deleted, or edited. No algorithm changes, no re-digitization.
- Evidence: `IDENTITY_AUDIT_CURVEMAP.png`, `IDENTITY_AUDIT_OVERLAY.png`, `IDENTITY_AUDIT_S4_POINT_*.png`, `IDENTITY_AUDIT_SERIES1_JUMP.png`.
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
