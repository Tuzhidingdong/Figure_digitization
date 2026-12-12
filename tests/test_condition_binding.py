import csv
import json
import re
import warnings
from pathlib import Path

from scientific_figure_data.condition_binding import (
    bind_conditions,
    extract_panel_caption_clause,
    extract_profile_matched_caption_clauses,
)
from scientific_figure_data.exporter import (
    _curve_sanity_flags,
    _read_causal_curve,
    export_causal_ready_bundle,
)
from scientific_figure_data.pipeline import _attach_legend_ocr_context
from scientific_figure_data.profiles import load_task_profile


def test_four_level_inheritance_and_lower_level_override():
    slots = [
        {
            "name": "temperature",
            "regex": (
                r"Temperature\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>°C|K)"
            ),
        },
        {
            "name": "pressure",
            "regex": (
                r"Pressure\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>bar|kPa)"
            ),
        },
    ]
    contexts = {
        "PAPER": "Temperature: 300 K. Pressure: 1 bar.",
        "FIGURE": "Temperature: 310 K.",
        "PANEL": "Temperature: 25 °C.",
        "SERIES": "Series Alpha.",
    }

    bound = bind_conditions(slots, contexts)

    temperature = bound["temperature"]
    assert temperature["status"] == "REPORTED"
    assert temperature["value"] == 25
    assert temperature["unit"] == "°C"
    assert temperature["source_level"] == "PANEL"
    assert temperature["source_span"]["text"] == "Temperature: 25 °C"
    assert temperature["extraction_method"] == "RULE_EXTRACTED"

    pressure = bound["pressure"]
    assert pressure["value"] == 1
    assert pressure["unit"] == "bar"
    assert pressure["source_level"] == "PAPER"
    assert pressure["source_span"]["text"] == "Pressure: 1 bar"


def test_explicit_absent_not_reported_and_conflicting_evidence_are_distinct():
    slots = [
        {
            "name": "additive",
            "regex": r"Additive\s*[:=]\s*(?P<value>[A-Za-z0-9-]+)",
            "explicit_absent_patterns": [
                r"\bno additive\b",
                r"\badditive-free\b",
            ],
        },
        {
            "name": "potential",
            "regex": (
                r"Potential\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>V)"
            ),
        },
        {
            "name": "stirring_speed",
            "regex": r"Stirring\s*[:=]\s*(?P<value>\d+)\s*(?P<unit>rpm)",
        },
    ]
    contexts = {
        "PAPER": "Additive: A. Potential: 0.2 V.",
        "FIGURE": "",
        "PANEL": (
            "No additive. Potential: 0.4 V and Potential: 0.6 V."
        ),
        "SERIES": "",
    }

    bound = bind_conditions(slots, contexts)

    absent = bound["additive"]
    assert absent["status"] == "EXPLICIT_ABSENT"
    assert absent["value"] is None
    assert absent["source_level"] == "PANEL"
    assert absent["source_span"]["text"] == "No additive"

    conflict = bound["potential"]
    assert conflict["status"] == "CONFLICTING_EVIDENCE"
    assert conflict["value"] is None
    assert conflict["source_level"] == "PANEL"
    assert len(conflict["conflicting_evidence"]) == 2
    assert [item["text"] for item in conflict["conflicting_evidence"]] == [
        "Potential: 0.4 V",
        "Potential: 0.6 V",
    ]
    assert all(item["level"] == "PANEL" for item in conflict["conflicting_evidence"])

    missing = bound["stirring_speed"]
    assert missing["status"] == "NOT_REPORTED"
    assert missing["value"] is None
    assert missing["source_level"] is None
    assert missing["source_span"] is None
    assert missing["extraction_method"] == "RULE_EXTRACTED"


def test_explicit_absence_at_lower_level_overrides_inherited_numeric_value():
    slots = [{
        "name": "promoter",
        "regex": r"Promoter\s*[:=]\s*(?P<value>[A-Za-z0-9-]+)",
        "explicit_absent_patterns": [r"\bpromoter-free\b"],
    }]
    bound = bind_conditions(
        slots,
        {
            "PAPER": "Promoter: P1.",
            "FIGURE": "",
            "PANEL": "Promoter-free condition.",
            "SERIES": "",
        },
    )["promoter"]

    assert bound["status"] == "EXPLICIT_ABSENT"
    assert bound["source_level"] == "PANEL"


def test_independent_slot_schemas_cover_unrelated_domains_without_hardcoding():
    electrochemical_slots = [
        {
            "name": "current_density",
            "regex": (
                r"Current density\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>mA\s*cm-2)"
            ),
        },
        {
            "name": "electrolyte",
            "regex": r"Electrolyte\s*[:=]\s*(?P<value>[A-Za-z0-9.-]+)",
        },
    ]
    catalytic_slots = [
        {
            "name": "reaction_temperature",
            "regex": (
                r"Reaction temperature\s*[:=]\s*(?P<value>\d+)\s*"
                r"(?P<unit>°C)"
            ),
        },
        {
            "name": "solution_ph",
            "regex": r"Solution pH\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)",
        },
    ]

    electrochemical = bind_conditions(
        electrochemical_slots,
        {"PAPER": "Current density: 10 mA cm-2; Electrolyte: KOH"},
    )
    catalytic = bind_conditions(
        catalytic_slots,
        {"FIGURE": "Reaction temperature: 80 °C; Solution pH: 9.5"},
    )

    assert electrochemical["current_density"]["value"] == 10
    assert electrochemical["current_density"]["unit"] == "mA cm-2"
    assert electrochemical["electrolyte"]["value"] == "KOH"
    assert catalytic["reaction_temperature"]["value"] == 80
    assert catalytic["reaction_temperature"]["unit"] == "°C"
    assert catalytic["solution_ph"]["value"] == 9.5
    assert set(electrochemical) == {"current_density", "electrolyte"}
    assert set(catalytic) == {"reaction_temperature", "solution_ph"}


class _FakeCatalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        del filters, batch_size
        yield from self.records

    def series_associations(self, series_id):
        return {
            "subject_links": [{
                "entity_id": f"object:{series_id}",
                "canonical_name": f"Object {series_id}",
                "entity_type": "SAMPLE",
                "domain": None,
                "aliases_json": "[]",
                "role_in_series": "TARGET",
                "link_status": "ASSIGNED_WITH_EVIDENCE",
                "identity_scope": "PAPER",
                "evidence_json": "{}",
            }],
            "conditions": [],
            "unresolved_paper_conditions": [],
            "synthesis_processes": [],
            "measurement_links": [],
            "cross_validation": None,
        }




def _export_readiness_test_panel(
    tmp_path: Path,
    *,
    panel_text: str,
    condition_slots: list[dict],
    suffix: str,
) -> dict:
    paper_id = f"paper-readiness-{suffix}"
    figure_id = "figure-1"
    panel_id = "panel-a"
    series_id = f"series-readiness-{suffix}"
    record = {
        "paper_id": paper_id,
        "figure_id": figure_id,
        "panel_id": panel_id,
        "series_id": series_id,
        "measurement_id": f"measurement-{series_id}",
        "label": "Test series",
        "technique": None,
        "domain": None,
        "metadata_json": "{}",
        "extraction_method": "TEST",
        "extraction_status": "EXTRACTED",
        "qc_status": "PASS",
        "review_state": "REVIEWED_ACCEPTED",
        "y_axis_side": "LEFT",
    }
    points_path = (
        tmp_path / "papers" / paper_id / "series"
        / f"{figure_id}__{panel_id}" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "path_segment_index", "x_value",
                "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
                "y_mapping_status",
            ],
        )
        writer.writeheader()
        for point_index in range(5):
            x_value = float(point_index)
            y_value = 94.69 + point_index * 1.1
            writer.writerow({
                "series_id": series_id,
                "point_index": point_index,
                "path_segment_index": 0,
                "x_value": x_value,
                "x_label": "",
                "y_value": y_value,
                "pixel_x": 40 + point_index * 100,
                "pixel_y": 200 - point_index * 20,
                "y_axis_side": "LEFT",
                "y_mapping_status": "CALIBRATED",
            })

    result = export_causal_ready_bundle(
        _FakeCatalog([record]),
        tmp_path,
        tmp_path / f"causal-readiness-{suffix}",
        condition_slots=condition_slots,
        contexts_by_series={series_id: {"PANEL": panel_text}},
    )
    return result["bundle"]["panels"][0]


def test_optional_categorical_conflict_warns_without_blocking_causal_readiness(
    tmp_path: Path,
):
    slots = [
        {
            "name": "metric_a",
            "regex": r"Metric A:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        },
        {
            "name": "metric_b",
            "regex": r"Metric B:\s*(?P<value>\d+(?:\.\d+)?)",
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
    panel = _export_readiness_test_panel(
        tmp_path,
        panel_text=(
            "Metric A: 2.5. Metric B: 1.0. "
            "Configuration: Zn||Cu. Configuration: Zn-P||Cu."
        ),
        condition_slots=slots,
        suffix="optional-categorical-conflict",
    )

    conditions = panel["series"][0]["conditions"]["rule_bound_conditions"]
    assert conditions["metric_a"]["status"] == "REPORTED"
    assert conditions["metric_b"]["status"] == "REPORTED"
    assert conditions["optional_category"]["status"] == "CONFLICTING_EVIDENCE"
    assert conditions["optional_category"]["value"] is None
    assert [item["text"] for item in conditions["optional_category"]["conflicting_evidence"]] == [
        "Configuration: Zn||Cu",
        "Configuration: Zn-P||Cu",
    ]
    optional_category_unresolved = panel["unresolved_variables"]["optional_category"]["by_series"][
        "series-readiness-optional-categorical-conflict"
    ]
    assert optional_category_unresolved == conditions["optional_category"]
    assert panel["series"][0]["raw_curve"]["point_count"] == 5
    assert panel["series"][0]["raw_curve"]["curve_sanity_flags"] == []
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert "OPTIONAL_CONDITION_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "OPTIONAL_CATEGORICAL_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "CONFLICTING_CONDITION_EVIDENCE" not in panel["causal_readiness_reasons"]


def test_optional_numeric_conflict_warns_without_blocking_causal_readiness(tmp_path: Path):
    slots = [
        {
            "name": "reported_metric",
            "regex": r"Metric A:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        },
        {
            "name": "optional_numeric",
            "regex": r"Optional metric:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": False,
        },
    ]
    panel = _export_readiness_test_panel(
        tmp_path,
        panel_text=(
            "Metric A: 2.5. Optional metric: 1.0. Optional metric: 2.0."
        ),
        condition_slots=slots,
        suffix="optional-numeric-conflict",
    )

    conditions = panel["series"][0]["conditions"]["rule_bound_conditions"]
    assert conditions["reported_metric"]["status"] == "REPORTED"
    assert conditions["optional_numeric"]["status"] == "CONFLICTING_EVIDENCE"
    assert conditions["optional_numeric"]["value"] is None
    assert [item["text"] for item in conditions["optional_numeric"]["conflicting_evidence"]] == [
        "Optional metric: 1.0",
        "Optional metric: 2.0",
    ]
    optional_numeric_unresolved = panel["unresolved_variables"]["optional_numeric"]["by_series"][
        "series-readiness-optional-numeric-conflict"
    ]
    assert optional_numeric_unresolved == conditions["optional_numeric"]
    assert panel["series"][0]["raw_curve"]["point_count"] == 5
    assert panel["series"][0]["raw_curve"]["curve_sanity_flags"] == []
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert "OPTIONAL_CONDITION_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "CONFLICTING_CONDITION_EVIDENCE" not in panel["causal_readiness_reasons"]


def test_optional_multi_value_only_slot_counts_as_condition_evidence(
    tmp_path: Path,
):
    slots = [
        {
            "name": "optional_metric",
            "regex": r"Optional metric:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": False,
        },
    ]
    panel = _export_readiness_test_panel(
        tmp_path,
        panel_text="Optional metric: 1.0. Optional metric: 2.0.",
        condition_slots=slots,
        suffix="optional-multivalue-only-evidence",
    )

    condition = panel["series"][0]["conditions"]["rule_bound_conditions"][
        "optional_metric"
    ]
    assert condition["status"] == "CONFLICTING_EVIDENCE"
    assert panel["series"][0]["raw_curve"]["point_count"] == 5
    assert panel["reported_condition_slot_count"] == 0
    assert panel["causal_readiness"] == "NOT_READY_UNRESOLVED_CONDITIONS"
    assert "OPTIONAL_CONDITION_MULTI_VALUE" in panel["causal_readiness_warnings"]
    assert "NO_REPORTED_CONDITIONS" in panel["causal_readiness_reasons"]


def test_all_not_reported_condition_slots_still_fail_closed(tmp_path: Path):
    slots = [
        {
            "name": "required_metric",
            "regex": r"Required metric:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": True,
        },
        {
            "name": "optional_metric",
            "regex": r"Optional metric:\s*(?P<value>\d+(?:\.\d+)?)",
            "value_type": "number",
            "required": False,
        },
    ]
    panel = _export_readiness_test_panel(
        tmp_path,
        panel_text="No condition values are reported.",
        condition_slots=slots,
        suffix="all-condition-slots-not-reported",
    )

    conditions = panel["series"][0]["conditions"]["rule_bound_conditions"]
    assert all(
        condition["status"] == "NOT_REPORTED"
        for condition in conditions.values()
    )
    assert panel["reported_condition_slot_count"] == 0
    assert panel["causal_readiness"] == "NOT_READY_UNRESOLVED_CONDITIONS"
    assert "NO_REPORTED_CONDITIONS" in panel["causal_readiness_reasons"]


def test_required_and_unspecified_numeric_conflicts_remain_fail_closed(tmp_path: Path):
    cases = [
        (
            "explicit-required",
            {
                "name": "required_metric",
                "regex": r"Required metric:\s*(?P<value>\d+(?:\.\d+)?)",
                "value_type": "number",
                "required": True,
            },
            "Required metric",
        ),
        (
            "default-required",
            {
                "name": "default_metric",
                "regex": r"Default metric:\s*(?P<value>\d+(?:\.\d+)?)",
                "value_type": "number",
            },
            "Default metric",
        ),
    ]
    for suffix, slot, label in cases:
        panel = _export_readiness_test_panel(
            tmp_path,
            panel_text=f"{label}: 1.0. {label}: 2.0.",
            condition_slots=[slot],
            suffix=suffix,
        )
        condition = panel["series"][0]["conditions"]["rule_bound_conditions"][slot["name"]]
        assert condition["status"] == "CONFLICTING_EVIDENCE"
        assert len(condition["conflicting_evidence"]) == 2
        unresolved = panel["unresolved_variables"][slot["name"]]["by_series"][
            f"series-readiness-{suffix}"
        ]
        assert unresolved == condition
        assert panel["causal_readiness"] == "NOT_READY_UNRESOLVED_CONDITIONS"
        assert "CONFLICTING_CONDITION_EVIDENCE" in panel["causal_readiness_reasons"]


def test_azib_additive_concentration_keeps_mM_case_sensitive():
    profile = load_task_profile("example_azib_ce")
    additive_slot = next(
        slot for slot in profile["condition_slots"]
        if slot["slot_name"] == "additive_concentration"
    )

    for millimetre_text in ("1 mm", "12 mm"):
        assert not any(
            re.search(pattern, millimetre_text, re.IGNORECASE)
            for pattern in additive_slot["unit_patterns"]
        )
        assert not any(
            re.search(pattern, millimetre_text, re.IGNORECASE)
            for pattern in additive_slot["extraction_regexes"]
        )

    assert any(
        re.search(pattern, "12.5 mM", re.IGNORECASE)
        for pattern in additive_slot["unit_patterns"]
    )
    assert any(
        re.search(pattern, "12.5 mM", re.IGNORECASE)
        for pattern in additive_slot["extraction_regexes"]
    )
    millimetre_only = bind_conditions(
        [additive_slot], {"PANEL": "Thickness values were 1 mm and 12 mm."}
    )["additive_concentration"]
    assert millimetre_only["status"] == "NOT_REPORTED"

    reported = bind_conditions(
        [additive_slot], {"PANEL": "Additive concentration: 12.5 mM."}
    )["additive_concentration"]
    assert reported["status"] == "REPORTED"
    assert reported["value"] == 12.5
    assert reported["unit"] == "mM"



def test_four_series_export_shared_controls_contrasts_and_original_curve_references(
    tmp_path: Path,
):
    records = [
        {
            "paper_id": "paper-1",
            "figure_id": "figure-2",
            "panel_id": "panel-a",
            "series_id": f"series-{index}",
            "measurement_id": f"measurement-{index}",
            "label": f"Series {index}",
            "technique": "test-technique",
            "domain": "synthetic-test-domain",
            "metadata_json": "{}",
            "extraction_method": "VECTOR_PATH",
            "extraction_status": "EXTRACTED",
            "qc_status": "PASS",
            "review_state": "REVIEWED_ACCEPTED",
            "y_axis_side": "LEFT",
        }
        for index in range(1, 5)
    ]
    contexts_by_series = {
        "series-1": {
            "PAPER": "Temperature: 25 °C; Electrolyte: 0.1 M",
            "SERIES": "No catalyst",
        },
        "series-2": {
            "PAPER": "Temperature: 25 °C; Electrolyte: 0.1 M",
            "SERIES": "Catalyst loading: 1 wt%",
        },
        "series-3": {
            "PAPER": "Temperature: 25 °C; Electrolyte: 0.1 M",
            "SERIES": "Catalyst loading: 2 wt%",
        },
        "series-4": {
            "PAPER": "Temperature: 25 °C; Electrolyte: 0.1 M",
            "SERIES": "Catalyst loading: 3 wt%",
        },
    }
    slots = [
        {
            "name": "temperature",
            "regex": r"Temperature\s*[:=]\s*(?P<value>\d+)\s*(?P<unit>°C)",
        },
        {
            "name": "electrolyte",
            "regex": (
                r"Electrolyte\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>M)"
            ),
        },
        {
            "name": "catalyst_loading",
            "regex": (
                r"Catalyst loading\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>wt%)"
            ),
            "explicit_absent_patterns": [r"\bno catalyst\b"],
        },
    ]

    points_path = (
        tmp_path / "papers" / "paper-1" / "series"
        / "figure-2__panel-a" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "path_segment_index", "x_value",
                "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
                "y_mapping_status",
            ],
        )
        writer.writeheader()
        for index in range(1, 5):
            for point_index in range(5):
                writer.writerow({
                    "series_id": f"series-{index}",
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": point_index * 0.5,
                    "x_label": "",
                    "y_value": index + point_index * 0.25,
                    "pixel_x": 10 + point_index,
                    "pixel_y": 100 - index - point_index,
                    "y_axis_side": "LEFT",
                    "y_mapping_status": "CALIBRATED",
                })

    destination = tmp_path / "causal-export"
    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        destination,
        condition_slots=slots,
        contexts_by_series=contexts_by_series,
    )

    bundle_path = destination / "causal_ready_bundle.json"
    assert bundle_path.is_file()
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert result["panel_count"] == 1
    assert result["series_count"] == 4
    assert result["point_count"] == 20
    assert bundle["llm_vlm_dependency"] is False

    panel = bundle["panels"][0]
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert panel["causal_readiness_reasons"] == []
    assert panel["reported_condition_slot_count"] > 0
    assert panel["series_count"] == 4
    assert len({
        item["panel_contrast_group_id"] for item in panel["series"]
    }) == 1
    assert panel["panel_contrast_group_id"].startswith("pcg-")
    assert panel["shared_controls"]["temperature"]["value"] == 25
    assert panel["shared_controls"]["electrolyte"]["value"] == 0.1
    assert (
        panel["contrast_variables"]["catalyst_loading"]["comparison_status"]
        == "CONFIRMED_DIFFERENCE"
    )
    assert len(
        panel["contrast_variables"]["catalyst_loading"]["by_series"]
    ) == 4

    first_series = panel["series"][0]
    assert first_series["data_object"]["object_name"] == "Series 1"
    assert first_series["data_object"]["subject_links"][0]["canonical_name"] == (
        "Object series-1"
    )
    assert first_series["conditions"]["rule_bound_conditions"][
        "catalyst_loading"
    ]["status"] == "EXPLICIT_ABSENT"
    curve = first_series["raw_curve"]
    assert curve["status"] == "AVAILABLE"
    assert curve["point_count"] == 5
    assert curve["points"][0]["x"] == 0
    assert curve["points"][0]["y"] == 1
    assert curve["points"][0]["pixel_xy"] == [10, 99]
    assert curve["points"][0]["source_reference"]["csv_row"] == 2
    assert curve["source_file"].endswith("figure-2__panel-a/panel_series.csv")
    assert "derived metrics" in curve["point_semantics"].lower()



def test_figure_panel_caption_and_nfkc_normalization_keep_contextual_values():
    figure_caption = (
        "Figure 5. (a) The test was run at 5 mA·cm−2 and 1 mAh·cm−2. "
        "(b) The comparison was run at 20 mA·cm−2 and 2 mAh·cm−2."
    )
    panel_clause = extract_panel_caption_clause(figure_caption, "panel-a")
    assert "5 mA cm-2" in panel_clause
    assert "1 mAh cm-2" in panel_clause
    assert "20 mA" not in panel_clause

    slots = [
        {
            "name": "current_density",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mA\s*cm-2)",
            "inheritance_scope": "panel",
        },
        {
            "name": "areal_capacity",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mAh\s*cm-2)",
            "inheritance_scope": "panel",
        },
        {
            "name": "measurement_temperature",
            "regex": (
                r"(?:dried|annealed|measured)\s+at\s*"
                r"(?P<value>-?\d+(?:\.\d+)?)\s*(?P<unit>°C)"
            ),
            "inheritance_scope": "paper",
        },
    ]
    bound = bind_conditions(
        slots,
        {
            "PAPER": (
                "The precursor was dried at 60 °C and annealed at 80 °C. "
                "The tests in Fig. 5a were measured at -10 °C."
            ),
            "FIGURE": figure_caption,
            "PANEL": (
                panel_clause
                + "\nAxis OCR: current density 5 mA cm−2; areal capacity 1 mAh cm−2."
            ),
            "SERIES": "Control sample",
            "FIGURE_ID": "F5",
        },
    )

    assert bound["current_density"]["value"] == 5
    assert bound["current_density"]["unit"] == "mA cm-2"
    assert bound["current_density"]["source_level"] == "PANEL"
    assert bound["areal_capacity"]["value"] == 1
    assert bound["areal_capacity"]["unit"] == "mAh cm-2"
    assert bound["areal_capacity"]["source_level"] == "PANEL"
    temperature = bound["measurement_temperature"]
    assert temperature["status"] == "REPORTED"
    assert temperature["value"] == -10
    assert temperature["source_level"] == "PAPER"
    assert "measured at -10 °C" in temperature["source_span"]["text"]



def test_profile_matched_caption_subclauses_require_one_non_excluded_match():
    caption = (
        "Figure 4. a) Target metric at 5 mA cm-2. "
        "b) Other test at 1 mA cm-2."
    )
    selection = {
        "caption_include_patterns": [r"\bTarget metric\b"],
        "caption_exclude_patterns": [r"\bExcluded\b"],
        "x_axis_patterns": [],
        "y_axis_patterns": [],
        "expected_units": [],
    }
    assert extract_profile_matched_caption_clauses(caption, selection) == (
        "Target metric at 5 mA cm-2"
    )

    excluded_target = (
        "Figure 4. a) Target metric excluded at 5 mA cm-2. "
        "b) Other test at 1 mA cm-2."
    )
    assert extract_profile_matched_caption_clauses(
        excluded_target, selection,
    ) == ""

    ambiguous = (
        "Figure 4. a) Target metric at 5 mA cm-2. "
        "b) Target metric at 1 mA cm-2."
    )
    assert extract_profile_matched_caption_clauses(ambiguous, selection) == ""
    assert extract_profile_matched_caption_clauses(
        "Figure 4. a) Unrelated signal at 5 mA cm-2.", selection,
    ) == ""


def test_paper_context_anchor_and_exclude_patterns_are_generic():
    slot = {
        "name": "temperature",
        "regex": r"(?P<value>\d+)\s*°C",
        "inheritance_scope": "paper",
        "context_anchor_patterns": [r"\btest(?:ing)?\b"],
        "context_exclude_patterns": [r"\bprecursor\b"],
    }
    bound = bind_conditions(
        [slot],
        {
            "PAPER": (
                "The precursor batch was dried at 60 °C and annealed at 80 °C. "
                "The testing protocol used 25 °C."
            ),
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
        },
    )["temperature"]

    assert bound["status"] == "REPORTED"
    assert bound["value"] == 25
    assert bound["source_level"] == "PAPER"
    assert bound["source_span"]["text"] == "25 °C"


def test_specific_context_value_wins_over_conflicting_paper_evidence():
    bound = bind_conditions(
        [{
            "name": "temperature",
            "regex": r"Temperature\s*[:=]\s*(?P<value>\d+)\s*(?P<unit>°C)",
        }],
        {
            "PAPER": "Temperature: 60 °C. Temperature: 80 °C.",
            "FIGURE": "Temperature: 25 °C.",
            "PANEL": "",
            "SERIES": "",
        },
    )["temperature"]

    assert bound["status"] == "REPORTED"
    assert bound["value"] == 25
    assert bound["source_level"] == "FIGURE"


class _SeriesContextRecord:
    def __init__(self, series_id, label):
        self.series_id = series_id
        self.label = label
        self.metadata = {
            "condition_contexts": {
                "PAPER": "",
                "FIGURE": "",
                "PANEL": "",
                "SERIES": label,
                "FIGURE_ID": "F1",
            }
        }


def test_legend_ocr_rows_feed_series_context_and_contrast_variables(tmp_path: Path):
    extracted = [
        _SeriesContextRecord("series-control", "Series 1"),
        _SeriesContextRecord("series-treatment", "Series 2"),
    ]
    _attach_legend_ocr_context(
        extracted,
        [
            {"text": "Control sample", "confidence": 0.98},
            {"text": "Treatment sample", "confidence": 0.97},
        ],
    )
    assert "Control sample" in extracted[0].metadata["condition_contexts"]["SERIES"]
    assert "Treatment sample" not in extracted[0].metadata["condition_contexts"]["SERIES"]
    assert "Treatment sample" in extracted[1].metadata["condition_contexts"]["SERIES"]

    records = [
        {
            "paper_id": "paper-legend",
            "figure_id": "figure-1",
            "panel_id": "panel-a",
            "series_id": item.series_id,
            "measurement_id": f"measurement-{index}",
            "label": item.label,
            "technique": None,
            "domain": None,
            "metadata_json": json.dumps(item.metadata),
            "extraction_method": "TEST",
            "extraction_status": "EXTRACTED",
            "qc_status": "PASS",
            "review_state": "REVIEWED_ACCEPTED",
            "y_axis_side": "LEFT",
        }
        for index, item in enumerate(extracted, 1)
    ]
    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        tmp_path / "causal-legend",
        condition_slots=[{
            "name": "sample_group",
            "regex": r"(?P<value>Control|Treatment)\s+sample",
            "inheritance_scope": "series",
        }],
    )
    panel = result["bundle"]["panels"][0]
    assert (
        panel["contrast_variables"]["sample_group"]["comparison_status"]
        == "CONFIRMED_DIFFERENCE"
    )
    assert len(panel["contrast_variables"]["sample_group"]["by_series"]) == 2


def test_no_extracted_trace_is_distinct_from_missing_canonical_points_file(
    tmp_path: Path,
):
    record = {
        "paper_id": "paper-status",
        "figure_id": "figure-1",
        "panel_id": "panel-a",
        "series_id": "series-target",
    }
    points_path = (
        tmp_path / "papers" / "paper-status" / "series"
        / "figure-1__panel-a" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    points_path.write_text(
        "series_id,point_index,x_value,x_label,y_value,pixel_x,pixel_y\n"
        "series-other,0,0,,1,10,20\n",
        encoding="utf-8",
    )

    points, source_file, status = _read_causal_curve(tmp_path, record)
    assert points == []
    assert source_file.endswith("figure-1__panel-a/panel_series.csv")
    assert status == "NO_EXTRACTED_TRACE"

    points_path.unlink()
    points, source_file, status = _read_causal_curve(tmp_path, record)
    assert points == []
    assert source_file.endswith("figure-1__panel-a/panel_series.csv")
    assert status == "CANONICAL_POINTS_FILE_MISSING"



def test_nfkc_ligatures_and_unparenthesized_panel_caption_form():
    caption = (
        "Figure 6: a) Eﬃciency was recorded at 5 mA·cm−2; "
        "b) Eﬃciency was recorded at 10 mA·cm−2."
    )
    clause = extract_panel_caption_clause(caption, "a")
    assert "Efficiency" in clause
    assert "5 mA cm-2" in clause
    assert "10 mA" not in clause

    bound = bind_conditions(
        [{
            "name": "current_density",
            "regex": r"(?P<value>\d+)\s*(?P<unit>mA\s*cm-2)",
            "inheritance_scope": "panel",
        }],
        {"PANEL": clause},
    )["current_density"]
    assert bound["value"] == 5
    assert bound["source_level"] == "PANEL"


def test_inheritance_scope_ceiling_still_allows_owning_figure_caption():
    slots = [
        {
            "name": "current_density",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mA\s*cm-2)",
            "inheritance_scope": "panel",
        },
        {
            "name": "areal_capacity",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mAh\s*cm-2)",
            "inheritance_scope": "panel",
        },
        {
            "name": "voltage_window",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>V)\b",
            "inheritance_scope": "panel",
        },
    ]
    bound = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": "at 2 mA cm-2, 1 mAh cm-2, 0.5 V",
            "PANEL": "",
            "SERIES": "",
        },
    )
    assert bound["current_density"]["value"] == 2
    assert bound["current_density"]["source_level"] == "FIGURE"
    assert bound["areal_capacity"]["value"] == 1
    assert bound["areal_capacity"]["source_level"] == "FIGURE"
    assert bound["voltage_window"]["value"] == 0.5
    assert bound["voltage_window"]["source_level"] == "FIGURE"


def test_paper_context_anchor_is_required_when_configured():
    slot = {
        "name": "temperature",
        "regex": r"(?P<value>\d+)\s*°C",
        "inheritance_scope": "paper",
        "context_anchor_patterns": [r"\bcycl(?:ing|e)\b"],
        "context_exclude_patterns": [r"\bdried\b"],
    }
    unanchored = bind_conditions(
        [slot],
        {"PAPER": "As shown in Fig. 3, the powder was kept at 65 °C.",
         "FIGURE_ID": "F3"},
    )["temperature"]
    assert unanchored["status"] == "NOT_REPORTED"

    anchored = bind_conditions(
        [slot],
        {"PAPER": "The powder was dried at 65 °C. Cycling was performed at 25 °C.",
         "FIGURE_ID": "F3"},
    )["temperature"]
    assert anchored["status"] == "REPORTED"
    assert anchored["value"] == 25


def test_example_profile_binding_emits_no_regex_future_warning():
    profile = load_task_profile("example_azib_ce")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        bind_conditions(
            profile["condition_slots"],
            {
                "PAPER": (
                    "The powder was dried at 65 °C. Tests were run at 2 mA cm−2, "
                    "1 mAh cm−2, 0.5 V in 2 M ZnSO4 at 25 °C over 200 cycles."
                ),
                "FIGURE": (
                    "Figure 1. a) Coulombic efficiency at 2 mA cm−2, "
                    "1 mAh cm−2; 0.5 V; 200 cycles."
                ),
                "PANEL": "",
                "SERIES": "",
            },
        )
    future_warnings = [
        str(item.message) for item in caught
        if issubclass(item.category, FutureWarning)
    ]
    assert future_warnings == []


def test_example_profile_extracts_conditions_from_figure_level():
    profile = load_task_profile("example_azib_ce")
    bound = bind_conditions(
        profile["condition_slots"],
        {
            "PAPER": "",
            "FIGURE": (
                "Figure 2. a) CE at 5 mA cm−2 and 1 mAh cm−2; "
                "voltage window 0.5 V; after 200 cycles."
            ),
            "PANEL": "",
            "SERIES": "",
        },
    )
    assert bound["current_density"]["value"] == 5
    assert bound["current_density"]["unit"] == "mA cm-2"
    assert bound["current_density"]["source_level"] == "FIGURE"
    assert bound["areal_capacity"]["value"] == 1
    assert bound["areal_capacity"]["unit"] == "mAh cm-2"
    assert bound["areal_capacity"]["source_level"] == "FIGURE"
    assert bound["voltage_window"]["value"] == 0.5
    assert bound["voltage_window"]["unit"] == "V"
    assert bound["voltage_window"]["source_level"] == "FIGURE"
    assert bound["cycle_count"]["value"] == 200
    assert bound["cycle_count"]["unit"] == "cycles"


def test_named_value_and_unit_capture_groups_preserve_units_with_legacy_fallback():
    slots = [
        {
            "name": "named_current_density",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mA\s*cm-2)",
        },
        {
            "name": "legacy_current_density",
            "regex": r"(\d+(?:\.\d+)?)\s*(mA\s*cm-2)",
        },
    ]
    bound = bind_conditions(
        slots,
        {"PANEL": "The protocol used a current density of 2 mA cm-2."},
    )
    for slot_name in ("named_current_density", "legacy_current_density"):
        assert bound[slot_name]["status"] == "REPORTED"
        assert bound[slot_name]["value"] == 2
        assert bound[slot_name]["unit"] == "mA cm-2"
        assert bound[slot_name]["source_level"] == "PANEL"


def test_object_identity_is_a_series_contrast_and_one_valid_curve_is_sufficient(
    tmp_path: Path,
):
    records = [
        {
            "paper_id": "paper-identity",
            "figure_id": "figure-1",
            "panel_id": "panel-a",
            "series_id": series_id,
            "measurement_id": f"measurement-{series_id}",
            "label": label,
            "technique": None,
            "domain": None,
            "metadata_json": "{}",
            "extraction_method": "TEST",
            "extraction_status": "EXTRACTED",
            "qc_status": "PASS",
            "review_state": "REVIEWED_ACCEPTED",
            "y_axis_side": "LEFT",
        }
        for series_id, label in (
            ("series-modified", "Modified"),
            ("series-control", "Control"),
            ("series-unmapped", "Unmapped object"),
        )
    ]
    points_path = (
        tmp_path / "papers" / "paper-identity" / "series"
        / "figure-1__panel-a" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "path_segment_index", "x_value",
                "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
                "y_mapping_status",
            ],
        )
        writer.writeheader()
        for series_id, y_offset in (
            ("series-modified", 0.0),
            ("series-control", 1.0),
        ):
            for point_index in range(2):
                writer.writerow({
                    "series_id": series_id,
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": float(point_index),
                    "x_label": "",
                    "y_value": float(point_index) + y_offset,
                    "pixel_x": 20 + point_index,
                    "pixel_y": 80 - point_index,
                    "y_axis_side": "LEFT",
                    "y_mapping_status": "CALIBRATED",
                })

    destination = tmp_path / "causal-identity"
    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        destination,
        condition_slots=[],
    )
    panel = result["bundle"]["panels"][0]
    identity = panel["contrast_variables"]["data_object_identity"]
    assert identity["comparison_status"] == "CONFIRMED_DIFFERENCE"
    assert identity["source_level"] == "SERIES"
    assert {
        value["value"] for value in identity["by_series"].values()
    } == {"Modified", "Control", "Unmapped object"}
    # Calibrated curves and identity contrasts are insufficient when the panel
    # has no reported experimental condition slots.
    assert panel["causal_readiness"] == "NOT_READY_UNRESOLVED_CONDITIONS"
    assert "NO_REPORTED_CONDITIONS" in panel["causal_readiness_reasons"]
    assert panel["reported_condition_slot_count"] == 0
    assert panel["series_count"] == 3
    assert panel["series"][-1]["raw_curve"]["status"] == "NO_EXTRACTED_TRACE"



def test_ce_profile_room_temperature_and_negative_temperature_semantics():
    profile = load_task_profile("example_azib_ce")
    slots = profile["condition_slots"]

    room_temperature = bind_conditions(
        slots,
        {
            "PAPER": "The cell was tested at room temperature.",
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert room_temperature["temperature"]["status"] != "EXPLICIT_ABSENT"
    assert room_temperature["ambient_temperature_reported"]["status"] == "REPORTED"
    assert room_temperature["ambient_temperature_reported"]["value"] == "room temperature"

    negative_temperature = bind_conditions(
        slots,
        {
            "PAPER": "The electrochemical cell was measured at −10 °C during testing.",
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert negative_temperature["temperature"]["status"] == "REPORTED"
    assert negative_temperature["temperature"]["value"] == -10
    assert negative_temperature["temperature"]["unit"] == "°C"


def test_ce_profile_cell_configuration_and_additive_concentration_slots():
    profile = load_task_profile("example_azib_ce")
    slots = profile["condition_slots"]

    for configuration in ("Zn‖Cu", "Zn||Ti", "Zn-P||Cu", "Sn-AA@Zn||Cu"):
        bound = bind_conditions(
            slots,
            {
                "PAPER": "",
                "FIGURE": f"Cell configuration: {configuration}.",
                "PANEL": "",
                "SERIES": "",
                "FIGURE_ID": "F1",
            },
        )
        assert bound["cell_configuration"]["status"] == "REPORTED"
        assert bound["cell_configuration"]["value"] == configuration
        assert bound["cell_configuration"]["source_level"] == "FIGURE"

    for concentration, expected_value, expected_unit in (
        ("2 mM", 2, "mM"),
        ("12.5 mM", 12.5, "mM"),
        ("0.05 M", 0.05, "M"),
        ("1 wt%", 1, "wt%"),
        ("5 mg mL-1", 5, "mg mL-1"),
    ):
        bound = bind_conditions(
            slots,
            {
                "PAPER": "",
                "FIGURE": "",
                "PANEL": f"Electrolyte additive concentration: {concentration}.",
                "SERIES": "",
                "FIGURE_ID": "F1",
            },
        )
        assert bound["additive_concentration"]["status"] == "REPORTED"
        assert bound["additive_concentration"]["value"] == expected_value
        assert bound["additive_concentration"]["unit"] == expected_unit
        assert bound["additive_concentration"]["source_level"] == "PANEL"

    blank_control = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": "",
            "PANEL": "The experiment used additive-free electrolyte.",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert blank_control["additive_concentration"]["status"] == "EXPLICIT_ABSENT"



def test_inheritance_scope_ceiling_prevents_unrelated_paper_fallback():
    slots = [
        {
            "name": "figure_scoped_count",
            "regex": r"Cycle count:\s*(?P<value>\d+)",
            "inheritance_scope": "figure",
        },
        {
            "name": "panel_scoped_count",
            "regex": r"Cycle count:\s*(?P<value>\d+)",
            "inheritance_scope": "panel",
        },
        {
            "name": "series_scoped_count",
            "regex": r"Cycle count:\s*(?P<value>\d+)",
            "inheritance_scope": "series",
        },
    ]
    contexts = {
        "PAPER": "Cycle count: 100. Cycle count: 200.",
        "FIGURE": "",
        "PANEL": "",
        "SERIES": "",
    }

    bound = bind_conditions(slots, contexts)

    for slot_name in (
        "figure_scoped_count", "panel_scoped_count", "series_scoped_count",
    ):
        assert bound[slot_name]["status"] == "NOT_REPORTED"
        assert bound[slot_name]["source_level"] is None

    # A SERIES declaration cannot fall back to Figure context either.
    series_only = bind_conditions(
        [{
            "name": "series_only",
            "regex": r"Cycle count:\s*(?P<value>\d+)",
            "inheritance_scope": "series",
        }],
        {
            "PAPER": "",
            "FIGURE": "Cycle count: 300.",
            "PANEL": "",
            "SERIES": "",
        },
    )["series_only"]
    assert series_only["status"] == "NOT_REPORTED"


def test_ce_cycle_count_captures_grouped_thousands_and_rejects_ordinals():
    profile = load_task_profile("example_azib_ce")
    slots = profile["condition_slots"]

    grouped = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": "The cycling protocol completed 1,000 cycles.",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )["cycle_count"]
    assert grouped["status"] == "REPORTED"
    assert grouped["value"] == 1000
    assert grouped["unit"] == "cycles"

    ordinal = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": "The annotation identifies the 1st cycle.",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )["cycle_count"]
    assert ordinal["status"] == "NOT_REPORTED"


def test_flat_line_curve_is_flagged_and_cannot_make_panel_ready(tmp_path: Path):
    record = {
        "paper_id": "paper-flat-line",
        "figure_id": "figure-1",
        "panel_id": "panel-a",
        "series_id": "series-flat-line",
        "measurement_id": "measurement-flat-line",
        "label": "Flat line",
        "technique": None,
        "domain": None,
        "metadata_json": "{}",
        "extraction_method": "TEST",
        "extraction_status": "EXTRACTED",
        "qc_status": "PASS",
        "review_state": "REVIEWED_ACCEPTED",
        "y_axis_side": "LEFT",
    }
    points_path = (
        tmp_path / "papers" / "paper-flat-line" / "series"
        / "figure-1__panel-a" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "path_segment_index", "x_value",
                "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
                "y_mapping_status",
            ],
        )
        writer.writeheader()
        for point_index in range(240):
            writer.writerow({
                "series_id": "series-flat-line",
                "point_index": point_index,
                "path_segment_index": 0,
                "x_value": point_index,
                "x_label": "",
                "y_value": -0.0977,
                "pixel_x": point_index,
                "pixel_y": 120,
                "y_axis_side": "LEFT",
                "y_mapping_status": "CALIBRATED",
            })

    result = export_causal_ready_bundle(
        _FakeCatalog([record]),
        tmp_path,
        tmp_path / "causal-flat-line",
        condition_slots=[{
            "name": "reported_condition",
            "regex": r"Condition:\s*(?P<value>present)",
            "inheritance_scope": "paper",
            "required": False,
        }],
        contexts_by_series={
            "series-flat-line": {"PAPER": "Condition: present"},
        },
    )
    panel = result["bundle"]["panels"][0]
    curve = panel["series"][0]["raw_curve"]
    assert curve["point_count"] == 240
    assert curve["curve_sanity_flags"] == ["Y_CONSTANT"]
    assert panel["reported_condition_slot_count"] == 1
    assert panel["causal_readiness"] == "NOT_READY_UNCALIBRATED_CURVES"
    assert "CURVES_MISSING_OR_UNCALIBRATED" in panel["causal_readiness_reasons"]



def test_curve_sanity_flags_cover_vertical_and_single_point_tracks():
    assert _curve_sanity_flags([
        {"x": 3.0, "y": 0.0},
        {"x": 3.0, "y": 1.0},
    ]) == ["X_CONSTANT"]
    assert _curve_sanity_flags([{"x": 1.0, "y": 2.0}]) == ["SINGLE_POINT_ONLY"]

def test_profile_y_range_flags_out_of_bounds_curve_and_blocks_readiness(tmp_path: Path):
    record = {
        "paper_id": "paper-out-of-profile-y",
        "figure_id": "figure-1",
        "panel_id": "panel-a",
        "series_id": "series-out-of-profile-y",
        "measurement_id": "measurement-out-of-profile-y",
        "label": "Out-of-range curve",
        "technique": None,
        "domain": None,
        "metadata_json": "{}",
        "extraction_method": "TEST",
        "extraction_status": "EXTRACTED",
        "qc_status": "PASS",
        "review_state": "REVIEWED_ACCEPTED",
        "y_axis_side": "LEFT",
    }
    points_path = (
        tmp_path / "papers" / "paper-out-of-profile-y" / "series"
        / "figure-1__panel-a" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "series_id", "point_index", "path_segment_index", "x_value",
                "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
                "y_mapping_status",
            ],
        )
        writer.writeheader()
        for point_index in range(240):
            writer.writerow({
                "series_id": "series-out-of-profile-y",
                "point_index": point_index,
                "path_segment_index": 0,
                "x_value": float(point_index),
                "x_label": "",
                "y_value": -0.1237 + (point_index % 10) * 0.0001,
                "pixel_x": point_index,
                "pixel_y": 120 - point_index,
                "y_axis_side": "LEFT",
                "y_mapping_status": "CALIBRATED",
            })

    destination = tmp_path / "causal-out-of-profile-y"
    destination.mkdir()
    (destination / "profile_prefilter_audit.json").write_text(
        json.dumps({"profile_id": "example_azib_ce"}), encoding="utf-8",
    )
    result = export_causal_ready_bundle(
        _FakeCatalog([record]),
        tmp_path,
        destination,
        condition_slots=[{
            "name": "reported_condition",
            "regex": r"Condition:\s*(?P<value>present)",
            "inheritance_scope": "paper",
            "required": False,
        }],
        contexts_by_series={
            "series-out-of-profile-y": {"PAPER": "Condition: present"},
        },
    )

    panel = result["bundle"]["panels"][0]
    assert panel["series"] == []
    assert len(panel["quarantined_out_of_bounds_series"]) == 1
    curve = panel["quarantined_out_of_bounds_series"][0]["raw_curve"]
    assert "OUT_OF_PROFILE_Y_BOUNDS" in curve["curve_sanity_flags"]
    assert panel["causal_readiness"] != "READY_FOR_CAUSAL_REVIEW"
    assert "CURVES_MISSING_OR_UNCALIBRATED" in panel["causal_readiness_reasons"]


def _export_expected_profile_bounds_panel(
    tmp_path: Path,
    *,
    series_specs: list[dict],
    suffix: str,
    contexts_by_series: dict | None = None,
) -> dict:
    paper_id = f"paper-profile-bounds-{suffix}"
    figure_id = "figure-1"
    panel_id = "panel-a"
    records = []
    points_path = (
        tmp_path / "papers" / paper_id / "series"
        / f"{figure_id}__{panel_id}" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "series_id", "point_index", "path_segment_index", "x_value",
        "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
        "y_mapping_status",
    ]
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for spec in series_specs:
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
                "metadata_json": "{}",
                "extraction_method": "TEST",
                "extraction_status": "EXTRACTED",
                "qc_status": "PASS",
                "review_state": "REVIEWED_ACCEPTED",
                "y_axis_side": "LEFT",
            })
            for point_index, (x_value, y_value) in enumerate(spec["points"]):
                writer.writerow({
                    "series_id": series_id,
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": x_value,
                    "x_label": "",
                    "y_value": y_value,
                    "pixel_x": 40 + point_index * 8,
                    "pixel_y": 200 - point_index * 3,
                    "y_axis_side": "LEFT",
                    "y_mapping_status": "CALIBRATED",
                })

    destination = tmp_path / f"causal-profile-bounds-{suffix}"
    destination.mkdir(parents=True)
    (destination / "profile_prefilter_audit.json").write_text(
        json.dumps({"profile_id": "example_azib_ce"}), encoding="utf-8",
    )
    condition_slots = [{
        "name": "reported_condition",
        "regex": r"Condition:\s*(?P<value>[A-Za-z]+)",
        "inheritance_scope": "paper",
        "required": False,
    }]
    if contexts_by_series is None:
        contexts_by_series = {
            spec["series_id"]: {"PAPER": "Condition: present"}
            for spec in series_specs
        }
    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        destination,
        condition_slots=condition_slots,
        contexts_by_series=contexts_by_series,
    )
    return result["bundle"]["panels"][0]


def test_profile_x_bounds_quarantine_fragments_without_blocking_a_valid_panel(
    tmp_path: Path,
):
    panel = _export_expected_profile_bounds_panel(
        tmp_path,
        suffix="mixed-ce-panel",
        series_specs=[
            {
                "series_id": "cej-main-track",
                "label": "Main track",
                "points": [(float(index), 96.0 + index * 0.1) for index in range(12)],
            },
            {
                "series_id": "cej-negative-fragment",
                "label": "Cross-panel fragment",
                "points": [(-68.27, 98.0), (-12.05, 98.2)],
            },
            {
                "series_id": "cej-negative-marker",
                "label": "Cross-panel marker",
                "points": [(-80.32, 97.5)],
            },
        ],
    )

    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert [item["series_id"] for item in panel["series"]] == ["cej-main-track"]
    assert all(
        point["x"] >= 0.0
        for item in panel["series"]
        for point in item["raw_curve"]["points"]
    )
    quarantined = panel["quarantined_out_of_bounds_series"]
    assert {item["series_id"] for item in quarantined} == {
        "cej-negative-fragment", "cej-negative-marker",
    }
    assert all(
        "OUT_OF_PROFILE_X_BOUNDS" in item["raw_curve"]["curve_sanity_flags"]
        for item in quarantined
    )
    assert panel["contrast_variables"] == {}
    assert panel["series_count"] == 1


def test_profile_x_bounds_quarantine_keeps_a_pure_negative_x_panel_not_ready(
    tmp_path: Path,
):
    panel = _export_expected_profile_bounds_panel(
        tmp_path,
        suffix="negative-only-panel",
        series_specs=[
            {
                "series_id": "negative-track-a",
                "points": [(-80.0, 96.0), (-40.0, 97.0)],
            },
            {
                "series_id": "negative-track-b",
                "points": [(-60.0, 95.0), (-10.0, 98.0)],
            },
        ],
    )

    assert panel["series"] == []
    assert len(panel["quarantined_out_of_bounds_series"]) == 2
    assert panel["causal_readiness"] != "READY_FOR_CAUSAL_REVIEW"
    assert "CURVES_MISSING_OR_UNCALIBRATED" in panel["causal_readiness_reasons"]
    assert panel["contrast_variables"] == {}


def test_curve_sanity_flags_apply_expected_x_bounds_to_finite_physical_points():
    assert _curve_sanity_flags(
        [{"x": -1.0, "y": 2.0}, {"x": 1.0, "y": 3.0}],
        expected_x_range={"min": 0.0, "max": 10.0},
    ) == ["OUT_OF_PROFILE_X_BOUNDS"]

def test_profile_y_bounds_quarantine_peak_outlier_and_keep_valid_track(
    tmp_path: Path,
):
    valid_series_id = "acsami-valid-track"
    outlier_series_id = "acsami-high-peak"
    valid_y_values = [
        97.35, 97.6, 98.1, 98.5, 99.0, 99.4,
        99.7, 100.0, 100.1, 100.15, 100.2, 100.21,
    ]
    panel = _export_expected_profile_bounds_panel(
        tmp_path,
        suffix="mixed-acsami-panel",
        series_specs=[
            {
                "series_id": valid_series_id,
                "label": "In-profile track",
                "points": [
                    (float(index), y_value)
                    for index, y_value in enumerate(valid_y_values)
                ],
            },
            {
                "series_id": outlier_series_id,
                "label": "Peak outside profile",
                # Its median (85.91) is inside [0, 110]; only strict extrema
                # detect the out-of-profile peak.
                "points": [(0.0, 45.87), (1.0, 125.95)],
            },
        ],
        contexts_by_series={
            valid_series_id: {"PAPER": "Condition: control"},
            outlier_series_id: {"PAPER": "Condition: treatment"},
        },
    )

    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"
    assert panel["series_count"] == 1
    assert [item["series_id"] for item in panel["series"]] == [valid_series_id]
    assert all(
        0.0 <= point["y"] <= 110.0
        for item in panel["series"]
        for point in item["raw_curve"]["points"]
    )
    assert [
        item["series_id"] for item in panel["quarantined_out_of_bounds_series"]
    ] == [outlier_series_id]

    quarantined_curve = panel["quarantined_out_of_bounds_series"][0]["raw_curve"]
    quarantined_y_values = [
        point["y"] for point in quarantined_curve["points"]
    ]
    assert min(quarantined_y_values) == 45.87
    assert max(quarantined_y_values) == 125.95
    assert 0.0 <= sum(quarantined_y_values) / len(quarantined_y_values) <= 110.0
    assert "OUT_OF_PROFILE_Y_BOUNDS" in quarantined_curve["curve_sanity_flags"]

    # The quarantined treatment series cannot contribute a contrast or shared
    # control; only the in-profile control series remains in panel semantics.
    assert panel["contrast_variables"] == {}
    assert panel["shared_controls"]["reported_condition"]["value"] == "control"

