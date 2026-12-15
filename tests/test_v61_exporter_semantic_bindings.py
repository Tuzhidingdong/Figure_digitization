from __future__ import annotations

import csv
import json
from pathlib import Path

from scientific_figure_data.exporter import (
    _merge_verified_semantic_bindings,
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


def _verified_binding(value: float) -> dict:
    return {
        "status": "REPORTED",
        "source": "semantic_provider_verified",
        "value": value,
        "unit": "unit-x",
        "scope": "PANEL",
        "evidence": {
            "quote": f"Reading: {value}",
            "verified": True,
            "source_level": "PANEL",
        },
    }


def _condition_slots() -> list[dict]:
    return [{
        "name": "reading",
        "regex": r"Reading:\s*(?P<value>\d+(?:\.\d+)?)",
        "value_type": "number",
        "required": True,
    }]


def test_verified_bindings_replace_only_unresolved_slots_and_are_deep_copied():
    bound_conditions = {
        "conflicting": {
            "status": "CONFLICTING_EVIDENCE",
            "value": None,
            "conflicting_evidence": [{"value": 1.0}, {"value": 2.0}],
        },
        "missing": {"status": "NOT_REPORTED", "value": None},
        "reported": {
            "status": "REPORTED",
            "value": 7.0,
            "source": "deterministic_rule",
            "evidence": {"quote": "Reading: 7.0"},
        },
        "absent": {
            "status": "EXPLICIT_ABSENT",
            "value": None,
            "source": "deterministic_rule",
            "evidence": {"quote": "Reading not reported"},
        },
    }
    verified_conflict = _verified_binding(3.5)
    verified_missing = _verified_binding(4.5)
    metadata = {
        "condition_bindings": {
            "conflicting": verified_conflict,
            "missing": verified_missing,
            "reported": _verified_binding(99.0),
            "absent": _verified_binding(88.0),
        },
    }

    merged = _merge_verified_semantic_bindings(bound_conditions, metadata)

    assert merged["conflicting"] == verified_conflict
    assert merged["missing"] == verified_missing
    assert merged["conflicting"] is not verified_conflict
    assert merged["conflicting"]["evidence"] is not verified_conflict["evidence"]
    assert merged["reported"] == bound_conditions["reported"]
    assert merged["absent"] == bound_conditions["absent"]
    assert merged["reported"] is bound_conditions["reported"]
    assert merged["absent"] is bound_conditions["absent"]
    assert bound_conditions["conflicting"]["status"] == "CONFLICTING_EVIDENCE"
    assert bound_conditions["missing"]["status"] == "NOT_REPORTED"


def test_unverified_abstained_and_empty_semantic_bindings_are_rejected():
    bound_conditions = {
        "wrong_source": {"status": "NOT_REPORTED", "value": None},
        "abstained": {"status": "CONFLICTING_EVIDENCE", "value": None},
        "empty_string": {"status": "NOT_REPORTED", "value": None},
        "empty_object": {"status": "NOT_REPORTED", "value": None},
    }
    metadata = {
        "condition_bindings": {
            "wrong_source": {
                **_verified_binding(1.0),
                "source": "semantic_provider_unverified",
            },
            "abstained": {
                **_verified_binding(2.0),
                "status": "ABSTAIN",
            },
            "empty_string": {
                **_verified_binding(3.0),
                "value": "   ",
            },
            "empty_object": {
                **_verified_binding(4.0),
                "value": {},
            },
        },
    }

    merged = _merge_verified_semantic_bindings(bound_conditions, metadata)

    assert merged == bound_conditions


def test_verified_bindings_flow_into_series_export_and_reported_slot_count(
    tmp_path: Path,
):
    paper_id = "paper-verified-bindings"
    figure_id = "figure-1"
    panel_id = "panel-a"
    records = []
    contexts_by_series = {}
    points_path = (
        tmp_path / "papers" / paper_id / "series"
        / f"{figure_id}__{panel_id}" / "panel_series.csv"
    )
    points_path.parent.mkdir(parents=True)

    series_specs = [
        (
            "series-conflicting",
            "Reading: 1.0. Reading: 2.0.",
            _verified_binding(3.5),
        ),
        ("series-missing", "", _verified_binding(4.5)),
    ]

    with points_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "series_id", "point_index", "path_segment_index", "x_value",
            "x_label", "y_value", "pixel_x", "pixel_y", "y_axis_side",
            "y_mapping_status",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()

        for series_id, panel_text, verified in series_specs:
            records.append({
                "paper_id": paper_id,
                "figure_id": figure_id,
                "panel_id": panel_id,
                "series_id": series_id,
                "measurement_id": f"measurement-{series_id}",
                "label": series_id,
                "technique": None,
                "domain": None,
                "metadata_json": json.dumps({
                    "condition_bindings": {"reading": verified},
                }),
                "extraction_method": "TEST",
                "extraction_status": "EXTRACTED",
                "qc_status": "PASS",
                "review_state": "REVIEWED_ACCEPTED",
                "y_axis_side": "LEFT",
            })
            contexts_by_series[series_id] = {"PANEL": panel_text}
            for point_index in range(5):
                writer.writerow({
                    "series_id": series_id,
                    "point_index": point_index,
                    "path_segment_index": 0,
                    "x_value": float(point_index),
                    "x_label": "",
                    "y_value": 10.0 + point_index,
                    "pixel_x": 40 + point_index * 3,
                    "pixel_y": 200 - point_index,
                    "y_axis_side": "LEFT",
                    "y_mapping_status": "CALIBRATED",
                })

    result = export_causal_ready_bundle(
        _FakeCatalog(records),
        tmp_path,
        tmp_path / "verified-export",
        condition_slots=_condition_slots(),
        contexts_by_series=contexts_by_series,
    )
    panel = result["bundle"]["panels"][0]
    series_by_id = {item["series_id"]: item for item in panel["series"]}

    for series_id, _, verified in series_specs:
        exported = series_by_id[series_id]["conditions"]["rule_bound_conditions"][
            "reading"
        ]
        assert exported == verified
        assert exported["source"] == "semantic_provider_verified"

    assert panel["reported_condition_slot_count"] == 2


def test_marker_candidate_uses_verified_semantic_bindings(tmp_path: Path):
    destination = tmp_path / "marker-export"
    destination.mkdir()
    verified = _verified_binding(5.5)
    candidate = {
        "paper_id": "paper-marker",
        "figure_id": "figure-1",
        "panel_id": "panel-a",
        "candidate_id": "candidate-1",
        "candidate_type": "RASTER_MARKER_SERIES",
        "condition_contexts": {
            "PANEL": "Reading: 1.0. Reading: 2.0.",
        },
        "trace_provenance": {
            "metadata": {
                "condition_bindings": {"reading": verified},
            },
        },
        "axis_calibration": {
            "x": {
                "status": "CALIBRATED_NUMERIC",
                "slope": 1.0,
                "intercept": 0.0,
                "unit": "s",
            },
            "y": {
                "status": "CALIBRATED_NUMERIC",
                "slope": 1.0,
                "intercept": 0.0,
                "unit": "unit-y",
            },
        },
        "points": [
            {"pixel_x": float(index), "pixel_y": float(index + 1)}
            for index in range(5)
        ],
    }
    (destination / "digitization.json").write_text(
        json.dumps({"extra": {"marker_series_candidates": [candidate]}}),
        encoding="utf-8",
    )

    result = export_causal_ready_bundle(
        _FakeCatalog([]),
        tmp_path,
        destination,
        condition_slots=_condition_slots(),
    )
    panel = result["bundle"]["panels"][0]
    marker = panel["series"][0]

    assert marker["series_id"] == "marker:candidate-1"
    assert marker["conditions"]["rule_bound_conditions"]["reading"] == verified
    assert panel["reported_condition_slot_count"] == 1
