# Issue #40 — SciDigitizer tool bake-off evidence (F04-P01)

Tester: local OpenCode subagent. Date: 2026-11-30.
Scope: determine whether SciDigitizer can be **reused as-is** to digitize the one fixed figure
`F04-P01/01_original.png`. Nothing in `Figure_digitization` source/tests/config/Skill/workflow/PRs was
modified; nothing in the cloned SciDigitizer repo was modified. All files in this directory are
evidence artifacts produced by the tester.

## 1. Fixed input verification (before use)

| Item | Value |
|---|---|
| Image | `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png` |
| SHA256 (observed) | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` — **MATCH** |
| Size | 55,016 bytes, 460 x 365 px — **MATCH** |
| Plot box (half-open) | `(85, 51, 457, 327)` → `left=85, top=51, right=457, bottom=327`, width 372, height 276, top-left origin |
| Legend labels | Used **only after extraction** as identification hints (red solid / red dashed / grey solid / grey dashed). Never fed to the engine. |
| Prior results | No V5 results, TR01-TR12, 996 points, masks, overlays, CSV/JSON or expected coordinates were loaded, passed, or used. |

The tool's own automatic plot detector (diagnostic only; the fixed box was used for all runs) returned
`{left:84, top:50, right:458, bottom:328, confidence:0.9915}` — close to the supplied box.

## 2. Tool identity, license, dependencies, run modes

| Item | Value |
|---|---|
| Official source | `https://github.com/quchongbing/SciDigitizer.git` (MIT) |
| Actual clone directory | `C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\scidigitizer\SciDigitizer` |
| HEAD commit | `5985c3dd85135e9e92ad508a3c7bc7c2a4e03f77` (commit date 2026-10-13, "Release preview 3 patch 24: improve scatter extraction and recalibrate saved curves") |
| Tag / describe | `v0.20.0-preview.3.24` (`git describe --tags --always`) |
| Branch | `main` (also remote `origin/test/preview-3.25-desktop`, not used) |
| Package version | `0.20.0-preview.3.24` (`package.json`) |
| License | MIT, `Copyright (c) 2026 Chongbing Qu (瞿崇兵)` — `LICENSE` verified, repo `git status --short` clean |
| Intended run modes | (a) browser: `https://quchongbing.github.io/SciDigitizer/` or local `index.html` double-click; (b) desktop: Neutralinojs package; (c) source dev server `npm run serve`. **There is no end-user CLI for batch digitization**; `tools/*.mjs` are developer smoke/benchmark scripts that call the same engine. |
| Docs inspected | `README.md`, `package.json`, `LICENSE`, `docs/installation.md`, `docs/testing.md`, `tools/serve.py`: the dev server is Python **stdlib only** (`http.server`, `pathlib`) — no Python requirements exist. |
| Run mode **used here** | Local headless Node ESM driver calling `runComputeOperation()` in `src/compute-engine.js` — the **same deterministic DOM-free engine** used by the browser Worker, desktop app and offline `index.html` fallback. No image was uploaded anywhere; the only network operation was the GitHub clone. |
| Runtime | Node `v26.13.0`, npm `12.2.3`, Python `3.13.9` (Windows) |
| Declared dependencies | No `requirements*.txt`, `pyproject.toml` or `setup.py`; no Python venv needed/created. `package.json` has **no runtime deps**; devDependencies only `@neutralinojs/neu@11.7.2`, `zip-lib@1.4.0` (**not installed** — not required for headless engine). No global installs performed. |

Engine facts established from source inspection (no algorithm changes):
- `runComputeOperation("discover-colors", …)` → `discoverColoredSeries()` in `src/core.js:4351`: finds only
  *chromatic, horizontally persistent* curve families, returns a representative colour + a reliable seed.
- `runComputeOperation("classify-target", …)` → auto line style / marker inference.
- `runComputeOperation("trace-line", …)` → `traceCurveThroughAnchors` + refinement; per-point metadata
  `observed`, `anchor`, `automaticGuidance`, `occlusionGuide`, `confidence`.
- `prepareTraceOutput()` in `src/trace-output.js` resamples to 100 displayed/export points (default
  `samplingMode: geometry`); these are **not** source pixels.
- Defaults replicated from `index.html`: `maxJump=14`, `maxGap=24`, `colorThreshold` initially 15 but
  tool-estimated at seed, `refinementMode=full`, `orientationMode=auto`, trace orientation auto,
  output count 100.

## 3. Commands, logs, exit codes, durations

Every log ends with appended `EXIT_CODE=` and `DURATION_MS=` lines.

| Command | Log | Exit | Duration |
|---|---|---|---|
| `git clone https://github.com/quchongbing/SciDigitizer.git <isolated dir>` | `clone_command.log` | 0 | 1,415 ms |
| `node tools/real-node-smoke.mjs` (engine viability check, repo's own test) | `smoke_real_node.log` | 0 | 3,087 ms |
| `node auto_drive.mjs` | `auto_run_command.log` | 0 | 496 ms (internal 319.8 ms) |
| `node probe_image.mjs` (tester's image inspection aid) | `probe_image.log` | 0 | see log |
| `node guided_drive.mjs` | `guided_run_command.log` | 0 | 914 ms (first run 1,073 ms, internal 866.9 ms) |
| `node guided_pen_extra.mjs` | `guided_pen_extra_command.log` | 0 | 517 ms |
| `node audit.mjs` | `audit_command.log` | 0 | 104 ms (first run 154 ms) |

Note: `clone_command.log` contains PowerShell's rendering of git's normal stderr progress as a
`NativeCommandError`; the actual git exit code is 0 and the clone succeeded. No step failed with a
nonzero exit code. There were **no installation failures** because no dependencies were required.

GUI launch / browser screenshot / desktop packaging: **NOT_RUN by design, not blocked** — the headless
engine is the identical deterministic code path and avoids third-party services. Consequently GUI
screenshots are replaced by the generated overlay PNGs. Value-axis calibration: **NOT_RUN** in both
modes (requires manual tick picks); all exported coordinates are **source-image pixels**, which is what
the provenance audit checks.

## 4. AUTO — automatic legend/curve discovery only

Driver: `auto_drive.mjs`. Input: original image + fixed plot box only. **Manual actions: none.**
No seeds from the tester, no guides, no Pen, no masks, no legend text, no prior results.

Sequence (faithful replication of the app's colour-chip click):
1. `discover-colors` on the fixed plot rect → **one** candidate only:
   `color {r:249,g:149,b:150}`, auto seed `(274,93)`, confidence 0.98, horizontal span 0.846,
   column coverage 0.843, 2,698 pixels.
2. Tool-sampled colour at its own seed, tool-estimated threshold, `snapTargetPoint` → `(273.99, 93.62)`.
3. `classify-target` → style `line`, confidence 1; `trace-line` with the auto seed as the only
   anchor, no exclusions/masks, `maxJump=14`, `maxGap=24`, auto orientation, full refinement.
4. `prepareTraceOutput(count=100)` → 100 displayed points.

Diagnostic (recorded, **not applied**, since applying it is a manual acceptance):
`suggestInterferenceMasks` found 4 legend/annotation candidates, including
`(328,215)-(374,313)` conf 0.906 and `(213,215)-(342,313)` conf 0.871 — the in-plot legend **was**
detected automatically but AUTO did not mask it.

**AUTO result: PARTIAL / effectively FAIL for four-series use.** Only 1 series was discovered.
The traced raw path (313 points, x 133→445, y 90.8→254.8) contains a **12-point fabricated
vertical tail** from `(434,105.5)` down to `(445,254.75)` with step ≈13.6 px per column; the last
point is `observed=true` on **red legend text** at the right of the legend. The inferred span x≈434–444
is flagged in `SUMMARY.json` as the single uncertain interval. Three of the four required curves were
never discovered: the red dashed branch was merged/ignored, and both grey curves are below the
chromatic-colour filter (`discoverColoredSeries` only accepts coloured ink). AUTO therefore cannot
produce four curves from this image.

## 5. GUIDED — tool's own aids, every manual action recorded

Driver: `guided_drive.mjs` + `guided_pen_extra.mjs`. Strictly separate from AUTO; nothing from AUTO
is used as input to GUIDED (seeds were chosen by inspecting the original image; see
`inspect_zoom_left.png`, `inspect_zoom_full.png`, `probe_image.log`).

Manual actions (also machine-readable in `guided_result.json` / `guided_pen_extra_result.json`):
1. Drew a legend/occlusion mask `{left:210,top:215,right:448,bottom:313}` with the tool's `exclusions`
   aid (from observed legend ink x=220–445, y=220–309; no curve ink there).
2. Red solid seed `(136,140)` + 7 guides: `(150,123),(175,104),(190,99),(220,94),(260,93),(350,92),(400,91)`.
3. Red dashed seed `(136,98)` + 6 guides: `(150,96),(175,95),(205,96),(240,94),(300,92),(400,91)`.
4. Grey dashed seed `(136,173)` + 5 guides: `(150,141),(160,124),(205,101),(220,98),(260,93)`.
5. Grey solid seed `(136,275)` + 8 guides: `(140,256),(150,212),(160,175),(175,135),(190,112),(205,101),(220,98),(260,93)`.
6. Pen corridor for red dashed (width 12), 12 stroke points (in `guided_result.json` pen subrun).
7. Pen corridor for grey dashed (width 12) and grey solid (width 14), full stroke point lists in
   `guided_pen_extra_result.json`.

No manual axis calibration, no manual point edits, no manual deletion of results.

**GUIDED result: PARTIAL — four curves were attempted, but only some are trustworthy.**

| Run | Raw pts | Observed pts | Orientation / detected style | Direct-source ratio (raw) | Assessment |
|---|---|---|---|---|---|
| `g1_red_solid` | 301 | 301 | horizontal / line | **1.000** | Clean. x 133→433, y 90.7→143.2. No frame/legend contamination. |
| `g2_red_dashed` | 265 | 38 | horizontal / dashed | **0.845** | Follows upper red dashed branch (y 91→98.4, x 136.1→400) but 227/265 points are gap-filled/inferred; dash gaps at x≈140–149,161–169,182–188,217–223,286–291. |
| `g3_grey_dashed` | 195 | 149 | **vertical** / line | 0.764 | **Wrong branch**: path starts `(256,91)` and reverses down to `(135,285)`, i.e. it followed the lower grey solid branch, not the grey dashed target. |
| `g4_grey_solid` | 369 | 331 | horizontal / line | 0.894 | **Contaminated**: 250/369 points sit on the plot top frame / outside x 90–450 (y≈52, x=87–455). |
| `g2_red_dashed_pen` (Pen subrun) | 265 | — | horizontal / dashed | 0.842 | Similar to g2; Pen did not change the gap inference materially. |
| `pen_grey_dashed` (Pen follow-up) | 155 | 73 | horizontal / line | 0.484 | Correct upper grey branch for x 135→262, but 6-point tail on the bottom-left frame `(108,325)…(113,302)` and **no data for x≈262–445**. |
| `pen_grey_solid` (Pen follow-up) | 150 | 87 | horizontal / line | 0.573 | Correct lower grey branch x 134→283, but **no data for x≈283–445**; 58 interpolated points. |

Pen corridors removed the top-frame contamination (frame-out-of-range count 0 for both pen runs)
but did not complete the grey curves to the right edge.

### Four-series identity result

| Legend series | AUTO | GUIDED best evidence | Identity confidence |
|---|---|---|---|
| Modified Cu (red solid) | one red candidate traced, but with fabricated legend tail | `g1_red_solid`: correct, 301/301 direct source pixels | **High** |
| Modified Cu with Zn (red dashed) | not discovered as separate series | `g2_red_dashed`: auto style = dashed, stays on upper red branch; but 86% of points gap-inferred | **Moderate** (branch plausible, density unreliable) |
| Normal Cu (grey solid) | not discovered (grey is non-chromatic) | unguided `g4_grey_solid` contaminated by frame; `pen_grey_solid` correct branch x 134–283 only | **Moderate / incomplete** |
| Normal Cu with Zn (grey dashed) | not discovered (grey is non-chromatic) | unguided `g3_grey_dashed` followed wrong grey branch; `pen_grey_dashed` correct x 135–262 only, with bottom-frame tail | **Low / incomplete** |

**AUTO and GUIDED are never merged** in `auto_result.json` vs `guided_result.json` /
`guided_pen_extra_result.json`, or in the provenance CSV (`mode` column).

## 6. Pixel provenance audit

`PIXEL_PROVENANCE_AUDIT.csv` (2,813 rows) concatenates `PIXEL_PROVENANCE_AUTO.csv`,
`PIXEL_PROVENANCE_GUIDED.csv`, `PIXEL_PROVENANCE_GUIDED_PEN.csv`; header:
`mode, scope, series, point_index, x_px, y_px, category, exact_pixel, exact_rgb, exact_color_distance,
nearest_ink_pixel, nearest_ink_rgb, nearest_ink_distance_px, observed, anchor, automaticGuidance,
occlusionGuide, target_r, target_g, target_b, threshold`.

Classification (exact pixel = rounded `(x,y)`; colour test = the tool's own
`compositedColorDistance(pixelRGB, toolSampledTarget) <= toolEstimatedThreshold`, searching ±2 px):
- `DIRECT_SOURCE_PIXEL` — exact rounded source pixel matches the tool-sampled target colour.
- `NEAREST_SOURCE_PIXEL_MATCH` — no exact match, matching ink found within 1.5 px.
- `INTERPOLATED` — no source ink support, gap/interpolation flagged by the tool's raw path.
- `PREDICTED` — tool-generated guidance (`automaticGuidance`/`occlusionGuide`) or unsupported point.
- `RESAMPLED` — a displayed/export point produced by `prepareTraceOutput` (all 100 exported points
  per series; direct ratio 0 by definition — they are not measured source pixels).
- `MANUAL` — manually placed seed/guide point.

Per-series direct-source ratios (raw paths) and categories are in `SUMMARY.json`. Totals:
AUTO candidate 302/313 direct (0.965); GUIDED red solid 301/301 (1.000); red dashed 224/265 (0.845);
grey dashed unguided 149/195 (0.764); grey solid unguided 330/369 (0.894); Pen grey dashed 75/155
(0.484); Pen grey solid 86/150 (0.573). Displayed exports are 100% `RESAMPLED` in every series.

Missing / uncertain intervals reported instead of invented data:
- AUTO: x≈434–444 fabricated vertical tail ending on legend text (no source curve support).
- Red dashed (both runs): dash gaps x≈140–149, 161–169, 182–188, 217–223, 286–291; identity also
  ambiguous where red solid and red dashed merge on the plateau (x≈220–400).
- Grey curves with Pen: no output for x≈262–445 (dashed) and x≈283–445 (solid); Pen grey dashed also
  has an unsupported bottom-frame tail at x≈108–133.
- Unguided grey solid: top-frame contamination x≈87–455 at y≈52.
- Unguided grey dashed: reversed/vertical wrong-branch path.

Overlays (drawn on the original pixels):
`auto_overlay.png`, `guided_overlay.png`, `guided_pen_extra_overlay.png`.
Legend: **green ring** = DIRECT_SOURCE_PIXEL; **cyan ring** = NEAREST_SOURCE_PIXEL_MATCH;
**orange ring** = INTERPOLATED; **red ring** = PREDICTED; **yellow dot** = RESAMPLED (displayed points);
**magenta cross** = seed; **blue rectangle** = fixed plot box; **magenta rectangle** = legend mask.
Raw points use radius 3 rings, displayed points radius 1.6 filled dots. Screenshots of the GUI:
NOT_RUN (headless execution).

## 7. Verdict and recommendation

- **AUTO verdict: FAIL** — only one curve discovered, a fabricated legend-connected tail, three
  curves missing; automatic legend detection exists but is not applied without manual acceptance.
- **GUIDED verdict: PARTIAL** — one clean curve (red solid), one plausible but heavily inferred
  curve (red dashed), and two grey curves that require Pen corridors, still truncate before the
  right edge and/or initially lock onto the wrong branch. Every successful guided result depends on
  manually chosen seeds, guides, a manually drawn legend mask and Pen strokes.
- **Four-series identity: only the red solid series is high-confidence; red dashed moderate; both
  grey series low/incomplete.** This is not a four-series digitization of the figure.
- **Recommendation: DO NOT ADOPT for direct reuse; needs further validation.** A limited combination
  is defensible only for the red solid branch (and, with explicit manual review, the red dashed
  branch). SciDigitizer is local-only, MIT, easy to run headlessly, and gives useful pixel-level
  provenance metadata, but its auto discovery cannot see grey curves, its auto trace invents a
  legend-connected tail here, and its guided traces need substantial manual intervention and still
  leave uncertain intervals. Do not substitute its output for the existing validated dataset.

## 8. Reproduction

```powershell
$ev='E:\Zinc_batters_datas\Figure_digitization\test_outputs\f04_tool_bakeoff_20261130\scidigitizer'
node "$ev\auto_drive.mjs"          *> "$ev\auto_run_command.log"
node "$ev\guided_drive.mjs"        *> "$ev\guided_run_command.log"
node "$ev\guided_pen_extra.mjs"    *> "$ev\guided_pen_extra_command.log"
node "$ev\audit.mjs"               *> "$ev\audit_command.log"
```

Drivers import the unmodified clone via `file:///C:/Users/Administrator/AppData/Local/Temp/opencode/bakeoff/scidigitizer/SciDigitizer/src/...`
(see `_driver_lib.mjs`). The clone must remain at commit `5985c3dd85135e9e92ad508a3c7bc7c2a4e03f77`.
