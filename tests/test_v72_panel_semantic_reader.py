from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from scientific_figure_data import exporter, pipeline, semantic_provider
from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.exporter import _profile_panel_gate_reasons
from scientific_figure_data.legend_mask import extract_panel_legend_entries
from scientific_figure_data.profiles import load_task_profile


class _StubCatalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        return iter(self.records)

    def series_associations(self, series_id):
        return {}


def _provider(monkeypatch):
    monkeypatch.setattr(
        semantic_provider.shutil, "which", lambda _name: "/usr/bin/opencode",
    )
    return semantic_provider.OpencodeCliSemanticProvider(
        executable="opencode", model="panel-reader-test", timeout_s=0.1,
    )


def _panel_payload():
    return {
        "legend_entries": [
            {
                "label": "Series Alpha",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "0.5 A g-1",
                "color_description": "black",
                "marker_or_style": "inline text",
                "entry_kind": "INLINE_ANNOTATION",
            },
        ],
        "axes": {
            "x_title": "Cycle number",
            "x_unit": None,
            "left_y_title": "Voltage",
            "left_y_unit": "mV",
            "right_y_title": "Efficiency",
            "right_y_unit": "%",
        },
        "inline_conditions": [{"text": "Pressure: 2 MPa"}],
    }


def test_opencode_panel_reader_uses_one_image_call_and_visual_summary_allowlist(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"test-image")
    provider = _provider(monkeypatch)
    captured = []

    def fake_run(command, **kwargs):
        captured.append((list(command), kwargs["input"].decode("utf-8")))
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps(_panel_payload()).encode("utf-8"),
            stderr=b"",
        )

    monkeypatch.setattr(semantic_provider.subprocess, "run", fake_run)
    result = provider.read_panel_semantics(
        image_path,
        [{
            "series_index": 1,
            "main_color_rgb": [255, 0, 0],
            "main_color_name": "red",
            "line_style": "solid",
            "marker_features": ["hollow circle"],
            "points": [{"x": 123456.0, "y": 987654.0}],
        }],
    )

    assert result is not None
    assert result["legend_entries"][0]["label"] == "Series Alpha"
    assert result["legend_entries"][0]["entry_kind"] == "SERIES_IDENTITY"
    assert result["inline_conditions"] == [{"text": "Pressure: 2 MPa"}]
    assert len(captured) == 1
    command, prompt = captured[0]
    assert "--file" in command and str(image_path) in command
    assert "--model" in command and "panel-reader-test" in command
    assert "123456" not in prompt and "987654" not in prompt
    assert "main_color_rgb" in prompt and "marker_features" in prompt
    assert provider.usage_calls == 1


def test_opencode_panel_reader_rejects_coordinate_payloads_fail_closed(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"test-image")
    provider = _provider(monkeypatch)
    payload = _panel_payload()
    payload["x"] = [1, 2, 3]
    payload["coordinates"] = [[1, 2], [3, 4]]

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps(payload).encode("utf-8"), stderr=b"",
        )

    monkeypatch.setattr(semantic_provider.subprocess, "run", fake_run)
    assert provider.read_panel_semantics(image_path, [{"series_index": 1}]) is None
    assert provider.usage_calls == 1


def test_opencode_panel_reader_timeout_fails_closed_without_retry(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"test-image")
    provider = _provider(monkeypatch)
    calls = []

    def timeout(command, **kwargs):
        calls.append(command)
        raise subprocess.TimeoutExpired(
            command, timeout=kwargs["timeout"], output=b"",
        )

    monkeypatch.setattr(semantic_provider.subprocess, "run", timeout)
    assert provider.read_panel_semantics(image_path, [{"series_index": 1}]) is None
    assert len(calls) == 1
    assert provider.usage_calls == 1


def _record(series_id, rgb, side, *, label=None):
    return SimpleNamespace(
        series_id=series_id,
        label=label,
        points=[SimpleNamespace(x=float(index), y=float(index + 1)) for index in range(5)],
        x_label=None,
        x_unit=None,
        y_label=None,
        y_unit=None,
        y_axis_side=side,
        metadata={
            "color_detection": {"color_rgb": list(rgb)},
            "x_calibration": {"status": "CALIBRATED_NUMERIC"},
            "y_calibration": {"status": "CALIBRATED_NUMERIC"},
            "y_axis_side": side,
            "legend_identity_binding": {"status": "UNBOUND", "entry_count": 0},
        },
    )


def test_panel_semantics_bind_identity_share_branch_units_gate_axis_and_inject_conditions():
    parent = _record("curve-A", [255, 0, 0], "LEFT")
    branch = _record("curve-A_branch_01", [255, 0, 0], "LEFT")
    second = _record("curve-B", [0, 0, 255], "RIGHT")
    profile = {
        "condition_slots": [{
            "slot_name": "applied_pressure",
            "inheritance_scope": "PANEL",
            "regex": r"Pressure\s*:\s*(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>MPa)",
            "allowed_units": ["MPa"],
        }],
        "target_selection": {
            "panel_exclude_y_axis_patterns": [r"(?i)voltage", r"(?i)\bmV\b"],
            "y_axis_patterns": [r"(?i)efficiency", r"%"],
        },
    }
    payload = {
        "legend_entries": [
            {
                "label": "Series Alpha",
                "color_description": "red",
                "marker_or_style": "solid line",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Series Beta",
                "color_description": "blue",
                "marker_or_style": "hollow circle",
                "entry_kind": "SERIES_IDENTITY",
            },
            {
                "label": "Inline note",
                "color_description": "black",
                "marker_or_style": "text",
                "entry_kind": "INLINE_ANNOTATION",
            },
            {
                "label": "Average",
                "color_description": "gray",
                "marker_or_style": "text",
                "entry_kind": "STATISTICAL_SUMMARY",
            },
        ],
        "axes": {
            "x_title": "Cycle number",
            "x_unit": None,
            "left_y_title": "Voltage",
            "left_y_unit": "mV",
            "right_y_title": "Efficiency",
            "right_y_unit": "%",
        },
        "inline_conditions": [{"text": "Pressure: 2 MPa"}],
    }

    inline = pipeline._apply_panel_semantic_reading(
        [parent, branch, second], profile, payload,
    )

    assert parent.label == "Series Alpha"
    assert branch.label == "Series Alpha"
    assert second.label == "Series Beta"
    assert parent.metadata["legend_identity_binding"]["source"] == "VLM_PANEL_SEMANTIC_READER"
    assert branch.metadata["legend_identity_binding"]["source"] == "VLM_PANEL_SEMANTIC_READER"
    assert parent.y_label == "Voltage" and parent.y_unit == "mV"
    assert second.y_label == "Efficiency" and second.y_unit == "%"
    assert parent.metadata["profile_axis_gate"]["status"] == "EXCLUDED"
    assert "profile_axis_gate" not in second.metadata
    assert inline == ["Pressure: 2 MPa"]

    binding = bind_conditions(
        profile["condition_slots"],
        {
            "PANEL": "Panel description without a pressure value.",
            "PANEL_OCR": "\n".join(inline),
            "PANEL_SERIES": "Series Alpha\nSeries Beta",
            "SERIES": "Series Alpha",
        },
    )["applied_pressure"]
    assert binding["status"] == "REPORTED"
    assert binding["source_level"] == "PANEL_OCR"
    assert binding["source_span"]["text"] == "Pressure: 2 MPa"


def test_panel_semantic_read_gate_requires_calibrated_curve_and_metadata_gap():
    profile = {"condition_slots": []}
    uncalibrated = _record("curve-A", [255, 0, 0], "LEFT")
    uncalibrated.metadata["x_calibration"]["status"] = "PROVISIONAL"
    assert pipeline._panel_semantic_read_required([uncalibrated], profile) is False

    calibrated = _record("curve-A", [255, 0, 0], "LEFT")
    assert pipeline._panel_semantic_read_required([calibrated], profile) is True
    calibrated.label = "Series Alpha"
    calibrated.metadata["legend_label"] = "Series Alpha"
    calibrated.metadata["legend_identity_binding"] = {
        "status": "BOUND", "entry_count": 1,
    }
    calibrated.y_unit = "%"
    assert pipeline._panel_semantic_read_required([calibrated], profile) is False


def test_cell_configuration_noise_filter_uses_all_panel_legends_without_dropping_real_ratios():
    slots = [{
        "slot_name": "cell_configuration",
        "inheritance_scope": "PANEL",
        "regex": r"(?P<value>AS-IHF/Zn|Zn/Cu|Zn//Zn)",
    }]
    result = bind_conditions(
        slots,
        {
            "FIGURE": "",
            "PANEL": "Cell configurations: AS-IHF/Zn, Zn/Cu, Zn//Zn",
            "SERIES": "AS-IHF/Zn",
            "PANEL_SERIES": "AS-IHF/Zn",
        },
    )["cell_configuration"]

    assert result["status"] == "CONFLICTING_EVIDENCE"
    evidence_text = " ".join(
        item["text"] for item in result["conflicting_evidence"]
    )
    assert "AS-IHF/Zn" not in evidence_text
    assert "Zn/Cu" in evidence_text
    assert "Zn//Zn" in evidence_text


def test_legend_filter_rejects_ocr_damaged_rates_and_axis_titles(tmp_path):
    labels = [
        "0.5 A g{1",
        "0.5Ag",
        "1Ag1",
        "0.2 A g1",
        "3000 mA g{1",
        "Capacitance (mAh g-1)",
        "2θ / degree",
        "Sample A",
    ]
    image_path = tmp_path / "damaged-legend.png"
    image = Image.new("RGB", (640, 330), "white")
    draw = ImageDraw.Draw(image)
    candidates = []
    for index, label in enumerate(labels):
        top = 10 + index * 36
        swatch = [14, top + 7, 26, top + 13]
        draw.rectangle(swatch, fill=(220, 25, 35))
        candidates.append({
            "text": label,
            "box": [38, top, 620, top + 19],
            "swatch": {"box": swatch},
        })
    image.save(image_path)

    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    selection = load_task_profile(profile_path)["target_selection"]
    profile_patterns = selection.get("panel_exclude_y_axis_patterns", [])
    entries = extract_panel_legend_entries(
        image_path,
        (10, 8, 630, 315),
        [],
        {"candidates": candidates, "legend_exclusion_boxes": []},
        exclude_text_patterns=profile_patterns,
    )
    assert {item["text"] for item in entries} == {"Sample A"}


def test_profile_excludes_damaged_capacity_units_and_angular_axes():
    profile_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "profiles" / "example_azib_ce.yaml"
    )
    selection = load_task_profile(profile_path)["target_selection"]
    for series in (
        [{"y_unit": "mAh g{1"}],
        [{"y_label": "Diffraction angle (degree)"}],
        [{"y_label": "2θ"}],
        [{"y_label": "Angle °"}],
    ):
        assert "NON_TARGET_PANEL_AXIS_MISMATCH" in _profile_panel_gate_reasons(
            series, selection,
        )


def test_causal_bundle_clears_synthetic_series_object_name(tmp_path):
    record = {
        "paper_id": "paper-placeholder",
        "figure_id": "figure-1",
        "panel_id": "panel-a",
        "series_id": "series-placeholder-1",
        "label": "series_01",
        "metadata_json": "{}",
        "review_state": "REVIEWED_ACCEPTED",
    }
    exported = exporter.export_causal_ready_bundle(
        _StubCatalog([record]),
        tmp_path / "source",
        tmp_path / "destination",
        include_review_required=False,
    )

    panel_series = exported["bundle"]["panels"][0]["series"]
    assert len(panel_series) == 1
    assert panel_series[0]["data_object"]["object_name"] is None
    assert panel_series[0]["data_object"]["series_label"] is None
    assert exporter._is_synthetic_series_identity("series_01")
    assert exporter._is_synthetic_series_identity("track-01")
    assert exporter._is_synthetic_series_identity("track 03")
    assert exporter._is_synthetic_series_identity("series01")
    assert exporter._is_synthetic_series_identity("marker:generated-placeholder")
    assert not exporter._is_synthetic_series_identity("Series 1")
