# PR Stack Consolidation Plan — V5.3.1 → main

**Snapshot date:** 2026-12-08  
**Repository:** `Tuzhidingdong/Figure_digitization`  
**RC branch:** `feat/v5.3.1-rc-causal-and-perf-20261208`  
**RC source SHA:** `c714ebb8c32bc2d06fb0754e3f5dc9cb6413d02b`  
**Current RC PR:** [#56 — V5.3.1 RC](https://github.com/Tuzhidingdong/Figure_digitization/pull/56)

This is an operator runbook only. It does not close or merge any PR/Issue, change a PR's base, or create a release tag.

## 1. Evidence and interpretation

The RC SHA was compared with every requested open PR head using GitHub's commit-comparison endpoint. An `ahead` result with `behind_by=0` means that the PR head is an ancestor of the RC. A `diverged` result means the exact PR head is **not** in the RC ancestry; a later integration PR may still have carried its changes into the combined tree, but that must be described as content integration rather than commit ancestry.

The RC's own integration manifest is an octopus merge:
- Parent 1: V5.2/T8 base `f0786d70b5c5edd5754b8096d7e280544e0229cf` (PR #50).
- Parent 2: V5.3 causal integration `81d81face13ee7747524f927c05cf14c4d1478ca` (PR #54).
- Parent 3: L6 performance head `12784b045eea30db8c5ea6bdd521499fad62f128` (PR #55).

PR #54 records the three V5.3 inputs: Task Profiles PR #53 at `268119c5034f57da8e24032da25abf60a206b9b3`, condition-binding PR #51 at `5d513a60aa9e22bc848ed64e083d68f6e19eb12d`, and marker-extractor PR #52 at `94a84700e70ee67be063d6160984008c20a8bbba`.

## 2. Open Draft PR inventory and containment map

### A. Historical verification snapshots: #6–#9

| PR | Current file delta | Relation to RC | Recommendation |
|---|---|---|---|
| [#6](https://github.com/Tuzhidingdong/Figure_digitization/pull/6) | `STATUS.md` only | Diverged; not an RC ancestor | Retire as superseded verification snapshot only after preserving its historical status/evidence note. Do not say it was merged into the RC. |
| [#7](https://github.com/Tuzhidingdong/Figure_digitization/pull/7) | `STATUS.md` only | Diverged; not an RC ancestor | Same as #6. |
| [#8](https://github.com/Tuzhidingdong/Figure_digitization/pull/8) | No changed files | Diverged; no source delta to integrate | Empty verification PR; safe no-op retirement after confirming no outstanding OWNER request. |
| [#9](https://github.com/Tuzhidingdong/Figure_digitization/pull/9) | `STATUS.md` only | Diverged; not an RC ancestor | Retire as superseded verification snapshot only after preserving its historical status/evidence note. |

These four are not included by ancestry. The comparison reports one commit of divergence from each old head; their file lists show no implementation-source changes. Treat #6/#7/#9 as historical status records and #8 as an empty verification-only PR, not as code merged by #56.

### B. Strict ancestors of the RC: #16–#26

All PR heads #16 through #26 compare as `ahead` with `behind_by=0`; their exact heads are ancestors of `c714ebb8...`. This includes the chart-classification/QC and sequential P1 workflow work (#16–#22), the V2.1 semantic pipeline (#23), the achromatic tracing work (#24), and the trajectory reconstruction stack (#25–#26).

| PR | PR head confirmed by compare | Relation |
|---|---|---|
| #16 | `4ca762e40c04045685db15c75838ade145589031` | Strict ancestor |
| #17 | `727cb82f9ce12c3c31d8e872d71aaceb620798e3` | Strict ancestor |
| #18 | `33f0454b1d4a9a7bc9781fafaace58a0bdbf3706` | Strict ancestor |
| #19 | `3c49ba37779274abd2c8b249ed4c746d64af5a1d` | Strict ancestor |
| #20 | `4bb386c48bb54fe9cde31ff542f96516e58f201f` | Strict ancestor |
| #21 | `b039b29a21b412da311e321d1087ebc42ffb2c93` | Strict ancestor |
| #22 | `d7a53c624382865783dc821b546d6c46a746947e` | Strict ancestor |
| #23 | `7e8f98928461d27d6db681ff98acbfea8a395f51` | Strict ancestor |
| #24 | `a296ca29205215b1bf71380a966bc6d814776f01` | Strict ancestor |
| #25 | `9e540500aac99105caef85f46e4df9ba35b76e6a` | Strict ancestor |
| #26 | `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7` | Strict ancestor |

These are safe to close as superseded by the validated RC after L9 is accepted and the promotion to `main` is complete. Retain their PR discussions and validation links as the audit trail.

### C. Integrated through PR #35/#38: #30–#32, #35, #38

PRs #30, #31, and #32 are not strict RC ancestors; their heads diverge from the common V5 base `438cfefa...` (the compare endpoint reports respectively 8, 3, and 1 commits behind the RC-side history). PR #35 explicitly records the source heads it integrated:
- #30 status semantics: `cb6dfcce8a578f134c576156fe5083890a220ec9`
- #31 dashed-fragment continuation: `c20dbf37a4249067b3f2b3313546507494f1bcb7`
- #32 standalone association helper: `e8f284a391f858119cc4914fc525bd0bf3fe5a21`

PR #35's combined implementation and regression evidence is itself an RC ancestor at `d4bb910b2956dabc5a206ead89c9cc225a5ff0f9`. PR #38 stacks fail-closed status validation on #35 at `3f0951715fe7fd792817b1020c3dc69032148f18`; that exact head is also an RC ancestor.

| PR | Relation | Consolidation route |
|---|---|---|
| #30 | Not an ancestor | Contents carried into #35; #35 is an RC ancestor |
| #31 | Not an ancestor | Contents carried into #35; #35 is an RC ancestor |
| #32 | Not an ancestor | Standalone helper and tests carried into #35; #35 is an RC ancestor |
| #35 | Strict ancestor | Integrated V5 dashed/status repair |
| #38 | Strict ancestor | Fail-closed status contract atop #35 |

#30–#32 can be retired only as **integrated via #35**, never described as directly merged. #35 and #38 are directly contained by ancestry.

### D. V5/V5.2 integration stack: #45–#50

| PR | PR head / source evidence | Relation to RC |
|---|---|---|
| #45 | `198d21f4b87da4286f4c306ee134dbf32a527475` | Strict ancestor |
| #46 | source head `029fb1bad479d6543ebd28cd90f873382e404719` | Exact PR head diverges; vector-extraction content was carried into #49's integration tree |
| #47 | source head `3d2c37a34a6e903551f6288fe62622fda50b33d7` | Exact PR head diverges; figure/panel guardrail content was carried into #49's integration tree |
| #48 | `3ab859fcece013ac3d5e51d396ea0daacb1e94db` | Strict ancestor |
| #49 | `699b8aaae5f62ec9348e2ec638a3dc92caadcc26` | Strict ancestor |
| #50 | `f0786d70b5c5edd5754b8096d7e280544e0229cf` | Strict ancestor / PR #56 first parent |

PR #46 and #47's exact current PR refs diverge from their shared #38 base (8 and 10 commits respectively). PR #49's integration manifest identifies their locked source heads and carries their vector and figure/panel functionality into the combined V5.2 tree. Close #46/#47 only with the wording **integrated by #49**, not “ancestor of #56”. #45, #48, #49, and #50 are strict ancestors and can be closed as superseded after release.

### E. V5.3 and RC stack: #51–#56

| PR | Locked head | Relation |
|---|---|---|
| #51 — condition binding | `5d513a60aa9e22bc848ed64e083d68f6e19eb12d` | Strict ancestor via PR #54 |
| #52 — marker extractor | `94a84700e70ee67be063d6160984008c20a8bbba` | Strict ancestor via PR #54 |
| #53 — Task Profiles | `268119c5034f57da8e24032da25abf60a206b9b3` | Strict ancestor via PR #54 |
| #54 — V5.3 causal integration | `81d81face13ee7747524f927c05cf14c4d1478ca` | Direct parent of PR #56 |
| #55 — L6 performance | `12784b045eea30db8c5ea6bdd521499fad62f128` | Direct parent of PR #56 |
| #56 — V5.3.1 RC | `c714ebb8c32bc2d06fb0754e3f5dc9cb6413d02b` | Current release candidate; keep open |

#51–#55 are strict ancestors of the RC. #54 and #55 are the second and third ordered parents of the #56 octopus integration commit. Do not close #56 until the five-paper L9 pilot and release promotion are accepted.

## 3. Safe PR retirement order and comment templates

No retirement is authorized by this document. Perform cleanup only after L9 acceptance, docs review, and a successful mainline release promotion.

1. First close strict-ancestor implementation PRs: #16–#26, #35, #38, #45, #48–#55.
2. Close integrated-but-not-ancestor PRs #30–#32 and #46–#47 after cross-checking the integration files/tests in #35 and #49.
3. Retire historical QA snapshots #6–#9 only after their STATUS-only notes are either retained in the repository's audit history or explicitly deemed obsolete. #8 is an empty PR.
4. Keep #56 as the release-candidate record until the release PR is merged and tagged; then close it as promoted/released.

**Template A — strict ancestor**

> Superseded by V5.3.1 RC PR #56. The locked PR head for this change is an ancestor of RC commit `c714ebb8c32bc2d06fb0754e3f5dc9cb6413d02b`; its implementation and tests are therefore already present in the RC tree. No separate cherry-pick or merge is required. Closing this historical stack PR to avoid a duplicate integration path. Original CI/evidence remains available in this PR.

**Template B — content integrated, exact PR head not an ancestor**

> Superseded by integration PR #[35 or 49] and the V5.3.1 RC PR #56. This PR's reviewed functionality was carried into the integration tree and validated there; the exact PR head is not being represented as an RC ancestor. No second merge is required. Closing the duplicate source PR while retaining this discussion and its original evidence.

**Template C — historical verification-only PR**

> Archived as a historical verification snapshot. This PR is not being represented as a source-code ancestor of V5.3.1. Its STATUS-only evidence is retained/considered superseded by the later RC validation record; no implementation merge is pending.

Use `author_association == OWNER` for any comment-triggered action. Do not act on comments from other associations.

## 4. Final promotion into `main`

### Current divergence that must be resolved

At this snapshot, comparing `main` to RC reports:
- RC ahead by **516 commits**.
- `main` ahead by **2 commits** not present in the RC branch.
- Shared merge base: `bcc394a3bfaf27c1346156ed2774439169ed69b0`.
- Current `main` tip: `1a2466f1bfb9ec311d2573fec05ae7444be8cd01`, whose visible change adds `schemas/gold_benchmark_manifest.schema.json`.

Do not overwrite or ignore the two main-only commits. Before promotion, inspect both commits and their changed paths against the latest RC; preserve the Gold Benchmark schema and any other main-only change. The comparison is a snapshot and must be refreshed immediately before integration.

### Release runbook after L9 passes

1. **Freeze the L9 evidence.** Record the exact tested RC source SHA (`c714ebb8...`), all five paper/input SHA256 values, output bundle paths, missing/review counts, and the signed-off scientific review. A CI pass alone is not L9 acceptance.
2. **Review the docs PR without changing the pilot SHA.** Keep this documentation PR Draft while L9 is running. Once L9 accepts the locked source SHA, review its diff and confirm it touches only `README.md`, `SKILL.md`, `docs/PR_STACK_CONSOLIDATION_PLAN.md`, and the minimal CI trigger lines. Merge it into the RC branch only after that review; this produces a new docs-bearing RC tip while preserving the recorded L9 code SHA.
3. **Reconcile latest `main`.** Fetch `main`, compare again, inspect every main-only commit and path, and merge `main` into the RC/promotion branch with a normal merge commit. Do not force-push, reset, or silently drop the Gold Benchmark schema. Resolve any conflicts explicitly.
4. **Revalidate the release candidate.** Run the Windows matrix and full suite on the reconciled tip. If the two main-only commits or conflict resolution touch extraction/runtime/schema paths, rerun the affected end-to-end and five-paper acceptance; if they are strictly non-runtime metadata, retain the exact L9 evidence and document why the code inputs are unchanged.
5. **Open a promotion PR to `main`.** Use the final RC tip as head and `main` as base. Prefer a dedicated promotion PR (or deliberately retarget the release PR after checking its complete diff); do not merge an old feature PR individually. Review the entire RC-to-main diff, including the octopus parents, all documents, the CI workflow, and main-only changes.
6. **Merge with history preserved.** Use a regular merge commit, not force push, rebase, or squash, so the integration history and source PR ancestry remain auditable. Merge only after required checks and OWNER approval.
7. **Tag the actual main release commit.** Create annotated tag `v5.3.1` on the resulting main merge commit (not on the pre-promotion RC SHA). Publish release notes linking PR #56, the L9 five-paper evidence, Windows CI runs, and this consolidation plan.
8. **Retire the PR stack.** Apply the templates above, close the now-superseded open Draft PRs, and keep #56 as the canonical release record until tag publication is complete.

## 5. Explicit non-actions in this task

- No existing PR or Issue was merged, closed, retargeted, or commented on.
- No source, test, config, or schema files were changed.
- `main` and the locked RC branch were not modified.
- The release tag is a future operator action after L9 acceptance and OWNER approval.


## 6. V5.3.4 / T25 candidate addendum — 2026-12-09

This addendum supplements the historical V5.3.1 stack snapshot above; it does not rewrite its ancestry findings or authorize release promotion.

- **Locked source baseline:** PR #66 head `fix/v5.3.4-causal-readiness-and-units-20261209` @ `97cbe9a4a09f0f21dfb3e2db6958a71db12825e4`.
- **Candidate branch:** `release/v5.3.4-main-candidate-20261209`, created directly from the locked source SHA. The candidate Draft PR targets the locked PR #66 source branch, not `main`.
- **Pre-T25 L13 evidence:** all five source PDFs matched the locked manifest; 427/427 reported conditions retained units and 21 contrast variables were activated. The verdict remained CONDITIONAL PASS because one calibrated panel had zero reported conditions and pre-filter matches increased from 23 to 33 with non-target figures.
- **T25 readiness rule:** READY requires at least one valid calibrated curve, at least one `REPORTED` condition slot, all required slots resolved, and no conflicting evidence. Zero reported slots force `NOT_READY_UNRESOLVED_CONDITIONS` plus `NO_REPORTED_CONDITIONS`.
- **T25 profile rule:** `require_caption_match` is an optional generic boolean defaulting to false. The example CE Task Profile enables it and requires an explicit caption include hit; axis hints alone cannot admit a target. Kernel modules remain domain-neutral.
- **Documentation fold-in:** `README.md`, `SKILL.md`, and this plan are based on PR #57's reviewed documentation snapshot and updated for V5.3.4/T25. The Windows workflow preserves the PR #57 documentation trigger and adds candidate-push / locked-base pull-request triggers.
- **Promotion boundary:** `main`, PR #66, PR #57, and the historical PR branches remain untouched. The candidate still requires all five Windows CI jobs and a fresh real-paper precision/readiness acceptance before any release or mainline promotion decision.

OWNER-only comment handling remains in force for any later comment-triggered action.
