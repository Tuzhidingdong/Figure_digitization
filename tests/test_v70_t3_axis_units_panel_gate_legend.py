from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data.axis_text import split_axis_label_unit
from scientific_figure_data.exporter import _profile_panel_gate_reasons
from scientific_figure_data.legend_mask import extract_panel_legend_entries
from scientific_figure_data.pipeline import _extract_panel
from scientific_figure_data.profiles import load_task_profile


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Coulombic Efficiency (%)", ("Coulombic Efficiency", "%")),
        ("Retention [%]", ("Retention", "%")),
        ("Coulombic efficiency /%", ("Coulombic efficiency", "%")),
        ("Coulombic efficiency / %", ("Coulombic efficiency", "%")),
        ("Voltage / V", ("Voltage", "V")),
        ("Capacity / mAh g-1", ("Capacity", "mAh g-1")),
        ("Zn/Cu", ("Zn/Cu", None)),
        ("UV/Vis", ("UV/Vis", None)),
        ("plating/stripping", ("plating/stripping", None)),
        ("charge/discharge", ("charge/discharge", None)),
    ],
)
def test_split_axis_label_unit_supports_explicit_units_without_splitting_words(
    label, expected
):
    assert split_axis_label_unit(label) == expected


def test_pipeline_parses_units_from_prepopulated_axis_titles_and_calibrates_them():
    class EmptyContext:
        def search(self, kind, text=""):
            return []

    definition = {
        "series_id": "axis-unit-series",
        "x_label": "Time / s",
        "y_label": "Efficiency (%)",
        "plot_box": [20, 20, 180, 120],
        "pixel_points": [[20, 120], [100, 70], [180, 20]],
        "x_axis_anchors": [
            {"pixel": 20, "value": 0},
            {"pixel": 180, "value": 100},
        ],
        "y_axis_anchors": [
            {"pixel": 120, "value": 0},
            {"pixel": 20, "value": 100},
        ],
    }
    records = _extract_panel(
        None,
        "paper-axis-unit",
        "Figure1",
        "a",
        {},
        {},
        {"figures": {"Figure1": {"panels": {"a": {"series": [definition]}}}}},
        EmptyContext(),
        1,
    )

    assert len(records) == 1
    record = records[0]
    assert record.x_unit == "s"
    assert record.x_label == "Time"
    assert record.y_unit == "%"
    assert record.y_label == "Efficiency"
    assert record.metadata["x_calibration"]["unit"] == "s"
    assert record.metadata["y_calibration"]["unit"] == "%"


def test_panel_gate_rejects_non_target_unit_without_target_axis_evidence():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    profile = load_task_profile(profile_path)
    target_selection = profile["target_selection"]
    direct_unit = [{"y_unit": "mV"}]
    calibrated_unit = [{"axis_calibration": {"y": {"unit": "mV"}}}]

    assert target_selection["min_expected_y_max"] == 10.0
    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
        direct_unit, target_selection
    )
    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
        calibrated_unit, target_selection
    )


def test_panel_gate_excludes_non_target_axis_using_combined_label_and_unit():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    target_selection = dict(load_task_profile(profile_path)["target_selection"])
    target_selection["panel_exclude_y_axis_patterns"] = [
        r"(?i)Capacity\s+mAh\s*g\s*\{\s*1",
    ]
    panel_series = [{
        "y_label": "Capacity",
        "y_unit": "mAh g{1",
        "trace_provenance": {"metadata": {}},
    }]
    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
        panel_series, target_selection
    )

    # The bundled profile must also reject the malformed unit form and degree axes.
    bundled = load_task_profile(profile_path)["target_selection"]
    for label, unit in (("Capacity", "mAh g{1"), ("Diffraction angle", "°")):
        candidate = [{
            "y_label": label,
            "y_unit": unit,
            "trace_provenance": {"metadata": {}},
        }]
        assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
            candidate, bundled
        )



def test_panel_gate_non_target_y_unit_overrides_positive_panel_title_and_ocr():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    target_selection = load_task_profile(profile_path)["target_selection"]
    panel_series = [{
        "y_label": "Capacity",
        "y_unit": "mAh g{1",
        "trace_provenance": {
            "metadata": {
                "panel_target_y_axis_title_evidence": "Coulombic efficiency (%)",
                "profile_ocr_evidence": {
                    "normalized_text": "Coulombic efficiency (%)",
                },
            },
        },
    }]

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
        panel_series, target_selection,
    )


def test_panel_gate_keeps_dual_y_panel_when_target_axis_evidence_is_present():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    target_selection = load_task_profile(profile_path)["target_selection"]
    axis_label_evidence = {
        "y_left_label": "Voltage (mV)",
        "y_right_label": "Coulombic efficiency (%)",
    }
    panel_series = [
        {
            "y_unit": "mV",
            "axis_calibration": {"y": {"unit": "mV"}},
            "trace_provenance": {
                "y_axis_side": "LEFT",
                "metadata": {"axis_label_evidence": axis_label_evidence},
            },
        },
        {
            "y_unit": "%",
            "axis_calibration": {"y": {"unit": "%"}},
            "trace_provenance": {
                "y_axis_side": "RIGHT",
                "metadata": {"axis_label_evidence": axis_label_evidence},
            },
        },
    ]

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" not in _profile_panel_gate_reasons(
        panel_series, target_selection
    )


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (
            [
                "-2 -2",
                "3 mA cm² for 3 mAh cm",
                "1 mA cm-2, 1 mAh cm-2",
                "0.5 A g-1 at 25 °C",
                "BE",
                "0.5 M",
                "5 wt%",
                "1 mA cm⁻²",
                "Bare Zn",
            ],
            {
                "BE",
                "0.5 M",
                "5 wt%",
                "1 mA cm⁻²",
                "Bare Zn",
            },
        ),
    ],
)
def test_panel_legend_filters_numeric_fragments_and_multi_clause_conditions(
    tmp_path, labels, expected
):
    image_path = tmp_path / "legend-condition-filter.png"
    image = Image.new("RGB", (640, 260), "white")
    draw = ImageDraw.Draw(image)
    candidates = []
    for index, label in enumerate(labels):
        top = 12 + index * 25
        swatch_box = [14, top + 5, 26, top + 11]
        draw.rectangle(swatch_box, fill=(220, 25, 35))
        candidates.append({
            "text": label,
            "box": [38, top, 620, top + 17],
            "swatch": {"box": swatch_box},
        })
    image.save(image_path)

    entries = extract_panel_legend_entries(
        image_path,
        (10, 8, 630, 245),
        [],
        {"candidates": candidates, "legend_exclusion_boxes": []},
    )

    assert {entry["text"] for entry in entries} == expected
