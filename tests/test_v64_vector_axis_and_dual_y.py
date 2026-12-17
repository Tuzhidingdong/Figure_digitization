from __future__ import annotations

from pathlib import Path

import pytest

from scientific_figure_data.profiles import (
    load_task_profile,
    match_panel_ocr_evidence,
    match_target_figure,
    validate_task_profile,
)
from scientific_figure_data.vector_axis_scan import (
    scan_pdf_page_vector_axes,
    scan_pdf_vector_axes_by_page,
)


def _profile(
    *,
    title_patterns=None,
    y_patterns=None,
    excluded_y_patterns=None,
    caption_excluded=None,
    allow_override=True,
    require_caption=False,
):
    selection = {
        "caption_include_patterns": [r"(?i)target\s+caption"],
        "caption_exclude_patterns": caption_excluded or [],
        "x_axis_patterns": [],
        "y_axis_patterns": y_patterns or [],
        "panel_exclude_y_axis_patterns": excluded_y_patterns or [],
        "require_caption_match": require_caption,
        "allow_axis_title_override": allow_override,
    }
    if title_patterns is not None:
        selection["y_axis_title_patterns"] = title_patterns
    return {
        "profile_id": "generic-side-profile",
        "version": "1",
        "target_selection": selection,
        "chart_morphology": {
            "continuous_line": True,
            "marker_line": True,
            "scatter": True,
            "dual_y_allowed": True,
        },
        "condition_slots": [],
    }


def _assert_empty_scan(result):
    assert result["y_left"] == []
    assert result["y_right"] == []
    assert result["y_center"] == []
    assert result["all_lines"] == []
    assert result["rotated_count"] == 0


def test_vector_scan_uses_figure_region_and_keeps_rotated_side_labels(tmp_path):
    fitz = pytest.importorskip("fitz")
    pdf_path = tmp_path / "vector-axes.pdf"

    document = fitz.open()
    page = document.new_page(width=600, height=450)
    page.draw_rect(fitz.Rect(180, 120, 420, 330), color=(0, 0, 0), width=1)
    page.insert_text((8, 34), "Selectivity (%) appears in ordinary body text", fontsize=10)
    page.insert_text((196, 230), "Left axis metric", fontsize=10)
    page.insert_text((405, 270), "Right axis metric", fontsize=10, rotate=90)
    document.save(pdf_path)
    document.close()

    result = scan_pdf_page_vector_axes(pdf_path, 1, margin_pt=24.0)

    assert any("Left axis metric" in item for item in result["y_left"])
    assert any("Right axis metric" in item for item in result["y_right"])
    assert result["rotated_count"] >= 1
    assert all("Selectivity (%)" not in item["text"] for item in result["all_lines"])
    assert result["region_bbox"] is not None

    by_page = scan_pdf_vector_axes_by_page(pdf_path)
    assert set(by_page) == {1}
    assert by_page[1]["rotated_count"] >= 1


def test_vector_scan_fails_closed_for_missing_or_corrupt_pdf(tmp_path):
    missing = tmp_path / "missing.pdf"
    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"not a PDF document")

    _assert_empty_scan(scan_pdf_page_vector_axes(missing, 1))
    _assert_empty_scan(scan_pdf_page_vector_axes(corrupt, 1))
    assert scan_pdf_vector_axes_by_page(missing) == {}
    assert scan_pdf_vector_axes_by_page(corrupt) == {}


def test_vector_scan_does_not_scan_body_text_without_figure_geometry(tmp_path):
    fitz = pytest.importorskip("fitz")
    pdf_path = tmp_path / "text-only.pdf"

    document = fitz.open()
    page = document.new_page(width=500, height=500)
    page.draw_rect(fitz.Rect(0, 0, 500, 500), color=(0, 0, 0), width=1)
    page.insert_text((40, 70), "Selectivity (%)", fontsize=12)
    document.save(pdf_path)
    document.close()

    result = scan_pdf_page_vector_axes(pdf_path, 1)
    _assert_empty_scan(result)
    assert result["region_bbox"] is None


def test_sided_y_match_ignores_excluded_opposite_axis_and_caption_exclusion():
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        excluded_y_patterns=[r"(?i)\bTOF\s*\(\s*s-1\s*\)"],
        caption_excluded=[r"(?i)\bSEM\b"],
    )

    result = match_target_figure(
        "SEM overview",
        {"y_left": "TOF (s-1)", "y_right": "Selectivity (%)"},
        profile,
    )

    assert result["status"] == "MATCHED"
    assert result["target_y_axis_side"] == "RIGHT"
    assert result["reason"] == "AXIS_TITLE_SIDE_MATCH"


@pytest.mark.parametrize(
    ("axis_hints", "expected_side"),
    [
        ({"y_left": "Selectivity (%)"}, "LEFT"),
        (
            {"y_left": "Selectivity (%)", "y_right": "Selectivity (%)"},
            "BOTH",
        ),
    ],
)
def test_sided_y_match_reports_left_and_both_sides(axis_hints, expected_side):
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
    )
    result = match_target_figure("Unrelated overview", axis_hints, profile)
    assert result["status"] == "MATCHED"
    assert result["target_y_axis_side"] == expected_side


@pytest.mark.parametrize("label", ["%", "95%", "wt%"])
def test_bare_percent_values_do_not_match_explicit_axis_title_patterns(label):
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
    )
    result = match_target_figure("Unrelated overview", {"y_left": label}, profile)
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["target_y_axis_side"] is None


def test_axis_title_override_defaults_to_false_and_preserves_strict_exclusion():
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        caption_excluded=[r"(?i)\bSEM\b"],
        allow_override=False,
    )
    # Omit the optional field to verify its implicit default is False.
    profile["target_selection"].pop("allow_axis_title_override")
    result = match_target_figure(
        "SEM overview",
        {"y_right": "Selectivity (%)"},
        profile,
    )
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"
    assert result["target_y_axis_side"] == "RIGHT"


def test_vector_axis_source_is_identified_in_override_reason():
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        caption_excluded=[r"(?i)\bSEM\b"],
    )
    result = match_target_figure(
        "SEM overview",
        {"vector_y_right": ["Selectivity (%)"]},
        profile,
    )
    assert result["status"] == "MATCHED"
    assert result["reason"] == "VECTOR_AXIS_TITLE_MATCH"
    assert result["target_y_axis_side"] == "RIGHT"


def test_axis_title_override_bypasses_required_caption_match_gate():
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        caption_excluded=[r"(?i)\bSEM\b"],
        require_caption=True,
    )
    result = match_target_figure(
        "SEM overview",
        {"vector_y_right": "Selectivity (%)"},
        profile,
    )
    assert result["status"] == "MATCHED"
    assert result["reason"] == "VECTOR_AXIS_TITLE_MATCH"
    assert result["target_y_axis_side"] == "RIGHT"


@pytest.mark.parametrize("allow_override", [False, None])
def test_required_caption_gate_still_rejects_without_axis_override(allow_override):
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        caption_excluded=[r"(?i)\bSEM\b"],
        allow_override=allow_override is not None and allow_override,
        require_caption=True,
    )
    if allow_override is None:
        profile["target_selection"].pop("allow_axis_title_override")
    result = match_target_figure(
        "SEM overview",
        {"vector_y_right": "Selectivity (%)"},
        profile,
    )
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"


def test_example_azib_ce_profile_vector_axis_overrides_missing_caption_match():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs"
        / "profiles"
        / "example_azib_ce.yaml"
    )
    profile = load_task_profile(profile_path)
    assert profile["target_selection"]["require_caption_match"] is True
    assert profile["target_selection"]["allow_axis_title_override"] is True

    result = match_target_figure(
        "SEM surface morphology",
        {"vector_y_right": ["Coulombic efficiency (%)"]},
        profile,
    )

    assert result["status"] == "MATCHED"
    assert result["reason"] == "VECTOR_AXIS_TITLE_MATCH"
    assert result["target_y_axis_side"] == "RIGHT"


@pytest.mark.parametrize(
    ("axis_key", "expected_side"),
    [
        ("vector_y_left", "LEFT"),
        ("vector_y_right", "RIGHT"),
        ("y_left", "LEFT"),
        ("y_right", "RIGHT"),
    ],
)
def test_sided_axis_lines_match_independently_of_excluded_neighbor_lines(
    axis_key, expected_side
):
    target_pattern = r"(?i)coulombic\s+efficiency"
    profile = _profile(
        title_patterns=[target_pattern],
        y_patterns=[target_pattern],
        excluded_y_patterns=[r"(?i)\bvoltage\b"],
    )
    result = match_target_figure(
        "Unrelated figure caption",
        {axis_key: ["Voltage (V)", "Coulombic efficiency (%)"]},
        profile,
    )

    assert result["status"] == "MATCHED"
    assert result["target_y_axis_side"] == expected_side
    assert result["y_axis_side_evidence"][expected_side]["valid"] is True


def test_sided_axis_line_is_rejected_when_same_line_has_target_and_exclusion():
    target_pattern = r"(?i)coulombic\s+efficiency"
    profile = _profile(
        title_patterns=[target_pattern],
        y_patterns=[target_pattern],
        excluded_y_patterns=[r"(?i)\bvoltage\b"],
    )
    result = match_target_figure(
        "Unrelated figure caption",
        {"y_right": "Voltage (V) / Coulombic efficiency (%)"},
        profile,
    )

    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["target_y_axis_side"] is None
    assert result["y_axis_side_evidence"]["RIGHT"]["valid"] is False


def test_panel_ocr_sided_text_does_not_get_vetoed_by_other_side_exclusion():
    profile = _profile(
        title_patterns=None,
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        excluded_y_patterns=[r"(?i)\bTOF\s*\(\s*s-1\s*\)"],
    )
    result = match_panel_ocr_evidence(
        {"caption": "", "x_label": "Time"},
        profile,
        sided_y_texts={
            "LEFT": ["TOF (s-1)"],
            "RIGHT": ["Selectivity (%)"],
        },
    )

    assert result["status"] == "MATCHED"
    assert result["target_y_axis_side"] == "RIGHT"
    assert result["excluded"] is False


def test_panel_ocr_still_rejects_when_all_sides_are_excluded_or_unmatched():
    profile = _profile(
        title_patterns=None,
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        excluded_y_patterns=[r"(?i)\bTOF\s*\(\s*s-1\s*\)"],
    )
    result = match_panel_ocr_evidence(
        {"caption": "", "x_label": "Time"},
        profile,
        sided_y_texts={
            "LEFT": ["TOF (s-1)"],
            "RIGHT": ["Intensity (a.u.)"],
        },
    )
    assert result["status"] == "EXCLUDED_BY_PROFILE_PATTERN"
    assert result["excluded"] is True
    assert result["target_y_axis_side"] is None


def test_new_profile_fields_are_optional_and_type_checked():
    base = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[],
    )
    assert validate_task_profile(base) is base

    invalid_boolean = {
        **base,
        "target_selection": {
            **base["target_selection"],
            "allow_axis_title_override": "yes",
        },
    }
    with pytest.raises(ValueError, match="allow_axis_title_override"):
        validate_task_profile(invalid_boolean)

    invalid_patterns = {
        **base,
        "target_selection": {
            **base["target_selection"],
            "y_axis_title_patterns": ["["],
        },
    }
    with pytest.raises(ValueError, match="y_axis_title_patterns"):
        validate_task_profile(invalid_patterns)


def test_generic_profile_rules_work_for_distinct_measurement_domains():
    profile = _profile(
        title_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        y_patterns=[r"(?i)\bSelectivity\s*\(\s*%\s*\)"],
        excluded_y_patterns=[r"(?i)\bTOF\s*\(\s*s-1\s*\)"],
    )

    catalytic = match_target_figure(
        "Rate-dependent response",
        {"y_left": "TOF (s-1)", "y_right": "Selectivity (%)"},
        profile,
    )
    spectral = match_target_figure(
        "Signal response",
        {"y_left": "Absorbance (a.u.)", "y_right": "Selectivity (%)"},
        profile,
    )

    assert catalytic["target_y_axis_side"] == "RIGHT"
    assert spectral["target_y_axis_side"] == "RIGHT"
    assert catalytic["status"] == spectral["status"] == "MATCHED"



def test_legacy_matcher_return_shape_is_unchanged_without_sided_inputs():
    profile = {
        "profile_id": "legacy-profile",
        "target_selection": {
            "caption_include_patterns": [r"(?i)target\s+caption"],
            "caption_exclude_patterns": [],
            "x_axis_patterns": [],
            "y_axis_patterns": [r"(?i)signal"],
            "expected_units": [],
        },
    }
    result = match_target_figure("Target caption", {"y_label": "Signal"}, profile)
    assert result["status"] == "MATCHED"
    assert "target_y_axis_side" not in result
