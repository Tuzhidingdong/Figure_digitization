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


MULTITRACK_PLOT_BOX = (40, 30, 320, 240)


def _write_multitrack_panel_image(path: Path) -> None:
    """Two crossing solid traces, an in-plot legend, and numeric tick labels."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (360, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle(MULTITRACK_PLOT_BOX, outline=(45, 45, 45), width=2)
    red_points = [(60 + t * 4, 215 - t * 3 - t * t * 0.01) for t in range(61)]
    blue_points = [(60 + t * 4, 90 + t * 2 + t * t * 0.02) for t in range(61)]
    draw.line(
        [(round(x), round(y)) for x, y in red_points],
        fill=(215, 40, 50), width=3,
    )
    draw.line(
        [(round(x), round(y)) for x, y in blue_points],
        fill=(40, 80, 205), width=3,
    )
    draw.line([(52, 52), (72, 52)], fill=(215, 40, 50), width=3)
    draw.text((78, 46), "Control", fill=(20, 20, 20))
    draw.line([(52, 74), (72, 74)], fill=(40, 80, 205), width=3)
    draw.text((78, 68), "Treatment", fill=(20, 20, 20))
    for x, text in ((40, "0"), (133, "50"), (226, "100"), (320, "150")):
        draw.text((x - 6, 246), text, fill=(20, 20, 20))
    for y, text in ((240, "0"), (135, "5"), (30, "10")):
        draw.text((20, y - 5), text, fill=(20, 20, 20))
    draw.text((160, 262), "Segment", fill=(20, 20, 20))
    draw.text((4, 120), "Signal", fill=(20, 20, 20))
    image.save(path)


def _multitrack_ocr_rows() -> list[dict]:
    def polygon(x0, y0, x1, y1):
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]

    return [
        {"text": "0", "confidence": 0.96, "polygon": polygon(34, 246, 46, 258)},
        {"text": "50", "confidence": 0.96, "polygon": polygon(127, 246, 139, 258)},
        {"text": "100", "confidence": 0.96, "polygon": polygon(220, 246, 232, 258)},
        {"text": "150", "confidence": 0.96, "polygon": polygon(314, 246, 326, 258)},
        {"text": "0", "confidence": 0.96, "polygon": polygon(20, 235, 32, 245)},
        {"text": "5", "confidence": 0.96, "polygon": polygon(20, 130, 32, 140)},
        {"text": "10", "confidence": 0.96, "polygon": polygon(20, 25, 32, 35)},
        {"text": "Segment", "confidence": 0.94, "polygon": polygon(150, 262, 210, 274)},
        {"text": "Signal", "confidence": 0.94, "polygon": polygon(4, 115, 16, 145)},
        {"text": "Control", "confidence": 0.95, "polygon": polygon(78, 46, 126, 58)},
        {"text": "Treatment", "confidence": 0.95, "polygon": polygon(78, 68, 140, 80)},
    ]



def _profile_fixture(tmp_path: Path, profile_name: str) -> Path:
    if profile_name == "example_azib_ce":
        figure_caption = (
            "Coulombic efficiency versus cycle number; "
            "voltage window 2.5-4.2 V. (a) Current density: 5 mA/g. "
            "Cell configuration Zn‖Cu."
        )
        panel_caption = (
            "Coulombic efficiency versus cycle number; additive concentration 2 mM."
        )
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
    context, pdf_page, *args, profile_name: str | None = None, **kwargs,
):
    assert image_path is not None
    assert panel_id == "P1"
    records = []
    for index, label in enumerate(
        ("Series condition: Control", "Series condition: Treatment")
    ):
        if profile_name == "example_azib_ce":
            y_values = (
                (92.0, 86.0, 80.0, 74.0, 68.0)
                if index == 0 else (92.0, 89.0, 87.0, 85.0, 83.0)
            )
        else:
            y_values = (
                (0.92, 0.86, 0.80, 0.74, 0.68)
                if index == 0 else (0.92, 0.89, 0.87, 0.85, 0.83)
            )
        points = [
            SeriesPoint(
                point_index=point_index,
                x=float(point_index),
                y=value,
                pixel_x=55.0 + point_index * 70.0,
                pixel_y=(
                    175.0
                    - (value / 100.0 if profile_name == "example_azib_ce" else value) * 100.0
                    + index * 10.0
                ),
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
    def extract_for_profile(*args, **kwargs):
        kwargs["profile_name"] = profile_name
        return _fake_extract_panel(*args, **kwargs)

    monkeypatch.setattr(pipeline, "_extract_panel", extract_for_profile)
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
    # Dense-overlap diagnostics remain in digitization.json above, but
    # marker-overlap-* placeholders must not become exported causal series.
    assert not any(
        item["trace_provenance"]["point_provenance"] == "DENSE_OVERLAP_UNCERTAIN"
        for item in marker_series
    )

    bound_levels = set()
    if profile_name == "example_azib_ce":
        first_conditions = regular_series[0]["conditions"]["rule_bound_conditions"]
        assert first_conditions["cycle_count"]["status"] == "NOT_REPORTED"
        assert first_conditions["cell_configuration"]["status"] == "REPORTED"
        assert first_conditions["cell_configuration"]["value"] == "Zn‖Cu"
        assert first_conditions["additive_concentration"]["status"] == "REPORTED"
        assert first_conditions["additive_concentration"]["value"] == 2
        assert first_conditions["additive_concentration"]["unit"] == "mM"
        assert first_conditions["additive_concentration"]["source_level"] == "PANEL"
        assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"

    for item in regular_series:
        assert item["data_object"]["object_name"].startswith("Series condition:")
        raw_points = item["raw_curve"]["points"]
        assert len(raw_points) == 5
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


def test_profile_multitrack_fallback_wires_v5_global_tracks(
    tmp_path: Path, monkeypatch,
):
    """A multi-colour panel with an in-plot legend must reach V5 global tracking."""
    from scientific_figure_data import ocr as ocr_module

    paper_dir = tmp_path / "input" / "multitrack_paper"
    paper_dir.mkdir(parents=True)
    _write_multitrack_panel_image(paper_dir / "panel.png")
    (paper_dir / "main_analysis.txt").write_text(
        "The measurement protocol used a constant signal gain of 2 during testing.",
        encoding="utf-8",
    )
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps({
            "figures": [{
                "figure_id": "F1",
                "caption": "Multi-track response of two samples.",
                "panels": [{
                    "panel_id": "P1",
                    "panel_label": "a",
                    "caption": "Multi-track response panel.",
                    "x_axis_label": "Segment",
                    "y_axis_label": "Signal",
                    "image_path": "panel.png",
                }],
            }],
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    profile_path = tmp_path / "multitrack_profile.yaml"
    profile_path.write_text(
        "profile_id: test_v5_multitrack\n"
        'version: "1.0"\n'
        "target_selection:\n"
        "  caption_include_patterns:\n"
        "    - '(?i)multi-track\\s+response'\n"
        "chart_morphology:\n"
        "  continuous_line: true\n"
        "  marker_line: false\n"
        "  scatter: false\n"
        "  dual_y_allowed: false\n"
        "condition_slots:\n"
        "  - slot_name: sample_group\n"
        "    value_type: categorical\n"
        "    unit_patterns: []\n"
        "    extraction_regexes:\n"
        "      - '(?i)(?P<value>Control|Treatment)'\n"
        "    inheritance_scope: series\n"
        "    required: false\n"
        "    explicit_absent_patterns: []\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        ocr_module, "run_ocr",
        lambda image_path: [dict(row) for row in _multitrack_ocr_rows()],
    )
    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", _InlineExecutor)
    output_root = tmp_path / "output"

    exit_code = main([
        "run", "--input-root", str(paper_dir.parent),
        "--output-root", str(output_root), "--all", "--workers", "1",
        "--profile", str(profile_path), "--ocr",
    ])
    assert exit_code == 0

    paper_root = output_root / "papers" / "multitrack_paper"
    digitization = json.loads(
        (paper_root / "digitization.json").read_text(encoding="utf-8")
    )
    v5_series = [
        item for item in digitization["series"]
        if item["extraction_method"] == "V5_GLOBAL_MULTITRACK_RASTER"
    ]
    candidate_series = [
        item for item in v5_series
        if item["metadata"]["v5_multitrack"]["track_status"] == "CANDIDATE_REVIEW"
    ]
    assert len(candidate_series) == 2
    for item in v5_series:
        metadata = item["metadata"]
        assert "axis_text_evidence" in metadata
        assert isinstance(metadata["axis_margin_strip_ocr_rescue"], bool)
        assert isinstance(metadata["axis_margin_strip_ocr_rescue_new_tick_count"], int)
        assert isinstance(metadata["axis_margin_strip_ocr_rescue_diagnostics"], dict)
        track_context = metadata["v5_multitrack"]
        assert item["points_count"] > 0
        assert track_context["generated_pixels"] == 0
        assert track_context["interpolated_pixels"] == 0
        assert item["review_state"] == "NEEDS_REVIEW"
        assert any(
            evidence["color_detection_reason"] == "MULTIPLE_CHROMATIC_FAMILIES"
            or evidence["color_detection_status"] == "MULTIPLE_CHROMATIC_FAMILIES"
            for evidence in track_context["trigger_evidence"]
        )
    assert {item["metadata"]["legend_label"] for item in candidate_series} == {
        "Control", "Treatment",
    }

    import csv

    csv_path = paper_root / "series" / "F1__P1" / "panel_series.csv"
    with csv_path.open("r", newline="", encoding="utf-8") as handle:
        csv_rows = list(csv.DictReader(handle))
    for item in v5_series:
        rows = [row for row in csv_rows if row["series_id"] == item["series_id"]]
        assert len(rows) == item["points_count"]
        pixel_x = [float(row["pixel_x"]) for row in rows]
        pixel_y = [float(row["pixel_y"]) for row in rows]
        assert all(value.is_integer() for value in pixel_x + pixel_y)
        assert pixel_x == sorted(pixel_x)
        assert len(set(zip(pixel_x, pixel_y))) == len(rows)

    bundle = json.loads(
        (paper_root / "causal_ready_bundle.json").read_text(encoding="utf-8")
    )
    assert bundle["panel_count"] == 1
    panel = bundle["panels"][0]
    bundle_v5_series = [
        item for item in panel["series"]
        if item["trace_provenance"]["extraction_method"]
        == "V5_GLOBAL_MULTITRACK_RASTER"
    ]
    assert len(bundle_v5_series) == 2
    assert {
        item["panel_contrast_group_id"] for item in panel["series"]
    } == {panel["panel_contrast_group_id"]}
    for item in bundle_v5_series:
        points = item["raw_curve"]["points"]
        assert points
        assert all(
            isinstance(point["x"], (int, float))
            and isinstance(point["y"], (int, float))
            and point["pixel_xy"][0] is not None
            and point["pixel_xy"][1] is not None
            for point in points
        )
    assert "sample_group" in panel["contrast_variables"]
    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"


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
                "During material synthesis, the powder was held at 65 °C and "
                "the preparation voltage window was 1.0-1.5 V. The electrochemical "
                "cycling protocol used electrolyte concentration 0.1 M, "
                "temperature 25 °C, and voltage window 2.5-4.2 V."
            ),
            "FIGURE": "Figure 1 reports cycling performance with voltage window 2.5-4.2 V.",
            "PANEL": "Cycle number versus CE.",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert result["electrolyte_concentration"]["value"] == pytest.approx(0.1)
    assert result["temperature"]["value"] == pytest.approx(25.0)
    assert result["temperature"]["source_level"] == "PAPER"
    assert result["voltage_window"]["value"] == "2.5-4.2"
    assert result["voltage_window"]["unit"] == "V"
    assert result["voltage_window"]["source_level"] == "FIGURE"

    unanchored = bind_conditions(
        profile["condition_slots"],
        {
            "PAPER": (
                "The sample was dried at 65 °C. A non-electrochemical "
                "instrument range was 1.0-1.5 V."
            ),
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F2",
        },
    )
    assert unanchored["temperature"]["status"] == "NOT_REPORTED"
    assert unanchored["voltage_window"]["status"] == "NOT_REPORTED"


def test_v53_kernel_has_no_example_profile_vocabulary():
    forbidden = (
        "example_azib_ce", "example_catalysis_kinetics", "coulombic efficiency",
        "initial_concentration", "catalyst_loading", "electrolyte_concentration",
        "current_density", "oxidant_dose", "series_condition",
        "battery", "electrochemical", "coulombic", "catalyst",
        "precursor", "annealed", "electrolyte", "adsorption",
        "cell_configuration", "additive_concentration",
        "ambient_temperature_reported", "ZnSO4", "room temperature",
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



def test_external_profile_rejects_parenthetical_and_range_endpoint_temperature_values():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    slots = profile["condition_slots"]

    parenthetical_range = bind_conditions(
        slots,
        {
            "PAPER": "Temperatures (45–65 °C), which can obtain the charge.",
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert parenthetical_range["temperature"]["status"] == "NOT_REPORTED"

    range_endpoint = bind_conditions(
        slots,
        {
            "PAPER": "Cycling tests were performed over 45–65 °C.",
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
            "FIGURE_ID": "F1",
        },
    )
    assert range_endpoint["temperature"]["status"] == "NOT_REPORTED"




def test_unlabelled_auto_frame_receives_unique_profile_caption_subclause():
    from scientific_figure_data.profiles import match_panel_ocr_evidence

    caption = (
        "Figure 4. a) Target metric at 5 mA cm-2, 1 mAh cm-2. "
        "b) Other test at 1 mA cm-2, 0.5 mAh cm-2."
    )
    profile = {
        "target_selection": {
            "caption_include_patterns": [r"\bTarget metric\b"],
            "caption_exclude_patterns": [r"\bExcluded\b"],
            "x_axis_patterns": [],
            "y_axis_patterns": [],
            "expected_units": [],
        }
    }
    panel_ocr_match = match_panel_ocr_evidence(
        ["Target metric", "Current density", "Areal capacity"], profile,
    )
    assert panel_ocr_match["positive_match"] is True

    panel_clause, provenance = pipeline._resolve_profile_matched_panel_caption_clause(
        caption, "", "auto-frame-01", profile, panel_ocr_match,
    )
    assert panel_clause.startswith("Target metric")
    assert provenance == "PROFILE_MATCHED_SUBCLAUSE"

    slots = [
        {
            "name": "current_density",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mA\s*cm-2)",
            "inheritance_scope": "panel",
        },
        {
            "name": "areal_capacity",
            "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mAh\s*cm-2)",
            "inheritance_scope": "panel",
        },
    ]
    bindings = bind_conditions(
        slots,
        {
            "PAPER": "",
            "FIGURE": caption,
            "PANEL": f"{provenance}: {panel_clause}",
            "SERIES": "",
            "FIGURE_ID": "F4",
        },
    )
    assert bindings["current_density"]["status"] == "REPORTED"
    assert bindings["current_density"]["value"] == 5
    assert bindings["current_density"]["source_level"] == "PANEL"
    assert bindings["areal_capacity"]["status"] == "REPORTED"
    assert bindings["areal_capacity"]["value"] == 1
    assert bindings["areal_capacity"]["source_level"] == "PANEL"
    assert all(item["status"] != "CONFLICTING_EVIDENCE" for item in bindings.values())


def test_unlabelled_auto_frame_does_not_guess_when_multiple_caption_clauses_match():
    from scientific_figure_data.profiles import match_panel_ocr_evidence

    caption = (
        "Figure 4. a) Target metric at 5 mA cm-2. "
        "b) Target metric at 1 mA cm-2."
    )
    profile = {
        "target_selection": {
            "caption_include_patterns": [r"\bTarget metric\b"],
            "caption_exclude_patterns": [],
            "x_axis_patterns": [],
            "y_axis_patterns": [],
            "expected_units": [],
        }
    }
    panel_ocr_match = match_panel_ocr_evidence(["Target metric"], profile)
    clause, provenance = pipeline._resolve_profile_matched_panel_caption_clause(
        caption, "", "auto-frame-02", profile, panel_ocr_match,
    )
    assert clause == ""
    assert provenance is None



def test_truncated_plot_box_right_extension_requires_continuous_bottom_axis(
    tmp_path: Path,
):
    from PIL import Image, ImageDraw
    from scientific_figure_data.plot_region import extend_truncated_plot_box_right

    image_path = tmp_path / "continuous-bottom-axis.png"
    image = Image.new("RGB", (760, 348), "white")
    draw = ImageDraw.Draw(image)
    draw.line((38, 50, 348, 50), fill=(25, 25, 25), width=2)
    draw.line((38, 50, 38, 298), fill=(25, 25, 25), width=2)
    # Three missing pixels are tolerated; larger inter-panel gutters are not.
    draw.line((38, 298, 400, 298), fill=(25, 25, 25), width=2)
    draw.line((404, 298, 647, 298), fill=(25, 25, 25), width=2)
    draw.line((647, 50, 647, 298), fill=(25, 25, 25), width=2)
    image.save(image_path)
    diagnostics = {}

    extended = extend_truncated_plot_box_right(
        image_path, (38, 50, 348, 298), diagnostics=diagnostics,
    )
    assert extended[:2] == (38, 50)
    assert extended[2] == pytest.approx(647, abs=1)
    assert extended[3] == 298
    assert diagnostics["right_axis_continuation_extended"] is True
    assert diagnostics["right_axis_continuation_far_right"] == pytest.approx(647, abs=1)

    twin_path = tmp_path / "parallel-frames-with-gutter.png"
    twin = Image.new("RGB", (760, 348), "white")
    twin_draw = ImageDraw.Draw(twin)
    twin_draw.line((38, 50, 330, 50), fill=(25, 25, 25), width=2)
    twin_draw.line((38, 50, 38, 298), fill=(25, 25, 25), width=2)
    twin_draw.line((38, 298, 330, 298), fill=(25, 25, 25), width=2)
    twin_draw.line((351, 50, 647, 50), fill=(25, 25, 25), width=2)
    twin_draw.line((351, 50, 351, 298), fill=(25, 25, 25), width=2)
    twin_draw.line((351, 298, 647, 298), fill=(25, 25, 25), width=2)
    twin_draw.line((647, 50, 647, 298), fill=(25, 25, 25), width=2)
    twin.save(twin_path)

    twin_diagnostics = {}
    unchanged = extend_truncated_plot_box_right(
        twin_path, (38, 50, 330, 298), diagnostics=twin_diagnostics,
    )
    assert unchanged == (38, 50, 330, 298)
    assert "right_axis_continuation_extended" not in twin_diagnostics


def test_ultra_wide_axis_strip_is_tiled_and_polygons_map_to_panel_pixels(
    tmp_path: Path,
):
    from PIL import Image
    from scientific_figure_data.pipeline import _run_axis_margin_strip_ocr

    image_path = tmp_path / "ultra-wide-x-strip.png"
    Image.new("RGB", (760, 348), "white").save(image_path)
    plot_box = (38, 50, 348, 234)
    expected_strip = (0, 219, 760, 289)
    expected_centers = [120.0, 255.0, 380.0, 650.0]
    tile_lefts = [0, 239, 478]
    tile_width = 282
    ocr_calls = []

    def fake_ocr(strip_path: Path):
        tile_index = len(ocr_calls)
        tile_left = tile_lefts[tile_index]
        with Image.open(strip_path) as tile:
            assert tile.size == (round((tile_width + 40) * 3.0), round((70 + 40) * 3.0))
            ocr_calls.append(tile.size)
        rows = []
        for center_x in expected_centers:
            if not tile_left <= center_x <= tile_left + tile_width:
                continue
            polygon = [
                [center_x - 2, 252.0 - 2],
                [center_x + 2, 252.0 - 2],
                [center_x + 2, 252.0 + 2],
                [center_x - 2, 252.0 + 2],
            ]
            rows.append({
                "text": f"tick-{int(center_x)}",
                "confidence": 0.99,
                "polygon": [
                    [
                        (point[0] - tile_left + 20.0) * 3.0,
                        (point[1] - expected_strip[1] + 20.0) * 3.0,
                    ]
                    for point in polygon
                ],
            })
        return rows

    rescued, diagnostics = _run_axis_margin_strip_ocr(
        image_path, plot_box, ["x"], ocr_runner=fake_ocr,
    )
    assert diagnostics["status"] == "APPLIED"
    strip = diagnostics["strips"][0]
    assert strip["bbox_pixels"] == list(expected_strip)
    assert strip["tile_count"] == 3
    assert strip["tiling"] == "HORIZONTAL_OVERLAP"
    assert strip["overlap_fraction"] == 0.15
    assert len(ocr_calls) == 3
    assert all(tile["white_padding_pixels"] == 20 for tile in strip["tiles"])
    assert all(tile["upscale"] == 3.0 for tile in strip["tiles"])
    assert all(
        tuple(tile["scaled_size"]) == tuple(ocr_calls[index])
        for index, tile in enumerate(strip["tiles"])
    )
    assert strip["record_count"] == 4
    assert strip["duplicate_record_count"] == 1
    assert len(rescued) == 4

    by_text = {row["text"]: row for row in rescued}
    for center_x in expected_centers:
        polygon = by_text[f"tick-{int(center_x)}"]["polygon"]
        expected_polygon = [
            [center_x - 2, 250.0],
            [center_x + 2, 250.0],
            [center_x + 2, 254.0],
            [center_x - 2, 254.0],
        ]
        for actual_point, expected_point in zip(polygon, expected_polygon):
            assert actual_point == pytest.approx(expected_point, abs=1e-6)
        center = (
            sum(point[0] for point in polygon) / len(polygon),
            sum(point[1] for point in polygon) / len(polygon),
        )
        assert center == pytest.approx((center_x, 252.0), abs=1e-6)
        assert by_text[f"tick-{int(center_x)}"]["axis_margin_strip"] == "x"

@pytest.mark.parametrize("axis", ("x", "y"))
def test_axis_margin_strip_ocr_rescue_upscales_and_maps_numeric_ticks(
    tmp_path: Path, axis: str,
):
    from PIL import Image
    from scientific_figure_data.axis_text import extract_numeric_axis_anchors
    from scientific_figure_data.calibration import fit_linear_axis

    image_path = tmp_path / f"synthetic-{axis}.png"
    Image.new("RGB", (360, 280), "white").save(image_path)
    plot_box = (60, 30, 300, 220)
    upscale = 2.5

    if axis == "x":
        bounds = (7, 205, 360, 277)
        original_centers = [(115.0, 235.0), (245.0, 235.0)]
        anchor_key = "x_anchors"
    else:
        bounds = (7, 23, 146, 227)
        original_centers = [(50.0, 70.0), (50.0, 170.0)]
        anchor_key = "y_left_anchors"

    if axis == "x":
        tile_bounds = [(7, 205, 198, 277), (169, 205, 360, 277)]
    else:
        tile_bounds = [bounds]
    ocr_call_index = 0

    def fake_ocr(strip_path: Path):
        nonlocal ocr_call_index
        tile = tile_bounds[ocr_call_index]
        ocr_call_index += 1
        with Image.open(strip_path) as strip:
            assert strip.width == round((tile[2] - tile[0] + 40) * upscale)
            assert strip.height == round((tile[3] - tile[1] + 40) * upscale)
        rows = []
        for (center_x, center_y), value in zip(original_centers, ("0", "10")):
            if not tile[0] <= center_x <= tile[2]:
                continue
            polygon = [
                [center_x - 2, center_y - 2],
                [center_x + 2, center_y - 2],
                [center_x + 2, center_y + 2],
                [center_x - 2, center_y + 2],
            ]
            rows.append({
                "text": value,
                "confidence": 0.99,
                "polygon": [
                    [
                        (point[0] - tile[0] + 20) * upscale,
                        (point[1] - tile[1] + 20) * upscale,
                    ]
                    for point in polygon
                ],
            })
        return rows

    rescued_rows, diagnostics = pipeline._run_axis_margin_strip_ocr(
        image_path, plot_box, [axis], ocr_runner=fake_ocr, upscale=upscale,
    )
    assert diagnostics["status"] == "APPLIED"
    assert diagnostics["rescued_ocr_record_count"] == 2
    assert diagnostics["strips"][0]["bbox_pixels"] == list(bounds)
    assert diagnostics["strips"][0]["upscale"] == upscale
    assert diagnostics["strips"][0]["white_padding_pixels"] == 20
    if axis == "x":
        assert diagnostics["strips"][0]["tile_count"] == 2
        assert diagnostics["strips"][0]["tiling"] == "HORIZONTAL_OVERLAP"
        assert all(tile["upscale"] == upscale for tile in diagnostics["strips"][0]["tiles"])

    for row, expected in zip(rescued_rows, original_centers):
        polygon = row["polygon"]
        center = (
            sum(point[0] for point in polygon) / len(polygon),
            sum(point[1] for point in polygon) / len(polygon),
        )
        assert center == pytest.approx(expected, abs=1e-6)
        assert row["axis_margin_strip"] == axis

    evidence = extract_numeric_axis_anchors(rescued_rows, plot_box)
    assert len(evidence[anchor_key]) == 2
    calibration = fit_linear_axis(axis, evidence[anchor_key], None)
    assert calibration.status == "CALIBRATED_NUMERIC"



def test_acsami_frame01_inner_left_y_gutter_calibrates_without_central_noise():
    from scientific_figure_data.axis_text import extract_numeric_axis_anchors
    from scientific_figure_data.calibration import fit_linear_axis

    plot_box = (21, 29, 152, 250)

    def numeric_row(text: str, center_x: float, center_y: float):
        half_width, half_height = 5.0, 4.0
        return {
            "text": text,
            "confidence": 0.99,
            "polygon": [
                [center_x - half_width, center_y - half_height],
                [center_x + half_width, center_y - half_height],
                [center_x + half_width, center_y + half_height],
                [center_x - half_width, center_y + half_height],
            ],
        }

    rows = [
        numeric_row(value, 64.5, pixel_y)
        for value, pixel_y in zip(
            ("120", "90", "60", "30", "0"),
            (45.0, 75.0, 105.0, 135.0, 165.0),
        )
    ]
    rows.extend([
        numeric_row("777", 100.0, 60.0),
        numeric_row("999", 100.0, 105.0),
        numeric_row("1234", 100.0, 155.0),
    ])

    extracted = extract_numeric_axis_anchors(rows, plot_box)

    assert [item["value"] for item in extracted["y_left_anchors"]] == [
        120.0, 90.0, 60.0, 30.0, 0.0,
    ]
    assert extracted["y_right_anchors"] == []
    assert extracted["diagnostics"]["y_left"]["vertical_column_aligned"] is True
    calibration = fit_linear_axis("y", extracted["y_left_anchors"], None)
    assert calibration.status == "CALIBRATED_NUMERIC"


def test_native_single_character_numeric_glyphs_merge_and_calibrate():
    from scientific_figure_data.axis_text import extract_native_numeric_axis_anchors
    from scientific_figure_data.calibration import fit_linear_axis

    objects = []

    def add_text(text: str, bounds: tuple[float, float, float, float]):
        objects.append({
            "object_type": "TEXT",
            "object_index": len(objects),
            "text": text,
            "bounds_pdf": list(bounds),
            "font_size": 8.0,
            "font_name": "Arial",
        })

    add_text("0", (38.0, 22.0, 42.0, 28.0))

    def add_glyph_label(text: str, center_x: float):
        glyph_width, glyph_gap = 4.0, 0.5
        total_width = len(text) * glyph_width + (len(text) - 1) * glyph_gap
        left = center_x - total_width / 2.0
        for character in text:
            add_text(character, (left, 22.0, left + glyph_width, 28.0))
            left += glyph_width + glyph_gap

    add_glyph_label("100", 90.0)
    add_glyph_label("200", 140.0)

    extracted = extract_native_numeric_axis_anchors(
        {"objects": objects},
        (21.0, 30.0, 152.0, 250.0),
        {
            "crop_left_pdf": 0.0,
            "crop_top_pdf": 300.0,
            "render_scale": 1.0,
        },
    )

    assert [item["value"] for item in extracted["x_anchors"]] == [
        0.0, 100.0, 200.0,
    ]
    assert any(
        evidence["text"] == "100"
        and evidence.get("merged_numeric_glyphs") is True
        for evidence in extracted["x_evidence"]
    )
    calibration = fit_linear_axis("x", extracted["x_anchors"], None)
    assert calibration.status == "CALIBRATED_NUMERIC"


def test_robust_monotonic_subset_rejects_equal_competing_numeric_scales():
    from scientific_figure_data.axis_text import _robust_monotonic_subset

    items = []
    for pixel in range(8):
        if pixel % 2 == 0:
            value = 5.0 * (pixel // 2)
        else:
            value = 100.0 + 10.0 * ((pixel - 1) // 2)
        items.append({
            "pixel": float(pixel),
            "value": value,
            "evidence": {"text": str(value), "confidence": 0.99},
        })

    selected, diagnostics = _robust_monotonic_subset(
        items, min_confidence=0.90,
    )

    assert selected == []
    assert diagnostics["multi_scale_ambiguity"] is True
    assert diagnostics["status"] == "AMBIGUOUS_SLOPE_SCALE_COMPETITION"
    assert [cluster["support_count"] for cluster in diagnostics["slope_clusters"][:2]] == [
        4, 4,
    ]


def test_post_ocr_sibling_filter_limits_causal_bundle_and_preserves_no_hit_figures(
    tmp_path: Path,
):
    from types import SimpleNamespace
    from scientific_figure_data.exporter import export_causal_ready_bundle
    from scientific_figure_data.profiles import match_panel_ocr_evidence

    profile = load_task_profile("example_azib_ce")
    paper_id, figure_id = "panel-filter-paper", "F1"
    paper_output = tmp_path / "output" / "papers" / paper_id
    panel_ids = ("auto-frame-01", "auto-frame-02", "auto-frame-03")
    ocr_texts = (
        ["Potential (V)", "Time (s)"],
        ["Coulombic efficiency (%)", "Cycle number"],
        ["Impedance (ohm)", "Frequency (Hz)"],
    )
    panels = [
        {
            "figure_id": figure_id,
            "panel_id": panel_id,
            "panel_label": panel_id,
            "status": "EXTRACTED",
            "matched_panel_labels": [],
            "profile_ocr_evidence": match_panel_ocr_evidence(texts, profile),
        }
        for panel_id, texts in zip(panel_ids, ocr_texts)
    ]
    records = [
        SimpleNamespace(
            figure_id=figure_id, panel_id=panel_id, series_id=f"series-{index}",
        )
        for index, panel_id in enumerate(panel_ids, 1)
    ]
    marker_candidates = [
        {"figure_id": figure_id, "panel_id": panel_ids[0], "candidate_id": "drop"}
    ]
    comparisons = [
        {"figure_id": figure_id, "panel_id": panel_id}
        for panel_id in panel_ids
    ]
    for panel_id in panel_ids:
        (paper_output / "series" / f"{figure_id}__{panel_id}").mkdir(parents=True)
        (paper_output / "series" / f"{figure_id}__{panel_id}" / "panel_series.csv").write_text(
            "series_id,point_index\nplaceholder,0\n", encoding="utf-8"
        )

    diagnostics = pipeline._filter_profile_sibling_panels(
        panels, records, marker_candidates, comparisons, paper_output,
    )
    assert {item.panel_id for item in records} == {panel_ids[1]}
    assert marker_candidates == []
    assert [item["panel_id"] for item in comparisons] == [panel_ids[1]]
    assert [
        panel["status"] for panel in panels
    ] == [
        "SKIPPED_NON_TARGET_SIBLING_PANEL",
        "EXTRACTED",
        "SKIPPED_NON_TARGET_SIBLING_PANEL",
    ]
    assert not (paper_output / "series" / f"{figure_id}__{panel_ids[0]}").exists()
    assert not (paper_output / "series" / f"{figure_id}__{panel_ids[2]}").exists()
    assert diagnostics[0]["skipped_panel_ids"] == [panel_ids[0], panel_ids[2]]

    # The exporter receives only surviving series and canonical point files.
    output_root = tmp_path / "output"
    kept = records[0]
    target_dir = paper_output / "series" / f"{figure_id}__{panel_ids[1]}"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "panel_series.csv").write_text(
        "series_id,point_index,path_segment_index,x_value,x_label,y_value,"
        "pixel_x,pixel_y,y_axis_side,y_mapping_status\n"
        f"{kept.series_id},0,0,0,,0.1,10,20,LEFT,CALIBRATED\n"
        f"{kept.series_id},1,0,1,,0.2,20,30,LEFT,CALIBRATED\n",
        encoding="utf-8",
    )
    (paper_output / "digitization.json").write_text(
        json.dumps({"extra": {"marker_series_candidates": []}}),
        encoding="utf-8",
    )

    class _FilteredCatalog:
        def iter_query_series(self, filters, batch_size=250):
            return iter([{
                "paper_id": paper_id,
                "figure_id": figure_id,
                "panel_id": kept.panel_id,
                "series_id": kept.series_id,
                "measurement_id": "measurement-1",
                "label": "target",
                "technique": None,
                "domain": None,
                "extraction_method": "SYNTHETIC",
                "extraction_status": "EXTRACTED",
                "qc_status": "PROVISIONAL_UNCALIBRATED",
                "review_state": "NEEDS_REVIEW",
                "y_axis_side": "LEFT",
                "metadata_json": "{}",
            }])

        def series_associations(self, series_id):
            return {}

    bundle_result = export_causal_ready_bundle(
        _FilteredCatalog(), output_root, paper_output, condition_slots=[],
    )
    bundle = bundle_result["bundle"]
    assert bundle["panel_count"] == 1
    assert [panel["panel_id"] for panel in bundle["panels"]] == [panel_ids[1]]
    assert (paper_output / "causal_ready_bundle.json").is_file()

    # With no positive OCR panel in the figure, retain all siblings.
    no_hit_panels = [
        {
            "figure_id": "F2", "panel_id": panel_id, "status": "EXTRACTED",
            "profile_ocr_evidence": {"positive_match": False},
        }
        for panel_id in ("auto-frame-a", "auto-frame-b")
    ]
    no_hit_records = [
        SimpleNamespace(figure_id="F2", panel_id=panel["panel_id"])
        for panel in no_hit_panels
    ]
    no_hit_diagnostics = pipeline._filter_profile_sibling_panels(
        no_hit_panels, no_hit_records, [], [], paper_output,
    )
    assert len(no_hit_records) == 2
    assert all(panel["status"] == "EXTRACTED" for panel in no_hit_panels)
    assert no_hit_diagnostics[0]["status"] == "PRESERVED_NO_POSITIVE_OCR_MATCH"

def test_widened_x_strip_rescue_feeds_merged_numeric_tick_splitter(tmp_path: Path):
    from PIL import Image
    from scientific_figure_data.axis_text import extract_numeric_axis_anchors

    image_path = tmp_path / "widened-x-strip-merged-ticks.png"
    Image.new("RGB", (360, 400), "white").save(image_path)
    plot_box = (60, 30, 300, 300)
    strip_bounds = (7, 278, 360, 381)
    scale = 2.5

    def fake_ocr(strip_path: Path):
        with Image.open(strip_path) as strip:
            assert strip.size == (982, 358)
        source_polygon = [
            [80, 303], [280, 303], [280, 313], [80, 313],
        ]
        return [{
            "text": "0 10 20",
            "confidence": 0.99,
            "polygon": [
                [
                    (point[0] - strip_bounds[0] + 20) * scale,
                    (point[1] - strip_bounds[1] + 20) * scale,
                ]
                for point in source_polygon
            ],
        }]

    rescued_rows, diagnostics = pipeline._run_axis_margin_strip_ocr(
        image_path, plot_box, ["x"], ocr_runner=fake_ocr, upscale=scale,
    )
    assert diagnostics["status"] == "APPLIED"
    assert diagnostics["strips"][0]["bbox_pixels"] == list(strip_bounds)
    assert diagnostics["strips"][0]["white_padding_pixels"] == 20
    assert diagnostics["rescued_ocr_record_count"] == 1
    assert rescued_rows[0]["axis_margin_strip"] == "x"

    # The rescued OCR polygon is mapped back to source-panel coordinates and
    # passed straight into T32's merged-label splitter / strict row validator.
    anchors = extract_numeric_axis_anchors(rescued_rows, plot_box)
    assert [item["value"] for item in anchors["x_anchors"]] == [0, 10, 20]
    assert [item["pixel"] for item in anchors["x_anchors"]] == pytest.approx(
        [113.3333333333, 180.0, 246.6666666667], abs=1e-6,
    )


def test_primary_target_guard_controls_caption_injection_and_sibling_retention(
    tmp_path: Path,
):
    from types import SimpleNamespace
    from scientific_figure_data.profiles import match_panel_ocr_evidence

    caption = (
        "Figure 4. a) Coulombic efficiency at 100 cycles. "
        "b) Voltage profile at 10 cycles."
    )
    profile = {
        "target_selection": {
            "require_primary_target_match": True,
            "caption_include_patterns": [r"(?i)coulombic\s+efficienc(?:y|ies)"],
            "caption_exclude_patterns": [],
            "x_axis_patterns": [r"(?i)cycle\s+number"],
            "y_axis_patterns": [],
            "expected_units": [],
        }
    }
    primary_match = match_panel_ocr_evidence(
        ["Coulombic efficiency", "Cycle number"], profile,
    )
    axis_only_match = match_panel_ocr_evidence(["Cycle number"], profile)
    assert primary_match["positive_match"] is True
    assert primary_match["has_primary_target_match"] is True
    assert axis_only_match["positive_match"] is False
    assert axis_only_match["status"] == "NO_PRIMARY_TARGET_MATCH"

    panels = [
        {
            "figure_id": "F4",
            "panel_id": "auto-frame-01",
            "status": "EXTRACTED",
            "profile_ocr_evidence": primary_match,
        },
        {
            "figure_id": "F4",
            "panel_id": "auto-frame-02",
            "status": "EXTRACTED",
            "profile_ocr_evidence": axis_only_match,
        },
    ]
    series = [
        SimpleNamespace(figure_id="F4", panel_id="auto-frame-01"),
        SimpleNamespace(figure_id="F4", panel_id="auto-frame-02"),
    ]
    diagnostics = pipeline._filter_profile_sibling_panels(
        panels, series, [], [], tmp_path,
    )
    assert [item.panel_id for item in series] == ["auto-frame-01"]
    assert panels[0]["status"] == "EXTRACTED"
    assert panels[1]["status"] == "SKIPPED_NON_TARGET_SIBLING_PANEL"
    assert diagnostics[0]["skipped_panel_ids"] == ["auto-frame-02"]

    clause, provenance = pipeline._resolve_profile_matched_panel_caption_clause(
        caption, "", "auto-frame-01", profile, primary_match,
    )
    assert clause == "Coulombic efficiency at 100 cycles"
    assert provenance == "PROFILE_MATCHED_SUBCLAUSE"
    rejected_clause, rejected_provenance = (
        pipeline._resolve_profile_matched_panel_caption_clause(
            caption, "", "auto-frame-02", profile, axis_only_match,
        )
    )
    assert rejected_clause == ""
    assert rejected_provenance is None
