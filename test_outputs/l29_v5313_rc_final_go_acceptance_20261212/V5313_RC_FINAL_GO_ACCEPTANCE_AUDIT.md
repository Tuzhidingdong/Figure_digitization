# L29 - V5.3.13 RC + T62 (PR #104 @ a920791) final GO acceptance audit

**Locked SHA**: `a920791e1974f67de7e01e856a692091f9c1a929` - detached worktree checked out and
`git rev-parse HEAD` returned the full 40-character SHA: **PASS**.

**Run**: 5 papers, exit 0, 5/5 `NEEDS_REVIEW`, 0 failed, 0 skipped, 471.6 s, peak RSS 555.8 MiB, output root
134 characters (long-path no regression), `--min-free-memory-mb 256`. Same 5 AZIB CE papers and input
package as L14-L28; all 5 PDF SHA256 values match the L7 lock.

---

## 1. L28 -> L29 core comparison

| Metric | L28 (1815139) | L29 (a920791) | Delta |
|---|---:|---:|---:|
| Retained panels | 15 | 15 | 0 |
| Series | 60 | 60 | 0 |
| Points | 3,773 | 3,773 | 0 |
| Physical series | 18 | 18 | 0 |
| Flagged physical series | 0 | 0 | 0 |
| **READY panels** | 6 | **6** | 0 |
| **READY papers (of 5)** | 5 | **5** | 0 |
| Panels with calibrated curves | 6 | 6 | 0 |
| REPORTED condition rows | 122 | 115 | -7 |
| CONFLICTING_EVIDENCE rows | 41 | 47 | +6 |

The READY set is unchanged; T62 moves `current_density` back from a false `REPORTED` to an honest conflict,
so reported rows fall by ~7 and conflicts rise by ~6.

## 2. ACSAMI `AZIB-CE-04 / MAIN_FIG_P6_05 / auto-frame-02` - final slot status

| Slot | L29 status | Value / unit | Source level | `corroborated_by` | Red line |
|---|---|---|---|---|---|
| `areal_capacity` | **REPORTED** | **1 mAh cm-2** | FIGURE | **PANEL** | **PASS** |
| `current_density` | **CONFLICTING_EVIDENCE** | None | FIGURE | None | **PASS** (restored) |
| `electrolyte_concentration` | **CONFLICTING_EVIDENCE** | None | PAPER | None | **PASS** (no `0.1 M`) |
| `cell_configuration` | CONFLICTING_EVIDENCE | None | FIGURE | None | - |
| `additive_concentration` | NOT_REPORTED | None | - | None | - |

- Panel: **`READY_FOR_CAUSAL_REVIEW`**, `reported_condition_slot_count = 6` (>= 1).
- T62's `_corroboration_key()` compacts units and tolerates a missing exponent minus (`mA cm2` == `mA cm-2`)
  while keeping lowercase `m` distinct from `M`; the OCR `10 mA cm2` now intersects the FIGURE `10 mA cm-2`,
  so `current_density` is correctly ambiguous again.

## 3. Coverage, purity and no-regression

| Check | Result |
|---|---|
| READY panels / papers | **6 / 15**, **5 / 5 papers** |
| All READY panels `reported_condition_slot_count >= 1` | **PASS** - 9, 12, 5, 3, 6, 10 (min 3) |
| Zero fake READY | **PASS** |
| Physical series | **18**, all 5 papers, **0 flagged** |
| CC `auto-01` markers `INSUFFICIENT_PHYSICAL_POINTS` | **PASS** - 2 |
| CC `auto-01` main track / `12.5 mM` | **PASS** - 113 points, PANEL-level REPORTED |
| CEJ `auto-frame-02` | **PASS** - 674 points / 5 physical |
| Nano Letters READY panels | **PASS** - 2 |
| AENM `auto-frame-05` `unit="m"` | **PASS** - `REPORTED 2 m` |
| Long-path run | **PASS** - exit 0 |

READY panels: AENM `auto-frame-05`, CEJ `auto-frame-02`, Nano Letters `auto-frame-01`, `auto-frame-04`,
ACSAMI `auto-frame-02`, Chem. Commun. `auto-01`.

## 4. Final decision

**GO.** All final red lines pass: the ACSAMI panel is READY with `areal_capacity = REPORTED 1 mAh cm-2`
(PANEL-corroborated), `current_density` is back to `CONFLICTING_EVIDENCE`, and `electrolyte_concentration`
is not polluted by the OCR `0.1 M`. Coverage is 6/15 READY across 5/5 papers with zero fake READY, and
18 physical series with 0 abnormalities. The 47 remaining conflicts are non-blocking optional-slot warnings,
and the 9 uncalibrated panels are outside the five CE targets' READY set.

## 5. Integrity

Read-only: no source, test or configuration was modified; only
`test_outputs/l29_v5313_rc_final_go_acceptance_20261212/` was added. The sample is redacted. No PDF, full text
or screenshot is committed. The original workspace and `stash@{0}` were not touched.
