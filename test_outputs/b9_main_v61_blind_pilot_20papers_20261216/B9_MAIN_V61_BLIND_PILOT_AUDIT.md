# B9 - main V6.1 (T1 + T2 + T3) 20-paper blind regression and T1 semantic export smoke

**Source**: `main` @ `377b435f8838b1ccd0dd82c13439c7d365c9f537`
(detached worktree `main_v61_b9_20261216`, 40-character `git rev-parse HEAD` verified).
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 Main PDF and 12/12 SI PDF SHA256
re-hashed and equal to the B6 manifest.
**Isolation**: standard `pip install -e ".[pdf,images,ocr,layout-yolo]"` in an isolated C: venv,
zero shim; cached official DocLayout-YOLO weights reused.

Redaction: anonymous IDs, figure/panel IDs, rule names, axis numbers and counts only (<= 120).
No PDF, full text or screenshot is included. Structured data: `B9_SUMMARY.json`;
READY sample: `B9_READY_SAMPLE_REDACTED.json`.

## Part A - 20-paper deterministic regression (B6 parameters)

`--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker.

| Item | Value |
|---|---:|
| Completed + completed_with_review | 12 + 8 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 4,398.4 s (73.3 min) |
| Mean per paper | 219.9 s |
| Peak RSS | 1,251.3 MiB |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** |

### B6 -> B9 funnel

| Metric | B1 | B3 | B6 | B7 | **B9 (main V6.1)** |
|---|---:|---:|---:|---:|---:|
| CE candidate papers | 4 | 8 | 8 | 11 * | **8** |
| Physical-curve papers | 1 | 4 | 4 | 5 | **4** |
| READY papers | 1 | 3 | 4 | 3 | **4** |
| READY panels | 2 | 4 | 5 | 4 | **7** |
| Physical series | 13 | 32 | 29 | 36 | **32** |
| Physical points | 531 | 2,405 | 2,899 | 3,059 | **3,697** |
| SI X-calibrated series | - | - | 18 | 28 | **22** |
| SI both-axis series | - | - | 6 | 13 | **10** |
| SI READY panels | - | - | 1 | 1 | **3** |
| Flagged series | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | **0** |

\* B7's CE count included `SEMANTIC_MATCH` figures. B9's accepted-figure set is the same 8 papers as
B6 (`B1-P01/08/09/11/15/17/18/19`).

Gains over B6: 2 new SI READY panels in `B1-P11` (`SI_FIG_P16_15/auto-frame-03`,
`SI_FIG_P19_18/auto-single-frame`) and 798 more physical points.

## Part A - the 24 V6.1-F1 target Panels

| F1 class | Targets | Exact Panel present | X recovered | Both axes recovered | READY recovered |
|---|---:|---:|---:|---:|---:|
| G1 merged subplots | 7 | 7 | 1 | 1 | **1** |
| G2 tick row outside band | 10 | 10 | 0 | 0 | 0 |
| G5 other (Y / no image) | 7 | 6 | 6 * | 0 | 0 |
| **Total** | **24** | **23** | **7** | **1** | **1** |

\* G5 Panels already had X calibrated in B6; the meaningful gain there is both-axes / READY, which is 0.

| Paper | Figure / Panel | F1 class (axis) | Panel present | X calibrated | Both axes | READY | Figure totals in B9 |
|---|---|---|---:|---:|---:|---:|---|
| B1-P01 | SI_FIG_P14_07 / auto-frame-01 | G1 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P08 | SI_FIG_P20_19 / auto-frame-03 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P08 | SI_FIG_P20_19 / auto-frame-04 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P09 | SI_FIG_P12_14 / auto-frame-02 | G1 (X) | yes | 0 | 0 | no | panels 2, both-cal series 0, READY 0 |
| B1-P09 | SI_FIG_P12_14 / auto-frame-04 | G1 (X) | ID changed | - | - | no | panels 2, both-cal series 0, READY 0 |
| B1-P09 | SI_FIG_P12_14 / auto-frame-07 | G5 (Y) | yes | 1 | 0 | no | panels 2, both-cal series 0, READY 0 |
| B1-P09 | SI_FIG_P13_15 / auto-frame-01 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P13_12 / auto-frame-02 | G5 (Y) | yes | 4 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P16_15 / auto-frame-01 | G5 (Y) | yes | 4 | 0 | no | panels 3, both-cal series 7, READY 2 |
| B1-P11 | SI_FIG_P16_15 / auto-frame-03 | G1 (X) | yes | 4 | 4 | **yes** | panels 3, both-cal series 7, READY 2 |
| B1-P11 | SI_FIG_P18_17 / auto-02 | G5 (both) | yes | 3 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P21_20 / auto-frame-03 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-04 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-07 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-09 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-01 | G1 (X) | yes | 0 | 0 | no | panels 2, both-cal series 0, READY 0 |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-02 | G2 (X) | yes | 0 | 0 | no | panels 2, both-cal series 0, READY 0 |
| B1-P17 | MAIN_FIG_P5_02 / auto-frame-01 | G1 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P18 | MAIN_FIG_P10_04 / auto-frame-02 | G1 (X) | yes | 0 | 0 | no | panels 3, both-cal series 8, READY 2 |
| B1-P18 | MAIN_FIG_P66_48 / auto-frame-01 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P18 | SI_FIG_P50_43 / auto-frame-01 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-01 | G5 (Y) | yes | 0 | 0 | no | panels 4, both-cal series 10, READY 1 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-03 | G5 (Y) | yes | 12 | 0 | no | panels 4, both-cal series 10, READY 1 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-08 | G5 (Y) | yes | 2 | 0 | no | panels 4, both-cal series 10, READY 1 |

## Part A - zero regression and purity

- **B6's 5 READY Panels: 5/5 retained** (`B1-P01/auto-frame-01`, `B1-P11/auto-frame-02`,
  `B1-P18/auto-frame-03`, `B1-P18/auto-frame-05`, `B1-P19/auto-frame-02`).
- **A-class non-CE papers: 10/10 zero READY**; `B1-P12`/`B1-P14` remain blocked.
- **Purity**: 0 flagged series, 0 fake READY (`reported_condition_slot_count >= 1` on 7/7 READY
  Panels), 0 VLM-created points (no semantic provider in Part A).
- **X monotonicity**: 30/30 dual-axis series are non-decreasing in X, 0 violations.
- **2-anchor calibrations**: 3 series in `B1-P11/auto-frame-02` share a 2-anchor X fit
  (anchor values 40 and 200 at pixels 25.5 and 211.0); no other 2-anchor fit. The B6 `B1-P15` spurious
  2-anchor fit (values 1 and 2) is gone.
- Blocking reasons: `CURVES_MISSING_OR_UNCALIBRATED` 24, `NO_REPORTED_CONDITIONS` 5,
  `NON_TARGET_PANEL_AXIS_MISMATCH` 1.

## Part B - T1 semantic export smoke (`B1-P19` only)

`--semantic-provider opencode-cli --semantic-model opencode-go/subq-savant-1.4-free`, default
`zero-match-only` and default timeout.

| Item | Value |
|---|---:|
| Papers processed / skipped by selection | 1 / 19 |
| Failed / retried | 0 / 0 |
| Elapsed | 631.1 s |
| Peak RSS | 584.3 MiB |
| `B1-P19/auto-frame-02` READY | **yes** (`reported=22`) |
| Physical points in the paper | **1,395** (not below the B8 lock) |
| Exported `semantic_provider_verified` bindings | **0** |
| `semantic_usage` totals | `calls=1` (no token fields) |
| Deterministic REPORTED/EXPLICIT_ABSENT slots overridden | **0** |
| Attribution rows | 80, all `ABSTAIN` / `OPENCODE_CLI_FAILURE` |

**Assessment**: gate 1 and gate 3 pass; gate 2 is **not demonstrated**. The single condition-attribution
call for `auto-frame-02` timed out (80 rows = 10 series x 8 slots, all `OPENCODE_CLI_FAILURE`), so no
verified attribution existed to export. The T1 export fix (semantic binding retained over the
deterministic recomputation) cannot be confirmed or refuted by this smoke; `semantic_usage` carries
`calls=1` but no token fields because the call produced no usage envelope.

## Remaining blockers, ranked

1. **G2 X tick row outside Panel and band** - 0/10 recovered; the Panel bottom margin (35% of frame
   height, `panel_segmentation.py:1760-1766`) and the plot-box-derived band (`axis_text.py:1067`)
   still exclude the tick row, and `pipeline.py:5917` drops rows below the Panel.
2. **G1 merged multi-subplot rows** - 1/7 recovered; merged tick rows stay non-monotonic.
3. **Y-axis finalization** - 0/7 G5 Panels reached both axes / READY.
4. **Part B semantic call timeout** - T1 export unverified end to end.
5. **Residual 2-anchor X fit** - 3 series in one `B1-P11` Panel.

## Verdict

**CONDITIONAL GO**

- Part A is a clean win: 5/5 READY retained, READY panels 5 -> 7, SI READY 1 -> 3, physical points
  2,899 -> 3,697, A-class 10/10, 0 flagged, 0 fake READY, full X monotonicity, no 2-point pseudo-fit
  except one 3-series group.
- Part B cannot close T1: the only condition call timed out; 0 semantic bindings were exported.
- The dominant X-axis blocker (G2) is unchanged by T2.

## Integrity

- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No source PR was created, merged or closed; evidence lives only under
  `test_outputs/b9_main_v61_blind_pilot_20papers_20261216/` on the report branch.
- `EVIDENCE_SHA256.txt` locks the 20 Main / 12 SI PDF hashes and every delivered report file.
