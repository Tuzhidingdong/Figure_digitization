# B19 - main V6.6-T5 blind pilot: Stage 1 hard gate (STOPPED, no Stage 2)

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `97cb5bc0436f686b4500e912e3e5e25a730ebb1f` (detached worktree; 40-character `git rev-parse HEAD` verified)
**Input**: fresh read-only input directory; Main 20/20 + SI 12/12 PDF SHA256 re-verified against the B11/B18 `EVIDENCE_SHA256.txt`
**Run parameters**: `--layout-backend yolo --layout-dpi 200 --semantic-provider none`, deterministic mode, 1 worker, no VLM / `opencode` CLI

Redaction: anonymous IDs, figure/Panel IDs, rule names, counts and timings only (single strings <= 120).
No paper text, caption, title, screenshot, local path or credential is reproduced.

---

## Stage 1 - 5-paper gate (completed, gate FAILED)

Sample: `B1-P07`, `B1-P12`, `B1-P14`, `B1-P20` + the confirmed true negative `B1-P04`.
Independent output directory; 371.7 s; peak RSS 502.1 MiB.

| Paper | `RASTER_AXIS_TITLE_MATCH` figures | READY Panels | Panels exported |
|---|---:|---:|---:|
| B1-P07 | 0 | 0 | 0 |
| B1-P12 | 0 | 0 | 0 |
| B1-P14 | 0 | 0 | 0 |
| B1-P20 | 0 | 0 | 0 |
| B1-P04 | 0 | 0 | 0 |

| Gate | Requirement | Measured | Result |
|---|---|---|---|
| 1. True-negative red line | `B1-P04`: raster 0 and READY 0 | 0 / 0 | **PASS** |
| 2. New recall | >= 2 of P07/P12/P14/P20 with `RASTER_AXIS_TITLE_MATCH` | **0** | **FAIL** |
| 3. Run health | 0 failed / 0 retried / 0 `BrokenProcessPool` | 0 / 0 / 0 | **PASS** |

- No `axis_strip_ocr` record and no `RASTER_AXIS_TITLE_MATCH` string exists anywhere in the
  Stage 1 output for the five papers: `_match_raster_axis_strip_profile` never returned MATCHED, so
  there is nothing for the V6.6-T5 vertical-span and mid-horizontal changes to promote.
- The `B1-P04` true negative stays clean (0 raster match, 0 READY).

## Stage 2

**NOT STARTED.** The dispatch's hard stop rule ("any gate failure stops immediately, no Stage 2")
applies, so the 20-paper run was not launched and no funnel metrics are available for B19.

## Verdict

**NO-GO** - Stage 1 recall gate failed (0 of 4 target papers, 2 required); the true-negative and
run-health gates passed.

## Deliverables

- `B19_SUMMARY.json` - redacted structured evidence of the Stage 1 gate.
- `B19_READY_SAMPLE_REDACTED.json` - empty (no READY Panel in Stage 1).
- `EVIDENCE_SHA256.txt` - Main 20 + SI 12 PDF hashes and the report file hashes.

## Integrity

- Read-only on sources: no project source, test or configuration was modified.
- Main workspace: `991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`.
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files and run logs: 0 findings.
