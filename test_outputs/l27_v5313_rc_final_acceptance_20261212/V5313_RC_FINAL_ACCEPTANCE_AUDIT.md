# L27 - V5.3.13 final RC (PR #104 + T60) acceptance audit

**Locked version**: `feat/v5.3.13-rc-purity-and-corroboration-20261212` @ `d8e7fc353a4d82d2eed44a890909522ede9b6ab3`
(SHA gate: detached worktree checked out and `git rev-parse HEAD` returned the full 40-character SHA - **PASS**).

**Run**: 5 papers, exit 0, 5/5 `NEEDS_REVIEW`, 0 failed, 429.0 s, peak RSS 555.0 MiB, output root 131
characters (long-path no regression). Same 5 AZIB CE papers and input package as L14-L26; all 5 PDF SHA256
values match the L7 lock.

---

## 1. L25 -> L26 -> L27 comparison

| Metric | L25 (PR #101) | L26 (PR #104 @ 58ce087) | L27 (PR #104 @ d8e7fc3) |
|---|---:|---:|---:|
| Retained panels | 15 | 15 | 15 |
| Series | 60 | 60 | 60 |
| Points | 3,773 | 3,773 | 3,773 |
| Physical series | 18 | 18 | 18 |
| Flagged physical series | 0 | 0 | 0 |
| READY panels | 6 | 5 | 5 |
| READY papers (of 5) | 5 | 4 | 4 |
| Panels with calibrated curves | 6 | 6 | 6 |
| CONFLICTING_EVIDENCE rows | 53 | 53 | 53 |
| REPORTED rows | 108 | 108 | 108 |

L27 is field-for-field identical to L26 on the 5-paper audit. The only change is internal: T60 now wires
`PANEL_OCR` into the corroboration context (`pipeline.py`, `condition_contexts["PANEL_OCR"]`) and adds the
noise-isolation tests.

## 2. ACSAMI `AZIB-CE-04 / MAIN_FIG_P6_05 / auto-frame-02` slot-by-slot

| Slot | Status | Value / unit | Source level | `corroborated_by` |
|---|---|---|---|---|
| `areal_capacity` | **CONFLICTING_EVIDENCE** | None | FIGURE | None |
| `current_density` | **CONFLICTING_EVIDENCE** | None | FIGURE | None |
| `cell_configuration` | **CONFLICTING_EVIDENCE** | None | FIGURE | None |
| `electrolyte_concentration` | **CONFLICTING_EVIDENCE** | None | PAPER | None |
| `additive_concentration` | NOT_REPORTED | None | - | None |

- Panel readiness: `NOT_READY_UNRESOLVED_CONDITIONS` (`NO_REPORTED_CONDITIONS`), reported slots = **0**.
- **`areal_capacity` was NOT disambiguated to `REPORTED 1 mAh cm-2`.** ACSAMI did **not** regain READY.
- **Red line - no OCR noise pollution**: `electrolyte_concentration` is still `CONFLICTING_EVIDENCE` and is
  **not** `REPORTED 0.1 M`, even though `PANEL_OCR` contains `0.1 M`. `current_density` also stays
  `CONFLICTING_EVIDENCE` (not falsely resolved).

**Why the corroboration still did not fire (precise)**: T60's wiring works - the stored
`condition_contexts["PANEL_OCR"]` is 630 chars and contains `1 mAh cm-2` (4x), while the FIGURE candidates are
`1 mAh cm−2` and `10 mAh cm−2`. But no unique-intersection binding is produced: the FIGURE text uses the
Unicode minus `−` (U+2212) while the OCR text uses ASCII `-`, and the slot pattern is normalized to ASCII `-`
by `_pattern_value()` without normalizing the text; an in-memory call of
`_extract_at_level("areal_capacity", spec, figure_text, "FIGURE")` therefore returns `None` and the
corroboration helper (`condition_binding.py:689-741`) never receives a FIGURE conflict to resolve. For
`current_density` the OCR contains both `5` and `10 mA cm-2`, so even with matching normalization it would
correctly stay ambiguous.

## 3. T59 purity gate (unchanged - PASS)

- All 5 READY panels have `reported_condition_slot_count >= 1` (minimum 3): AENM `auto-frame-05` 9, CEJ
  `auto-frame-02` 12, Nano Letters `auto-frame-01` 5, `auto-frame-04` 3, Chem. Commun. `auto-01` 10.
- Chem. Commun. `auto-01` stays READY through the 113-point main track and the PANEL-level
  `additive_concentration = 12.5 mM`; its two 2-point markers carry `INSUFFICIENT_PHYSICAL_POINTS`.
- No fake READY: the L25 ACSAMI zero-reported panel remains correctly `NOT_READY` in both L26 and L27.

## 4. No-regression checks

- CEJ `auto-frame-02`: 674 points / 5 physical series - unchanged.
- Nano Letters: 6 panels / 22 series / 894 points / 6 physical / 2 READY - unchanged.
- AENM `auto-frame-05`: READY, `electrolyte_concentration` still `unit="m"` - unchanged.
- 18 physical series, 0 flagged; deep long-path exit code 0.

## 5. Condition binding (24 distinct)

REPORTED 108, CONFLICTING_EVIDENCE 53 across 161 rows. The 53 conflicts remain as non-blocking warnings for
optional slots (ACSAMI areal/current/cell/electrolyte, AENM cell configuration). All 108 REPORTED values are
plausible (value in span, unit matches slot).

## 6. Final assessment for `main`

**CONDITIONAL GO.** The final RC is stable, produces 18 physical CE series across all 5 papers with **zero
abnormal curves**, keeps zero fake READY, and does not pollute conditions with OCR noise. However it does not
reach the "6/15 READY and 5/5 papers" target: ACSAMI remains `NOT_READY` (0 reported), so the result is **5/15
READY and 4/5 papers** - identical to L26.

If the `main` bar is "no fake READY, no abnormal physical curves, all papers contribute calibrated series",
this RC passes. If the bar is "every CE paper has a READY panel", it does not yet pass; the remaining
ACSAMI blocker is the missing unique PANEL/FIGURE intersection, which needs the Unicode-minus / normalization
fix (or normalized PANEL_OCR keys) rather than a new heuristic.

## 7. Integrity

Read-only: no source, test or configuration was modified; only `test_outputs/l27_v5313_rc_final_acceptance_20261212/`
was added. The sample is redacted (longest string 133 chars). No PDF, full text or screenshot is committed.
The original workspace and `stash@{0}` were not touched.
