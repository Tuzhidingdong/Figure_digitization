# B5b - V6.0-M3-RC SI X-axis and SI entry merge forensics

**Source**: `feat/v6.0-m3-rc-wire-layout-and-semantic-20261214` @ `eca82f2ed5588aa3ebbc9fcd06b26279f8bbcf9c`
(detached worktree, 40-character `git rev-parse HEAD` verified).
**Scope**: read-only diagnosis of the B5 output. The 20-paper pipeline was not re-run; only the
persisted crops of the affected SI panels were re-OCRed locally.
**Redaction**: anonymous IDs, figure/panel IDs, axis numbers, counts and repo-relative code lines only
(JSON strings <= 120). No paper text, title or local path is included.

Structured data: `B5B_FORENSICS_SUMMARY.json`.

---

## Target 1 - why are 13 SI series Y-calibrated but only 1 X-calibrated?

### 1.1 The X tick row exists inside the saved figure crop

For every SI figure whose panels entered extraction, the figure bbox (`source_media_asset_metadata.bbox`,
PDF points) was re-opened on the original SI PDF page. The bottom X tick row is OCR-detected **inside**
the figure bbox in all four figures:

| Figure | X tick row (PDF pt) | Figure bbox bottom (pt) | Inside? | Numeric tokens +15 pt below | +25 pt below |
|---|---:|---:|---|---:|---:|
| B1-P08 / SI_FIG_P20_19 | ~207.7 | 229.9 | yes | 0 | 0 |
| B1-P09 / SI_FIG_P12_14 | ~611.2 | 624.9 | yes | 0 | 0 |
| B1-P09 / SI_FIG_P13_15 | ~199.0 | 221.0 | yes | 0 | 0 |
| B1-P18 / SI_FIG_P50_43 | ~183.9 | 201.0 | yes | 0 | 0 |

Extending the YOLO bbox bottom by +15 pt / +25 pt only exposes caption text - **no numeric tick
tokens appear**. Therefore **class A is ruled out**: the layout crop is not too tight; the X tick digits
are already inside the saved crop. The 8 SI panels without a saved crop have a different cause
(see Target 2).

### 1.2 Per-panel X-band evidence (class B)

For each SI panel with a saved crop: the panel image `(W, H)`, the plot box in panel pixels, the bottom
X-tick search band `[y1 - max(8, 0.22*h), y1 + max(8, 0.22*h)]`, the X failure code, and where the X tick
row of the figure actually falls.

| Paper | Figure / Panel | Crop (WxH) | plot_box | X band | X status | Y status | Tick row y (fig -> panel px) | In panel bbox | In band |
|---|---|---|---:|---|---|---|---:|---|---|
| B1-P08 | SI_FIG_P20_19 / auto-frame-01 | 204x224 | [95, 8, 178, 188] | [148.4, 227.6] | none | 1 series | 374 -> 374 | no | no |
| B1-P08 | SI_FIG_P20_19 / auto-frame-03 | 357x85 | [61, 18, 105, 67] | [56.2, 77.8] | none | none | 374 -> 191 | no | no |
| B1-P08 | SI_FIG_P20_19 / auto-frame-04 | 278x146 | [176, 21, 261, 125] | [102.1, 147.9] | none | none | 374 -> 149 | no | no |
| B1-P09 | SI_FIG_P12_14 / auto-frame-02 | 183x239 | [18, 28, 110, 204] | [165.3, 242.7] | none | none | 366 -> 366 | no | no |
| B1-P09 | SI_FIG_P12_14 / auto-frame-04 | 247x246 | [73, 30, 216, 210] | [170.4, 249.6] | none | none | 366 -> 366 | no | no |
| B1-P09 | SI_FIG_P12_14 / auto-frame-07 | 481x229 | [73, 33, 463, 196] | [160.1, 231.9] | **4 anchors** | none | 366 -> 217 | **yes** | **yes** |
| B1-P09 | SI_FIG_P13_15 / auto-frame-01 | 987x336 | [116, 14, 932, 336] | [265.2, 406.8] | none | 5 series | 366 -> 366 | no | **yes** |
| B1-P18 | SI_FIG_P50_43 / auto-frame-01 | 505x223 | [87, 12, 284, 188] | [149.3, 226.7] | none | 7 series | 324 -> 324 | no | no |

X failure code on every non-calibrated panel: `NO_ROBUST_LINEAR_CONSENSUS` (selected count 0). The
in-band numeric tokens are almost always a single stray value (e.g. `96` at (69, 186)); there is no tick
row to fit. The only panel where the tick row is both inside the panel bbox and inside the band
(`auto-frame-07`) is exactly the only SI panel with X calibrated - an internal control that isolates the
mechanism.

### 1.3 Precise mechanism and code lines

1. `src/scientific_figure_data/panel_segmentation.py:1674` - the auto-frame panel bbox is the plot
   frame box; the X tick row lies below the frame.
2. `panel_segmentation.py:1710-1712` - the OCR-row inclusion margin is only
   `max(8, 20% of frame height)` around the frame.
3. `panel_segmentation.py:1759-1762` - OCR rows outside `fy0 - margin <= cy <= fy1 + margin` are ignored.
4. `panel_segmentation.py:1805-1811` - the crop is expanded only left/right; the **bottom edge never
   grows**, so the X tick row can never be included even when it is within the margin.
5. `src/scientific_figure_data/pipeline.py:5226` - full-figure OCR rows are localized with
   `y0 <= center_y < y1`, so every tick row below the panel bbox is discarded before the band test.
6. `src/scientific_figure_data/axis_text.py:1067` and `:1086` - the X band is
   `max(8, 0.22 * plot_height)` around the plot-box bottom, i.e. derived from the frame, not from the
   crop bottom.
7. `axis_text.py:1212-1223` - the T65 fallback widens only upward (`y1 - 0.40*h` to `y1 + margin`), never
   downward.

The Y axis is unaffected because Y tick columns sit in the left gutter, which the panel bbox keeps.

### 1.4 Fix recommendation (target 1)

- Extend the panel bbox bottom to the lowest OCR row of the same horizontal band (or at least
  `+25%` of the frame height) while keeping the sibling-frame midpoint boundary.
- Anchor the X band to the panel bottom, not only to the plot-box bottom, for the lowest frame of a
  figure.
- Feed numeric rows between the panel bbox bottom and the figure bottom into the band test instead of
  dropping them at `pipeline.py:5226`.

---

## Target 2 - why B1-P11's six upstream SI entries were not backfilled

### 2.1 Data comparison (B1-P11)

| Field | Upstream SI entry (e.g. SI_FIG_P13_12) | Layout-yolo entry (e.g. SI_01_FIG_P0013_001) |
|---|---|---|
| figure_id | `SI_FIG_P13_12` | `SI_01_FIG_P0013_001` |
| page | 13 (int) | 13 (int) |
| figure number | `S12` (from caption) | none (empty caption) |
| caption | present | **empty** |
| bbox | upstream strip `[70.82, 355.72, 527.48, 445.7]` | media bbox `[169.5, 73.9, 425.5, 364.0]` |

### 2.2 Merge outcome

- 27 upstream SI entries, 27 layout entries.
- **5 merged** (`SI_FIG_P2_01`, `P3_02`, `P4_03`, `P5_04`, `P22_21`) - matched **only by caption
  equality**, with IoU 0.0.
- **22 not merged** - same page passes, but IoU is `0.0024..0.0355` (all below the `0.10` threshold) and
  the layout caption is empty, so the caption-equality branch cannot fire.
- The six target entries (`SI_FIG_P13_12`, `P16_15`, `P18_17`, `P19_18`, `P21_20`, `P28_27`) are among
  the 22 unmerged.

### 2.3 Code lines

- `src/scientific_figure_data/pipeline.py:4238-4284` - `_merge_layout_si_figures`.
- `pipeline.py:4257` - page equality gate (passes for all 27).
- `pipeline.py:4259-4262` - IoU between upstream bbox and layout media bbox.
- `pipeline.py:4266` - acceptance rule `overlap >= 0.10 or caption equality`.
- `pipeline.py:4283` - unmatched layout figures are appended as new IDs, leaving the upstream entry
  image-less (`NO_SAVED_PANEL_IMAGE`).

### 2.4 Most robust generic matching key

`page_number` + figure number `S\d+` parsed from both captions (`Figure S12` / `Fig. S12`); when the
layout caption is empty, pair same-page upstream and layout entries 1:1 by bbox top-y order. In B1-P11
each page has exactly one SI entry, so this key would merge 27/27.

---

## Target 3 - doclayout_yolo 0.0.4 official weight loading

### 3.1 Exact error (unpatched `from_pretrained`)

```
No config.json in the weights-only HF repo, so YOLOv10() uses model='yolov10n.pt'.
doclayout_yolo/nn/tasks.py torch_safe_load -> torch.load('yolov10n.pt')
FileNotFoundError: [Errno 2] No such file or directory: 'yolov10n.pt'
```

### 3.2 Verified standard fix (isolated venv)

| Item | Value |
|---|---|
| repo_id | `juliozhao/DocLayout-YOLO-DocStructBench` |
| filename | `doclayout_yolo_docstructbench_imgsz1024.pt` |
| call | `YOLOv10(hf_hub_download(repo_id, filename))` |
| required dependency | `huggingface-hub` (imported by `doclayout_yolo/models/yolov10/model.py:7`, not declared upstream) |

Add `huggingface-hub` to the `layout-yolo` extra in `pyproject.toml`; optionally make the backend accept
a local `model_path` so an offline deployment can skip the Hub call.

---

## Verdict

| Target | Verdict |
|---|---|
| 1 | All 8 panels with crops are **class B**: the X tick row is inside the saved crop but excluded by the panel bbox, the plot-box band and the OCR localization. Class A ruled out (0 numeric tokens below the bbox at +15/+25 pt). |
| 2 | The merge is caption-only in practice: 5/27 by caption equality, 22/27 with empty layout captions and IoU < 0.10. Page + S-number (or same-page order) is the robust key. |
| 3 | Weights-only HF repo needs `hf_hub_download` + `YOLOv10(path)`; `huggingface-hub` must be an explicit dependency. |

## Integrity

- Read-only: no project source, test or configuration was modified; the original workspace and
  `stash@{0}` were untouched; the 20-paper pipeline was not re-run.
- Only persisted B5 crops were re-OCRed; all scratch files live in the C: temp area.
- `EVIDENCE_SHA256.txt` locks the four anonymous papers' Main/SI PDF hashes and every delivered file.
