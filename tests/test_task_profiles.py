from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scientific_figure_data.models import InputArtifact, PaperSnapshot
from scientific_figure_data.profiles import (
    load_task_profile, match_panel_ocr_evidence, match_target_figure,
    validate_task_profile,
)
from scientific_figure_data import pipeline, scheduler
from scientific_figure_data.scheduler import _process_paper_task
from scientific_figure_data.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]


def test_schema_and_both_external_profiles_validate_independently():
    schema = json.loads((ROOT / "schemas" / "task_profile.schema.json").read_text(encoding="utf-8"))
    required = set(schema["required"])
    assert required == {
        "profile_id", "version", "target_selection", "chart_morphology", "condition_slots"
    }
    selection_schema = schema["properties"]["target_selection"]["properties"]
    assert selection_schema["require_caption_match"]["type"] == "boolean"
    assert selection_schema["require_caption_match"]["default"] is False
    assert selection_schema["require_primary_target_match"]["type"] == "boolean"
    assert selection_schema["require_primary_target_match"]["default"] is False
    assert selection_schema["expected_y_range"]["required"] == ["min", "max"]
    assert selection_schema["expected_y_range"]["properties"]["min"]["type"] == "number"
    assert selection_schema["expected_y_range"]["properties"]["max"]["type"] == "number"
    assert selection_schema["expected_x_range"]["required"] == ["min", "max"]
    assert selection_schema["expected_x_range"]["properties"]["min"]["type"] == "number"
    assert selection_schema["expected_x_range"]["properties"]["max"]["type"] == "number"
    ce = load_task_profile("example_azib_ce")
    kinetics = load_task_profile("example_catalysis_kinetics")
    assert ce["target_selection"]["require_caption_match"] is True
    assert ce["target_selection"]["require_primary_target_match"] is True
    assert ce["target_selection"]["expected_y_range"] == {"min": 0.0, "max": 110.0}
    assert ce["target_selection"]["expected_x_range"] == {"min": 0.0, "max": 100000.0}
    assert {
        slot["slot_name"] for slot in ce["condition_slots"] if slot["required"]
    } == set()
    assert required.issubset(ce)
    assert required.issubset(kinetics)
    assert ce["profile_id"] != kinetics["profile_id"]
    assert len(ce["condition_slots"]) >= 4
    assert len(kinetics["condition_slots"]) >= 4


def test_expected_x_range_is_optional_and_requires_finite_increasing_bounds():
    profile = load_task_profile("example_catalysis_kinetics")
    assert "expected_x_range" not in profile["target_selection"]
    assert validate_task_profile(profile) is profile

    base = load_task_profile("example_catalysis_kinetics")
    invalid_ranges = (
        {"min": 5.0, "max": 1.0},
        {"min": float("nan"), "max": 10.0},
        {"min": 0.0, "max": float("inf")},
        {"min": True, "max": 10.0},
        {"min": 0.0},
    )
    for invalid_range in invalid_ranges:
        candidate = {
            **base,
            "target_selection": {
                **base["target_selection"],
                "expected_x_range": invalid_range,
            },
        }
        with pytest.raises(ValueError, match="expected_x_range"):
            validate_task_profile(candidate)

    valid = {
        **base,
        "target_selection": {
            **base["target_selection"],
            "expected_x_range": {"min": -2.5, "max": 10.0},
        },
    }
    assert validate_task_profile(valid) is valid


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
    assert result["reason"] == "CAPTION_INCLUDE_PATTERN_REQUIRED"
    assert result["evidence"] == []


def test_profile_matcher_module_contains_no_domain_vocabulary():
    source_root = ROOT / "src" / "scientific_figure_data"
    # These are the task-profile execution kernel modules. Legacy benchmark and
    # semantic-classification modules intentionally remain outside this contract.
    kernel_modules = (
        "cli.py",
        "scheduler.py",
        "pipeline.py",
        "profiles.py",
        "condition_binding.py",
        "exporter.py",
        "marker_extractor.py",
    )
    forbidden = re.compile(
        r"\b(?:battery|zinc|mof|pms|catalysis|coulomb|electrochemical|azib)\b",
        re.IGNORECASE,
    )
    offenders = [
        relative_path
        for relative_path in kernel_modules
        if forbidden.search((source_root / relative_path).read_text(encoding="utf-8"))
    ]
    assert offenders == []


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
            {
                "figure_id": "F3",
                "caption": "(a) Coulombic efficiency versus cycle number; (e) SEM morphology",
                "panel_segmentation": {"caption_panel_labels": ["A", "E"]},
                "panels": [
                    {"panel_id": "auto-01"},
                    {"panel_id": "auto-02"},
                ],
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

    assert [item["figure_id"] for item in captured["figures"]] == ["F1", "F3"]
    assert [item["panel_id"] for item in captured["figures"][0]["panels"]] == ["P1"]
    assert [item["panel_id"] for item in captured["figures"][1]["panels"]] == ["auto-01"]
    assert captured["snapshot"].input_fingerprint != "original-fingerprint"
    audit = result["profile_prefilter_audit"]
    assert audit["summary"]["matched_figures"] == 2
    assert audit["summary"]["skipped_figures"] == 1
    assert audit["summary"]["matched_panels"] == 2
    assert audit["summary"]["skipped_panels"] == 2
    inherited_panel_audit = [
        item for item in audit["matched_panels"] if item["figure_id"] == "F3"
    ]
    inherited_panel_skip_audit = [
        item for item in audit["skipped_panels"] if item["figure_id"] == "F3"
    ]
    assert inherited_panel_audit[0]["panel_label"] == "A"
    assert inherited_panel_audit[0]["panel_filter_status"] == "MATCHED_SUBCAPTION"
    assert inherited_panel_skip_audit[0]["panel_label"] == "E"
    assert inherited_panel_skip_audit[0]["panel_filter_status"] == "EXCLUDED_SUBCAPTION"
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



def _profile_test_snapshot(input_root: Path, inventory_path: Path) -> PaperSnapshot:
    return PaperSnapshot(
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
        input_fingerprint="long-path-test-fingerprint",
    )


@pytest.mark.parametrize(
    "caption",
    (
        "Coulombic e\uFB03ciency versus cycle number",
        "Coulombic efficiencies versus cycle number",
    ),
)
def test_profile_caption_matching_normalizes_ligatures_and_plural(caption):
    profile = load_task_profile("example_azib_ce")
    result = match_target_figure(
        caption,
        {"x_label": "Cycle number", "y_label": "CE (%)"},
        profile,
    )
    assert result["status"] == "MATCHED"
    assert result["match_priority"] == "CAPTION_AND_AXIS"
    assert result["match_priority_score"] > 0


def test_profile_matcher_normalizes_unicode_minus_and_superscript_units():
    profile = load_task_profile("example_azib_ce")
    profile["target_selection"]["caption_include_patterns"] = [r"cm-2"]
    result = match_target_figure(
        "Areal capacity: 1 mAh cm⁻²",
        {},
        profile,
    )
    assert result["status"] == "MATCHED"
    assert result["evidence"][0]["matched_text"] == "cm-2"


def test_example_ce_profile_regexes_cover_common_unicode_units_and_values():
    profile = load_task_profile("example_azib_ce")
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}
    cases = (
        ("current_density", "5 mA cm−2"),
        ("current_density", "5 mA/cm2"),
        ("current_density", "5 mA·cm-2"),
        ("areal_capacity", "1 mAh cm-2"),
        ("areal_capacity", "1 mAh cm⁻²"),
        ("electrolyte_concentration", "2 M ZnSO4"),
        ("electrolyte_concentration", "0.1 M"),
        ("temperature", "25 °C"),
        ("temperature", "300 K"),
        ("voltage_window", "2.5–4.2 V"),
    )
    for slot_name, sample in cases:
        slot = slots[slot_name]
        assert any(
            re.search(pattern, sample, flags=re.IGNORECASE)
            for pattern in slot["extraction_regexes"]
        ), (slot_name, sample)



def test_example_ce_electrolyte_concentration_requires_case_sensitive_molar_units():
    profile = load_task_profile("example_azib_ce")
    slot = next(
        item for item in profile["condition_slots"]
        if item["slot_name"] == "electrolyte_concentration"
    )

    assert slot["inheritance_scope"] == "figure"
    assert slot["unit_patterns"] == [r"(?i)mol\s*/\s*L", r"(?-i:M)\b"]

    def matches(text):
        return [
            match
            for pattern in slot["extraction_regexes"]
            for match in re.finditer(pattern, text, flags=re.IGNORECASE)
        ]

    molar_matches = matches("2 M ZnSO4")
    assert len(molar_matches) == 1
    assert molar_matches[0].group("value") == "2"
    assert molar_matches[0].group("unit") == "M"

    for non_molar_sample in ("10 m", "10 m/min", "10 nm"):
        assert matches(non_molar_sample) == [], non_molar_sample

    assert re.search(slot["unit_patterns"][1], "M", flags=re.IGNORECASE)
    assert re.search(slot["unit_patterns"][1], "m", flags=re.IGNORECASE) is None


def test_scheduler_windows_path_helper_uses_extended_drive_and_unc_prefixes(monkeypatch):
    monkeypatch.setattr(scheduler, "_is_windows", lambda: True)
    drive_path = "C:\\" + "\\".join(["deep_segment_" + "x" * 65] * 4)
    unc_path = "\\\\server\\share\\" + "\\".join(["deep_segment_" + "y" * 65] * 4)
    assert scheduler._windows_extended_path(drive_path).startswith("\\\\?\\C:\\")
    assert scheduler._windows_extended_path(unc_path).startswith("\\\\?\\UNC\\")
    assert scheduler._windows_extended_path("C:\\short\\file.txt") == "C:\\short\\file.txt"


def test_scheduler_overlay_handles_long_temp_root_and_hardlink_fallback(tmp_path, monkeypatch):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(json.dumps({
        "figures": [
            {"figure_id": "F-caption", "caption": "Coulombic efficiency overview"},
            {
                "figure_id": "F-both",
                "caption": "Coulombic efficiencies by cycle number",
                "x_label": "Cycle number",
                "y_label": "Coulombic efficiency (%)",
            },
        ]
    }), encoding="utf-8")
    (paper_dir / "asset.bin").write_bytes(b"overlay-copy-fallback")
    snapshot = _profile_test_snapshot(input_root, inventory_path)

    long_temp_root = tmp_path
    while len(str(long_temp_root)) < 280:
        long_temp_root = Path(scheduler._windows_extended_path(
            long_temp_root / ("segment_" + "x" * 70),
            force=True,
        ))
        long_temp_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(scheduler.tempfile, "gettempdir", lambda: str(long_temp_root))

    def fail_hardlink(*args, **kwargs):
        raise OSError("simulated hardlink failure")

    monkeypatch.setattr(scheduler.os, "link", fail_hardlink)
    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root,
        "paper",
        snapshot,
        load_task_profile("example_azib_ce"),
    )
    try:
        assert overlay_root.is_dir()
        assert len(str(overlay_root)) > 260
        assert re.fullmatch(r"pf_[0-9a-f]{8}_\w+", overlay_root.name)
        assert (overlay_root / "paper" / "asset.bin").read_bytes() == b"overlay-copy-fallback"
        assert [item["figure_id"] for item in audit["matched_figures"]] == [
            "F-both", "F-caption"
        ]
        assert audit["matched_figures"][0]["match_priority"] == "CAPTION_AND_AXIS"
        assert audit["matched_figures"][0]["match_rank"] == 1
        assert audit["matched_figures"][1]["match_rank"] == 2
    finally:
        scheduler.shutil.rmtree(
            scheduler._filesystem_path(overlay_root, force=True),
            ignore_errors=True,
        )


def test_composite_caption_keeps_panels_with_positive_match():
    profile = load_task_profile("example_azib_ce")
    caption = (
        "Figure 4. a) Coulombic e\uFB03ciency at 5 mA cm−2, 1 mAh cm−2; "
        "b) voltage profiles of selected cycles; e) SEM image of the cycled anode."
    )
    result = match_target_figure(caption, {}, profile)
    assert result["status"] == "MATCHED"
    assert result["reason"] == "POSITIVE_PATTERN_MATCH"
    assert result["matched_panel_labels"] == ["A"]
    assert result["excluded_panel_labels"] == ["E"]


def test_composite_caption_is_excluded_only_when_all_positive_clauses_are_excluded():
    profile = load_task_profile("example_azib_ce")
    caption = (
        "Figure 9. a) Coulombic efficiency SEM image annotated with CE values; "
        "b) XRD pattern of the sample."
    )
    result = match_target_figure(caption, {}, profile)
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"
    assert result["matched_panel_labels"] == []
    assert "A" in result["excluded_panel_labels"]


def test_composite_caption_without_positive_clause_falls_back_to_axis_hints():
    profile = load_task_profile("example_azib_ce")
    profile["target_selection"]["require_caption_match"] = False
    caption = "Figure 2. a) voltage profiles; b) XRD pattern of the sample."
    result = match_target_figure(
        caption, {"x_label": "Cycle number", "y_label": "CE (%)"}, profile
    )
    assert result["status"] == "MATCHED"
    assert result["matched_panel_labels"] == []
    assert result["excluded_panel_labels"] == ["B"]


def test_require_caption_match_blocks_axis_only_and_unrelated_mentions():
    profile = load_task_profile("example_azib_ce")
    assert profile["target_selection"]["require_caption_match"] is True
    axis_hints = {"x_label": "Cycle number", "y_label": "CE (%)"}

    axis_only = match_target_figure(
        "Voltage profiles of selected cycles", axis_hints, profile
    )
    assert axis_only["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert axis_only["reason"] == "CAPTION_INCLUDE_PATTERN_REQUIRED"
    assert any(item["source"] in {"x_axis", "y_axis", "axis_hints"}
               for item in axis_only["evidence"])

    unrelated = match_target_figure(
        "CE is mentioned in the discussion; voltage profiles cover several cycles.",
        axis_hints,
        profile,
    )
    assert unrelated["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert unrelated["reason"] == "CAPTION_INCLUDE_PATTERN_REQUIRED"

    legacy_profile = {
        **profile,
        "target_selection": {
            key: value for key, value in profile["target_selection"].items()
            if key != "require_caption_match"
        },
    }
    legacy = match_target_figure(
        "Voltage profiles of selected cycles", axis_hints, legacy_profile
    )
    assert legacy["status"] == "MATCHED"


def test_require_caption_match_rejects_non_boolean_values(tmp_path):
    profile = load_task_profile("example_azib_ce")
    profile["target_selection"]["require_caption_match"] = "true"
    invalid_path = tmp_path / "invalid_caption_gate.json"
    invalid_path.write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="require_caption_match must be a boolean"):
        load_task_profile(invalid_path)


def test_caption_gate_preserves_nfkc_ligature_and_efficiency_plural_recall():
    profile = load_task_profile("example_azib_ce")
    result = match_target_figure(
        "Coulombic eﬃciencies versus cycle number", {}, profile
    )
    assert result["status"] == "MATCHED"
    assert any(item["field"] == "caption_include_patterns"
               for item in result["evidence"])


@pytest.mark.parametrize(
    ("caption", "expected_status"),
    (
        ("Rate capability at different current densities", "SKIPPED_OUT_OF_PROFILE_SCOPE"),
        ("SEM morphology of the electrode", "SKIPPED_OUT_OF_PROFILE_SCOPE"),
        ("Crystal structure and XRD characterization", "SKIPPED_OUT_OF_PROFILE_SCOPE"),
        ("CE performance at different rates", "SKIPPED_OUT_OF_PROFILE_SCOPE"),
        ("CE versus cycle number", "MATCHED"),
        ("Coulombic efficiency versus cycle number", "MATCHED"),
    ),
)
def test_example_ce_profile_requires_coulombic_efficiency_or_ce_with_cycles(
    caption, expected_status,
):
    profile = load_task_profile("example_azib_ce")
    result = match_target_figure(caption, {}, profile)
    assert result["status"] == expected_status
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}
    assert slots["cycle_count"]["required"] is False


def test_example_ce_numeric_slots_use_named_value_and_unit_capture_groups():
    profile = load_task_profile("example_azib_ce")
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}
    for slot_name in (
        "cycle_count", "current_density", "areal_capacity",
        "electrolyte_concentration", "temperature", "voltage_window",
    ):
        for expression in slots[slot_name]["extraction_regexes"]:
            group_names = re.compile(expression).groupindex
            assert "value" in group_names, (slot_name, expression)
            assert "unit" in group_names, (slot_name, expression)



def test_example_ce_profile_causal_slots_are_optional_and_scoped():
    profile = load_task_profile("example_azib_ce")
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}

    assert slots["electrolyte_concentration"]["required"] is False
    assert slots["cell_configuration"]["value_type"] == "categorical"
    assert slots["cell_configuration"]["inheritance_scope"] == "figure"
    assert slots["cell_configuration"]["required"] is False
    assert slots["additive_concentration"]["value_type"] == "number"
    assert slots["additive_concentration"]["inheritance_scope"] == "panel"
    assert slots["additive_concentration"]["required"] is False
    assert slots["ambient_temperature_reported"]["value_type"] == "categorical"
    assert slots["ambient_temperature_reported"]["required"] is False

    temperature_absence = " ".join(slots["temperature"]["explicit_absent_patterns"]).casefold()
    assert "room temperature" not in temperature_absence
    assert "ambient temperature" not in temperature_absence
    assert any(
        "[+-]?" in expression
        for expression in slots["temperature"]["extraction_regexes"]
    )



def test_ce_cycle_count_patterns_capture_thousands_without_ordinal_cycle_points():
    profile = load_task_profile("example_azib_ce")
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}
    expressions = slots["cycle_count"]["extraction_regexes"]

    assert len(expressions) == 2
    assert all(r"(?P<value>\d{1,3}(?:,\d{3})+|\d+)" in item for item in expressions)
    assert all("st|nd|rd|th" not in item for item in expressions)
    assert any(
        re.search(expression, "1,000 cycles", flags=re.IGNORECASE)
        and re.search(expression, "1,000 cycles", flags=re.IGNORECASE).group("value") == "1,000"
        for expression in expressions
    )
    assert not any(
        re.search(expression, "1st cycle", flags=re.IGNORECASE)
        for expression in expressions
    )


def test_ce_temperature_patterns_reject_range_endpoints_and_parenthetical_ranges():
    profile = load_task_profile("example_azib_ce")
    temperature = next(
        slot for slot in profile["condition_slots"]
        if slot["slot_name"] == "temperature"
    )
    assert any(r"(?<![\d-])" in expression for expression in temperature["extraction_regexes"])
    assert any(
        re.search(pattern, "temperatures (45-65 °C), which can obtain the charge", re.IGNORECASE)
        for pattern in temperature["context_exclude_patterns"]
    )
    assert not any(
        re.search(expression, "45-65 °C", re.IGNORECASE)
        for expression in temperature["extraction_regexes"]
    )



def test_panel_ocr_matcher_uses_nfkc_profile_rules_and_exclusion_precedence():
    profile = load_task_profile("example_azib_ce")

    matched = match_panel_ocr_evidence(
        ["Ｃｏｕｌｏｍｂｉｃ efficiency (%)", "Cycle number"],
        profile,
    )
    assert matched["status"] == "MATCHED"
    assert matched["positive_match"] is True
    assert {
        item["field"] for item in matched["evidence"]
    }.intersection({
        "caption_include_patterns", "x_axis_patterns",
        "y_axis_patterns", "expected_units",
    })

    excluded = match_panel_ocr_evidence(
        ["Coulombic efficiency", "Cycle number", "XRD characterization"],
        profile,
    )
    assert excluded["status"] == "EXCLUDED_BY_PROFILE_PATTERN"
    assert excluded["has_positive_match"] is True
    assert excluded["positive_match"] is False
    assert excluded["excluded_evidence"]

    unrelated = match_panel_ocr_evidence(
        ["Potential (V)", "Time (s)"],
        profile,
    )
    assert unrelated["status"] == "NO_POSITIVE_OCR_MATCH"
    assert unrelated["positive_match"] is False

def test_panel_ocr_primary_target_gate_rejects_x_axis_only_sibling():
    profile = load_task_profile("example_azib_ce")
    matched = match_panel_ocr_evidence(["Cycle number"], profile)

    assert matched["status"] == "NO_PRIMARY_TARGET_MATCH"
    assert matched["reason"] == "NO_PRIMARY_TARGET_MATCH"
    assert matched["has_positive_match"] is True
    assert matched["has_primary_target_match"] is False
    assert matched["positive_match"] is False
    assert any(
        item["field"] == "x_axis_patterns" for item in matched["evidence"]
    )


def test_primary_target_flag_and_expected_y_range_validation(tmp_path):
    profile = load_task_profile("example_azib_ce")
    profile["target_selection"]["require_primary_target_match"] = "true"
    invalid_bool = tmp_path / "invalid_primary_target.json"
    invalid_bool.write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="require_primary_target_match must be a boolean"):
        load_task_profile(invalid_bool)

    profile["target_selection"]["require_primary_target_match"] = True
    profile["target_selection"]["expected_y_range"] = {"min": 10, "max": 10}
    invalid_range = tmp_path / "invalid_y_range.json"
    invalid_range.write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="min must be less than max"):
        load_task_profile(invalid_range)
