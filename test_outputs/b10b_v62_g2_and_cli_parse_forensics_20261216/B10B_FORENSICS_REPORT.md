# B10b - `OCR_BELOW_PANEL_FALLBACK` zero-trigger and `opencode-cli` parse forensics

**Repository**: `Tuzhidingdong/Figure_digitization`
**Baseline**: `main` @ `f954ee692c93d0fd9a6c6dc77f56a3e1ea465763` (detached worktree, 40-character SHA verified)
**Data**: the persisted B10 Part A and Part B outputs (read-only). The 20-paper pipeline was **not** re-run.
Local deterministic OCR replay was used for target 1; target 2 performed exactly one local
`opencode` subprocess call as dispatched.

Redaction: anonymous IDs, figure/panel IDs, rule names, axis numbers and counts only (<= 120).
No paper text, caption, title, local path or credential is included.

---

## Target 1 - why `OCR_BELOW_PANEL_FALLBACK` fired 0 times

Four G2 Panels were replayed on their persisted figure crops. For all four,
`ocr_status.source = FULL_FIGURE_OCR`, so `figure_layout_ocr_evidence` and `auto_panel_bbox` were
non-empty and `_collect_below_panel_axis_ocr_rows(...)` was really called at `pipeline.py:6056`.

| Paper / Panel | Panel bottom (px) | Height | Lower sibling tops | `downward_cap` | Rows above Panel | Rows beyond cap | Rows collected | `downward_band_fallback` |
|---|---:|---:|---|---:|---:|---:|---:|---|
| B1-P08 / auto-frame-04 | 401.0 | 176.0 | none | 497.8 | 17 | 0 | 1 (`Cycle number`, non-numeric) | applied, not accepted, candidates 0, rows 0, `NO_NUMERIC_CANDIDATES` |
| B1-P09 / auto-frame-01 | 336.0 | 336.0 | 336, 336, 336 | **336.0** | 10 | 7 | 0 | applied, not accepted, candidates 0, rows 0, `NO_NUMERIC_CANDIDATES` |
| B1-P11 / auto-frame-03 | 424.0 | 372.0 | 424 | **424.0** | 8 | 14 | 0 | applied, not accepted, candidates 0, rows 0, `NO_NUMERIC_CANDIDATES` |
| B1-P18 / auto-frame-01 | 229.0 | 229.0 | 243, 311 | 236.0 | 22 | 11 | 1 (`Nano Energy 2024`, non-numeric) | applied, not accepted, candidates 0, rows 0, `NO_NUMERIC_CANDIDATES` |

### Root cause

`_collect_below_panel_axis_ocr_rows` keeps rows with `y1 <= center_y <= downward_cap`
(`pipeline.py:2437-2442, 2463-2467`), where:

- with a lower sibling frame, `downward_cap` is the **midpoint between the Panel bottom and the sibling
  top**. For vertically stacked subplots the sibling frame starts exactly at the Panel bottom, so the cap
  equals the Panel bottom and no row can ever be collected (2 of 4 Panels, cap = 336.0 and 424.0);
- without a sibling, `downward_cap = panel_bottom + max(48, 0.55 * height)`. The X tick rows still lie
  beyond it (`B1-P18`: X row ~330 vs cap 236).

In the fourth Panel (`B1-P08/auto-frame-04`) the X tick row is actually **inside** the Panel
(y ~374 < 401); it misses the X search band by **1.1 px** (`axis_text.py:1067, 1086`), so the below-panel
path cannot help there - the band itself is too short.

Every collected below-panel row was non-numeric, so the V6.1-T3 downward band (`axis_text.py:1539-1554`)
saw `candidate_count = 0` and reported `NO_NUMERIC_CANDIDATES`.

### Fix location

- `pipeline.py:2404-2473` - use the figure bottom (or the Panel bottom + a fixed large margin) as the
  downward cap instead of the next sibling top, and do not require `figure_layout_ocr_evidence` to be
  non-empty (the Panel-crop OCR rows could be used the same way).
- `axis_text.py:1067/1086` - for the lowest frame, let the band reach the crop bottom (the B1-P08 case
  misses by 1.1 px).

---

## Target 2 - why 738 output tokens still became `OPENCODE_CLI_FAILURE`

One local call with the same `subset_profile` (8 pending slots) and the same context blocks as the
B10 Part B `B1-P19/auto-frame-02` series. The prompt was 14,271 characters; the PAPER window was
3,879 characters (within the 6,000 limit).

| Item | Value |
|---|---:|
| Configured timeout | 120 s |
| Observed wall time | **455.2 s** |
| `TimeoutExpired` raised | **yes** |
| `returncode` | None (killed) |
| stderr characters | 0 |
| Events captured | 3 (`step-start`, `text`, `step-finish`) |
| Assistant text | 1,967 characters |
| JSON fenced | no |
| Parsed top level | dict, keys `["attributions"]` |
| Provider parse of the captured stdout | **OK** |
| Failure code | **`TIMEOUT_EXPIRED`** |
| Failure line | `semantic_provider.py:1005` |

Redacted 80-character head skeleton of the assistant text:
`{\n  "AAAAAAAAAAAA": [\n    {\n      "AAAA_AAAA": "AAAAA_AAAAA",\n      "AAAAA": AAA`
(letters replaced by `A`, digits by `9`).

### Root cause

The model emitted a **complete, valid JSON answer** (`{"attributions": [...]}`) and the CLI wrote all
three NDJSON events, but the `opencode` process did not exit. `subprocess.run(..., timeout=...)`
(`semantic_provider.py:991-998`) raises `TimeoutExpired` at the timeout, kills the direct child, then
waits for the inherited pipes - the node grandchild keeps them open, so the call returns only after
455 s. The handler at `semantic_provider.py:999-1005` extracts only partial **usage** and discards the
complete partial answer, raising `TIMEOUT_EXPIRED`.

### Fix location

- `semantic_provider.py:999-1005` - on `TimeoutExpired`, first try `_parse_output_with_usage(partial_stdout)`;
  a complete valid payload should be accepted instead of discarded.
- `semantic_provider.py:991-998` - start the CLI in a new process group and kill the whole tree
  (`taskkill /T` on Windows or `CREATE_NEW_PROCESS_GROUP` + `killpg`) so the timeout is actually enforced.

---

## Deliverables

- `B10B_SUMMARY.json` - redacted structured evidence (max string 120).
- `EVIDENCE_LOCK` is recorded in `EVIDENCE_SHA256.txt` together with the report hash.

## Integrity

- Read-only: no project source, test or configuration was modified; the 20-paper pipeline was not
  re-run; exactly one local CLI call was made for target 2, writing no artifact.
- Main workspace untouched (`991601c` on `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208`).
- `stash@{0}` intact: `9b2bbb894c34c3727be98f39f91783b13b8959d0`.
- No credential or token is reproduced; key-leak regex scan on the delivered files: see receipt.
