from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from PIL import Image

from scientific_figure_data import pipeline
from scientific_figure_data.exporter import (
    _branch_fragment_requires_quarantine,
    export_causal_ready_bundle,
)
from scientific_figure_data.legend_mask import _is_eligible_panel_legend_text
from scientific_figure_data.models import SeriesPoint, SeriesRecord
from scientific_figure_data.semantic_provider import (
    build_panel_semantics_prompt,
    parse_panel_semantics_payload,
)


def _record(
    series_id: str,
    points: list[tuple[float, float]],
    *,
    side: str = "LEFT",
    label: str = "Sample A",
    y_unit: str | None = "%",
    fallback: bool = False,
) -> SeriesRecord:
    x_calibration = {
        "axis": "x",
        "unit": "s",
        "slope": 1.0,
        "intercept": 0.0,
        "anchors": [{"pixel": 0.0, "value": 0.0}, {"pixel": 10.0, "value": 10.0}],
        "rmse": 0.0,
        "status": "CALIBRATED_NUMERIC",
    }
    y_calibration = {
        "axis": "y",
        "unit": y_unit,
        "slope": -1.0,
        "intercept": 100.0,
        "anchors": [{"pixel": 0.0, "value": 100.0}, {"pixel": 10.0, "value": 0.0}],
        "rmse": 0.0,
        "status": "CALIBRATED_NUMERIC",
    }
    metadata = {
        "x_calibration": x_calibration,
        "y_calibration": y_calibration,
        "color_detection": {"color_rgb": [35, 80, 190]},
        "legend_label": label,
        "legend_identity_binding": {"status": "BOUND", "entry_count": 1},
        "condition_contexts": {"PANEL": "Panel", "PANEL_OCR": ""},
        "condition_bindings": {},
    }
    if fallback:
        metadata["profile_target_side_fallback"] = True
        metadata["target_y_axis_side"] = "RIGHT"
    return SeriesRecord(
        series_id=series_id,
        paper_id="paper",
        figure_id="figure",
        panel_id="panel-a",
        technique=None,
        domain=None,
        label=label,
        x_label="Time",
        y_label=None,
        x_unit="s",
        y_unit=y_unit,
        y_axis_side=side,
        points=[
            SeriesPoint(point_index=index, x=x, y=y)
            for index, (x, y) in enumerate(points)
        ],
        metadata=metadata,
    )


def test_panel_prompt_requests_exhaustive_legend_conditions_and_axis_sides():
    prompt = build_panel_semantics_prompt([{"series_index": 0, "color_name": "blue"}])

    assert '"legend_entries":[]' not in prompt
    assert '"inline_conditions":[]' not in prompt
    assert "labels printed beside curves" in prompt
    assert "legends placed above or below" in prompt
    assert "y_axis_side" in prompt
    assert "cycle counts" in prompt
    assert "bare color name" in prompt
    assert "matched_series_index" in prompt


@pytest.mark.parametrize(
    ("side", "expected"),
    [("LEFT", "LEFT"), ("right", "RIGHT"), ("left", "LEFT"),
     ("center", None), (7, None), (None, None)],
)
def test_panel_parser_tolerates_optional_vlm_axis_side(side, expected):
    parsed = parse_panel_semantics_payload({
        "legend_entries": [{"label": "Sample A", "y_axis_side": side}],
    })

    assert parsed["legend_entries"][0]["y_axis_side"] == expected


@pytest.mark.parametrize(
    "label",
    [
        "red", "blue", "green", "yellow", "orange", "purple", "violet",
        "cyan", "magenta", "pink", "brown", "black", "white", "gray",
        "grey", "teal", "navy", "olive", "maroon", "lime", "silver", "gold",
        "Light Blue", "dark green", "BRIGHT RED", "deep purple", "pale cyan",
        "light-blue", "dark-green",
    ],
)
def test_bare_color_words_are_never_panel_legend_identities(label):
    assert not _is_eligible_panel_legend_text(label)


@pytest.mark.parametrize("label", ["Blue electrode", "Green sample A", "red-03"])
def test_printed_sample_names_containing_color_words_remain_eligible(label):
    assert _is_eligible_panel_legend_text(label)


def test_vlm_legend_identity_applies_explicit_axis_side():
    record = _record("series_01", [(0, 10), (1, 11)], side="RIGHT")
    # Exercise an unbound root; the reusable factory pre-binds records for the
    # panel-read tests so remove that state for this explicit binding case.
    record.metadata.pop("legend_label", None)
    record.metadata.pop("series_context", None)
    record.metadata.pop("legend_identity_binding", None)
    assigned = pipeline._bind_vlm_panel_legend_identities_to_records(
        [record],
        [{
            "label": "Sample A",
            "entry_kind": "SERIES_IDENTITY",
            "matched_series_index": 0,
            "y_axis_side": "LEFT",
        }],
    )

    assert assigned == 1
    # Binding records the VLM side as evidence; the resolver must compare it
    # against the still-intact side used by the physical calibration.
    assert record.y_axis_side == "RIGHT"
    assert record.metadata["vlm_panel_legend_axis_side"]["side"] == "LEFT"


def test_profile_target_axis_fallback_is_not_broadcast_when_vlm_side_is_unknown():
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Capacity curve", y_unit="%", fallback=True,
    )
    record.y_label = "CE"
    axes = {
        "left_y_title": "Capacity (mAh/g)",
        "left_y_unit": "mAh/g",
        "right_y_title": "Coulombic efficiency (%)",
        "right_y_unit": "%",
    }

    pipeline._resolve_vlm_panel_axis_sides([record], axes)

    assert record.y_axis_side == "UNASSIGNED"
    assert record.y_label is None
    assert record.y_unit is None
    assert record.metadata["dual_y_axis_side_resolution"]["status"] == (
        "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE"
    )
    assert record.metadata["y_calibration"].get("unit") is None




def test_panel_semantic_read_detects_axis_side_mismatch_before_relabeling_calibration(tmp_path):
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Sample A", y_unit="%",
    )
    record.y_label = "Coulombic efficiency"
    record.metadata.pop("legend_label", None)
    record.metadata.pop("series_context", None)
    record.metadata.pop("legend_identity_binding", None)
    original_points = [(point.x, point.y) for point in record.points]

    class Provider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {
                "legend_entries": [{
                    "label": "Capacity trace",
                    "entry_kind": "SERIES_IDENTITY",
                    "matched_series_index": 0,
                    "y_axis_side": "LEFT",
                }],
                "axes": {
                    "x_title": "Time",
                    "x_unit": "s",
                    "left_y_title": "Capacity",
                    "left_y_unit": "mAh/g",
                    "right_y_title": "Coulombic efficiency",
                    "right_y_unit": "%",
                },
                "inline_conditions": [],
            }

    image_path = tmp_path / "panel.png"
    Image.new("RGB", (64, 48), "white").save(image_path)
    provider = Provider()
    retained, result = pipeline._read_and_apply_panel_semantics(
        [record], provider, {"condition_slots": []},
        image_path, {"calls": 0}, 1, profile_selected=True,
    )

    assert provider.calls == 1
    assert result["status"] == "READ"
    assert retained == [record]
    assert record.y_axis_side == "LEFT"
    resolution = record.metadata["dual_y_axis_side_resolution"]
    assert resolution["calibration_side_mismatch"] is True
    assert resolution["calibration_side_before_resolution"] == "RIGHT"
    assert record.y_label is None
    assert record.y_unit is None
    assert record.metadata["y_calibration"].get("unit") is None
    assert record.metadata.get("y_axis_title") is None
    assert record.metadata.get("y_axis_unit") is None
    # The new LEFT-axis unit remains axis metadata only; it is not applied to
    # values that were already mapped through the RIGHT-axis calibration.
    assert record.metadata["vlm_panel_axis_titles"]["LEFT"]["unit"] == "mAh/g"
    assert [(point.x, point.y) for point in record.points] == original_points


def test_vlm_left_side_override_does_not_relabel_values_from_right_calibration():
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Capacity curve", y_unit="%", fallback=True,
    )
    record.y_label = "Coulombic efficiency"
    record.metadata["vlm_panel_legend_axis_side"] = {
        "side": "LEFT", "source": "VLM_PANEL_SEMANTIC_READER",
    }
    axes = {
        "left_y_title": "Capacity (mAh/g)",
        "left_y_unit": None,
        "right_y_title": "Coulombic efficiency (%)",
        "right_y_unit": None,
    }
    original_y = [point.y for point in record.points]

    pipeline._resolve_vlm_panel_axis_sides([record], axes)
    pipeline._backfill_vlm_panel_axis_fields([record], axes)

    assert record.y_axis_side == "LEFT"
    assert record.y_label is None
    assert record.y_unit is None
    assert record.metadata["dual_y_axis_side_resolution"]["calibration_side_mismatch"] is True
    assert record.metadata["y_calibration"].get("unit") is None
    assert [point.y for point in record.points] == original_y

    excluded = pipeline._filter_vlm_non_target_axis_records(
        [record], axes,
        {"target_selection": {
            "exclude_axis_title_patterns": ["Capacity"],
            "y_axis_title_patterns": ["Capacity"],
            "expected_units": ["mAh/g"],
        }},
    )
    assert excluded == []




def test_vlm_target_axis_title_and_unit_can_preserve_panel_against_ocr_exclusion():
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="LEFT",
        label="Sample A", y_unit="%",
    )
    record.y_label = "Average"
    record.metadata["target_y_axis_side"] = "LEFT"
    axes = {
        "left_y_title": "Capacity",
        "left_y_unit": "mAh/g",
        "right_y_title": "Potential",
        "right_y_unit": "V",
    }
    profile = {
        "target_selection": {
            "exclude_axis_title_patterns": ["Average"],
            "y_axis_title_patterns": ["Capacity"],
            "expected_units": ["mAh/g"],
        },
    }

    pipeline._backfill_vlm_panel_axis_fields([record], axes)
    kept = pipeline._filter_vlm_non_target_axis_records([record], axes, profile)

    assert kept == [record]
    assert record.metadata["panel_semantic_axis_exclusion"]["status"] == (
        "RETAINED_VLM_TARGET_EVIDENCE"
    )


def test_short_ocr_axis_residue_forces_panel_read_when_both_sides_are_calibrated(tmp_path):
    left = _record("series_left", [(0, 1), (1, 2)], side="LEFT", label="Left sample")
    right = _record("series_right", [(0, 90), (1, 92)], side="RIGHT", label="Right sample")
    left.y_label = "ffi"
    right.y_label = "Potential"
    left.metadata["condition_bindings"] = {}
    right.metadata["condition_bindings"] = {}
    image_path = tmp_path / "panel.png"
    Image.new("RGB", (64, 48), "white").save(image_path)

    class Provider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {
                "legend_entries": [],
                "axes": {
                    "x_title": "Time",
                    "x_unit": "s",
                    "left_y_title": "Capacity",
                    "left_y_unit": "mAh/g",
                    "right_y_title": "Potential",
                    "right_y_unit": "V",
                },
                "inline_conditions": [],
            }

    provider = Provider()
    _, result = pipeline._read_and_apply_panel_semantics(
        [left, right], provider, {"condition_slots": []},
        image_path, {"calls": 0}, 1, profile_selected=True,
    )

    assert provider.calls == 1
    assert result["status"] == "READ"




def test_single_right_calibrated_xy_curve_with_short_ocr_title_is_read_for_figure_match(tmp_path):
    record = _record(
        "series_right", [(0, 70), (1, 72)], side="RIGHT",
        label="Sample A", y_unit="%",
    )
    record.y_label = "ffi"
    records = [record]
    figure_level_selected = True
    # A positive figure-level match can rescue a multi-panel sibling when at
    # least one physical X+Y calibration exists; no second Y side is required.
    profile_selected_for_panel = bool(
        figure_level_selected
        and any(pipeline._has_calibrated_physical_xy(item) for item in records)
    )

    class Provider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {
                "legend_entries": [],
                "axes": {
                    "x_title": "Time",
                    "x_unit": "s",
                    "right_y_title": "Capacity",
                    "right_y_unit": "%",
                },
                "inline_conditions": [],
            }

    image_path = tmp_path / "panel.png"
    Image.new("RGB", (64, 48), "white").save(image_path)
    provider = Provider()
    _, result = pipeline._read_and_apply_panel_semantics(
        records, provider, {"condition_slots": []},
        image_path, {"calls": 0}, 1,
        profile_selected=profile_selected_for_panel,
    )

    assert profile_selected_for_panel is True
    assert record.y_axis_side == "RIGHT"
    assert provider.calls == 1
    assert result["status"] == "READ"


def test_same_named_sibling_branches_merge_in_x_order_without_new_points():
    first = _record(
        "track_branch_01", [(0, 10), (1, 11)], label="Control", y_unit="%",
    )
    second = _record(
        "track_branch_02", [(3, 12), (4, 13)], label="Control", y_unit="%",
    )
    original_points = [*first.points, *second.points]
    original_ids = {id(point) for point in original_points}

    merged = pipeline._dedupe_same_named_branch_records(
        [first, second], expected_x_range=(0, 10), expected_y_range=(0, 100),
    )

    assert len(merged) == 1
    assert [point.x for point in merged[0].points] == [0, 1, 3, 4]
    assert {id(point) for point in merged[0].points} == original_ids
    assert merged[0].metadata["branch_stitch"]["interpolated_point_count"] == 0
    assert merged[0].metadata["branch_stitch"]["merged_branch_ids"] == [
        "track_branch_01", "track_branch_02",
    ]


def test_out_of_range_duplicate_branch_is_quarantined_not_exported_as_active_series():
    main = _record(
        "unassigned_branch_01", [(0, 98.0), (1, 99.3)],
        label="(A) additive", y_unit="%",
    )
    fragment = _record(
        "unassigned_branch_02", [(2, 103.3), (3, 106.0)],
        label="(A) additive", y_unit="%",
    )

    stitched = pipeline._stitch_calibrated_branch_series(
        [main, fragment], expected_x_range=(0, 10), expected_y_range=(0, 100),
    )
    assert len(stitched) == 2
    records = pipeline._dedupe_same_named_branch_records(
        stitched, expected_x_range=(0, 10), expected_y_range=(0, 100),
    )

    assert len(records) == 2
    assert records[0] is main
    assert fragment.metadata["branch_identity_dedup"]["status"] == (
        "QUARANTINED_DUPLICATE_FRAGMENT"
    )
    assert fragment.metadata["branch_identity_dedup"]["reason"] == (
        "PHYSICAL_RANGE_OUT_OF_BOUNDS"
    )
    assert _branch_fragment_requires_quarantine({
        "trace_provenance": {"metadata": fragment.metadata},
    })

def test_overlapping_same_named_fragments_are_not_both_exported_as_active():
    main = _record(
        "track_branch_01", [(0, 10), (3, 11)], label="Control",
    )
    fragment = _record(
        "track_branch_02", [(2, 12), (4, 13)], label="Control",
    )

    records = pipeline._dedupe_same_named_branch_records(
        [main, fragment], expected_x_range=(0, 10), expected_y_range=(0, 100),
    )

    assert len(records) == 2
    assert fragment.metadata["branch_identity_dedup"]["reason"] == "X_INTERVAL_OVERLAP"
    assert _branch_fragment_requires_quarantine({
        "trace_provenance": {"metadata": fragment.metadata},
    })


def test_explicit_non_target_exclusion_still_prevents_short_ocr_axis_rescue(tmp_path):
    left = _record("series_left", [(0, 1), (1, 2)], side="LEFT", label="Left sample")
    right = _record("series_right", [(0, 90), (1, 92)], side="RIGHT", label="Right sample")
    left.y_label = "ffi"
    right.y_label = "Potential"
    image_path = tmp_path / "panel.png"
    Image.new("RGB", (64, 48), "white").save(image_path)

    class Provider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {"legend_entries": [], "axes": {}, "inline_conditions": []}

    provider = Provider()
    _, result = pipeline._read_and_apply_panel_semantics(
        [left, right], provider,
        {"condition_slots": [], "target_selection": {"exclude_axis_title_patterns": ["ffi"]}},
        image_path, {"calls": 0}, 1, profile_selected=True,
    )

    assert provider.calls == 0
    assert result["reason"] == "NO_SEMANTIC_GAP"


def _run_panel_semantics_for_axis_guard(record, tmp_path, axes, *, y_axis_side=None):
    record.metadata.pop("legend_label", None)
    record.metadata.pop("series_context", None)
    record.metadata.pop("legend_identity_binding", None)
    record.y_label = "ffi"

    legend_entry = {
        "label": "Sample A",
        "entry_kind": "SERIES_IDENTITY",
        "matched_series_index": 0,
    }
    if y_axis_side is not None:
        legend_entry["y_axis_side"] = y_axis_side

    class Provider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {
                "legend_entries": [legend_entry],
                "axes": axes,
                "inline_conditions": [],
            }

    image_path = tmp_path / "panel_axis_guard.png"
    Image.new("RGB", (64, 48), "white").save(image_path)
    provider = Provider()
    retained, result = pipeline._read_and_apply_panel_semantics(
        [record], provider, {"condition_slots": []},
        image_path, {"calls": 0}, 1, profile_selected=True,
    )
    assert provider.calls == 1
    assert result["status"] == "READ"
    assert retained == [record]
    return record


def test_single_side_calibration_is_revoked_for_distinct_dual_y_units_without_curve_side_evidence(tmp_path):
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Sample A", y_unit="%",
    )
    record.metadata["series_axis_assignment"] = {
        "status": "AMBIGUOUS_DUAL_Y_AXIS",
        "selected_side": "RIGHT",
        "available_sides": ["RIGHT"],
    }
    record.metadata["y_axis_text_color_association"] = {
        "status": "NOT_EVALUATED",
        "selected_side": None,
    }
    axes = {
        "x_title": "Time",
        "x_unit": "s",
        "left_y_title": "Capacity",
        "left_y_unit": "mAh/g",
        "right_y_title": "CE",
        "right_y_unit": "%",
    }

    _run_panel_semantics_for_axis_guard(record, tmp_path, axes)

    assert record.y_axis_side == "UNASSIGNED"
    assert record.y_unit is None
    assert record.y_label is None
    assert record.metadata["y_calibration"].get("unit") is None
    assert record.metadata.get("y_axis_title") is None
    assert record.metadata.get("y_axis_unit") is None
    resolution = record.metadata["dual_y_axis_side_resolution"]
    assert resolution == {
        "status": "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE",
        "distinct_dual_y_units_single_side_blocked": True,
        "calibration_side_mismatch": True,
        "calibration_side_before_resolution": "RIGHT",
    }
    assert record.y_unit != "%"


def test_single_y_axis_with_statistical_annotation_does_not_revoke_left_calibration(tmp_path):
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="LEFT",
        label="Sample A", y_unit="%",
    )
    record.metadata["series_axis_assignment"] = {
        "status": "ASSIGNED_TO_SINGLE_AVAILABLE_SIDE",
        "selected_side": "LEFT",
        "available_sides": ["LEFT"],
    }
    record.metadata["y_axis_text_color_association"] = {
        "status": "NOT_EVALUATED",
        "selected_side": None,
    }
    axes = {
        "x_title": "Time",
        "x_unit": "s",
        "left_y_title": "Coulombic efficiency",
        "left_y_unit": "%",
        "right_y_title": "Average 99.4%",
        "right_y_unit": None,
    }

    _run_panel_semantics_for_axis_guard(record, tmp_path, axes)

    assert record.y_axis_side == "LEFT"
    assert record.y_unit == "%"
    assert record.metadata["y_calibration"].get("unit") == "%"
    assert "dual_y_axis_side_resolution" not in record.metadata
    right_axis = record.metadata["vlm_panel_axis_titles"]["RIGHT"]
    assert right_axis["title"] is None
    assert right_axis["unit"] is None
    assert "Average 99.4%" in record.metadata["condition_contexts"]["PANEL"]


def test_raw_dual_y_axis_units_are_split_before_single_side_resolution(tmp_path):
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Sample A", y_unit="%",
    )
    record.y_label = "ffi"
    record.metadata["series_axis_assignment"] = {
        "status": "AMBIGUOUS_DUAL_Y_AXIS",
        "selected_side": "RIGHT",
        "available_sides": ["RIGHT"],
    }
    record.metadata["y_axis_text_color_association"] = {
        "status": "NOT_EVALUATED",
        "selected_side": None,
    }
    raw_axes = {
        "x_title": "Cycle number",
        "x_unit": None,
        "left_y_title": "Capacity (mAh/g)",
        "left_y_unit": None,
        "right_y_title": "CE (%)",
        "right_y_unit": None,
    }

    class Provider:
        def read_panel_semantics(self, _image_path, _summary):
            return {
                "legend_entries": [],
                "axes": raw_axes,
                "inline_conditions": [],
            }

    image_path = tmp_path / "panel_b29_stage1.png"
    Image.new("RGB", (64, 48), "white").save(image_path)
    retained, result = pipeline._read_and_apply_panel_semantics(
        [record], Provider(), {"condition_slots": []},
        image_path, {"calls": 0}, 1, profile_selected=True,
    )

    assert result["status"] == "READ"
    assert retained == [record]
    assert record.y_axis_side == "UNASSIGNED"
    assert record.y_unit is None
    assert record.metadata["y_calibration"].get("unit") is None
    resolution = record.metadata["dual_y_axis_side_resolution"]
    assert resolution["status"] == "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE"
    assert resolution["distinct_dual_y_units_single_side_blocked"] is True


def test_explicit_vlm_right_curve_side_survives_single_side_calibration_guard(tmp_path):
    record = _record(
        "series_01", [(0, 70), (1, 72)], side="RIGHT",
        label="Sample A", y_unit="%",
    )
    record.metadata["series_axis_assignment"] = {
        "status": "AMBIGUOUS_DUAL_Y_AXIS",
        "selected_side": "RIGHT",
        "available_sides": ["RIGHT"],
    }
    record.metadata["y_axis_text_color_association"] = {
        "status": "NOT_EVALUATED",
        "selected_side": None,
    }
    axes = {
        "x_title": "Time",
        "x_unit": "s",
        "left_y_title": "Capacity",
        "left_y_unit": "mAh/g",
        "right_y_title": "CE",
        "right_y_unit": "%",
    }

    _run_panel_semantics_for_axis_guard(
        record, tmp_path, axes, y_axis_side="RIGHT",
    )

    assert record.y_axis_side == "RIGHT"
    assert record.y_unit == "%"
    assert record.metadata["y_calibration"].get("unit") == "%"
    assert record.metadata["vlm_panel_legend_axis_side"]["side"] == "RIGHT"
    assert record.metadata["dual_y_axis_side_resolution"]["status"] == (
        "RESOLVED_BY_VLM_LEGEND"
    )


def _export_dual_y_readiness_panel(tmp_path: Path, series_specs: list[dict]) -> dict:
    paper_id = "B2-P10"
    figure_id = "MAIN_FIG_P0010_001"
    panel_id = "auto-02"
    points_path = (
        tmp_path / "papers" / paper_id / "series"
        / f"{figure_id}__{panel_id}" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    records = []
    contexts_by_series = {}

    with points_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "series_id", "point_index", "path_segment_index", "x_value",
            "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
            "y_mapping_status",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()

        for series_index, spec in enumerate(series_specs):
            series_id = spec["series_id"]
            records.append({
                "paper_id": paper_id,
                "figure_id": figure_id,
                "panel_id": panel_id,
                "series_id": series_id,
                "measurement_id": f"measurement-{series_id}",
                "label": spec.get("label", series_id),
                "technique": None,
                "domain": None,
                "metadata_json": json.dumps(spec.get("metadata", {})),
                "extraction_method": "TEST",
                "extraction_status": "EXTRACTED",
                "qc_status": "PASS",
                "review_state": "REVIEWED_ACCEPTED",
                "y_axis_side": spec.get("y_axis_side", "UNASSIGNED"),
                "y_unit": spec.get("y_unit"),
            })
            contexts_by_series[series_id] = {
                "PANEL": f"Reading: {series_index + 1}",
            }

            for point_index in range(5):
                writer.writerow({
                    "series_id": series_id,
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": float(point_index),
                    "x_label": "",
                    "y_value": float(series_index + 1) + point_index * 0.1,
                    "pixel_x": 40 + point_index * 3,
                    "pixel_y": 200 - point_index,
                    "y_axis_side": spec.get("y_axis_side", "UNASSIGNED"),
                    "y_mapping_status": "CALIBRATED",
                })

    class _ExportCatalog:
        def iter_query_series(self, filters, batch_size=250):
            del filters, batch_size
            yield from records

        def series_associations(self, series_id):
            del series_id
            return {
                "subject_links": [],
                "conditions": [],
                "unresolved_paper_conditions": [],
                "synthesis_processes": [],
                "measurement_links": [],
                "cross_validation": None,
            }

    result = export_causal_ready_bundle(
        _ExportCatalog(),
        tmp_path,
        tmp_path / "causal-dual-y-readiness",
        condition_slots=[{
            "name": "reading",
            "regex": r"Reading:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        }],
        contexts_by_series=contexts_by_series,
    )
    return result["bundle"]["panels"][0]


def test_export_blocks_panel_when_every_calibrated_dual_y_curve_side_is_unresolved(tmp_path):
    series_specs = [
        {
            "series_id": series_id,
            "label": label,
            "y_axis_side": "UNASSIGNED",
            "y_unit": None,
            "metadata": {
                "series_axis_assignment": {
                    "status": "ASSIGNED",
                    "selected_side": "RIGHT",
                },
                "panel_axis_title_match_reason": "RASTER_AXIS_TITLE_MATCH",
                "y_calibration": {"unit": None},
                "dual_y_axis_side_resolution": {
                    "status": "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE",
                    "distinct_dual_y_units_single_side_blocked": True,
                    "calibration_side_mismatch": True,
                    "calibration_side_before_resolution": "RIGHT",
                },
            },
        }
        for series_id, label in (
            ("series_h2o", "H2O"),
            ("series_tep_h2o", "TEP-H2O"),
            ("series_additive_a", "Additive A"),
            ("series_additive_b", "Additive B"),
        )
    ]

    panel = _export_dual_y_readiness_panel(tmp_path, series_specs)

    assert panel["series_count"] == 0
    assert panel["series"] == []
    assert len(panel["quarantined_out_of_bounds_series"]) == 4
    assert all(
        item["quarantine_reason"] == "CALIBRATION_AXIS_SIDE_MISMATCH"
        for item in panel["quarantined_out_of_bounds_series"]
    )
    assert panel["causal_readiness"] == "NOT_READY_PROFILE_PANEL_GATE"
    assert "DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED" in panel["causal_readiness_reasons"]
    assert panel["causal_readiness"] != "READY_FOR_CAUSAL_REVIEW"


def test_export_does_not_block_dual_y_panel_when_any_calibrated_curve_side_is_resolved_or_unmarked(
    tmp_path,
):
    unresolved = {
        "series_axis_assignment": {
            "status": "ASSIGNED",
            "selected_side": "RIGHT",
        },
        "panel_axis_title_match_reason": "RASTER_AXIS_TITLE_MATCH",
        "dual_y_axis_side_resolution": {
            "status": "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE",
            "calibration_side_mismatch": True,
        },
    }
    series_specs = [
        {
            "series_id": "series_unresolved_a",
            "y_axis_side": "UNASSIGNED",
            "y_unit": None,
            "metadata": unresolved,
        },
        {
            "series_id": "series_unresolved_b",
            "y_axis_side": "UNASSIGNED",
            "y_unit": None,
            "metadata": unresolved,
        },
        {
            "series_id": "series_without_resolution",
            "y_axis_side": "RIGHT",
            "y_unit": "%",
            "metadata": {
                "series_axis_assignment": {
                    "status": "ASSIGNED",
                    "selected_side": "RIGHT",
                },
            },
        },
        {
            "series_id": "series_resolved",
            "y_axis_side": "LEFT",
            "y_unit": "mAh/g",
            "metadata": {
                "dual_y_axis_side_resolution": {
                    "status": "RESOLVED_BY_VLM_LEGEND",
                    "calibration_side_mismatch": False,
                },
            },
        },
    ]

    panel = _export_dual_y_readiness_panel(tmp_path, series_specs)

    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert "DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED" not in panel["causal_readiness_reasons"]
