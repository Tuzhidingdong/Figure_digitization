from __future__ import annotations

import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from scientific_figure_data import exporter, pipeline
from scientific_figure_data.legend_mask import (
    apply_legend_exclusion_boxes,
    extract_panel_legend_entries,
)


def _polygon(box):
    x0, y0, x1, y1 = box
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _rows(items):
    return [
        {"text": text, "confidence": 0.99, "polygon": _polygon(box)}
        for text, box in items
    ]


@pytest.mark.parametrize(
    "rejection_reason",
    [
        "EXCLUSION_BOX_EXCEEDS_SAFE_AREA",
        "LONG_PLOT_STROKE_CROSSES_TEXT_ROW",
    ],
)
def test_rejected_inplot_swatch_still_binds_identity_without_mask_changes(
    tmp_path, rejection_reason
):
    image_path = tmp_path / "rejected-inplot.png"
    image = Image.new("RGB", (180, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 64, 48, 69), fill=(255, 0, 0))
    image.save(image_path)

    plot_box = (20, 20, 160, 105)
    mask_before = np.ones((plot_box[3] - plot_box[1], plot_box[2] - plot_box[0]), dtype=bool)
    exclusion_boxes = [[70, 62, 90, 75]]
    expected_mask = mask_before.copy()
    apply_legend_exclusion_boxes(expected_mask, plot_box, exclusion_boxes)

    legend_exclusion = {
        "legend_exclusion_boxes": exclusion_boxes,
        "pixels_removed_total": int(mask_before.sum() - expected_mask.sum()),
        "candidates": [{
            "text": "Sample A",
            "box": [34, 60, 100, 74],
            "swatch": {"box": [35, 64, 49, 70]},
            "accepted": False,
            "rejection_reason": rejection_reason,
        }],
    }
    entries = extract_panel_legend_entries(
        image_path, plot_box, [], legend_exclusion
    )
    actual_mask = mask_before.copy()
    apply_legend_exclusion_boxes(
        actual_mask, plot_box, legend_exclusion["legend_exclusion_boxes"]
    )
    assigned = pipeline._assign_legend_entries_to_tracks(
        [{"track_id": "red-track", "median_source_rgb": [255, 0, 0]}],
        entries,
    )

    assert np.array_equal(actual_mask, expected_mask)
    assert legend_exclusion["legend_exclusion_boxes"] == exclusion_boxes
    assert entries[0]["source"] == "INPLOT_SWATCH"
    assert entries[0]["color_rgb"] == [255, 0, 0]
    assert assigned["red-track"]["text"] == "Sample A"


class _StubCatalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        return iter(self.records)

    def series_associations(self, series_id):
        return {}


def test_above_plot_swatch_rows_bind_one_to_one_and_export_real_object_names(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "above-plot.png"
    image = Image.new("RGB", (220, 170), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 32, 48, 37), fill=(255, 0, 0))
    draw.rectangle((35, 52, 48, 57), fill=(0, 0, 255))
    image.save(image_path)
    ocr_rows = _rows([
        ("Sample A", (54, 29, 110, 41)),
        ("Sample B", (54, 49, 110, 61)),
    ])
    plot_box = (25, 80, 195, 155)
    tracks = [
        {
            "track_id": "TR01",
            "status": "CANDIDATE_REVIEW",
            "median_source_rgb": [255, 0, 0],
            "point_records": [{"pixel_x": 40, "pixel_y": 100}],
            "segments": [],
        },
        {
            "track_id": "TR02",
            "status": "CANDIDATE_REVIEW",
            "median_source_rgb": [0, 0, 255],
            "point_records": [{"pixel_x": 45, "pixel_y": 120}],
            "segments": [],
        },
    ]

    import scientific_figure_data.trajectory as trajectory

    monkeypatch.setattr(
        trajectory,
        "detect_monotonic_raster_trajectories",
        lambda *args, **kwargs: {"tracks": tracks, "legend_exclusion": {}},
    )
    monkeypatch.setattr(
        pipeline, "_panel_axis_calibration",
        lambda records, axis: (None, "LEFT", ["LEFT"]),
    )
    monkeypatch.setattr(pipeline, "_map_calibrated_pixel", lambda calibration, pixel: None)

    records = pipeline._v5_multitrack_series_records(
        image_path=image_path,
        plot_box_pixels=plot_box,
        paper_id="paper-1",
        figure_id="figure-1",
        panel_id="panel-1",
        panel={},
        figure={},
        records=[],
        ocr_evidence=ocr_rows,
        evidence={},
    )

    assert {record.label for record in records} == {"Sample A", "Sample B"}
    assert {
        record.metadata["legend_label"] for record in records
    } == {"Sample A", "Sample B"}

    catalog_records = [
        {
            "paper_id": record.paper_id,
            "figure_id": record.figure_id,
            "panel_id": record.panel_id,
            "series_id": record.series_id,
            "label": record.label,
            "metadata_json": json.dumps(record.metadata),
            "review_state": record.review_state,
        }
        for record in records
    ]
    exported = exporter.export_causal_ready_bundle(
        _StubCatalog(catalog_records),
        tmp_path / "source",
        tmp_path / "destination",
        include_review_required=False,
    )
    exported_objects = exported["bundle"]["panels"][0]["series"]
    assert {
        item["data_object"]["object_name"] for item in exported_objects
    } == {"Sample A", "Sample B"}
    assert {
        item["data_object"]["series_label"] for item in exported_objects
    } == {"Sample A", "Sample B"}


def test_chromatic_text_direct_binds_but_black_text_is_not_a_color_entry(tmp_path):
    image_path = tmp_path / "chromatic-text.png"
    image = Image.new("RGB", (220, 150), "white")
    draw = ImageDraw.Draw(image)
    boxes = []
    for text, y, color in (
        ("Sample A", 45, (255, 0, 0)),
        ("Sample B", 75, (0, 0, 255)),
        ("Black text", 105, (0, 0, 0)),
    ):
        bounds = draw.textbbox((50, y), text, fill=color)
        draw.text((50, y), text, fill=color)
        boxes.append((text, bounds))
    image.save(image_path)

    entries = extract_panel_legend_entries(
        image_path,
        (25, 30, 195, 140),
        _rows(boxes),
        {},
    )
    assigned = pipeline._assign_legend_entries_to_tracks(
        [
            {"track_id": "red-track", "median_source_rgb": [255, 0, 0]},
            {"track_id": "blue-track", "median_source_rgb": [0, 0, 255]},
        ],
        entries,
    )

    assert {entry["text"] for entry in entries} == {"Sample A", "Sample B"}
    assert all(entry["source"] == "CHROMATIC_TEXT_DIRECT" for entry in entries)
    assert assigned["red-track"]["text"] == "Sample A"
    assert assigned["blue-track"]["text"] == "Sample B"


def test_numeric_ticks_and_panel_markers_are_not_legend_entries(tmp_path):
    image_path = tmp_path / "filtered-labels.png"
    image = Image.new("RGB", (240, 150), "white")
    draw = ImageDraw.Draw(image)
    labels = [
        ("0", 20, 20),
        ("100", 80, 20),
        ("1.5", 140, 20),
        ("10^2", 190, 20),
        ("a", 20, 75),
        ("(b)", 70, 75),
        ("c)", 130, 75),
    ]
    rows = []
    for text, x, y in labels:
        bounds = draw.textbbox((x, y), text, fill=(255, 0, 0))
        draw.text((x, y), text, fill=(255, 0, 0))
        rows.append((text, bounds))
    image.save(image_path)

    entries = extract_panel_legend_entries(
        image_path,
        (10, 10, 230, 130),
        _rows(rows),
        {},
    )

    assert entries == []


def test_one_to_one_binding_never_repeats_the_same_normalized_label():
    tracks = [
        {"track_id": "red-track", "median_source_rgb": [255, 0, 0]},
        {"track_id": "blue-track", "median_source_rgb": [0, 0, 255]},
    ]
    entries = [
        {"text": "Same label", "color_rgb": [255, 0, 0], "box": [1, 1, 20, 8]},
        {"text": " same   LABEL ", "color_rgb": [0, 0, 255], "box": [1, 20, 20, 27]},
    ]

    assigned = pipeline._assign_legend_entries_to_tracks(tracks, entries)

    assert len(assigned) == 1
    assert len({
        " ".join(entry["text"].casefold().split())
        for entry in assigned.values()
    }) == 1


def test_exporter_removes_dangling_series_references_and_redundant_contrasts():
    contrasts = {
        "retained": {
            "by_series": {
                "series-1": {"value": "left"},
                "series-2": {"value": "right"},
                "deleted-series": {"value": "stale"},
            },
        },
        "redundant_after_cleanup": {
            "by_series": {
                "series-1": {"value": "same"},
                "deleted-series": {"value": "different"},
            },
        },
    }
    unresolved = {
        "incomplete": {
            "by_series": {
                "series-2": {"status": "NOT_REPORTED"},
                "deleted-series": {"status": "REPORTED"},
            },
        },
    }

    valid_series_ids = {"series-1", "series-2"}
    exporter._prune_by_series_references(
        contrasts, valid_series_ids, drop_redundant_contrasts=True
    )
    exporter._prune_by_series_references(
        unresolved, valid_series_ids, drop_redundant_contrasts=False
    )

    assert set(contrasts) == {"retained"}
    assert set(contrasts["retained"]["by_series"]) == valid_series_ids
    assert set(unresolved["incomplete"]["by_series"]) == {"series-2"}
    for variables in (contrasts, unresolved):
        for slot in variables.values():
            assert set(slot["by_series"]).issubset(valid_series_ids)
