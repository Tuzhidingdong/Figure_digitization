from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw

from scientific_figure_data.exporter import _profile_panel_gate_reasons
from scientific_figure_data.legend_mask import extract_panel_legend_entries
from scientific_figure_data.pipeline import (
    _assign_legend_entries_to_tracks,
    _backfill_panel_y_axis_fields,
    _panel_axis_title_from_match,
    _panel_scoped_sided_y_texts,
)
from scientific_figure_data.profiles import match_panel_ocr_evidence


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Ave. CE=99.52%", False),
        ("Ave=98.7%", False),
        ("R²=0.99", False),
        ("Mean ≈ 98.5%", False),
        ("1 mA cm-² 1 mAh cm{²", False),
        ("1 mA cm-2 1 mAh cm-2", False),
        ("Volt", False),
        ("Bare Zn", True),
        ("BE", True),
        ("0.5 M", True),
        ("5 wt%", True),
        ("1 mA cm⁻²", True),
        ("IHF/Zn", True),
        ("GP/Zn", True),
    ],
)
def test_legend_text_filters_summary_axes_and_space_joined_conditions(
    tmp_path, label, expected
):
    image_path = tmp_path / "legend-filter.png"
    image = Image.new("RGB", (260, 100), "white")
    draw = ImageDraw.Draw(image)
    swatch_box = (12, 35, 28, 42)
    draw.rectangle(swatch_box, fill=(25, 25, 25))
    image.save(image_path)
    entries = extract_panel_legend_entries(
        image_path,
        (5, 5, 250, 90),
        [],
        {
            "candidates": [{
                "text": label,
                "box": [35, 30, 240, 50],
                "swatch": {"box": list(swatch_box)},
            }]
        },
    )
    assert bool(entries) is expected


@pytest.mark.parametrize(
    ("kind", "plot_box", "text_box", "swatch_box", "swatch_color", "source"),
    [
        (
            "outside",
            (20, 50, 240, 180),
            (80, 11, 150, 29),
            (50, 17, 70, 24),
            (35, 35, 35),
            "OUT_OF_PLOT_SWATCH",
        ),
        (
            "inside",
            (20, 20, 240, 180),
            (80, 80, 150, 98),
            (50, 85, 70, 92),
            (105, 105, 105),
            "INPLOT_SWATCH",
        ),
    ],
)
def test_black_and_gray_swatch_fallback_binds_only_achromatic_tracks(
    tmp_path, kind, plot_box, text_box, swatch_box, swatch_color, source
):
    image_path = tmp_path / f"{kind}-swatch.png"
    image = Image.new("RGB", (260, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle(swatch_box, fill=swatch_color)
    image.save(image_path)
    entries = extract_panel_legend_entries(
        image_path,
        plot_box,
        [{"text": f"{kind} control", "confidence": 0.99, "box": list(text_box)}],
        {},
    )

    assert len(entries) == 1
    entry = entries[0]
    assert entry["source"] == source
    assert max(entry["color_rgb"]) - min(entry["color_rgb"]) < 24

    gray_level = sum(entry["color_rgb"]) / 3
    achromatic_track = {
        "track_id": "gray-control",
        "median_source_rgb": [round(gray_level)] * 3,
    }
    assigned = _assign_legend_entries_to_tracks([achromatic_track], entries)
    assert assigned["gray-control"]["text"] == f"{kind} control"

    colored_entries = [
        {"text": "red curve", "color_rgb": [230, 25, 25]},
        {"text": "blue curve", "color_rgb": [25, 25, 230]},
    ]
    assert _assign_legend_entries_to_tracks(
        [achromatic_track], colored_entries
    ) == {}


def test_same_hue_antialiased_swatch_matches_at_rgb_distance_110_one_to_one():
    track = {"track_id": "thin-red", "median_source_rgb": [200, 40, 40]}
    entry = {"text": "thin red", "color_rgb": [130, 100, 100]}
    assert np.linalg.norm(
        np.asarray(track["median_source_rgb"], dtype=float)
        - np.asarray(entry["color_rgb"], dtype=float)
    ) == pytest.approx(110.0)

    assigned = _assign_legend_entries_to_tracks([track], [entry])
    assert assigned == {"thin-red": entry}

    competing_tracks = [
        {"track_id": "first", "median_source_rgb": [200, 40, 40]},
        {"track_id": "second", "median_source_rgb": [195, 45, 45]},
    ]
    assert len(_assign_legend_entries_to_tracks(competing_tracks, [entry])) == 1


def test_axis_strip_title_and_unit_are_scoped_to_the_matching_panel():
    figure = {
        # Figure-wide vector hints must not leak to any child in a multi-panel figure.
        "axis_hints": {"y_left": ["Global axis title (%)"]},
        "axis_strip_ocr": {
            "status": "MATCHED",
            "panel_count": 3,
            "records": [
                {"panel_index": 2, "side": "LEFT", "text": "Primary efficiency (%)"}
            ],
        },
    }
    panels = [{}, {}, {}]
    scoped = [
        _panel_scoped_sided_y_texts(figure, panel, index, 3)
        for index, panel in enumerate(panels, 1)
    ]

    assert scoped[0][0] is None
    assert scoped[1][0] is None
    assert scoped[2] == (
        {"LEFT": ["Primary efficiency (%)"], "RIGHT": []},
        "RASTER_AXIS_TITLE_MATCH",
    )

    profile = {
        "profile_id": "panel-scope-test",
        "target_selection": {
            "y_axis_patterns": [r"Primary efficiency"],
            "y_axis_title_patterns": [r"Primary efficiency"],
            "expected_units": [r"%"],
            "allow_axis_title_override": True,
        },
    }
    recovered_titles = {}
    for index, side_texts in enumerate(scoped, 1):
        sided_y_texts, source = side_texts
        if sided_y_texts is None:
            recovered_titles[index] = None
            continue
        panel_match = match_panel_ocr_evidence(
            [], profile, sided_y_texts=sided_y_texts
        )
        title = _panel_axis_title_from_match(
            sided_y_texts, panel_match, profile
        )
        recovered_titles[index] = title
        if title:
            record = SimpleNamespace(
                y_label=None,
                y_unit=None,
                metadata={"y_calibration": {"status": "CALIBRATED_NUMERIC"}},
            )
            _backfill_panel_y_axis_fields(record, title, source)
            assert record.y_label == "Primary efficiency"
            assert record.y_unit == "%"
            assert record.metadata["axis_calibration"]["y"]["unit"] == "%"
            assert record.metadata["panel_target_y_axis_title_evidence"]["text"] == title

    assert recovered_titles == {
        1: None,
        2: None,
        3: "Primary efficiency (%)",
    }


def test_panel_primary_target_gate_only_blocks_unmatched_siblings():
    selection = {
        "require_primary_target_match": True,
        "y_axis_patterns": [r"Primary efficiency"],
        "y_axis_title_patterns": [r"Primary efficiency"],
        "expected_units": [r"%"],
    }
    no_target_evidence = [{
        "y_unit": "s",
        "trace_provenance": {
            "metadata": {
                "y_label": "Time",
                "profile_ocr_evidence": {"normalized_text": "Time"},
                "axis_label_evidence": {"y_left_label": "Time (s)"},
            }
        },
        "_panel_contexts": {
            "PANEL": "panel title\nX axis\nTime (s)",
            "PANEL_OCR": "Time (s)",
        },
    }]

    assert "PANEL_MISSING_PRIMARY_TARGET_EVIDENCE" in _profile_panel_gate_reasons(
        no_target_evidence, selection, multi_panel_figure=True
    )
    assert "PANEL_MISSING_PRIMARY_TARGET_EVIDENCE" not in _profile_panel_gate_reasons(
        no_target_evidence, selection, multi_panel_figure=False
    )

    target_axis_evidence = [{
        "y_label": "Primary efficiency",
        "y_unit": "%",
        "trace_provenance": {
            "metadata": {
                "y_label": "Primary efficiency",
                "profile_ocr_evidence": {
                    "positive_match": True,
                    "normalized_text": "Primary efficiency (%)",
                },
                "axis_label_evidence": {
                    "y_left_label": "Primary efficiency (%)",
                },
            }
        },
        "_panel_contexts": {
            "PANEL": "panel title\nX axis\nPrimary efficiency (%)",
            "PANEL_OCR": "Primary efficiency (%)",
        },
    }]
    assert "PANEL_MISSING_PRIMARY_TARGET_EVIDENCE" not in _profile_panel_gate_reasons(
        target_axis_evidence, selection, multi_panel_figure=True
    )

    unit_evidence = [{
        "y_unit": "%",
        "trace_provenance": {"metadata": {}},
    }]
    assert "PANEL_MISSING_PRIMARY_TARGET_EVIDENCE" not in _profile_panel_gate_reasons(
        unit_evidence, selection, multi_panel_figure=True
    )

    direct_raster_match = [{
        "trace_provenance": {
            "metadata": {
                "panel_axis_title_match_reason": "RASTER_AXIS_TITLE_MATCH",
            }
        },
    }]
    direct_vector_match = [{
        "trace_provenance": {
            "metadata": {
                "panel_axis_title_match_reason": "VECTOR_AXIS_TITLE_MATCH",
            }
        },
    }]
    for direct_match in (direct_raster_match, direct_vector_match):
        assert "PANEL_MISSING_PRIMARY_TARGET_EVIDENCE" not in _profile_panel_gate_reasons(
            direct_match, selection, multi_panel_figure=True
        )
