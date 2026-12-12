# L26 - V5.3.13 RC (PR #104) acceptance retest and field-level causal audit

**Locked version**: PR #104 `feat/v5.3.13-rc-purity-and-corroboration-20261212` @ `58ce0879fb51036f4ba39ed6b6e0aa825bb2ad5b`.

**SHA gate**: the detached worktree was checked out and `git rev-parse HEAD` returned the full 40-character SHA `58ce0879fb51036f4ba39ed6b6e0aa825bb2ad5b` - **PASS** (no abort).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr104_v5313_acceptance_20261212` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: the same 5 AZIB CE papers and upstream preprocessing package as L14-L25; all 5 PDF SHA256 values match the L7 lock.

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root <staging_in> --output-root <standard_long_temp_out> --all --ocr --profile example_azib_ce.yaml
```
Output root length 125 characters; long-path run completed with no regression. Elapsed 423.9 s, peak RSS 556.0 MiB. Algorithm fingerprint `990a182e...`, profile fingerprint `cdffa09d...`.

---

## 1. T59 purity gate verification

### 1.1 Every READY panel has at least one resolved condition

| READY panel | reported_condition_slot_count | warnings |
|---|---:|---|
| AZIB-CE-01/auto-frame-05 | 9 | - |
| AZIB-CE-02/auto-frame-02 | 12 | - |
| AZIB-CE-03/auto-frame-01 | 5 | - |
| AZIB-CE-03/auto-frame-04 | 3 | - |
| AZIB-CE-05/auto-01 | 10 | - |

- **PASS**: `min(reported_condition_slot_count) = 3` across all 5 READY panels, so every READY panel is >= 1.
- The L25 fake READY `AZIB-CE-04/auto-frame-02` (0 reported, all-conflict) is now `NOT_READY_UNRESOLVED_CONDITIONS` with reason `NO_REPORTED_CONDITIONS`. READY panels: L25 6 -> L26 **5**; READY papers: L25 5/5 -> L26 **4/5**.

### 1.2 Two-point marker fragments

| Check | Result |
|---|---|
| 2-point `marker-*` series in CC `auto-01` | 2 |
| marked `INSUFFICIENT_PHYSICAL_POINTS` | 2 (in `raw_curve.curve_sanity_flags`)
| CC `auto-01` readiness | `READY_FOR_CAUSAL_REVIEW` |
| CC `auto-01` main track | 113-point `assigned_auto_chromatic_01` still present |

**PASS**: both 2-point markers carry `INSUFFICIENT_PHYSICAL_POINTS` and `auto-01` stays READY through the 113-point main track.

---

## 2. T58 effect verification

### 2.1 ACSAMI `P6_05/auto-frame-02` (is `areal_capacity` disambiguated?)

| Slot | L26 status | value | unit | source level |
|---|---|---|---|---|
| `areal_capacity` | CONFLICTING_EVIDENCE | None | None | FIGURE |
| `current_density` | CONFLICTING_EVIDENCE | None | None | FIGURE |
| `cell_configuration` | CONFLICTING_EVIDENCE | None | None | FIGURE |
| `electrolyte_concentration` | CONFLICTING_EVIDENCE | None | None | PAPER |

**Result: `areal_capacity` was NOT disambiguated** - it remains `CONFLICTING_EVIDENCE` and ACSAMI dropped to `NOT_READY` (reported slots = 0).

**Actual reason (not hidden)**: T58's rule `_corroborate_figure_conflict_with_panel()` (`condition_binding.py:689-741`) resolves a FIGURE conflict only when the FIGURE candidate set intersects the **PANEL** candidate set in exactly one value (`:717-718`). In this run `condition_contexts["PANEL"]` contains only the panel caption clause and axis labels (`charge-discharge cycle / curves, and / Time / Voltage`, 47 chars) - it does **not** contain the panel OCR tokens. The PANEL context is built at `pipeline.py:4333-4344` from `panel_axis_text = [panel caption, panel clause, x_label, y_label]`; `1 mAh cm-2` exists only in `profile_ocr_evidence.normalized_text`, so the intersection is empty and the conflict is kept.

**`current_density` remains `CONFLICTING_EVIDENCE`** - correct, it was not falsely disambiguated.

### 2.2 Narrowest-scope and unit fidelity

- **Chem. Commun. `auto-01`**: `additive_concentration` is still `REPORTED 12.5 mM` at **PANEL** level - narrowest-scope priority preserved.
- **AENM `auto-frame-05`**: `electrolyte_concentration` is still `REPORTED 2 m` with `unit = 'm'` - case-preserving normalization preserved, no regression.

---

## 3. L25 -> L26 full comparison (no-regression check)

| Metric | L25 (PR #101) | L26 (PR #104) | Delta |
|---|---:|---:|---:|
| Retained panels | 15 | 15 | +0 |
| Series | 60 | 60 | +0 |
| Points | 3773 | 3773 | +0 |
| Physical series | 18 | 18 | +0 |
| Flagged physical series | 0 | 0 | +0 |
| READY panels | 6 | 5 | -1 |
| READY papers (of 5) | 5 | 4 | -1 |
| Panels with calibrated curves | 6 | 6 | +0 |
| REPORTED condition rows | 108 | 108 | +0 |
| CONFLICTING_EVIDENCE rows | 53 | 53 | +0 |

- CEJ `auto-frame-02`: 674 points / 5 physical series - unchanged.
- Nano Letters: 6 panels / 22 series / 894 points / 6 physical / 2 READY - unchanged.
- AENM `auto-frame-05`: READY - unchanged.
- The only READY change is the removal of the fake ACSAMI panel (T59). No real READY panel regressed.

---

## 4. Field-level audit (same spec as L15/L25)

### 4.1 Physical (x, y) sanity

**18 of 60 series** carry numeric physical x and y, **0 flagged** (flag counts: {}).

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `..._P5_01_auto-frame-02_v5_TR01` | 583 | 94.38 | 1275 | 94.47 | 96.44 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `..._P5_01_auto-frame-02_v5_TR02` | 47 | 757 | 883.5 | 75.49 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `..._P5_01_auto-frame-02_v5_TR07` | 10 | 990 | 1042 | 63.64 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `..._P5_01_auto-frame-02_v5_TR08` | 9 | 357.4 | 393.6 | 26.88 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `..._P5_01_auto-frame-02_v5_TR09` | 9 | 530.1 | 574.3 | 24.11 | 27.67 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...P20_05_auto-frame-01_v5_TR01` | 184 | 3.62 | 343.9 | 89.91 | 89.97 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...P20_05_auto-frame-01_v5_TR02` | 50 | 25.34 | 161.1 | 95.32 | 95.99 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...P20_05_auto-frame-01_v5_TR03` | 21 | 25.34 | 88.69 | 95.54 | 96.16 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-01 | `...P20_05_auto-frame-01_v5_TR04` | 17 | 173.8 | 222.6 | 88.67 | 89.29 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-04 | `...P20_05_auto-frame-04_v5_TR02` | 89 | 176.8 | 295.1 | 97.12 | 97.4 | 1.000 | OK |
| AZIB-CE-03 | auto-frame-04 | `...P20_05_auto-frame-04_v5_TR03` | 87 | 175.9 | 294.2 | 97.1 | 97.43 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `..._auto_chromatic_01_branch_03` | 207 | 227.9 | 796.7 | 97.35 | 100.2 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `..._auto_chromatic_01_branch_04` | 407 | 1192 | 1866 | 17.27 | 80.19 | 1.000 | OK |
| AZIB-CE-04 | auto-frame-02 | `..._auto_chromatic_01_branch_05` | 162 | 1319 | 1657 | 67.61 | 90.49 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...unassigned_auto_chromatic_01` | 113 | 1.841 | 103.5 | 81.37 | 95.84 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...:marker-4a105ba10a5bf2e6ac1e` | 2 | 1.841 | 14.98 | 20.56 | 55.5 | 1.000 | OK |
| AZIB-CE-05 | auto-01 | `...:marker-549ff224cd4183e87408` | 2 | 1.841 | 14.91 | 8.119 | 76.13 | 1.000 | OK |

### 4.2 Bound conditions

All 161 non-`NOT_REPORTED` rows (33 distinct): **REPORTED 108, CONFLICTING_EVIDENCE 53**.

| AZIB | panel | slot | status | value | unit | level | source_span | n |
|---|---|---|---|---|---|---|---|---:|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn-P\|\|Cu | 3 |
| AZIB-CE-01 | auto-frame-05 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 |
| AZIB-CE-01 | auto-frame-05 | electrolyte_concentration | REPORTED | 2 | m | PAPER | 2 m | 4 |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn-P\|\|Cu | 3 |
| AZIB-CE-01 | auto-frame-07 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 |
| AZIB-CE-01 | auto-frame-07 | electrolyte_concentration | REPORTED | 2 | m | PAPER | 2 m | 4 |
| AZIB-CE-02 | auto-frame-02 | cell_configuration | REPORTED | Zn\|\|Cu | - | PANEL | Zn\|\|Cu | 7 |
| AZIB-CE-02 | auto-frame-02 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 7 |
| AZIB-CE-03 | 1 | areal_capacity | REPORTED | 1 | mAh cm-2 | FIGURE | 1 mAh cm-2 | 4 |
| AZIB-CE-03 | 1 | cell_configuration | REPORTED | Zn//Cu | - | FIGURE | Zn//Cu | 4 |
| AZIB-CE-03 | 1 | current_density | REPORTED | 1 | mA cm-2 | FIGURE | 1 mA cm-2 | 4 |
| AZIB-CE-03 | 1 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 4 |
| AZIB-CE-03 | auto-frame-01 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 6 |
| AZIB-CE-03 | auto-frame-03 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 7 |
| AZIB-CE-03 | auto-frame-04 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 4 |
| AZIB-CE-03 | auto-frame-07 | cell_configuration | REPORTED | Zn//AC | - | PANEL | Zn//AC | 7 |
| AZIB-CE-03 | auto-frame-07 | electrolyte_concentration | REPORTED | 0.5 | M | PAPER | 0.5M | 7 |
| AZIB-CE-03 | auto-frame-07 | temperature | REPORTED | -10 | °C | PANEL | -10 °C | 7 |
| AZIB-CE-04 | auto-frame-01 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 5 |
| AZIB-CE-04 | auto-frame-01 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 5 |
| AZIB-CE-04 | auto-frame-01 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 5 |
| AZIB-CE-04 | auto-frame-01 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 2 M | 5 |
| AZIB-CE-04 | auto-frame-02 | areal_capacity | CONFLICTING_EVIDENCE | None | - | FIGURE | 1 mAh cm-2 | 6 |
| AZIB-CE-04 | auto-frame-02 | cell_configuration | CONFLICTING_EVIDENCE | None | - | FIGURE | Zn\|\|Cu | 6 |
| AZIB-CE-04 | auto-frame-02 | current_density | CONFLICTING_EVIDENCE | None | - | FIGURE | 5 mA cm-2 | 6 |
| AZIB-CE-04 | auto-frame-02 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 2 M | 6 |
| AZIB-CE-05 | 1 | cell_configuration | REPORTED | Zn\|\|Cu | - | FIGURE | Zn\|\|Cu | 4 |
| AZIB-CE-05 | 1 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 1 M | 2 |
| AZIB-CE-05 | auto-01 | additive_concentration | REPORTED | 12.5 | mM | PANEL | 12.5 mM | 6 |
| AZIB-CE-05 | auto-01 | electrolyte_concentration | REPORTED | 1 | M | FIGURE | 1 M | 6 |
| AZIB-CE-05 | auto-03 | electrolyte_concentration | CONFLICTING_EVIDENCE | None | - | PAPER | 1 M | 1 |

### 4.3 Panel readiness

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
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS | 0 | 3 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | READY_FOR_CAUSAL_REVIEW | - | 10 | 3 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- READY: **5 / 15**; READY papers: **4 / 5**.
- Remaining blockers: `CURVES_MISSING_OR_UNCALIBRATED` on 9 panels and `NO_REPORTED_CONDITIONS` on 3.

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json` contains the structure and sampled points of all 5 READY panels:

- AZIB-CE-01 `MAIN_FIG_P7_04/auto-frame-05` - 9 reported slots, 1 calibrated series.
- AZIB-CE-02 `MAIN_FIG_P5_01/auto-frame-02` - 12 reported slots, 5 calibrated series.
- AZIB-CE-03 `MAIN_FIG_P20_05/auto-frame-01` - 5 reported slots, 4 calibrated series.
- AZIB-CE-03 `MAIN_FIG_P20_05/auto-frame-04` - 3 reported slots, 2 calibrated series.
- AZIB-CE-05 `MAIN_FIG_P3_04/auto-01` - 10 reported slots, 3 calibrated series.

Long strings are truncated and `condition_contexts` is dropped; no PDF, full text or screenshot.

---

## 6. Final verdict

**T59 PASS (purity gate works); T58 PARTIAL (corroboration did not fire because the PANEL context lacks panel OCR).**

1. Zero-reported fake READY is eliminated: all 5 READY panels have >= 1 resolved condition (min 3), and the L25 ACSAMI fake READY is now correctly NOT_READY.
2. The 2-point CC markers are flagged `INSUFFICIENT_PHYSICAL_POINTS`; CC stays READY on its 113-point main track.
3. T58's areal disambiguation for ACSAMI did not happen - `condition_contexts["PANEL"]` (pipeline.py:4342-4344) contains the caption clause/axis labels, not the panel OCR, so the unique-intersection rule at condition_binding.py:717-718 finds nothing. Passing the panel OCR text into that context would yield the unique `1 mAh cm-2` intersection while leaving `current_density` ambiguous (both 5 and 10 appear in OCR).
4. No regression: CEJ 674/5, Nano Letters 2 READY, AENM READY, all 18 physical series unchanged and 0 flagged.
5. Acceptance: the RC is **cleaner** than L25 (no fake READY) but has one fewer READY panel and one fewer READY paper (4/5). It is acceptable as a purity-focused RC; the remaining T58 gap is a context-wiring issue, not a logic error.

