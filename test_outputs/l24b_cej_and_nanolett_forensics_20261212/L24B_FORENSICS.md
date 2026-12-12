# L24b - CEJ coverage regression (L23 vs L24) and Nano Letters condition inheritance gap

**Scope**: read-only comparison of L23 (`PR #92` @ `42d7ab4`) and L24 (`PR #97` @ `98162aa`) local outputs.
No source, test or configuration was modified. Only coordinates, slot values and diagnostics are reported.
Machine-readable detail is in `L24B_DIAGNOSTICS.json`.

---

## 1. CEJ `AZIB-CE-02` / `MAIN_FIG_P5_01`: 673 points / 5 physical curves -> 18 points / 2

### 1.1 Panels produced in each run

**L23** - `panel_count=7`, `panel_budget_source=CAPTION_PANEL_LABELS`, caption labels `A B C D E F H`,
`expected_panel_count=7`:

| panel_id | bbox | plot_box | label | profile filter |
|---|---|---|---|---|
| `auto-frame-01` | `[870,22,1288,290]` | `[106,38,368,230]` | A | SKIPPED |
| **`auto-frame-02`** | `[0,16,760,364]` | `[38,50,348,298]` | B | **RETAINED** |
| `auto-frame-03` | `[916,276,1337,556]` | `[106,40,380,240]` | C | SKIPPED |
| `auto-frame-04` | `[6,370,957,594]` | `[368,32,864,192]` | D | SKIPPED |
| `auto-frame-05` | `[581,462,1330,694]` | `[45,33,329,199]` | E | SKIPPED |
| `auto-frame-06` | `[910,753,1337,1040]` | `[1,41,387,246]` | F | SKIPPED |
| `auto-frame-07` | `[0,849,911,1025]` | `[122,25,910,151]` | H | SKIPPED |

**L24** - `panel_count=8`, `panel_budget_source=CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND`,
`caption_panel_count_upper_bound=8`, `expected_panel_count=None`:

| panel_id | bbox | plot_box | label | profile filter |
|---|---|---|---|---|
| **`auto-frame-01`** | `[3,4,760,366]` | `[117,52,561,310]` | A | **RETAINED** |
| `auto-frame-02` | `[870,16,1239,316]` | `[106,44,326,264]` | B | SKIPPED |
| `auto-frame-03` | `[916,280,1337,554]` | `[106,36,380,236]` | C | SKIPPED |
| `auto-frame-04` | `[6,370,957,594]` | `[368,32,864,192]` | D | SKIPPED |
| `auto-frame-05` | `[581,462,995,694]` | `[45,33,329,199]` | E | SKIPPED |
| `auto-frame-06` | `[1006,516,1337,780]` | `[40,38,290,226]` | F | SKIPPED |
| `auto-frame-07` | `[910,753,1337,1040]` | `[1,41,387,246]` | H | SKIPPED |
| `auto-frame-08` | `[0,849,911,1025]` | `[122,25,910,151]` | `auto-frame-08` | SKIPPED |

### 1.2 Answer

**The `profile_prefilter` did not filter the panel.** In both runs `profile_prefilter_audit.json` matches only
`MAIN_FIG_P5_01` (`POSITIVE_PATTERN_MATCH`, `CAPTION_ONLY`) with `matched_panel_ids: []` - no panel is removed by
the prefilter, and the CE panel is retained in both runs.

**T51 changed the segmentation.** The caption letter-span expansion moved the budget from `CAPTION_PANEL_LABELS`
(7) to `CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND` (8), which changed panel ordering/IDs and the CE panel's
`plot_box` from `[38,50,348,298]` to `[117,52,561,310]` (same region, different frame).

**Consequence**: the retained panel's extracted series collapse from one 673-row track spanning pixel
`x 86-755 / y 53-238` (L23) to an 18-row fragment at `x 295-403 / y 239-248` (L24). The 583-point main track is no
longer part of the retained panel's series. This is a geometry / series-selection effect of the T51 split, not a
prefilter removal.

---

## 2. Nano Letters `AZIB-CE-03` / `MAIN_FIG_P20_05`: why are all conditions `NOT_REPORTED`?

### 2.1 Slot candidates by level (slot name, value, unit only)

| Panel | Slot | Scope | Bound | PAPER | FIGURE | PANEL |
|---|---|---|---|---|---|---|
| `P20_05/auto-frame-01` | `areal_capacity` | panel | `NOT_REPORTED` | - | - | - |
| | `current_density` | panel | `NOT_REPORTED` | - | - | - |
| | `cell_configuration` | figure | `NOT_REPORTED` | `Zn//Cu`, `Zn//Zn`, `DMF/H2O`, `H2O/DMF` | - | - |
| | `electrolyte_concentration` | paper | `NOT_REPORTED` | `0.5 M` | - | - |
| | `temperature` | paper | `NOT_REPORTED` | `-30 °C`, `40 °C` | - | - |
| `P20_05/auto-frame-04` | all five | same | `NOT_REPORTED` | same | - | - |
| `SI_FIG_P12_04/1` | `areal_capacity` | panel | **REPORTED `1 mAh cm-2`** | - | - | - |
| | `current_density` | panel | **REPORTED `1 mA cm-2`** | - | - | - |
| | `cell_configuration` | figure | **REPORTED `Zn//Cu`** | `Zn//Cu`, `Zn//Zn`, ... | `Zn//Cu` | - |
| | `electrolyte_concentration` | paper | `NOT_REPORTED` | `0.5 M` | - | - |
| | `temperature` | paper | `NOT_REPORTED` | `-30 °C`, `40 °C` | - | - |

### 2.2 Answer

It is not one single cause - it depends on the slot's `inheritance_scope`:

1. **`areal_capacity` / `current_density` (scope `panel`)**: `MAIN_FIG_P20_05`'s caption and the OCR of `auto-frame-01/04` contain no values, so there is nothing to bind. `SI_FIG_P12_04` binds them because its **panel OCR** contains `1 mAh cm-2` / `1 mA cm-2`. Panel-scoped slots deliberately do not inherit from the paper text, so the PAPER-level numbers cannot reach them.
2. **`cell_configuration` (scope `figure`)**: `MAIN_FIG_P20_05`'s caption does not state a cell type (`FIGURE` empty); `SI_FIG_P12_04`'s caption contains `Zn//Cu`, which is why it binds there.
3. **`electrolyte_concentration` (scope `paper`)**: the PAPER context contains `0.5 M` in both cases, yet the slot is `NOT_REPORTED` everywhere - this is a genuine paper-scope inheritance/binding gap worth a separate fix.
4. **`temperature` (scope `paper`)**: PAPER has two competing values (`-30 °C`, `40 °C`), so leaving it unresolved is correct; the `-10 °C` bound on `auto-frame-07` came from panel-specific evidence.

---

## 3. Fix recommendations (code-line level)

| # | Location | Change |
|---|---|---|
| F1 | `panel_segmentation.py` caption-range expansion (`CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND`) | Add a stability regression asserting the CE panel's `plot_box` and extracted point count do not collapse when the budget source changes from caption labels to the span upper bound. |
| F2 | `condition_binding.py` paper-scope binding | The unique PAPER `0.5 M` should bind (or be rejected with an explicit reason). Check the context anchor/exclude evaluation for the paper-scope path. |
| F3 | `profiles.py` `inheritance_scope` | If CE-panel areal/current are meant to come from paper text, `panel` scope is by design too strict; otherwise document that only caption/panel OCR can supply them. |
| F4 | `pipeline.py` panel condition attribution | `auto-frame-07` receives `-10 °C` / `Zn//AC` while the calibrated `auto-frame-01/04` receive nothing; use the T51/T33 caption clause to attach conditions to the correct panel. |

## 4. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l24b_cej_and_nanolett_forensics_20261212/`.
- `L24B_DIAGNOSTICS.json` contains only coordinates, slot values/units and diagnostics - no image data and no
  paper text.
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
