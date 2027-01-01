import csv
import json
from pathlib import Path

from scientific_figure_data.exporter import (
    MIN_CAUSAL_SERIES_POINTS,
    export_causal_ready_bundle,
)


class _FakeCatalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        del filters, batch_size
        yield from self.records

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


def _export_panel(
    tmp_path: Path,
    *,
    suffix: str,
    series_specs: list[dict],
    panel_text_by_series: dict[str, str],
    condition_slots: list[dict],
    extra_contexts_by_series: dict[str, dict] | None = None,
    metadata_by_series: dict[str, dict] | None = None,
    profile_id: str | None = None,
    marker_candidates: list[dict] | None = None,
) -> dict:
    paper_id = f"paper-t59-{suffix}"
    figure_id = "figure-1"
    panel_id = "panel-a"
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

        for spec in series_specs:
            series_id = spec["series_id"]
            record = {
                "paper_id": paper_id,
                "figure_id": figure_id,
                "panel_id": panel_id,
                "series_id": series_id,
                "measurement_id": f"measurement-{series_id}",
                "label": spec.get("label", series_id),
                "y_label": spec.get("y_label"),
                "y_unit": spec.get("y_unit"),
                "technique": None,
                "domain": None,
                "metadata_json": json.dumps(
                    (metadata_by_series or {}).get(series_id, {})
                ),
                "extraction_method": "TEST",
                "extraction_status": "EXTRACTED",
                "qc_status": "PASS",
                "review_state": "REVIEWED_ACCEPTED",
                "y_axis_side": "LEFT",
            }
            if not spec.get("omit_record_x_label"):
                record["x_label"] = spec.get("x_label")
            records.append(record)
            contexts_by_series[series_id] = {
                "PANEL": panel_text_by_series[series_id],
                **(extra_contexts_by_series or {}).get(series_id, {}),
            }

            for point_index in range(spec["point_count"]):
                writer.writerow({
                    "series_id": series_id,
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": float(point_index),
                    "x_label": "",
                    "y_value": spec.get("y_offset", 10.0) + point_index * 0.1,
                    "pixel_x": 40 + point_index * 3,
                    "pixel_y": 200 - point_index,
                    "y_axis_side": "LEFT",
                    "y_mapping_status": "CALIBRATED",
                })

    destination = tmp_path / f"causal-t59-{suffix}"
    if profile_id is not None or marker_candidates:
        destination.mkdir(parents=True, exist_ok=True)
    if profile_id is not None:
        (destination / "profile_prefilter_audit.json").write_text(
            json.dumps({"profile_id": profile_id}),
            encoding="utf-8",
        )
    if marker_candidates:
        persisted_candidates = []
        for candidate in marker_candidates:
            item = dict(candidate)
            item.setdefault("paper_id", paper_id)
            item.setdefault("figure_id", figure_id)
            item.setdefault("panel_id", panel_id)
            persisted_candidates.append(item)
        (destination / "digitization.json").write_text(
            json.dumps({"extra": {"marker_series_candidates": persisted_candidates}}),
            encoding="utf-8",
        )
    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        destination,
        condition_slots=condition_slots,
        contexts_by_series=contexts_by_series,
    )
    return result["bundle"]["panels"][0]


def _reported_and_optional_conflict_slots() -> list[dict]:
    return [
        {
            "name": "reported_metric",
            "regex": r"Metric A:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        },
        {
            "name": "optional_category",
            "regex": r"Configuration:\s*(?P<value>[A-Za-z0-9|+-]+)",
            "value_type": "categorical",
            "required": False,
        },
    ]


def test_zero_reported_values_with_only_optional_multi_value_conflict_fails_closed(
    tmp_path: Path,
):
    panel = _export_panel(
        tmp_path,
        suffix="zero-reported-optional-conflict",
        series_specs=[{"series_id": "series-main", "point_count": 5}],
        panel_text_by_series={
            "series-main": "Optional metric: 1.0. Optional metric: 2.0."
        },
        condition_slots=[{
            "name": "optional_metric",
            "regex": r"Optional metric:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": False,
        }],
    )

    condition = panel["series"][0]["conditions"]["rule_bound_conditions"][
        "optional_metric"
    ]
    assert condition["status"] == "CONFLICTING_EVIDENCE"
    assert panel["reported_condition_slot_count"] == 0
    assert "OPTIONAL_CONDITION_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "NO_REPORTED_CONDITIONS" in panel["causal_readiness_reasons"]
    assert panel["causal_readiness"] == "NOT_READY_UNRESOLVED_CONDITIONS"


def test_reported_condition_and_optional_multi_value_conflict_remain_ready_with_warning(
    tmp_path: Path,
):
    panel = _export_panel(
        tmp_path,
        suffix="reported-plus-optional-conflict",
        series_specs=[{"series_id": "series-main", "point_count": 5}],
        panel_text_by_series={
            "series-main": (
                "Metric A: 2.5. Configuration: Alpha. Configuration: Beta."
            )
        },
        condition_slots=_reported_and_optional_conflict_slots(),
    )

    assert panel["reported_condition_slot_count"] == 1
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert "OPTIONAL_CONDITION_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "OPTIONAL_CATEGORICAL_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "NO_REPORTED_CONDITIONS" not in panel["causal_readiness_reasons"]


def test_two_point_calibrated_series_cannot_make_panel_ready(tmp_path: Path):
    panel = _export_panel(
        tmp_path,
        suffix="two-point-only",
        series_specs=[{"series_id": "series-two-point", "point_count": 2}],
        panel_text_by_series={"series-two-point": "Metric A: 2.5."},
        condition_slots=[{
            "name": "reported_metric",
            "regex": r"Metric A:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        }],
    )

    series = panel["series"][0]
    assert series["raw_curve"]["point_count"] == 2
    assert "INSUFFICIENT_PHYSICAL_POINTS" in series["raw_curve"]["curve_sanity_flags"]
    assert panel["reported_condition_slot_count"] == 1
    assert panel["causal_readiness"] == "NOT_READY_UNCALIBRATED_CURVES"
    assert "CURVES_MISSING_OR_UNCALIBRATED" in panel["causal_readiness_reasons"]


def test_one_long_track_qualifies_while_two_point_fragments_are_isolated(
    tmp_path: Path,
):
    panel = _export_panel(
        tmp_path,
        suffix="main-track-plus-fragments",
        series_specs=[
            {"series_id": "main-track", "point_count": 100},
            {"series_id": "marker-fragment-a", "point_count": 2, "y_offset": 20.0},
            {"series_id": "marker-fragment-b", "point_count": 2, "y_offset": 30.0},
        ],
        panel_text_by_series={
            "main-track": "Metric A: 2.5.",
            "marker-fragment-a": "Metric A: 2.5.",
            "marker-fragment-b": "Metric A: 2.5.",
        },
        condition_slots=[{
            "name": "reported_metric",
            "regex": r"Metric A:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        }],
    )

    by_id = {item["series_id"]: item for item in panel["series"]}
    assert MIN_CAUSAL_SERIES_POINTS == 5
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert panel["reported_condition_slot_count"] == 3
    assert by_id["main-track"]["raw_curve"]["point_count"] == 100
    assert "INSUFFICIENT_PHYSICAL_POINTS" not in (
        by_id["main-track"]["raw_curve"]["curve_sanity_flags"]
    )
    for series_id in ("marker-fragment-a", "marker-fragment-b"):
        curve = by_id[series_id]["raw_curve"]
        assert curve["point_count"] == 2
        assert len(curve["points"]) == 2
        assert "INSUFFICIENT_PHYSICAL_POINTS" in curve["curve_sanity_flags"]


def test_exporter_passes_panel_ocr_only_as_normalized_corroboration(tmp_path: Path):
    panel = _export_panel(
        tmp_path,
        suffix="panel-ocr-exporter-corroboration",
        series_specs=[{"series_id": "series-main", "point_count": 5}],
        panel_text_by_series={"series-main": ""},
        extra_contexts_by_series={
            "series-main": {
                "PAPER": (
                    "The electrolyte concentration was 2 M or 0.2 M."
                ),
                "FIGURE": (
                    "Figure 1 compares 1 mAh cm−2 with 10 mAh cm−2."
                ),
                "PANEL_OCR": "1 mAh cm-2; OCR noise: 0.1 M.",
            },
        },
        condition_slots=[
            {
                "name": "areal_capacity",
                "regex": (
                    r"(?P<value>\d+(?:\.\d+)?)\s*"
                    r"(?P<unit>mAh\s*cm-2)"
                ),
                "required": True,
            },
            {
                "name": "electrolyte_concentration",
                "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>M)\b",
                "required": False,
            },
        ],
    )

    conditions = panel["series"][0]["conditions"]["rule_bound_conditions"]
    capacity = conditions["areal_capacity"]
    concentration = conditions["electrolyte_concentration"]

    assert capacity["status"] == "REPORTED"
    assert capacity["value"] == 1
    assert capacity["unit"] == "mAh cm-2"
    assert capacity["source_level"] == "FIGURE"
    assert capacity["corroborated_by"] == "PANEL"

    assert concentration["status"] == "CONFLICTING_EVIDENCE"
    assert concentration["value"] is None
    assert concentration["unit"] is None
    assert concentration["source_level"] == "PAPER"
    assert concentration["value"] != 0.1
    assert panel["series"][0]["raw_curve"]["point_count"] == 5
    assert panel["reported_condition_slot_count"] == 1
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"



def test_exporter_quarantines_dual_y_calibration_side_mismatch(tmp_path: Path):
    panel = _export_panel(
        tmp_path,
        suffix="dual-y-side-mismatch",
        series_specs=[{
            "series_id": "series-wrong-side",
            "point_count": 5,
            "y_unit": "%",
        }],
        panel_text_by_series={"series-wrong-side": "Metric A: 2.0"},
        condition_slots=[],
        metadata_by_series={
            "series-wrong-side": {
                "dual_y_axis_side_resolution": {
                    "calibration_side_mismatch": True,
                },
            },
        },
    )

    assert panel["series"] == []
    quarantined = panel["quarantined_out_of_bounds_series"]
    assert len(quarantined) == 1
    assert quarantined[0]["quarantine_reason"] == "CALIBRATION_AXIS_SIDE_MISMATCH"
    assert quarantined[0]["raw_curve"]["original_status"] == "AVAILABLE"
    assert quarantined[0]["raw_curve"]["status"] == (
        "QUARANTINED_UNTRUSTED_AXIS_MAPPING"
    )
    assert panel["shared_controls"] == {}
    assert panel["contrast_variables"] == {}
    assert panel["unresolved_variables"] == {}


def test_exporter_quarantines_explicitly_excluded_physical_axis(tmp_path: Path):
    panel = _export_panel(
        tmp_path,
        suffix="non-target-y-axis",
        series_specs=[{
            "series_id": "series-voltage",
            "point_count": 5,
            "y_label": "Voltage",
            "y_unit": "V",
        }],
        panel_text_by_series={"series-voltage": "Metric A: 2.0"},
        condition_slots=[],
        profile_id="example_azib_ce",
        metadata_by_series={
            "series-voltage": {
                "axis_label_evidence": {
                    "y_left_label": "Voltage (V)",
                },
            },
        },
    )

    assert panel["series"] == []
    quarantined = panel["quarantined_out_of_bounds_series"]
    assert len(quarantined) == 1
    assert quarantined[0]["quarantine_reason"] == "NON_TARGET_Y_AXIS_SERIES"
    assert panel["shared_controls"] == {}
    assert panel["contrast_variables"] == {}
    assert panel["unresolved_variables"] == {}



def _axis_range_slot() -> list[dict]:
    return [{
        "name": "cycle_count",
        "regex": r"(?!)",
        "derive_from_x_axis_max": True,
        "x_axis_patterns": [r"\\bcycle\\b"],
    }]


def test_axis_range_derivation_uses_nested_axis_label_evidence_without_catalog_x_label(
    tmp_path: Path,
):
    panel = _export_panel(
        tmp_path,
        suffix="axis-range-nested-label-evidence",
        series_specs=[{
            "series_id": "series-main",
            "point_count": 51,
            "omit_record_x_label": True,
        }],
        panel_text_by_series={"series-main": ""},
        condition_slots=_axis_range_slot(),
        metadata_by_series={
            "series-main": {
                "axis_label_evidence": {"x_label": "Cycle number"},
                "x_calibration": {"status": "CALIBRATED_NUMERIC"},
                "y_calibration": {"status": "CALIBRATED_NUMERIC"},
            },
        },
    )

    condition = panel["series"][0]["conditions"]["rule_bound_conditions"][
        "cycle_count"
    ]
    assert condition["status"] == "REPORTED"
    assert condition["value"] == 50
    assert isinstance(condition["value"], int)
    assert condition["source_level"] == "SERIES"
    assert condition["extraction_method"] == "AXIS_RANGE_DERIVED"

    bundle_path = tmp_path / "causal-t59-axis-range-nested-label-evidence" / (
        "causal_ready_bundle.json"
    )
    persisted = json.loads(bundle_path.read_text(encoding="utf-8"))
    persisted_condition = persisted["panels"][0]["series"][0]["conditions"][
        "rule_bound_conditions"
    ]["cycle_count"]
    assert persisted_condition["value"] == 50
    assert persisted_condition["extraction_method"] == "AXIS_RANGE_DERIVED"


def test_axis_range_derivation_is_also_wired_for_marker_series(tmp_path: Path):
    candidate = {
        "candidate_id": "marker-cycle-axis-range",
        "candidate_type": "RASTER_MARKER_SERIES",
        "label": "Marker sequence",
        "axis_calibration": {
            "x": {
                "status": "CALIBRATED_NUMERIC",
                "slope": 10.0,
                "intercept": 0.0,
            },
            "y": {
                "status": "CALIBRATED_NUMERIC",
                "slope": 1.0,
                "intercept": 1.0,
            },
        },
        "points": [
            {"pixel_x": float(index), "pixel_y": float(index)}
            for index in range(6)
        ],
        "metadata": {
            "panel_semantics": {
                "axis_fields": {"x_title": "Cycle index"},
            },
        },
    }
    panel = _export_panel(
        tmp_path,
        suffix="axis-range-marker-series",
        series_specs=[{"series_id": "regular-main", "point_count": 5}],
        panel_text_by_series={"regular-main": ""},
        condition_slots=_axis_range_slot(),
        marker_candidates=[candidate],
    )

    marker = next(
        item for item in panel["series"]
        if item["series_id"] == "marker:marker-cycle-axis-range"
    )
    condition = marker["conditions"]["rule_bound_conditions"]["cycle_count"]
    assert condition["status"] == "REPORTED"
    assert condition["value"] == 50
    assert isinstance(condition["value"], int)
    assert condition["source_level"] == "SERIES"
    assert condition["extraction_method"] == "AXIS_RANGE_DERIVED"
