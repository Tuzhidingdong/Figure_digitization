"""Generate pr32_results.json and PR32_SUMMARY.md from recorded artifacts."""
from __future__ import annotations

import json
from pathlib import Path

EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130"
          r"\pr32_fragment_association")
meta = json.loads((EV / "commands_meta.json").read_text(encoding="utf-8"))
bi = json.loads((EV / "byte_identity.json").read_text(encoding="utf-8-sig"))
adapter = json.loads((EV / "f04_association_results.json").read_text(encoding="utf-8"))
man = json.loads((EV / "f04_fragments" / "adapter_manifest.json").read_text(encoding="utf-8"))
diag = adapter["diagnostics_summary"]

cmds = {m["name"]: m for m in meta}
steps = [
    {
        "step": "0_environment_and_import",
        "status": "PASS",
        "detail": (
            "Python D:\\Software\\Anacoda\\python.exe 3.13.9; PYTHONPATH=<pr32>/src; "
            "scientific_figure_data.__file__ and trajectory_association.__file__ both resolve "
            "inside pr32/src (see environment_and_import.txt)."
        ),
    },
    {
        "step": "1_byte_identity_baseline_vs_pr32",
        "status": "PASS" if bi["all_identical"] else "FAIL",
        "detail": "Both required files SHA256-identical across pr32 and baseline.",
        "files": bi["files"],
    },
    {
        "step": "2.1_compileall",
        "status": "PASS" if cmds["cmd1_compileall"]["exit_code"] == 0 else "FAIL",
        "argv": cmds["cmd1_compileall"]["argv"],
        "exit_code": cmds["cmd1_compileall"]["exit_code"],
        "duration_ms": cmds["cmd1_compileall"]["duration_ms"],
        "summary": "Exit 0, no stdout/stderr (compileall -q).",
    },
    {
        "step": "2.2_pytest_trajectory_association",
        "status": "PASS" if cmds["cmd2_pytest_assoc"]["exit_code"] == 0 else "FAIL",
        "argv": cmds["cmd2_pytest_assoc"]["argv"],
        "exit_code": cmds["cmd2_pytest_assoc"]["exit_code"],
        "duration_ms": cmds["cmd2_pytest_assoc"]["duration_ms"],
        "summary": "10 tests collected, 10 passed (progress '..........'); exit 0. "
                   "No final summary line because pyproject addopts='-q' plus CLI '-q' = '-qq'.",
    },
    {
        "step": "2.3_pytest_trajectory_reconstruction",
        "status": "PASS" if cmds["cmd3_pytest_recon"]["exit_code"] == 0 else "FAIL",
        "argv": cmds["cmd3_pytest_recon"]["argv"],
        "exit_code": cmds["cmd3_pytest_recon"]["exit_code"],
        "duration_ms": cmds["cmd3_pytest_recon"]["duration_ms"],
        "summary": (
            "11 tests collected, 1 failed, 10 passed (progress '..F........'). "
            "FAILED tests/test_trajectory_reconstruction.py::test_four_mixed_paths_are_independently_traced "
            "at line 77: assert len(candidates)==4 produced 5 eligible candidates. "
            "The test file and trajectory.py are byte-identical to baseline; all other source .py files "
            "are identical too (only new trajectory_association.py differs), so this is a pre-existing "
            "detector/environment failure, not introduced by the adapter."
        ),
    },
    {
        "step": "2.4_ruff_targeted",
        "status": "PASS" if cmds["cmd4_ruff_assoc"]["exit_code"] == 0 else "FAIL",
        "argv": cmds["cmd4_ruff_assoc"]["argv"],
        "exit_code": cmds["cmd4_ruff_assoc"]["exit_code"],
        "duration_ms": cmds["cmd4_ruff_assoc"]["duration_ms"],
        "summary": (
            "5 errors E731 (lambda assignment) in tests/test_trajectory_association.py lines "
            "31, 54, 73, 74, 160. Zero findings in src/scientific_figure_data/trajectory_association.py."
        ),
    },
    {
        "step": "2.5_ruff_broad_select",
        "status": "PASS" if cmds["cmd5_ruff_broad"]["exit_code"] == 0 else "FAIL",
        "argv": cmds["cmd5_ruff_broad"]["argv"],
        "exit_code": cmds["cmd5_ruff_broad"]["exit_code"],
        "duration_ms": cmds["cmd5_ruff_broad"]["duration_ms"],
        "summary": (
            "6 errors: the same 5 E731 in tests/test_trajectory_association.py plus 1 E402 "
            "(module-level import not at top) at tests/test_trajectory_reconstruction.py:11."
        ),
    },
    {
        "step": "3_readonly_f04_fragment_adapter",
        "status": "PASS" if adapter["helper_call"]["result_status"] == "PASS" else "FAIL",
        "detail": {
            "target_tracks": man["target_tracks"],
            "source_fragments": man["source_fragment_count"],
            "helper_submitted_fragments": man["helper_submitted_fragment_count"],
            "single_point_fragments_not_submitted": len(man["non_submitted_single_point_fragments"]),
            "mapped_points": adapter["mapping_stats"]["mapped_points"],
            "unmapped_points": adapter["mapping_stats"]["unmapped_points"],
            "duplicate_point_records": adapter["mapping_stats"]["duplicate_point_records"],
            "helper_exception": adapter["helper_call"]["exception"],
            "groups": diag["group_count"],
            "accepted_associations": diag["accepted_association_count"],
            "refused_pairs": diag["refused_or_rejected_pair_count"],
            "candidate_pairs": diag["candidate_pair_count"],
            "node_disjoint": diag["node_disjoint"],
            "all_groups_unresolved": all(
                g["status"] == "UNRESOLVED_FRAGMENT_PATH" for g in adapter["grouped_paths"]),
            "point_provenance_preserved": adapter["provenance_check"][
                "output_points_identical_to_submitted_when_sorted_by_provenance"],
            "four_curves_forced": False,
        },
    },
    {
        "step": "4_deliverables_written",
        "status": "PASS",
        "detail": (
            "logs/, environment_and_import.txt, byte_identity.json, commands_meta.json, "
            "f04_fragments/ (JSON+CSV+HTML), f04_association_results.json, "
            "PR32_F04_ADAPTER.md, pr32_results.json, PR32_SUMMARY.md."
        ),
    },
]

results = {
    "issue": "#33 Windows acceptance - PR #32 fragment association test executor",
    "worktree": r"E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr32",
    "worktree_sha": "e8f284a391f858119cc4914fc525bd0bf3fe5a21",
    "evidence_dir": str(EV),
    "status_legend": ["PASS", "FAIL", "BLOCKED", "NOT_RUN"],
    "overall_status": "MIXED",
    "overall_note": (
        "Environment, byte identity, compileall, association pytest, and the read-only F04 adapter "
        "PASS. Reconstruction pytest and both ruff gates FAIL on pre-existing lint/test issues "
        "outside the new helper module. No step was BLOCKED or NOT_RUN."
    ),
    "steps": steps,
    "constraints_compliance": {
        "source_tests_config_skill_docs_modified": False,
        "commits_pushes_merges": False,
        "other_worktrees_or_original_checkout_modified": False,
        "diagnostics_input_modified": False,
        "detector_rerun_for_step3": False,
        "tracked_files_changed_in_pr32": False,
        "untracked_byproducts": [
            "src/scientific_figure_data/__pycache__/",
            "tests/__pycache__/",
        ],
        "untracked_byproducts_note": "Generated by the required compileall/pytest commands; not source edits.",
    },
    "artifacts": sorted(str(p.relative_to(EV)) for p in EV.rglob("*") if p.is_file()),
}
(EV / "pr32_results.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

# Human-readable summary
S: list[str] = []
add = S.append
add("# PR32 Windows acceptance - executor summary")
add("")
add("Worktree: `E:\\Zinc_batters_datas\\_worktrees\\v5_acceptance_20261130\\pr32` "
    "(SHA `e8f284a391f858119cc4914fc525bd0bf3fe5a21`).")
add("")
add("Evidence dir: `E:\\Zinc_batters_datas\\Figure_digitization\\test_outputs\\"
    "v5_local_acceptance_20261130\\pr32_fragment_association`.")
add("")
add("| Step | Status | Key result |")
add("|---|---|---|")
for s in steps:
    d = s.get("detail", s.get("summary", ""))
    if isinstance(d, dict):
        d = (f"{d['source_fragments']} source fragments -> {d['helper_submitted_fragments']} submitted; "
             f"{d['mapped_points']} points mapped / {d['unmapped_points']} unmapped; "
             f"{d['groups']} groups; {d['accepted_associations']} accepted; "
             f"{d['refused_pairs']} refused; all groups unresolved = {d['all_groups_unresolved']}; "
             f"four curves forced = {d['four_curves_forced']}")
    elif isinstance(d, list):
        d = "; ".join(f"{x['file']}: identical={x['identical']}" for x in d)
    add(f"| {s['step']} | **{s['status']}** | {d} |")
add("")
add("Statuses used: PASS / FAIL / BLOCKED / NOT_RUN. No step was BLOCKED or NOT_RUN.")
add("")
add("## Command detail")
add("")
add("| Command | Exit | Duration ms | Test summary |")
add("|---|---:|---:|---|")
for name in ("cmd1_compileall", "cmd2_pytest_assoc", "cmd3_pytest_recon",
             "cmd4_ruff_assoc", "cmd5_ruff_broad"):
    c = cmds[name]
    s = next((x for x in steps if x.get("argv") == c["argv"]), None)
    summ = s["summary"] if s else ""
    add(f"| `{c['argv']}` | {c['exit_code']} | {c['duration_ms']} | {summ} |")
add("")
add("Note: `pyproject.toml` sets `addopts = \"-q\"`; combining with CLI `-q` yields pytest `-qq`, "
    "which suppresses the trailing `N passed` line. Counts above are derived from the progress "
    "lines and FAILED entries; full stdout/stderr is in `logs/`.")
add("")
add("## Key findings")
add("")
add("- Import isolation verified: the helper loaded from pr32/src for every Python command.")
add("- Both required files are SHA256-identical between pr32 and baseline.")
add("- F04 adapter completed with the default conservative config: 591 points mapped 1:1, "
    "0 unmapped, 0 node overlaps, 555 submitted points preserved with provenance.")
add("- 17 accepted associations and 1175 refused pairs; all 63 groups remain "
    "`UNRESOLVED_FRAGMENT_PATH` / `DISCONTINUOUS_UNRESOLVED`. No four-curve grouping was forced.")
add("- 36 single-point source segments were retained as fragments but not submitted "
    "(helper requires >= 2 points per fragment).")
add("- The reconstruction test failure and ruff violations are pre-existing issues in files "
    "identical to baseline (or test-only lint issues), not defects introduced by the new helper module.")
add("- No source, test, config, Skill, doc or parameter was edited; no commit/push/merge; "
    "no other worktree touched. The only untracked byproducts are `__pycache__` directories "
    "created by the required compileall/pytest commands.")
add("")
add("Full machine-readable results: `pr32_results.json`. "
    "Full F04 report: `PR32_F04_ADAPTER.md`.")
add("")
(EV / "PR32_SUMMARY.md").write_text("\n".join(S), encoding="utf-8")
print("wrote pr32_results.json and PR32_SUMMARY.md")
