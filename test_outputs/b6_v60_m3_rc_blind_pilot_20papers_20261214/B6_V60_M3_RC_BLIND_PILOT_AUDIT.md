# B6 - V6.0-M3-RC (PR #118 @ 6955087) blind pilot retest on the 20 B1 papers

**Source**: `feat/v6.0-m3-rc-wire-layout-and-semantic-20261214` @ `695508793f8e161c448cb621c60fa0e8a8594211`
(detached worktree, 40-character `git rev-parse HEAD` verified; the commit is
"Fix auto-frame bottom crops, SI layout pairing, and YOLO weights").
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 Main PDF and 12/12 SI PDF SHA256 re-hashed
and equal to the B1/B5 manifest (`B1-P17` has no SI PDF upstream).
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr --layout-backend yolo --layout-dpi 200
--semantic-provider none --min-free-memory-mb 256`, native scheduler, 1 worker, independent temp output
directory on C:.

Redaction: anonymous IDs, figure/panel IDs, rule names and counts only (<= 120 characters).
No PDF, full text or screenshot is included. Structured data: `B6_SUMMARY.json`;
READY sample: `B6_READY_SAMPLE_REDACTED.json`.

## 1. Out-of-the-box weights (no shim)

| Item | Value |
|---|---|
| Install | `pip install -e ".[pdf,images,ocr,layout-yolo]"` in an isolated C: venv |
| Manual shim | **none** |
| Weights | `juliozhao/DocLayout-YOLO-DocStructBench` / `doclayout_yolo_docstructbench_imgsz1024.pt` |
| Smoke test | **PASS**: backend loaded the official weights and ran inference |

The new commit loads the weights through `hf_hub_download` and declares `huggingface-hub>=0.23`
in the `layout-yolo` extra, so the B5b weights-only-repo failure no longer occurs.

## 2. Native run

| Item | Value |
|---|---:|
| Papers seen / eligible | 20 / 20 |
| Completed + completed_with_review | 12 + 8 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 4,081.4 s |
| Mean per paper | 204.1 s |
| Peak RSS (parent + worker) | 1,401.2 MiB |
| Workers | 1 |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** (temp cleanup succeeded) |
| Worker shutdown | `WORKERS_REAPED`, no error |

## 3. B1 -> B6 funnel

| Metric | B1 | B2 | B3 | B4 | B5 | **B6** |
|---|---:|---:|---:|---:|---:|---:|
| CE candidate figure papers | 4/20 | 8/20 | 8/20 | 19/20 * | 8/20 | **8/20** |
| Physical-curve papers | 1/20 | 3/20 | 4/20 | 8/20 | 4/20 | **4/20** |
| READY papers | 1/20 | 2/20 | 3/20 | 5/20 | 3/20 | **4/20** |
| READY panels | 2 | 3 | 4 | 8 | 4 | **5** |
| Physical series | 13 | 30 | 32 | 62 | 32 | **29** |
| Physical points | 531 | 2,268 | 2,405 | 6,487 | 2,405 | **2,899** |
| Flagged series | 0 | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | 0 | **0** |
| Insufficient-point series | 35 | 60 | 53 | 149 | 72 | **102** |
| `corroborated_by=PANEL` | 0 | 10 | 10 | 13 | 10 | **10** |

\* B4's CE count was a prefilter-stage count; the other CE columns are matched-figure counts. The B6
prefilter audit is deferred on the 12 SI papers exactly as in B5, so the run-report `matched_figures=2`
is not comparable; the post-layout figure decisions again give the same 8 papers as B3.

### SI-specific funnel (B5 -> B6)

| Metric | B5 | B6 |
|---|---:|---:|
| SI panels entering extraction | 16 | 20 |
| SI series with raw points | 27 | 55 |
| SI series X-calibrated | 1 | **18** |
| SI series Y-calibrated | 13 | 25 |
| SI series both axes | 0 | **6** |
| SI panels with numeric (x, y) | 0 | 2 |
| SI panels with both-calibrated series | 0 | 3 |
| SI READY panels | 0 | **1** |

### Per-paper changes B5 -> B6

| Paper | B5 (READY / physical series / points) | B6 | Note |
|---|---|---:|---|
| B1-P11 | 0 / 0 / 0 | **1 / 4 / 836** | new SI READY panel `SI_FIG_P16_15/auto-frame-02` |
| B1-P15 | 0 / 7 / 342 | 0 / 0 / 0 | X calibration removed (see below) |

All other papers are unchanged, including `B1-P17` (Main, still 0 physical series - the bottom-crop
change did not unlock its X axis).

## 4. `B1-P11` backfill

| Item | B5 | B6 |
|---|---:|---:|
| Upstream SI entries | 27 | 27 |
| Layout-supplied with saved crop | 0 of the 6 CE targets | **27/27** |
| Target CE SI entries with saved crop | 0/6 | **6/6** |
| SI panels entering extraction | 6 | 10 |
| SI panels with numeric (x, y) | 0 | 2 |
| SI READY panels | 0 | 1 |

The six B3 target entries `SI_FIG_P13_12`, `P16_15`, `P18_17`, `P19_18`, `P21_20`, `P28_27` now all carry
`OUTPUT_EVIDENCE_ASSET` crops instead of `NO_SAVED_PANEL_IMAGE`. The new READY panel has
`reported_condition_slot_count=8`, 3 calibrated series, X 153.4-407.9, Y 41.4-97.3 and fully monotonic X.

## 5. B1-P15 X-calibration removal

B1-P15's `MAIN_FIG_P4_03/auto-frame-01` keeps 8 series and 407 raw points and still has Y calibrated, but
the X calibration is gone. In B3/B5 the X fit used only two anchors - `pixel 408.75 -> 1.0` and
`pixel 576.17 -> 2.0` with RMSE 0 - which are not cycle-number ticks (the true X tick row sits ~20 px
lower). The B6 bottom-crop change shortened this panel's bbox from y=404 to y=398, so that spurious
two-token fit no longer forms. This is why physical series fall 32 -> 29 while points rise to 2,899.

## 6. Purity and zero regression

- **B3 READY retention: 4/4** (`B1-P01/auto-frame-01`, `B1-P18/auto-frame-03`,
  `B1-P18/auto-frame-05`, `B1-P19/auto-frame-02`) with identical panel IDs, ranges and monotonic X.
- **A-class non-CE papers: 10/10 zero READY**; B4's false READY `B1-P12`/`B1-P14` remain blocked.
- **Purity**: 0 flagged series, 0 fake READY (`reported_condition_slot_count >= 1` on 5/5 READY panels),
  102 insufficient-point series blocked.
- Blocking reasons: `CURVES_MISSING_OR_UNCALIBRATED` 26, `NO_REPORTED_CONDITIONS` 6,
  `NON_TARGET_PANEL_AXIS_MISMATCH` 1.
- READY sample checks: Y all inside 0-110, X all inside 0-100000, X non-decreasing on 100% of
  calibrated series, 0 points outside the profile Y range.
- Condition caveats unchanged: both B1-P18 READY panels bind `cell_configuration=Zn//Zn` (non-CE
  symmetric cell); B1-P19 binds `cell_configuration=CONFLICTING_EVIDENCE`.
- Remaining SI targets: `B1-P08/P09/P18` still produce raw points with 0 both-calibrated series.

## 7. Verdict

**CONDITIONAL GO**

- Out-of-the-box weights PASS with the standard install and no shim.
- Clean run, zero regression on the 4 locked READY panels, A-class 10/10, 0 flagged, 0 fake READY.
- Real SI gain: X-calibrated series 1 -> 18, both axes 0 -> 6, SI READY 0 -> 1, `B1-P11` 27/27 backfilled.
- Caveats: physical series 32 -> 29 and points 2,405 -> 2,899; `B1-P15` lost a two-anchor X fit that was
  not a real cycle axis; Main figures such as `B1-P17` are unchanged; 14 of 20 SI panels still have no
  numeric (x, y) series.

## Integrity

- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No source PR was created, merged or closed; evidence lives only under
  `test_outputs/b6_v60_m3_rc_blind_pilot_20papers_20261214/` on the report branch.
- `EVIDENCE_SHA256.txt` locks the 20 Main / 12 SI PDF hashes and every delivered report file.
