# Issue 34 — integrated V5 repair validation

<badge>PASS · GitHub Actions Windows CI</badge>

## Tested implementation

- Repository: `Tuzhidingdong/Figure_digitization`
- Isolated branch: `fix/v5-dash-association-status-integration-20261130`
- Tested implementation head: `57d52903661244b0fb1716114fbc1441efea4bc3`
- Frozen base: `438cfefa94efdb5e0014b8ddbaf0489848b3d1e7`
- PR #30 source: `cb6dfcce8a578f134c576156fe5083890a220ec9`
- PR #31 source: `c20dbf37a4249067b3f2b3313546507494f1bcb7`
- PR #32 source: `e8f284a391f858119cc4914fc525bd0bf3fe5a21`

## Windows CI

Workflow run [#744](https://github.com/Tuzhidingdong/Figure_digitization/actions/runs/46393124478), run ID `46393124478`, completed with conclusion **success** on 2026-11-30.

| Job / runtime | Compile | Focused Ruff | Reconstruction tests | Helper tests | Full suite |
|---|---|---|---|---|---|
| Windows / Python 3.11 | PASS | PASS | PASS (14) | PASS (11) | PASS |
| Windows / Python 3.12 | PASS | PASS | PASS (14) | PASS (11) | PASS |
| Windows / Python 3.13 | PASS | PASS | PASS (14) | PASS (11) | PASS |
| RapidOCR 3.10 compatibility | — | — | — | — | PASS |

The focused Ruff commands both reported `All checks passed!` on all three Python matrix jobs. Compileall and the pre-existing undefined-name/import check also passed. The full pytest suite completed successfully on Python 3.11, 3.12, and 3.13.

## Exact F04-P01 original-image validation

The dedicated Windows real-image job reran the frozen original image, not a recompressed image or overlay.

- Source: `test_outputs/v5_local_acceptance_20261130/baseline_reproduction/f04_run/01_original.png`
- SHA256: `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`
- Dimensions: `460 × 365 px`
- Plot box: `(85, 51, 457, 327)`
- Parameters: detector defaults

| Baseline comparison | Result |
|---|---:|
| Track IDs | Identical: TR01–TR12 |
| Source point coordinates | Identical: 996 |
| Selected flow nodes | Identical: 996 |
| Transition edges | Identical: 25,804 |
| Flow objective | Identical: 1125.92466 |
| Status lists / counts / CSV | Reconciled |

Current F04 status distribution is **2 `CANDIDATE_REVIEW`, 7 `UNRESOLVED_FRAGMENT_PATH`, 3 `REJECTED_WEAK_PATH`**. The source-pixel integrity check is PASS, node disjointness is true, and generated/interpolated pixel counts are both zero. This is a baseline-preservation result, not a claim that the detector found all scientific curves. No four-curve result was forced.

The real-image artifact contains 25 files (original image, candidate mask, overlays, per-track overlays, point CSV, inventory CSV, diagnostics JSON, and HTML review). ZIP size is 1,004,987 bytes; ZIP SHA256 is `c663eec9e27de358fed66ebdeaccf56509dfe407a3e63affd07c77bcfcb99936`.

**[Download the F04-P01 Windows validation artifacts](https://github.com/Tuzhidingdong/Figure_digitization/actions/runs/46393124478/artifacts/15365377213)**

## Integrated repair decisions

1. Long-gap dashed continuation now requires terminal/initial boundary runs to be at least 0.65 of the respective fragment's median interior dash length. The fixture's false candidate is refused because the boundary run is 8 px against an 18 px interior median (ratio 0.444); the intended 23-column join remains subject to the same evidence gate. This is based on each fragment's own run-length evidence, not a gap-number or paper-specific rule.
2. Incomplete-boundary fragments stay separate and unresolved. Association ambiguity remains in `fragment_association.status`; the authoritative top-level contract has exactly three statuses.
3. Status ID lists and counts derive from `tracks[].status`. JSON, artifact summary, inventory CSV, and point CSV status values agree.
4. PR #32 remains a standalone helper, outside the live detector. A fragment with internal empty x columns is rejected; only observed contiguous source points count toward stroke length.

## Remaining independent acceptance

The online implementation and GitHub-hosted Windows acceptance are green. Independent Windows acceptance by the user's local tester remains pending. The local tester has been instructed to test only at the exact implementation head above, publish diagnostics on a separate evidence branch, and make no source or algorithm changes.

PR #35 remains **Draft and unmerged**. PR #26/#30/#31/#32, `main`, and the V5 base branch were not modified.
