# L21 - V5.3.8 RC (PR #84) end-to-end acceptance retest and field-level causal audit

**Locked version**: PR #84 `feat/v5.3.8-rc-causal-ce-ready-20261210` @ `2732be93b36a60605ca5ba195743936e0f22752f` (verified before running).

**Worktree**: `E:\Zinc_batters_datas\_worktrees\pr84_v538_acceptance_20261210` (detached). `PYTHONPATH=<worktree>\src;C:\Users\Administrator\AppData\Local\Temp\opencode\pr45_acceptance_20261207\ocr_deps`.

**Input**: `C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input` - identical to L17/L18/L20. All 5 PDF SHA256 values match the L7 lock (same digests as the L18/L20 evidence).

**Run** (exit 0, 5/5 `NEEDS_REVIEW`, 0 failed):
```powershell
python -m scientific_figure_data run --input-root C:\Users\Administrator\AppData\Local\Temp\opencode\l9_20261208\input --output-root C:\Users\Administrator\AppData\Local\Temp\opencode\l21_20261210\output\v538_rc_acceptance_20261210\standard_deep_temp_run_01 --all --ocr --profile example_azib_ce.yaml
```
Output root length 124 characters; long-path run completed with no regression. Elapsed 497.6 s, peak RSS 579.1 MiB, temp peak 6.4 MB. Algorithm fingerprint `8dd9d9dc...`, profile fingerprint `f09b3184...`.

---

## 1. T38-T41 effect assessment (L14 -> L17 -> L18 -> L20 -> L21, same input)

| Metric | L14 | L17 | L18 | L20 | L21 |
|---|---:|---:|---:|---:|---:|
| Panels retained in causal bundle | 30 | 14 | 13 | 13 | 13 |
| Series in bundle | 133 | 39 | 36 | 36 | 38 |
| Points in bundle | 12118 | 3464 | 2975 | 2975 | 2762 |
| Series with physical (x, y) | 14 | 1 | 0 | 1 | 8 |
| Flagged physical series | 9 | 1 | 0 | 1 | 2 |
| Condition rows (non NOT_REPORTED) | 396 | 112 | 104 | 104 | 108 |
|   CONFLICTING_EVIDENCE | 237 | 66 | 54 | 54 | 54 |
|   REPORTED | 159 | 46 | 50 | 50 | 54 |
| Panels with calibrated curve points | 4 | 1 | 0 | 1 | 2 |
| Panels READY_FOR_CAUSAL_REVIEW | 0 | 0 | 0 | 0 | 2 |
| Panels with CONFLICTING_CONDITION_EVIDENCE | 26 | 5 | 4 | 4 | 2 |
| Panels with CURVES_MISSING_OR_UNCALIBRATED | 26 | 13 | 13 | 12 | 11 |

### First READY_FOR_CAUSAL_REVIEW panels

| AZIB | panel | figure | reasons | reported slots | calibrated series | shared controls | contrast |
|---|---|---|---|---:|---:|---|---|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | - | 6 | 1 | areal_capacity, current_density | - |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | - | 16 | 7 | cell_configuration, electrolyte_concentration | data_object_identity |

Both are real CE panels with CE-like y values (AENM 94.73-97.22%, CEJ main track 94.47-96.44%).

### The previously locked CE panels and figures

| Panel | L20 status | L21 status | Outcome |
|---|---|---|---|
| CEJ `P5_01/auto-frame-02` | Y-only | **X + Y, 7 physical series, READY** | **fixed** - main track 583 points, x 94.4-1275.1, y 94.47-96.44%, x monotonic 1.0 |
| AENM `P7_04/auto-frame-05` | X + Y, x non-monotonic | **X + Y, READY** | **improved** - x monotonic fraction 0.904 -> 1.0 (T40); 71 points, y 94.73-97.22% |
| ACSAMI `P6_05/auto-frame-01` | partial Y | no calibrated series | not fixed |
| ACSAMI `P6_05/auto-frame-02` | none | no calibrated series | not fixed |
| Nano Lett `P20_05` | 0 points | 0 points | not fixed |
| Chem. Commun. `P3_04` / `P3_05` | 0 points | 0 points | not fixed |

### T38 - independent X/Y margin handling, non-blocking categorical multi-value readiness

- The CEJ panel now exports both X and Y calibration for 7 series in one panel, and the AENM panel keeps both. No condition slot is required in the profile, so multi-value categorical evidence no longer blocks a panel: the CEJ panel is READY with `cell_configuration` and `electrolyte_concentration` as shared controls.

### T39 - extend truncated plot box right

- CEJ `plot_box` is still `[38,50,348,298]`, but the X calibration now succeeds (anchors span the full widened rescue strip). The functional goal is met even though the stored box right edge was not visibly changed in this panel.

### T40 - strict monotonic raster X ordering

- AENM `auto-frame-05` x monotonic fraction went from 0.904 (`X_NOT_MONOTONIC`) to **1.0**, so the flag is gone. CEJ tracks are also monotonic.

### T41 - <=200 luminance fallback and wide-short-strip splitting

- Panel detection count rose from 30 to **34** (wide-short-strip splitting), with 13 retained and 21 skipped as non-target siblings; 0 skipped panel has CE-like OCR text.
- The <=200 fallback did not rescue the Nano Letters or Chem. Commun. panels in this run: they still export 0 physical points (see L20b for their pixel-level geometry reasons).

---

## 2. Physical (x, y) sanity scan

**8 of 38 series** carry a point with numeric physical x and y (L14 14, L17 1, L18 0, L20 1): 7 in CEJ, 1 in AENM. Total 745 physical points. 2 series are flagged, both in CEJ with `NEGATIVE_X`.

| AZIB | panel | series (tail) | pts | x_min | x_max | y_min | y_max | mono x | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| AZIB-CE-01 | auto-frame-05 | `...5_unassigned_auto_chromatic_01` | 71 | 1221 | 1796 | 94.73 | 97.22 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR01` | 583 | 94.38 | 1275 | 94.47 | 96.44 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR02` | 47 | 757 | 883.5 | 75.49 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR03` | 15 | -68.27 | -12.05 | 23.32 | 28.46 | 1.000 | `NEGATIVE_X` |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR07` | 10 | 990 | 1042 | 63.64 | 79.45 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR08` | 9 | 357.4 | 393.6 | 26.88 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...IG_P5_01_auto-frame-02_v5_TR09` | 9 | 530.1 | 574.3 | 24.11 | 27.67 | 1.000 | OK |
| AZIB-CE-02 | auto-frame-02 | `...er:marker-0dfb564912d39e2a83e5` | 1 | -80.32 | -80.32 | 96.84 | 96.84 | 0.000 | `NEGATIVE_X`, `X_CONSTANT`, `X_NOT_MONOTONIC`, `X_DECREASING_DOMINANT`, `Y_CONSTANT` |

- **Defect**: in the READY CEJ panel, `TR03` has x -68.27..-12.05 (15 points) and the marker series has x = -80.32 (1 point). Negative cycle numbers are physically impossible and indicate that fragments from an adjacent subplot are being mapped through this panel's X calibration.
- No negative y, no y above 105%/1.05, and no `OUT_OF_PROFILE_Y_BOUNDS` flag in this run.
- AZIB-CE-03, CE-04 and CE-05 still have zero physical x/y series in L21.

---

## 3. Bound-condition audit

All 108 non-`NOT_REPORTED` rows (20 distinct): **REPORTED 54, CONFLICTING_EVIDENCE 54**.

| AZIB | panel | slot | status | value | unit | level | source_span | n | verdict |
|---|---|---|---|---|---|---|---|---:|---|
| AZIB-CE-01 | auto-frame-05 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-05 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-05 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | areal_capacity | REPORTED | 1 | mAh cm-2 | PANEL | 1 mAh cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-01 | auto-frame-07 | cell_configuration | CONFLICTING_EVIDENCE | None | - | PANEL | Zn-P\|\|Cu | 3 | **UNBOUND_CONFLICT** |
| AZIB-CE-01 | auto-frame-07 | current_density | REPORTED | 5 | mA cm-2 | PANEL | 5 mA cm-2 | 4 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | cell_configuration | REPORTED | Zn\|\|Cu | - | PANEL | Zn\|\|Cu | 9 | **CORRECT_PLAUSIBLE** |
| AZIB-CE-02 | auto-frame-02 | electrolyte_concentration | REPORTED | 1 | M | PAPER | 1 M | 9 | **CORRECT_PLAUSIBLE** |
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

- All 54 REPORTED rows are plausible (value in span, unit matches slot).
- 54 conflicts remain (unchanged from L18/L20): AENM `cell_configuration` (`Zn-P||Cu`, 6 rows) and ACSAMI `areal_capacity` / `current_density` / `cell_configuration` (48 rows).
- No temperature row and no `room temperature -> EXPLICIT_ABSENT` row in this run.

---

## 4. Panel readiness (13 panels)

| AZIB | panel | figure | causal_readiness | reasons | reported slots | calibrated series |
|---|---|---|---|---|---:|---:|
| AZIB-CE-01 | auto-frame-05 | MAIN_FIG_P7_04 | READY_FOR_CAUSAL_REVIEW | - | 6 | 1 |
| AZIB-CE-01 | auto-frame-07 | MAIN_FIG_P7_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 6 | 0 |
| AZIB-CE-02 | auto-frame-02 | MAIN_FIG_P5_01 | READY_FOR_CAUSAL_REVIEW | - | 16 | 7 |
| AZIB-CE-03 | auto-01 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | auto-02 | MAIN_FIG_P20_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P12_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-03 | 1 | SI_FIG_P17_10 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 3 | 0 |
| AZIB-CE-04 | auto-frame-01 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-04 | auto-frame-02 | MAIN_FIG_P6_05 | NOT_READY_UNRESOLVED_CONDITIONS | CONFLICTING_CONDITION_EVIDENCE, NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | auto-01 | MAIN_FIG_P3_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 2 | 0 |
| AZIB-CE-05 | auto-03 | MAIN_FIG_P3_05 | NOT_READY_UNRESOLVED_CONDITIONS | NO_REPORTED_CONDITIONS, CURVES_MISSING_OR_UNCALIBRATED | 0 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P10_04 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |
| AZIB-CE-05 | 1 | SI_FIG_P11_05 | NOT_READY_UNCALIBRATED_CURVES | CURVES_MISSING_OR_UNCALIBRATED | 1 | 0 |

- `READY_FOR_CAUSAL_REVIEW`: **2 / 13** (L14 0/30, L17 0/14, L18 0/13, L20 0/13).
- Remaining reasons: CONFLICTING_CONDITION_EVIDENCE=2, CURVES_MISSING_OR_UNCALIBRATED=11, NO_REPORTED_CONDITIONS=5.
- The other 11 panels are blocked by uncalibrated curves (11), missing reported conditions (5) and condition conflicts (2).

---

## 5. Redacted real sample

`CAUSAL_BUNDLE_SAMPLE_REDACTED.json`:

- AZIB-CE-01 (AENM) `MAIN_FIG_P7_04/auto-frame-05` - READY, 3 series, 1 dual-calibrated CE series (71 points, y 94.73-97.22%).
- AZIB-CE-02 (CEJ) `MAIN_FIG_P5_01/auto-frame-02` - READY, 8 series, 7 dual-calibrated (main track 583 points, x 94.4-1275.1, y 94.47-96.44%).

Full panel structure, all bound conditions, `shared_controls`, `contrast_variables` and first/last 5 real points per curve are kept; long strings are truncated and `condition_contexts` dropped. No PDF, full text or screenshot.

---

## 6. Final verdict: is this ready for `main`?

**CONDITIONAL PASS - the minimum merge bar is met, but this is not a clean 5/5 CE acceptance.**

Supports merging:

1. First real `READY_FOR_CAUSAL_REVIEW` panels: 2 (AENM and CEJ), both true CE panels with plausible CE values, shared controls, and (CEJ) contrast variables.
2. No fabrication: tracks are real source pixels, monotonic X ordering is enforced (AENM 1.0), and no negative/over-range y appears.
3. The headless long-path run is stable (exit 0, 497.6 s, 579 MiB peak, 124-character output root).

Blocks a clean acceptance:

1. **Negative X in a READY panel**: CEJ `TR03` (15 points, x -68..-12) and a marker (1 point, x -80) are physically impossible and show cross-subplot contamination that the readiness gate does not reject.
2. **Coverage**: 3 of 5 CE papers (Nano Letters, ACSAMI, Chem. Commun.) still export zero physical points, and 11 of 13 panels are not READY.
3. **Condition ambiguity**: 54 conflicting bindings remain in AENM/ACSAMI.

Recommendation: **GO for `main` only if the bar is 'first real CE panels are causally ready with no regression'**; **HOLD if the bar is 'all 5 CE papers produce calibrated CE curves'**. Before the next release I would at minimum reject non-positive X series (or split the CEJ crop) so a READY panel cannot contain negative cycle numbers.

