# B7 - V6.0-M4 (PR #119) opencode-cli semantic pilot on the 20 B1 papers

**Source**: `feat/v6.0-m4-opencode-cli-semantic-provider-20261214` @ `3edbc07b6deddbba8ba89e5fdf132d117d46e508`
(detached worktree, 40-character `git rev-parse HEAD` verified).
**Inputs**: the same 20 blind-pilot papers `B1-P01..B1-P20`; 20/20 Main PDF and 12/12 SI PDF SHA256 re-hashed
and equal to the B1/B6 manifest.
**Profile / run**: `configs/profiles/example_azib_ce.yaml`, `--all --ocr --layout-backend yolo
--layout-dpi 200 --semantic-provider opencode-cli --semantic-model opencode-go/subq-savant-1.4-free
--semantic-timeout-s 90 --min-free-memory-mb 256`, native scheduler, 1 worker, isolated C: venv.

Redaction: anonymous IDs, figure/panel IDs, rule names, counts and short reason codes only
(<= 120 characters). No API key, token, private URL, PDF text or screenshot is included.
Structured data: `B7_SUMMARY.json`; READY sample: `B7_READY_SAMPLE_REDACTED.json`.

## 1. Preflight gate (30 s connectivity)

| Probe | Result |
|---|---|
| `opencode` CLI | v2.2.5, local login reused, no API key |
| CLI probe `opencode run --format json --model opencode-go/subq-savant-1.4-free --file <test image>` | **PASS**: exit 0, valid NDJSON, no auth/permission error, image content correctly read |
| Provider probe `OpencodeCliSemanticProvider.assess_figure(...)` | **PASS**: valid JSON parsed, `status=ABSTAIN`, `reason_code=INSUFFICIENT_EVIDENCE` (bare tick probe image), no auth error |

## 2. Native run

| Item | Value |
|---|---:|
| Papers seen / eligible | 20 / 20 |
| Completed + completed_with_review | 9 + 11 |
| **Failed / retried / skipped** | **0 / 0 / 0** |
| Elapsed | 17,272.9 s (4.8 h) |
| Mean per paper | 863.6 s |
| Peak RSS (parent + worker) | 1,263.8 MiB |
| Workers | 1 |
| `BrokenProcessPool` | **none** |
| Read-only cleanup errors | **none** (temp cleanup succeeded) |

## 3. Funnel B1 -> B3 -> B6 -> B7

| Metric | B1 | B3 | B6 | **B7 (VLM)** |
|---|---:|---:|---:|---:|
| CE candidate figure papers | 4/20 | 8/20 | 8/20 | **11/20** * |
| Physical-curve papers | 1/20 | 4/20 | 4/20 | **5/20** |
| READY papers | 1/20 | 3/20 | 4/20 | **3/20** |
| READY panels | 2 | 4 | 5 | **4** |
| Physical series | 13 | 32 | 29 | **36** |
| Physical points | 531 | 2,405 | 2,899 | **3,059** |
| Flagged series | 0 | 0 | 0 | **0** |
| Fake READY | 0 | 0 | 0 | **0** |
| Insufficient-point series | 35 | 53 | 102 | **146** |

\* B7 counts figures accepted by either the deterministic profile (`DETERMINISTIC_PROFILE_MATCH`) or the
VLM (`SEMANTIC_MATCH`): 8 deterministic papers + 3 VLM-only papers (`B1-P10`, `B1-P13`, `B1-P16`, all
A-class). The prefilter audit is deferred on the 12 SI papers as in B5/B6, so the run-report
`matched_figures=2` is not comparable.

SI-specific (B6 -> B7): SI panels 20 -> 25, series with raw points 55 -> 70, X-calibrated 18 -> 28,
Y-calibrated 25 -> 34, both axes 6 -> 13, SI panels with numeric (x, y) 2 -> 3, SI READY 1 -> 1.

## 4. Semantic layer audit (`opencode-cli`)

| Item | Value |
|---|---|
| Model | `opencode-go/subq-savant-1.4-free` |
| Figure assessment calls (persisted) | **430** = 362 `ASSESSED` + 68 `ABSTAIN` |
| `matches_target=true` figures | 16 (papers P01, P08, P09, P10, P11 x4, P13, P15 x2, P16, P17, P18 x2, P19) |
| `ABSTAIN` breakdown | **58 `OPENCODE_CLI_FAILURE`** (CLI timeout / nonzero exit / invalid JSON), 10 genuine model abstentions |
| Condition attribution calls | **0** |
| `verify_semantic_evidence` verified slots (`source="semantic_provider_verified"`) | **0** |
| Slots blocked by the verifier | **0** |
| `additive_concentration` semantic slots | **0** (no 1 M / 3 M electrolyte misattribution via the VLM) |

**Wiring gap**: `_apply_semantic_condition_fallback` is called only when
`semantic_mode == "openai-compatible"` (`pipeline.py:5534`), and the panel rejection at
`pipeline.py:5424` is also openai-compatible-only. With `opencode-cli` the VLM therefore only performs
figure-level assessment; no condition is ever attributed or verified, which is why the verifier
statistics are zero by construction in this run.

**Figure/panel discrimination**: the VLM matched 16 figures, including the CE targets of `B1-P08`,
`B1-P09`, `B1-P11`, `B1-P15`, `B1-P18`, plus 3 A-class figures that the deterministic profile rejected
(`B1-P10`, `B1-P13`, `B1-P16`). It did **not** correct the `B1-P18` `Zn//Zn` caveat: both `B1-P18` READY
panels still bind `cell_configuration=Zn//Zn`.

## 5. Regression and purity

- **B6 READY panels: 4/5 retained** - `B1-P01/auto-frame-01`, `B1-P11/auto-frame-02`,
  `B1-P18/auto-frame-03`, `B1-P18/auto-frame-05`.
- **Lost**: `B1-P19/auto-frame-02`. The same panel keeps its 11 series, 10 calibrated series and 1,395
  physical points, but `reported_condition_slot_count` fell 22 -> 0 and the deterministic panel gate now
  reports `NON_TARGET_PANEL_AXIS_MISMATCH` + `NO_REPORTED_CONDITIONS`. The panel OCR text used by the
  binding is `Time h Potential V`, i.e. a sibling voltage-axis text, and the VLM panel signal
  (`_semantic_profile_signal`, `pipeline.py:5433`) replaced the deterministic OCR match in the
  condition contexts. The figure-level VLM assessment for `MAIN_FIG_P8_05` was `matches_target=true`
  (`TARGET_PANEL_FOUND`, panel a true), so the loss is not a direct figure rejection.
- **Gain**: `B1-P13` 0 -> 7 series / 160 points after a VLM `SEMANTIC_MATCH`; it is an A-class paper
  and still has 0 READY.
- **A-class non-CE papers: 10/10 zero READY**; `B1-P12`/`B1-P14` remain blocked.
- **Purity**: 0 flagged series, 0 fake READY (`reported_condition_slot_count >= 1` on 4/4 READY panels).
- Blocking reasons: `CURVES_MISSING_OR_UNCALIBRATED` 36, `NO_REPORTED_CONDITIONS` 16,
  `NON_TARGET_PANEL_AXIS_MISMATCH` 6.
- READY sample checks: Y inside 0-110, X inside 0-100000, X non-decreasing on all calibrated series,
  0 points outside the profile Y range.

## 6. 0 VLM-created points

The semantic provider writes only figure/panel assessments and condition attributions; it has no code
path that writes `raw_curve` points (verified by source search). Every one of the 36 physical series
keeps a geometric trace provenance, and the per-panel point counts of the retained panels are
unchanged from B6 (`B1-P19` 230 + 226, `B1-P18` 246/26, `B1-P01` 125, `B1-P11` SI panels).
**0 points were generated by the VLM.**

## 7. Cost / token accounting

The endpoint returns usage fields in `step-finish` events (`input`, `output`, `reasoning`, `cache.read`,
`cache.write`, `cost`), but the provider does not persist them. A minimal probe call measured
**input 5,283 / output 20 / reasoning 38 / cache read 768** tokens (cost 0). The run made about 430
figure calls, so a conservative lower bound is ~2.27 M prompt tokens (~114 k per paper); the real
prompts embed the Task Profile and a figure image and are larger. **These totals are estimates.**

## 8. Verdict

**CONDITIONAL GO**

- Preflight gate PASS, shim-free standard install, clean native run (0 failed / 0 retried / 0 skipped).
- Semantic layer produced 430 figure assessments (16 positive matches) and improved SI axis calibration
  (X 18 -> 28, both axes 6 -> 13); 0 flagged, 0 fake READY, A-class still 10/10 zero READY.
- Blockers / caveats:
  - 1 READY panel lost (`B1-P19`) through the panel-signal substitution, reported 22 -> 0;
  - 58/430 calls degraded to `ABSTAIN` (`OPENCODE_CLI_FAILURE`);
  - condition attribution and `verify_semantic_evidence` are not wired for `opencode-cli`
    (`pipeline.py:5534`), so 0 slots were verified;
  - `B1-P18` `Zn//Zn` non-CE caveat is not corrected by the VLM;
  - the VLM admitted 3 A-class figures (1 produced points).

## 9. Key-leak self-check

A regex scan (OpenAI-style keys, Bearer headers, api_key/token assignments, HF/GitHub/AWS tokens, private
key blocks) over every delivered file and the run console log returned **0 findings**. No API key or
token is written to any report, JSON, log or commit of this task.

## Integrity

- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No source PR was created, merged or closed; evidence lives only under
  `test_outputs/b7_v60_m4_opencode_cli_pilot_20papers_20261214/` on the report branch.
- `EVIDENCE_SHA256.txt` locks the 20 Main / 12 SI PDF hashes and every delivered report file.
