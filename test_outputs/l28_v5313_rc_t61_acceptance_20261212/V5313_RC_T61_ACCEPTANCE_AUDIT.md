# L28 - V5.3.13 RC + T61 (PR #104 @ 1815139) final acceptance audit

**Locked SHA**: `1815139251837e8b88b3168c394d85390a4655c7` - detached worktree checked out and
`git rev-parse HEAD` returned the full 40-character SHA: **PASS**.

**Run**: 5 papers, exit 0, 5/5 `NEEDS_REVIEW`, 0 failed, 446.4 s, peak RSS 553.8 MiB, output root
129 characters (long-path no regression). Same 5 AZIB CE papers and input package as L14-L27; all 5 PDF
SHA256 values match the L7 lock.

> Note: a first run into `standard_deep_temp_run_01` processed only 1 paper because the resource guard
> skipped 4 (`unexamined_due_to_resource_pressure=4`, `selection_scan_complete=false`). After memory was
> available the complete run was repeated with `--min-free-memory-mb 256` into `standard_deep_temp_run_02`
> (5/5 eligible, 5/5 completed, 0 skipped). This audit uses run_02.

---

## 1. L27 -> L28 core comparison

| Metric | L27 (d8e7fc3) | L28 (1815139) | Delta |
|---|---:|---:|---:|
| Retained panels | 15 | 15 | 0 |
| Series | 60 | 60 | 0 |
| Points | 3,773 | 3,773 | 0 |
| Physical series | 18 | 18 | 0 |
| Flagged physical series | 0 | 0 | 0 |
| **READY panels** | 5 | **6** | +1 |
| **READY papers (of 5)** | 4 | **5** | +1 |
| Panels with calibrated curves | 6 | 6 | 0 |
| REPORTED condition rows | 108 | 122 | +14 |
| CONFLICTING_EVIDENCE rows | 53 | 41 | -12 |

L25 -> L28 on READY: `6 (with 1 fake) -> 5 -> 5 -> 6 (all clean)`.

## 2. ACSAMI `AZIB-CE-04 / MAIN_FIG_P6_05 / auto-frame-02` slot-by-slot

| Slot | Status | Value / unit | Source level | `corroborated_by` |
|---|---|---|---|---|
| `areal_capacity` | **REPORTED** | **1 mAh cm-2** | FIGURE | **PANEL** |
| `current_density` | **REPORTED** (red line violated) | **5 mA cm-2** | FIGURE | **PANEL** |
| `cell_configuration` | CONFLICTING_EVIDENCE | None | FIGURE | None |
| `electrolyte_concentration` | CONFLICTING_EVIDENCE | None | PAPER | None |
| `additive_concentration` | NOT_REPORTED | None | - | None |

- Panel: **`READY_FOR_CAUSAL_REVIEW`**, `reported_condition_slot_count = 12`, warnings
  `OPTIONAL_CONDITION_MULTI_VALUE`, `OPTIONAL_CATEGORICAL_MULTI_VALUE`.
- **PASS - `areal_capacity` disambiguated**: `REPORTED 1 mAh cm-2`, `source_level="FIGURE"`,
  `corroborated_by="PANEL"` - exactly the acceptance target.
- **PASS - no OCR noise pollution**: `electrolyte_concentration` is still `CONFLICTING_EVIDENCE`; there is
  no `REPORTED 0.1 M`, although `PANEL_OCR` contains `0.1 M`.
- **FAIL - `current_density` was falsely disambiguated**: it is `REPORTED 5 mA cm-2`, but the panel OCR
  contains `10 mA cm2` as well as `5 mA cm-2`. The unit matcher returns `(10, 'mA cm2')` for the OCR token
  but `(10, 'mA cm-2')` for the FIGURE candidate, so the two `10` entries do not intersect and the
  unique-intersection rule sees only `5`. This is a unit-string canonicalization defect, not genuine
  panel evidence that only 5 mA cm-2 exists.

## 3. T59 purity and no-regression checks

| Check | Result |
|---|---|
| All READY panels `reported_condition_slot_count >= 1` | **PASS** - 6 READY panels, minimum 3 |
| Zero fake READY | **PASS** - all six have resolved conditions |
| CC `auto-01` 2-point markers `INSUFFICIENT_PHYSICAL_POINTS` | **PASS** - 2 markers flagged |
| CC `auto-01` READY via 113-point main track + PANEL `12.5 mM` | **PASS** |
| CEJ `auto-frame-02` 674 points / 5 physical | **PASS** (unchanged) |
| Nano Letters 2 READY panels | **PASS** |
| AENM `auto-frame-05` READY, `unit="m"` | **PASS** |
| Physical series flagged | **PASS** - 18 series, 0 flagged |

READY panels: AENM `auto-frame-05` (9 reported), CEJ `auto-frame-02` (12), Nano Letters `auto-frame-01` (5),
`auto-frame-04` (3), ACSAMI `auto-frame-02` (12), Chem. Commun. `auto-01` (10).

## 4. Condition binding

163 non-`NOT_REPORTED` rows, 33 distinct: REPORTED 122, CONFLICTING_EVIDENCE 41. The remaining conflicts are
ACSAMI `cell_configuration` / `electrolyte_concentration` and AENM `cell_configuration`; all 122 REPORTED
values are plausible (value in span, unit matches the slot). `temperature = -10 °C` (7 series) and
`cell_configuration = Zn//AC` are bound on a Nano Letters panel without calibrated curves.

## 5. Final assessment

**CONDITIONAL GO.** The stated acceptance target is reached: **6/15 READY, 5/5 papers, zero fake READY**,
with no OCR-noise pollution of the electrolyte slot and no physical-curve regression (18 series, 0 flagged).
One red-line check fails: `current_density` on ACSAMI was resolved to `5 mA cm-2` even though the panel OCR
also contains `10 mA cm2`. Before an unconditional `main` sign-off, the unit keys should be canonicalized
(e.g. `mA cm2` == `mA cm-2`) so the intersection for `current_density` is `{5, 10}` and the slot stays
`CONFLICTING_EVIDENCE` as required.

## 6. Integrity

Read-only: no source, test or configuration was modified; only
`test_outputs/l28_v5313_rc_t61_acceptance_20261212/` was added. The sample is redacted. No PDF, full text or
screenshot is committed. The original workspace and `stash@{0}` were not touched.
