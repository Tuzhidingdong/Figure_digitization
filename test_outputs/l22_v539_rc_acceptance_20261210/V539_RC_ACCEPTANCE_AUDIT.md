# L22 - V5.3.9 RC (PR #89) end-to-end acceptance retest and field-level causal audit

**Locked version**: PR #89 `feat/v5.3.9-rc-full-ce-coverage-20261210` @ `5652a74e432f439f55e55c64f37368e4d689d324` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr89_v539_acceptance_20261210` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L17-L21. All 5 PDF SHA256 values match the L7 lock (same digests as the previous evidence).

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l22_20261210\output\v539_rc_acceptance_20261210\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 124 characters; long-path run completed with no regression. Elapsed 417.9 s, peak RSS 709.1 MiB. Algorithm fingerprint `42eeaeb8...`, profile fingerprint `9a4dd435...`.

---

## 1. T43 / T44-clean / T45 effect assessment (same 5 papers, same input)

| Metric | L14 | L17 | L18 | L20 | L21 | L22 |
|---|---:|---:|---:|---:|---:|---:|
| Panels retained | 30 | 14 | 13 | 13 | 13 | 13 |
| Series | 133 | 39 | 36 | 36 | 38 | 42 |
| Points | 12118 | 3464 | 2975 | 2975 | 2762 | 2879 |
| Series with physical (x, y) | 14 | 1 | 0 | 1 | 8 | 6 |
| Flagged physical series | 9 | 1 | 0 | 1 | 2 | 0 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 | 104 | 108 | 112 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 | 54 | 54 | 54 |
|   REPORTED | 159 | 46 | 50 | 50 | 54 | 58 |
| Panels with calibrated curves | 4 | 1 | 0 | 1 | 2 | 2 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 | 0 | 2 | 2 |
| Panels with condition conflict | 26 | 5 | 4 | 4 | 2 | 2 |
| Panels with uncalibrated curves | 26 | 13 | 13 | 12 | 11 | 11 |
| Panels with no reported conditions | 4 | 5 | 5 | 5 | 5 | 5 |

### T43 - expected-X bounds and quarantine

- **PASS on purity.** The two impossible CEJ series from L21 (`TR03` x -68..-12 and a marker at x = -80) are no longer in the bundle: CEJ `auto-frame-02` now has 6 series (5 dual-calibrated + 1 overlap marker) instead of 8.
- Flagged physical series: L21 `2` (both `NEGATIVE_X`) -> L22 **0**. All 6 physical series are within bounds.

### T44-clean - fallback-only subplot split, 1 px axis, short frame

- **PARTIAL.** Chem. Commun. `MAIN_FIG_P3_04/auto-01` now resolves a frame: `PROVISIONAL_PLOT_BOX` `[68,80,306,214]` via `RELAXED_200_THRESHOLD_FALLBACK` (L21: `NO_UNAMBIGUOUS_RECTANGULAR_FRAME`).
- Chem. Commun. now exports 8 series / 117 points (L21: 4 / 0), with 2 series X-calibrated; none are fully (x, y) calibrated yet.
- Nano Letters `P20_05` still returns multiple relaxed frames (0 points), and Chem. Commun. `P3_05/auto-03` still has no unambiguous frame.

### T45 - dual-scale main-axis disambiguation and OCR clue subclause binding

- **PARTIAL.** ACSAMI `P6_05/auto-frame-02` now has 9 X-calibrated series (L21: 0), so the two-scale X main axis was disambiguated. Y remains unresolved for all of them (`(CALIBRATED_NUMERIC, None): 9`).
- Chem. Commun. `auto-01` now carries `electrolyte_concentration = 1 M` and `additive_concentration = 12.5 mM` on 6 series each (L21: 2 each), consistent with the OCR clue subclause binding finding more series.
- No new binding value or unit mismatch appears: the 20 distinct binding rows keep the same values as L21; only their series counts grow.

### Coverage and purity (the requested quantitative check)

- **Purity**: 6/6 physical series carry no geometric flag (L21: 6/8), but only **2/6 have CE-plausible y** (>= 90%); the other 4 are low-CE fragments.
- **Coverage**: 6/42 series have both numeric coordinates (14%); 24/42 series have at least one calibrated axis (57%; L21 14/38 = 37%).
- **Paper coverage**: 2 of 5 papers contribute a physical series (AENM 1, CEJ 5); Nano Letters, ACSAMI and Chem. Commun. still contribute 0 physical points.
- **Panels**: 2/13 READY (`AZIB-CE-01/auto-frame-05`, `AZIB-CE-02/auto-frame-02`), unchanged from L21.

---

## 2. Physical (x, y) sanity scan

**6 of 40 series** carry numeric physical x and y (L14 14, L17 1, L18 0, L20 1, L21 8), **0 flagged**.

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...5_unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR01` | 583 | 94.38 | 1275 | 94.47 | 96.44 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR02` | 47 | 757 | 883.5 | 75.49 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR07` | 10 | 990 | 1042 | 63.64 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR08` | 9 | 357.4 | 393.6 | 26.88 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR09` | 9 | 530.1 | 574.3 | 24.11 | 27.67 | 1.000 | OK |

- All 6 lie inside the 0-105% CE range; the CEJ main track (x ~94-1275, y ~94-96%) and the AENM track are CE-plausible.
- No negative x, no negative y, no constant-y and no non-monotonic x among the physical series.
- **CE-plausibility caveat**: 4 of the 6 have `y_max < 80%` (CEJ `TR02/TR07/TR08/TR09`, 75 points, y 24-79%), which is implausible for Coulombic efficiency and suggests non-CE fragments mapped through the panel calibration. Only the CEJ main track (583 points, y 94.5-96.4%) and the AENM track (71 points, y 94.7-97.2%) are CE-plausible.
- ACSAMI frame-02 has X but no Y; Chem. Commun. has X on 2 series but no Y.

---

## 3. Bound-condition audit

All 112 non-`NOT_REPORTED` rows (20 distinct): **REPORTED 58, CONFLICTING_EVIDENCE 54**.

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
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 6 | **CORRECT_PLAUSIBLE** |

**Verdict totals**: CORRECT_PLAUSIBLE=12, UNBOUND_CONFLICT=8.

- All 58 REPORTED rows are plausible (value in span, unit matches slot).
- 54 conflicts remain: AENM `cell_configuration` (`Zn-P||Cu`, 6 rows) and ACSAMI `areal_capacity` / `current_density` / `cell_configuration` (48 rows).
- No temperature row and no `room temperature -> EXPLICIT_ABSENT` row.

---

## 4. Panel readiness (13 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | READY_FOR_CAUSAL_REVIEW | - | 6 | 1 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | READY_FOR_CAUSAL_REVIEW | - | 12 | 5 |
| AZIB-CE-03 | auto-01 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | auto-02 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 10 | 0 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **2 / 13**, same as L21 (L14-L20: 0).
- Reasons: CONFLICTING_CONDITION_EVIDENCE=2, CURVES_MISSING_OR_UNCALIBRATED=11, NO_REPORTED_CONDITIONS=5.
- No new READY panel: the two READY panels are the same AENM and CEJ CE panels as L21.

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - READY, 3 series, 2 dual-calibrated CE series (71 points, y 94.73-97.22%).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - READY, 6 series, 5 dual-calibrated (main track x 94.4-1275.1, y 94.47-96.44%).

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings truncated and `condition_contexts` dropped. No PDF, full text or screenshot.

---

## 6. Final quality verdict

**COVERAGE AND PURITY IMPROVED, STILL NOT CAUSALLY USABLE FOR 3/5 PAPERS.**

1. **T43 works**: no negative-X series remains; 0/6 physical series carry a geometric flag. However only 2/6 have CE-plausible y (>= 90%) - the other 4 are low-y fragments in the CEJ panel.
2. **T44-clean works partially**: Chem. Commun. moved from 0 to 117 points via the 200-threshold fallback, but Nano Letters and `P3_05` still fail frame detection.
3. **T45 works partially**: ACSAMI frame-02 now has X calibration on 9 series, but Y is still missing; dual-scale Y consensus remains unresolved.
4. **No new READY panel**: 2/13 READY, the same AENM and CEJ panels as L21. The other three papers still yield no causally ready panel.
5. Remaining defects: 54 conflicting condition bindings; 11 panels with uncalibrated curves; 5 with no reported conditions; CC `P3_05` and NL `P20_05` frames unresolved.

