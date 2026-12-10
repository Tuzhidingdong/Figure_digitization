# L23 - V5.3.10 RC (PR #92) end-to-end acceptance retest and field-level causal audit

**Locked version**: PR #92 `feat/v5.3.10-rc-full-ce-axis-and-split-20261210` @ `42d7ab4a68192f26315936f822adb5e373b98dc3` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr92_v5310_acceptance_20261210` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L14-L22. All 5 PDF SHA256 values match the L7 lock (same digests as the previous evidence).

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l23_20261210\output\v5310_rc_acceptance_20261210\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 125 characters; long-path run completed with no regression. Elapsed 389.3 s, peak RSS 416.6 MiB. Algorithm fingerprint `5e5fd761...`, profile fingerprint `9a4dd435...`.

---

## 1. T47 / T48 effect assessment (same 5 papers, same input)

| Metric | L14 | L17 | L18 | L20 | L21 | L22 | L23 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Panels retained | 30 | 14 | 13 | 13 | 13 | 13 | 13 |
| Series | 133 | 39 | 36 | 36 | 38 | 42 | 42 |
| Points | 12118 | 3464 | 2975 | 2975 | 2762 | 2879 | 2879 |
| Series with physical (x, y) | 14 | 1 | 0 | 1 | 8 | 6 | 13 |
| Flagged physical series | 9 | 1 | 0 | 1 | 2 | 0 | 1 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 | 104 | 108 | 112 | 100 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 | 54 | 54 | 54 | 42 |
|   REPORTED | 159 | 46 | 50 | 50 | 54 | 58 | 58 |
| Panels with calibrated curves | 4 | 1 | 0 | 1 | 2 | 2 | 4 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 | 0 | 2 | 2 | 3 |
| Panels with condition conflict | 26 | 5 | 4 | 4 | 2 | 2 | 2 |
| Panels with uncalibrated curves | 26 | 13 | 13 | 12 | 11 | 11 | 9 |
| Panels with no reported conditions | 4 | 5 | 5 | 5 | 5 | 5 | 5 |

### T47 - equivalent dual-Y fold, profile expected-range disambiguation, diagnostics

- **Dual-Y fold works**: Chem. Commun. now records `EQUIVALENT_DUAL_Y` / `DUAL_Y_COLLAPSED` and its `auto-01` panel reaches `READY_FOR_CAUSAL_REVIEW` with 3 calibrated series (113-point main track x 1.84-103.48, y 81.37-95.85%).
- **Profile expected-range disambiguation works**: ACSAMI `P6_05/auto-frame-02` `y_left` changed from `AMBIGUOUS_SLOPE_SCALE_COMPETITION` (L22) to `ROBUST_LINEAR_CONSENSUS_SELECTED` (5 anchors) with `disambiguation_reason=PROFILE_EXPECTED_RANGE_DISAMBIGUATION`. 4 series now carry physical (x, y).
- **Diagnostics persisted**: `PROFILE_EXPECTED_RANGE` appears 45 times in the ACSAMI output and `failed_panel_plot_frame_split` is now a per-panel field in `panel_layout.json`.

### T48 - graded edge coverage and greedy-NMS fallback split

- **Nano Letters still not split**: `failed_panel_plot_frame_split` is `null` for all 4 NL panels, the panel list is unchanged (auto-01 `[0,0,1336,611]`, auto-02 `[0,611,1336,977]`), and NL still exports 0 points. T48 did not break the multi-subplot mosaic for this paper.
- Chem. Commun. `P3_05` is now 5 panels (auto-01..05) and Chem. Commun. reaches its first READY panel, but the split panels themselves carry no calibrated curves.

### Remaining 3 papers

- **Chem. Commun. (AZIB-CE-05)**: breakthrough - `auto-01` is READY (3 calibrated series). Remaining panels are still uncalibrated.
- **ACSAMI (AZIB-CE-04)**: Y axis now calibrates on `auto-frame-02` (4 physical series), but the panel is not READY (condition conflict + no reported conditions) and one series has y up to 125.95% (`Y_ABOVE_120_SEVERE`).
- **Nano Letters (AZIB-CE-03)**: no change - 0 points, no split.

---

## 2. READY_FOR_CAUSAL_REVIEW panels (3)

| AZIB | panel | figure | reported slots | calibrated series | shared controls | contrast |
|---|---|---|---:|---:|---|---|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | 6 | 1 | areal_capacity, current_density | - |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | 12 | 5 | cell_configuration, electrolyte_concentration | - |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | 10 | 3 | additive_concentration, electrolyte_concentration | data_object_identity |

L14-L20: 0 READY; L21-L22: 2; L23: **3** (first READY panel for Chem. Commun.).

---

## 3. Physical (x, y) sanity scan

**13 of 42 series** carry numeric physical x and y (L14 14, L17 1, L18 0, L20 1, L21 8, L22 6), **1 flagged**.

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...5_unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR01` | 583 | 94.38 | 1275 | 94.47 | 96.44 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR02` | 47 | 757 | 883.5 | 75.49 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR07` | 10 | 990 | 1042 | 63.64 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR08` | 9 | 357.4 | 393.6 | 26.88 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR09` | 9 | 530.1 | 574.3 | 24.11 | 27.67 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_03` | 207 | 227.9 | 796.7 | 97.35 | 100.2 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_04` | 407 | 1192 | 1866 | 17.27 | 80.19 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_05` | 162 | 1319 | 1657 | 67.61 | 90.49 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_06` | 289 | 2308 | 3100 | 45.87 | 125.9 | 1.000 | `Y_ABOVE_105`, `Y_ABOVE_120_SEVERE` |
| AZIB-CE-05 | auto-01 | `...1_unassigned_auto_chromatic_01` | 113 | 1.841 | 103.5 | 81.37 | 95.84 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...er:marker-4a105ba10a5bf2e6ac1e` | 2 | 1.841 | 14.98 | 20.56 | 55.5 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...er:marker-549ff224cd4183e87408` | 2 | 1.841 | 14.91 | 8.119 | 76.13 | 1.000 | OK |

- **Flagged**: ACSAMI `auto-frame-02` branch-06 (289 points, x 2308.3-3099.8, y 45.87-125.95) - CE above 120% is unphysical; the profile Y range is 0-110.
- CE-plausibility caveat: CEJ still carries 4 low-y fragments (y 24-79%) beside the 583-point main track (94.47-96.44%), and Chem. Commun.'s two marker series have y 8-76%.
- AZIB-CE-03 still has no physical series.

---

## 4. Bound-condition audit

All 100 non-`NOT_REPORTED` rows (20 distinct): **REPORTED 58, CONFLICTING_EVIDENCE 42**.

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
| AZIB-CE-04 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 7 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-02 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 7 | **UNBOUND_CONFLICT** |
| AZIB-CE-04 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 7 | **UNBOUND_CONFLICT** |
| AZIB-CE-05 | 1 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 6 | **CORRECT_PLAUSIBLE** |

**Verdict totals**: CORRECT_PLAUSIBLE=12, UNBOUND_CONFLICT=8.

- All 58 REPORTED rows are plausible (value in span, unit matches slot).
- Conflicts fell from 54 (L22) to 42: ACSAMI 36 rows + AENM 6 rows. The ACSAMI current-density/areal/cell values are still figure-level multi-valued.
- No temperature row and no `room temperature -> EXPLICIT_ABSENT` row.

---

## 5. Panel readiness (13 panels)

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
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS | 0 | 4 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | READY_FOR_CAUSAL_REVIEW | - | 10 | 3 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **3 / 13** (L14-L20 0, L21-L22 2).
- Reasons: CONFLICTING_CONDITION_EVIDENCE=2, CURVES_MISSING_OR_UNCALIBRATED=9, NO_REPORTED_CONDITIONS=5.

---

## 6. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - READY, 3 series, 1 dual-calibrated CE series (71 points, y 94.73-97.22%).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - READY, 6 series, 5 dual-calibrated (main track 583 points, x 94.4-1275.1, y 94.47-96.44%).

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings truncated and `condition_contexts` dropped. No PDF, full text or screenshot.

---

## 7. Final quality verdict

**BEST RC SO FAR: 3/13 READY, 4/5 papers contribute calibrated series, but the CE bundle is still not clean enough for unrestricted causal use.**

1. **T47 is a real breakthrough**: equivalent dual-Y folding produced Chem. Commun.'s first READY panel, and profile expected-range disambiguation produced ACSAMI's first Y-calibrated series.
2. **T48 did not fix Nano Letters**: no split, 0 points, `failed_panel_plot_frame_split=null`.
3. **Purity gaps remain**: ACSAMI has a CE series above 120%; CEJ keeps 4 low-y fragments; CC marker series are 8-76% y. The READY gate accepts a panel when any one series calibrates.
4. **Condition conflicts** are down to 42 but not resolved (ACSAMI 36 + AENM 6).
5. Merge-to-main: this is the strongest candidate so far (3 READY across 3 papers, no crash, no fabrication), but I would still hold a *clean* sign-off until the >120% CE series and low-y fragments are rejected or quarantined.

