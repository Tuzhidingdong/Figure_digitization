# Run B — NOT EXECUTED

**Status:** BLOCKED BEFORE CLI INVOCATION.

The same Python 3.14 / network blocker prevented installation. Two static CLI contract conflicts also require correction:

1. `-n/--series` and `-c/--colour` belong to one `argparse.mutually_exclusive_group()`; they cannot appear together in one command. The source-documented pattern is `-n 4` discovery followed by a separate explicit-selector invocation with `-c` and no `-n`.
2. `--mask` uses bottom-left-origin coordinates. For the 460×365 source, the target legend rectangle expressed as top-left image coordinates x=216..455, y=218..310 converts to CLI `--mask 216,55,455,147`. The specified `216,218,455,310` would instead mask top-left rows about 55..147, including the upper curve convergence region.

No colour values were sampled. No CSV, JSON, preview, classes image, or overlay was produced. stdout/stderr were not produced because no CLI process was started; exit code is N/A.
