"""Generate PR32_F04_ADAPTER.md from f04_association_results.json (no data edits)."""
from __future__ import annotations

import collections
import json
from pathlib import Path

EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130"
          r"\pr32_fragment_association")
r = json.loads((EV / "f04_association_results.json").read_text(encoding="utf-8"))
man = json.loads((EV / "f04_fragments" / "adapter_manifest.json").read_text(encoding="utf-8"))
diag = r["diagnostics_summary"]
hc = r["helper_call"]
groups = r["grouped_paths"]
acc = r["accepted_associations"]
ref = r["refused_or_rejected_associations"]
prov = r["provenance_check"]

L: list[str] = []
add = L.append

add("# PR32 F04 fragment association adapter report")
add("")
add("Issue #33 Windows acceptance — PR #32 worktree at frozen SHA "
    "`e8f284a391f858119cc4914fc525bd0bf3fe5a21`. This step is a **read-only** adapter "
    "over the baseline V5 F04 diagnostics; no detector run, no input or source modification, "
    "no forced four-curve grouping.")
add("")
add("## 1. Scope and provenance")
add("")
add("| Item | Value |")
add("|---|---|")
add(f"| Helper module actually imported | `{r['helper_module_file']}` |")
add(f"| Public API used | `associate_fragments`, `AssociationConfig` (default config, no overrides) |")
add(f"| Diagnostics input (read-only) | `{man['diagnostics_input']}` |")
add(f"| Diagnostics input SHA256 | `{man['diagnostics_input_sha256']}` |")
add(f"| Target source tracks | {', '.join(man['target_tracks'])} |")
add(f"| Fragment ID scheme | `{man['fragment_id_scheme']}` (source track ID + segment index retained) |")
add(f"| Source segments -> fragments | {man['source_fragment_count']} (one fragment per segment, never merged) |")
add(f"| Fragments submitted to helper | {man['helper_submitted_fragment_count']} |")
add(f"| Single-point fragments not submitted | {len(man['non_submitted_single_point_fragments'])} "
    "(helper input contract requires >= 2 points; IDs retained in outputs) |")
add(f"| Helper call | `{hc['call']}` |")
add(f"| Helper result | schema `{hc['result_schema_version']}`, status `{hc['result_status']}`, "
    f"exception `{hc['exception']}` |")
add("")
add("### Point-schema mapping validation")
add("")
add("| Metric | Count |")
add("|---|---:|")
add(f"| Segment points mapped to `point_records` by (pixel_x, pixel_y) | {r['mapping_stats']['mapped_points']} |")
add(f"| Unmapped points | {r['mapping_stats']['unmapped_points']} |")
add(f"| Duplicate `point_records` keys | {r['mapping_stats']['duplicate_point_records']} |")
add(f"| Node overlaps across submitted fragments | {len(man['node_overlap_fragments'])} |")
add("")
add("Each helper point carries `x`, `y`, `width` (= `source_run_width`), `rgb` (= `source_rgb`) "
    "plus provenance keys `source_track_id`, `segment_index`, `source_point_index`, `pixel_x`, "
    "`pixel_y`, `source_rgb`, `source_run_width`, `mean_contrast`, `peak_contrast`. "
    "The helper deep-copies whole point dicts, so provenance is preserved verbatim.")
add("")
add("Per-track fragment inventory:")
add("")
add("| Source track | Segments | Points | Submitted fragments | Single-point fragments not submitted |")
add("|---|---:|---:|---:|---:|")
by_track = collections.defaultdict(list)
for f in r["source_fragments"]:
    by_track[f["source_track_id"]].append(f)
for tid in man["target_tracks"]:
    fs = by_track[tid]
    sub = sum(1 for f in fs if f["eligible_for_helper"])
    add(f"| {tid} | {len(fs)} | {sum(f['helper_point_count'] for f in fs)} | {sub} | {len(fs)-sub} |")
add(f"| **TOTAL** | **{len(r['source_fragments'])}** | "
    f"**{sum(f['helper_point_count'] for f in r['source_fragments'])}** | "
    f"**{man['helper_submitted_fragment_count']}** | "
    f"**{len(man['non_submitted_single_point_fragments'])}** |")
add("")
add("Non-submitted single-point fragment IDs (preserved in `source_fragments` and `points.csv`):")
add("")
add("`" + "`, `".join(man["non_submitted_single_point_fragments"]) + "`")
add("")
add("## 2. Helper call and diagnostics")
add("")
add("| Field | Value |")
add("|---|---|")
for k, v in hc["config_effective"].items():
    add(f"| config.{k} | {v} |")
for k in ("input_fragment_count", "group_count", "candidate_pair_count",
          "accepted_association_count", "refused_or_rejected_pair_count",
          "node_disjoint", "source_point_count"):
    add(f"| {k} | {diag[k]} |")
add("")
add("## 3. Point-level provenance verification")
add("")
add("| Check | Value |")
add("|---|---|")
for k, v in prov.items():
    if k == "output_fragment_ids":
        continue
    add(f"| {k} | {v} |")
add("")
add("The helper re-emits fragments in its own sorted/chain order, so raw emission order differs "
    "from submission order; comparing points sorted by `(source_track_id, segment_index, "
    "source_point_index)` gives exact equality for all 555 submitted points. Every submitted "
    "fragment ID appears exactly once in the output.")
add("")
add("## 4. All groups (complete: 63)")
add("")
add("Every group is reported; none were dropped or merged. `FAxxx` IDs are helper-assigned "
    "group IDs, not curve identities. `source_fragment_ids` retain the baseline track ID and "
    "segment index. Competing alternatives are taken from the group's accepted-edge evidence.")
add("")
add("| Group | Status | Style candidate | Assoc status | Source fragment IDs | Accepted edges | "
    "Competing alternatives (non-empty) | Confidence | Classification rule |")
add("|---|---|---|---|---|---|---|---:|---|")
for g in groups:
    edges = ", ".join(f"{e['source_fragment_id']}->{e['target_fragment_id']}"
                      for e in g["accepted_edges"]) or "—"
    alt = []
    for e in g["accepted_edges"]:
        for side, ids in e["competing_alternatives"].items():
            for x in ids:
                alt.append(f"{e['source_fragment_id']}->{e['target_fragment_id']} {side}={x}")
    add(f"| {g['track_id']} | {g['status']} | {g['line_style_candidate']} | "
        f"{g['association_status']} | {', '.join(g['source_fragment_ids'])} | {edges} | "
        f"{'; '.join(alt) or '—'} | {g['confidence']} | "
        f"{g['classification_evidence'].get('classification_rule')} |")
add("")
add("### Classification detail for groups with accepted associations")
add("")
add("| Group | Source fragment IDs | Segment lengths | Gap lengths | gap_cv | length_cv | "
    "median gap/length | Style | Status |")
add("|---|---|---|---|---:|---:|---:|---|---|")
for g in groups:
    if g["n_segments"] < 2:
        continue
    c = g["classification_evidence"]
    add(f"| {g['track_id']} | {', '.join(g['source_fragment_ids'])} | "
        f"{c['segment_lengths_columns']} | {c['gap_lengths_columns']} | {c['gap_cv']} | "
        f"{c['segment_length_cv']} | {c['median_gap_to_segment_length_ratio']} | "
        f"{c['line_style_candidate']} | {c['status']} |")
add("")
add("**Classification outcome:** all 63 groups are `UNRESOLVED_FRAGMENT_PATH`. "
    "The 10 groups with accepted edges are `DISCONTINUOUS_UNRESOLVED` (not dashed, not "
    "solid-with-occlusion). The helper did not promote any chain to a confident curve, and "
    "this adapter did not force the fragments into four curves.")
add("")
add("## 5. Accepted associations (complete: 17)")
add("")
add("| # | Source fragment | Target fragment | Cost | Confidence | Gap cols | Residual px | "
    "Tangent deg | Curvature Δ | RGB distance | Width Δ | Margin src/dst | "
    "Competing alternatives src/dst |")
add("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
for i, p in enumerate(acc, 1):
    f = p["features"]
    m, ca = p["best_cost_margin"], p["competing_alternatives"]
    add(f"| {i} | {p['source_fragment_id']} | {p['target_fragment_id']} | {p['cost']} | "
        f"{p['confidence']} | {f['horizontal_gap_columns']} | "
        f"{f['endpoint_extrapolation_residual_px']} | {f['tangent_difference_deg']} | "
        f"{f['curvature_difference']} | {f['rgb_distance']} | "
        f"{f['relative_run_width_difference']} | "
        f"{m['source_side']}/{m['target_side']} | "
        f"{','.join(ca['source_side']) or '—'}/{','.join(ca['target_side']) or '—'} |")
add("")
add("Note that several accepted edges join fragments carrying different source track IDs "
    "(e.g. `TR03_s01->TR06_s03`, `TR04_s06->TR03_s12`, `TR05_s12->TR02_s16`). "
    "This is the helper's geometry-driven decision, reported as-is; the fragment IDs keep "
    "their original track identity, and all resulting groups remain unresolved.")
add("")
add("## 6. Rejected / refused associations")
add("")
add(f"`{len(ref)}` candidate pairs were refused out of `{diag['candidate_pair_count']}` scored "
    "pairs. Full per-pair rows (including all features) are in "
    "`f04_fragments/refused_associations.csv` and "
    "`f04_association_results.json -> refused_or_rejected_associations`.")
add("")
add("Refusal reason histogram (a pair may carry multiple reasons; counts are per reason):")
add("")
add("| Refusal reason | Pairs |")
add("|---|---:|")
rc = collections.Counter(reason for p in ref for reason in p["refusal_reasons"])
for reason, n in rc.most_common():
    add(f"| {reason} | {n} |")
add("")
add("### Refused pairs with competing alternatives (complete: 7)")
add("")
add("| Source fragment | Target fragment | Cost | Decision rule | Refusal reasons | "
    "Alternatives src/dst | Margin src/dst |")
add("|---|---|---:|---|---|---|---|")
for p in ref:
    ca, m = p["competing_alternatives"], p["best_cost_margin"]
    if not (ca["source_side"] or ca["target_side"]):
        continue
    add(f"| {p['source_fragment_id']} | {p['target_fragment_id']} | {p['cost']} | "
        f"{p['decision_rule']} | {', '.join(p['refusal_reasons'])} | "
        f"{','.join(ca['source_side']) or '—'}/{','.join(ca['target_side']) or '—'} | "
        f"{m['source_side']}/{m['target_side']} |")
add("")
add("### Refused candidate pairs by source fragment (all submitted fragments)")
add("")
add("This table accounts for every group's rejected continuations: for each submitted source "
    "fragment, the number of refused forward candidates and the distinct reason set.")
add("")
add("| Source fragment | Refused candidate pairs | Distinct refusal reasons |")
add("|---|---:|---|")
by_src = collections.defaultdict(list)
for p in ref:
    by_src[p["source_fragment_id"]].append(p)
submitted_ids = sorted(g for fs in by_track.values() for g in (f["fragment_id"] for f in fs if f["eligible_for_helper"]))
for sid in submitted_ids:
    ps = by_src.get(sid, [])
    reasons = sorted({x for p in ps for x in p["refusal_reasons"]})
    add(f"| {sid} | {len(ps)} | {', '.join(reasons) or '—'} |")
add("")
add("## 7. Key findings")
add("")
add("1. Every point in the 7 selected baseline tracks mapped 1:1 to a `point_records` entry "
    "(591 mapped, 0 unmapped, 0 duplicate keys), so no point-level provenance was invented.")
add("2. The helper completed without exception: `status=PASS`, `node_disjoint=true`, "
    "555 submitted points preserved exactly (modulo emission order).")
add("3. 116 source segments became 116 fragments with IDs of the form `<track>_s<index>`; "
    "36 single-point segments were retained as fragments but not submitted because the helper "
    "requires at least two points per fragment. No fragments were merged.")
add("4. 17 reciprocal-unique-best associations were accepted out of 1192 gap-bounded candidate "
    "pairs; 1175 were refused, mostly for endpoint extrapolation residual (1077), tangent "
    "disagreement (790), curvature disagreement (607) and RGB mismatch (559).")
add("5. All 63 resulting groups classify as `UNRESOLVED_FRAGMENT_PATH` / "
    "`DISCONTINUOUS_UNRESOLVED`; no dashed or solid-occlusion candidate was promoted and no "
    "four-curve outcome was forced. Unresolved is the correct valid outcome for these "
    "heavily fragmented baseline tracks.")
add("6. Seven refused pairs had competing alternatives (ambiguous fork / competing predecessor "
    "or successor), including within `TR03_s09`, `TR05_s13` and `TR09_s01/s02`; the helper "
    "deliberately left those unresolved.")
add("")
add("## 8. Output file inventory")
add("")
for p in sorted((EV / "f04_fragments").iterdir()):
    add(f"- `f04_fragments/{p.name}` ({p.stat().st_size} bytes)")
add("- `f04_association_results.json` (same machine-readable payload at evidence root)")
add("- `PR32_F04_ADAPTER.md` (this file)")
add("")

(EV / "PR32_F04_ADAPTER.md").write_text("\n".join(L), encoding="utf-8")
print("wrote", EV / "PR32_F04_ADAPTER.md", "lines", len(L))
