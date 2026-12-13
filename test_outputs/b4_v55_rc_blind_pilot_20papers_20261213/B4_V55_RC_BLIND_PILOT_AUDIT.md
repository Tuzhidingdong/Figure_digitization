# B4 - V5.5 RC (PR #112) blind pilot on the 20 B1 papers

**Source**: `feat/v5.5-rc-universal-resilience-and-axis-gate-20261213` @ `a4df3bbd6fc5134900b8de1a8964e49d1c59c26b`
(Parent of the report branch; detached worktree verified with a 40-character `git rev-parse HEAD`.)
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 PDF SHA256 re-hashed and equal to
B1 `EVIDENCE_SHA256.txt`.
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr`, `--min-free-memory-mb 256`, native
scheduler (no monkeypatch), independent temp output directory.

Redaction: anonymous IDs, rule names, counts and short diagnostic phrases only (<= 133 characters).
No PDF, full text or screenshot is included. Structured data: `B4_SUMMARY.json`;
READY sample: `B4_READY_SAMPLE_REDACTED.json`.

## Native run

| Item | Value |
|---|---:|
| Papers seen / eligible | 20 / 20 |
| Completed + completed_with_review | 2 + 18 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 2,470.3 s |
| Peak RSS | 675.3 MiB |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** |

## B1 -> B2 -> B3 -> B4 comparison

| Metric | B1 | B2 | B3 | B4 (V5.5 RC) |
|---|---:|---:|---:|---:|
| CE candidate figure papers | 4/20 | 8/20 | 8/20 | **19/20** * |
| Physical-curve papers | 1/20 | 3/20 | 4/20 | **8/20** |
| READY papers | 1/20 | 2/20 | 3/20 | **5/20** |
| READY panels | 2 | 3 | 4 | **8** |
| Physical series | 13 | 30 | 32 | **62** |
| Physical points | 531 | 2,268 | 2,405 | **6,487** |
| Flagged series | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | **0** |
| T59 `<5`-point fragments blocked | 35 | 60 | 53 | **149** |
| `corroborated_by=PANEL` | 0 | 10 | 10 | **13** |

\* The 19/20 CE-hit count is a prefilter-stage count: 11 papers have matched figures whose priority is
`AXIS_OCR_FALLBACK` only (see below). `B1-P03` remains the only fully skipped paper.

## T66 + T67 - two-stage `AXIS_OCR_FALLBACK`

| Item | Value |
|---|---:|
| Panels that entered the fallback | **252** |
| Papers covered | **11** (`B1-P02/04/05/06/07/10/12/13/14/16/20`) |
| Panels confirmed as target figures | **0** |
| Panels rejected | **252** |
| Rejection status | `SKIPPED_AXIS_OCR_NO_MATCH` |
| Rejection reason | `NO_NON_EXCLUDED_Y_AXIS_PATTERN_MATCH` |
| Fallback figures in the run report | 69 |

All 252 fallback panels were correctly rejected by the Y-axis OCR check (voltage / potential /
overpotential patterns, or no non-excluded Y-axis text). **No fallback-only figure became a READY panel**
and no non-CE figure was admitted as READY. The pipeline improvements in B4 (physical 8/20, READY 8)
therefore cannot be attributed to the fallback alone; the fallback is safe but produced **zero confirmed
true positives** on this set. Its value is that it fails closed instead of silently skipping.

## T68 - generic panel axis gate

**2 panels** were judged `NOT_READY_PROFILE_PANEL_GATE`:

| Paper | Figure / Panel | Reasons |
|---|---|---|
| `B1-P07` | `MAIN_FIG_P5_02/auto-frame-01` | `PANEL_Y_RANGE_BELOW_TARGET_MIN`, `NO_REPORTED_CONDITIONS` |
| `B1-P15` | `MAIN_FIG_P4_03/auto-frame-02` | `NON_TARGET_PANEL_AXIS_MISMATCH`, `NO_REPORTED_CONDITIONS`, `CURVES_MISSING_OR_UNCALIBRATED` |

Reason counts: `PANEL_Y_RANGE_BELOW_TARGET_MIN` 1, `NON_TARGET_PANEL_AXIS_MISMATCH` 1,
`NO_REPORTED_CONDITIONS` 2, `CURVES_MISSING_OR_UNCALIBRATED` 1. Both are plausible rejections
(voltage-like Y range / axis mismatch), and `B1-P15` keeps its 7 physical series / 342 points.

### READY regression (B3 -> B4)

- B3 READY panels kept: **4/4** (`B1-P01` auto-frame-01, `B1-P18` auto-frame-03/05, `B1-P19` auto-frame-02).
- Lost: **0**.
- New in B4: `B1-P12` `MAIN_FIG_P14_07/auto-frame-05` and `MAIN_FIG_P9_04/auto-frame-05`,
  `B1-P14` `MAIN_FIG_P9_02/auto-02-sub-01/02`.
- `B1-P18`'s two Zn//Zn panels are **unchanged**: still READY, reported 24/7, still bound
  `cell_configuration = Zn//Zn` - the axis gate did not intercept them and they are not re-classified.
  They remain flagged for causal review (same as B2b/B3).

## T68 - `additive_concentration` paper scope

| Status | B3 | B4 |
|---|---:|---:|
| REPORTED | 3 | **23** |
| CONFLICTING_EVIDENCE | 1 | **27** |
| NOT_REPORTED | 109 | **185** |
| EXPLICIT_ABSENT | - | **43** |

All 23 new REPORTED values are `1 M` (7) or `3 M` (16). Source-context inspection shows these are the
**base electrolyte concentrations**, not additives, e.g. `1 M ZnSO4 / Zn(ClO4)2 / Zn(BF4)2` and
`added to 10 ml of 3 M ZnSO4 electrolyte`. So the paper scope increases recall but **mis-captures the main
electrolyte concentration**; `EXPLICIT_ABSENT` 43 (additive-free / bare electrolyte) is correct behavior.
Condition: require an additive anchor (additive / added / containing + named species) or exclude the base
salt concentration before promoting to REPORTED.

## Purity

- **0 flagged physical series** (62 series).
- **0 fake READY**: 8/8 READY panels have `reported_condition_slot_count >= 1`.
- READY sample (all 8 panels): all points inside the profile y range [0, 110] and x range [0, 100000];
  x monotonic non-decreasing in every calibrated series; conditions bound.
- Plausibility caveats for causal review: `B1-P12` `auto-frame-05` X magnitudes are ~8.3e4 and ~5.9e4
  (implausible cycle counts) and `B1-P18` `auto-frame-05` y range is 2.1-37.0 (not CE-like). They are not
  hard failures under the current profile ranges, but should not be consumed without review.

## Verdict: CONDITIONAL GO

- GO on resilience: the native scheduler completed 20/20 with 0 failed, 0 retried, 0 skipped and no
  `BrokenProcessPool` or read-only cleanup error.
- GO on safety: 0 flagged series, 0 fake READY, 0 regression on B3 READY panels, no fallback misrecall.
- CONDITIONS before wide release:
  1. `AXIS_OCR_FALLBACK` has 0 confirmed panels on this set - show a verified true positive (or keep it
     strictly fail-closed and stop counting fallback figures as CE hits).
  2. `additive_concentration` paper scope must not bind `1 M` / `3 M` base electrolyte as an additive.
  3. READY plausibility review for the X-magnitude outliers (`B1-P12`) and non-CE-like Y ranges (`B1-P18`).

## Integrity

- Read-only: no project source, test or configuration modified; this branch only adds
  `test_outputs/b4_v55_rc_blind_pilot_20papers_20261213/`.
- `B4_SUMMARY.json` and `B4_READY_SAMPLE_REDACTED.json` contain anonymous IDs, numbers and rule names only;
  no paper text or absolute local path.
- The original workspace and `stash@{0}` were not touched.
