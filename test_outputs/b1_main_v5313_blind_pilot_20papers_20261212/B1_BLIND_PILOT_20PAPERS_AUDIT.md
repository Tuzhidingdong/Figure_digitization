# B1 - Blind pilot: 20 new AZIB CE papers on `main` V5.3.13

**Locked branch**: `main` @ `f96517114e1f549314058b4e29c0ec7a11130573`.

**SHA gate**: detached worktree checked out and `git rev-parse HEAD` returned the full 40-character SHA - **PASS**.

**Blind selection**: local preprocessed AZIB corpus, 5 prior L7-L29 papers excluded, deterministic shuffle `seed=20261212`, first 20 papers whose main/SI analysis contains `CE` / `Coulombic efficiency`. Each of the 20 PDF SHA256 values was recomputed and matches its upstream record (`all_sha_match=true`). Anonymous IDs `B1-P01..B1-P20`; the lock list is in `EVIDENCE_SHA256.txt`.

**Run**: 20 papers, exit 0, 20/20 completed (16 `completed`, 4 `completed_with_review`), 0 failed, 0 skipped, 333.8 s (16.7 s/paper), peak RSS 663.7 MiB, no resource-pressure pause.

> Input note: a first attempt with raw PDFs failed 20/20 with `ValueError: Task Profile pre-filter cannot find a Figure inventory artifact`; a second attempt with junction-linked packages failed on an input-root subpath check. The accepted run uses real copies of the preprocessed packages (documented input contract `runs/preprocessed`).

---

## 1. End-to-end stability

| Metric | Value |
|---|---:|
| Papers | 20 |
| Completed / failed / skipped | 20 / 0 / 0 |
| Total elapsed | 333.8 s |
| Average per paper | 16.7 s |
| Peak RSS | 663.7 MiB |
| Abnormal exit codes | 0 |

## 2. Localization and extraction coverage

| Metric | Value |
|---|---:|
| Papers with a CE candidate figure | **4 / 20** |
| Papers with dual-axis physical series | **1 / 20** |
| Panels with calibrated series | 2 |
| Total physical series | 13 |
| Total physical points | 531 |
| Flagged physical series | **0** |
| `<5`-point micro-fragments blocked by T59 | **35** |

## 3. Condition pairing and purity

| Metric | Value |
|---|---:|
| Papers with a READY panel | **1 / 20** |
| READY panels | 2 |
| READY panels with `reported_condition_slot_count >= 1` | **2 / 2** |
| Fake READY | **0** |
| `corroborated_by == PANEL` triggers | 0 |

Slot distribution over the 5 audited slots:

| Slot | REPORTED | CONFLICTING_EVIDENCE | NOT_REPORTED |
|---|---:|---:|---:|
| `areal_capacity` | 20 | 16 | 23 |
| `current_density` | 20 | 16 | 23 |
| `cell_configuration` | 37 | 3 | 19 |
| `electrolyte_concentration` | 10 | 6 | 43 |
| `additive_concentration` | 3 | 1 | 55 |

## 4. Top blocking reasons

| # | Reason | Count |
|---|---|---:|
| 1 | `NO_CE_CANDIDATE_FIGURE` | 16 |
| 2 | `CURVES_MISSING_OR_UNCALIBRATED` | 13 |
| 3 | `NO_REPORTED_CONDITIONS` | 5 |

Typical failure modes:

1. **No CE candidate figure** (16/20): the paper mentions CE but no figure caption matches the profile, so the paper is fully skipped before digitization.
2. **CE figure found but no calibration** (3 of the 4 remaining): `CURVES_MISSING_OR_UNCALIBRATED`, including `B1-P11` (6 panels) and `B1-P01` (2 panels, 553 raw points).
3. **Calibrated but no conditions** (`B1-P18`): 6 panels, 43 series, 13 physical, 2 READY, but 2 panels still lack reported conditions.

## 5. Per-paper metrics (anonymous)

| Paper | CE figs | Panels | Series | Points | Physical | READY | `<5` blocked | Top reason |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| B1-P01 | 2 | 2 | 9 | 553 | 0 | 0 | 7 | CURVES_MISSING_OR_UNCALIBRATED |
| B1-P02 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P03 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P04 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P05 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P06 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P07 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P08 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | CURVES_MISSING_OR_UNCALIBRATED |
| B1-P09 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P11 | 6 | 6 | 6 | 0 | 0 | 0 | 0 | CURVES_MISSING_OR_UNCALIBRATED |
| B1-P12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P17 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P18 | 3 | 6 | 43 | 2360 | 13 | 2 | 28 | CURVES_MISSING_OR_UNCALIBRATED |
| B1-P19 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| B1-P20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |

## 6. Assessment

- **Generalization on truly new papers is weak but honest**: CE figure hit rate 4/20 (20%), physical extraction 1/20 (5%), READY 1/20 (5%), versus the curated 5-paper set where all 5 hit.
- **Purity holds**: 0 flagged physical series and 0 fake READY; both READY panels have resolved conditions.
- **T59 is doing real work**: 35 micro-fragments (<5 points) were blocked.
- **The dominant bottleneck is upstream target matching** (16/20 have CE text but no matched figure), not axis calibration; the second is curve calibration on CE figures (3/4).
- **Sample quality caveat**: 13 physical series come from one paper (`B1-P18`); the other 3 CE-figure papers contribute none. Generalization should not be judged from a single lucky paper.

## 7. Integrity

Read-only: no source, test or configuration was modified; only this evidence directory was added. No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.

