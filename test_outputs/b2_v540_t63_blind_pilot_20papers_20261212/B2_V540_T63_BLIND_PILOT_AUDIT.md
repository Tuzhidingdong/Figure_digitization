# B2 - V5.4.0 T63 target-figure recall blind pilot (same 20 B1 papers)

**Source**: `feat/v5.4.0-t63-target-figure-recall-20261212` @ `9fdd089089cf08efbed353a8246bcd021b6a6fd0`
**Baseline**: B1 on `main` @ `f96517114e1f549314058b4e29c0ec7a11130573`
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr`, `--min-free-memory-mb 256`

Read-only headless run. No project source, test or configuration was modified. No PDF, full paper text or
screenshot is included; quoted phrases are truncated to <= 133 characters. Structured data:
`B2_SUMMARY.json`; redacted READY sample: `B2_READY_SAMPLE_REDACTED.json`.

## Input lock and run

- Same 20 papers `B1-P01..B1-P20` as B1 (preprocessed packages copied from the B1 staging set).
- **20/20 PDF SHA256 recomputed and equal to B1 `EVIDENCE_SHA256.txt`** (`sha_ok=20, bad=[]`).
- 20 papers seen, 20 eligible, **0 failed, 0 skipped**, 12 completed + 8 completed_with_review,
  823.96 s, 1 worker, peak RSS 815.8 MiB.
- Profile prefilter: 18 matched figures (B1: 12), 379 skipped, 12 fully skipped papers (B1: 16).

## B1 vs B2 global comparison

| Metric | B1 | B2 (T63) |
|---|---:|---:|
| CE candidate figure papers | 4/20 | **8/20** |
| Physical-curve papers | 1/20 | **3/20** |
| READY papers | 1/20 | **2/20** |
| READY panels | 2 | **3** |
| Physical series | 13 | **30** |
| Physical points | 531 | **2,268** |
| Flagged series | 0 | **0** |
| Fake READY | 0 | **0** |
| T59 `<5`-point fragments blocked | 35 | **60** |
| `corroborated_by=PANEL` | 0 | **10** |

## Target 1a - the 6 B-class papers from B1b

**4 of 6 recalled.**

| Paper | B1 figs | B2 figs | Recalled figures | Panels | Physical series / points |
|---|---:|---:|---|---:|---|
| `B1-P04` | 0 | 0 | - | 0 | 0 / 0 |
| `B1-P09` | 0 | 2 | `SI_FIG_P12_14`, `SI_FIG_P13_15` | 2 | 0 / 0 |
| `B1-P15` | 0 | 2 | `MAIN_FIG_P4_03`, `SI_FIG_P12_15` | 3 | **7 / 342** |
| `B1-P16` | 0 | 0 | - | 0 | 0 / 0 |
| `B1-P17` | 0 | 1 | `MAIN_FIG_P5_02` | 1 | 0 / 0 (1,115 raw points) |
| `B1-P19` | 0 | 1 | `MAIN_FIG_P8_05` | 4 | **10 / 1,395** |

Remaining misses are still `CAPTION_INCLUDE_PATTERN_REQUIRED`:
- `B1-P04 MAIN_FIG_P15_04`: caption only hints `asymmetric`, without a nearby `CE` / cell token.
- `B1-P16 MAIN_FIG_P2_02`: `asymmetric` plus an `SEM` exclude hit; `MAIN_FIG_P5_06`: bare `CE` with no
  cycles / `Zn||Cu` context.

## Target 1b - the 10 A-class papers (false-recall guard)

All 10 (`B1-P02/03/05/06/07/10/12/13/14/20`) still have **0 matched CE figures** in B2. No false recall
from "counter electrode" or similar phrasing was observed.

## Purity

- Flagged physical series: **0**.
- All READY panels satisfy `reported_condition_slot_count >= 1`: **3/3**, fake READY **0**.
- T59 blocked 60 `<5`-point fragments.
- READY sample: 3 panels, calibrated-series x ranges 252.8-1389.0 / 1108.1-1440.4 / 150.3-1179.1,
  y ranges 25.5-108.0 / 2.1-37.0 / 24.5-103.0; **0 points outside the profile y range [0, 110]**;
  x is monotonic non-decreasing in all calibrated series (18/18). Conditions are bound (current density
  and areal capacity reported on all three). Note: the two `B1-P18` READY panels bind
  `cell_configuration = Zn//Zn`, which causal review should verify against the paper's cell type.

## Target 2 - CE figure hit but 0 physical curves (V5.4.1线索)

| Paper | Points | Series with points | X calibrated | Y calibrated | Classification |
|---|---:|---:|---:|---:|---|
| `B1-P01` | 553 | 7 | 0 | 7 | **X axis uncalibrated** |
| `B1-P17` | 1,115 | 8 | 0 | 6 | **X axis uncalibrated** |
| `B1-P08` | 0 | 0 | 0 | 0 | **0 pixel points (pre-axis)** |
| `B1-P09` | 0 | 0 | 0 | 0 | **0 pixel points (pre-axis)** |
| `B1-P11` | 0 | 0 | 0 | 0 | **0 pixel points (pre-axis)** |

Summary: 2 papers block on X-axis calibration, 3 block before axes (no trace points), 0 block on Y only.
`B1-P01` and `B1-P17` are the highest-value fixes: both have thousands of raw points and a calibrated Y axis.

## Suggested V5.4.1 priorities

1. **X-axis calibration when Y succeeds** (`B1-P01`, `B1-P17`).
2. **Zero-point SI whole-figure panels** (`B1-P08`, `B1-P09`, `B1-P11`) - plot box / trace extraction.
3. Residual caption recall for bare `CE` / `asymmetric` captions (`B1-P04`, `B1-P16`).

## Integrity

- Read-only: no project source, test or configuration modified; this branch only adds
  `test_outputs/b2_v540_t63_blind_pilot_20papers_20261212/`.
- `B2_SUMMARY.json` and `B2_READY_SAMPLE_REDACTED.json` contain anonymous paper IDs, rule names and
  diagnostics only (max string 133); no paper text or absolute local paths.
- The original workspace and `stash@{0}` were not touched.
