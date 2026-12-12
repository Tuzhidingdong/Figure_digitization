# B3 - V5.4.1 RC blind pilot on the same 20 papers (B1-P01..B1-P20)

**Source**: `feat/v5.4.1-rc-si-fallback-and-xaxis-band-20261212` @ `c02efacbc86410dd40aa099e9cc75e5625fc8ccd`
(PR #108: T64 SI PDF render fallback + T65 X-axis wide-band strong-linear fallback)
**Baselines**: B1 `main` @ `f96517114e` (V5.3.13) and B2 `feat/v5.4.0-t63` @ `9fdd089` (V5.4.0)
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr`, `--min-free-memory-mb 256`

Read-only headless run. No project source, test or configuration was modified. No PDF, full text or
screenshot is included; quoted text is truncated to <= 133 characters. Structured data: `B3_SUMMARY.json`;
redacted READY sample: `B3_READY_SAMPLE_REDACTED.json`.

## Input lock and run

- Same 20 papers `B1-P01..B1-P20` (preprocessed package copies).
- **20/20 PDF SHA256 recomputed and equal to B1 `EVIDENCE_SHA256.txt`** (`sha_ok=20, bad=[]`).
- 20 papers seen, 20 eligible, **0 failed, 0 skipped** (12 completed + 8 completed_with_review), 1 worker,
  879.9 s (1.36 papers/min), peak RSS 703.7 MiB.
- Locked HEAD verified with a 40-character `git rev-parse HEAD` before the run.

## B1 -> B2 -> B3 comparison

| Metric | B1 (V5.3.13) | B2 (V5.4.0) | B3 (V5.4.1 RC) |
|---|---:|---:|---:|
| CE candidate figure papers | 4/20 | 8/20 | **8/20** |
| Physical-curve papers | 1/20 | 3/20 | **4/20** |
| READY papers | 1/20 | 2/20 | **3/20** |
| READY panels | 2 | 3 | **4** |
| Physical series | 13 | 30 | **32** |
| Physical points | 531 | 2,268 | **2,405** |
| Flagged series | 0 | 0 | **0** |
| Fake READY | 0 | 0 | **0** |
| T59 `<5`-point fragments blocked | 35 | 60 | **53** |
| `corroborated_by=PANEL` | 0 | 10 | **10** |

## T65 (X-axis wide-band fallback) - `B1-P01` recovered

| `B1-P01` | B1 | B2 | B3 |
|---|---:|---:|---:|
| X calibration | 0/9 | 0/9 | **7/9** |
| Y calibration | 7/9 | 7/9 | 7/9 |
| Physical series | 0 | 0 | **2** |
| Physical points | 0 | 0 | **137** |
| READY panels | 0 | 0 | **1** |

Recovered X anchors: `0 @ 112.0`, `100 @ 182.0`, `200 @ 251.0`, `300 @ 319.5`, `400 @ 388.0`
pixels (linear fit RMSE 0.64). These are exactly the bottom tick row that B2b showed lying 3.18 px outside
the old bottom search band. The READY panel is `MAIN_FIG_P5_03/auto-frame-01` (3 slots reported,
2 calibrated series, x 545.9-783.7, y 10.2-76.4 - physically plausible CE %). The second panel
(`SI_FIG_P14_07/1`) is still `NOT_READY_UNCALIBRATED_CURVES`.

### Zero regression on previously calibrated papers

Panel-level comparison B2 vs B3 - **identical**:

| Paper | Panels B2/B3 | Identical | Changed |
|---|---|---:|---|
| `B1-P15` | 3 / 3 | yes | none |
| `B1-P18` | 6 / 6 | yes | none |
| `B1-P19` | 4 / 4 | yes | none |

`B1-P15` 7 series / 342 points, `B1-P18` 13 / 531 (2 READY), `B1-P19` 10 / 1,395 (1 READY) are unchanged.

## T64 (SI PDF render fallback) - no SI PDF in any package

| Paper | SI panels | SI PDF in package | Saved crop | Points / physical / READY |
|---|---:|---|---|---:|
| `B1-P08` | 1 | no | `NO_SAVED_PANEL_IMAGE` | 0 / 0 / 0 |
| `B1-P09` | 2 | no | `NO_SAVED_PANEL_IMAGE` | 0 / 0 / 0 |
| `B1-P11` | 6 | no | `NO_SAVED_PANEL_IMAGE` | 0 / 0 / 0 |
| `B1-P18` | 1 | no | `NO_SAVED_PANEL_IMAGE` | 0 / 0 / 0 |

**10/10 SI panels still have no saved crop.** Root cause is input-only: the preprocessed packages contain
**0 PDF files** (`pdf_count=0` across all 20 staged packages), so there is no SI PDF to render. The result is
**correct fail-closed behavior** - `trace_specification = SOURCE_IMAGE_UNAVAILABLE`, and no MAIN PDF was
misused for an SI figure. T64 cannot be exercised on this corpus until the SI PDFs are part of the package.

## Purity and false-recall guards

- Flagged physical series: **0**.
- READY panels with `reported_condition_slot_count >= 1`: **4/4**; fake READY **0**.
- A-class papers (`B1-P02/03/05/06/07/10/12/13/14/20`): **10/10 still 0 matched CE figures**.
- READY sample (4 panels): all points inside the profile y range [0, 110] and x range [0, 100000],
  x monotonic non-decreasing in every calibrated series (20/20). Conditions are bound on every READY panel
  (e.g. `B1-P01` electrolyte 0.5 M; `B1-P19` 0.5 mA cm-2 / 0.5 mAh cm-2). `B1-P18` still binds
  `cell_configuration = Zn//Zn`, which causal review should verify against the paper's cell type.

## Remaining blockers (priority)

1. **SI image sourcing** - 10 SI panels, but no SI PDF in the packages (T64 blocked by input, not code).
2. **X-axis calibration** - `B1-P17` (1,115 points) still 0/10 X-calibrated; `B1-P08/P09/P11` are 0-point.
3. **Condition binding** - `B1-P15` and the 2 condition-gap panels of `B1-P18` remain not READY.

## Integrity

- Read-only: no project source, test or configuration modified; this branch only adds
  `test_outputs/b3_v541_rc_blind_pilot_20papers_20261212/`.
- `B3_SUMMARY.json` and `B3_READY_SAMPLE_REDACTED.json` contain anonymous paper IDs, numbers and rule
  names only (max string 99 / 97); no paper text or absolute local paths.
- The original workspace and `stash@{0}` were not touched.
