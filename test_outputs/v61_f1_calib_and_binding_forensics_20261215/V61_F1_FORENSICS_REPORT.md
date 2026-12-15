# V6.1-F1 - uncalibrated Panel classification and verified-binding forensics

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `e9df4401a8cf82a22c5c1f495887c969e36b9fa9` (detached worktree, 40-character `git rev-parse HEAD` verified)
**Data sources (read-only)**: the persisted B6 20-paper output, and the B8 v2 / v3 Stage 1 smoke outputs.
**Constraints honoured**: no 20-paper rerun, no VLM call, no `opencode` CLI call; only local deterministic OCR
replay on already-persisted crops. No project source, test or configuration was modified.

Redaction: anonymous paper IDs, figure/panel IDs, rule names, axis numbers and counts only
(JSON strings <= 120). No paper text, caption, title or local path is included.
Structured data: `V61_F1_SUMMARY.json`.

---

## Target 1 - Panels with raw trace points but zero dual-axis physical series (B6)

Scan rule: a Panel counts when it has at least one series with raw points and **zero** series with
numeric (x, y) points. 24 Panels qualify across 8 papers
(`B1-P01` 1, `B1-P08` 2, `B1-P09` 4, `B1-P11` 8, `B1-P15` 2, `B1-P17` 1, `B1-P18` 3, `B1-P19` 3).

### Classification counts (generic root cause, not per paper)

| Class | Meaning | Panels |
|---|---|---:|
| G1 | merged multi-subplot tick row (duplicate or non-monotonic values) | 7 |
| G2 | X tick row outside the Panel bbox or the X search band | 10 |
| G3 | OCR found no multi-token numeric row | 0 |
| G4 | row/linear-consensus rejection after in-band candidates | 0 |
| G5 | other: Y-axis failure after X calibration, or no Panel image | 7 |

Failing axis: **X 17, Y 6, both 1**. Every X-failing Panel ends in
`x_calibration=None` with diagnostic `NO_ROBUST_LINEAR_CONSENSUS`. Y failures split into
`NO_ROBUST_LINEAR_CONSENSUS` (4), `AMBIGUOUS_SLOPE_SCALE_COMPETITION` (1) and
`ROBUST_LINEAR_CONSENSUS_SELECTED` yet not finalized (2).

### Per-Panel evidence

| Paper | Figure / Panel | Raw series / points | X status | Y status | Class (axis) | Key numbers |
|---|---|---:|---|---|---|---|
| B1-P01 | SI_FIG_P14_07 / auto-frame-01 | 5 / 522 | None:6 | CALIBRATED_NUMERIC:4,None:2 | G1 (X) | tick y=356.0 h=375.0; gap bbox=-19.0 band=-49.2; band=[268.8, 405.2]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P08 | SI_FIG_P20_19 / auto-frame-03 | 1 / 19 | None:2 | None:2 | G2 (X) | tick y=191.0 h=84.0; gap bbox=107.0 band=113.2; band=[56.2, 77.8]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P08 | SI_FIG_P20_19 / auto-frame-04 | 1 / 23 | None:2 | None:2 | G2 (X) | tick y=149.0 h=161.0; gap bbox=-12.0 band=1.1; band=[102.1, 147.9]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P09 | SI_FIG_P12_14 / auto-frame-02 | 4 / 169 | None:5 | None:5 | G1 (X) | tick y=366.0 h=239.0; gap bbox=127.0 band=123.3; band=[165.3, 242.7]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P09 | SI_FIG_P12_14 / auto-frame-04 | 6 / 296 | None:7 | None:7 | G1 (X) | tick y=366.0 h=265.0; gap bbox=101.0 band=116.4; band=[170.4, 249.6]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P09 | SI_FIG_P12_14 / auto-frame-07 | 1 / 1 | CALIBRATED_NUMERIC:1,None:2 | None:3 | G5 (Y) | band=[160.1, 231.9]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=NO_ROBUST_LINEAR_CONSENSUS; Y_AXIS_NOT_CONSENSUS (X calibrated) |
| B1-P09 | SI_FIG_P13_15 / auto-frame-01 | 7 / 306 | None:8 | CALIBRATED_NUMERIC:5,None:3 | G2 (X) | tick y=366.0 h=336.0; gap bbox=30.0 band=-40.8; band=[265.2, 406.8]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P11 | SI_FIG_P13_12 / auto-frame-02 | 4 / 907 | CALIBRATED_NUMERIC:4,None:1 | None:5 | G5 (Y) | band=[561.8, 848.2]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=AMBIGUOUS_SLOPE_SCALE_COMPETITION; Y_AXIS_NOT_CONSENSUS (X calibrated) |
| B1-P11 | SI_FIG_P16_15 / auto-frame-01 | 4 / 271 | CALIBRATED_NUMERIC:4,None:1 | None:5 | G5 (Y) | band=[137.2, 198.8]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=ROBUST_LINEAR_CONSENSUS_SELECTED; Y_AXIS_NOT_CONSENSUS (X calibrated) |
| B1-P11 | SI_FIG_P16_15 / auto-frame-03 | 1 / 236 | None:2 | CALIBRATED_NUMERIC:1,None:1 | G1 (X) | tick y=324.0 h=347.0; gap bbox=-23.0 band=5.7; band=[219.7, 318.3]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P11 | SI_FIG_P18_17 / auto-02 | 2 / 412 | CALIBRATED_NUMERIC:3,None:1 | None:4 | G5 (both) | NO_PANEL_IMAGE_OR_GEOMETRY |
| B1-P11 | SI_FIG_P21_20 / auto-frame-03 | 1 / 21 | None:2 | CALIBRATED_NUMERIC:1,None:1 | G2 (X) | tick y=779.0 h=372.0; gap bbox=407.0 band=338.8; band=[303.8, 440.2]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P11 | SI_FIG_P28_27 / auto-frame-04 | 3 / 63 | None:4 | None:4 | G2 (X) | tick y=442.0 h=138.0; gap bbox=304.0 band=283.4; band=[109.4, 158.6]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P11 | SI_FIG_P28_27 / auto-frame-07 | 2 / 21 | None:3 | None:3 | G2 (X) | tick y=308.0 h=102.0; gap bbox=206.0 band=214.6; band=[62.6, 93.4]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P11 | SI_FIG_P28_27 / auto-frame-09 | 2 / 20 | None:3 | None:3 | G2 (X) | tick y=259.0 h=150.0; gap bbox=109.0 band=121.7; band=[94.7, 137.3]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-01 | 7 / 342 | None:8 | CALIBRATED_NUMERIC:6,None:2 | G1 (X) | tick y=261.0 h=241.0; gap bbox=20.0 band=-17.1; band=[191.9, 278.1]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-02 | 1 / 65 | None:2 | None:2 | G2 (X) | tick y=863.0 h=314.0; gap bbox=549.0 band=528.1; band=[231.1, 334.9]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P17 | MAIN_FIG_P5_02 / auto-frame-01 | 8 / 1115 | None:10 | CALIBRATED_NUMERIC:6,None:4 | G1 (X) | tick y=695.0 h=343.0; gap bbox=352.0 band=355.4; band=[234.4, 339.6]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P18 | MAIN_FIG_P10_04 / auto-frame-02 | 8 / 371 | None:9 | None:9 | G1 (X) | tick y=268.0 h=139.0; gap bbox=129.0 band=140.2; band=[88.2, 127.8]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P18 | MAIN_FIG_P66_48 / auto-frame-01 | 7 / 178 | None:8 | CALIBRATED_NUMERIC:7,None:1 | G2 (X) | tick y=330.0 h=229.0; gap bbox=101.0 band=93.6; band=[157.6, 236.4]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P18 | SI_FIG_P50_43 / auto-frame-01 | 7 / 178 | None:8 | CALIBRATED_NUMERIC:7,None:1 | G2 (X) | tick y=324.0 h=220.0; gap bbox=104.0 band=97.3; band=[149.3, 226.7]; xdiag=NO_ROBUST_LINEAR_CONSENSUS |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-01 | 2 / 752 | None:9 | None:9 | G5 (Y) | band=[593.9, 886.1]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=NO_ROBUST_LINEAR_CONSENSUS; Y_AXIS_NOT_CONSENSUS (X calibrated) |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-03 | 12 / 488 | CALIBRATED_NUMERIC:12,None:1 | None:13 | G5 (Y) | band=[174.7, 273.3]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=NO_ROBUST_LINEAR_CONSENSUS; Y_AXIS_NOT_CONSENSUS (X calibrated) |
| B1-P19 | MAIN_FIG_P8_05 / auto-frame-08 | 1 / 819 | CALIBRATED_NUMERIC:2,None:1 | None:3 | G5 (Y) | band=[231.1, 334.9]; xdiag=ROBUST_LINEAR_CONSENSUS_SELECTED; ydiag=ROBUST_LINEAR_CONSENSUS_SELECTED; Y_AXIS_NOT_CONSENSUS (X calibrated) |

### Observations

- **G1 (7 Panels)**: the OCR tick row mixes two subplots, e.g. values `[0, 30, 60, 90, 120, 150, 180,
  0, 30, 60, 120, 150, 180]` (`B1-P01`) or `[0, 50, 100, 150, 200, 50, 100, 150]` (`B1-P17`). The Panel
  is a merged multi-plot box; the X row is non-monotonic by construction, so the robust line selector
  cannot fit it.
- **G2 (10 Panels)**: the tick row exists in the figure OCR but lies below the Panel bbox and outside
  both the 22% band and the 40% T65 fallback. Pixel gaps range from 1.1 px (`B1-P08/auto-frame-04`) to
  549 px (`B1-P15/auto-frame-02`).
- **Y failures (6)**: X calibrated, Y column missing or ambiguous. Two Panels (`B1-P11/SI_FIG_P16_15/
  auto-frame-01`, `B1-P19/auto-frame-08`) reach `ROBUST_LINEAR_CONSENSUS_SELECTED` on the Y column but
  still end with no Y calibration (dropped at the Y-side assignment / final fit stage).
- **One Panel has no image** (`B1-P11/SI_FIG_P18_17/auto-02`).

### Relevant code

| Location | Behaviour |
|---|---|
| `panel_segmentation.py:1722` | Panel bbox starts as the plot frame box |
| `panel_segmentation.py:1760-1766` | vertical margin 20%, bottom margin 35% of frame height, bottom boundary |
| `panel_segmentation.py:1814-1819` | OCR row must be inside frame +/- bottom margin |
| `panel_segmentation.py:1863-1874` | left/right expansion plus bounded bottom expansion |
| `pipeline.py:5917` | `y0 <= center_y < y1` drops OCR rows below the Panel |
| `axis_text.py:1067` | X band margin `max(8, 0.22 * plot height)` |
| `axis_text.py:1086` | `in_bottom_band = y1 - margin_y <= cy <= y1 + margin_y` |
| `axis_text.py:1201-1207` | robust monotonic subset -> `NO_ROBUST_LINEAR_CONSENSUS` |
| `axis_text.py:1220-1224` | T65 fallback widens upward only |

## Target 2 - verified attributions that never reached the final bindings

### Case v2 (`B1-P19/auto-frame-02`, slot `cell_configuration`)

- 10 REPORTED rows, all identical: value `Zn||BC@Cu`, unit empty, scope `FIGURE`,
  evidence quote length 64 characters each (not reproduced).
- The metadata binding is `status=REPORTED`, `source=semantic_provider_verified`
  (`deterministic_status=CONFLICTING_EVIDENCE`).
- The exported `conditions.rule_bound_conditions[cell_configuration]` is `CONFLICTING_EVIDENCE`
  with three conflicting figure snippets, i.e. the semantic override is lost at export.
- **Root cause**: `exporter.py:1018` (and `exporter.py:1345`) recompute
  `bound_conditions = bind_conditions(condition_slots, contexts)` and never read
  `metadata["condition_bindings"]`; `_causal_contexts_for_series` (`exporter.py:792-836`) does not
  merge the semantic bindings either. The single-distinct-candidate rule at `pipeline.py:4877`
  was satisfied, so the metadata was correct - only the export dropped it.

### Case v3 (`B1-P11/auto-single-frame`, slot `voltage_window`)

- 2 REPORTED rows with **distinct values**: `0.6-1.5 V` and `1.5-1.8 V`, scope `FIGURE`,
  evidence quote lengths 26 and 24 characters (not reproduced).
- **Root cause**: `pipeline.py:4877` (`if len(distinct) != 1: ... continue`) - two distinct
  (value, unit, scope, quote) candidates for one slot are treated as a conflict and neither is adopted.

### Summary

| Run | Verified REPORTED rows | Groups | Bound | Drop rule |
|---|---:|---:|---:|---|
| v2 | 10 | 1 | 0 | export recomputation (`exporter.py:1018`, `:1345`) |
| v3 | 2 | 1 | 0 | multiple distinct candidates (`pipeline.py:4877`) |

## Recommendations

1. Export the semantic binding: in `exporter.py` prefer `metadata["condition_bindings"]` entries whose
   `source == "semantic_provider_verified"` over the recomputed deterministic binding (or merge them
   with the same slot/unit guards used in `pipeline.py`).
2. Resolve multi-candidate slots deterministically (e.g. prefer the candidate whose quote is a caption
   of the same figure and whose unit matches the slot unit) instead of dropping all candidates.
3. For X-axis loss: split merged multi-plot Panels before tick-row selection (G1), and allow the X band
   to extend to the figure bottom / lowest OCR tick row for the lowest frame (G2). The current bottom
   margin (35% of frame height, `panel_segmentation.py:1760-1766`) is still too small for 10/24 Panels.
4. For Y: investigate the two Panels where the Y column passed consensus but the final Y calibration was
   not produced (Y-side assignment / dual-axis resolution).

## Integrity

- Read-only: no project source, test or configuration was modified; no 20-paper rerun; no VLM or
  `opencode` CLI call. Only local deterministic OCR ran on persisted crops.
- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- `EVIDENCE_SHA256.txt` locks the PDF hashes of the 8 papers appearing in the forensics and every
  delivered report file.
