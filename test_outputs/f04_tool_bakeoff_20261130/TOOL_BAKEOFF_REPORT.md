# F04-P01 tool bake-off — local tester report (Issue #40)

Tester-only task. No Figure_digitization source, test, config, workflow, Skill, Task Plan,
STATUS, BAT, or existing PR was modified. No algorithm was written or tuned. External tools were
cloned/run only in isolated temp directories; no image was uploaded to an unapproved third-party
service; no admin/PATH/registry/system-default changes were made.

## 0. Bottom line

**No evaluated existing tool can, as-is, reliably deliver the four identities (red solid,
red dashed, grey solid, grey dashed), exclude legend text/swatches, and output traceable raw
source pixels on F04-P01.** Do not replace the current dataset with any of these outputs.

| Tool | AUTO | GUIDED | Four identities correct? | Verdict |
|---|---|---|---|---|
| PlotTracer 2.7.0 | NOT_RUN / BLOCKED | NOT_RUN / BLOCKED | Not evaluated (no export) | **Do not adopt; needs further validation** |
| SciDigitizer | FAIL (partial) | PARTIAL | No — red solid only confident | **Do not adopt; limited combination only** |
| digitize (Paik) | NOT_RUN / PARTIAL_BLOCKED | PARTIAL | No — grey pair not separable | **Do not adopt; component reuse only** |
| THU Digitizer Skill | NOT_RUN (workflow doc) | NOT_RUN | Not evaluated | **Do not directly adopt; borrow workflow patterns** |

Best defensible combination: Paik's box/axis detection + calibration, SciDigitizer's guided red
solid (and red dashed only with explicit review), THU's evidence-bundle workflow discipline, and
an external mandatory source-pixel provenance filter. Still missing: same-hue solid/dashed
separation for the grey pair, legend-safe automatic discovery, and reliable traceability of
every emitted point.

## 1. Fixed input and protocol

- Image: preferred local path, SHA256 `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`,
  55,016 B, 460×365 RGB. Verified before every tool run; see `SOURCE_PROVENANCE.json`.
- Plot box `(85, 51, 457, 327)`, half-open `[x0,y0,x1,y1]`, top-left origin.
- Legend names/colours/styles were used only as human identification labels, never as extractor
  priors. No V5 TR01–TR12 IDs, candidate mask, overlay, 996-point CSV/JSON, expected coordinates,
  ROI or RGB thresholds were supplied to any tool.
- Every tool was attempted in AUTO first and GUIDED second; manual actions are recorded
  separately. Failure to install/launch/export is recorded, not skipped.

## 2. A — PlotTracer 2.7.0

Identity: v2.7.0, upstream commit `70e67d41909…`, published 2026-11-09, **AGPL-3.0**, official
Windows x64 NSIS installer. Installer asset downloaded into isolated temp: **236,681,169 B**,
SHA256 `71a54b9ea18ad33b64530e7f1a8b95eb29b7ef2beb54df2d9121f7d8a0bbce7e`, exact match to
GitHub API metadata. `Get-AuthenticodeSignature`: **NotSigned**; PE version 2.7.0; embedded
NSIS 3.04 manifest with `asInvoker`. A partial first download and a resumed download are both
logged with exact errors.

Blockers (precise):
- `INSTALL_REQUIRES_ADMIN_OR_PERSISTENT_SYSTEM_CHANGE` — the only artifact is an NSIS installer
  creating an install directory, Start Menu entry and HKCU uninstall key. Not the token level
  (`asInvoker`); the persistent system/registry change is forbidden by the protocol. Installer
  was **not** executed.
- `NO_GUI_AUTOMATION` — the released app is GUI-only Electron; no CLI/headless digitisation path
  exists in `electron-main.cjs`. The workflow (open → capture → calibrate → mark legend →
  extract → correct → export) needs interactive clicks/drags and a tester GUI driver we do not
  have. An upstream Playwright harness is dev-only, not shipped, and would require new
  automation code.
- Unsigned binary adds a SmartScreen step (secondary).

AUTO = **NOT_RUN/BLOCKED**; GUIDED = **NOT_RUN/BLOCKED**; zero exported points, no series
results, no digitisation overlay (`desktop_probe.png` is environment-only). `PIXEL_PROVENANCE_AUDIT.csv`
contains two NO_EXPORT rows. Accuracy on F04-P01 is entirely unvalidated. AGPL-3.0 also makes
copying its code into this repo inappropriate. Revisit only in an approved isolated VM with a
recorded human operator, a vendor headless hook, or an explicitly labelled upstream-harness run.

## 3. B — SciDigitizer

Identity: clone `https://github.com/quchongbing/SciDigitizer.git`, HEAD
`5985c3dd85135e9e92ad508a3c7bc7c2a4e03f77`, tag `v0.20.0-preview.3.24`, MIT. Run mode: local
headless Node ESM via `runComputeOperation` in `src/compute-engine.js` — the same deterministic
engine as the browser/desktop app — Node v26.13.0. No runtime Python deps, no dev npm install,
no image uploaded.

**AUTO — FAIL (partial), zero manual actions.** `discover-colors` found only **one** red candidate
(seed `(274,93)`) and traced **313** raw points, including a **12-point fabricated vertical tail**
from `(434,105)` to `(445,255)` ending on red legend text. The red dashed series was not
separate; both grey curves were invisible to chromatic-only discovery. Legend boxes were
auto-detected (4) but not applied in AUTO.

**GUIDED — PARTIAL**, all actions recorded (1 legend mask, 4 seed+guide sets, 3 Pen corridors):
- Modified Cu (red solid): clean, **301/301 direct** — high confidence.
- Modified Cu with Zn (red dashed): followed upper branch but **227/265 gap-inferred** — moderate,
  density unreliable.
- Normal Cu (grey solid): unguided run contaminated by top frame (250/369 points); Pen corridors
  removed frame contamination but left the track truncated at x≤283 (0.573 direct) — moderate,
  incomplete.
- Normal Cu with Zn (grey dashed): unguided locked onto wrong branch (reversed/vertical); Pen run
  truncated at x≤262 (0.484 direct) with a bottom-frame tail — low, incomplete.

Direct-source ratios (raw): AUTO 0.965 (302/313); GUIDED red solid 1.000, red dashed 0.845,
grey dashed 0.764, grey solid 0.894; Pen grey dashed 0.484, Pen grey solid 0.573. All points were
classified into `DIRECT_SOURCE_PIXEL`, `NEAREST_SOURCE_PIXEL_MATCH`, `INTERPOLATED`, `PREDICTED`,
`RESAMPLED`, `MANUAL`; overlays distinguish direct from non-direct; uncertain intervals are in
`SUMMARY.json` and were not interpolated into four curves. `PIXEL_PROVENANCE_AUDIT.csv`: 2,813 rows.

Verdict: **do not adopt for direct reuse**. Only the red solid branch (and red dashed with review)
is defensibly reusable as a component.

## 4. C — digitize (Paik)

Identity: `paiksca/digitize`, commit `88be219f008c4be201c2340084b3013626e3c0de` (verified equal
to live `main` at start), MIT, v0.1.0. `cv2` missing in base env → `opencv-python-headless`
4.14.0.94 installed into isolated temp `--target`; no repo or global change. The five dense
functions are library-only (no CLI subcommand); `extract` always requires a manual seed.

**AUTO — NOT_RUN / PARTIAL_BLOCKED.** `auto --single` found the box `[85,51,372,276]` (not the
frozen box), over-detected ticks (10 x / 7 y vs 5 / 4 real), `palette` found only red shades
(no greys), auto legend box missed swatch lines, `calibrate --auto` exited 2 (`need >=2 refs per
axis`), `values` exited 2 (`no calibration`). Auto-palette-seeded extraction produced one merged,
jumping red trace (313 points), not four series.

**GUIDED — PARTIAL / NOT READY.** Manual calibration RMS 0.63 px, 0 dropped. CLI emitted four
series (300 / 198 / 136 / 180 points) with `verify.flags=[]`, but the red pair is a near-duplicate
merged curve and the grey pair is contaminated. Dense `trace_lines` separated red solid/dashed
(duty 0.967 vs 0.650), but both grey tracks read dashed-like (0.433 / 0.450) and collapse onto
one curve.

Direct-source ratios: CLI Modified_Cu 0.180 (54/300), Modified Cu+Zn 0.581 (115/198), Normal Cu
0.243 (33/136), Normal Cu+Zn 0.133 (24/180); dense auto red 0.000, grey 0.023 with **110
`fill_gaps` INTERPOLATED points**; dense guided red tracks 0.767 / 0.751, grey tracks 0.165 /
0.182 with 279 / 369 PREDICTED each. All interpolated/predicted points are tagged and excluded
from direct counts. `PIXEL_PROVENANCE_AUDIT.csv`: 2,891 rows; manual actions in `manual_actions.csv`;
66 command logs. No threshold tuned to force four curves.

Verdict: **do not adopt for direct reuse**. Box/axis detection, calibration and red style tracing
are reusable components; grey separation and provenance filtering are missing.

## 5. D — THU Digitizer Skill (workflow reference)

Identity: `Rimagination/thu-digitizer` commit `0700dfbd12b13aae681643786b383328833b0e1a` (main),
MIT; gallery assets separately licensed (mostly CC BY 4.0, one CC BY-NC-ND 4.0) — do not vendor.

Documented strengths worth borrowing: SHA/dimension-locked source identity; proposal-vs-verified
preflight; two-anchor calibration with `log10` vs `displayed_log10` distinction; evidence bundle
(CSV/JSON/overlay); coverage ledger with standard reason codes; residual audit that may block but
never add values; non-invention/`not_extracted` refusal; legend exclusion regions; separate
source-data validation; stable-vs-candidate claim discipline. Excerpts with file paths and line
numbers are in `SKILL_EXCERPTS.md`.

Blocking gaps: no first-class solid-vs-dashed encoding — series are keyed by colour
(`--series name=#RRGGBB`) with a distinct-colour quality gate, so F04's red-solid/red-dashed and
grey-solid/grey-dashed pairs cannot be separated; the complex multi-line route
(`extractor_registry.py:102-118`) is `candidate_or_not_implemented_by_variant` with
`implementation = None`. No F04-P01 validation; OpenAI-style Skill format and model profiles need
mapping to OpenCode; legend transcription is manual; remote OCR/vision is gated on approval
(nothing uploaded here).

Extraction accuracy = **NOT_RUN** (no extraction executed). Verdict: **do not directly adopt**;
borrow workflow discipline as documented patterns only, then independently validate same-colour
dash separation, four-series handling, calibration and the refusal path.

## 6. Cross-cutting findings

- Legend contamination is real and tool-specific: SciDigitizer AUTO invented a legend-connected
  tail; digitize's auto legend box missed swatch lines; THU documents exclusion regions but does not
  solve same-colour styles.
- Same hue + different line style is the common failure mode (both tools merge or mislabel pairs).
- Grey curves are systematically harder: chromatic discovery sees none; dense grey tracks collide.
- Interpolation/prediction is substantial and must be externally filtered; only SciDigitizer and
  Paik-dense outputs carried machine-readable tags, which we preserved in the consolidated audit.
- GUI-only tooling (PlotTracer) cannot be validated without an approved operator/sandbox.
- Licences: SciDigitizer/Paik/THU MIT; PlotTracer AGPL-3.0 — do not copy AGPL code into this repo.

## 7. Consolidated pixel provenance

`PIXEL_PROVENANCE_AUDIT.csv` at the evidence root unifies 5,706 rows from SciDigitizer (2,813)
and Paik (2,891), plus two explicit PlotTracer NO_EXPORT rows:

| Category | Rows |
|---|---:|
| DIRECT_SOURCE_PIXEL | 2,611 |
| PREDICTED | 1,350 |
| RESAMPLED | 800 |
| NEAREST_SOURCE_PIXEL_MATCH | 624 |
| INTERPOLATED | 313 |
| MANUAL | 6 |
| NO_EXPORT | 2 |

Non-direct categories are excluded from any "direct source pixel" claim. All per-tool original
exports and overlays remain in their subdirectories.

## 8. Scope statement

This is a tool-capability comparison, not scientific acceptance. No tool output is declared a
validated measurement. No algorithm was changed and no PR/Issue was merged, closed or retargeted.
