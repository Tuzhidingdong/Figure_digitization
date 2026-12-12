# L25b - Purity forensics: ACSAMI conflicts, AENM `2 m` unit, READY low-y fragments

**Scope**: read-only analysis of the L25 V5.3.12 RC output (source `57bee02f17a451cd7cfc7f60bf23ea55031f97e3`).
No source, test or configuration was modified. Evidence phrases are truncated to <= 120 characters. No PDF,
full text or screenshot is included. Structured data is in `L25B_FORENSICS_SUMMARY.json`.

---

## 1. ACSAMI `AZIB-CE-04` / `MAIN_FIG_P6_05 / auto-frame-02` - all-conflict root cause

The panel contains 16 series. All four core slots return `CONFLICTING_EVIDENCE`:

| Slot | Candidates (raw, occurrences) | Source level | Panel OCR |
|---|---|---|---|
| `areal_capacity` | `1 mAh cm-2` x12, `10 mAh cm-2` x12 | FIGURE (caption) | `1 mAh cm-2` |
| `cell_configuration` | `Zn||Cu` x6, `Zn||Ti` x6, `Zn||Zn` x6 | FIGURE (caption) | none |
| `current_density` | `5 mA cm-2` x12, `10 mA cm-2` x12 | FIGURE (caption) | `2`, `5`, `10 mA cm-2` |
| `electrolyte_concentration` | `2 M` x18, `0.2 M` x6 | PAPER (body) | `0.1 M` (noise) |

### 1.1 Redacted context windows (<= 120 chars)

- `areal_capacity`: `||Zn symmetric cells under (d) 5 mA cm−2 and 1 mAh cm−2, and (e) 10 mA cm−2 and 10 mAh cm−2.`
- `cell_configuration`: `Performance of NDs-GF and GF separators in Zn||Cu asymmetric cells (a) the Coulombic efficienc`
- `cell_configuration`: `HER performance of different Zn||Ti asymmetric cells. The cycling performance of`
- `current_density`: `under (d) 5 mA cm−2 and 1 mAh cm−2, and (e) 10 mA cm−2 and 10 mAh cm−2.`
- `electrolyte_concentration`: `dissolved in deionized water (10 mL) to form a 2 M ZnSO4 electrolyte. In addition, the MnSO4·H2`
- `electrolyte_concentration`: `as a mixed electrolyte of 2 M ZnSO4 and 0.2 M MnSO4, which as the electrolyte for the Zn||`

### 1.2 Code path (exact lines)

`src/scientific_figure_data/condition_binding.py`:

- `595-615`: every regex match in the level text is collected into `value_matches` (unit stored at `612`, original case preserved).
- `617-619`: `distinct_values = {_normalized_value(item["value"], item["unit"]) ...}` (unit casefolded only for the key, `458`).
- `620`: `if len(distinct_values) > 1 or (absent_spans and value_matches):`
- `625`: `"status": "CONFLICTING_EVIDENCE"`, `value`/`unit` set to `None`.

Root cause: binding is evaluated per **level** over the whole caption/body, with no per-subplot clause scoping before the distinct-value count.

### 1.3 Key judgement

| Slot | Judgement | Evidence |
|---|---|---|
| `cell_configuration` | **unique true value for this panel** (`Zn||Cu`) | caption assigns Zn||Cu to (a) CE, Zn||Ti to HER, Zn||Zn to (d)/(e) |
| `areal_capacity` | **unique true value** (`1 mAh cm-2`) | caption gives 1 for (d), 10 for (e); panel OCR shows only 1 |
| `electrolyte_concentration` | **false conflict - different solutes** | `2 M ZnSO4` and `0.2 M MnSO4` coexist; primary is 2 M |
| `current_density` | **genuine multi-condition / contrast** | caption gives 5 for (d), 10 for (e); panel OCR contains both |

So two slots can be disambiguated to `REPORTED` with generic rules (caption-clause scoping + panel-OCR corroboration), one is a different-solute artefact, and one is a real contrast variable.

---

## 2. AENM `AZIB-CE-01` - `electrolyte_concentration = 2 m` unit verification

- 3 binding hits, all `REPORTED`, value `2`, unit `m`, `source_level=PAPER`, raw span `2 m`.
- The paper text contains exactly **2 occurrences of `2 m`** and **0 occurrences of `2 M`**:
  - `current densities of the three electrodes in 2 m ZnSO4 were investigated by Tafel curve (Figu`
  - `of Zn-P, Ni-AA@Zn and Sn-AA@Zn anodes in the 2 m ZnSO4 electrolyte; f) The Tafel curves of Zn`
- **Judgement: genuine lowercase `m` in the source text.** It is not produced by case folding, OCR or a regex
  rewrite - the source literally writes `2 m ZnSO4` (molality notation). Whether the authors meant molarity is
  an upstream authoring question, not a binding bug.
- Code lines:
  - `configs/profiles/example_azib_ce.yaml:81` (slot), `:83` (`unit_patterns: ['(?i)mol\s*/\s*L', '(?i)M\b', '(?i)m\b']`), `:84` (extraction regex).
  - `condition_binding.py:458` (casefold only for the normalized key) and `:612` (stored unit keeps source case).

---

## 3. READY-panel low-y fragment inventory (6 READY panels, 18 physical series)

| AZIB | Panel | Series tail | Pts | x range | y range | mono x | Flag |
|---|---|---|---:|---|---|---:|---|
| CE-01 | auto-frame-05 | assigned_auto_chromatic_01 | 71 | 1220.99..1796.16 | 94.73..97.22 | 1.00 | - |
| CE-02 | auto-frame-02 | P5_01_auto-frame-02_v5_TR01 | 583 | 94.38..1275.1 | 94.47..96.44 | 1.00 | - |
| CE-02 | auto-frame-02 | P5_01_auto-frame-02_v5_TR02 | 47 | 757.03..883.53 | 75.49..79.45 | 1.00 | - |
| CE-02 | auto-frame-02 | P5_01_auto-frame-02_v5_TR07 | 10 | 989.96..1042.17 | 63.64..79.45 | 1.00 | - |
| CE-02 | auto-frame-02 | P5_01_auto-frame-02_v5_TR08 | 9 | 357.43..393.57 | 26.88..27.67 | 1.00 | LOW_Y_MAX_LT_50 |
| CE-02 | auto-frame-02 | P5_01_auto-frame-02_v5_TR09 | 9 | 530.12..574.3 | 24.11..27.67 | 1.00 | LOW_Y_MAX_LT_50 |
| CE-03 | auto-frame-01 | P20_05_auto-frame-01_v5_TR01 | 184 | 3.62..343.89 | 89.91..89.97 | 1.00 | - |
| CE-03 | auto-frame-01 | P20_05_auto-frame-01_v5_TR02 | 50 | 25.34..161.09 | 95.32..95.99 | 1.00 | - |
| CE-03 | auto-frame-01 | P20_05_auto-frame-01_v5_TR03 | 21 | 25.34..88.69 | 95.54..96.16 | 1.00 | - |
| CE-03 | auto-frame-01 | P20_05_auto-frame-01_v5_TR04 | 17 | 173.76..222.62 | 88.67..89.29 | 1.00 | - |
| CE-03 | auto-frame-04 | P20_05_auto-frame-04_v5_TR02 | 89 | 176.84..295.07 | 97.12..97.4 | 1.00 | - |
| CE-03 | auto-frame-04 | P20_05_auto-frame-04_v5_TR03 | 87 | 175.92..294.15 | 97.1..97.43 | 1.00 | - |
| CE-04 | auto-frame-02 | chromatic_01_branch_03 | 207 | 227.86..796.74 | 97.35..100.21 | 1.00 | - |
| CE-04 | auto-frame-02 | chromatic_01_branch_04 | 407 | 1192.49..1865.81 | 17.27..80.19 | 1.00 | WIDE_RANGE_NON_CE_LIKE |
| CE-04 | auto-frame-02 | chromatic_01_branch_05 | 162 | 1318.91..1656.94 | 67.61..90.49 | 1.00 | - |
| CE-05 | auto-01 | assigned_auto_chromatic_01 | 113 | 1.84..103.48 | 81.37..95.84 | 1.00 | - |
| CE-05 | auto-01 | marker-4a105ba10a5bf2e6ac1e | 2 | 1.84..14.98 | 20.56..55.5 | 1.00 | TINY_POINT_COUNT |
| CE-05 | auto-01 | marker-549ff224cd4183e87408 | 2 | 1.84..14.91 | 8.12..76.13 | 1.00 | TINY_POINT_COUNT, WIDE_RANGE_NON_CE_LIKE |

- **No series has `y_max < 20`.** The lowest `y_max` values are the two CEJ fragments (26.88 / 27.67) and the two CC 2-point markers.
- The main tracks are unaffected: AENM 94.7-97.2, CEJ 94.5-96.4, Nano Letters 89.9-90.0, ACSAMI 97.3-100.2, Chem. Commun. 81.4-95.8.
- The fragments still pollute the causal bundle: the READY gate accepts a panel when any one series calibrates, and 2-point markers are exported as series. Suggested rule: require a minimum point count and a CE-plausibility band per series before counting it toward readiness.

---

## 4. Fix recommendations (code-line level)

| # | Location | Change |
|---|---|---|
| F1 | `condition_binding.py:617-632` | Scope FIGURE candidates per `_PANEL_MARKER` clause before counting distinct values; attach each clause to its panel label. |
| F2 | `condition_binding.py:595-615` | Corroborate numeric candidates with the panel OCR text; prefer a candidate that appears in the panel OCR (areal `1 mAh cm-2`). |
| F3 | `condition_binding.py:458` | Keep the unit case for `m` vs `M` in the distinct-value key; today `2 m` and `2 M` collapse to the same key. |
| F4 | `configs/profiles/example_azib_ce.yaml:83-84` | Consider a separate `molality` unit or an explicit `m` -> molality policy, and flag mixed `m`/`M` evidence instead of silently normalizing. |
| F5 | `exporter.py` readiness gate | Require a minimum per-series point count and a CE-plausibility band before a series counts toward READY; keep 2-point markers out of causal bundles. |

## 5. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l25b_purity_forensics_20261212/`.
- `L25B_FORENSICS_SUMMARY.json` contains only slot names, numeric values, units, coordinates and diagnostics
  (longest string 99 chars). No paper text and no absolute local paths.
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
