# L18 - V5.3.6 RC (PR #76) end-to-end retest and field-level causal audit

**Locked version**: PR #76 `feat/v5.3.6-rc-ce-calibration-20261209` @ `2875e3c314ebc79606d00079ad49aab60b945284` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr76_v536_acceptance_20261209` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L17. All 5 PDF SHA256 values match the L7 lock:

| Paper | PDF | SHA256 (L7 = actual) |
|---|---|---|
| AZIB-CE-01 | `10_1002_aenm_202303971.pdf` | `9bd016d24da16afd30da2c78fc396899fe8ca4db50c8a852bd73332baf292852` |
| AZIB-CE-02 | `10_1016_j_cej_2024_154795.pdf` | `c6f65c6f426b83ba74da040f8e30b002eac5f4a7b80d971bdcc8142f67d63a60` |
| AZIB-CE-03 | `10_1021_acs_nanolett_2c02514.pdf` | `2ccb4c5a09ab8b8ae8af7dbeeda9f4d411008676153b8fcfedbff8f009ed2238` |
| AZIB-CE-04 | `10_1021_acsami_4c15737.pdf` | `02716aea4c260122b2347bc9c02e8393aa3853875170585cd59267966f1f9c6f` |
| AZIB-CE-05 | `10_1039_d3cc03147k.pdf` | `0cc64f8719976cd3e7849f1a66fbdf7126dfaa6928518626521509928905741d` |

**Run** (exit 0, 5/5 papers `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l18_20261209\output\v536_rc_acceptance_20261209\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 124 characters; `MAX_PATH` zero regression. Elapsed 589.3 s, peak RSS 1,575.3 MiB, temp peak 6.6 MB. Algorithm fingerprint `58b15bab...`, profile fingerprint `f09b3184...`.

---

## 1. T32 / T33 effect assessment (L14 -> L17 -> L18, same input)

| Metric | L14 (PR #67) | L17 (PR #73) | L18 (PR #76) |
|---|---:|---:|---:|
| Panels detected by segmentation | 30 | 30 | 30 |
| Panels retained in causal bundle | 30 | 14 | 13 |
| Series in bundle | 133 | 39 | 36 |
| Points in bundle | 12118 | 3464 | 2975 |
| Series with physical (x, y) | 14 | 1 | 0 |
| Flagged physical series | 9 | 1 | 0 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 |
|   REPORTED | 159 | 46 | 50 |
| Panels with calibrated curve points | 4 | 1 | 0 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 |
| Panels with CONFLICTING_CONDITION_EVIDENCE | 26 | 5 | 4 |
| Panels with CURVES_MISSING_OR_UNCALIBRATED | 26 | 13 | 13 |
| Panels with NO_REPORTED_CONDITIONS | 4 | 5 | 5 |

### T32 - X padding / merged tick split, primary target filter, Y range guard

- **Primary target filter: WORKS.** `require_primary_target_match: true` now rejects the AENM `auto-frame-12` panel that L17 retained on an x-axis-only (`Cycle number`) match. AENM drops from 3 to 2 panels and every retained auto-frame panel now has CE-specific OCR evidence (`Coulombic efficiency`, `CE` or `%`).
- **Merged tick splitter: DID NOT FIRE.** No split evidence (`split_from_text`) appears anywhere in the 5-paper output.
- **X calibration: NOT UNLOCKED.** 6 series are x-only calibrated (same as L17), 4 are y-only (same CEJ CE panel as L17), 2 report both calibration objects but no point carries both numeric x and y, and 24 are uncalibrated. 0 series have a point with both numeric x and y.
- **Y range guard: NOT OBSERVED.** `expected_y_range` is `[0, 110]`, but 0 `OUT_OF_PROFILE_Y_BOUNDS` flags and 0 `CURVES_OUT_OF_PROFILE_Y_BOUNDS` readiness reasons appear. The previously negative-y AENM series was removed by the target filter before the guard could fire, so the guard is not independently exercised by this run.

### T33 - letterless subplot clause binding and X band widening

- No caption-sourced evidence appears in the retained panels: the CEJ CE panel evidence is 100% `source=panel_ocr`, `matched_panel_labels=[]`, and no clause field is present. The clause injection did not visibly change this panel.
- X band widening cannot be measured positively: no new X anchors or X calibrations appear relative to L17.
- **First `READY_FOR_CAUSAL_REVIEW` panel: still 0.** 13 panels remain `NOT_READY` (13 reasons `CURVES_MISSING_OR_UNCALIBRATED`, 4 `CONFLICTING_CONDITION_EVIDENCE`, 5 `NO_REPORTED_CONDITIONS`).

---

## 2. Physical (x, y) sanity scan

**0 of 36 series** carry a point with numeric physical x and y (L14: 14, L17: 1). No x_min/x_max or y_min/y_max table can be produced because no series has both coordinates.

| Calibration status combination (x, y) | L17 series | L18 series |
|---|---:|---:|
| x-only `CALIBRATED_NUMERIC` | 6 | 6 |
| y-only `CALIBRATED_NUMERIC` | 4 | 4 |
| both calibrated | 4 | 2 |
| neither | 25 | 24 |

- The CEJ CE panel still has a solid Y calibration (anchors 25/50/75/100 at pixels 233.5/171/107/44) but **no X calibration**, exactly as in L17 - so its CE curves remain unpaired (x, y).
- AENM `auto-frame-05` has X calibrated but no Y; ACSAMI `auto-frame-01` has 2 x-only series.
- No negative/over-range physical y remains simply because no physical y remains; the y range guard saw nothing.

---

## 3. Bound-condition audit

All 104 non-`NOT_REPORTED` rows (20 distinct): **REPORTED 50, CONFLICTING_EVIDENCE 54**.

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

- No `temperature` row remains, and no `room temperature -> EXPLICIT_ABSENT` row exists.
- AENM `current_density = 5 mA cm-2` is now REPORTED at PANEL level (L17: CONFLICTING_EVIDENCE) - a binding improvement.
- All 50 REPORTED rows are plausible (value inside the span, unit matching the slot).
- The 54 remaining conflicts are `cell_configuration` in AENM (6 rows, span `Zn-P||Cu`) and `areal_capacity` / `current_density` / `cell_configuration` in ACSAMI (48 rows).

---

## 4. Panel readiness (13 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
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

- `READY_FOR_CAUSAL_REVIEW`: **0 / 13** (L14 0/30, L17 0/14).
- Reasons: CONFLICTING_CONDITION_EVIDENCE=4, CURVES_MISSING_OR_UNCALIBRATED=13, NO_REPORTED_CONDITIONS=5.
- Every profile slot is `required: false`, so no required-slot lock masks the result; the blockers are uncalibrated curves (13 panels) and conflicting conditions (4 panels).

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - 3 series, X-only calibrated points (178 numeric x values).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - 6 series, the true CE panel, Y calibrated, no X.

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings are truncated and `condition_contexts` is dropped. No PDF, full text or screenshot.

---

## 6. Final quality verdict

**TARGET PRECISION IMPROVED, CALIBRATION STILL BLOCKED - NOT CAUSALLY USABLE.**

1. **T32 primary-target filter is effective**: the L17 AENM x-axis-only false retention is gone, and no retained auto-frame lacks CE evidence.
2. **No calibrated CE curve and no READY panel**: 0 of 36 series have a numeric (x, y) pair, the CEJ CE panel still has Y-only calibration, and 0 of 13 panels are ready. T32's merged-tick split and T33's X band widening produced no measurable X-axis gain on this corpus.
3. **Remaining condition defects**: 54 conflicts (52% of rows), all in AENM cell configuration and ACSAMI areal/current/cell configuration.
4. **Y guard not exercised**: 0 out-of-range Y flags; the anomalous series was removed earlier in the pipeline.

Recommended next fixes: make X tick extraction work on the CEJ CE panel (the Y axis already calibrates), scope the remaining AENM/ACSAMI figure-level conflicts, and add a regression that asserts a CE panel with Y calibration also produces X anchors before it can reach READY.

