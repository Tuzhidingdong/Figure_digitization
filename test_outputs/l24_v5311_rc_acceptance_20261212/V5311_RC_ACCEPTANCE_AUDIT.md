# L24 - V5.3.11 final RC (PR #97) end-to-end acceptance retest and field-level causal audit

**Locked version**: PR #97 `feat/v5.3.11-rc-final-ce-coverage-20261212` @ `98162aa9115cd87ee8ce4abe218e0bc6c42a0a19` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr97_v5311_acceptance_20261212` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L17-L23. All 5 PDF SHA256 values match the L7 lock (same digests as the previous evidence).

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l24_20261212\output\v5311_rc_acceptance_20261212\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 125 characters; long-path run completed with no regression. Elapsed 425.0 s, peak RSS 555.4 MiB. Algorithm fingerprint `00cc2bcd...`, profile fingerprint `762931fe...`.

---

## 1. T50 / T51 / T53 effect assessment (same 5 papers, same input)

| Metric | L14 | L17 | L18 | L20 | L21 | L22 | L23 | L24 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Panels retained | 30 | 14 | 13 | 13 | 13 | 13 | 13 | 15 |
| Series | 133 | 39 | 36 | 36 | 38 | 42 | 42 | 55 |
| Points | 12118 | 3464 | 2975 | 2975 | 2762 | 2879 | 2879 | 3117 |
| Series with physical (x, y) | 14 | 1 | 0 | 1 | 8 | 6 | 13 | 15 |
| Flagged physical series | 9 | 1 | 0 | 1 | 2 | 0 | 1 | 0 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 | 104 | 108 | 112 | 100 | 107 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 | 54 | 54 | 54 | 42 | 41 |
|   REPORTED | 159 | 46 | 50 | 50 | 54 | 58 | 58 | 66 |
| Panels with calibrated curves | 4 | 1 | 0 | 1 | 2 | 2 | 4 | 6 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 | 0 | 2 | 2 | 3 | 3 |
| Panels with condition conflict | 26 | 5 | 4 | 4 | 2 | 2 | 2 | 0 |
| Panels with uncalibrated curves | 26 | 13 | 13 | 12 | 11 | 11 | 9 | 9 |
| Panels with no reported conditions | 4 | 5 | 5 | 5 | 5 | 5 | 5 | 6 |

### T50 - strict Y-extreme quarantine

- **WORKS.** `AZIB-CE-04/auto-frame-02` now lists a `quarantined_out_of_bounds_series` entry (branch-01) and exports 3 physical series instead of 4; the 125.95% CE series is gone. Flagged physical series: L23 `1` -> L24 **0**.
- No negative/over-range physical y remains in any bundle.

### T51 - caption letter-range expansion and multi-frame fallback

- **MAJOR BREAKTHROUGH for Nano Letters.** `P20_05` is now 6 panels with 22 series / 894 points and 6 physical series (L23: 4 panels, 0 points). Two NL panels have calibrated curves (4 and 2 series) but remain `NOT_READY_UNRESOLVED_CONDITIONS` because no conditions are reported for them.
- **Side effect on CEJ**: the retained panel changed from `auto-frame-02` to `auto-frame-01`, and CEJ dropped from 674 points / 5 physical series to **18 points / 2 physical series**. The panel is still READY, but its coverage is much smaller - worth a review before merging.

### T53 - optional-slot multi-value warnings and case-sensitive mM

- **WORKS for non-blocking behaviour.** No panel reports `CONFLICTING_CONDITION_EVIDENCE` any more (L23: 2). Panels now carry `causal_readiness_warnings` such as `OPTIONAL_CONDITION_MULTI_VALUE` and `OPTIONAL_CATEGORICAL_MULTI_VALUE` instead.
- Condition rows: 107, REPORTED 66, CONFLICTING_EVIDENCE 41 (kept as warnings). Distinct bindings: 24 (L23: 20); a `temperature = 60 °C` row reappears (7 series).
- `READY_FOR_CAUSAL_REVIEW` stayed at **3** because the remaining blockers are missing curves/conditions, not conflicts.

### Coverage after the final RC

- **All 5 papers now contribute at least one physical series** (AENM 1, CEJ 2, Nano Letters 6, ACSAMI 3, Chem. Commun. 3 = 15), for the first time in L14-L24.
- 15 physical series, 0 flagged, 1,430 physical points.
- 6 of 15 panels have calibrated curves; 3 are READY.

---

## 2. READY_FOR_CAUSAL_REVIEW panels (3)

| AZIB | panel | figure | reported slots | calibrated series | shared controls | contrast |
|---|---|---|---:|---:|---|---|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | 6 | 1 | areal_capacity, current_density | - |
| AZIB-CE-02 | auto-frame-01 | MAIN_FIG_P5_01 | 6 | 2 | cell_configuration, electrolyte_concentration | data_object_identity |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | 10 | 3 | additive_concentration, electrolyte_concentration | data_object_identity |

L14-L20: 0 READY; L21-L24: **3** (AENM, CEJ, Chem. Commun.). No panel from Nano Letters or ACSAMI is READY yet.

---

## 3. Physical (x, y) sanity scan

**15 of 55 series** carry numeric physical x and y (L14 14, L17 1, L18 0, L20 1, L21 8, L22 6, L23 13), **0 flagged**.

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...5_unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-01 | `...IG_P5_01_auto-frame-01_v5_TR02` | 9 | 357.4 | 393.6 | 26.95 | 27.74 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-01 | `...IG_P5_01_auto-frame-01_v5_TR03` | 9 | 530.1 | 574.3 | 24.19 | 27.74 | 1.000 | OK |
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

- No negative x/y, no y above 105%/1.05, no constant-y and no non-monotonic x among the 15 physical series.
- CE-plausibility caveat: some short CEJ/ACSAMI/CC fragments still have low y; only the long main tracks are CE-plausible. The READY gate still accepts a panel when any one series calibrates.

---

## 4. Bound-condition audit

All 107 non-`NOT_REPORTED` rows (24 distinct): **REPORTED 66, CONFLICTING_EVIDENCE 41**.

| AZIB | panel | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **NON_BLOCKING_WARNING** |
| AZIB-CE-01 | auto-frame-05 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **NON_BLOCKING_WARNING** |
| AZIB-CE-01 | auto-frame-07 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-01 | additive_concentration | CONFLICTING_EVIDENCE | None | - | SERIES | 1 M | 2 | **NON_BLOCKING_WARNING** |
| AZIB-CE-02 | auto-frame-01 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-01 | electrolyte_concentration | REPORTED | 1 | M | SERIES | 1 M | 3 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-01 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 1 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | cell_configuration | REPORTED | Zn//Cu | - | FIGURE | Zn//Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | 1 | current_density | REPORTED | 1 | mA cm-2 | FIGURE | 1 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-07 | cell_configuration | REPORTED | Zn//AC | - | PANEL | Zn//AC | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-03 | auto-frame-07 | temperature | REPORTED | -10 | °C | PANEL | -10 °C | 7 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-04 | auto-frame-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-01 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-04 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 6 | **NON_BLOCKING_WARNING** |
| AZIB-CE-05 | 1 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 6 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 6 | **CORRECT_PLAUSIBLE** |

**Verdict totals**: CORRECT_PLAUSIBLE=15, NON_BLOCKING_WARNING=9.

- 66 REPORTED rows are plausible (value in span, unit matches slot).
- 41 CONFLICTING_EVIDENCE rows are now non-blocking warnings for optional slots; they are still unbound values.
- `temperature = -10 °C` (7 series, Nano Letters `auto-frame-07`) is bound; it matches a frozen-test annotation, but it lands on a panel with no calibrated curves while the two calibrated Nano Letters panels report no conditions at all - panel-level condition attribution is still misaligned.

---

## 5. Panel readiness (15 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | READY_FOR_CAUSAL_REVIEW | - | 6 | 1 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
| AZIB-CE-02 | auto-frame-01 | MAIN_FIG_P5_01 | READY_FOR_CAUSAL_REVIEW | - | 6 | 2 |
| AZIB-CE-03 | auto-frame-01 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS | 0 | 4 |
| AZIB-CE-03 | auto-frame-03 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | auto-frame-04 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS | 0 | 2 |
| AZIB-CE-03 | auto-frame-07 | MAIN_FIG_P20_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 12 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS | 0 | 3 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | READY_FOR_CAUSAL_REVIEW | - | 10 | 3 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **3 / 15** (20%).
- Reasons: CURVES_MISSING_OR_UNCALIBRATED=9, NO_REPORTED_CONDITIONS=6.
- 9 panels are blocked by uncalibrated curves and 6 by missing reported conditions (they overlap); condition conflicts no longer block.

---

## 6. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - READY, 3 series, 1 dual-calibrated CE series (71 points, y 94.73-97.22%).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-01` - READY, 3 series, 2 dual-calibrated (18 points).

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings truncated and `condition_contexts` dropped. No PDF, full text or screenshot.

---

## 7. Final verdict: unconditional merge to `main`?

**NO - not an unconditional sign-off. The RC is the strongest so far and a conditional GO is defensible, but it does not yet meet a clean 'all CE targets causally ready' bar.**

Evidence for GO:

1. All 5 papers now contribute physical series (15 total, 0 flagged) - a first.
2. T50 quarantines the out-of-range CE series; T51 finally splits and calibrates Nano Letters; T53 stops condition conflicts from blocking readiness.
3. The headless run is stable on a 125-character output root (exit 0, 425 s, 555 MiB peak), and Windows CI is 5/5 green per the PR record.

Evidence to hold:

1. Only **3 of 15 panels (20%)** are READY; Nano Letters and ACSAMI have no READY panel.
2. **CEJ coverage regressed** from 674 points / 5 physical series to 18 points / 2 physical series after the panel selection changed to `auto-frame-01`.
3. 9 panels still have uncalibrated curves and 6 have no reported conditions; 41 condition conflicts remain as non-blocking warnings.
4. Nano Letters is a good example of the remaining condition-panel mismatch: its calibrated panels have no conditions, while `-10 °C` / `Zn//AC` are bound to an uncalibrated panel.
5. The READY gate accepts panels containing low-y fragments; only the long main tracks are CE-plausible.

Recommendation: **CONDITIONAL GO** for an incremental release, **HOLD** for an unconditional main merge until the CEJ coverage regression and the missing conditions on the Nano Letters panels are reviewed.

