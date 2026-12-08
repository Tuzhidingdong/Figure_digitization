# L9 - End-to-end AZIB CE pilot on 5 real papers (V5.3.1 RC, PR #56)

**Tested version:** PR #56 `feat/v5.3.1-rc-causal-and-perf-20261208` @ `c714ebb8c32bc2d06fb0754e3f5dc9cb6413d02b` (remote head verified).
**Profile:** external config `configs/profiles/example_azib_ce.yaml` (profile id `example_azib_ce`, version 1.0, fingerprint `e28bbefd…`).
**Input:** the 5 papers locked by L7 `report/l7-azib-ce-pilot-selection-20261208` @ `50917da` (`AZIB-CE-01`…`AZIB-CE-05`); all 5 PDF SHA256 values re-verified against the L7 manifest (5/5 match). Upstream preprocessed packages already existed in the Chem-Literature `runs/preprocessed` store, so no preprocessing was needed.
**Run parameters:** `--all --ocr --profile example_azib_ce.yaml`, workers 1, render scale 1.5, builtin provisional QC thresholds.
**Evidence branch:** `report/l9-azib-ce-pilot-v531-20261208` (base `c714ebb`). **Date:** 2026-12-08.

## 0. Verdict

The pipeline **runs end-to-end on all 5 real papers (5/5 processed, 0 failed)** on the official run, and the causal export is produced mechanically for every paper. **The CE milestone is not met on real quality, however:**

| Dimension | Result |
|---|---|
| Papers processed | **5/5** (1 `COMPLETED`, 4 `NEEDS_REVIEW`, 0 failed) |
| Pre-funnel filtering | **8 matched figures of 117**; 109 skipped; **1/5 papers fully skipped**; **1/5 matched the wrong figure** |
| Raw CE curve/marker extraction | **27 series, 9 non-empty, 2,589 points** - all from one paper; **18/27 series have no canonical points** |
| Axis calibration | Best paper: X calibrated 4/13 series, **Y calibrated 0/13**; all 2,589 exported points have `y_mapping_status=UNRESOLVED` |
| Four-level condition binding | Declared PAPER/FIGURE/PANEL/SERIES, but observed source levels are **PAPER 46, FIGURE 1, PANEL 0, SERIES 0, none 115** of 162 slot instances |
| `causal_ready_bundle.json` | 16 panels, 27 series, 2,589 points, 18 missing curves; **16/16 panels `NOT_READY_UNRESOLVED_CONDITIONS`** |

Two blocking issues must be fixed before this profile can be called a usable end-to-end CE path: the **caption-matching misses** (ligatures, plurals) and the **trace-identity / Y-calibration gap**.

## 1. Run history and the MAX_PATH incident

| Run | Output root | Papers | Completed / review / failed | Elapsed |
|---|---|---|---:|---:|
| First attempt | standard long temp root | 5 | 1 / 2 / **2** | 38.6 s |
| **Official run** | **short staging root** | 5 | 1 / 4 / **0** | **63.2 s** |

On the first attempt the two ACS papers (`10.1021_acsami.4c15737`, `10.1021_acs.nanolett.2c02514`) failed permanently with `FileNotFoundError [WinError 3]` in `scheduler.link_or_copy` (`os.link`), retried twice each. Cause: the task-profile overlay destination path reached **283 characters** while `LongPathsEnabled=0` on this host (the source files exist; the same `os.link`/`copy2` destination path exceeds MAX_PATH). The official run used a short output root and all 5 papers processed. This is a real deployment limitation, not a paper-specific defect.

Official-run resources: 63.2 s, 4.745 papers/min, 740.3 MB peak parent+worker RSS, 1 worker, 0 retries.

## 2. Pre-funnel filtering (per paper)

| Pilot | Paper | Figures total | Matched | Skipped | Matched figure(s) | Note |
|---|---|---:|---:|---:|---|---|
| AZIB-CE-01 | 10.1002_aenm.202303971 | 34 | **0** | 34 | - | **fully skipped**; the CE Figure 4 caption contains the ligature `eﬃciency` (U+FB03), so `coulombic\s+efficiency` cannot match |
| AZIB-CE-02 | 10.1016_j.cej.2024.154795 | 8 | 1 | 7 | MAIN_FIG_P5_01 | correct CE figure (Fig. 1) |
| AZIB-CE-03 | 10.1039_d3cc03147k | 15 | 1 | 14 | MAIN_FIG_P1_01 | **wrong figure**: CE Fig. 3 says `Coulombic efficiencies` (plural), which does not match; Fig. 1 was matched instead |
| AZIB-CE-04 | 10.1021_acsami.4c15737 | 18 | 1 | 17 | MAIN_FIG_P6_05 | correct CE figure (Fig. 5) |
| AZIB-CE-05 | 10.1021_acs.nanolett.2c02514 | 42 | 5 | 37 | MAIN_FIG_P20_05 + 4 SI figures | correct main CE figure (Fig. 5) plus SI matches |

Skip reasons across the pilot: `NO_POSITIVE_PATTERN_MATCHED` 88, `EXCLUDED_BY_PROFILE_PATTERN` 21. Decision mode is deterministic regex (no LLM).

## 3. Raw CE curve / marker extraction

| Pilot | Series | Extraction methods | Non-empty | Points | Why |
|---|---:|---|---:|---:|---|
| AZIB-CE-01 | 0 | - | 0 | 0 | paper fully filtered out |
| AZIB-CE-02 | 7 | `PLOT_REGION_GEOMETRY_ONLY` ×7 | 0 | 0 | trace spec READY but `PLOT_REGION_GEOMETRY_ONLY` / `PIXEL_GEOMETRY_ONLY`; no X/Y calibration, no trace identity |
| AZIB-CE-03 | 1 | `UNRESOLVED` ×1 | 0 | 0 | `PLOT_REGION_UNRESOLVED`, no color detection |
| AZIB-CE-04 | 13 | `RASTER_COLOR` ×4, `raster_color_connected_path` ×9 | **9** | **2,589** | only paper with curve points; X calibrated 4/13, **Y calibrated 0/13**; all points `y_mapping_status=UNRESOLVED`, only 25/2,589 have numeric x |
| AZIB-CE-05 | 6 | `UNRESOLVED` ×6 | 0 | 0 | `PLOT_REGION_UNRESOLVED` for the 2 main panels; 4 SI figures `SOURCE_IMAGE_UNAVAILABLE` |

Totals: 27 series, 9 non-empty (33.3%), 2,589 points, all `NEEDS_REVIEW`/geometry-only statuses. Even the one productive paper exports geometry-only branches, not calibrated CE (cycle, %) curves.

## 4. Four-level condition binding

The bundle contract declares `condition_binding_levels = [PAPER, FIGURE, PANEL, SERIES]`. Observed across all 27 series × 6 slots:

| Slot | Profile scope | Status counts | Observed source levels |
|---|---|---|---:|
| `cycle_count` | figure | NOT_REPORTED 27 | none 27 |
| `current_density` | panel | NOT_REPORTED 27 | none 27 |
| `electrolyte_concentration` | paper | REPORTED 13, CONFLICTING_EVIDENCE 14 | PAPER 27 |
| `temperature` | paper | NOT_REPORTED 7, CONFLICTING 18, EXPLICIT_ABSENT 1, REPORTED 1 | none 7, PAPER 19, FIGURE 1 |
| `voltage_window` | figure | NOT_REPORTED 27 | none 27 |
| `series_condition` | series | NOT_REPORTED 27 | none 27 |

Source-level totals: **none 115, PAPER 46, FIGURE 1, PANEL 0, SERIES 0**. The four-level mechanism is declared and the rule engine is deterministic, but on this pilot it is effectively paper-level only, and 115/162 instances are unresolved. Two concrete binding-quality problems were observed:

- `electrolyte_concentration` is `CONFLICTING_EVIDENCE` because the paper-level context contains both `2 M` (×3) and `0.2 M` (×1) - the CE half-cell's electrolyte concentration cannot be disambiguated from the paper context.
- `temperature` is `CONFLICTING_EVIDENCE` (18 series) from unrelated text values (`60 °C`, `65 °C`, `80 °C`, `1 K`) - synthesis temperatures are being attached to the CE measurement.

## 5. `causal_ready_bundle.json`

Produced for all 5 papers (including the fully skipped one, with 0 panels). Totals: **16 panels, 27 series, 2,589 points, 18 missing curves**. Every panel is `NOT_READY_UNRESOLVED_CONDITIONS`; no panel has a confirmed contrast variable (`contrast_variables` empty everywhere), and no shared control was established (only `{}` shared-control maps). Curve status: `AVAILABLE` 9, `CANONICAL_POINTS_FILE_MISSING` 7, `NO_POINTS_FOR_SERIES` 4.

## 6. Fix targets

1. **Caption normalization before regex matching**: fold ligatures (`ﬃ`→`ffi`, `ﬁ`→`fi`, `ﬂ`→`fl`) and normalize whitespace. Without this, AZIB-CE-01 is silently out of scope.
2. **Morphological tolerance**: `Coulombic efficiencies` (plural) must match the CE pattern; currently AZIB-CE-03's true CE figure is skipped while a non-CE figure is selected.
3. **Figure scoring should prefer x-axis "cycle" evidence** when several figures match, instead of first-match selection.
4. **Trace identity and Y calibration**: CE marker/line plots end as `PLOT_REGION_GEOMETRY_ONLY` or `PLOT_REGION_UNRESOLVED`; Y calibration was 0/13 even where X was calibrated. This is the main blocker for usable CE curves.
5. **Condition scope**: paper-level slots attach unrelated synthesis values (temperature, 0.2 M electrolyte) to the CE series; slots need measurement-context disambiguation. PANEL- and SERIES-level binding was never exercised.
6. **MAX_PATH robustness** in the task-profile overlay staging (use `\\?\` long-path prefixes or shorter overlay directory names), otherwise 2/5 real papers fail on this host.
7. **Canonical points files**: 18/27 series have no points; the export should distinguish "extraction produced no trace" from "file missing" in the bundle summary.

## 7. Limitations

- One official run over 5 papers, OCR on, 1 worker; OCR runs on CPU with the external RapidOCR 3.10 stack.
- The CE figures are raster artwork; curve-level verification was text-based (captions/body text), not visual.
- AZIB-CE-01 was never digitized, so its downstream quality cannot be assessed.
- The first attempt (long path) is reported only as the source of the MAX_PATH finding; all quality numbers come from the official short-root run.

## 8. Integrity

- No project source, test or config file was modified. The corpus and preprocessed packages were read-only; no PDF, full text or screenshot is committed.
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
