# P1b - architecture root-cause forensics (P1 200-paper production batch)

**Source**: `main` @ `4e015bdddccd183899c8c10bee4d479ca31357e5` (read-only)
**Reused data**: `E:\Zinc_batters_datas\outputs\p1_v541_azib_ce_200papers_20261213\` and the 200
preprocessed packages. No full rerun; no project source, test or configuration was modified.

Redaction: anonymous IDs, rule names, counts and short diagnostic phrases only (<= 120 characters).
No PDF, full text or screenshot is included. Structured data: `P1B_SUMMARY.json`.

---

## Goal 1 - the 96 `NO_CE_CANDIDATE_FIGURE` papers (first 20 sampled)

Method: for each of `P1-001/003/009/011/012/013/020/022/026/028/029/032/033/034/035/037/038/041/043/045`
every available figure / SI composite / page-render image was OCR'd (embedded SI images when a package has
no figure assets) and every caption was re-run through the AZIB profile.

| Primary class | Papers |
|---|---:|
| 1. CE axis visible in an image, no CE in any caption | **10** |
| 2. CE in SI but unmatched (image or caption) | **2** |
| 3. CE variant in caption missed / excluded by the profile | **6** |
| 4. No CE in image and no CE in caption | **2** |

Overlaps (a paper can satisfy several): image CE with caption missing 10 (MAIN 7, SI 4, both 1);
SI image CE 5; SI caption CE 2; CE-ish caption not matched 8; truly no CE 2.

- **Class 1 captions** describe symmetric-cell tests, not CE. Frequent phrases in those captions:
  `performance` 9, `voltage` 9, `symmetric` 8, `cycling` 7, `rate` 7, `galvanostatic` 6,
  `polarization` 2, `overpotential` 1, `stability` 1.
- **Class 3 profile reasons**: `CAPTION_INCLUDE_PATTERN_REQUIRED` 116 and
  `EXCLUDED_BY_PROFILE_PATTERN` 14 across the 8 affected papers.
- **Class 4**: `P1-012` (no figure assets with CE axis; 79 embedded SI images were not OCR'd as it has
  figure assets) and `P1-041` (only a source file, no images, no captions).
- Context for all 96: 18/96 have at least one CE-ish caption the profile did not match
  (27 captions: 23 `CAPTION_INCLUDE_PATTERN_REQUIRED`, 4 `EXCLUDED_BY_PROFILE_PATTERN`). The other 78
  need image-side CE detection or genuinely have no CE figure.

**Conclusion**: the dominant miss is not caption wording but **CE axis present in an image with a
non-CE caption** (symmetric-cell voltage/cycling figures), then caption-variant misses. Captions alone can
never recover class 1; image OCR of axis labels is required.

## Goal 2 - cell configuration of the 44 READY panels

### The 6 panels bound to Zn||Zn

Y-axis anchors were checked in `digitization.json` to separate CE from voltage:

| Paper / panel | Y anchors | Reading | Class |
|---|---|---|---|
| `P1-051` `auto-03-sub-01/02/03` | 0.4 / 0.2 / 0.0 / -0.2 | voltage (V) | not CE |
| `P1-145` `auto-frame-05` | 4 / 2 / 0 | voltage (V) | not CE |
| `P1-188` `auto-frame-02` | 0.8 / 0.6 / 0.4 / 0 | voltage (V) | not CE |
| `P1-121` `auto-02` | 100 / 80 / 60 / 40 | CE (%) | CE on symmetric cell |

**5/6 are misrecalled symmetric-cell voltage panels (not CE figures); 1/6 (`P1-121`) is a genuine
CE-like plot of a Zn/Zn symmetric cell. 0/6 are CE figures polluted by a sibling subplot's Zn||Zn.**

### 10 sampled `CONFLICTING_EVIDENCE` READY panels (15 exist)

Manual reading of captions + Y anchors:

| Class | Panels | Detail |
|---|---:|---|
| True CE figure, caption names several cells | 3 | `P1-008`, `P1-058`, `P1-077` (CE axes; e.g. bare vs modified Zn||Cu) |
| CE-like panel but no panel clause mapped | 2 | `P1-056 auto-frame-07`, `P1-075 auto-frame-06` (CE axes 80..20 / 100..20) |
| CE-like symmetric-cell figure | 1 | `P1-036` (120/80/40/20 axis) |
| Non-CE panel misrecalled | 4 | `P1-056 auto-frame-06` (V), `P1-071` (1200..0), `P1-075 auto-frame-01` (V), `P1-090` (V) |

**Conclusion**: only 2/10 fit the "`auto-frame-XX` not mapped to (a)/(b), whole caption mixes Zn||Cu and
Zn||Zn" hypothesis. The larger problem is that **voltage panels are admitted as CE panels** (4/10 here,
5/6 in the Zn||Zn set): the CE profile's Y-range gate [0, 110] also accepts voltage/overpotential axes.
A CE-specific axis-label or unit gate would remove most cell-configuration noise.

## Goal 3 - why `additive_concentration` is ~96% NOT_REPORTED

15 READY papers sampled with `seed=20261213`. The rule is `example_azib_ce.yaml:146-166`:
`inheritance_scope: panel` (line 155), units `mM|M|wt%|mg mL-1` (148-152), context anchors
`additive|electrolyte|cell|...` (163-164).

| Finding | Count |
|---|---:|
| Papers with additive / concentration text | 15/15 |
| Papers with an explicit additive + concentration sentence | 13/15 |
| Papers with concentration units the rule does not cover (`vol%`, `g L-1`, `mol L-1`, `ppm`, `mg g-1`, `uL/mL`) | 8/15 |
| Papers with `additive_concentration` bound (REPORTED) in the bundle | **0/15** |

Precise cause: `condition_binding.py:782-800` - `PANEL` scope activates only `FIGURE/PANEL/SERIES`
(`scope_levels`), and the comment at 789-792 states it "never permits a paper-wide scan". Additive
concentrations are stated in the experimental section / body text, so they are out of scope even when the
regex would match. Secondary cause: unit gaps (`vol%`, `g L-1`, `mol L-1`, `ppm`, `mg g-1`). Many of the
15 papers are also electrode/separator/hydrogel modifications where an additive is not the CE variable.
Fix direction: allow `PAPER` scope (or a separate paper-level pass) and extend the unit patterns.

## Goal 4 - `BrokenProcessPool` triggers

Scanned catalogs of all 4 P1 chunks and the 3 probe roots:

- **19 crash records on 16 unique papers**, all in `chunk_01` (process-pool runs):
  `P1-005/006/010/015/016/017/019/021/024/027/031/036/039/040/042/050` (the probe repeats are `P1-006`).
- Every persisted stack is the pool boundary only:
  `scheduler.py:1033 run_corpus -> future.result() -> BrokenProcessPool`; the worker's own traceback
  does not exist because the worker died natively.
- A faulthandler capture (sitecustomize, in-memory) of one crashing paper recorded
  **exit `0xC0000005` (Windows access violation)** with the last Python stack in the **main process**:
  `cli.py:273 make_snapshot -> adapter.py:59 snapshot_paper -> manifest.py:271 create_snapshot ->
  hashing.py:24 sha256_file -> pathlib open`.
- The same snapshot call succeeded in a repeat run, so the fault is **non-deterministic at the native
  filesystem/hash layer**, not a deterministic paper-content error. The worker-side fault location is not
  recorded.
- Related secondary failure: after a crashed attempt, retries hit `shutil.rmtree` on read-only partial
  outputs (`pipeline.py:3976-3979`, `443-445`) and aborted permanently.

**Fault points a native single-process + isolation architecture must cover**:
1. any worker death while a future is pending -> mark only that paper failed, replace the pool;
2. access violation during input hashing / snapshot creation -> retry in a fresh process, never poison the run;
3. partial paper output left before `digitization.json` -> cleanup tolerant of read-only trees, or a fresh
   per-paper directory;
4. a crash must never be reported as a paper result or silently skipped.

## Integrity

- Read-only: no project source, test or configuration modified; this branch only adds
  `test_outputs/p1b_arch_rootcause_forensics_20261213/`.
- OCR/diagnostic scripts live in the local temp area; only anonymous IDs, counts and rule names are committed.
- The original workspace and `stash@{0}` were not touched.
