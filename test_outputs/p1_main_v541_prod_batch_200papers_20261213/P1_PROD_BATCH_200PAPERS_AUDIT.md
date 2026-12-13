# P1 - V5.4.1 production batch: 200 new AZIB CE papers

**Source**: `main` @ `4e015bdddccd183899c8c10bee4d479ca31357e5` (V5.4.1, PR #108 merged)
**Corpus**: local preprocessed AZIB corpus (2,403 packages), 25 prior papers excluded (5 L7-L29 + 20 B1-B3)
**Selection**: deterministic shuffle `seed=20261213`, first 200 papers with CE / Coulombic efficiency in the
main or SI analysis; 259 candidates scanned; IDs `P1-001..P1-200`
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr`, `--min-free-memory-mb 256`, 1 worker

Read-only source. No project source, test or configuration was modified. No PDF, full text or screenshot is
included; quoted text is truncated to <= 133 characters.

## Input lock

- 200/200 selected PDFs re-hashed: **SHA256 matches the recorded upstream value** for every paper
  (`selection_200_public.json`; the anon ID -> SHA256 list is in `EVIDENCE_SHA256.txt`).
- Production input packages are real copies in 4 chunk roots (50 each).

## Execution

| Chunk | Papers | Final states | Elapsed | Peak RSS | Exit |
|---|---:|---|---:|---:|---:|
| `chunk_01` | 50 | 22 COMPLETED + 28 NEEDS_REVIEW | 2,820 s + 1,914 s retry | 815 MiB | composite |
| `chunk_02` | 50 | 26 COMPLETED + 24 NEEDS_REVIEW | 2,889 s | 757 MiB | 0 |
| `chunk_03` | 50 | 23 COMPLETED + 27 NEEDS_REVIEW | 1,815 s | 780 MiB | 0 |
| `chunk_04` | 50 | 25 COMPLETED + 25 NEEDS_REVIEW | 2,410 s | 819 MiB | 0 |

- **200/200 papers with complete artifacts**, 0 skipped in the final tree, 0 permanently failed.
- Total compute ~3.3 h; average ~59 s/paper.

### Host-specific execution notes (no source change)

- The sandbox marks the `E:\...\outputs` tree read-only after each command, which made `shutil.rmtree` of
  partial outputs fail with `PermissionError` (pipeline cleanup paths). Chunk runs were therefore executed in
  the approved `C:\...\Temp\opencode` area and the finished trees were copied to the production directory.
- Process-pool workers terminated abruptly on some papers on this host (`BrokenProcessPool`), so chunk runs
  used an in-memory single-thread executor (monkeypatched scheduler executor, source untouched). Output
  artifacts are the same code path; peak RSS stayed below 820 MiB.
- `chunk_01`: 35 papers finished in the first pass; the remaining 15 were reprocessed in an isolated retry
  root and merged, then the chunk catalog was rebuilt (`papers_indexed=28` incremental entries, 50 paper
  rows present).

## Global funnel (200 papers)

| Metric | Value |
|---|---:|
| Papers with bundle | 200/200 |
| **CE candidate figure papers** | **104/200 (52%)** |
| **Papers with dual-axis physical series** | **41/200 (20.5%)** |
| **Papers with READY panel** | **35/200 (17.5%)** |
| **READY panels** | **44** |
| Panels with calibrated series | 65 |
| Physical series | 162 |
| Physical points | 15,332 |
| **Flagged (anomalous) series** | **0** |
| **Fake READY (reported == 0)** | **0** (44/44 reported >= 1) |
| T59 `<5`-point fragments blocked | 769 |
| `corroborated_by=PANEL` | 192 |

Panel-level blocking reasons: `CURVES_MISSING_OR_UNCALIBRATED` 236, `NO_REPORTED_CONDITIONS` 41.

## Purity checks

- **0 anomalous physical series** out of 162.
- **0 fake READY**: every READY panel has `reported_condition_slot_count >= 1` (44/44).
- **READY sample** (first 10 READY panels): all points inside the profile y range [0, 110] and x range
  [0, 100000]; x monotonic non-decreasing in every calibrated series; condition slots bound.
- **Cell configuration of the 44 READY panels**: `Zn||Cu`/`Zn//Cu`/`Zn/Cu` 12, `Zn||Ti`/`Ti/Zn`/`Zn//Ti` 3,
  `Zn||Zn`/`Zn//Zn`/`Zn/Zn` 6, `Zn/SS` 1, other explicit cells 3, `CONFLICTING_EVIDENCE` 15,
  `NOT_REPORTED` 7 (states can overlap within a panel).
  **34/44 READY panels (77.3%) need manual cell-configuration review**; only 10 are clean Zn-Cu/Zn-Ti cells.
- Slot distributions (REPORTED / CONFLICTING / NOT_REPORTED):
  areal `499/197/617`, current `612/230/471`, cell `659/452/202`, electrolyte `667/401/245`,
  additive `48/13/1252`.

## Top blocker classes (per paper, V5.5 input)

| Rank | Class | Papers | Share |
|---:|---|---:|---:|
| 1 | `NO_CE_CANDIDATE_FIGURE` | 96 | 48.0% |
| 2 | `SI_ZERO_POINTS` | 35 | 17.5% |
| 3 | `OTHER_NO_PHYSICAL` | 9 | 4.5% |
| 4 | `Y_AXIS_UNCALIBRATED` | 8 | 4.0% |
| 5 | `X_AXIS_UNCALIBRATED` | 6 | 3.0% |
| - | `BOTH_AXES_UNCALIBRATED` | 5 | 2.5% |
| - | `NO_REPORTED_CONDITIONS` | 4 | 2.0% |
| - | `OK` (physical curves) | 37 | 18.5% |

The dominant bottleneck is upstream target-figure recall (96/200 have CE text but no matched CE figure),
followed by SI whole-figure panels that yield no pixels (35/200).

## Production output (local, not in Git)

`E:\Zinc_batters_datas\outputs\p1_v541_azib_ce_200papers_20261213\`
- `chunk_01..chunk_04/` - 50 papers each, full run artifacts (bundles, digitization, series CSVs, evidence,
  context indexes, catalogs).
- `P1_READY_CAUSAL_INDEX.json` - 44 READY panels with bundle path, physical series/points and bound
  conditions for downstream causal modeling.

## Integrity

- Read-only source: no project source, test or configuration modified; this report branch only adds
  `test_outputs/p1_main_v541_prod_batch_200papers_20261213/`.
- `P1_SUMMARY.json` contains anonymous IDs and numeric metrics only; `P1_READY_SAMPLE_REDACTED.json`
  max string 92 (<= 133); no paper text, title or absolute local path is committed.
- The original workspace and `stash@{0}` were not touched.
