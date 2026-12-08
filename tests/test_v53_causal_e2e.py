from __future__ import annotations

import json
from concurrent.futures import Future
from pathlib import Path

import pytest

from scientific_figure_data import marker_extractor, pipeline, scheduler
from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.cli import main
from scientific_figure_data.models import SeriesPoint, SeriesRecord
from scientific_figure_data.profiles import load_task_profile


ROOT = Path(__file__).resolve().parents[1]


class _InlineExecutor:
    def __init__(self, *args, **kwargs):
        self._processes = {}

    def submit(self, function, *args, **kwargs):
        future = Future()
        try:
            future.set_result(function(*args, **kwargs))
        except Exception as exc:
            future.set_exception(exc)
        return future

    def shutdown(self, wait=True, cancel_futures=False):
        return None


def _write_panel_image(path: Path) -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (320, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((30, 25, 295, 230), outline=(35, 35, 35), width=2)
    red_points = [(55, 75), (100, 95), (145, 120), (190, 145), (235, 170)]
    blue_points = [(55, 190), (100, 180), (145, 170), (190, 160), (235, 150)]
    for x, y in red_points:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(220, 35, 45))
    for x, y in blue_points:
        draw.rectangle((x - 5, y - 5, x + 5, y + 5), fill=(35, 80, 210))
    image.save(path)


def _profile_fixture(tmp_path: Path, profile_name: str) -> Path:
    if profile_name == "example_azib_ce":
        figure_caption = (
            "Coulombic efficiency versus cycle number; 100 cycles; "
            "voltage window 2.5-4.2 V. (a) Current density: 5 mA/g."
        )
        panel_caption = "Test panel."
        x_label, y_label = "Cycle number", "CE (%)"
        paper_text = (
            "The protocol used electrolyte concentration 0.1 M and temperature 25 °C "
            "during testing. The precursor was dried at 105 °C and annealed at 500 °C "
            "during synthesis."
        )
    else:
        figure_caption = (
            "Normalized concentration degradation kinetics over 90 min; "
            "0.5 g/L catalyst; reaction time 90 min; pH 7. "
            "(a) Oxidant dose: 3 mM."
        )
        panel_caption = "Test panel."
        x_label, y_label = "Time (min)", "C/C0"
        paper_text = (
            "Methods: initial concentration of 10 mg/L; reaction temperature 25 °C. "
            "All runs used the same preparation procedure."
        )

    paper_dir = tmp_path / "input" / profile_name
    paper_dir.mkdir(parents=True)
    _write_panel_image(paper_dir / "panel.png")
    (paper_dir / "main_analysis.txt").write_text(paper_text, encoding="utf-8")
    inventory = {
        "figures": [
            {
                "figure_id": "F1",
                "caption": figure_caption,
                "panels": [
                    {
                        "panel_id": "P1",
                        "panel_label": "a",
                        "caption": panel_caption,
                        "x_axis_label": x_label,
                        "y_axis_label": y_label,
                        "image_path": "panel.png",
                    },
                    {
                        "panel_id": "P2",
                        "caption": "Diffraction intensity versus scattering angle",
                        "x_axis_label": "Scattering angle",
                        "y_axis_label": "Intensity",
                        "image_path": "panel.png",
                    },
                ],
            },
            {
                "figure_id": "F2",
                "caption": "XRD characterization overview",
                "x_axis_label": "Scattering angle",
                "y_axis_label": "Intensity",
                "image_path": "panel.png",
            },
        ]
    }
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return paper_dir.parent


def _fake_extract_panel(
    image_path, paper_id, figure_id, panel_id, panel, figure, overrides,
    context, pdf_page, *args, **kwargs,
):
    assert image_path is not None
    assert panel_id == "P1"
    records = []
    for index, label in enumerate(
        ("Series condition: Control", "Series condition: Treatment")
    ):
        y_values = (0.92, 0.86, 0.80) if index == 0 else (0.92, 0.89, 0.87)
        points = [
            SeriesPoint(
                point_index=point_index,
                x=float(point_index),
                y=value,
                pixel_x=55.0 + point_index * 70.0,
                pixel_y=175.0 - value * 100.0 + index * 10.0,
            )
            for point_index, value in enumerate(y_values)
        ]
        records.append(SeriesRecord(
            series_id=f"series-{index + 1}",
            paper_id=paper_id,
            figure_id=figure_id,
            panel_id=panel_id,
            technique=None,
            domain=None,
            label=label,
            x_label=panel.get("x_axis_label"),
            y_label=panel.get("y_axis_label"),
            x_unit=None,
            y_unit=None,
            measurement_id=f"measurement-{index + 1}",
            y_axis_side="LEFT",
            extraction_method="SYNTHETIC_E2E_CURVE",
            extraction_status="EXTRACTED",
            qc_status="PROVISIONAL_UNCALIBRATED",
            review_state="NEEDS_REVIEW",
            points=points,
            evidence=[{"source": "synthetic-e2e"}],
            metadata={
                "plot_box_pixels": [30, 25, 295, 230],
                "chart_family_classification": {"chart_family": "SCATTER"},
                "x_calibration": {
                    "axis": "x", "status": "CALIBRATED_NUMERIC",
                    "slope": 0.1, "intercept": -5.5, "unit": None,
                },
                "y_calibration": {
                    "axis": "y", "status": "CALIBRATED_NUMERIC",
                    "slope": -0.01, "intercept": 2.0, "unit": None,
                },
            },
        ))
    return records


@pytest.mark.parametrize(
    "profile_name",
    ("example_azib_ce", "example_catalysis_kinetics"),
)
def test_profile_run_exports_marker_candidates_and_causal_bundle(
    tmp_path: Path, monkeypatch, profile_name: str,
):
    profile_path = ROOT / "configs" / "profiles" / f"{profile_name}.yaml"
    profile = load_task_profile(profile_path)
    assert any(slot["inheritance_scope"] == "series" for slot in profile["condition_slots"])
    input_root = _profile_fixture(tmp_path, profile_name)
    output_root = tmp_path / "output"

    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", _InlineExecutor)
    original_marker_extract = marker_extractor.extract_marker_series

    def extract_with_overlap(*args, **kwargs):
        result = original_marker_extract(*args, **kwargs)
        result["status"] = "DENSE_OVERLAP_UNCERTAIN"
        result["overlap_regions"] = [{
            "status": "DENSE_OVERLAP_UNCERTAIN",
            "bbox": [270, 200, 282, 212],
            "reason": "SYNTHETIC_E2E_UNCERTAIN_REGION",
        }]
        return result

    monkeypatch.setattr(marker_extractor, "extract_marker_series", extract_with_overlap)
    monkeypatch.setattr(pipeline, "_extract_panel", _fake_extract_panel)
    monkeypatch.setattr(
        pipeline, "render_series_artifacts",
        lambda *args, **kwargs: {"status": "NOT_RENDERED"},
    )
    monkeypatch.setattr(
        pipeline, "build_series_qc_report",
        lambda *args, **kwargs: {"status": "PROVISIONAL", "components": {}},
    )
    monkeypatch.setattr(
        pipeline, "build_panel_comparison_sheet",
        lambda *args, **kwargs: {"status": "NOT_CREATED"},
    )

    exit_code = main([
        "run", "--input-root", str(input_root), "--output-root", str(output_root),
        "--all", "--workers", "1", "--profile", str(profile_path),
    ])
    failure_details = ""
    if exit_code != 0:
        import sqlite3

        catalog_path = output_root / "catalog.sqlite"
        if catalog_path.is_file():
            with sqlite3.connect(catalog_path) as connection:
                rows = connection.execute(
                    "SELECT last_error FROM jobs "
                    "WHERE state='FAILED_PERMANENT' AND last_error IS NOT NULL "
                    "ORDER BY updated_at DESC"
                ).fetchall()
            failure_details = "\\n\\n".join(str(row[0]) for row in rows)
    assert exit_code == 0, failure_details

    paper_root = output_root / "papers" / profile_name
    audit = json.loads(
        (paper_root / "profile_prefilter_audit.json").read_text(encoding="utf-8")
    )
    assert audit["summary"]["matched_figures"] == 1
    assert audit["summary"]["matched_panels"] == 1
    assert any(item["figure_id"] == "F2" for item in audit["skipped_figures"])
    assert any(item["panel_id"] == "P2" for item in audit["skipped_panels"])

    digitization = json.loads(
        (paper_root / "digitization.json").read_text(encoding="utf-8")
    )
    marker_candidates = digitization["extra"]["marker_series_candidates"]
    assert marker_candidates
    assert any(candidate["points"] for candidate in marker_candidates)
    assert all(
        point["point_provenance"] == "DIRECT_MARKER_CENTROID"
        for candidate in marker_candidates
        for point in candidate["points"]
    )
    assert any(
        candidate["extraction_method"] == "DIRECT_MARKER_CENTROID"
        for candidate in marker_candidates
    )
    assert any(
        candidate["extraction_status"] == "DENSE_OVERLAP_UNCERTAIN"
        for candidate in marker_candidates
    )

    bundle_path = paper_root / "causal_ready_bundle.json"
    assert bundle_path.is_file()
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert bundle["bundle_type"] == "CAUSAL_READY_FIGURE_DATA"
    assert bundle["llm_vlm_dependency"] is False
    assert bundle["panel_count"] == 1
    panel = bundle["panels"][0]
    assert panel["shared_controls"]
    regular_series = [
        item for item in panel["series"]
        if not item["series_id"].startswith("marker:")
    ]
    marker_series = [
        item for item in panel["series"]
        if item["series_id"].startswith("marker:")
    ]
    assert len(regular_series) == 2
    assert marker_series
    # Unlabelled marker candidates must not be misrepresented as known treatments.
    assert (
        "series_condition" in panel["contrast_variables"]
        or "series_condition" in panel["unresolved_variables"]
    )
    assert {
        item["conditions"]["rule_bound_conditions"]["series_condition"]["value"]
        for item in regular_series
    } == {"Control", "Treatment"}
    direct_marker_series = [
        item for item in marker_series
        if item["trace_provenance"]["metadata"]["candidate_type"] == "RASTER_MARKER_SERIES"
    ]
    assert direct_marker_series
    direct_points = direct_marker_series[0]["raw_curve"]["points"]
    assert direct_points
    assert all(
        point["point_provenance"] == "DIRECT_MARKER_CENTROID"
        and point["pixel_xy"][0] is not None
        and point["pixel_xy"][1] is not None
        and point["x"] is not None
        and point["y"] is not None
        for point in direct_points
    )
    marker_axis_calibration = direct_marker_series[0]["trace_provenance"]["metadata"]["axis_calibration"]
    assert marker_axis_calibration["x"]["status"] == "CALIBRATED_NUMERIC"
    assert marker_axis_calibration["y"]["status"] == "CALIBRATED_NUMERIC"
    assert any(
        item["trace_provenance"]["point_provenance"] == "DENSE_OVERLAP_UNCERTAIN"
        for item in marker_series
    )

    bound_levels = set()
    for item in regular_series:
        assert item["data_object"]["object_name"].startswith("Series condition:")
        raw_points = item["raw_curve"]["points"]
        assert len(raw_points) == 3
        assert all(point["x"] is not None and point["y"] is not None for point in raw_points)
        conditions = item["conditions"]["rule_bound_conditions"]
        assert conditions["series_condition"]["source_level"] == "SERIES"
        bound_levels.update(
            condition.get("source_level")
            for condition in conditions.values()
            if condition.get("source_level")
        )
        contexts = item["trace_provenance"]["metadata"]["condition_contexts"]
        assert all(contexts[level] for level in ("PAPER", "FIGURE", "PANEL", "SERIES"))
        assert contexts["FIGURE_ID"] == "F1"
        panel_slot = "current_density" if profile_name == "example_azib_ce" else "oxidant_dose"
        assert conditions[panel_slot]["source_level"] == "PANEL"
    assert {"PAPER", "FIGURE", "PANEL", "SERIES"}.issubset(bound_levels)


def test_auto_segmented_panels_use_caption_label_order():
    figure = {
        "panel_segmentation": {
            "caption_panel_labels": ["a", "b"],
        },
    }
    assert pipeline._panel_caption_label(
        {"panel_id": "auto-00", "label": None}, 1, figure
    ) == "a"
    assert pipeline._panel_caption_label(
        {"panel_id": "auto-01", "label": None}, 2, figure
    ) == "b"
    assert pipeline._panel_caption_label(
        {"panel_id": "manual-panel", "label": "c"}, 3, figure
    ) == "c"



def test_external_profile_context_exclusions_prevent_synthesis_values():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    slots = {slot["slot_name"]: slot for slot in profile["condition_slots"]}
    assert slots["temperature"]["context_anchor_patterns"]
    assert slots["temperature"]["context_exclude_patterns"]
    assert slots["electrolyte_concentration"]["context_anchor_patterns"]
    assert slots["electrolyte_concentration"]["context_exclude_patterns"]

    result = bind_conditions(
        profile["condition_slots"],
        {
            "PAPER": (
                "During cycling tests, electrolyte concentration was 0.1 M and "
                "temperature was 25 °C. The precursor was dried at 105 °C and "
                "annealed at 500 °C during synthesis."
            ),
            "FIGURE": "Figure 1 reports cycling performance.",
            "PANEL": "Cycle number versus CE.",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert result["electrolyte_concentration"]["value"] == pytest.approx(0.1)
    assert result["temperature"]["value"] == pytest.approx(25.0)
    assert result["temperature"]["source_level"] == "PAPER"


def test_v53_kernel_has_no_example_profile_vocabulary():
    forbidden = (
        "example_azib_ce", "example_catalysis_kinetics", "coulombic efficiency",
        "initial_concentration", "catalyst_loading", "electrolyte_concentration",
        "current_density", "oxidant_dose", "series_condition",
        "battery", "electrochemical", "coulombic", "catalyst",
        "precursor", "annealed", "electrolyte", "adsorption",
    )
    source_root = ROOT / "src" / "scientific_figure_data"
    # Keep the generic workflow kernel free of example-domain vocabulary.
    # Older benchmark/classifier/semantic modules have pre-existing domain terms
    # and are outside the file-isolated scope of this change.
    kernel_files = (
        "cli.py",
        "scheduler.py",
        "pipeline.py",
        "profiles.py",
        "condition_binding.py",
        "exporter.py",
        "marker_extractor.py",
    )
    offenders = [
        relative_path
        for relative_path in kernel_files
        if any(
            term.casefold() in (source_root / relative_path).read_text(encoding="utf-8").casefold()
            for term in forbidden
        )
    ]
    assert offenders == []
