# L13 - Final 5-paper AZIB CE acceptance on V5.3.4 (PR #66) vs L12

**Tested version:** PR #66 `fix/v5.3.4-causal-readiness-and-units-20261209` @ `97cbe9a4a09f0f21dfb3e2db6958a71db12825e4` (remote head verified).
**Profile:** `configs/profiles/example_azib_ce.yaml` of the tested version (fingerprint `746118d4…`).
**Input:** the same 5 L7 papers (`AZIB-CE-01`…`05`) and upstream packages as L9/L11/L12; all 5 PDF SHA256 re-verified against the L7 manifest (5/5).
**Run:** `run --input-root <staging_in> --output-root <standard_long_temp_out> --all --ocr --profile example_azib_ce.yaml`, OCR on, workers 1, render scale 1.5, standard deep temp output root (MAX_PATH class).
**Evidence branch:** `report/l13-azib-ce-v534-acceptance-20261209` (base `97cbe9a`). **Date:** 2026-12-09.

## 0. Gate verdict

**CONDITIONAL PASS - the four T24 claims are mixed: units and contrast activation are demonstrated, the `READY_FOR_CAUSAL_REVIEW` flag is technically on but substantively weak, and precision did not recover.**

| T24 acceptance claim | L12 | L13 | Result |
|---|---:|---:|---|
| `READY_FOR_CAUSAL_REVIEW` panels | 0 | **1 / 104** | technically on, weak (see §3) |
| Unit preservation on REPORTED conditions | 0 / 298 | **427 / 427 (100%)** | **PASS** |
| Precision recovery | 23 matched figures | **33 matched figures** | **NOT demonstrated** (5 CE targets / 33 = 15% vs 5/23 = 22%) |
| Contrast/control activation | 0 contrast variables | **21 contrast variables**, 95 shared controls | **PASS** (4/5 papers) |

No source, test or config was modified; this is a read-only acceptance run of the locked RC.

## 1. Run level

| Metric | L12 (V5.3.3 RC) | **L13 (V5.3.4)** |
|---|---:|---:|
| Papers processed / failed | 5 / 0 | **5 / 0** |
| Job states | 5 NEEDS_REVIEW | 5 NEEDS_REVIEW |
| Elapsed | 275.4 s | **359.6 s** |
| Peak parent+worker RSS | 581.8 MiB | **516.0 MiB** |
| Prefilter matched figures | 23 / 117 | **33 / 117** |
| Fully skipped papers | 0 | 0 |
| Digitization series / non-empty / points | 225 / 186 / 20,317 | **394 / 327 / 31,335** |
| X / Y calibrated series | 41 / 34 | **63 / 137** (114 numeric + 23 relative) |
| Causal bundle panels / series / points | 65 / 284 / 20,329 | **104 / 494 / 31,358** |
| Missing curves | 87 | **148** |

## 2. Per-paper acceptance detail

| Pilot | Paper | Matched figs | Series / points | Causal panels / series / points | Contrast vars | Units REPORTED / with unit |
|---|---|---:|---:|---:|---:|---:|
| AZIB-CE-01 | 10.1002_aenm.202303971 | 7 | 190 / 15,089 | 41 / 228 / 15,090 | 5 | 228 / 228 |
| AZIB-CE-02 | 10.1016_j.cej.2024.154795 | 4 | 58 / 6,344 | 17 / 84 / 6,356 | 8 | 84 / 84 |
| AZIB-CE-03 | 10.1039_d3cc03147k | 7 | 60 / 1,950 | 19 / 76 / 1,955 | 3 | 3 / 3 |
| AZIB-CE-04 | 10.1021_acsami.4c15737 | 5 | 75 / 7,952 | 16 / 95 / 7,957 | 5 | 95 / 95 |
| AZIB-CE-05 | 10.1021_acs.nanolett.2c02514 | 10 | 11 / 0 | 11 / 11 / 0 | 0 | 17 / 17 |

## 3. Detailed findings

### 3.1 `READY_FOR_CAUSAL_REVIEW` - 1/104, but the only ready panel is empty of conditions
The single ready panel is `MAIN_FIG_P2_02 / auto-frame-08` (RSC paper, not a CE target figure): 6 series with 203 curve points, **no shared controls, no contrast variables, and all 7 condition slots `NOT_REPORTED`**. The new readiness taxonomy also adds `NOT_READY_UNCALIBRATED_CURVES` (36 panels) next to `NOT_READY_UNRESOLVED_CONDITIONS` (67). The flag is therefore technically activated but does not demonstrate a causally usable CE panel.

### 3.2 Unit preservation - PASS
All **427** `REPORTED` condition bindings now carry a unit (L12: 0 of 298). Example: `current_density = 1`, `unit = "mA cm-2"`, `source_level = PAPER`. Unit presence is fixed; whether the value belongs to the CE measurement is a separate question (§3.5).

### 3.3 Precision - not recovered
Matched figures rose 23 → 33, and the extra matches are again non-CE figures (e.g. `aenm` `MAIN_FIG_P4_02`, `P8_05`; `cej` `P13_06`, `P8_02`; `acsami` `P7_06`; `d3cc` `MAIN_FIG_P2_02`). All 5 locked CE target figures are matched (recall 5/5), but the CE-target extractions themselves are **identical to L12**:

| Target CE figure | L12 | L13 |
|---|---|---|
| `aenm` `MAIN_FIG_P7_04` | 60 series / 6,694 pts / X10 Y11 | **identical** |
| `cej` `MAIN_FIG_P5_01` | 25 / 2,829 / X11 Y16 | **identical** |
| `acsami` `MAIN_FIG_P6_05` | 13 / 2,589 / X4 Y0 | **identical** |
| `nanolett` `MAIN_FIG_P20_05` | 2 / 0 | **identical** |
| `d3cc` `MAIN_FIG_P3_04+P3_05` | 3 / 0 | **identical** |

The volume increase comes from additional non-CE figures, not from better CE extraction.

### 3.4 Contrast activation - PASS (4/5 papers)
21 confirmed contrast variables (L12: 0) and 95 shared controls (L12: 68): `aenm` 5, `cej` 8, `acsami` 5, `d3cc` 3, `nanolett` 0.

### 3.5 Condition quality caveats
- `AZIB-CE-04` still binds `temperature = 65 °C` (`PAPER` level) to CE series - very likely a synthesis/drying temperature.
- `cycle_count` is now bound for `nanolett` (3) and `d3cc` (1), but remains absent for most series.
- The single CE-target figure with a numeric Y calibration set is still only `aenm`/`cej`; `AZIB-CE-04` remains Y 0/13 and `AZIB-CE-05`/`AZIB-CE-03` remain at 0 points.

## 4. Recommendation

Do not treat this as a fully green gate for `main` yet. The unit and contrast fixes are real, but the CE-target extraction did not improve, no substantive CE panel is causal-ready, and the Nano Letters / RSC CE figures still produce no points. Suggested conditions before merge: (a) make readiness require resolved conditions for CE panels, (b) restore target precision by ranking/capping matched figures, (c) Y calibration for the raster CE figure.

## 5. Method and limitations

- Detached worktree `_worktrees/pr66_azib_ce_final_20261209` @ `97cbe9a`; `PYTHONPATH=<worktree>/src;<external RapidOCR 3.10>`.
- One run; OCR on CPU, 1 worker. L12/L13 use different engine and profile versions (`e9a6f3eb` → `746118d4`), so deltas mix engine and profile changes.
- CE figures are raster artwork; curve identity was not visually verified. "With unit" counts the unit field, not value correctness.
- The original worktree has been externally moved since the earlier tasks (currently `feat/v5.3.3-wire-v5-multitrack-pipeline-20261208` @ `991601c`); this session did not touch it. `stash@{0}` is unchanged.
