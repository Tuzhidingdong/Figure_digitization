import csv
import json
from pathlib import Path

from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.exporter import export_causal_ready_bundle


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
            for point_index in range(2):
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
    assert result["point_count"] == 8
    assert bundle["llm_vlm_dependency"] is False

    panel = bundle["panels"][0]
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
    assert curve["point_count"] == 2
    assert curve["points"][0]["x"] == 0
    assert curve["points"][0]["y"] == 1
    assert curve["points"][0]["pixel_xy"] == [10, 99]
    assert curve["points"][0]["source_reference"]["csv_row"] == 2
    assert curve["source_file"].endswith("figure-2__panel-a/panel_series.csv")
    assert "derived metrics" in curve["point_semantics"].lower()
