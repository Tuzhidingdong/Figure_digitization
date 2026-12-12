# B1b - Blind-pilot gap forensics (20 new AZIB CE papers)

**Source**: `main` @ `f96517114e1f549314058b4e29c0ec7a11130573`, read-only analysis of the B1 20-paper blind run
and the staged preprocessing packages. No source, test or configuration was modified. No PDF, full text or
screenshot is included; quoted phrases are truncated to <= 120 characters.

Structured data: `B1B_FORENSICS_SUMMARY.json`.

---

## Target 1 - the 16 `NO_CE_CANDIDATE_FIGURE` papers

### Four-class split

| Class | Definition | Papers | Share |
|---|---|---:|---:|
| **A** | truly no CE figure in the captions (CE only mentioned in text) | **10** | 62.5% |
| **B** | caption points at a CE figure but the Profile rules missed it | **6** | 37.5% |
| **C** | upstream caption missing / empty / garbled | **0** | 0% |
| **D** | other | **0** | 0% |

Per paper (figure count in parentheses):
- A: `B1-P02`(30), `B1-P03`(0), `B1-P05`(33), `B1-P06`(19), `B1-P07`(10), `B1-P10`(8), `B1-P12`(7), `B1-P13`(8),
  `B1-P14`(4), `B1-P20`(4).
- B: `B1-P04`(6), `B1-P09`(29), `B1-P15`(26), `B1-P16`(19), `B1-P17`(6), `B1-P19`(6).
- No paper has empty captions (0 empty across all 16), so no C case.

### Class B evidence (redacted)

| Paper | Figure | CE-ish hints | Profile reason | Profile matched text |
|---|---|---|---|---|
| `B1-P04` | `MAIN_FIG_P15_04` | `asymmetric` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | - |
| `B1-P09` | `SI_FIG_P12_14` | `CE`, `asymmetric` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | - |
| `B1-P09` | `SI_FIG_P13_15` | `CE`, `asymmetric` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | - |
| `B1-P15` | `MAIN_FIG_P4_03` | `CE`, `Zn//Cu` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | `SEM` |
| `B1-P15` | `SI_FIG_P12_15` | `CE` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | - |
| `B1-P16` | `MAIN_FIG_P2_02` | `asymmetric` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | `SEM` |
| `B1-P16` | `MAIN_FIG_P5_06` | `CE` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | - |
| `B1-P17` | `MAIN_FIG_P5_02` | `CE`, `Zn//Cu` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | `Rate capability`, `SEM` |
| `B1-P19` | `MAIN_FIG_P8_05` | `CE`, `Zn||Cu` | `CAPTION_INCLUDE_PATTERN_REQUIRED` | `Rate performance` |

### Exact rule / code path

- `configs/profiles/example_azib_ce.yaml:10-12`: `caption_include_patterns` only accept
  "coulombic efficiency" or an explicit `CE ... vs/versus cycles` phrasing.
- `configs/profiles/example_azib_ce.yaml:13-14`: `caption_exclude_patterns` include `SEM`, `TEM`, `XRD`, `rate capability`, ...
- `src/scientific_figure_data/profiles.py::match_target_figure`: after collecting evidence,
  `if require_caption_match and not has_caption_include_match: matched = False`, which yields
  `reason = CAPTION_INCLUDE_PATTERN_REQUIRED`.

The `CE`/`asymmetric` hints alone are ambiguous (CE can mean counter electrode), so the strictness is defensible.
But captions that combine `CE` with `Zn||Cu` / `Zn//Cu` are strong CE evidence and are still missed; several are
also dropped because an unrelated `SEM` or `rate capability` phrase is in the same caption, even though a CE
clause exists. Recommended: add a `Zn||Cu`/`Zn//Cu` + `CE` include pattern, and make include/exclude matching
clause-level (the caption segmenter already exists) so an exclude phrase in one clause does not veto a CE clause
in another.

---

## Target 2 - 3 papers with a CE figure but 0 physical curves

### `B1-P01` - 2 panels, 9 series, 553 raw points, 0 physical

| Observable | Value |
|---|---|
| Series with points | 7 / 9 (553 points) |
| `y_calibration` | `CALIBRATED_NUMERIC` on 7 series (LEFT) |
| `x_calibration` | **`null` on all 9 series** |
| Numeric (x, y) pairs | 0 |
| READY panels | 0 |

The Y axis calibrates but the X axis never does, so no point has both coordinates. No `axis_text_evidence`
was persisted for these series, so the exact X failure code (no tick row / column alignment / consensus) is
not recoverable from the bundle; the observable state is `x_calibration = null` on every series.

### `B1-P08` - 1 panel, 1 series, 0 points

The only panel is the whole-figure SI panel `SI_FIG_P20_19/1`: 1 series, **0 points**, no X or Y calibration.
The failure is before axis calibration - no trace points were extracted at all.

### `B1-P11` - 6 panels, 6 series, 0 points

All 6 panels are whole-figure SI panels (`SI_FIG_P13_12`, `P16_15`, `P18_17`, `P19_18`, `P21_20`, `P28_27`),
1 series each, **0 points**, no X or Y calibration. Same pre-axis failure as `B1-P08`.

### `B1-P18` - the 2 `NO_REPORTED_CONDITIONS` panels

| Panel | Series | Points | X calibrated | Y calibrated | Notes |
|---|---:|---:|---:|---:|---|
| `SI_FIG_P50_43/1` | 1 | 0 | 0 | 0 | whole-figure SI panel, nothing extracted |
| `MAIN_FIG_P66_48/auto-frame-01` | 8 | 178 | 0 | 7 | Y-only (X missing), no conditions bound |

These are the generic slot gap (no condition could be attributed to the panel), not a new bug. In the same
paper, `MAIN_FIG_P10_04/auto-frame-01` (10 series, 1,280 points) calibrates X on 8 series but Y on 0, and
`auto-frame-02` (9 series, 371 points) calibrates neither - the single-axis / no-axis problem again.

---

## Priority ranking for V5.4

1. **CE caption recall** (6/16 missed) - affects the most papers; clause-level include/exclude plus `Zn||Cu+CE`.
2. **X-axis calibration when Y succeeds** (`B1-P01` 7 Y-only series; `B1-P18` main frame X-only).
3. **Whole-figure SI panels that yield 0 points** (`B1-P08`, `B1-P11`, `B1-P18` SI) - check plot-box/curve extraction.
4. **Condition slot gaps** on otherwise calibrated panels (`B1-P18`).

## Integrity

- Read-only: no project source, test or configuration was modified; this branch only adds
  `test_outputs/b1b_blind_pilot_gap_forensics_20261212/`.
- `B1B_FORENSICS_SUMMARY.json` contains only anonymous paper IDs, rule names, redacted short phrases and
  diagnostics (max string 120). No paper text and no absolute local paths.
- No PDF, full text or screenshot is committed. The original workspace and `stash@{0}` were not touched.
