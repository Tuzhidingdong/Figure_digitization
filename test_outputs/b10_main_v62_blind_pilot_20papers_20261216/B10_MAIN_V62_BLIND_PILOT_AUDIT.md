# B10 - main V6.2 (T1 below-panel OCR + T2 compact condition retry) blind pilot

**Source**: `main` @ `f954ee692c93d0fd9a6c6dc77f56a3e1ea465763`
(detached worktree `main_v62_b10_20261216`, 40-character `git rev-parse HEAD` verified).
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 Main PDF and 12/12 SI PDF SHA256
re-hashed and equal to the B6/B9 manifest.
**Isolation**: standard `pip install -e ".[pdf,images,ocr,layout-yolo]"` in an isolated C: venv,
zero shim; cached official DocLayout-YOLO weights.

Redaction: anonymous IDs, figure/panel IDs, rule names, axis numbers and counts only (<= 120).
No PDF, full text or screenshot is included. Structured data: `B10_SUMMARY.json`;
READY sample: `B10_READY_SAMPLE_REDACTED.json`.

## Part A - 20-paper deterministic regression (B6/B9 parameters)

`--layout-backend yolo --layout-dpi 200 --semantic-provider none`, native scheduler, 1 worker.

| Item | Value |
|---|---:|
| Completed + completed_with_review | 12 + 8 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 4,261.1 s (71.0 min) |
| Mean per paper | 213.1 s |
| Peak RSS | 1,168.3 MiB |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** |

### B6 -> B9 -> B10 funnel

| Metric | B6 | B9 | **B10 (main V6.2)** |
|---|---:|---:|---:|
| CE candidate papers | 8 | 8 | **8** |
| Physical-curve papers | 4 | 4 | **5** |
| READY papers | 4 | 4 | **4** |
| READY panels | 5 | 7 | **7** |
| Physical series | 29 | 32 | **39** |
| Physical points | 2,899 | 3,697 | **4,039** |
| SI X-calibrated series | 18 | 22 | **22** |
| SI both-axis series | 6 | 10 | **10** |
| SI READY panels | 1 | 3 | **3** |
| Flagged series | 0 | 0 | **0** |
| Fake READY | 0 | 0 | **0** |

The only per-paper change vs B9 is `B1-P15`: 0 -> 7 physical series / 342 points
(6 X-calibrated series, 6 X anchors). 7/7 B9 READY panels are retained and no READY panel is lost.

### T1 below-panel OCR passthrough (core goal of this dispatch)

| X anchor source | Series |
|---|---:|
| `OCR` (regular path) | 17 |
| `UNRESOLVED` | 150 |
| `OCR_BELOW_PANEL_FALLBACK` | **0** |

`below_panel_fallback` diagnostics in the output: **0**. The T1 fallback never fired in Part A.
`B1-P15`'s X recovery came from the regular OCR path, not from the below-panel passthrough, and the
10 G2 target Panels remain unrecovered.

### The 24 V6.1-F1 target Panels

| F1 class | Targets | Exact Panel present | X recovered | Both axes recovered | READY recovered |
|---|---:|---:|---:|---:|---:|
| G1 merged subplots | 7 | 7 | 2 | 2 | 1 |
| G2 tick row outside band | 10 | 10 | 0 | 0 | 0 |
| G5 other | 7 | 6 | 6 * | 0 | 0 |
| **Total** | **24** | **23** | **8** | **2** | **1** |

\* G5 Panels already had X calibrated in B6; their both-axes / READY gain is 0.

| Paper | Figure / Panel | F1 class (axis) | Panel present | X calibrated | Both axes | READY | Figure totals in B10 |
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
| B1-P11 | SI_FIG_P16_15 / auto-frame-03 | G1 (X) | yes | 4 | 4 | yes | panels 3, both-cal series 7, READY 2 |
| B1-P11 | SI_FIG_P18_17 / auto-02 | G5 (BOTH) | yes | 3 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P21_20 / auto-frame-03 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-04 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-07 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P11 | SI_FIG_P28_27 / auto-frame-09 | G2 (X) | yes | 0 | 0 | no | panels 3, both-cal series 0, READY 0 |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-01 | G1 (X) | yes | 6 | 6 | no | panels 2, both-cal series 6, READY 0 |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-02 | G2 (X) | yes | 0 | 0 | no | panels 2, both-cal series 6, READY 0 |
| B1-P17 | MAIN_FIG_P5_02 / auto-frame-01 | G1 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P18 | MAIN_FIG_P10_04 / auto-frame-02 | G1 (X) | yes | 0 | 0 | no | panels 3, both-cal series 8, READY 2 |
| B1-P18 | MAIN_FIG_P66_48 / auto-frame-01 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P18 | SI_FIG_P50_43 / auto-frame-01 | G2 (X) | yes | 0 | 0 | no | panels 1, both-cal series 0, READY 0 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-01 | G5 (Y) | yes | 0 | 0 | no | panels 4, both-cal series 10, READY 1 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-03 | G5 (Y) | yes | 12 | 0 | no | panels 4, both-cal series 10, READY 1 |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-08 | G5 (Y) | yes | 2 | 0 | no | panels 4, both-cal series 10, READY 1 |

### Zero regression and purity

- **B9's 7 READY Panels: 7/7 retained** (same paper/panel/figure IDs).
- **A-class non-CE papers: 10/10 zero READY**; `B1-P12`/`B1-P14` remain blocked.
- **Purity**: 0 flagged series, 0 fake READY (`reported >= 1` on 7/7 READY Panels), 0 VLM-created points.
- **X monotonicity**: 36/36 dual-axis series are non-decreasing in X, 0 violations.
- **2-anchor fits**: 3 series in `B1-P11/auto-frame-02` share anchors 40 and 200; no new 2-point
  pseudo-calibration was introduced by the below-panel passthrough.
- Blocking reasons: `CURVES_MISSING_OR_UNCALIBRATED` 23, `NO_REPORTED_CONDITIONS` 5,
  `NON_TARGET_PANEL_AXIS_MISMATCH` 1.

## Part B - T1 export closure / T2 retry smoke (`B1-P19` only)

`--semantic-provider opencode-cli --semantic-model opencode-go/subq-savant-1.4-free`,
default `zero-match-only` and default timeout.

| Item | Value |
|---|---:|
| Papers processed / skipped by selection | 1 / 19 |
| Failed / retried | 0 / 0 |
| Elapsed | 733.8 s |
| Peak RSS | 546.4 MiB |
| `B1-P19/auto-frame-02` READY | **yes** (`reported=22`) |
| Physical points | **1,395** |
| Attribution rows | 80, all `ABSTAIN` / `OPENCODE_CLI_FAILURE` |
| Verified `REPORTED` rows | **0** |
| CLI calls (usage `calls`) | **2** (initial + one retry) |
| Exported `semantic_provider_verified` bindings | **0** |
| Deterministic `REPORTED`/`EXPLICIT_ABSENT` overridden | **0** |
| `semantic_usage` totals | calls 2, input 12,462, output 738, reasoning 13,890, cache_read 1,536, cache_write 0, cost 0 |

**Assessment**: gate 1 and gate 4 pass; gates 2 and 3 are **not demonstrated**. The T2 retry did fire
(`calls=2`) and the endpoint returned real tokens both times (738 output tokens), but neither response
parsed into a valid attribution, so all 80 rows are CLI failures and no verified binding existed to
exercise the T1 export path.

## Remaining blockers, ranked

1. **G2 X tick row outside Panel and band** - 0/10 recovered; the T1 below-panel passthrough did not fire
   in Part A (0 series), so the dominant blocker is unchanged.
2. **opencode-cli condition call still fails** - 2 calls with real usage but unparseable output;
   T1 export closure remains unverified.
3. **G1 merged subplots** - 2/7 recovered (B1-P15 gain); 5 remain.
4. **Y-axis finalization** - 0/7 G5 Panels reached both axes / READY.
5. **Residual 2-anchor X fit** - 3 series in one B1-P11 Panel.

## Verdict

**CONDITIONAL GO**

- Part A is again a clean net gain: 7/7 READY retained, physical series 32 -> 39, points 3,697 ->
  4,039, A-class 10/10, 0 flagged, 0 fake READY, full X monotonicity.
- But the dispatch's core goal is not met: `OCR_BELOW_PANEL_FALLBACK` fired 0 times and G2 recovery is
  0/10.
- Part B cannot close T1: the retried condition call still produced no parseable attribution.

## Integrity

- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No source PR was created, merged or closed; evidence lives only under
  `test_outputs/b10_main_v62_blind_pilot_20papers_20261216/` on the report branch.
- `EVIDENCE_SHA256.txt` locks the 20 Main / 12 SI PDF hashes and every delivered report file.
- Key-leak regex scan over all delivered files and both run logs: 0 findings.
