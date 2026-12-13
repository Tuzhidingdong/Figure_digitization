from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.exporter import export_causal_ready_bundle
from scientific_figure_data.profiles import load_task_profile, validate_task_profile


ROOT = Path(__file__).resolve().parents[1]


class _Catalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        yield from sorted(
            self.records,
            key=lambda row: (row["paper_id"], row["figure_id"], row["panel_id"], row["series_id"]),
        )

    def series_associations(self, series_id):
        return {}


def _export_panel(
    tmp_path: Path, y_values, y_axis_text: str, panel_ocr: str | None = None,
    include_direct_y_axis: bool = True,
):
    output_root = tmp_path / "output"
    destination = output_root / "papers" / "paper"
    (destination / "series" / "F1__P1").mkdir(parents=True)
    (destination / "profile_prefilter_audit.json").write_text(
        json.dumps({"profile_id": "example_azib_ce"}), encoding="utf-8"
    )
    metadata = {
        "profile_ocr_evidence": {
            "normalized_text": panel_ocr if panel_ocr is not None else y_axis_text,
        },
        "condition_contexts": {
            "PANEL": f"Panel description\\nCycle number\\n{y_axis_text}",
            "PANEL_OCR": panel_ocr if panel_ocr is not None else y_axis_text,
        },
    }
    if include_direct_y_axis:
        metadata["y_axis_label"] = y_axis_text
    record = {
        "paper_id": "paper",
        "figure_id": "F1",
        "panel_id": "P1",
        "series_id": "S1",
        "label": "Series condition: Control",
        "metadata_json": json.dumps(metadata),
        "y_axis_side": "LEFT",
        "qc_status": "REVIEWED",
        "review_state": "REVIEWED_ACCEPTED",
        "extraction_status": "EXTRACTED",
        "x_unit": None,
        "y_unit": None,
    }
    points_path = destination / "series" / "F1__P1" / "panel_series.csv"
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["series_id", "point_index", "x_value", "y_value", "pixel_x", "pixel_y"],
        )
        writer.writeheader()
        for index, y_value in enumerate(y_values):
            writer.writerow({
                "series_id": "S1",
                "point_index": index,
                "x_value": index + 1,
                "y_value": y_value,
                "pixel_x": 20 + index * 10,
                "pixel_y": 100 - index * 10,
            })

    condition_slots = [{
        "slot_name": "series_condition",
        "value_type": "categorical",
        "unit_patterns": [],
        "extraction_regexes": [r"(?i)series condition:\s*(?P<value>control)"],
        "inheritance_scope": "series",
        "required": False,
        "explicit_absent_patterns": [],
    }]
    result = export_causal_ready_bundle(
        _Catalog([record]),
        output_root,
        destination,
        filters={"paper_id": "paper"},
        condition_slots=condition_slots,
    )
    return result["bundle"]["panels"][0]


def _profile_slot(profile, name):
    return next(slot for slot in profile["condition_slots"] if slot["slot_name"] == name)


def _bind_paper(slot, paper_text):
    return bind_conditions(
        [slot],
        {"PAPER": paper_text, "FIGURE": "", "PANEL": "", "SERIES": ""},
    )[slot["slot_name"]]


def test_low_physical_y_range_blocks_panel_readiness(tmp_path):
    panel = _export_panel(
        tmp_path,
        [0.8, 0.65, 0.5, 0.35, 0.2],
        "Voltage (V)",
    )

    assert panel["causal_readiness"].startswith("NOT_READY")
    assert "PANEL_Y_RANGE_BELOW_TARGET_MIN" in panel["causal_readiness_reasons"]


def test_voltage_only_y_axis_is_excluded(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
    )

    assert panel["causal_readiness"].startswith("NOT_READY")
    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in panel["causal_readiness_reasons"]


def test_dual_axis_panel_is_retained_when_target_axis_is_also_detected(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
        "Voltage (V) | Coulombic efficiency (%)",
    )

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" not in panel["causal_readiness_reasons"]


def test_normal_efficiency_curve_remains_ready(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Coulombic efficiency (%)",
    )

    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"


@pytest.mark.parametrize(
    ("text", "expected_value", "expected_unit"),
    [
        ("The additive FEC was introduced at 1 vol%.", 1, "vol%"),
        ("The additive was dosed at 0.5 g L-1.", 0.5, "g L-1"),
        ("2 ppm additive was used in the electrolyte.", 2, "ppm"),
        ("The additive concentration was 3 mM.", 3, "mM"),
        ("The additive was dosed at 0.5 mg mL⁻¹.", 0.5, "mg mL⁻¹"),
    ],
)
def test_additive_concentration_binds_paper_body_units_without_electrolyte_capture(
    text, expected_value, expected_unit,
):
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    slot = _profile_slot(profile, "additive_concentration")
    binding = _bind_paper(
        slot,
        "The electrolyte contains 1 M ZnSO4. " + text,
    )

    assert slot["inheritance_scope"] == "paper"
    assert binding["status"] == "REPORTED"
    assert binding["source_level"] == "PAPER"
    assert binding["value"] == expected_value
    assert binding["unit"] == expected_unit


def test_optional_panel_fields_preserve_profiles_that_do_not_configure_them():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    selection = dict(profile["target_selection"])
    selection.pop("min_expected_y_max")
    selection.pop("panel_exclude_y_axis_patterns")
    profile["target_selection"] = selection

    validated = validate_task_profile(profile)
    assert "min_expected_y_max" not in validated["target_selection"]
    assert "panel_exclude_y_axis_patterns" not in validated["target_selection"]


def test_min_expected_y_max_rejects_non_finite_or_boolean_values():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    profile["target_selection"]["min_expected_y_max"] = True
    with pytest.raises(ValueError, match="min_expected_y_max must be a finite number"):
        validate_task_profile(profile)

def test_additive_explicit_absence_remains_discoverable_from_paper_scope():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    slot = _profile_slot(profile, "additive_concentration")
    binding = _bind_paper(slot, "The formulation used a bare electrolyte.")

    assert binding["status"] == "EXPLICIT_ABSENT"
    assert binding["source_level"] == "PAPER"

def test_voltage_axis_from_structured_panel_context_is_excluded(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
        "",
        include_direct_y_axis=False,
    )

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in panel["causal_readiness_reasons"]

