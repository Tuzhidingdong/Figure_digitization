# L17 - V5.3.5 RC (PR #73) end-to-end retest and field-level causal audit

**Locked version**: PR #73 `feat/v5.3.5-rc-clean-ce-20261209` @ `9a8e6f5a7f386cbea49cbadb3a5c59025bc6e131` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr73_v535_acceptance_20261209` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps` (RapidOCR 3.10 + onnxruntime, outside the repository).

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` (the same 5-paper upstream preprocessing package used by L9-L15). All 5 PDF SHA256 values match the L7 lock:

| Paper | PDF | SHA256 (L7 = actual) |
|---|---|---|
| AZIB-CE-01 | `10_1002_aenm_202303971.pdf` | `9bd016d24da16afd30da2c78fc396899fe8ca4db50c8a852bd73332baf292852` |
| AZIB-CE-02 | `10_1016_j_cej_2024_154795.pdf` | `c6f65c6f426b83ba74da040f8e30b002eac5f4a7b80d971bdcc8142f67d63a60` |
| AZIB-CE-03 | `10_1021_acs_nanolett_2c02514.pdf` | `2ccb4c5a09ab8b8ae8af7dbeeda9f4d411008676153b8fcfedbff8f009ed2238` |
| AZIB-CE-04 | `10_1021_acsami_4c15737.pdf` | `02716aea4c260122b2347bc9c02e8393aa3853875170585cd59267966f1f9c6f` |
| AZIB-CE-05 | `10_1039_d3cc03147k.pdf` | `0cc64f8719976cd3e7849f1a66fbdf7126dfaa6928518626521509928905741d` |

**Run** (exit 0, 5/5 papers `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l17_20261209\output\v535_rc_acceptance_20261209\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length is 124 characters; the run completed with `MAX_PATH` zero regression (`completed_with_review=5`, `failed=0`, 685.5 s, peak RSS 1,426.3 MiB).

---

## 1. T27-T30 effect quantification (L14 / PR #67 vs L17 / PR #73, same input)

| Metric | L14 (PR #67) | L17 (PR #73) | Delta |
|---|---:|---:|---:|
| Panels detected by segmentation (panel_layout) | 30 | 30 | +0 |
| Panels retained in causal bundle | 30 | 14 | -16 |
| Series in bundle | 133 | 39 | -94 |
| Points in bundle | 12118 | 3464 | -8654 |
| Series with physical (x, y) | 14 | 1 | -13 |
| Flagged physical series | 9 | 1 | -8 |
| Non-NOT_REPORTED condition rows | 396 | 112 | -284 |
|   of which CONFLICTING_EVIDENCE | 237 | 66 | -171 |
|   of which REPORTED | 159 | 46 | -113 |
| Panels with calibrated curve points | 4 | 1 | -3 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | +0 |
| Panels with CONFLICTING_CONDITION_EVIDENCE | 26 | 5 | -21 |
| Panels with CURVES_MISSING_OR_UNCALIBRATED | 26 | 13 | -13 |
| Panels with REQUIRED_CONDITION_NOT_REPORTED | 21 | 0 | -21 |
| Panels with NO_REPORTED_CONDITIONS | 4 | 5 | +1 |

### T28 - scope ceiling, CE profile and sanity guards

- `temperature = 65 °C` (2 distinct bindings, 18 series) is **gone**; it was the confirmed process-temperature misbinding in L15.
- All paper-level `cycle_count` conflicts (L14: 131 binding rows) are **gone** - no `cycle_count` row remains.
- New slots now bind: `cell_configuration` (40 rows; `Zn||Cu`, `Zn//Cu` reported in 3 panels) and `additive_concentration` (2 rows, 12.5 mM). An `ambient_temperature_reported` slot exists in the profile but is unbound here.
- Every slot in `example_azib_ce.yaml` is now `required: false` (L14: `electrolyte_concentration` was the only required slot), so the electrolyte lock is already removed in V5.3.5.
- Condition conflicts fell 237 -> 66 (-72%), and panels carrying a conflict reason fell 26 -> 5.

### T30 - panel OCR rescue and sibling filtering

| Paper | Panels detected | Retained | Skipped | Retained panels with CE-like OCR text | Skipped panels with CE-like OCR text |
|---|---:|---:|---:|---:|---:|
| AZIB-CE-01 | 12 | 3 | 9 | 2 | 0 |
| AZIB-CE-02 | 7 | 1 | 6 | 1 | 0 |
| AZIB-CE-03 | 4 | 4 | 0 | 2 | 0 |
| AZIB-CE-04 | 2 | 2 | 0 | 2 | 0 |
| AZIB-CE-05 | 5 | 4 | 1 | 1 | 0 |

- 16 of 30 panels were filtered as non-target siblings. **No skipped panel has CE-like OCR text**, so no CE-labelled panel was discarded by the sibling rule in these 5 papers.
- CEJ: 7 frames detected, only `auto-frame-02` (label B, top-left) retained; its OCR text literally contains `Coulombic efficiency (%)` plus `%`. The 6 skipped frames are capacity, overpotential and operating-time panels. This is a correct T30 outcome.
- AENM: 3 of 12 retained. Frames 05 and 07 carry `average CE: 99.7 %` / `average CE: 97.8 %`; **frame 12 is a false retention** - it matched only `x_axis_patterns` (`Cycle number`) with no CE y-axis or % evidence, and its OCR text shows +-0.5-scale values with `50 mA cm-2`, not CE. It is the only panel in the whole run that produces a physically calibrated series, and that series has negative y (see section 2).
- Nano Letters and Chem. Commun. also retain whole-figure panels with no OCR text; those produce zero points and are harmless but add noise.

### T29 - axis guards and frame-hugging rejection

- No `FRAME_HUGGING_HORIZONTAL_LINE` rejection is recorded anywhere in the 5-paper output (searched case-insensitively), so the new frame guard did not fire on this corpus and its positive effect cannot be quantified from this run.
- The axis consensus hardening is exercised by the retained CEJ panel, but that panel still exports no calibrated series (x/y null on all 6 series), so no numeric x/y improvement is visible there.

### T27

- No commit in `4d180cf..9a8e6f5` is labelled T27; it is not part of this RC diff range, so no isolated T27 delta can be measured against L14.

---

## 2. Physical (x, y) sanity scan

Only series with numeric physical `x` and `y` are counted. **1 of 39 series** qualifies in L17 (L14: 14 of 133).

| AZIB | panel_id | series_id (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-12 | `...unassigned_auto_chromatic_01` | 489 | 846.6 | 1.001e+04 | -0.1237 | 0.1495 | 0.99 | `NEGATIVE_Y` |

- The single physical series is `AZIB-CE-01/auto-frame-12` (489 points, x 846.6-10,009.3 monotonic, y -0.1237..0.1495 in fraction scale). It is **ANOMALOUS** (`NEGATIVE_Y`) and, per section 1, comes from a panel whose OCR text shows a potential plot rather than CE. Its x span (846-10,009) is also far beyond a typical cycle range and is more consistent with time/sweep pixels than cycle number.
- Every other paper (AZIB-CE-02..05) has **zero** physical x/y series in L17. CEJ's true CE panel (`auto-frame-02`) has 207 points but all x/y are null.
- No `Y_ABOVE_105`/`Y_ABOVE_1.05` series exists; the only flag is the negative-y one above.

---

## 3. Bound-condition audit

All 112 non-`NOT_REPORTED` rows (23 distinct after grouping per-series repeats): **REPORTED 46, CONFLICTING_EVIDENCE 66**.

| AZIB | panel | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-05 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-07 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-12 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-12 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-12 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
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

**Verdict totals**: CORRECT_PLAUSIBLE=11, UNBOUND_CONFLICT=12.

- No `temperature = 65 °C` binding remains (fixed by T28); no `room temperature -> EXPLICIT_ABSENT` row exists.
- All 46 REPORTED rows are plausible: the value is present in the span and the unit matches the slot (`mAh cm-2`, `mA cm-2`, `M`, `mM`, or a `Zn||Cu` / `Zn//Cu` cell configuration).
- The 66 conflict rows carry `value=None`; they are concentrated in AENM and ACSAMI on `current_density`, `areal_capacity` and `cell_configuration`, i.e. figure-level values with multiple competing numbers.

---

## 4. Panel readiness (14 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-01 | auto-frame-12 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE | 3 | 1 |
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

- `READY_FOR_CAUSAL_REVIEW`: **0 / 14** (L14: 0 / 30).
- Readiness reasons: CONFLICTING_CONDITION_EVIDENCE=5, CURVES_MISSING_OR_UNCALIBRATED=13, NO_REPORTED_CONDITIONS=5.
- The `electrolyte_concentration` lock no longer exists in the V5.3.5 profile (all slots `required: false`), so the L15 counterfactual is already applied; still 0 panels are ready because 13 carry `CURVES_MISSING_OR_UNCALIBRATED` and 5 carry `CONFLICTING_CONDITION_EVIDENCE` (the groups overlap).
- Only one panel (`AZIB-CE-01/auto-frame-12`) has a calibrated curve, and it is the anomalous non-CE series above.

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json` contains one real panel per paper:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-12` - 3 series, 489 physical points on 1 series.
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - 6 series, the true CE panel (`Coulombic efficiency (%)`), 207 points (all uncalibrated).

Each sample keeps the full panel structure, all bound conditions, `shared_controls`, `contrast_variables`, and the first/last 5 real (x, y) points per curve. Long strings are truncated and `condition_contexts` (full paper text) is dropped; no PDF, full text or screenshot is included.

---

## 6. Final quality verdict

**IMPROVED PRECISION, STILL NOT CAUSALLY USABLE.**

What T28-T30 fixed:

1. The 65 °C synthesis-temperature misbinding and all paper-level cycle-count conflicts are gone.
2. T30 removed 16 non-CE sibling panels without discarding a single panel that had CE-like OCR text; the CEJ CE panel is now correctly isolated.
3. All profile slots are optional, so the electrolyte required-slot lock no longer masks the real blockers.

What still blocks causal use:

1. **Physical values**: 1 of 39 series has physical (x, y), and that one is a false-positive non-CE panel with negative y. Four of five papers have no physical CE curve at all - the true CEJ CE panel exports no calibrated x/y.
2. **Condition binding**: 66 conflicts remain (59% of non-NOT_REPORTED rows), concentrated in AENM/ACSAMI figure-level current-density, areal-capacity and cell-configuration slots.
3. **Readiness**: 0 of 14 panels are READY; only one panel has a calibrated curve and it is the anomalous one.
4. **Panel precision**: AENM frame 12 is retained on an x-axis-only match (`Cycle number`) with no CE y-axis evidence, which is the same class of false positive that should be guarded.

Recommended next fixes: require CE-specific evidence (y-axis or caption include, not just `Cycle number`) for sibling retention; reject tracks whose physical y is negative for a CE target; and resolve x/y calibration on the true CE panels before exporting them as causal bundles.

