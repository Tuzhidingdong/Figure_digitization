# THU Digitizer Skill — Issue #40 tool bake-off evidence

**Role of this subagent:** TESTER. This file and its siblings are the only outputs
permitted. No Figure_digitization source, tests, Skill, config, workflow, or PRs
were modified. The upstream Skill was cloned into an isolated temp directory and
was NOT installed into any production Skill directory. No image was uploaded to
any external service. No extraction was executed.

## Source identity (exact)

| Item | Value |
|---|---|
| Remote | `https://github.com/Rimagination/thu-digitizer` (origin fetch/push) |
| Default branch | `main` |
| Commit SHA (exact, HEAD) | `0700dfbd12b13aae681643786b383328833b0e1a` |
| Commit author | Bai Chuan <57791834+Rimagination@users.noreply.github.com> |
| Commit date | 2026-07-28 02:32:01 +0800 |
| Commit subject | `Add contour and paper gallery cases (#13)` |
| `git ls-remote HEAD` at fetch time | `0700dfbd12b13aae681643786b383328833b0e1a` (matches clone) |
| Clone path (isolated) | `C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\thu_digitizer\thu-digitizer` |
| Worktree status at capture | clean (no local changes), no submodules |
| Tracked files | 568 |

## License

- Repository code/doc license: **MIT License**, "Copyright (c) 2026 Rimagination"
  (`LICENSE`, lines 1-21). Permissive: use/copy/modify/distribute/sublicense/sell
  allowed **provided the copyright and permission notice are retained** in all
  copies or substantial portions (lines 5-13). Software provided "AS IS", no
  warranty (lines 15-21). README.md line 126 and badge line 8 confirm MIT.
- Gallery image/data licenses are **separate and mixed** — see
  `gallery/ATTRIBUTION.md`: most Nature paper images are **CC BY 4.0** (line 3),
  Oatman et al. (2026) is **CC BY-NC-ND 4.0** with modified images restricted to
  local evidence (line 5, line 47), and at least one image has no clearly marked
  license (line 51). Do not copy or republish gallery assets into our repo.
- External tools acknowledged (README line 124): WebPlotDigitizer (comparison
  baseline), PyMuPDF, NumPy, Pillow, Matplotlib, SciPy, OpenCV. These are
  dependencies/credits, not licenses of this repo.

## File inventory (by top-level area)

| Area | Tracked files | Notes |
|---|---|---|
| `SKILL.md` | 1 | 34,145 bytes, 343 lines — the workflow document |
| `README.md` | 1 | 6,646 bytes, 126 lines |
| `LICENSE` | 1 | MIT, 1,090 bytes |
| `agents/openai.yaml` | 1 | interface metadata + default prompt |
| `references/` | 17 | routing, evidence, benchmark, candidate-route docs |
| `scripts/` | 85 | extractors, candidates, benchmarks, tests |
| `gallery/` | 458 | case assets, atlases, site, data; **not for reuse** |
| `assets/` | 1 | hero PNG |
| `.github/` | 1 | pages workflow |
| root config | 3 | `.gitattributes`, `.gitignore` (+ counted above) |

Full exact file list: `git ls-files` output is preserved in `fetch_log.md`.

## What this Skill is (documented, not verified here)

A locally-run, evidence-oriented chart-digitization agent workflow. It routes a
raster/PDF to a registered extractor only after a "preflight" confirms chart type,
panel, plot bounds, axis transform and anchors; it keeps original-pixel
coordinates, a CSV, a JSON report, an overlay/recreation, and explicit
`low_confidence` / `not_extracted` refusals. It distinguishes "stable" from
"candidate"/"benchmark" routes and forbids claiming a supported capability from a
workflow document alone (see `SKILL_EXCERPTS.md`).

## Adoption verdict (for F04-P01 and Figure_digitization)

**COMBINATION + NEEDS FURTHER VALIDATION — do NOT adopt directly, do NOT treat as a
validated extractor.** Details, reusable ideas, gaps and checks are in
`evaluation.json`. In short:

- Reusable: the *workflow discipline* (hash/dimension-locked source identity,
  two-anchor calibration, evidence bundle, coverage ledger + standard reason
  codes, residual audit, non-invention/refusal, legend exclusion regions,
  separate source-data validation, candidate-vs-stable maturity labelling).
- Missing / blocking for F04-P01: no first-class **solid-vs-dashed series
  distinction** — colour is the series key (`--series name=#RRGGBB`) and a
  documented quality gate requires series colours to be distinct, while
  F04-P01 has two red series (solid/dashed) and two grey series (solid/dashed).
  The dash-related logic that exists treats dashes as *noise/reference lines to
  penalise*, not as a series encoding to decode. The multi-line/curve route is
  `candidate_or_not_implemented_by_variant` with `implementation = None`.
- Licensing: MIT code is reusable with notice retention; gallery assets are not.
- Proof: **NOT_RUN** — no extraction of F04-P01 was performed, so extraction
  accuracy is unmeasured. Nothing here validates any numeric output on our image.

## Extraction status

`extraction_accuracy.status = NOT_RUN`. No script from this repo was executed on
F04-P01; no CSV/report/overlay was produced for our image. The fixed F04-P01
context (SHA256 `11a5632...bd73`, 460x365, plot box `(85,51,457,327)`, four
colour+dash legend series) was used only as an evaluation lens.

## Evidence files in this directory

- `README.md` — this file.
- `SKILL_EXCERPTS.md` — quoted passages with exact file paths + line numbers.
- `fetch_log.md` — exact commands and results for fetch/clone/inventory.
- `evaluation.json` — machine-readable verdict, ideas, gaps, license, NOT_RUN.
- `references_copied/` — small verbatim copies of key reference docs for review.
