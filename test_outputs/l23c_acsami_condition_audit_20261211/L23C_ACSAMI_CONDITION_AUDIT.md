# L23c - ACSAMI `AZIB-CE-04` / `MAIN_FIG_P6_05 / auto-frame-02` condition audit

**Scope**: read-only inspection of the L23 V5.3.10 RC output (`PR #92` @ `42d7ab4`). No source, test or
configuration was modified. Only slot names, values, units and source levels are reported - no paper text.
Full machine-readable detail is in `L23C_SLOT_CANDIDATES.json`.

---

## 1. Candidate values per slot and source level (value + unit only)

| Slot | PAPER | FIGURE | PANEL | SERIES | Bound result |
|---|---|---|---|---|---|
| `current_density` | `1 A g`, `2 A g` | - | - | - | `CONFLICTING_EVIDENCE` at FIGURE: `5 mA cm-2` vs `10 mA cm-2` |
| `areal_capacity` | - | - | - | - | `CONFLICTING_EVIDENCE` at FIGURE: `1 mAh cm-2` vs `10 mAh cm-2` |
| `cell_configuration` | `Zn\|\|Cu`, `Zn\|\|MnO2`, `Zn\|\|Ti`, `Zn\|\|Zn` | `Zn\|\|Cu`, `Zn\|\|Ti`, `Zn\|\|Zn` | - | - | `CONFLICTING_EVIDENCE` at FIGURE |
| `electrolyte_concentration` | `0.2 M`, `2 M` | - | - | - | `NOT_REPORTED` |
| `additive_concentration` | `1 mm`, `12 mm` | - | - | - | `NOT_REPORTED` |

Context text present: PAPER 24,000 chars, FIGURE 388 chars, PANEL 47 chars, SERIES absent. Only values/units are
listed above; no context text is retained.

Paper-level `linked_unresolved_paper_conditions` also carry `mA/cm2` values `5`, `10` and `mol/L` values
`1`, `10`, `142.7`, `150`, `157.2`, `2/10`, `240` - all with `condition_scope = UNRESOLVED`.

---

## 2. Answers

### 2.1 Why are `electrolyte_concentration` / `additive_concentration` not REPORTED even at PAPER level?

**`electrolyte_concentration` - not a regex miss.** The PAPER text yields `0.2 M` and `2 M`, and the linked
unresolved paper conditions add `1 M`, `10 M` and several misparsed `mol/L` values (`142.7`, `150`, `157.2`,
`240`). That is many paper-wide concentrations with no way to attribute one to this panel/experiment, so they stay
in `linked_unresolved_paper_conditions` with `condition_scope = UNRESOLVED` and the slot never binds
(`NOT_REPORTED`, no panel-scoped value). It is a **multi-value / unresolved-scope problem**, not a pattern miss.

**`additive_concentration` - effectively no real hit.** The only PAPER matches are `1 mm` and `12 mm`: the unit
pattern `(?i)mM\b` is case-insensitive, so it also matches **millimetres**. No `mM`/`wt%`/`mg mL-1` additive
condition is linked. The slot is `NOT_REPORTED` because there is no real additive concentration in the paper text
(plus the `mm` false positive).

### 2.2 What condition values are in the `auto-frame-02` panel OCR text, and can they map 1:1 to the legal curves?

Panel OCR numeric/unit tokens: **`0.1 M`, `1 mAh cm-2`, `2 mA cm-2`, `5 mA cm-2`, `10 mA cm2`**.

The OCR text (630 chars) is **identical for 6 of the 7 series** in the panel (the marker series has empty text),
so it is panel-shared evidence. It contains the same competing values that cause the FIGURE-level conflicts
(`5` vs `10 mA cm-2`, `1` vs `10 mAh cm-2`), i.e. it describes several sub-conditions drawn in one panel.
**It cannot be mapped 1:1 to the individual legal curves** - there is no per-curve OCR text, and the tokens are
not attached to a specific trace.

---

## 3. Fix recommendations (code-line level)

| # | Location | Change |
|---|---|---|
| F1 | `condition_binding.py` paper-level concentration binding | Scope paper-wide concentrations with the existing `context_anchor_patterns` and, when several values survive, emit `CONFLICTING_EVIDENCE` with the candidate set instead of silently leaving `NOT_REPORTED` (the values are already extracted, just unresolved). |
| F2 | `configs/profiles/example_azib_ce.yaml` `additive_concentration.unit_patterns` / `extraction_regexes` | `(?i)mM\b` also matches `mm`; make the M case-sensitive (e.g. `(?-i:mM)\b`) or require a non-letter boundary before it. |
| F3 | `condition_binding.py` FIGURE-level inheritance | `cell_configuration` inherits `Zn\|\|Cu`, `Zn\|\|Ti`, `Zn\|\|Zn` from the figure. The T33/T45 clause binding should scope the value to the panel's caption clause (CE panel = `Zn\|\|Cu`) instead of marking a conflict. |
| F4 | `exporter.py` conflict handling for `current_density` / `areal_capacity` | Both are figure-level multi-valued (`5`/`10 mA cm-2`, `1`/`10 mAh cm-2`). Use the per-panel OCR overlap (panel OCR has all four values) or the caption subclause to choose; otherwise keep the explicit conflict. |
| F5 | `axis_text.py` / `exporter.py` Y-range guard | The 125.95% series is still exported in this RC (T50 is not part of `42d7ab4`); a Y-range guard at export would quarantine it. |

## 4. Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/l23c_acsami_condition_audit_20261211/`.
- `L23C_SLOT_CANDIDATES.json` contains slot names, numeric values, units and source levels only - no paper text.
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
