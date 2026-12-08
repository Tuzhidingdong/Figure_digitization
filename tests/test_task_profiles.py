from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scientific_figure_data.models import InputArtifact, PaperSnapshot
from scientific_figure_data.profiles import load_task_profile, match_target_figure
from scientific_figure_data import pipeline
from scientific_figure_data.scheduler import _process_paper_task
from scientific_figure_data.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]


def test_schema_and_both_external_profiles_validate_independently():
    schema = json.loads((ROOT / "schemas" / "task_profile.schema.json").read_text(encoding="utf-8"))
    required = set(schema["required"])
    assert required == {
        "profile_id", "version", "target_selection", "chart_morphology", "condition_slots"
    }
    ce = load_task_profile("example_azib_ce")
    kinetics = load_task_profile("example_catalysis_kinetics")
    assert required.issubset(ce)
    assert required.issubset(kinetics)
    assert ce["profile_id"] != kinetics["profile_id"]
    assert len(ce["condition_slots"]) >= 4
    assert len(kinetics["condition_slots"]) >= 4


def test_json_profile_loading_and_invalid_profile_fail_closed(tmp_path):
    valid = load_task_profile("example_azib_ce")
    json_path = tmp_path / "external_profile.json"
    json_path.write_text(json.dumps(valid), encoding="utf-8")
    assert load_task_profile(json_path)["profile_id"] == "example_azib_ce"

    invalid_path = tmp_path / "invalid.yaml"
    invalid_path.write_text(
        "profile_id: invalid\nversion: '1'\ntarget_selection:\n"
        "  caption_include_patterns: ['[broken']\n"
        "chart_morphology:\n"
        "  continuous_line: true\n  marker_line: true\n  scatter: true\n"
        "  dual_y_allowed: false\ncondition_slots: []\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Invalid Task Profile"):
        load_task_profile(invalid_path)


def test_profiles_select_different_scientific_targets_without_kernel_changes():
    ce = load_task_profile("example_azib_ce")
    kinetics = load_task_profile("example_catalysis_kinetics")

    ce_result = match_target_figure(
        "Coulombic efficiency versus cycle number",
        {"x_label": "Cycle number", "y_label": "CE (%)"},
        ce,
    )
    kinetics_on_ce = match_target_figure(
        "Coulombic efficiency versus cycle number",
        {"x_label": "Cycle number", "y_label": "CE (%)"},
        kinetics,
    )
    kinetics_result = match_target_figure(
        "Degradation kinetics: normalized concentration over time",
        {"x_label": "Time (min)", "y_label": "C/C0"},
        kinetics,
    )
    ce_on_kinetics = match_target_figure(
        "Degradation kinetics: normalized concentration over time",
        {"x_label": "Time (min)", "y_label": "C/C0"},
        ce,
    )

    assert ce_result["status"] == "MATCHED"
    assert kinetics_result["status"] == "MATCHED"
    assert ce_result["evidence"]
    assert kinetics_result["evidence"]
    assert ce_result["evidence"][0]["pattern"]
    assert kinetics_on_ce["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert ce_on_kinetics["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"


def test_unrelated_figure_is_deterministically_skipped():
    profile = load_task_profile("example_azib_ce")
    result = match_target_figure(
        "Microscopy overview and diffraction characterization",
        {"x_label": "Scattering angle (degree)", "y_label": "Intensity (a.u.)"},
        profile,
    )
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "NO_POSITIVE_PATTERN_MATCHED"
    assert result["evidence"] == []


def test_profile_matcher_module_contains_no_domain_vocabulary():
    source = (ROOT / "src" / "scientific_figure_data" / "profiles.py").read_text(encoding="utf-8")
    forbidden = re.compile(
        r"\b(?:battery|zinc|mof|pms|catalysis|coulomb|electrochemical)\b",
        re.IGNORECASE,
    )
    assert forbidden.search(source) is None


def test_scheduler_filters_figures_and_panels_in_a_temporary_overlay(tmp_path, monkeypatch):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    inventory = {
        "figures": [
            {
                "figure_id": "F1",
                "caption": "Coulombic efficiency versus cycle number",
                "panels": [
                    {"panel_id": "P1", "caption": "CE (%) by cycle number",
                     "x_label": "Cycle number", "y_label": "CE (%)"},
                    {"panel_id": "P2", "caption": "Microscopy overview",
                     "x_label": "Distance", "y_label": "Intensity"},
                ],
            },
            {
                "figure_id": "F2",
                "caption": "Microscopy overview",
                "x_label": "Distance",
                "y_label": "Intensity",
            },
        ]
    }
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-01-01T00:00:00+00:00",
        artifacts=[InputArtifact(
            path="paper/figure_inventory.json",
            role="figure_inventory",
            size_bytes=inventory_path.stat().st_size,
            mtime_ns=inventory_path.stat().st_mtime_ns,
            sha256="test-input-hash",
        )],
        input_fingerprint="original-fingerprint",
    )
    captured = {}

    def fake_process(root, relative, output, options, input_snapshot=None):
        filtered = json.loads((Path(root) / relative / "figure_inventory.json").read_text())
        captured["figures"] = filtered["figures"]
        captured["snapshot"] = input_snapshot
        return {
            "snapshot": input_snapshot.to_dict(),
            "figures": [],
            "panels": [],
            "series": [],
            "status": "OK",
            "job_state": "COMPLETED",
        }

    monkeypatch.setattr(pipeline, "process_paper", fake_process)
    result = _process_paper_task(
        str(input_root),
        "paper",
        str(tmp_path / "output"),
        {"task_profile": load_task_profile("example_azib_ce")},
        snapshot,
    )

    assert [item["figure_id"] for item in captured["figures"]] == ["F1"]
    assert [item["panel_id"] for item in captured["figures"][0]["panels"]] == ["P1"]
    assert captured["snapshot"].input_fingerprint != "original-fingerprint"
    assert result["profile_prefilter_audit"]["summary"]["matched_figures"] == 1
    assert result["profile_prefilter_audit"]["summary"]["skipped_figures"] == 1
    assert json.loads(inventory_path.read_text(encoding="utf-8")) == inventory


def test_scheduler_short_circuits_papers_with_no_profile_targets(tmp_path, monkeypatch):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(json.dumps({"figures": [{
        "figure_id": "F1", "caption": "Microscopy overview",
        "x_label": "Distance", "y_label": "Intensity",
    }]}), encoding="utf-8")
    snapshot = PaperSnapshot(
        paper_id="paper",
        source_dir="paper",
        detected_upstream_version=None,
        adapter_version="test",
        created_at="2026-01-01T00:00:00+00:00",
        artifacts=[InputArtifact(
            path="paper/figure_inventory.json", role="figure_inventory",
            size_bytes=inventory_path.stat().st_size,
            mtime_ns=inventory_path.stat().st_mtime_ns,
            sha256="test-input-hash",
        )],
        input_fingerprint="original-fingerprint",
    )

    def should_not_process(*args, **kwargs):
        raise AssertionError("Out-of-scope paper reached the expensive pipeline")

    monkeypatch.setattr(pipeline, "process_paper", should_not_process)
    result = _process_paper_task(
        str(input_root), "paper", str(tmp_path / "output"),
        {"task_profile": load_task_profile("example_azib_ce")}, snapshot,
    )
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["job_state"] == "COMPLETED"
    assert result["profile_prefilter_audit"]["summary"]["matched_figures"] == 0


def test_run_cli_accepts_profile_path_or_name(tmp_path):
    args = build_parser().parse_args([
        "run",
        "--input-root", str(tmp_path / "input"),
        "--output-root", str(tmp_path / "output"),
        "--all",
        "--profile", "example_azib_ce",
    ])
    assert args.command == "run"
    assert args.profile == "example_azib_ce"


def test_profile_validator_rejects_unknown_top_level_fields(tmp_path):
    profile = load_task_profile("example_azib_ce")
    profile["discipline_specific_switch"] = True
    path = tmp_path / "extra-field.json"
    path.write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported top-level field"):
        load_task_profile(path)
