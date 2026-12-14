# B5 - V6.0-M3-RC (PR #118) blind pilot on the 20 B1 papers

**Source**: `feat/v6.0-m3-rc-wire-layout-and-semantic-20261214` @ `eca82f2ed5588aa3ebbc9fcd06b26279f8bbcf9c`
(Parent of the report branch; detached worktree verified with a 40-character `git rev-parse HEAD`.)
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 Main PDF SHA256 re-hashed and equal to the
B1 selection record; 12 papers carry an SI PDF and 12/12 SI SHA256 equal the upstream evidence-index inventory
(`B1-P17` has no SI PDF upstream, as in V6.0-M2). Main and SI PDFs were copied into the temporary input
packages so the layout backend can read them locally.
**Profile**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr --layout-backend yolo --layout-dpi 200
--semantic-provider none --min-free-memory-mb 256`, native scheduler, 1 worker (same default as B1-B4),
independent temp output directory on C:.

Redaction: anonymous IDs, rule names, counts and short diagnostic phrases only (<= 120 characters).
No PDF, full text or screenshot is included. Structured data: `B5_SUMMARY.json`;
READY sample: `B5_READY_SAMPLE_REDACTED.json`.

## Native run

| Item | Value |
|---|---:|
| Papers seen / eligible | 20 / 20 |
| Completed + completed_with_review | 12 + 8 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 3,893.7 s |
| Mean per paper | 194.7 s |
| Peak RSS (parent + worker) | 1,398.1 MiB |
| Workers | 1 |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** (run-local temp cleanup succeeded) |
| Worker shutdown | `WORKERS_REAPED`, no error |

## B1 -> B5 funnel

| Metric | B1 | B2 | B3 | B4 | **B5 (V6.0-M3-RC)** |
|---|---:|---:|---:|---:|---:|
| CE candidate figure papers | 4/20 | 8/20 | 8/20 | 19/20 * | **8/20** |
| Physical-curve papers | 1/20 | 3/20 | 4/20 | 8/20 | **4/20** |
| READY papers | 1/20 | 2/20 | 3/20 | 5/20 | **3/20** |
| READY panels | 2 | 3 | 4 | 8 | **4** |
| Physical series | 13 | 30 | 32 | 62 | **32** |
| Physical points | 531 | 2,268 | 2,405 | 6,487 | **2,405** |
| Flagged series | 0 | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | 0 | **0** |
| Insufficient-point series | 35 | 60 | 53 | 149 | **72** |
| `corroborated_by=PANEL` | 0 | 10 | 10 | 13 | **10** |

\* CE-hit counts are stage-dependent. B1-B3 and B5 count figures matched by the profile
(`DETERMINISTIC_PROFILE_MATCH` in the persisted inventory, or a `MATCHED` prefilter audit); B4's 19/20 was a
prefilter-stage count. In B5 the prefilter audit is written before layout and stays
`DEFERRED_UNTIL_PDF_LAYOUT_EXTRACTION` on the 12 SI papers, so the run-report `matched_figures=2` covers only
the two pre-layout `MATCHED` papers and is not comparable to B3.

Per-paper B5 matched-figure counts are exactly the B3 set: `B1-P01` 2, `B1-P08` 1, `B1-P09` 2, `B1-P11` 6,
`B1-P15` 2, `B1-P17` 1, `B1-P18` 3, `B1-P19` 1; all other papers 0.

## Per-paper B5 output

| Paper | CE figures | Physical series | Physical points | READY panels |
|---|---:|---:|---:|---:|
| B1-P01 | 2 | 2 | 137 | 1 |
| B1-P08 | 1 | 0 | 0 | 0 |
| B1-P09 | 2 | 0 | 0 | 0 |
| B1-P11 | 6 | 0 | 0 | 0 |
| B1-P15 | 2 | 7 | 342 | 0 |
| B1-P17 | 1 | 0 | 0 | 0 |
| B1-P18 | 3 | 13 | 531 | 2 |
| B1-P19 | 1 | 10 | 1,395 | 1 |
| other 12 | 0 | 0 | 0 | 0 |

## SI layout recovery (core breakthrough check)

Totals over the 12 papers with an SI PDF:

| Item | Value |
|---|---:|
| SI figures in the persisted output inventories | 374 |
| SI figures supplied by `layout-yolo` with saved crop | **301** |
| SI panels entering downstream extraction | 16 |
| SI series with raw (uncalibrated) points | 27 |
| SI series with X calibrated | 1 |
| SI series with Y calibrated | 13 |
| SI series with both axes calibrated | **0** |
| SI panels with numeric (x, y) points | **0** |
| SI READY panels | **0** |

| Paper | SI figures | Layout-supplied | Saved crops | SI panels | Series with raw points | Both axes |
|---|---:|---:|---:|---:|---:|---:|
| B1-P01 | 39 | 23 | 23 | 1 | 0 | 0 |
| B1-P02 | 26 | 23 | 23 | 0 | 0 | 0 |
| B1-P05 | 29 | 16 | 16 | 0 | 0 | 0 |
| B1-P06 | 19 | 14 | 14 | 0 | 0 | 0 |
| B1-P08 | 35 | 35 | 35 | 3 | 2 | 0 |
| B1-P09 | 30 | 30 | 30 | 4 | 18 | 0 |
| B1-P10 | 21 | 21 | 21 | 0 | 0 | 0 |
| B1-P11 | 49 | 27 | 27 | 6 | 0 | 0 |
| B1-P13 | 34 | 32 | 32 | 0 | 0 | 0 |
| B1-P15 | 30 | 21 | 21 | 1 | 0 | 0 |
| B1-P16 | 15 | 13 | 13 | 0 | 0 | 0 |
| B1-P18 | 47 | 46 | 46 | 1 | 7 | 0 |

### B3 SI panels that had 0 points

| Paper | Figure | Saved crop | Raw points | Both axes | READY |
|---|---|---:|---:|---:|---:|
| B1-P08 | SI_FIG_P20_19 | yes | 42 | 0 | 0 |
| B1-P09 | SI_FIG_P12_14 | yes | 466 | 0 | 0 |
| B1-P09 | SI_FIG_P13_15 | yes | 306 | 0 | 0 |
| B1-P11 | SI_FIG_P13_12 | **no** | 0 | 0 | 0 |
| B1-P11 | SI_FIG_P16_15 | **no** | 0 | 0 | 0 |
| B1-P11 | SI_FIG_P18_17 | **no** | 0 | 0 | 0 |
| B1-P11 | SI_FIG_P19_18 | **no** | 0 | 0 | 0 |
| B1-P11 | SI_FIG_P21_20 | **no** | 0 | 0 | 0 |
| B1-P11 | SI_FIG_P28_27 | **no** | 0 | 0 | 0 |
| B1-P18 | SI_FIG_P50_43 | yes | 178 | 0 | 0 |

### Findings

1. **Image recovery works.** All 12 SI papers report `PDF_LAYOUT_SI_ASSETS_SUPPLEMENTED`; 301 SI figures
   were rendered, persisted under `evidence/` and referenced by the output inventory with
   `OUTPUT_EVIDENCE_ASSET`. This is the first B-series run in which SI figure images exist at all
   (B3/B4: 0 saved SI crops).
2. **Numeric yield is still zero.** The 16 SI panels that entered extraction produced 27 series with raw
   points but only 1 X-calibrated and 13 Y-calibrated series, so no SI series has numeric (x, y) points and
   no SI panel is READY. This is the same X-axis failure class as B2b: the traced points exist, the X axis
   is not calibrated.
3. **B1-P11 merge gap.** The six upstream SI inventory entries of B1-P11 keep
   `UPSTREAM_EVIDENCE_INDEX_BBOX_UNRESOLVED` / `NO_SAVED_PANEL_IMAGE`; the layout images were appended as
   new figure IDs instead of filling those entries, and the new IDs were rejected by the profile. Their
   OCR status stays `NOT_RUN`.
4. **Profile filtering dominates.** Of all figures in the output inventories, 301 layout SI figures are
   `REJECTED_BY_TASK_PROFILE`; the accepted set is identical to B3, which is why the funnel equals B3.

## Zero regression and purity

- **B3 READY retention: 4/4.** `B1-P01/auto-frame-01` (`MAIN_FIG_P5_03`),
  `B1-P18/auto-frame-03` and `B1-P18/auto-frame-05` (`MAIN_FIG_P10_04`), `B1-P19/auto-frame-02`
  (`MAIN_FIG_P8_05`) are all READY again with the same panel IDs.
- **A-class non-CE papers: 10/10 zero READY** (`B1-P02/03/05/06/07/10/12/13/14/20`).
- **B4 false READY blocked.** `B1-P12` and `B1-P14` were READY in B4; in B5 they have 0 panels and 0 READY.
- **Purity**: 0 flagged series, 0 fake READY (`reported_condition_slot_count >= 1` on 4/4 READY panels),
  72 insufficient-point series blocked.
- **Blocking reasons** across non-READY panels: `CURVES_MISSING_OR_UNCALIBRATED` 23,
  `NO_REPORTED_CONDITIONS` 8, `NON_TARGET_PANEL_AXIS_MISMATCH` 1.
- **READY sample checks**: all Y values inside 0-110, all X values inside 0-100000, X non-decreasing on
  100% of calibrated series, 0 points outside the profile Y range, all panels with `reported >= 1`.
- **Condition caveats** (unchanged from B3): both B1-P18 READY panels bind `cell_configuration=Zn//Zn`,
  which is a non-CE symmetric cell; B1-P19 binds `cell_configuration=CONFLICTING_EVIDENCE`; B1-P01 binds
  only `electrolyte_concentration=0.5 M` and leaves the other slots `NOT_REPORTED`.

## Environment adaptation (isolated venv only)

- The project was installed with `pip install -e ".[pdf,images,ocr,layout-yolo]"` into a fresh venv under
  the C: temp area; the main Python environment was not touched.
- `huggingface_hub` is imported by `doclayout_yolo` but is not declared by the upstream package, so it was
  installed explicitly in that venv.
- `doclayout_yolo 0.0.4` inherits `PyTorchModelHubMixin.from_pretrained`, which cannot resolve the
  weights-only HF repository (no `config.json` / `pytorch_model.bin`; it falls back to a missing
  `yolov10n.pt`). A local shim in the venv's installed copy loads the official `.pt` via `hf_hub_download`.
  No project source, test or configuration file was changed. Weights were already cached locally from V6.0-M2.

## Verdict

**CONDITIONAL GO**

- Clean native run: 0 failed / 0 retried / 0 skipped, no `BrokenProcessPool`, no read-only cleanup error.
- Zero regression and clean purity: 4/4 B3 READY panels kept, A-class 10/10 zero READY, B4's two false
  READY papers blocked, 0 flagged, 0 fake READY.
- SI image recovery is verified, but the SI numeric yield is 0/16 panels: layout-sourced SI crops still
  fail X-axis calibration. The funnel is exactly B3 (32 series / 2,405 points / 4 READY panels).
- Blockers before GO: X-axis calibration on layout-sourced SI panels; merge of upstream SI entries
  (B1-P11); subfigure splitting for multi-plot SI pages.

## Integrity

- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No source PR was created, merged or closed; this evidence lives only under
  `test_outputs/b5_v60_m3_rc_blind_pilot_20papers_20261214/` on the report branch.
- `EVIDENCE_SHA256.txt` locks the 20 Main / 12 SI PDF hashes and every delivered report file.
