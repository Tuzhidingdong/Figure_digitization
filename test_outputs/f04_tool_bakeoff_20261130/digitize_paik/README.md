# Issue #40 bake-off — `digitize` (paiksca/digitize) on figure F04-P01

Tester: isolated subagent. Date: 2026-11-30. Nothing in `Figure_digitization`
(source/tests/config/Skill/workflow/PRs) and nothing in the `digitize` repository
was modified. Runner/adapter scripts live only in
`C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\digitize_paik\`.

## 1. Fixed input / verification

| Item | Value |
|---|---|
| Original image (read-only) | `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png` |
| SHA256 (measured) | `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73` (matches required) |
| Size | 460 x 365 px, 24 bpp RGB, 55,016 bytes |
| Work copy | byte-identical copy (`F04_original_copy.png`, same SHA256) in the isolated temp dir, used so `auto`/`panels` session dirs are never written inside `Figure_digitization` |
| Plot box | `(85, 51, 372, 276)` = half-open `[85, 51, 457, 327]`, top-left origin; supplied, not tuned |

Prior V5 results, TR01-TR12, 996 points, masks, overlays, CSV/JSON or expected
coordinates were **not** provided to the tool. Legend labels were used only as
identification hints (red solid / red dashed / grey solid / grey dashed).

## 2. Upstream source

| Item | Value |
|---|---|
| Remote HEAD at start (`git ls-remote`) | `88be219f008c4be201c2340084b3013626e3c0de` (both `HEAD` and `refs/heads/main`) |
| Cloned commit | `88be219f008c4be201c2340084b3013626e3c0de` |
| Commit subject | `Robustness + cleanup: dropped round-trip, whisker guard, faster segmentation` (Samuel Paik-Heintz, 2026-07-05) |
| License | MIT (Copyright (c) 2026 Samuel Paik-Heintz) |
| Package version | `0.1.0` |

### Dependency versions actually used
Python 3.13.9; numpy 2.2.6; scipy 1.16.3; opencv-python-headless 4.14.0.94;
scikit-image 0.25.2; matplotlib 3.10.6; pillow 12.0.0; click 8.5.0; pytest 8.4.2.
`opencv-python-headless` was **not** present in the base environment; it was
installed into the isolated temp dir (`...\digitize_paik\deps`) with `--target`;
the accidentally-installed numpy 2.5.5 was removed from that target so the base
numpy 2.2.6 was used. No package was installed into either repository.

## 3. Real API of the inspected functions (read-only)

From `src/digitize/extract/dense.py` (exact signatures / intent):

```python
candidate_bands(strip: np.ndarray, frac: float = 0.25) -> list[tuple[float, float]]
# contiguous row-bands above frac*peak density in a vertical mask strip;
# returns (row_center, total_pixels), one per curve passing through a column.

track_series(cands_per_col, xs, tol_px: float) -> list[float | None]
# smooth path through per-column candidate bands; rejects crossing-point outliers;
# None = gap for fill_gaps. No default for tol_px.

fill_gaps(ys, xs)  # -> (filled, is_estimated)
# slope-interpolates None gaps linearly; points outside measured range stay None.

trace_lines(mask: np.ndarray, x_seed: int, seed_rows, x_lo: int, x_hi: int,
            y_lo: int, y_hi: int, gate: float = 10.0, step: int = 1) -> dict
# momentum tracking of monochrome OVERLAPPING lines; REQUIRES manual seeds
# (x_seed + one row per line); returns {track_index: {x: row}} for EVERY x in
# [x_lo,x_hi] — including columns with no mask pixel (momentum prediction).

line_duty_cycle(mask: np.ndarray, track: dict, x_a: int, x_b: int) -> float
# fraction of columns whose track pixel is on the mask: solid ~1, dashed ~0.5,
# dotted ~0.3.

detect_markers(series_mask, min_distance=10, min_radius=2.3) -> list[dict]
recover_circle(mask, cx, cy_pred, radius, win=18) -> float | None
```

`trace_curve(series_mask, plot_box, resample=None, at_px=None, smooth=0,
edge="center", declutter=True)` (`extract/line.py`, used by `extract --kind line`)
picks the midpoint of the longest per-column run after `clean_mask(close_k=2)`,
applies Hampel outlier replacement, optional smoothing, then `np.interp`.
It therefore returns sub-pixel midpoints and can contain pixels synthesized by
morphological closing / median replacement even with no resample flag.

**CLI exposure:** only `detect_markers` is reachable as `extract --kind markers`.
`candidate_bands`, `track_series`, `fill_gaps`, `trace_lines`, `line_duty_cycle`
and `recover_circle` are **library-only**; using them requires an adapter that
calls the Python API. `extract` itself always needs `--seed-color`, `--sample`
or `--template` — there is no command that auto-discovers all series.

## 4. What was run

All commands were executed with full stdout/stderr, exit code and duration
captured in `logs/` (also indexed in `command_index.csv`). Automation is
reproducible via `run_cli.ps1`, `adapter_dense.py`, `build_results.py` in the
isolated temp dir.

- **AUTO (no manual seeds):** `auto --single`, `init`, `manifest --plot-box`
  (supplied box), `palette --k 6`, `legend --box <auto candidate>`,
  `calibrate --auto`, `values --all`, and `extract --kind line` seeded with the
  *auto* palette's top colour `#fdd8d7` (not hand-picked).
- **GUIDED (every manual action in `manual_actions.csv`):** 4 legend swatch
  samples (`swatch --at`), 4 series with sampled hexes, manual legend
  exclusion box, 5 x + 4 y tick refs for `calibrate`, 4 × `extract --kind line`,
  `values --all`, `verify`, `export`; plus library-only dense runs
  `candidate_bands → track_series → fill_gaps` (no seeds) and
  `trace_lines → line_duty_cycle` (manual `x_seed=135`, seed rows selected
  deterministically from `candidate_bands` at that column).

Parameters were fixed once (`frac=0.25`, `tol_px=10.0`, `gate=10.0`, `step=1`,
duty window `x=140..200`) and were **not** iterated to force four curves.

## 5. Verdicts

### AUTO — `NOT_RUN / PARTIAL_BLOCKED` (`auto_result.json`)
- `auto --single` correctly detected one panel and box `[85,51,372,276]` (exact
  match to supplied box), but reported **10 x / 7 y label boxes** while the image
  has **5 x / 4 y labelled ticks** (minor ticks were counted as labels).
- `palette` returned six colours, all red shades: no grey series is discoverable
  (achromatic pixels are filtered by chroma). `legend` on the auto-detected box
  `[258,244,82,17]` returned only two red swatches from legend *text*, and that
  box does not cover the swatch lines.
- `calibrate --auto` → exit 2: `need >=2 refs per axis: run 'digitize ticks' for
  each axis, or supply --x-ref/--y-ref...`. `values --all` → exit 2:
  `no calibration; run 'digitize calibrate' first`.
- The auto-palette-seeded extraction produced 313 points but a single red trace
  jumping between the two overlapping red curves (`py` 142.5 → 100 → 159 at
  adjacent columns) — not four series.
- Conclusion: the tool's default/auto path cannot digitize these four curves.

### GUIDED — `PARTIAL / NOT READY FOR ADOPTION` (`guided_result.json`)
- Manual calibration succeeded (RMS 0.63 px, 0 dropped outliers).
- CLI extraction emitted 4 series (300 / 198 / 136 / 180 points) and `verify`
  reported `flags: []`, **but** the two red series are near-duplicates of one
  merged red curve, and the two grey series are contaminated by legend/frame
  ink (visible jumps between the two grey curves). The tool's own `verify` did
  not flag these defects.
- Library dense helpers: `candidate_bands → track_series → fill_gaps` produced
  no usable red track (300/300 non-direct) and a grey track with **110
  INTERPOLATED** points; `trace_lines` separated red solid/dashed by duty cycle
  (0.967 vs 0.65) but both grey tracks read dashed-like (0.433 / 0.450) and are
  dominated by PREDICTED points (279/369 each).

### Four-series identity — **NOT ACHIEVED**
| Pair | Result |
|---|---|
| Modified Cu (red solid) vs Modified Cu with Zn (red dashed) | Resolvable only with `trace_lines` + `line_duty_cycle` and manual seeds (0.967 solid-like vs 0.65 dashed-like). CLI colour segmentation merges them (same hue). |
| Normal Cu (grey solid) vs Normal Cu with Zn (grey dashed) | **Not resolvable**: both dense tracks give duty ≈0.43/0.45 (both "dashed-like") and collapse onto one curve; CLI grey series are contaminated. |

## 6. Pixel provenance (`PIXEL_PROVENANCE_AUDIT.csv`, 2,891 rows)

Classification: family ink at an **integer** (x,y) → `DIRECT_SOURCE_PIXEL`;
sub-pixel run midpoints / weighted band centres / adjacent ink → `NEAREST_SOURCE_PIXEL_MATCH`;
`fill_gaps` est=True → `INTERPOLATED`; `trace_lines` momentum step with no
accepted mask pixel → `PREDICTED`; no `RESAMPLED`/`MANUAL` points were emitted
(no `--resample/--at`, no `edit`). Every row records the actual RGB at the
rounded (x,y) and the vertical distance to the nearest family ink.

| Series / track | n | DIRECT | NEAREST | INTERP | PREDICTED | direct ratio |
|---|---:|---:|---:|---:|---:|---:|
| CLI Modified_Cu | 300 | 54 | 245 | 0 | 1 | 0.180 |
| CLI Modified_Cu_with_Zn | 198 | 115 | 82 | 0 | 1 | 0.581 |
| CLI Normal_Cu | 136 | 33 | 77 | 0 | 26 | 0.243 |
| CLI Normal_Cu_with_Zn | 180 | 24 | 67 | 0 | 89 | 0.133 |
| dense_auto red_family | 300 | 0 | 0 | 0 | 300 | 0.000 |
| dense_auto grey_family | 301 | 7 | 6 | 110 | 178 | 0.023 |
| dense_guided red track0 (solid) | 369 | 283 | 13 | 0 | 73 | 0.767 |
| dense_guided red track1 (dashed) | 369 | 277 | 1 | 0 | 91 | 0.751 |
| dense_guided grey track0 | 369 | 61 | 29 | 0 | 279 | 0.165 |
| dense_guided grey track1 | 369 | 67 | 23 | 0 | 279 | 0.182 |

All INTERPOLATED points (from `fill_gaps`) and all PREDICTED points (momentum
extrapolation, notably every column before the seed) are excluded from direct
source counts. Missing/uncertain intervals remain explicit in the audit and
overlays rather than being filled to look like four complete curves.

Overlays: `overlays/overlay_cli_guided.png`, `overlay_dense_auto.png`,
`overlay_dense_guided.png`, `overlay_combined.png` (green=direct, amber=nearest,
magenta=interpolated, red=predicted); tool-generated overlays in
`overlays/cli_tool/`.

## 7. Blockers / exact errors

1. `cv2` missing in base env (`ModuleNotFoundError: No module named 'cv2'` on
   `import digitize.cli`); resolved by isolated `--target` install of
   opencv-python-headless 4.14.0.94. No repository file changed.
2. `digitize auto`/`panels` create `.digitize` sessions next to the image; to
   avoid writing into `Figure_digitization` all runs used a byte-identical copy
   under the isolated temp dir.
3. `calibrate --auto` (AUTO_06, exit 2): `need >=2 refs per axis: run 'digitize
   ticks' for each axis, or supply --x-ref/--y-ref for the one the localizer missed`.
4. `values --all` before calibration (AUTO_07, exit 2): `no calibration; run
   'digitize calibrate' first`.
5. `extract` has no automatic series discovery (requires a seed); the dense
   style-separation helpers have no CLI command at all.
6. Achromatic (grey) series are not discovered by `palette`/`legend` (chroma
   filter), and grey CLI traces are contaminated / heavily non-direct.

## 8. Evidence inventory

- `README.md` — this file; `auto_result.json`; `guided_result.json`
- `logs/*.{log,stdout.txt,stderr.txt}` — full captures; `command_index.csv`
- `raw_exports/cli_guided_*` — 4 per-series CSVs + `export.json` + `export_long.csv`
- `overlays/*.png`, `overlays/cli_tool/*.png`
- `PIXEL_PROVENANCE_AUDIT.csv`; `provenance_summary.json`
- `dense_auto_results.json`; `dense_guided_results.json`
- `manual_actions.csv`

## 9. Recommendation

**Do not adopt for direct reuse; needs further validation.** The tool is usable
as a *component* only: its plot-box/axis detection and calibration are reliable
here (box exact, RMS 0.63 px), and `trace_lines` + `line_duty_cycle` can separate
the two *red* curves with manual seeds. But it cannot auto-discover the four
series, merges same-hue solid/dashed pairs, fails to identify the grey solid vs
grey dashed pair, and its traces contain large fractions of interpolated /
predicted points that must be filtered by an external provenance audit (this
adapter). A combination (Paik for calibration + red style tracing, custom mask
and provenance filtering for greys) is conceivable but would require a new
color/style separation layer and seed policy; that is beyond "reuse as-is".
