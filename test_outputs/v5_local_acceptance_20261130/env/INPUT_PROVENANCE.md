# F04-P01 input provenance (Section E)

Historical report located **locally** in the PR #25 publication worktree:
`E:\Zinc_batters_datas\_worktrees\Figure_digitization_publish_v5_test\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\trajectory_reconstruction_v5_test_report\LOCAL_TEST_REPORT.md`
(10,965 B, commit `7382d66c6c52ca2d58afc7ba0426e2f48618abde`). It was **not** present in the
original checkout's `test_outputs`, but is available locally via that worktree.

Historical `logs/repro_failure.txt` and `logs/trace_run_meta.json` were also found there.
The historical runner script `repro_failure.py` was still available at
`C:\Users\Administrator\AppData\Local\Temp\opencode\pr26_test_logs\repro_failure.py`, so the
historical fixture was reproduced unchanged (see `baseline_reproduction/c2_historical_fixture.log`).

## Selected original image

- Absolute path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- This is the exact path recorded in the historical `trace_run_meta.json`.
- Size: **55,016 bytes**; dimensions **460 × 365** (matches historical report).
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`
- The `01_original.png` copied into the old V5 output directory has the **same SHA256**,
  confirming byte identity with the historical run's source copy.
- The historical report did **not** record an input SHA256, so a direct hash-to-hash comparison
  against the historical record is **not possible**; identity rests on the exact path, the
  recorded dimensions, and the byte-identical historical output copy.

## Defaults used for all real runs

`--plot-box 85 51 457 327`, no parameter overrides, in particular default
`max_gap_columns=12`. The image is the original panel image, not an overlay, screenshot,
recompressed copy, or another paper's figure.

## Verdict

PASS — unique, verifiable original input recovered; no `BLOCKED_NO_VERIFIABLE_F04_P01_SOURCE`.
