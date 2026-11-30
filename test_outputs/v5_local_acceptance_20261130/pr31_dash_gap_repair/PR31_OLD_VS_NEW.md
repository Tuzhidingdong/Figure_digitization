# PR31 old vs new — F04-P01 trace-image (default parameters)

Generated: 2026-11-30T08:51:37.728384+00:00

- Old (baseline V5): `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\baseline_reproduction\f04_run`
- New (PR31 c20dbf37): `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr31_dash_gap_repair\f04_run`
- Image: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png` (SHA256 `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`)
- Plot box: (85, 51, 457, 327); no parameter overrides on either run.

## 1. Review candidates

| run | candidates | IDs | solid | dashed | eligible flag |
|---|---|---|---|---|---|
| old | 2 | TR01, TR10 | 1 | 1 | 2 |
| new | 2 | TR01, TR10 | 1 | 1 | 2 |

## 2. Per-candidate detail (old then new)

### TR01 [old]

- status=CANDIDATE_REVIEW; eligible=True; review_reason=COHERENT_SOLID_PATH
- style=SOLID_WITH_OCCLUSION_CANDIDATE; points=297; segments=3
- x_range=[134, 433]; y_range=[91, 142]; x_coverage=0.8065
- dash_periodicity=0.0721; confidence=0.97; path_objective=528.424642
- gaps=[1, 2]; segments_len=[66, 9, 222]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR01 [new]

- status=CANDIDATE_REVIEW; eligible=True; review_reason=COHERENT_SOLID_PATH
- style=SOLID_WITH_OCCLUSION_CANDIDATE; points=297; segments=3
- x_range=[134, 433]; y_range=[91, 142]; x_coverage=0.8065
- dash_periodicity=0.0721; confidence=0.97; path_objective=528.424642
- gaps=[1, 2]; segments_len=[66, 9, 222]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR02 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=141; segments=26
- x_range=[217, 431]; y_range=[253, 308]; x_coverage=0.578
- dash_periodicity=0.0298; confidence=0.1991; path_objective=146.04075
- gaps=[9, 6, 1, 3, 1, 1, 1, 1, 3, 4, 5, 1, 4, 3, 3, 1, 1, 6, 1, 1, 4, 4, 1, 7, 2]; segments_len=[37, 4, 7, 2, 6, 5, 1, 5, 1, 5, 1, 1, 1, 1, 8, 1, 6, 1, 18, 1, 1, 2, 5, 1, 11, 9]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR02 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=141; segments=26
- x_range=[217, 431]; y_range=[253, 308]; x_coverage=0.578
- dash_periodicity=0.0298; confidence=0.1991; path_objective=146.04075
- gaps=[9, 6, 1, 3, 1, 1, 1, 1, 3, 4, 5, 1, 4, 3, 3, 1, 1, 6, 1, 1, 4, 4, 1, 7, 2]; segments_len=[37, 4, 7, 2, 6, 5, 1, 5, 1, 5, 1, 1, 1, 1, 8, 1, 6, 1, 18, 1, 1, 2, 5, 1, 11, 9]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR03 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=140; segments=24
- x_range=[217, 443]; y_range=[220, 258]; x_coverage=0.6102
- dash_periodicity=0.0493; confidence=0.173; path_objective=93.740968
- gaps=[8, 8, 3, 1, 5, 1, 1, 7, 7, 2, 1, 2, 12, 2, 1, 7, 1, 1, 2, 3, 5, 6, 1]; segments_len=[12, 13, 1, 2, 5, 11, 3, 3, 1, 4, 1, 12, 4, 1, 9, 11, 15, 1, 1, 1, 2, 7, 12, 8]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR03 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=140; segments=24
- x_range=[217, 443]; y_range=[220, 258]; x_coverage=0.6102
- dash_periodicity=0.0493; confidence=0.173; path_objective=93.740968
- gaps=[8, 8, 3, 1, 5, 1, 1, 7, 7, 2, 1, 2, 12, 2, 1, 7, 1, 1, 2, 3, 5, 6, 1]; segments_len=[12, 13, 1, 2, 5, 11, 3, 3, 1, 4, 1, 12, 4, 1, 9, 11, 15, 1, 1, 1, 2, 7, 12, 8]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR04 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=83; segments=17
- x_range=[217, 357]; y_range=[221, 283]; x_coverage=0.379
- dash_periodicity=0.0211; confidence=0.1648; path_objective=84.193591
- gaps=[3, 4, 1, 2, 6, 5, 6, 1, 1, 4, 2, 5, 3, 1, 11, 3]; segments_len=[38, 1, 1, 2, 1, 9, 4, 1, 2, 1, 2, 6, 1, 2, 3, 1, 8]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR04 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=83; segments=17
- x_range=[217, 357]; y_range=[221, 283]; x_coverage=0.379
- dash_periodicity=0.0211; confidence=0.1648; path_objective=84.193591
- gaps=[3, 4, 1, 2, 6, 5, 6, 1, 1, 4, 2, 5, 3, 1, 11, 3]; segments_len=[38, 1, 1, 2, 1, 9, 4, 1, 2, 1, 2, 6, 1, 2, 3, 1, 8]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR05 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=76; segments=17
- x_range=[217, 356]; y_range=[254, 308]; x_coverage=0.3763
- dash_periodicity=0.054; confidence=0.1425; path_objective=50.736867
- gaps=[9, 4, 8, 6, 1, 4, 1, 4, 1, 5, 4, 1, 5, 8, 2, 1]; segments_len=[12, 12, 1, 4, 2, 8, 2, 3, 1, 1, 1, 2, 2, 4, 2, 9, 10]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR05 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=76; segments=17
- x_range=[217, 356]; y_range=[254, 308]; x_coverage=0.3763
- dash_periodicity=0.054; confidence=0.1425; path_objective=50.736867
- gaps=[9, 4, 8, 6, 1, 4, 1, 4, 1, 5, 4, 1, 5, 8, 2, 1]; segments_len=[12, 12, 1, 4, 2, 8, 2, 3, 1, 1, 1, 2, 2, 4, 2, 9, 10]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR06 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=57; segments=14
- x_range=[279, 369]; y_range=[228, 283]; x_coverage=0.2446
- dash_periodicity=0.0695; confidence=0.1371; path_objective=37.689498
- gaps=[2, 1, 2, 6, 3, 2, 1, 3, 5, 3, 1, 2, 3]; segments_len=[4, 1, 1, 4, 6, 4, 1, 6, 1, 2, 9, 1, 8, 9]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR06 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=57; segments=14
- x_range=[279, 369]; y_range=[228, 283]; x_coverage=0.2446
- dash_periodicity=0.0695; confidence=0.1371; path_objective=37.689498
- gaps=[2, 1, 2, 6, 3, 2, 1, 3, 5, 3, 1, 2, 3]; segments_len=[4, 1, 1, 4, 6, 4, 1, 6, 1, 2, 9, 1, 8, 9]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR07 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=56; segments=10
- x_range=[277, 357]; y_range=[246, 308]; x_coverage=0.2177
- dash_periodicity=0.0492; confidence=0.1331; path_objective=44.614685
- gaps=[2, 2, 1, 1, 1, 1, 9, 3, 5]; segments_len=[4, 1, 1, 5, 15, 2, 7, 5, 8, 8]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR07 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=56; segments=10
- x_range=[277, 357]; y_range=[246, 308]; x_coverage=0.2177
- dash_periodicity=0.0492; confidence=0.1331; path_objective=44.614685
- gaps=[2, 2, 1, 1, 1, 1, 9, 3, 5]; segments_len=[4, 1, 1, 5, 15, 2, 7, 5, 8, 8]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR08 [old]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_WITH_OCCLUSION_CANDIDATE; points=52; segments=3
- x_range=[158, 211]; y_range=[99, 182]; x_coverage=0.1452
- dash_periodicity=0.1054; confidence=0.6189; path_objective=73.284757
- gaps=[1, 1]; segments_len=[3, 38, 11]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR08 [new]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_WITH_OCCLUSION_CANDIDATE; points=52; segments=3
- x_range=[158, 211]; y_range=[99, 182]; x_coverage=0.1452
- dash_periodicity=0.1054; confidence=0.6189; path_objective=73.284757
- gaps=[1, 1]; segments_len=[3, 38, 11]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR09 [old]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=38; segments=8
- x_range=[134, 198]; y_range=[94, 177]; x_coverage=0.1747
- dash_periodicity=0.101; confidence=0.1398; path_objective=22.902221
- gaps=[3, 4, 5, 7, 1, 6, 1]; segments_len=[3, 5, 6, 8, 5, 3, 5, 3]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR09 [new]

- status=UNRESOLVED_FRAGMENT_PATH; eligible=False; review_reason=GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR
- style=DISCONTINUOUS_UNRESOLVED; points=38; segments=8
- x_range=[134, 198]; y_range=[94, 177]; x_coverage=0.1747
- dash_periodicity=0.101; confidence=0.1398; path_objective=22.902221
- gaps=[3, 4, 5, 7, 1, 6, 1]; segments_len=[3, 5, 6, 8, 5, 3, 5, 3]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR10 [old]

- status=CANDIDATE_REVIEW; eligible=True; review_reason=PERIODIC_DASH_PATTERN
- style=DASHED_CANDIDATE; points=31; segments=3
- x_range=[134, 181]; y_range=[95, 99]; x_coverage=0.129
- dash_periodicity=0.7506; confidence=0.5631; path_objective=23.527489
- gaps=[8, 9]; segments_len=[7, 12, 12]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR10 [new]

- status=CANDIDATE_REVIEW; eligible=True; review_reason=PERIODIC_DASH_PATTERN
- style=DASHED_CANDIDATE; points=31; segments=3
- x_range=[134, 181]; y_range=[95, 99]; x_coverage=0.129
- dash_periodicity=0.7506; confidence=0.5631; path_objective=23.527489
- gaps=[8, 9]; segments_len=[7, 12, 12]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR11 [old]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_CANDIDATE; points=13; segments=1
- x_range=[409, 421]; y_range=[304, 308]; x_coverage=0.0349
- dash_periodicity=0.0; confidence=0.6943; path_objective=11.31306
- gaps=[]; segments_len=[13]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR11 [new]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_CANDIDATE; points=13; segments=1
- x_range=[409, 421]; y_range=[304, 308]; x_coverage=0.0349
- dash_periodicity=0.0; confidence=0.6943; path_objective=11.31306
- gaps=[]; segments_len=[13]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

### TR12 [old]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_CANDIDATE; points=12; segments=1
- x_range=[423, 434]; y_range=[253, 258]; x_coverage=0.0323
- dash_periodicity=0.0; confidence=0.6011; path_objective=9.456132
- gaps=[]; segments_len=[12]
- continuation_gaps_columns=None; continuation_breaks=None
- association={"status": "MISSING", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": null, "continuation_breaks": null}

### TR12 [new]

- status=REJECTED_WEAK_PATH; eligible=False; review_reason=INSUFFICIENT_COVERAGE_OR_SUPPORT
- style=SOLID_CANDIDATE; points=12; segments=1
- x_range=[423, 434]; y_range=[253, 258]; x_coverage=0.0323
- dash_periodicity=0.0; confidence=0.6011; path_objective=9.456132
- gaps=[]; segments_len=[12]
- continuation_gaps_columns=[]; continuation_breaks=None
- association={"status": "NOT_ASSOCIATED", "source_fragment_indices": null, "candidate_fragment_indices": null, "join_gaps_columns": null, "join_geometry_error_px": null, "join_slope_delta": null, "continuation_gaps_columns": [], "continuation_breaks": null}

## 3. Unresolved / rejected paths

### old

| track | status | reason | style | points | association |
|---|---|---|---|---|---|
| TR02 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 141 | MISSING |
| TR03 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 140 | MISSING |
| TR04 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 83 | MISSING |
| TR05 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 76 | MISSING |
| TR06 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 57 | MISSING |
| TR07 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 56 | MISSING |
| TR08 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_WITH_OCCLUSION_CANDIDATE | 52 | MISSING |
| TR09 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 38 | MISSING |
| TR11 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_CANDIDATE | 13 | MISSING |
| TR12 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_CANDIDATE | 12 | MISSING |

### new

| track | status | reason | style | points | association |
|---|---|---|---|---|---|
| TR02 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 141 | NOT_ASSOCIATED |
| TR03 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 140 | NOT_ASSOCIATED |
| TR04 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 83 | NOT_ASSOCIATED |
| TR05 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 76 | NOT_ASSOCIATED |
| TR06 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 57 | NOT_ASSOCIATED |
| TR07 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 56 | NOT_ASSOCIATED |
| TR08 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_WITH_OCCLUSION_CANDIDATE | 52 | NOT_ASSOCIATED |
| TR09 | UNRESOLVED_FRAGMENT_PATH | GAP_PATTERN_NOT_SUFFICIENTLY_REGULAR | DISCONTINUOUS_UNRESOLVED | 38 | NOT_ASSOCIATED |
| TR11 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_CANDIDATE | 13 | NOT_ASSOCIATED |
| TR12 | REJECTED_WEAK_PATH | INSUFFICIENT_COVERAGE_OR_SUPPORT | SOLID_CANDIDATE | 12 | NOT_ASSOCIATED |

## 4. Selected source nodes / coordinates

- `all_series_digitized.csv` byte-identical: True (996 rows each)
- `01_original.png`, `02_candidate_mask.png`, `03_reconstructed_trajectories.png`, `04_all_series_overlay.png`, `index.html`, all 12 `track_TR*_overlay.png`: identical SHA256
- Changed artifacts: `trajectory_diagnostics.json`, `trajectory_inventory.csv` (added `fragment_association`, `continuation_gaps_columns`, `fragment_association_diagnostics`).

## 5. Artifact SHA256 comparison

| artifact | identical | old (first 16) | new (first 16) |
|---|---|---|---|
| 01_original.png | True | 11a5632ba0e113c4 | 11a5632ba0e113c4 |
| 02_candidate_mask.png | True | cb3187f8cfd2e252 | cb3187f8cfd2e252 |
| 03_reconstructed_trajectories.png | True | 259ce44593448988 | 259ce44593448988 |
| 04_all_series_overlay.png | True | 259ce44593448988 | 259ce44593448988 |
| all_series_digitized.csv | True | 1f4fc63e5e61dc3c | 1f4fc63e5e61dc3c |
| index.html | True | 419149559756e0e4 | 419149559756e0e4 |
| trajectory_diagnostics.json | False | e3cc36a7198aaaf0 | 2c0348d6e9407bb9 |
| trajectory_inventory.csv | False | dd5edfdfb04c7640 | 0c5e8ac76ca66481 |
| track_TR01_overlay.png | True | ad33f0a62ee5c92d | ad33f0a62ee5c92d |
| track_TR02_overlay.png | True | 86199307bb8cdd6c | 86199307bb8cdd6c |
| track_TR03_overlay.png | True | 01422cd775169e06 | 01422cd775169e06 |
| track_TR04_overlay.png | True | 05b6dae66e9b3a7a | 05b6dae66e9b3a7a |
| track_TR05_overlay.png | True | 78d9c9c6f738ebea | 78d9c9c6f738ebea |
| track_TR06_overlay.png | True | c4779b5ed087d141 | c4779b5ed087d141 |
| track_TR07_overlay.png | True | 2aff8510494253ba | 2aff8510494253ba |
| track_TR08_overlay.png | True | 682a8a9a5a65fb96 | 682a8a9a5a65fb96 |
| track_TR09_overlay.png | True | 892e89497e1faf34 | 892e89497e1faf34 |
| track_TR10_overlay.png | True | 77e8e881403d16b6 | 77e8e881403d16b6 |
| track_TR11_overlay.png | True | 50d62d76600c14e0 | 50d62d76600c14e0 |
| track_TR12_overlay.png | True | c36824c536203903 | c36824c536203903 |

