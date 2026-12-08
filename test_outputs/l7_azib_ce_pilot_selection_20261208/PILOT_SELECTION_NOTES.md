# AZIB CE pilot selection notes (L7)

**Task:** select 3–5 real AZIB papers containing a Coulombic-efficiency vs. cycle figure as the first V5.3 end-to-end pilot set.
**Corpus:** Owner local AZIB PDF library (`papers_pdf`, 3,305 PDFs) read-only. No PDF, full text or screenshot is committed.
**Evidence branch:** `report/l7-azib-ce-pilot-selection-20261208` (base `699b8aa`). **Date:** 2026-12-08.

## 1. How the corpus was narrowed

1. Text of every page (first 60 pages) was extracted headlessly from all 3,305 PDFs with pypdfium2 and searched for Coulombic-efficiency mentions. **2,587 papers** contain at least one CE mention.
2. Snippets containing a figure token plus "Coulombic efficiency" plus cycling language were ranked. **1,043 papers** have caption-like CE-vs-cycle evidence.
3. Candidates were filtered for publisher diversity and for captions that explicitly state (a) a CE comparison between cells/electrolytes or a control vs. modified pair, and (b) current density and areal capacity. The 5 selected papers were then re-opened individually to confirm the target figure number, caption, page and conditions.

## 2. Selected set (5 papers, 4 publishers)

| Pilot ID | PDF | Publisher | Target | Curves | Why it is in the pilot |
|---|---|---|---|---:|---|
| AZIB-CE-01 | 10_1002_aenm_202303971.pdf | Wiley | Figure 4a, p.7 | 2 | Same-panel CE comparison of two half cells (Zn-P‖Cu vs Sn-AA@Zn‖Cu) at 5 mA cm⁻² / 1 mAh cm⁻² in 2 m ZnSO₄ |
| AZIB-CE-02 | 10_1016_j_cej_2024_154795.pdf | Elsevier | Fig. 1a, p.5 | 2 | CE of Zn‖Cu in 1 M ZnSO₄ with/without 2 mM BBI additive, 2 mA cm⁻² / 1 mAh cm⁻², cut-off 0.5 V |
| AZIB-CE-03 | 10_1039_d3cc03147k.pdf | RSC | Fig. 3, p.3 | 4 | Two CE panels, each baseline vs. additive (12.5 mM ZnF₂ / 12.5 mM (NH₄)₂SO₄), 1 mA cm⁻² |
| AZIB-CE-04 | 10_1021_acsami_4c15737.pdf | ACS | Figure 5a, p.6 | 2 | CE of NDs-GF vs GF separators in Zn‖Cu cells, 2 mA cm⁻² / 1 mAh cm⁻², 2 M ZnSO₄ |
| AZIB-CE-05 | 10_1021_acs_nanolett_2c02514.pdf | ACS | Figure 5a, p.20 | 1 | Single CE trace in a ZnSO₄·7H₂O–3DMF hybrid electrolyte at −10 °C, 1 mA cm⁻² / 1 mAh cm⁻² |

Coverage: Wiley, Elsevier, RSC and ACS (4 publishers); three papers provide same-panel multi-curve comparisons (01, 02, 04) and one provides two comparison panels (03); all five state current density, areal capacity and the electrolyte system; four papers use mA cm⁻² / mAh cm⁻², one (05) additionally exercises a low-temperature hybrid electrolyte.

## 3. Vector / raster check of the target pages

Every target page is **MIXED** at page level (vector paths and embedded images coexist), and on every page the CE artwork is a **raster IMAGE** (largest image covers 12–38% of the page area; the vector `PATH` objects are page furniture, rules or small strokes):

| Pilot | Page | PATH (segments / stroked) | IMAGE (largest page-area share) |
|---|---|---:|---:|
| AZIB-CE-01 | 7 | 24 / 426 / 1 | 2 (38.1%, 1973×1562 px) |
| AZIB-CE-02 | 5 | 3 / 15 / 0 | 1 (36.4%, 625×502 px) |
| AZIB-CE-03 | 3 | 2 / 10 / 2 | 3 (12.1% max) |
| AZIB-CE-04 | 6 | 4 / 16 / 0 | 1 (22.2%, 1833×1021 px) |
| AZIB-CE-05 | 20 | 12 / 60 / 0 | 2 (21.8%, 1952×942 px) |

No target page is pure-vector, so this first pilot set exercises the raster CE path; a vector CE figure would need a separate search.

## 4. Curve-count verification and limits

Curve counts were verified from the figure captions and the surrounding body text (the caption lists the compared cells/electrolytes; the body text names the additive concentration). The selection was done strictly headless and the CE artwork is raster, so **marker/scatter style was not visually confirmed**; counts refer to distinct CE traces described in the caption, not to pixel-level curve fitting. The PDF SHA256 values in the manifest identify the exact files used.

## 5. Integrity

- Corpus opened read-only; no project source, test or config file was modified; no PDF, full paper text or screenshot is committed (only the sanitized manifest fields above).
- Original workspace remains `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51`; `stash@{0}` unchanged.
