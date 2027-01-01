from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.legend_mask import (
    _candidate_box,
    _is_eligible_panel_legend_text,
    extract_panel_legend_entries,
)
from scientific_figure_data.panel_segmentation import (
    _panel_relative_plot_box_with_raster_edge_padding,
)
from scientific_figure_data.pipeline import (
    _bind_figure_shared_legend_identities,
    _swatch_artifact_filter_records,
)


def _ocr_row(text: str, box: tuple[int, int, int, int]) -> dict:
    x0, y0, x1, y1 = box
    return {
        "text": text,
        "confidence": 0.99,
        "polygon": [
            [x0, y0], [x1, y0], [x1, y1], [x0, y1],
        ],
    }


def test_swatch_mask_expands_across_same_row_neighbourhood():
    box = _candidate_box(
        (100, 100, 160, 115),
        [70, 103, 96, 111],
        (0, 0, 300, 200),
        15.0,
    )

    assert box[0] <= 45
    assert box[1] <= 89
    assert box[2] >= 185
    assert box[3] >= 126


def test_short_near_horizontal_legend_trace_is_removed_before_binding():
    short_swatch = SimpleNamespace(
        series_id="short-swatch",
        label=None,
        metadata={},
        points=[
            SimpleNamespace(pixel_x=500, pixel_y=57),
            SimpleNamespace(pixel_x=615, pixel_y=58),
        ],
    )
    real_curve = SimpleNamespace(
        series_id="real-curve",
        label=None,
        metadata={},
        points=[
            SimpleNamespace(pixel_x=40, pixel_y=200),
            SimpleNamespace(pixel_x=350, pixel_y=180),
            SimpleNamespace(pixel_x=650, pixel_y=160),
        ],
    )
    records = [short_swatch, real_curve]
    diagnostics = _swatch_artifact_filter_records(
        records,
        (20, 20, 680, 340),
        {"ocr_text_rows": [{
            "text": "BE",
            "box": [650, 50, 690, 65],
        }]},
        None,
    )

    assert [record.series_id for record in records] == ["real-curve"]
    assert diagnostics[0]["series_id"] == "short-swatch"
    assert diagnostics[0]["reason"] == (
        "INPLOT_LEGEND_SWATCH_SHORT_NEAR_HORIZONTAL_TRACE"
    )


def test_time_label_is_not_accepted_as_unpaired_annotation():
    assert _is_eligible_panel_legend_text("5 min") is False


def test_swatched_time_gradient_entries_are_retained(tmp_path: Path):
    image_path = tmp_path / "time-gradient-legend.png"
    image = Image.new("RGB", (280, 145), "white")
    draw = ImageDraw.Draw(image)
    rows = []
    for text, y, color in (
        ("0 min", 30, (220, 30, 40)),
        ("5 min", 65, (30, 80, 220)),
        ("10 min", 100, (20, 150, 65)),
    ):
        draw.line((34, y + 5, 52, y + 5), fill=color, width=3)
        rows.append(_ocr_row(text, (60, y, 110, y + 12)))
    image.save(image_path)

    entries = extract_panel_legend_entries(
        image_path,
        (15, 15, 265, 130),
        rows,
        {},
    )

    assert {entry["text"] for entry in entries} == {
        "0 min", "5 min", "10 min",
    }
    assert all(entry["source"] == "INPLOT_SWATCH" for entry in entries)
    assert all(entry["color_rgb"] is not None for entry in entries)


def test_sibling_panel_inherits_same_figure_legend_by_strict_colour_match():
    source = SimpleNamespace(
        paper_id="paper-1",
        figure_id="figure-1",
        panel_id="panel-a",
        series_id="source-series",
        label="Blue sample",
        metadata={
            "legend_label": "Blue sample",
            "color_detection": {"color_rgb": [25, 75, 220]},
            "legend_identity_binding": {
                "entry_count": 1,
                "entries": [{
                    "text": "Blue sample",
                    "color_rgb": [25, 75, 220],
                    "source": "INPLOT_SWATCH",
                }],
            },
        },
    )
    anonymous_sibling = SimpleNamespace(
        paper_id="paper-1",
        figure_id="figure-1",
        panel_id="panel-b",
        series_id="sibling-series",
        label=None,
        metadata={
            "color_detection": {"color_rgb": [30, 78, 215]},
            "legend_identity_binding": {"entry_count": 0, "entries": []},
        },
    )

    count = _bind_figure_shared_legend_identities(
        [source, anonymous_sibling],
        [],
    )

    assert count == 1
    assert anonymous_sibling.label == "Blue sample"
    assert anonymous_sibling.metadata["legend_identity_binding"]["source"] == (
        "FIGURE_SHARED_LEGEND_COLOR_MATCH"
    )


def test_sibling_panel_does_not_inherit_legend_when_colour_is_not_close():
    source = SimpleNamespace(
        paper_id="paper-1",
        figure_id="figure-1",
        panel_id="panel-a",
        series_id="source-series",
        label="Blue sample",
        metadata={
            "legend_label": "Blue sample",
            "color_detection": {"color_rgb": [25, 75, 220]},
            "legend_identity_binding": {
                "entry_count": 1,
                "entries": [{
                    "text": "Blue sample",
                    "color_rgb": [25, 75, 220],
                    "source": "INPLOT_SWATCH",
                }],
            },
        },
    )
    anonymous_sibling = SimpleNamespace(
        paper_id="paper-1",
        figure_id="figure-1",
        panel_id="panel-b",
        series_id="sibling-series",
        label=None,
        metadata={
            "color_detection": {"color_rgb": [30, 220, 40]},
            "legend_identity_binding": {"entry_count": 0, "entries": []},
        },
    )

    count = _bind_figure_shared_legend_identities(
        [source, anonymous_sibling],
        [],
    )

    assert count == 0
    assert anonymous_sibling.label is None


def test_auto_frame_crop_keeps_more_vertical_safety_margin():
    crop = _panel_relative_plot_box_with_raster_edge_padding(
        (100, 100, 500, 300),
        (0, 0, 600, 400),
    )

    assert crop == [96, 95, 504, 305]


def test_series_identity_disambiguates_multiple_condition_values():
    bound = bind_conditions(
        [{
            "name": "additive_concentration",
            "regex": r"(?P<value>\\d+(?:\\.\\d+)?)\\s*(?P<unit>mM)",
            "inheritance_scope": "none",
        }],
        {
            "PAPER": "The reported values were 10 mM and 50 mM.",
            "PANEL": "10 mM and 50 mM",
            "SERIES": "10 mM",
        },
    )["additive_concentration"]

    assert bound["status"] == "REPORTED"
    assert bound["value"] == 10
    assert bound["unit"] == "mM"
    assert bound["source_level"] == "SERIES"
    assert bound["disambiguation_method"] == "SERIES_IDENTITY_MATCH"


def test_cycle_count_can_be_derived_from_calibrated_x_axis_max():
    bound = bind_conditions(
        [{
            "name": "cycle_count",
            "regex": r"(?P<value>\\d+)\\s*cycles?",
            "inheritance_scope": "none",
            "derive_from_x_axis_max": True,
            "x_axis_patterns": [r"(?i)cycle\\s+(?:number|index)"],
        }],
        {
            "X_AXIS_TITLE": "Cycle number",
            "X_AXIS_VALUES": [0, 10, 20, 30, 40, 59.7],
            "X_AXIS_CALIBRATED": True,
            "Y_AXIS_CALIBRATED": True,
            "XY_CALIBRATED_POINT_COUNT": 6,
        },
    )["cycle_count"]

    assert bound["status"] == "REPORTED"
    assert bound["value"] == 60
    assert bound["source_level"] == "SERIES"
    assert bound["extraction_method"] == "AXIS_RANGE_DERIVED"


def test_cycle_count_derivation_fails_closed_without_five_calibrated_xy_points():
    bound = bind_conditions(
        [{
            "name": "cycle_count",
            "derive_from_x_axis_max": True,
            "x_axis_patterns": [r"(?i)cycles?"],
        }],
        {
            "X_AXIS_TITLE": "Cycles",
            "X_AXIS_VALUES": [0, 1, 2, 3],
            "X_AXIS_CALIBRATED": True,
            "Y_AXIS_CALIBRATED": True,
            "XY_CALIBRATED_POINT_COUNT": 4,
        },
    )["cycle_count"]

    assert bound["status"] == "NOT_REPORTED"


def test_example_profile_contains_required_slot_expansions():
    from scientific_figure_data.profiles import load_task_profile

    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    profile = load_task_profile(profile_path)
    slots = {item["slot_name"]: item for item in profile["condition_slots"]}

    assert slots["cycle_count"]["derive_from_x_axis_max"] is True
    assert slots["voltage_window"]["inheritance_scope"] == "paper"
    temperature_patterns = " ".join(slots["temperature"]["extraction_regexes"])
    assert "℃" in temperature_patterns
    assert "º" in temperature_patterns
    assert slots["additive_concentration"]["context_anchor_patterns"]



def test_example_profile_recovers_temperature_and_voltage_expressions():
    from scientific_figure_data.profiles import load_task_profile

    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    profile = load_task_profile(profile_path)
    slots = {item["slot_name"]: item for item in profile["condition_slots"]}

    for unit in ("℃", "ºC", "oC"):
        condition = bind_conditions(
            [slots["temperature"]],
            {"PAPER": f"The cell was tested during cycling at 25 {unit}."},
        )["temperature"]
        assert condition["status"] == "REPORTED", (unit, condition)
        assert condition["value"] == 25

    voltage_examples = (
        "The cell was cycling over 0.2–1.6 V.",
        "The cell was cycling over 0.2 to 1.6 V.",
        "The cell was cycling between 0.2 and 1.6 V.",
        "The cell was tested at a cut-off voltage of 1.6 V.",
    )
    for text in voltage_examples:
        condition = bind_conditions(
            [slots["voltage_window"]],
            {"PAPER": text},
        )["voltage_window"]
        assert condition["status"] == "REPORTED", (text, condition)


def test_example_profile_additive_regex_accepts_electrolyte_context():
    from scientific_figure_data.profiles import load_task_profile

    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    profile = load_task_profile(profile_path)
    slot = next(
        item for item in profile["condition_slots"]
        if item["slot_name"] == "additive_concentration"
    )
    condition = bind_conditions(
        [slot],
        {
            "PANEL": (
                "The electrolyte solution containing 10 mM additive was used "
                "during cycling."
            ),
            "SERIES": "10 mM",
        },
    )["additive_concentration"]

    assert condition["status"] == "REPORTED"
    assert condition["value"] == 10
    assert condition["unit"] == "mM"
