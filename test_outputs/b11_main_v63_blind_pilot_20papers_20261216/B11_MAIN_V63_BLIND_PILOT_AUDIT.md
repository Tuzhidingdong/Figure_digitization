# B11 - main V6.3 blind pilot (20 papers): process-tree early stop, G2 below-Panel boundary and seam fixes

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `origin/main` @ `586299535955e92573e681952995669124ce073e` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: the same 20 blind papers `B1-P01..B1-P20` (Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B6/B10 manifest)
**Environment**: isolated C: venv, standard `pip install -e ".[pdf,images,ocr,layout-yolo]"` (no shim, cached official DocLayout-YOLO weights)
**Mode**: headless, read-only on sources; native scheduler, 1 worker, `--layout-backend yolo --layout-dpi 200`

Redaction: anonymous IDs, figure/Panel IDs, rule names, axis numbers and counts only (strings <= 120).
No paper text, caption, title, screenshot, local path or credential is included.

---

## Part B (Step 1) - single-paper `B1-P19` semantic export smoke

`--semantic-provider opencode-cli --semantic-model opencode-go/subq-savant-1.4-free`,
default `zero-match-only` and default timeout (120 s).

| Item | B10 (V6.2) | **B11 (V6.3)** | Verdict |
|---|---:|---:|---|
| Elapsed | 733.8 s | **300.3 s** | PASS (speed) |
| Peak RSS | 546.4 MiB | 470.5 MiB | - |
| `usage.calls` | 2 (initial + one retry) | **2** (initial + one timeout-only retry) | no invalid retry |
| Attribution rows | 80, all `ABSTAIN` | **96, all `ABSTAIN`** | - |
| `OPENCODE_CLI_FAILURE` rows | 80 | **96** | FAIL (valid attributions) |
| Verified `REPORTED` rows | 0 | **0** | FAIL |
| Exported `semantic_provider_verified` bindings | 0 | **0** | FAIL (export closure) |
| Deterministic `REPORTED`/`EXPLICIT_ABSENT` overridden | 0 | **0** | 0 (vacuous) |
| `semantic_usage.totals` | calls, input, output, reasoning, cache_read, cache_write, cost | **calls only** | token fields missing |
| `auto-frame-02` READY | yes | **yes** (`READY_FOR_CAUSAL_REVIEW`) | PASS |
| `auto-frame-02` reported slots / points | 22 / 1,395 | **22 / 1,395** | PASS (>= 1,395) |
| Orphan `opencode`/node processes | - | **0** (process set identical before/after) | PASS |
| Credential scan | - | **0 findings** (144 files) | PASS |

**Early-stop evidence.** The V6.3 streaming path (`semantic_provider.py:1132`) watches NDJSON lines and
stops the process tree as soon as a `step-finish` record yields a parseable payload
(`:1230-1280`, `_terminate_process_tree` at `:767`). A timestamped local probe with the same prompt
showed **only a `step-start` event within 130 s** - no text, no `step-finish`. Both production calls
therefore hit the 120 s deadline and raised `TIMEOUT_EXPIRED` (`:1311`); the exactly-one timeout-only
degradation retry (`:1414-1428`) fired, so `calls = 2`. The wall time is now bounded by the timeout
(300.3 s) instead of the 455 s child-process hang seen in B10b, and no orphan survives.

**Assessment**: the process-tree early stop and deadline enforcement work (speed gate PASS, no
orphans); the semantic answer does not arrive within the default 120 s on this host, so no valid
attribution, no token usage and no `semantic_provider_verified` export could be produced.

---

## Part A (Step 2) - 20-paper deterministic main regression

| Run metric | Value |
|---|---:|
| Papers | 20 |
| Completed / completed with review | 12 / 8 |
| Failed / retried / skipped | **0 / 0 / 0** |
| `BrokenProcessPool` | 0 |
| Read-only cleanup errors | none (`sfd_temp_cleanup_succeeded = true`) |
| Workers | 1 |
| Elapsed | **3,926.3 s** |
| Peak RSS | **1,429.4 MiB** |

### B6 -> B9 -> B10 -> B11 funnel

| Metric | B6 | B9 | B10 | **B11 (V6.3)** |
|---|---:|---:|---:|---:|
| CE candidate papers | 8 | 8 | 8 | **8** |
| Physical-curve papers | 4 | 4 | 5 | **5** |
| READY papers | 4 | 4 | 4 | **5** |
| READY panels | 5 | 7 | 7 | **8** |
| Physical series | 29 | 32 | 39 | **33** |
| Physical points | 2,899 | 3,697 | 4,039 | **3,803** |
| SI X-calibrated series | 18 | 22 | 22 | **23** |
| SI both-axis series | 6 | 10 | 10 | **11** |
| SI READY panels | 1 | 3 | 3 | **4** |
| Flagged series | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | **0** |

**Per-paper changes vs B10**: `B1-P09` +1 physical series / +106 points / +1 READY Panel;
`B1-P15` **-7 physical series / -342 points** (its X calibration from B10 is lost; it had 0 READY
Panels before and after). Net: -6 series / -236 points. All other 18 papers are identical.

### G2 special check and the 24 F1 targets

`OCR_BELOW_PANEL_FALLBACK` in Part A: **triggered 0 times, succeeded 0 times**
(`below_panel_fallback_series = 0`, `below_panel_fallback_diagnostics = 0`).
X-anchor sources: `UNRESOLVED` 137, `OCR` 24 (B10: 150 / 17).
So the widened downward band (`axis_text.py:1541-1545`) recovers X ticks through the regular OCR
path, while the below-Panel collector (`pipeline.py:2434`, plot-frame boundary at `:2404`,
call site `:6095-6098`) still contributes no series in this pilot.

| F1 class | Targets | Exact Panel present | X recovered | Both axes | READY |
|---|---:|---:|---:|---:|---:|
| G1 merged subplots | 7 | 7 | 1 | 1 | 1 |
| **G2 tick row outside band** | **10** | **10** | **1** | **1** | **1** |
| G5 other | 7 | 6 | 7 | 0 | 0 |
| **Total** | **24** | **23** | **9** | **2** | **2** |

B10 comparison: G1 2/2/1, G2 0/0/0, G5 6/0/0, total 8/2/1.

The ten G2 targets:

| Paper | Figure / Panel | X calibrated | Both axes | READY |
|---|---|---:|---:|---|
| B1-P08 | SI_FIG_P20_19 / auto-frame-03 | 0 | 0 | no |
| B1-P08 | SI_FIG_P20_19 / auto-frame-04 | 0 | 0 | no |
| B1-P09 | SI_FIG_P13_15 / auto-frame-01 | **1** | **1** | **yes** |
| B1-P11 | SI_FIG_P21_20 / auto-frame-03 | 0 | 0 | no |
| B1-P11 | SI_FIG_P28_27 / auto-frame-04 | 0 | 0 | no |
| B1-P11 | SI_FIG_P28_27 / auto-frame-07 | 0 | 0 | no |
| B1-P11 | SI_FIG_P28_27 / auto-frame-09 | 0 | 0 | no |
| B1-P15 | MAIN_FIG_P4_03 / auto-frame-02 | 0 | 0 | no |
| B1-P18 | MAIN_FIG_P66_48 / auto-frame-01 | 0 | 0 | no |
| B1-P18 | SI_FIG_P50_43 / auto-frame-01 | 0 | 0 | no |

Of the four G2 Panels sampled in B10b: `B1-P08/af04` 0, `B1-P09/af01` **recovered (READY)**,
`B1-P11/af03` 0, `B1-P18/af01` 0.

### READY panels (8) and zero-regression checks

| Paper | Figure | Panel | Reported slots | Series | X-monotonic |
|---|---|---|---:|---:|---|
| B1-P01 | MAIN_FIG_P5_03 | auto-frame-01 | 3 | 3 | 2/2 |
| B1-P09 | SI_FIG_P13_15 | auto-frame-01 | 4 | 2 | 1/1 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-02 | 8 | 4 | 3/3 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-03 | 10 | 5 | 4/4 |
| B1-P11 | SI_FIG_P19_18 | auto-single-frame | 2 | 2 | 1/1 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-03 | 24 | 8 | 6/6 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-05 | 7 | 7 | 2/2 |
| B1-P19 | MAIN_FIG_P8_05 | auto-frame-02 | 22 | 11 | 10/10 |

- **B10's 7 READY Panels: 7/7 retained** (same paper/figure/Panel IDs); 1 new (`B1-P09`).
- **A-class non-CE papers: 10/10 zero READY**; no blocked paper became READY.
- **0 fake READY** (all 8 READY Panels have `reported >= 1`), **0 flagged series**.
- **X monotonicity**: 31/31 dual-axis series non-decreasing, 0 violations.
- **2-anchor fits**: 3 series in `B1-P11/auto-frame-02` share anchors 40 and 200; no new 2-point
  pseudo-calibration was introduced.
- **Physical curve total is a regression**: 33 series / 3,803 points vs B10's 39 / 4,039,
  caused by `B1-P15` losing its 7 calibrated series.

---

## Verdicts

| Criterion | Verdict |
|---|---|
| Part B early-stop speed / no hang / no orphan | **PASS** |
| Part B valid attributions | **FAIL** (0 verified `REPORTED`, 96/96 CLI failure) |
| Part B V6.1-T1 export closure | **FAIL** (0 `semantic_provider_verified` bindings) |
| Part B no regression on `B1-P19/auto-frame-02` | **PASS** (READY, 22 slots, 1,395 points) |
| Part B usage fields + safety | **PARTIAL** (calls yes, tokens no; 0 orphans; 0 key hits) |
| Part A G2 activation (T2 + T3) | **PARTIAL** (G2 1/10; below-Panel fallback still 0) |
| Part A zero regression on READY / A-class / fake READY / monotonic X | **PASS** |
| Part A physical curve total | **REGRESSION** (33 / 3,803 vs 39 / 4,039) |

## Deliverables

- `B11_SUMMARY.json` - redacted structured evidence (max string 101).
- `B11_READY_SAMPLE_REDACTED.json` - the 8 READY Panels, redacted.
- `EVIDENCE_SHA256.txt` - Main 20/20 + SI 12/12 PDF hashes and report file hashes.

## Integrity

- Read-only: no project source, test or configuration was modified; the main workspace was not touched.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; the key-leak regex scan on the delivered files reports 0 findings.
