# L25 - V5.3.12 RC (PR #101) end-to-end acceptance retest and field-level causal audit

**Locked version**: PR #101 `feat/v5.3.12-rc-full-ce-ready-5of5-20261212` @ `57bee02f17a451cd7cfc7f60bf23ea55031f97e3` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr101_v5312_acceptance_20261212` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L14-L24. All 5 PDF SHA256 values match the L7 lock (same digests as the previous evidence).

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l25_20261212\output\v5312_rc_acceptance_20261212\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 125 characters; long-path run completed with no regression. Elapsed 422.9 s, peak RSS 592.7 MiB. Algorithm fingerprint `26d29389...`, profile fingerprint `cdffa09d...`.

---

## 1. T55 / T56 / T57 effect assessment (same 5 papers, same input)

| Metric | L14 | L18 | L21 | L22 | L23 | L24 | L25 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Panels retained | 30 | 13 | 13 | 13 | 13 | 15 | 15 |
| Series | 133 | 36 | 38 | 42 | 42 | 55 | 60 |
| Points | 12118 | 2975 | 2762 | 2879 | 2879 | 3117 | 3773 |
| Series with physical (x, y) | 14 | 0 | 8 | 6 | 13 | 15 | 18 |
| Flagged physical series | 9 | 0 | 2 | 0 | 1 | 0 | 0 |
| Condition rows (non NOT_REPORTED) | 396 | 104 | 108 | 112 | 100 | 107 | 161 |
|   CONFLICTING_EVIDENCE | 237 | 54 | 54 | 54 | 42 | 41 | 53 |
|   REPORTED | 159 | 50 | 54 | 58 | 58 | 66 | 108 |
| Panels with calibrated curves | 4 | 0 | 2 | 2 | 4 | 6 | 6 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 2 | 2 | 3 | 3 | 6 |
| Panels with condition conflict | 26 | 4 | 2 | 2 | 2 | 0 | 0 |
| Panels with uncalibrated curves | 26 | 13 | 11 | 11 | 9 | 9 | 9 |
| Panels with no reported conditions | 4 | 5 | 5 | 5 | 5 | 6 | 0 |

### T55 - optional multi-value condition evidence counts for readiness

- `READY_FOR_CAUSAL_REVIEW` rose from **3/15 (L24) to 6/15**, and for the first time **all 5 papers have a READY panel**: AENM 1, CEJ 1, Nano Letters 2, ACSAMI 1, Chem. Commun. 1.
- No panel reports a blocking condition reason: only `CURVES_MISSING_OR_UNCALIBRATED` remains (9 panels). `NO_REPORTED_CONDITIONS` is gone from the reason list (L24: 6).
- **Purity caveat**: `AZIB-CE-04/auto-frame-02` is READY with `reported_condition_slot_count = 0`, no shared controls, and only `OPTIONAL_CONDITION_MULTI_VALUE` / `OPTIONAL_CATEGORICAL_MULTI_VALUE` warnings - i.e. it is ready on unresolved multi-value evidence alone. All-`NOT_REPORTED` panels remain fail-closed, but 'all conflicting' now passes.

### T56 - dense non-contiguous caption-label budget

- The L24 CEJ regression is reversed: CEJ is back to `auto-frame-02`, 8 series / **674 points / 5 physical series** (L24: `auto-frame-01`, 3 series / 18 points / 2).
- `MAIN_FIG_P5_01` is again a single retained CE panel with the full main track.

### T57 - PAPER-level electrolyte concentration binding

- `electrolyte_concentration` binds 63 rows across all 5 papers (L24: 10), e.g. `1 M` (CEJ, CC), `0.5 M` (Nano Letters, 5 panels), `2 M` (ACSAMI conflict), `2 m` (AENM).
- Conflicts rose 41 -> 53 because more paper-level concentration candidates now compete. `AZIB-CE-01` binds `2 m` (unit recorded as molality `m`, not molarity `M`) - worth a unit review.

---

## 2. READY_FOR_CAUSAL_REVIEW panels (6 / 15)

| AZIB | panel | figure | reported slots | calibrated series | shared controls | contrast |
|---|---|---|---:|---:|---|---|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | 9 | 1 | areal_capacity, current_density, electrolyte_concentration | - |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | 12 | 5 | cell_configuration, electrolyte_concentration | - |
| AZIB-CE-03 | auto-frame-01 | MAIN_FIG_P20_05 | 5 | 4 | electrolyte_concentration | - |
| AZIB-CE-03 | auto-frame-04 | MAIN_FIG_P20_05 | 3 | 2 | electrolyte_concentration | - |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | 0 | 3 | - | - |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | 10 | 3 | additive_concentration, electrolyte_concentration | data_object_identity |

This is the first RC where every one of the 5 CE papers contributes a READY panel (the '5of5' goal).

---

## 3. Physical (x, y) sanity scan

**18 of 60 series** carry numeric physical x and y (L14 14, L17 1, L18 0, L20 1, L21 8, L22 6, L23 13, L24 15), **0 flagged**, 2,070 physical points, all 5 papers.

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...5_unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR01` | 583 | 94.38 | 1275 | 94.47 | 96.44 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR02` | 47 | 757 | 883.5 | 75.49 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR07` | 10 | 990 | 1042 | 63.64 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR08` | 9 | 357.4 | 393.6 | 26.88 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR09` | 9 | 530.1 | 574.3 | 24.11 | 27.67 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...G_P20_05_auto-frame-01_v5_TR01` | 184 | 3.62 | 343.9 | 89.91 | 89.97 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...G_P20_05_auto-frame-01_v5_TR02` | 50 | 25.34 | 161.1 | 95.32 | 95.99 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...G_P20_05_auto-frame-01_v5_TR03` | 21 | 25.34 | 88.69 | 95.54 | 96.16 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...G_P20_05_auto-frame-01_v5_TR04` | 17 | 173.8 | 222.6 | 88.67 | 89.29 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-04 | `...G_P20_05_auto-frame-04_v5_TR02` | 89 | 176.8 | 295.1 | 97.12 | 97.4 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-04 | `...G_P20_05_auto-frame-04_v5_TR03` | 87 | 175.9 | 294.2 | 97.1 | 97.43 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_03` | 207 | 227.9 | 796.7 | 97.35 | 100.2 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_04` | 407 | 1192 | 1866 | 17.27 | 80.19 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `...ed_auto_chromatic_01_branch_05` | 162 | 1319 | 1657 | 67.61 | 90.49 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...1_unassigned_auto_chromatic_01` | 113 | 1.841 | 103.5 | 81.37 | 95.84 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...er:marker-4a105ba10a5bf2e6ac1e` | 2 | 1.841 | 14.98 | 20.56 | 55.5 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...er:marker-549ff224cd4183e87408` | 2 | 1.841 | 14.91 | 8.119 | 76.13 | 1.000 | OK |

- No negative x/y, no y above 105%/1.05, no constant-y and no non-monotonic x among the 18 physical series.
- CE-plausibility caveat: some short fragments still have low y; the long main tracks are CE-plausible. The READY gate still accepts a panel when any one series calibrates.

---

## 4. Bound-condition audit

All 161 non-`NOT_REPORTED` rows (33 distinct): **REPORTED 108, CONFLICTING_EVIDENCE 53**.

| AZIB | panel | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **NON_BLOCKING_WARNING** |
| AZIB-CE-01 | auto-frame-05 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | electrolyte_concentration | REPORTED | 2 | m | PAPER | 2 m | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **NON_BLOCKING_WARNING** |
| AZIB-CE-01 | auto-frame-07 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | electrolyte_concentration | REPORTED | 2 | m | PAPER | 2 m | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | cell_configuration | REPORTED | Zn\|\|Cu | - | PANEL | Zn\|\|Cu | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | cell_configuration | REPORTED | Zn//Cu | - | FIGURE | Zn//Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | current_density | REPORTED | 1 | mA cm-2 | FIGURE | 1 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-01 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-03 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-04 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-07 | cell_configuration | REPORTED | Zn//AC | - | PANEL | Zn//AC | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-07 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-07 | temperature | REPORTED | -10 | °C | PANEL | -10 °C | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-04 | auto-frame-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-01 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-01 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 2 M | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 2 M | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-05 | 1 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | 1 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 1 M | 2 | **NON_BLOCKING_WARNING** |
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-03 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 1 M | 1 | **NON_BLOCKING_WARNING** |

**Verdict totals**: CORRECT_PLAUSIBLE=21, NON_BLOCKING_WARNING=12.

- 108 REPORTED rows are plausible (value in span, unit matches slot), including the new PAPER-level electrolyte bindings.
- 53 CONFLICTING_EVIDENCE rows remain as non-blocking warnings; they are concentrated in ACSAMI (`areal_capacity`, `current_density`, `cell_configuration`, `electrolyte_concentration`) and AENM `cell_configuration`.
- `AZIB-CE-01` binds electrolyte as `2 m` (molality) - check whether it should be `2 M`.

---

## 5. Panel readiness (15 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | READY_FOR_CAUSAL_REVIEW | - | 9 | 1 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 9 | 0 |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | READY_FOR_CAUSAL_REVIEW | - | 12 | 5 |
| AZIB-CE-03 | auto-frame-01 | MAIN_FIG_P20_05 | READY_FOR_CAUSAL_REVIEW | - | 5 | 4 |
| AZIB-CE-03 | auto-frame-03 | MAIN_FIG_P20_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
| AZIB-CE-03 | auto-frame-04 | MAIN_FIG_P20_05 | READY_FOR_CAUSAL_REVIEW | - | 3 | 2 |
| AZIB-CE-03 | auto-frame-07 | MAIN_FIG_P20_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 18 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 4 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 4 | 0 |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | READY_FOR_CAUSAL_REVIEW | - | 0 | 3 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | READY_FOR_CAUSAL_REVIEW | - | 10 | 3 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **6 / 15 (40%)**.
- Reasons: CURVES_MISSING_OR_UNCALIBRATED=9.
- 9 panels remain blocked only by uncalibrated curves.

---

## 6. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - READY, 3 series, 1 dual-calibrated CE series.
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - READY, 6 series, 5 dual-calibrated (main track 674 points).

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings truncated and `condition_contexts` dropped. No PDF, full text or screenshot.

---

## 7. Final quality verdict

**5/5 PAPERS NOW HAVE A READY PANEL - the coverage goal is met; the remaining risk is purity, not reach.**

1. **Coverage: PASS.** 5/5 papers contribute at least one READY panel and 18 physical series; 0 physical series are flagged.
2. **Purity: PARTIAL.** `AZIB-CE-04/auto-frame-02` is READY with 0 reported slots and only multi-value warnings, and READY panels can still contain low-y fragments. 53 condition conflicts remain as warnings.
3. **T56 fixed the L24 CEJ regression** (674 points restored). **T57** binds electrolyte across all papers. **T55** is what converts the remaining multi-value panels to READY.
4. **Merge to main**: this is the first RC that meets the '5of5 CE ready' coverage criterion. I would call it a GO for main on coverage, with a documented follow-up to tighten T55 (a panel with no resolved condition value should arguably stay fail-closed) and to review the `2 m` electrolyte unit.

