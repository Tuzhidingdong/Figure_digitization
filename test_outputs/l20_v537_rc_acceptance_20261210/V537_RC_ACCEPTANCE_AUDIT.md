# L20 - V5.3.7 RC (PR #79) end-to-end retest and field-level causal audit

**Locked version**: PR #79 `feat/v5.3.7-rc-axis-geometry-and-rescue-20261209` @ `0a276907ef29808ad439161db61a4dde656286ca` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr79_v537_acceptance_20261210` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L17/L18. All 5 PDF SHA256 values match the L7 lock (same digests as the L18 evidence).

**Run** (exit 0, 5/5 papers `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l20_20261210\output\v537_rc_acceptance_20261210\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 124 characters; `MAX_PATH` zero regression. Elapsed 441.6 s, peak RSS 836.9 MiB, temp peak 6.6 MB. Algorithm fingerprint `a2586583...`, profile fingerprint `f09b3184...`.

---

## 1. T35 / T36 effect assessment (L14 -> L17 -> L18 -> L20, same input)

| Metric | L14 | L17 | L18 | L20 |
|---|---:|---:|---:|---:|
| Panels retained in causal bundle | 30 | 14 | 13 | 13 |
| Series in bundle | 133 | 39 | 36 | 36 |
| Points in bundle | 12118 | 3464 | 2975 | 2975 |
| Series with physical (x, y) | 14 | 1 | 0 | 1 |
| Flagged physical series | 9 | 1 | 0 | 1 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 | 104 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 | 54 |
|   REPORTED | 159 | 46 | 50 | 50 |
| Panels with calibrated curve points | 4 | 1 | 0 | 1 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 | 0 |
| Panels with CONFLICTING_CONDITION_EVIDENCE | 26 | 5 | 4 | 4 |
| Panels with CURVES_MISSING_OR_UNCALIBRATED | 26 | 13 | 13 | 12 |

### The three L19-locked CE panels: calibration status

| Panel | Missing axis in L18 | L18 series (x,y) status | L20 series (x,y) status | L20 outcome |
|---|---|---|---|---|
| CEJ `P5_01/auto-frame-02` | X | 4 y-only, 2 none | 4 y-only, 2 none | **not fixed** - X strip is now full width `[0,278,760,348]` with 20 px white padding, but OCR returns only `à` (0.581); no numeric X token |
| AENM `P7_04/auto-frame-05` | Y | 2 x-only, 1 none | **2 both**, 1 none | **fixed** - T35 expanded the crop left to source x=40, Y consensus selected 4 anchors (98/96/92/90) |
| ACSAMI `P6_05/auto-frame-01` | Y | 4 x-only, 1 none | 1 both, 3 y-only, 1 none | **partially fixed** - Y strip widened 26 -> 68 px with white padding, 4 series rescued to Y; but X calibration dropped from 4 series to 1 |
| ACSAMI `P6_05/auto-frame-02` | X and Y | 11 none | 11 none | **not fixed** - strips widened (Y 130 -> 498 px, X 50 -> 1256 px), OCR finds the numbers, but X now reports `AMBIGUOUS_SLOPE_SCALE_COMPETITION` and Y `NO_ROBUST_LINEAR_CONSENSUS` (two scales per axis) |

### T35 - panel geometry

- AENM: panel crop `[108,210,379,530]` -> `[40,210,397,530]` (width 271 -> 357); `plot_box` `[32,46,231,274]` -> `[100,46,299,274]`. This is the fix that lets the Y tick labels (source x~102) enter the crop.
- CEJ: panel crop widened `[0,16,648,364]` -> `[0,16,760,364]`, but `plot_box` stayed `[38,50,348,298]` while the bottom axis runs to x=647. The X rescue strip follows `plot_box`, so it still cannot reach the 500/1000 labels.
- ACSAMI `auto-frame-01` and `-02`: crop and plot box unchanged.

### T36 - axis rescue

- X strip now extends to the panel image width and uses 20 px white padding (CEJ `[0,278,760,348]`, ACSAMI `[0,587,1256,715]`).
- Y strip widened (ACSAMI frame-01 `[0,21,26,258]` -> `[0,21,68,258]`; frame-02 `[0,8,130,657]` -> `[0,8,498,657]`).
- ACSAMI frame-01: `CALIBRATION_RESCUED`, new Y ticks 4; consensus kept the `12/9/6/3` anchors and dropped the outlier `120` as `NON_MONOTONIC_OR_NONLINEAR_OUTLIER`.
- ACSAMI frame-02: the new `AMBIGUOUS_SLOPE_SCALE_COMPETITION` status explicitly names the two-scale X ambiguity instead of a generic failure - better diagnosis, still fail-closed, no calibration.
- **First `READY_FOR_CAUSAL_REVIEW` panel: still 0.**

---

## 2. Physical (x, y) sanity scan

**1 of 36 series** has a point with numeric physical x and y (L14 14, L17 1, L18 0).

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...unassigned_auto_chromatic_01` | 178 | 1221 | 1806 | 94.69 | 97.22 | 0.904 | `X_NOT_MONOTONIC` |

- This is AENM `auto-frame-05`: 178 points, x 1221.0-1806.2, y 94.69-97.22 (%), a plausible CE range, but x is non-monotonic (90.4% of steps non-decreasing, 70.1% strictly increasing) -> `X_NOT_MONOTONIC`.
- The CEJ CE panel keeps Y calibration (anchors 25/50/75/100) but still has **no X calibration**; ACSAMI `auto-frame-02` has neither X nor Y.
- No negative y, no y above 105%/1.05, and no `OUT_OF_PROFILE_Y_BOUNDS` flag in this run.

---

## 3. Bound-condition audit

All 104 non-`NOT_REPORTED` rows (20 distinct): **REPORTED 50, CONFLICTING_EVIDENCE 54**. Counts are identical to L18.

| AZIB | panel | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-05 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-07 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | cell_configuration | REPORTED | Zn\|\|Cu | - | PANEL | Zn\|\|Cu | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | cell_configuration | REPORTED | Zn//Cu | - | FIGURE | Zn//Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | current_density | REPORTED | 1 | mA cm-2 | FIGURE | 1 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-04 | auto-frame-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 5 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-01 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 5 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 11 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-02 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 11 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 11 | **UNBOUND_CONFLICT** |
| AZIB-CE-05 | 1 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 2 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 2 | **CORRECT_PLAUSIBLE** |

**Verdict totals**: CORRECT_PLAUSIBLE=12, UNBOUND_CONFLICT=8.

- All 50 REPORTED rows are plausible (value in the span, unit matches the slot).
- 54 conflicts remain: AENM `cell_configuration` (`Zn-P||Cu`, 6 rows) and ACSAMI `areal_capacity` / `current_density` / `cell_configuration` (48 rows).
- No temperature row and no `room temperature -> EXPLICIT_ABSENT` row in this run.

---

## 4. Panel readiness (13 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE | 6 | 1 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 12 | 0 |
| AZIB-CE-03 | auto-01 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | auto-02 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 2 | 0 |
| AZIB-CE-05 | 1 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **0 / 13** (L14 0/30, L17 0/14, L18 0/13).
- Reasons: CONFLICTING_CONDITION_EVIDENCE=4, CURVES_MISSING_OR_UNCALIBRATED=12, NO_REPORTED_CONDITIONS=5.
- Every profile slot is `required: false`; the blockers are uncalibrated curves (12 panels) and conflicting conditions (4 panels). Even the one dual-calibrated AENM panel stays blocked by `CONFLICTING_CONDITION_EVIDENCE`.

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - 3 series, the only dual-calibrated CE series (178 points, y 94.69-97.22%).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - 6 series, the true CE panel, Y calibrated, no X.

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings are truncated and `condition_contexts` is dropped. No PDF, full text or screenshot.

---

## 6. Final quality verdict

**PARTIAL AXIS RESCUE, NO READY PANEL - NOT CAUSALLY USABLE.**

1. **T35 fixed AENM**: its Y axis now calibrates and the panel has a plausible CE series (94.7-97.2%), though the x trace is non-monotonic and the panel is blocked by condition conflicts.
2. **T35 did not fix CEJ**: the crop widened but `plot_box` right edge stayed 348 while the axis runs to 647, so the X strip still misses the 500/1000 ticks.
3. **T36 partially fixed ACSAMI frame-01 Y** (4 series rescued) but **regressed its X calibration** (4 series -> 1), and `auto-frame-02` remains unresolved: the numbers are read, yet two scales per axis keep the consensus ambiguous (`AMBIGUOUS_SLOPE_SCALE_COMPETITION` for X).
4. **0/13 panels are READY**; no first `READY_FOR_CAUSAL_REVIEW` panel yet. Remaining blockers: 12 panels with uncalibrated curves, 4 with conflicting conditions, 54 condition conflicts overall.

Recommended next steps: correct `plot_box` for CEJ (right edge -> real axis end) and ACSAMI frame-01 (inner spine), resolve multi-scale candidate clustering in `_robust_monotonic_subset`, and add a regression that a CE panel with Y calibration must also yield X anchors before it can reach READY.

