from __future__ import annotations

import json

import pytest
from PIL import Image

from scientific_figure_data import exporter, pipeline


def test_single_legend_entry_is_not_broadcast_across_many_tracks():
    colors = [
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
        (255, 255, 0),
        (255, 0, 255),
        (0, 255, 255),
        (0, 0, 0),
        (255, 128, 0),
    ]
    tracks = [
        {"track_id": f"T{index}", "median_source_rgb": color}
        for index, color in enumerate(colors)
    ]
    entries = [{"text": "BE", "color_rgb": [255, 0, 0]}]

    assigned = pipeline._assign_legend_entries_to_tracks(tracks, entries)

    assert assigned == {"T0": entries[0]}
    assert sum(entry["text"] == "BE" for entry in assigned.values()) == 1


def test_legend_assignment_is_one_to_one_and_leaves_unmatched_track_unbound():
    tracks = [
        {"track_id": "red-track", "median_source_rgb": [255, 0, 0]},
        {"track_id": "blue-track", "median_source_rgb": [0, 0, 255]},
        {"track_id": "green-track", "median_source_rgb": [0, 255, 0]},
    ]
    entries = [
        {"text": "Red", "color_rgb": [250, 0, 0]},
        {"text": "Blue", "color_rgb": [0, 0, 250]},
    ]

    assigned = pipeline._assign_legend_entries_to_tracks(tracks, entries)

    assert assigned == {
        "red-track": entries[0],
        "blue-track": entries[1],
    }
    assert len({entry["text"] for entry in assigned.values()}) == len(assigned)
    assert "green-track" not in assigned


def test_swatch_color_prefers_saturated_pixels_over_black_edges_and_text(tmp_path):
    image_path = tmp_path / "swatch.png"
    image = Image.new("RGB", (10, 10))
    image.putdata([(0, 0, 0)] * 60 + [(255, 0, 0)] * 40)
    image.save(image_path)
    legend_exclusion = {
        "candidates": [{
            "accepted": True,
            "text": "Red",
            "box": [0, 0, 10, 10],
            "swatch": {"box": [0, 0, 10, 10]},
        }]
    }

    entries = pipeline._legend_entries_with_swatch_color(
        image_path, legend_exclusion
    )
    assigned = pipeline._assign_legend_entries_to_tracks(
        [{"track_id": "red-track", "median_source_rgb": [255, 0, 0]}],
        entries,
    )

    assert entries[0]["color_rgb"] == [255, 0, 0]
    assert assigned["red-track"]["text"] == "Red"


@pytest.mark.parametrize(
    "value",
    [
        " marker:marker-1 ",
        "MARKER:marker-overlap-1",
        "track-01",
        "track_02",
        "track 03",
        "series01",
        "curve_4",
        "trace-05",
        "auto-generated",
        "auto_task",
        "v5_track123",
        "unnamed",
        "UNNAMED_IDENTITY",
        "unlabeled",
        "unlabelled_2",
        "unknown",
        "placeholder-generated",
        "null",
        "none",
        "n/a",
    ],
)
def test_synthetic_series_identity_detector_rejects_placeholders(value):
    assert exporter._is_synthetic_series_identity(value) is True


def test_synthetic_series_identity_detector_preserves_real_labels():
    assert exporter._is_synthetic_series_identity(" Control ") is False


class _StubCatalog:
    def __init__(self, identities):
        self.records = [
            {
                "paper_id": "paper-1",
                "figure_id": "figure-1",
                "panel_id": "panel-1",
                "series_id": f"series-{index + 1}",
                "label": None,
                "metadata_json": json.dumps({"legend_label": identity}),
                "review_state": "REVIEWED_ACCEPTED",
            }
            for index, identity in enumerate(identities)
        ]

    def iter_query_series(self, filters, batch_size=250):
        return iter(self.records)

    def series_associations(self, series_id):
        return {}


def _export_identity_contrasts(tmp_path, identities):
    result = exporter.export_causal_ready_bundle(
        _StubCatalog(identities),
        tmp_path / "source",
        tmp_path / "destination",
        include_review_required=False,
    )
    return result["bundle"]["panels"][0]["contrast_variables"]


@pytest.mark.parametrize(
    "identities",
    [
        ("marker:marker-1", "marker:marker-overlap-1"),
        ("track-01", "track-02"),
        ("UNNAMED_IDENTITY", "Control"),
    ],
)
def test_exporter_does_not_confirm_synthetic_identity_differences(
    tmp_path, identities
):
    contrasts = _export_identity_contrasts(tmp_path, identities)

    assert "data_object_identity" not in contrasts


def test_exporter_preserves_contrast_between_real_legend_identities(tmp_path):
    contrasts = _export_identity_contrasts(tmp_path, ("Control", "Modified"))

    identity_contrast = contrasts["data_object_identity"]
    assert identity_contrast["comparison_status"] == "CONFIRMED_DIFFERENCE"
    assert identity_contrast["source_level"] == "SERIES"
    assert {
        item["value"] for item in identity_contrast["by_series"].values()
    } == {"Control", "Modified"}


def test_single_track_does_not_bind_a_color_mismatched_single_legend_entry():
    assigned = pipeline._assign_legend_entries_to_tracks(
        [{"track_id": "blue-track", "median_source_rgb": [0, 0, 255]}],
        [{"text": "Red", "color_rgb": [255, 0, 0]}],
    )

    assert assigned == {}
