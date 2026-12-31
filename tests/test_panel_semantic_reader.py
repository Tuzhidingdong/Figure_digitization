from collections import UserDict
from pathlib import Path

import pytest
from PIL import Image

from scientific_figure_data import pipeline
from scientific_figure_data.pipeline import _panel_was_explicitly_excluded_by_profile
from scientific_figure_data.exporter import _causal_contexts_for_series, _causal_object_name
from scientific_figure_data.legend_mask import _is_eligible_panel_legend_text
from scientific_figure_data.models import SeriesRecord
from scientific_figure_data.semantic_provider import (
    OpencodeCliSemanticProvider,
    build_panel_semantics_prompt,
    parse_panel_semantics_payload,
)


def _payload(*, legends=None, axes=None, inline=None):
    return {
        "legend_entries": legends or [],
        "axes": axes or {
            "x_title": "Time",
            "x_unit": "s",
            "left_y_title": "Efficiency",
            "left_y_unit": "%",
            "right_y_title": None,
            "right_y_unit": None,
        },
        "inline_conditions": inline or [],
    }


def _record(series_id, color, *, side="LEFT", label=None, y_unit=None, points=None):
    return SeriesRecord(
        series_id=series_id,
        paper_id="paper",
        figure_id="figure-1",
        panel_id="panel-a",
        technique=None,
        domain=None,
        label=label,
        x_label=None,
        y_label=None,
        x_unit=None,
        y_unit=y_unit,
        y_axis_side=side,
        points=list(points or []),
        metadata={
            "x_calibration": {"status": "CALIBRATED_NUMERIC"},
            "y_calibration": {"status": "CALIBRATED_NUMERIC"},
            "color_detection": {"color_rgb": list(color)},
            "legend_identity_binding": {"status": "UNBOUND", "entry_count": 0},
            "condition_contexts": {"PANEL": "Panel", "PANEL_OCR": ""},
            "condition_bindings": {"setting": {"status": "NOT_REPORTED"}},
        },
    )


def _panel_image(path: Path) -> Path:
    Image.new("RGB", (64, 48), "white").save(path, format="PNG")
    return path


def test_opencode_panel_reader_uses_one_image_call_and_strict_schema(tmp_path, monkeypatch):
    provider = OpencodeCliSemanticProvider(model="test-model")
    image_path = _panel_image(tmp_path / "panel.png")
    captured = {}

    def fake_run(prompt, *, image_path=None):
        captured["prompt"] = prompt
        captured["image_path"] = image_path
        return _payload(
            legends=[{
                "label": "Sample A",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            }],
            inline=[{"text": "Setting: 2.5 units"}],
        )

    monkeypatch.setattr(provider, "_run_prompt", fake_run)
    result = provider.read_panel_semantics(
        image_path,
        [{
            "series_index": 0,
            "color_rgb": [210, 35, 35],
            "color_name": "red",
            "line_style": "solid",
            "scatter_features": "no markers",
        }],
    )

    assert result["legend_entries"][0]["label"] == "Sample A"
    assert captured["image_path"] == image_path
    assert captured["prompt"].count("SERIES_VISUAL_SUMMARY") == 1
    assert '"series_index": 0' in captured["prompt"]
    assert '"points"' not in captured["prompt"]


def test_opencode_panel_reader_fails_closed_on_timeout(tmp_path, monkeypatch):
    provider = OpencodeCliSemanticProvider(timeout_s=0.01)
    image_path = _panel_image(tmp_path / "panel.png")

    def timeout(*args, **kwargs):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr(provider, "_run_prompt", timeout)
    assert provider.read_panel_semantics(image_path, [{"series_index": 0}]) is None
    assert provider.last_panel_error_status == "FAILED"
    assert provider.last_panel_error_type == "TimeoutError"

    def invalid_response(*args, **kwargs):
        response = _payload()
        response["points"] = [[1, 2]]
        return response

    monkeypatch.setattr(provider, "_run_prompt", invalid_response)
    assert provider.read_panel_semantics(image_path, [{"series_index": 0}]) is None
    assert provider.last_panel_error_status == "INVALID_RESPONSE"
    assert provider.last_panel_error_type == "ValueError"

    def timed_out_with_partial_json(*args, **kwargs):
        provider._last_run_timed_out = True
        return _payload()

    monkeypatch.setattr(provider, "_run_prompt", timed_out_with_partial_json)
    assert provider.read_panel_semantics(image_path, [{"series_index": 0}]) is None


def test_panel_response_rejects_coordinate_keys_and_unknown_schema_fields():
    forbidden = _payload()
    forbidden["points"] = [[1, 2]]
    with pytest.raises(ValueError, match="numeric payload"):
        parse_panel_semantics_payload(forbidden)

    extra = _payload()
    extra["curve_values"] = [1, 2]
    with pytest.raises(ValueError, match="exactly"):
        parse_panel_semantics_payload(extra)


def test_panel_response_accepts_optional_matched_index_and_normal_axis_fields():
    response = _payload(legends=[{
        "label": "Sample A",
        "color_description": "blue",
        "marker_or_style": "solid line",
        "entry_kind": "SERIES_IDENTITY",
        "matched_series_index": 0,
    }])
    parsed = parse_panel_semantics_payload(response)
    assert parsed["legend_entries"][0]["matched_series_index"] == 0
    assert parsed["axes"]["x_title"] == "Time"
    assert parsed["axes"]["x_unit"] == "s"
    assert parsed["axes"]["left_y_title"] == "Efficiency"

    for invalid_index in (-1, True, "0", 0.5):
        response["legend_entries"][0]["matched_series_index"] = invalid_index
        parsed = parse_panel_semantics_payload(response)
        assert "matched_series_index" not in parsed["legend_entries"][0]

    response["legend_entries"][0]["entry_kind"] = "INLINE_ANNOTATION"
    response["legend_entries"][0]["matched_series_index"] = 0
    parsed = parse_panel_semantics_payload(response)
    assert parsed["legend_entries"][0]["entry_kind"] == "INLINE_ANNOTATION"
    assert "matched_series_index" not in parsed["legend_entries"][0]


def test_panel_response_normalizes_null_optional_legend_fields():
    for entry_kind in ("SERIES_IDENTITY", "INLINE_ANNOTATION", "STATISTICAL_SUMMARY"):
        response = _payload(legends=[{
            "label": "Observed entry",
            "color_description": None,
            "marker_or_style": None,
            "entry_kind": entry_kind,
            "matched_series_index": None,
        }])

        parsed_entry = parse_panel_semantics_payload(response)["legend_entries"][0]
        assert parsed_entry["color_description"] == ""
        assert parsed_entry["marker_or_style"] == ""
        assert "matched_series_index" not in parsed_entry


def test_vlm_legend_binding_is_one_to_one_and_branches_inherit_parent_identity():
    parent = _record("series_A", (210, 35, 35))
    branch_1 = _record("series_A_branch_01", (210, 35, 35), points=[object(), object()])
    branch_2 = _record("series_A_branch_02", (210, 35, 35), points=[object()])
    blue = _record("series_B", (35, 80, 190))

    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [parent, branch_1, branch_2, blue],
        [
            {
                "label": "Red sample",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Blue sample",
                "color_description": "blue",
                "marker_or_style": "hollow circle",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Inline note",
                "color_description": "green",
                "marker_or_style": "text",
                "entry_kind": "INLINE_ANNOTATION",
            },
            {
                "label": "Average",
                "color_description": "orange",
                "marker_or_style": "text",
                "entry_kind": "STATISTICAL_SUMMARY",
            },
        ],
    )

    assert assigned == 2
    assert parent.metadata["legend_label"] == "Red sample"
    assert branch_1.metadata["legend_label"] == "Red sample"
    assert branch_2.metadata["legend_label"] == "Red sample"
    assert blue.metadata["legend_label"] == "Blue sample"
    assert parent.metadata["legend_identity_binding"]["source"] == "VLM_PANEL_SEMANTIC_READER"
    assert branch_1.metadata["legend_identity_binding"]["inherited_from"] == "series_A"


def test_vlm_matched_series_index_takes_priority_and_branch_identity_is_shared():
    parent = _record("series_A", (210, 35, 35))
    branch = _record("series_A_branch_01", (210, 35, 35), points=[object()])
    gray = _record("series_B", (132, 132, 132))

    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [parent, branch, gray],
        [
            {
                "label": "Index-selected A",
                "color_description": "blue",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
                "matched_series_index": 1,
            },
            {
                "label": "Duplicate index must not bind",
                "color_description": "red",
                "marker_or_style": "dashed line",
                "entry_kind": "SERIES_IDENTITY",
                "matched_series_index": 0,
            },
            {
                "label": "Gray fallback",
                "color_description": "neutral gray",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
        ],
    )

    assert assigned == 2
    assert parent.metadata["legend_label"] == "Index-selected A"
    assert branch.metadata["legend_label"] == "Index-selected A"
    assert gray.metadata["legend_label"] == "Gray fallback"
    assert parent.metadata["legend_identity_binding"]["match_method"] == "MATCHED_SERIES_INDEX"
    assert gray.metadata["legend_identity_binding"]["match_method"] == "COLOR_TOLERANCE_FALLBACK"


def test_vlm_colour_fallback_accepts_hsv_hue_angles_and_achromatic_tolerance():
    blue = _record("series_blue", (34, 94, 202))
    gray = _record("series_gray", (136, 136, 136))
    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [blue, gray],
        [
            {
                "label": "Blue sample",
                "color_description": "HSV hue 220 degrees",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Gray sample",
                "color_description": "neutral grey",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
        ],
    )
    assert assigned == 2
    assert blue.metadata["legend_label"] == "Blue sample"
    assert gray.metadata["legend_label"] == "Gray sample"


def test_panel_reader_backfills_side_unit_and_injects_inline_conditions(tmp_path, monkeypatch):
    record = _record("series_A", (210, 35, 35))
    record.metadata["condition_bindings"] = {"setting": {"status": "NOT_REPORTED"}}
    profile = {
        "condition_slots": [{
            "slot_name": "setting",
            "regex": r"Setting\s*:\s*(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>units)",
            "inheritance_scope": "panel",
        }],
        "target_selection": {"panel_exclude_y_axis_patterns": []},
    }
    provider = type("Provider", (), {})()
    provider.read_panel_semantics = lambda image_path, summary: _payload(
        legends=[{
            "label": "Sample A",
            "color_description": "red",
            "marker_or_style": "solid line",
            "entry_kind": "SERIES_IDENTITY",
        }],
        axes={
            "x_title": "Time",
            "x_unit": "s",
            "left_y_title": "Efficiency",
            "left_y_unit": "%",
            "right_y_title": None,
            "right_y_unit": None,
        },
        inline=[{"text": "Setting: 2.5 units"}],
    )
    monkeypatch.setattr(pipeline, "_has_calibrated_physical_xy", lambda _record: True)

    records, result = pipeline._read_and_apply_panel_semantics(
        [record], provider, profile, _panel_image(tmp_path / "panel.png"),
        {"calls": 0}, 30, profile_selected=True,
    )

    assert result["status"] == "READ"
    assert record.label == "Sample A"
    assert record.y_unit == "%"
    assert record.y_label == "Efficiency"
    contexts = record.metadata["condition_contexts"]
    assert "Setting: 2.5 units" in contexts["PANEL_OCR"]
    assert "Setting: 2.5 units" in contexts["PANEL"]
    assert record.metadata["condition_bindings"]["setting"]["status"] == "REPORTED"
    assert record.metadata["condition_bindings"]["setting"]["value"] == 2.5
    assert record.metadata["condition_bindings"]["setting"]["unit"] == "units"
    assert records == [record]


def test_panel_reader_reapplies_profile_exclusions_per_y_axis_side(tmp_path, monkeypatch):
    left = _record("left-series", (210, 35, 35), side="LEFT")
    right = _record("right-series", (35, 80, 190), side="RIGHT")
    profile = {
        "condition_slots": [],
        "target_selection": {
            "panel_exclude_y_axis_patterns": [r"mAh\s*g", r"°", r"2\s*θ"],
        },
    }
    provider = type("Provider", (), {})()
    provider.read_panel_semantics = lambda image_path, summary: _payload(
        legends=[
            {
                "label": "Left sample",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Right sample",
                "color_description": "blue",
                "marker_or_style": "dashed line",
                "entry_kind": "SERIES_IDENTITY",
            },
        ],
        axes={
            "x_title": "Time",
            "x_unit": "s",
            "left_y_title": "Efficiency",
            "left_y_unit": "%",
            "right_y_title": "Capacity",
            "right_y_unit": "mAh g-1",
        },
    )
    monkeypatch.setattr(pipeline, "_has_calibrated_physical_xy", lambda _record: True)

    kept, result = pipeline._read_and_apply_panel_semantics(
        [left, right], provider, profile, _panel_image(tmp_path / "dual.png"),
        {"calls": 0}, 30, profile_selected=True,
    )

    assert result["status"] == "READ"
    assert kept == [left]
    assert left.y_unit == "%"
    assert right.metadata["panel_semantic_axis_exclusion"]["status"] == "EXCLUDED_BY_PROFILE_PATTERN"


def test_panel_reader_timeout_and_forbidden_payload_preserve_cv_records(tmp_path, monkeypatch):
    record = _record("series_A", (210, 35, 35))
    profile = {"condition_slots": [], "target_selection": {}}
    image_path = _panel_image(tmp_path / "panel.png")
    monkeypatch.setattr(pipeline, "_has_calibrated_physical_xy", lambda _record: True)

    failing = type("Provider", (), {})()
    def raise_timeout(_image, _summary):
        raise TimeoutError("offline mock")
    failing.read_panel_semantics = raise_timeout

    calls = {"calls": 0}
    kept, outcome = pipeline._read_and_apply_panel_semantics(
        [record], failing, profile, image_path, calls, 30, profile_selected=True,
    )
    assert kept == [record]
    assert calls["calls"] == 1
    assert outcome["status"] == "FAILED"
    assert outcome["reason"] == "PANEL_READER_FAILURE"
    assert outcome["error_type"] == "TimeoutError"
    assert isinstance(outcome["elapsed_s"], float)
    assert record.metadata["panel_semantics"]["status"] == "FAILED"
    assert record.metadata["panel_semantics"]["reason"] == "PANEL_READER_FAILURE"
    assert record.metadata["panel_semantics"]["error_type"] == "TimeoutError"
    assert record.label is None
    assert record.y_unit is None

    forbidden = type("Provider", (), {})()
    def with_points(_image, _summary):
        response = _payload()
        response["points"] = [[0, 1]]
        return response
    forbidden.read_panel_semantics = with_points

    kept, outcome = pipeline._read_and_apply_panel_semantics(
        [record], forbidden, profile, image_path, {"calls": 0}, 30,
        profile_selected=True,
    )
    assert kept == [record]
    assert outcome["status"] == "INVALID_RESPONSE"
    assert outcome["reason"] == "PANEL_READER_INVALID_RESPONSE"
    assert record.metadata["panel_semantics"]["status"] == "INVALID_RESPONSE"
    assert record.metadata["panel_semantics"]["error_type"] == "ValueError"
    assert record.label is None
    assert record.y_unit is None


@pytest.mark.parametrize(
    "panel",
    [
        {"status": "SKIPPED_NON_TARGET_SIBLING_PANEL"},
        {"profile_filter_status": "SKIPPED_NON_TARGET_SIBLING_PANEL"},
        {"profile_layout_decision": "REJECTED_BY_TASK_PROFILE"},
    ],
)
def test_prior_explicit_profile_rejection_blocks_panel_reader(panel):
    assert _panel_was_explicitly_excluded_by_profile(panel) is True


def test_missing_or_retained_profile_status_does_not_imply_rejection():
    assert _panel_was_explicitly_excluded_by_profile({}) is False
    assert _panel_was_explicitly_excluded_by_profile(
        {"profile_filter_status": "RETAINED_PROFILE_OCR_MATCH"}
    ) is False


def test_panel_reader_respects_profile_gate_and_budget(tmp_path, monkeypatch):
    record = _record("series_A", (210, 35, 35))
    provider = type("Provider", (), {})()
    calls = []
    provider.read_panel_semantics = lambda image, summary: calls.append(image) or _payload()
    monkeypatch.setattr(pipeline, "_has_calibrated_physical_xy", lambda _record: True)
    image_path = _panel_image(tmp_path / "panel.png")
    profile = {"condition_slots": [], "target_selection": {}}

    _, skipped = pipeline._read_and_apply_panel_semantics(
        [record], provider, profile, image_path, {"calls": 0}, 30,
        profile_selected=False,
    )
    assert skipped["status"] == "SKIPPED"
    assert skipped["reason"] == "NO_ELIGIBLE_PANEL"
    assert isinstance(skipped["elapsed_s"], float)
    assert record.metadata["panel_semantics"]["status"] == "SKIPPED"
    assert record.metadata["panel_semantics"]["reason"] == "NO_ELIGIBLE_PANEL"
    assert isinstance(record.metadata["panel_semantics"]["elapsed_s"], float)
    assert calls == []

    _, exhausted = pipeline._read_and_apply_panel_semantics(
        [record], provider, profile, image_path, {"calls": 30}, 30,
        profile_selected=True,
    )
    assert exhausted["reason"] == "PANEL_CALL_BUDGET_EXHAUSTED"
    assert calls == []


def test_exporter_preserves_panel_wide_legend_names_for_rule_binding():
    contexts = _causal_contexts_for_series(
        {"series_id": "series_02", "label": None},
        {
            "condition_contexts": {
                "PANEL": "Cell configuration: AS-IHF/Zn",
                "PANEL_LEGEND": ["AS-IHF/Zn", "Other sample"],
                "SERIES": "Other sample",
            }
        },
        None,
    )
    assert contexts["PANEL_LEGEND"] == "AS-IHF/Zn\nOther sample"


@pytest.mark.parametrize("value", ["series_01", "series-02", "marker:dot-01", "marker-overlap-03"])
def test_causal_object_name_clears_synthetic_placeholders(value):
    assert _causal_object_name(value) is None


@pytest.mark.parametrize(
    "value", ["Zn/Cu", "Zn//Zn", "Sample-A", "Black carbon", "Series 1"]
)
def test_causal_object_name_preserves_real_legend_names(value):
    assert _causal_object_name(value) == value



def test_panel_prompt_avoids_empty_array_schema_examples_and_copyable_placeholders():
    prompt = build_panel_semantics_prompt([{"series_index": 0}])
    assert '"legend_entries":[]' not in prompt
    assert '"inline_conditions":[]' not in prompt
    assert "labels printed beside curves" in prompt
    assert "legends placed above or below" in prompt
    assert "y_axis_side" in prompt
    assert "cycle counts" in prompt
    for placeholder in (
        "verbatim legend text",
        "exact printed text",
        "visible colour name",
        "visible line or marker appearance",
    ):
        assert placeholder not in prompt.casefold()


def test_panel_parser_drops_prompt_placeholders_from_all_text_fields():
    parsed = parse_panel_semantics_payload(_payload(
        legends=[
            {
                "label": "verbatim legend text",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Sample A",
                "color_description": "visible colour name",
                "marker_or_style": "visible line or marker appearance",
                "entry_kind": "SERIES_IDENTITY",
            },
        ],
        axes={
            "x_title": "exact printed text",
            "x_unit": None,
            "left_y_title": "Efficiency",
            "left_y_unit": "%",
            "right_y_title": None,
            "right_y_unit": None,
        },
        inline=[
            {"text": "exact printed text"},
            {"text": "Current density 1.0 mA cm⁻²"},
        ],
    ))

    assert [item["label"] for item in parsed["legend_entries"]] == ["Sample A"]
    assert parsed["legend_entries"][0]["color_description"] == ""
    assert parsed["legend_entries"][0]["marker_or_style"] == ""
    assert parsed["axes"]["x_title"] is None
    assert parsed["inline_conditions"] == [
        {"text": "Current density 1.0 mA cm⁻²"}
    ]


def test_vlm_legend_binding_rejects_average_statistical_summary():
    record = _record("series_A", (210, 35, 35))
    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [record],
        [{
            "label": "Average 99%",
            "color_description": "red",
            "marker_or_style": "solid line",
            "entry_kind": "SERIES_IDENTITY",
            "matched_series_index": 0,
        }],
    )

    assert assigned == 0
    assert "legend_label" not in record.metadata


@pytest.mark.parametrize(
    ("axis_title", "expected_title"),
    [
        ("Efficiency (%)", "Efficiency"),
        ("Efficiency /%", "Efficiency"),
    ],
)
def test_vlm_axis_title_extracts_embedded_percent_unit(axis_title, expected_title):
    record = _record("series_A", (210, 35, 35))
    axes = {
        "x_title": None,
        "x_unit": None,
        "left_y_title": axis_title,
        "left_y_unit": None,
        "right_y_title": None,
        "right_y_unit": None,
    }

    pipeline._backfill_vlm_panel_axis_fields([record], axes)

    assert record.y_label == expected_title
    assert record.y_unit == "%"
    assert axes["left_y_title"] == expected_title
    assert axes["left_y_unit"] == "%"


def test_vlm_numeric_axis_expressions_become_panel_condition_context():
    left = _record("series_left", (210, 35, 35), side="LEFT")
    left.y_label = "Efficiency"
    right = _record("series_right", (35, 80, 190), side="RIGHT")
    right.y_label = "Potential"
    axes = {
        "x_title": None,
        "x_unit": None,
        "left_y_title": "Efficiency",
        "left_y_unit": "1.0 mA cm⁻²",
        "right_y_title": "Current density at 3 mA cm⁻² for 3 mAh cm⁻²",
        "right_y_unit": None,
    }

    pipeline._backfill_vlm_panel_axis_fields([left, right], axes)

    assert left.y_label == "Efficiency"
    assert left.y_unit is None
    assert right.y_label == "Potential"
    assert right.y_unit is None
    assert axes["left_y_unit"] is None
    assert axes["right_y_title"] is None
    for record in (left, right):
        contexts = record.metadata["condition_contexts"]
        assert "1.0 mA cm⁻²" in contexts["PANEL_OCR"]
        assert "Current density at 3 mA cm⁻² for 3 mAh cm⁻²" in contexts["PANEL"]


    task_profile = {
        "condition_slots": [{
            "slot_name": "reported_setting",
            "inheritance_scope": "panel",
            "extraction_regexes": [r"(?P<value>1\.0)\s*(?P<unit>mA)"],
        }],
    }
    bindings, pending = pipeline._prepare_semantic_condition_bindings(
        left, task_profile, left.metadata["condition_contexts"],
    )
    assert bindings["reported_setting"]["status"] == "REPORTED"
    assert float(bindings["reported_setting"]["value"]) == pytest.approx(1.0)
    assert "reported_setting" not in pending


def test_vlm_axis_exclusion_preserves_deterministic_target_axis_records():
    record = _record("series_A", (210, 35, 35), side="LEFT")
    record.y_label = "Coulombic Efficiency"
    record.y_unit = "%"
    record.metadata["target_y_axis_side"] = "LEFT"
    task_profile = {
        "target_selection": {
            "exclude_axis_title_patterns": ["Average"],
            "y_axis_patterns": ["Coulombic\\s+Efficiency"],
            "expected_units": ["%"],
        },
    }
    axes = {
        "left_y_title": "Average 99%",
        "left_y_unit": "mA cm⁻²",
    }
    pipeline._backfill_vlm_panel_axis_fields([record], axes)
    filtered = pipeline._filter_vlm_non_target_axis_records(
        [record], axes, task_profile,
    )

    assert filtered == [record]
    assert (
        record.metadata["panel_semantic_axis_exclusion"]["status"]
        == "RETAINED_DETERMINISTIC_TARGET_EVIDENCE"
    )



def test_panel_parser_tolerates_lightweight_vlm_structural_variants():
    parsed = parse_panel_semantics_payload({
        "legend_entries": [
            {"label": "Sample A"},
            None,
            {"label": ""},
            {"label": "verbatim legend text"},
            {"label": "Malformed kind", "entry_kind": {"kind": "invalid"}},
            {
                "label": "Sample B",
                "entry_kind": "SERIES_IDENTITY",
                "matched_series_index": "0",
            },
            {
                "label": "Annotation",
                "entry_kind": "INLINE_ANNOTATION",
                "matched_series_index": 0,
            },
        ],
        "axes": {"x_title": "Time", "left_y_unit": 7},
        "inline_conditions": [
            "1 mA cm⁻²",
            "",
            "exact printed text",
            {"text": "2 mAh cm⁻²"},
            17,
            {"text": ""},
            {"text": "visible colour name"},
            {"text": "ignored extra field", "extra": True},
        ],
    })

    assert [item["label"] for item in parsed["legend_entries"]] == [
        "Sample A", "Sample B", "Annotation"
    ]
    assert parsed["legend_entries"][0]["entry_kind"] == "SERIES_IDENTITY"
    assert parsed["legend_entries"][0]["color_description"] == ""
    assert parsed["legend_entries"][0]["marker_or_style"] == ""
    assert "matched_series_index" not in parsed["legend_entries"][1]
    assert "matched_series_index" not in parsed["legend_entries"][2]
    assert parsed["axes"] == {
        "x_title": "Time",
        "x_unit": None,
        "left_y_title": None,
        "left_y_unit": None,
        "right_y_title": None,
        "right_y_unit": None,
    }
    assert parsed["inline_conditions"] == [
        {"text": "1 mA cm⁻²"},
        {"text": "2 mAh cm⁻²"},
    ]


def test_panel_parser_defaults_missing_sections_to_empty_and_null_values():
    assert parse_panel_semantics_payload({}) == {
        "legend_entries": [],
        "axes": {
            "x_title": None,
            "x_unit": None,
            "left_y_title": None,
            "left_y_unit": None,
            "right_y_title": None,
            "right_y_unit": None,
        },
        "inline_conditions": [],
    }


def test_vlm_legend_binding_uses_unique_remaining_curve_and_identity():
    bound = _record("series_A", (210, 35, 35))
    remaining = _record("series_B", (35, 80, 190))
    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [bound, remaining],
        [
            {
                "label": "Already bound red",
                "entry_kind": "SERIES_IDENTITY",
                "matched_series_index": 0,
            },
            {
                "label": "Only remaining blue",
                "entry_kind": "SERIES_IDENTITY",
                "color_description": "unrecognized colour",
            },
        ],
    )

    assert assigned == 2
    assert bound.metadata["legend_label"] == "Already bound red"
    assert remaining.metadata["legend_label"] == "Only remaining blue"
    assert (
        remaining.metadata["legend_identity_binding"]["binding_method"]
        == "UNIQUE_RESIDUAL"
    )


def test_vlm_legend_binding_does_not_guess_when_two_curves_remain():
    first = _record("series_A", (210, 35, 35))
    second = _record("series_B", (35, 80, 190))
    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [first, second],
        [{
            "label": "One unassigned identity",
            "entry_kind": "SERIES_IDENTITY",
            "color_description": "unrecognized colour",
        }],
    )

    assert assigned == 0
    assert "legend_label" not in first.metadata
    assert "legend_label" not in second.metadata


@pytest.mark.parametrize("value", ["10 min", "5 min", "30 s", "2 h", "1.5 hr", "100 ms"])
def test_pure_duration_labels_are_not_eligible_panel_legends(value):
    assert not _is_eligible_panel_legend_text(value)


@pytest.mark.parametrize("value", ["Zn-10 min", "Cu@5min"])
def test_sample_names_containing_duration_text_remain_eligible_panel_legends(value):
    assert _is_eligible_panel_legend_text(value)



def test_panel_response_requires_a_dict_at_the_top_level():
    with pytest.raises(ValueError, match="must be an object"):
        parse_panel_semantics_payload(UserDict({}))
