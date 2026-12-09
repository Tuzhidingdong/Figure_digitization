# L15 - Deep field-level audit of 5 real `causal_ready_bundle.json` deliverables

**Scope**: read-only inspection of the L14 real bundles produced by PR #67 (`release/v5.3.4-main-candidate`) at `4d180cfda0ef244ffa6e0f63d80320310f5e825d`. No source, test or configuration was modified. No PDF, full text, or paper screenshot is included.

**Local source**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l14_20261209\output\papers` (5 bundles, 30 panels, 133 series).

| AZIB label | paper_id | Journal | Panels | Series | Points |
|---|---|---|---:|---:|---:|
| AZIB-CE-01 | `10.1002_aenm.202303971` | AENM | 12 | 72 | 6694 |
| AZIB-CE-02 | `10.1016_j.cej.2024.154795` | CEJ | 7 | 36 | 2834 |
| AZIB-CE-03 | `10.1021_acs.nanolett.2c02514` | Nano Letters | 4 | 4 | 0 |
| AZIB-CE-04 | `10.1021_acsami.4c15737` | ACSAMI | 2 | 16 | 2590 |
| AZIB-CE-05 | `10.1039_d3cc03147k` | Chem. Commun. | 5 | 5 | 0 |

Condition contract: `REPORTED, EXPLICIT_ABSENT, NOT_REPORTED, CONFLICTING_EVIDENCE`. Binding levels: `PAPER, FIGURE, PANEL, SERIES`.

---

## 1. Physical (x, y) sanity scan

Only series with at least one point carrying numeric physical `x` and `y` are scanned (pixel-only points excluded). `x` = cycle / sweep coordinate, `y` = Coulombic-efficiency-like signal.

**Summary**: 14 series have physical (x, y) points (2341 points total); **9 of 14 flagged**.

| Flags | Count |
|---|---:|
| `NEGATIVE_X` | 1 |
| `NEGATIVE_Y` | 5 |
| `X_CONSTANT` | 2 |
| `X_DECREASING_DOMINANT` | 2 |
| `X_NOT_MONOTONIC` | 2 |
| `Y_CONSTANT` | 6 |

| AZIB | panel_id | series_id (tail) | pts | x_min | x_max | y_min | y_max | scale | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---|
| AZIB-CE-01 | auto-frame-12 | `...unassigned_auto_chromatic_01` | 489 | 846.6 | 1.001e+04 | -0.1237 | 0.1495 | fraction | 0.99 | `NEGATIVE_Y` |
| AZIB-CE-02 | auto-frame-05 | `..._P5_01_auto-frame-05_v5_TR01` | 240 | 1015 | 1496 | -0.09766 | -0.09766 | fraction | 1.00 | `NEGATIVE_Y`, `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-05 | `..._P5_01_auto-frame-05_v5_TR02` | 94 | 1119 | 1369 | 0.02812 | 0.02812 | fraction | 1.00 | `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-05 | `...:marker-2e46f41b4c751c80090f` | 1 | 1196 | 1196 | 0.02813 | 0.02813 | fraction | 0.00 | `X_CONSTANT`, `X_NOT_MONOTONIC`, `X_DECREASING_DOMINANT`, `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR01` | 319 | -0.1553 | 10.1 | 0.0009267 | 0.0009267 | fraction | 1.00 | `NEGATIVE_X`, `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR02` | 254 | 0.4496 | 9.779 | 0.03008 | 0.06273 | fraction | 1.00 | OK |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR03` | 69 | 4.812 | 9.237 | 0.08605 | 0.1175 | fraction | 1.00 | OK |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR04` | 29 | 3.57 | 4.907 | 0.0639 | 0.07731 | fraction | 1.00 | OK |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR05` | 27 | 1.309 | 2.742 | 0.04349 | 0.0569 | fraction | 1.00 | OK |
| AZIB-CE-02 | auto-frame-06 | `..._P5_01_auto-frame-06_v5_TR06` | 8 | 6.945 | 7.454 | 0.1152 | 0.1164 | fraction | 1.00 | OK |
| AZIB-CE-02 | auto-frame-06 | `...:marker-e3457534bbd0b767cd38` | 1 | 3.968 | 3.968 | 0.07935 | 0.07935 | fraction | 0.00 | `X_CONSTANT`, `X_NOT_MONOTONIC`, `X_DECREASING_DOMINANT`, `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-07 | `..._P5_01_auto-frame-07_v5_TR01` | 739 | 0.1654 | 59.89 | -0.1977 | -0.1977 | fraction | 1.00 | `NEGATIVE_Y`, `Y_CONSTANT` |
| AZIB-CE-02 | auto-frame-07 | `..._P5_01_auto-frame-07_v5_TR02` | 42 | 7.893 | 13.37 | -0.15 | -0.01923 | fraction | 1.00 | `NEGATIVE_Y` |
| AZIB-CE-02 | auto-frame-07 | `..._P5_01_auto-frame-07_v5_TR03` | 29 | 10.79 | 13.69 | -0.06385 | -0.01923 | fraction | 1.00 | `NEGATIVE_Y` |

**Anomalous series (negative / inverted / non-monotonic):**

- AZIB-CE-01 `auto-frame-12` `...unassigned_auto_chromatic_01`: x 846.644..10009.298, y -0.1237..0.1495 - flags ['NEGATIVE_Y'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-05` `..._P5_01_auto-frame-05_v5_TR01`: x 1014.765..1495.973, y -0.0977..-0.0977 - flags ['NEGATIVE_Y', 'Y_CONSTANT'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-05` `..._P5_01_auto-frame-05_v5_TR02`: x 1119.463..1369.128, y 0.0281..0.0281 - flags ['Y_CONSTANT'] -> review
- AZIB-CE-02 `auto-frame-05` `...:marker-2e46f41b4c751c80090f`: x 1195.973..1195.973, y 0.0281..0.0281 - flags ['X_CONSTANT', 'X_NOT_MONOTONIC', 'X_DECREASING_DOMINANT', 'Y_CONSTANT'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-06` `..._P5_01_auto-frame-06_v5_TR01`: x -0.155..10.097, y 0.0009..0.0009 - flags ['NEGATIVE_X', 'Y_CONSTANT'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-06` `...:marker-e3457534bbd0b767cd38`: x 3.968..3.968, y 0.0793..0.0793 - flags ['X_CONSTANT', 'X_NOT_MONOTONIC', 'X_DECREASING_DOMINANT', 'Y_CONSTANT'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-07` `..._P5_01_auto-frame-07_v5_TR01`: x 0.165..59.892, y -0.1977..-0.1977 - flags ['NEGATIVE_Y', 'Y_CONSTANT'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-07` `..._P5_01_auto-frame-07_v5_TR02`: x 7.893..13.366, y -0.15..-0.0192 - flags ['NEGATIVE_Y'] -> **ANOMALOUS**
- AZIB-CE-02 `auto-frame-07` `..._P5_01_auto-frame-07_v5_TR03`: x 10.791..13.688, y -0.0638..-0.0192 - flags ['NEGATIVE_Y'] -> **ANOMALOUS**

No series exceeded 105% / 1.05 (no `Y_ABOVE_105`); the negative-y cases are CE fractions below zero. AZIB-CE-03, AZIB-CE-04 and AZIB-CE-05 have no physically calibrated series at all.

---

## 2. Bound-condition misbinding audit

Every non-`NOT_REPORTED` condition row in the 5 bundles (396 rows, 71 distinct after grouping identical per-series repeats) is listed below. `source_span` text is truncated to <120 characters. `n` is the number of series carrying the identical binding.

**Status totals**: CONFLICTING_EVIDENCE=237, REPORTED=159.

**Verdict key**: `CORRECT_PLAUSIBLE` = slot/unit/span consistent; `MISBOUND` = value is real but belongs to another context; `SUSPECT` = ambiguous; `UNBOUND_CONFLICT` = no value, conflicting paper-level evidence blocks the slot.

### AZIB-CE-01 - `10.1002_aenm.202303971` (AENM)

| # | panel_id | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| 1 | auto-frame-01 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 8 | **CORRECT_PLAUSIBLE** |
| 2 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 7 | **UNBOUND_CONFLICT** |
| 3 | auto-frame-01 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 7 | **UNBOUND_CONFLICT** |
| 4 | auto-frame-02 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 7 | **CORRECT_PLAUSIBLE** |
| 5 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 6 | **UNBOUND_CONFLICT** |
| 6 | auto-frame-02 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 6 | **UNBOUND_CONFLICT** |
| 7 | auto-frame-03 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 8 | **CORRECT_PLAUSIBLE** |
| 8 | auto-frame-03 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 7 | **UNBOUND_CONFLICT** |
| 9 | auto-frame-03 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 7 | **UNBOUND_CONFLICT** |
| 10 | auto-frame-04 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 9 | **CORRECT_PLAUSIBLE** |
| 11 | auto-frame-04 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 8 | **UNBOUND_CONFLICT** |
| 12 | auto-frame-04 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 8 | **UNBOUND_CONFLICT** |
| 13 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 14 | auto-frame-05 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| 15 | auto-frame-05 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 3 | **UNBOUND_CONFLICT** |
| 16 | auto-frame-06 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 11 | **CORRECT_PLAUSIBLE** |
| 17 | auto-frame-06 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 10 | **UNBOUND_CONFLICT** |
| 18 | auto-frame-06 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 10 | **UNBOUND_CONFLICT** |
| 19 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 20 | auto-frame-07 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| 21 | auto-frame-07 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 3 | **UNBOUND_CONFLICT** |
| 22 | auto-frame-08 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 12 | **CORRECT_PLAUSIBLE** |
| 23 | auto-frame-08 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 11 | **UNBOUND_CONFLICT** |
| 24 | auto-frame-08 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 11 | **UNBOUND_CONFLICT** |
| 25 | auto-frame-09 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 7 | **CORRECT_PLAUSIBLE** |
| 26 | auto-frame-09 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 6 | **UNBOUND_CONFLICT** |
| 27 | auto-frame-09 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 6 | **UNBOUND_CONFLICT** |
| 28 | auto-frame-10 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 6 | **CORRECT_PLAUSIBLE** |
| 29 | auto-frame-10 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 | **UNBOUND_CONFLICT** |
| 30 | auto-frame-10 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 5 | **UNBOUND_CONFLICT** |
| 31 | auto-frame-11 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 32 | auto-frame-11 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| 33 | auto-frame-11 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 3 | **UNBOUND_CONFLICT** |
| 34 | auto-frame-12 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 35 | auto-frame-12 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 3 | **UNBOUND_CONFLICT** |
| 36 | auto-frame-12 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 000 cycles | 3 | **UNBOUND_CONFLICT** |

### AZIB-CE-02 - `10.1016_j.cej.2024.154795` (CEJ)

| # | panel_id | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| 1 | auto-frame-01 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 9 | **UNBOUND_CONFLICT** |
| 2 | auto-frame-01 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 10 | **CORRECT_PLAUSIBLE** |
| 3 | auto-frame-02 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 6 | **UNBOUND_CONFLICT** |
| 4 | auto-frame-02 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 7 | **CORRECT_PLAUSIBLE** |
| 5 | auto-frame-03 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 2 | **UNBOUND_CONFLICT** |
| 6 | auto-frame-03 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 3 | **CORRECT_PLAUSIBLE** |
| 7 | auto-frame-04 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 3 | **UNBOUND_CONFLICT** |
| 8 | auto-frame-04 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 4 | **CORRECT_PLAUSIBLE** |
| 9 | auto-frame-05 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 4 | **UNBOUND_CONFLICT** |
| 10 | auto-frame-05 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 5 | **CORRECT_PLAUSIBLE** |
| 11 | auto-frame-06 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 8 | **UNBOUND_CONFLICT** |
| 12 | auto-frame-06 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 9 | **CORRECT_PLAUSIBLE** |
| 13 | auto-frame-07 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | 1500 cycle | 4 | **UNBOUND_CONFLICT** |
| 14 | auto-frame-07 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 5 | **CORRECT_PLAUSIBLE** |

### AZIB-CE-03 - `10.1021_acs.nanolett.2c02514` (Nano Letters)

| # | panel_id | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| 1 | 1 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 2 | 1 | current_density | REPORTED | 1 | mA cm-2 | FIGURE | 1 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| 3 | 1 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | for 1000 cycles | 2 | **UNBOUND_CONFLICT** |
| 4 | auto-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | PAPER | 0.5 mAh cm-2 | 1 | **UNBOUND_CONFLICT** |
| 5 | auto-01 | current_density | CONFLICTING_EVIDENCE | None | - | PAPER | 0.5 mA cm-2 | 1 | **UNBOUND_CONFLICT** |
| 6 | auto-01 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | for 1000 cycles | 1 | **UNBOUND_CONFLICT** |
| 7 | auto-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | PAPER | 0.5 mAh cm-2 | 1 | **UNBOUND_CONFLICT** |
| 8 | auto-02 | current_density | CONFLICTING_EVIDENCE | None | - | PAPER | 0.5 mA cm-2 | 1 | **UNBOUND_CONFLICT** |
| 9 | auto-02 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | for 1000 cycles | 1 | **UNBOUND_CONFLICT** |

### AZIB-CE-04 - `10.1021_acsami.4c15737` (ACSAMI)

| # | panel_id | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| 1 | auto-frame-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 5 | **UNBOUND_CONFLICT** |
| 2 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 | **UNBOUND_CONFLICT** |
| 3 | auto-frame-01 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | after 1000 cycles | 5 | **UNBOUND_CONFLICT** |
| 4 | auto-frame-01 | temperature | REPORTED | 65 | °C | PAPER | 65 °C | 6 | **MISBOUND** |
| 5 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 11 | **UNBOUND_CONFLICT** |
| 6 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 11 | **UNBOUND_CONFLICT** |
| 7 | auto-frame-02 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | after 1000 cycles | 11 | **UNBOUND_CONFLICT** |
| 8 | auto-frame-02 | temperature | REPORTED | 65 | °C | PAPER | 65 °C | 12 | **MISBOUND** |

### AZIB-CE-05 - `10.1039_d3cc03147k` (Chem. Commun.)

| # | panel_id | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| 1 | 1 | cycle_count | CONFLICTING_EVIDENCE | None | - | PAPER | for 800 cycles | 1 | **UNBOUND_CONFLICT** |
| 2 | 1 | cycle_count | REPORTED | 1 | cycle | FIGURE | 1st cycle | 2 | **SUSPECT** |
| 3 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 2 | **CORRECT_PLAUSIBLE** |
| 4 | auto-02 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 2 | **CORRECT_PLAUSIBLE** |

**Verdict totals**: CORRECT_PLAUSIBLE=23, MISBOUND=2, SUSPECT=1, UNBOUND_CONFLICT=45.

### Misbinding findings

1. **`temperature = 65 °C` on AZIB-CE-04 (2 panels, 18 series)** is **MISBOUND**. The only 65 °C occurrence in the paper context is `temperatures (45–65 °C), which can obtain the charge` (main_analysis.md:624) - a process/synthesis temperature, not a cell-testing temperature. The slot's context exclusion did not catch it.
2. **`cycle_count = 1 cycle` on AZIB-CE-05** is **SUSPECT**: the span is `1st cycle` (an SI caption point annotation), while the same paper states 800 cycles at 1 mA cm-2 in the CE discussion. The 1-cycle value is not a panel-level cycle count.
3. **No `room temperature -> EXPLICIT_ABSENT` row exists** in these 5 bundles, so that suspected class cannot be confirmed or refuted here.
4. The remaining REPORTED rows are plausible: `areal_capacity = 1 mAh cm-2` (AENM), `electrolyte_concentration = 1 M` (CEJ, CE-05), `areal_capacity = 1 mAh cm-2` + `current_density = 1 mA cm-2` (Nano Letters). Units match their slots and the spans contain the value.
5. All 237 `CONFLICTING_EVIDENCE` rows are unbound (`value=None`). The dominant conflict is paper-level `cycle_count` (many unrelated cycle numbers in one paper), followed by `current_density` / `areal_capacity`.

---

## 3. Panel readiness and blocker attribution (30 panels)

| AZIB | panel_id | figure | causal_readiness | reasons | reported slots | calibrated series | ready if electrolyte lock removed |
|---|---|---|---|---|---:|---:|---|
| AZIB-CE-01 | auto-frame-01 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 7 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-02 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-03 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 7 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-04 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 8 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-06 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 10 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-08 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 11 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-09 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-10 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 5 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-11 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-01 | auto-frame-12 | MAIN_FIG_P7_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED | 3 | 1 | no (CONFLICTING_CONDITION_EVIDENCE) |
| AZIB-CE-02 | auto-frame-01 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 9 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-02 | auto-frame-03 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 2 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-02 | auto-frame-04 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-02 | auto-frame-05 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE | 4 | 3 | no (CONFLICTING_CONDITION_EVIDENCE) |
| AZIB-CE-02 | auto-frame-06 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE | 8 | 7 | no (CONFLICTING_CONDITION_EVIDENCE) |
| AZIB-CE-02 | auto-frame-07 | MAIN_FIG_P5_01 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE | 4 | 3 | no (CONFLICTING_CONDITION_EVIDENCE) |
| AZIB-CE-03 | auto-01 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-03 | auto-02 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 2 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 2 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 5 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 11 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 | no (CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-05 | auto-02 | MAIN_FIG_P3_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 | no (CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-05 | 1 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 | no (NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 | no (CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED) |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNRESOLVED_CONDITIONS | REQUIRED_CONDITION_NOT_REPORTED, CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 | no (CURVES_MISSING_OR_UNCALIBRATED) |

### Exact counterfactual

- Panels now `READY_FOR_CAUSAL_REVIEW`: **0 / 30**.
- Panels that would become `READY_FOR_CAUSAL_REVIEW` if `electrolyte_concentration` were no longer required: **0 / 30**.
- Panels with at least one fully calibrated curve: **4**; every one of them also has `CONFLICTING_CONDITION_EVIDENCE`, so removing the electrolyte lock flips none.
- Panels whose `electrolyte_concentration` is unresolved: **21**; but the lock is never the sole blocker.

Readiness reasons across the 30 panels: CONFLICTING_CONDITION_EVIDENCE=26, CURVES_MISSING_OR_UNCALIBRATED=26, NO_REPORTED_CONDITIONS=4, REQUIRED_CONDITION_NOT_REPORTED=21.

---

## 4. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json` contains one real CE panel per paper:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-12` - 3 series, 489 physical points on 1 series, 3 reported slots.
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-06` - 8 series, 707 physical points on 7 series, 8 reported slots.

Each sample keeps the full panel structure, all bound conditions, `shared_controls`, `contrast_variables`, and the first/last 5 real (x, y) points per curve. Long strings are truncated and `condition_contexts` (full paper text) is dropped.

---

## 5. Final quality verdict

**NOT CAUSALLY USABLE / QUALITY FAIL for causal reasoning.** The bundles are structurally valid and every reported condition has a unit, but they do not support causal comparison yet:

1. **Physical values**: only 14 of 133 series have physical (x, y); 9 of those 14 carry at least one anomaly flag (NEGATIVE_Y=5, Y_CONSTANT=6, X_CONSTANT=2, X_NOT_MONOTONIC=2, X_DECREASING_DOMINANT=2, NEGATIVE_X=1; flags overlap). Three of five papers have zero physical x/y series.
2. **Condition binding**: 237 of 396 rows are conflicts; the dominant cycle-count conflict is systemic. The 65 °C temperature is a confirmed process-temperature misbinding, and the CE-05 1-cycle binding is suspect.
3. **Readiness**: 0/30 panels are `READY_FOR_CAUSAL_REVIEW`; removing the only required-slot lock (`electrolyte_concentration`) would still leave 0/30 ready because 26 panels have conflicting conditions and 26 have uncalibrated curves.
4. **Contrast/control**: only 5 panels carry contrast variables and 28 shared-control bindings exist in total; most panels have no controlled comparison.

Recommended next fixes: (a) scope paper-level cycle/current/areal evidence to the figure caption or panel, (b) add temperature context discrimination strong enough to reject `45–65 °C` process ranges, (c) do not bind point annotations such as `1st cycle` as panel cycle counts, (d) resolve x/y calibration for the 3 papers with no physical points before any causal claim.

