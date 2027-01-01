from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from scientific_figure_data.axis_recovery import (
    apply_shared_column_x_axis_inheritance,
    figure_axis_recovery_geometry,
    has_vlm_axis_side_candidates,
    run_figure_outer_margin_tick_rescue,
    shared_column_x_axis_transform,
)
from scientific_figure_data.models import AxisAnchor, AxisCalibration
from scientific_figure_data.pipeline import (
    _equivalent_dual_y_axis_side,
    _profile_selects_panel_for_extracted_records,
    _read_and_apply_panel_semantics,
    _resolve_vlm_panel_axis_sides,
    _stitch_calibrated_branch_series,
)


def _calibration(slope: float = 0.5, intercept: float = 1.0, *, unit: str | None = "s"):
    return {
        "axis": "x",
        "unit": unit,
        "slope": slope,
        "intercept": intercept,
        "status": "CALIBRATED_NUMERIC",
        "anchors": [
            {"pixel": 10.0, "value": slope * 10.0 + intercept},
            {"pixel": 110.0, "value": slope * 110.0 + intercept},
        ],
    }


def _record(*, x_calibration=None, points=None, x_label=None, x_unit=None, y_calibration=None):
    metadata = {
        "x_calibration": x_calibration,
        "y_calibration": y_calibration,
        "y_axis_calibrations": {},
    }
    return SimpleNamespace(
        paper_id="paper",
        figure_id="figure",
        panel_id="target",
        series_id="series",
        x_label=x_label,
        y_label=None,
        x_unit=x_unit,
        y_unit=None,
        y_axis_side="UNASSIGNED",
        metadata=metadata,
        points=list(points or []),
    )


def test_shared_x_transform_accepts_lower_same_column_and_rejects_side_by_side_or_overlap():
    target = (100.0, 30.0, 300.0, 150.0)
    donor = (100.0, 220.0, 300.0, 340.0)

    assert shared_column_x_axis_transform(target, donor, 20, 10) == 10
    assert shared_column_x_axis_transform(
        target, (110.0, 220.0, 310.0, 340.0), 20, 10
    ) is None
    assert shared_column_x_axis_transform(
        target, (100.0, 120.0, 300.0, 240.0), 20, 10
    ) is None
    assert shared_column_x_axis_transform(
        target, (100.0, 220.0, 300.0, 340.0), 20, 10
    ) == 10


def test_shared_x_inheritance_maps_original_pixels_and_reuses_nearest_donor():
    target_record = _record(
        points=[
            SimpleNamespace(pixel_x=12.0, pixel_y=4.0, x=None, y=None),
            SimpleNamespace(pixel_x=32.0, pixel_y=8.0, x=None, y=None),
        ],
        y_calibration={
            "status": "CALIBRATED_NUMERIC", "slope": 2.0, "intercept": 3.0,
        },
    )
    target_geometry = {
        "crop_origin": (20.0, 0.0),
        "plot_box": (100.0, 30.0, 200.0, 150.0),
        "source_image_sha256": "same-image",
    }
    near = {
        "panel_id": "lower-near",
        "crop_origin": (10.0, 200.0),
        "plot_box": (100.0, 220.0, 200.0, 340.0),
        "source_image_sha256": "same-image",
        "x_calibration": _calibration(0.5, 1.0),
        "x_label": "Time",
        "x_unit": "s",
    }
    far = {
        **near,
        "panel_id": "lower-far",
        "plot_box": (100.0, 400.0, 200.0, 520.0),
        "x_calibration": _calibration(2.0, 10.0),
    }

    assert apply_shared_column_x_axis_inheritance(
        [target_record], [far, near], target_geometry
    ) == 1
    assert [point.x for point in target_record.points] == [12.0, 22.0]
    assert [point.y for point in target_record.points] == [11.0, 19.0]
    assert target_record.x_label == "Time"
    assert target_record.x_unit == "s"
    assert target_record.metadata["x_calibration"]["intercept"] == 6.0
    assert target_record.metadata["x_calibration"]["calibration_source"] == (
        "SHARED_COLUMN_X_AXIS_INHERITANCE"
    )
    assert target_record.metadata["x_calibration_donor_panel_id"] == "lower-near"


def test_shared_x_inheritance_fails_closed_for_wrong_column_figure_or_axis_title():
    target_geometry = {
        "crop_origin": (20.0, 0.0),
        "plot_box": (100.0, 30.0, 200.0, 150.0),
        "source_image_sha256": "same-image",
    }
    base_donor = {
        "panel_id": "lower",
        "crop_origin": (10.0, 200.0),
        "plot_box": (100.0, 220.0, 200.0, 340.0),
        "source_image_sha256": "same-image",
        "x_calibration": _calibration(),
        "x_label": "Time",
        "x_unit": "s",
    }

    wrong_column = {**base_donor, "plot_box": (106.0, 220.0, 206.0, 340.0)}
    other_figure = {**base_donor, "source_image_sha256": "other-image"}
    for donor in (wrong_column, other_figure):
        record = _record(points=[SimpleNamespace(pixel_x=12.0, pixel_y=5.0, x=None, y=None)])
        assert apply_shared_column_x_axis_inheritance(
            [record], [donor], target_geometry
        ) == 0
        assert record.points[0].x is None

    conflicting_title = _record(
        x_label="Potential",
        points=[SimpleNamespace(pixel_x=12.0, pixel_y=5.0, x=None, y=None)],
    )
    assert apply_shared_column_x_axis_inheritance(
        [conflicting_title], [base_donor], target_geometry
    ) == 0
    assert conflicting_title.points[0].x is None

    unverified_title = _record(
        x_label="Potential",
        points=[SimpleNamespace(pixel_x=12.0, pixel_y=5.0, x=None, y=None)],
    )
    unlabeled_donor = {**base_donor, "x_label": None}
    assert apply_shared_column_x_axis_inheritance(
        [unverified_title], [unlabeled_donor], target_geometry
    ) == 0
    assert unverified_title.points[0].x is None

    conflicting_ticks = _record(
        points=[SimpleNamespace(pixel_x=12.0, pixel_y=5.0, x=None, y=None)]
    )
    conflicting_ticks.metadata["axis_text_evidence"] = {
        "ocr": {"x_anchors": [
            {"pixel": 12.0, "value": 500.0},
            {"pixel": 32.0, "value": 600.0},
        ]}
    }
    assert apply_shared_column_x_axis_inheritance(
        [conflicting_ticks], [base_donor], target_geometry
    ) == 0


def test_figure_axis_geometry_uses_source_crop_offset_and_same_image_hash():
    panel = {"panel_id": "a", "plot_box": [20, 30, 180, 190]}
    record = _record()
    record.metadata["plot_box_pixels"] = [20, 30, 180, 190]
    geometry = figure_axis_recovery_geometry(
        panel,
        {
            "coordinate_space": "SOURCE_IMAGE_PIXELS",
            "crop_bbox_source_pixels": [100, 200, 300, 400],
            "source_image_sha256": "verified-image",
        },
        [record],
    )
    assert geometry["crop_origin"] == (100.0, 200.0)
    assert geometry["plot_box"] == (120.0, 230.0, 280.0, 390.0)
    assert geometry["source_image_sha256"] == "verified-image"


def test_figure_outer_margin_rescue_translates_polygons_and_stops_at_sibling_plots(tmp_path: Path):
    figure = tmp_path / "figure.png"
    Image.new("RGB", (600, 500), "white").save(figure)

    def fake_ocr(strip_path: Path):
        with Image.open(strip_path) as strip:
            width, height = strip.size
        x = max(0, min(width - 2, width // 2 - 1))
        y = max(0, min(height - 2, height // 2 - 1))
        return [{
            "text": "10",
            "confidence": 0.99,
            "polygon": [[x, y], [x + 2, y], [x + 2, y + 2], [x, y + 2]],
        }]

    rows, diagnostics = run_figure_outer_margin_tick_rescue(
        figure,
        (100, 100, 400, 350),
        (30, 20, 220, 200),
        ["x", "y"],
        sibling_plot_boxes=[
            (80, 110, 95, 300),   # hard stop on the left
            (410, 110, 430, 300), # hard stop on the right
            (130, 370, 320, 490), # hard stop below
        ],
        ocr_runner=fake_ocr,
    )
    assert diagnostics["status"] == "TICKS_CANDIDATES_FOUND"
    assert diagnostics["rescue_source"] == "FIGURE_OUTER_MARGIN_TICK_RESCUE"
    bounds = {item["name"]: item["bounds_figure_pixels"] for item in diagnostics["bands"]}
    assert bounds["Y_LEFT"][0] >= 95
    assert bounds["Y_RIGHT"][2] <= 410
    assert bounds["X_BOTTOM"][3] <= 370
    assert len(rows) == 3
    # OCR boxes are in Figure coordinates on entry and panel-local on return.
    left_row = rows[0]
    assert max(point[0] for point in left_row["polygon"]) < 0
    assert min(point[1] for point in left_row["polygon"]) >= 0
    bottom_row = rows[-1]
    assert min(point[1] for point in bottom_row["polygon"]) > 250


def test_figure_outer_x_band_is_quarter_panel_height_capped(tmp_path: Path):
    figure = tmp_path / "short-panel.png"
    Image.new("RGB", (300, 240), "white").save(figure)

    def fake_ocr(_strip_path: Path):
        return []

    _rows, diagnostics = run_figure_outer_margin_tick_rescue(
        figure,
        (50, 40, 250, 140),
        (20, 10, 180, 80),
        ["x"],
        ocr_runner=fake_ocr,
    )
    band = next(item for item in diagnostics["bands"] if item["name"] == "X_BOTTOM")
    assert band["bounds_figure_pixels"][3] <= 140 + 25


def test_vlm_y_side_candidates_accept_unresolved_y_but_require_two_raw_points():
    candidate = _record(
        points=[
            SimpleNamespace(pixel_x=10, pixel_y=20, x=1.0, y=None),
            SimpleNamespace(pixel_x=30, pixel_y=40, x=2.0, y=None),
        ],
    )
    candidate.metadata["x_calibration"] = {
        "status": "CALIBRATED_NUMERIC", "slope": 0.1, "intercept": 0.0,
    }
    candidate.metadata["y_axis_calibrations"] = {
        "LEFT": {"status": "CALIBRATED_NUMERIC", "slope": -1.0, "intercept": 100.0},
        "RIGHT": {"status": "CALIBRATED_NUMERIC", "slope": -2.0, "intercept": 200.0},
    }
    assert has_vlm_axis_side_candidates(candidate)
    candidate.points.pop()
    assert not has_vlm_axis_side_candidates(candidate)


def test_confirmed_vlm_right_side_recalculates_y_from_raw_pixels():
    record = _record(
        points=[
            SimpleNamespace(pixel_x=10.0, pixel_y=20.0, x=1.0, y=80.0),
            SimpleNamespace(pixel_x=30.0, pixel_y=40.0, x=3.0, y=60.0),
        ],
        y_calibration={"status": "CALIBRATED_NUMERIC", "slope": -1.0, "intercept": 100.0},
    )
    record.y_axis_side = "LEFT"
    record.metadata["y_axis_calibrations"] = {
        "LEFT": {"status": "CALIBRATED_NUMERIC", "slope": -1.0, "intercept": 100.0},
        "RIGHT": {"status": "CALIBRATED_NUMERIC", "slope": -2.0, "intercept": 200.0},
    }
    record.metadata["series_axis_assignment"] = {
        "selected_side": "LEFT", "available_sides": ["LEFT", "RIGHT"],
    }
    record.metadata["vlm_panel_legend_axis_side"] = {"side": "RIGHT"}
    _resolve_vlm_panel_axis_sides([record], {
        "left_y_unit": "mAh g-1",
        "right_y_unit": "mAh g-1",
    })
    assert record.y_axis_side == "RIGHT"
    assert [point.y for point in record.points] == [160.0, 120.0]
    assert record.metadata["y_calibration"]["slope"] == -2.0
    assert record.metadata["dual_y_axis_side_resolution"]["status"] == (
        "RECALIBRATED_TO_CONFIRMED_SIDE"
    )
    assert record.metadata["dual_y_axis_side_resolution"]["calibration_side_mismatch"] is False


def _axis_calibration(slope: float, intercept: float, unit: str):
    return AxisCalibration(
        axis="y",
        unit=unit,
        slope=slope,
        intercept=intercept,
        anchors=[AxisAnchor(0.0, intercept), AxisAnchor(200.0, slope * 200 + intercept)],
        rmse=0.0,
    )


def test_mirrored_dual_y_scales_collapse_but_true_dual_scale_and_title_conflict_do_not():
    mirrored = {
        "LEFT": _axis_calibration(-0.5, 100.0, "mAh g-1"),
        "RIGHT": _axis_calibration(-0.505, 100.5, "mAh g-1"),
    }
    assert _equivalent_dual_y_axis_side(
        mirrored, (0, 0, 300, 200),
        {"y_left_label": "Capacity (mAh g-1)", "y_right_label": "Capacity (mAh g-1)"},
    ) == "LEFT"

    different_range = {
        "LEFT": _axis_calibration(-0.5, 100.0, "mAh g-1"),
        "RIGHT": _axis_calibration(-0.8, 160.0, "mAh g-1"),
    }
    assert _equivalent_dual_y_axis_side(
        different_range, (0, 0, 300, 200), {}
    ) is None

    different_units = {
        "LEFT": _axis_calibration(-0.5, 100.0, "mAh g-1"),
        "RIGHT": _axis_calibration(-0.5, 100.0, "mA"),
    }
    assert _equivalent_dual_y_axis_side(
        different_units, (0, 0, 300, 200), {}
    ) is None
    assert _equivalent_dual_y_axis_side(
        mirrored, (0, 0, 300, 200),
        {"y_left_label": "Capacity", "y_right_label": "Conductivity"},
    ) is None

def test_multpanel_profile_selection_reads_unresolved_dual_y_candidate_with_vlm(tmp_path: Path):
    candidate = _record(
        points=[
            SimpleNamespace(pixel_x=10.0, pixel_y=20.0, x=1.0, y=None),
            SimpleNamespace(pixel_x=30.0, pixel_y=40.0, x=2.0, y=None),
        ],
    )
    candidate.label = "curve"
    candidate.y_label = "Capacity"
    candidate.y_unit = "mAh g-1"
    candidate.y_axis_side = "LEFT"
    candidate.metadata["x_calibration"] = {
        "axis": "x",
        "unit": "s",
        "slope": 0.1,
        "intercept": 0.0,
        "status": "CALIBRATED_NUMERIC",
        "anchors": [
            {"pixel": 0.0, "value": 0.0},
            {"pixel": 100.0, "value": 10.0},
        ],
    }
    candidate.metadata["y_axis_calibrations"] = {
        "LEFT": {
            "axis": "y",
            "unit": "mAh g-1",
            "slope": -1.0,
            "intercept": 100.0,
            "status": "CALIBRATED_NUMERIC",
            "anchors": [
                {"pixel": 0.0, "value": 100.0},
                {"pixel": 200.0, "value": -100.0},
            ],
        },
        "RIGHT": {
            "axis": "y",
            "unit": "mAh g-1",
            "slope": -2.0,
            "intercept": 200.0,
            "status": "CALIBRATED_NUMERIC",
            "anchors": [
                {"pixel": 0.0, "value": 200.0},
                {"pixel": 200.0, "value": -200.0},
            ],
        },
    }
    candidate.metadata["series_axis_assignment"] = {
        "status": "ASSIGNED",
        "selected_side": "LEFT",
        "available_sides": ["LEFT", "RIGHT"],
    }
    candidate.metadata["legend_label"] = "curve"
    candidate.metadata["legend_identity_binding"] = {
        "status": "BOUND",
        "entry_count": 1,
    }
    assert has_vlm_axis_side_candidates(candidate)

    # This is a figure-level match, but the multi-panel label itself did not match.
    # The unresolved dual-Y candidate must nevertheless open the Panel VLM path.
    profile_selected_for_panel = _profile_selects_panel_for_extracted_records(
        [candidate],
        figure_level_selected=True,
        panel_count=2,
        panel_label_profile_selected=False,
    )
    assert profile_selected_for_panel is True

    panel_image = tmp_path / "panel.png"
    Image.new("RGB", (40, 40), "white").save(panel_image)

    class FakePanelProvider:
        def __init__(self):
            self.calls = 0

        def read_panel_semantics(self, _image_path, _summary):
            self.calls += 1
            return {
                "legend_entries": [{
                    "entry_kind": "SERIES_IDENTITY",
                    "label": "VLM-bound curve",
                    "matched_series_index": 0,
                    "y_axis_side": "RIGHT",
                }],
                "axes": {
                    "left_y_title": "Capacity",
                    "left_y_unit": "mAh g-1",
                    "right_y_title": "Capacity",
                    "right_y_unit": "mAh g-1",
                },
            }

    provider = FakePanelProvider()
    call_state = {"calls": 0}
    records, outcome = _read_and_apply_panel_semantics(
        [candidate],
        provider,
        {"condition_slots": []},
        panel_image,
        call_state,
        1,
        profile_selected=profile_selected_for_panel,
    )

    assert outcome["status"] == "READ"
    assert outcome["attempted"] is True
    assert provider.calls == call_state["calls"] == 1
    assert records == [candidate]
    assert candidate.y_axis_side == "RIGHT"
    assert [point.y for point in candidate.points] == [160.0, 120.0]
    assert candidate.metadata["y_calibration"]["slope"] == -2.0


def test_shared_x_inheritance_runs_before_branch_stitching_without_interpolation():
    y_calibration = {
        "axis": "y",
        "unit": "mAh g-1",
        "slope": -1.0,
        "intercept": 100.0,
        "status": "CALIBRATED_NUMERIC",
        "anchors": [
            {"pixel": 0.0, "value": 100.0},
            {"pixel": 200.0, "value": -100.0},
        ],
    }

    def upper_branch(series_id, pixel_pairs):
        record = _record(
            points=[
                SimpleNamespace(pixel_x=pixel_x, pixel_y=pixel_y, x=None, y=None)
                for pixel_x, pixel_y in pixel_pairs
            ],
            y_calibration=dict(y_calibration),
        )
        record.series_id = series_id
        record.label = "Capacity"
        record.y_label = "Capacity"
        record.y_unit = "mAh g-1"
        record.y_axis_side = "RIGHT"
        record.metadata["y_axis_calibrations"] = {
            "RIGHT": dict(y_calibration),
        }
        record.metadata["color_detection"] = {"color_rgb": [220, 40, 40]}
        return record

    upper_records = [
        upper_branch("capacity_branch_01", [(10.0, 20.0), (20.0, 30.0)]),
        upper_branch("capacity_branch_02", [(30.0, 40.0), (40.0, 50.0)]),
    ]
    target_geometry = {
        "crop_origin": (0.0, 0.0),
        "plot_box": (100.0, 30.0, 200.0, 150.0),
        "source_image_sha256": "same-figure-image",
    }
    donor_panel = {
        "panel_id": "lower",
        "crop_origin": (0.0, 200.0),
        "plot_box": (100.0, 220.0, 200.0, 340.0),
        "source_image_sha256": "same-figure-image",
        "x_calibration": _calibration(0.5, 1.0),
        "x_label": "Time",
        "x_unit": "s",
    }

    inherited_count = apply_shared_column_x_axis_inheritance(
        upper_records, [donor_panel], target_geometry,
    )
    assert inherited_count == 2
    assert [point.x for record in upper_records for point in record.points] == [
        6.0, 11.0, 16.0, 21.0,
    ]
    assert [point.y for record in upper_records for point in record.points] == [
        80.0, 70.0, 60.0, 50.0,
    ]
    assert all(
        record.metadata["x_calibration_source"] == "SHARED_COLUMN_X_AXIS_INHERITANCE"
        for record in upper_records
    )

    stitched = _stitch_calibrated_branch_series(upper_records)
    assert len(stitched) == 1
    stitch = stitched[0].metadata["branch_stitch"]
    assert stitch["status"] == "MERGED"
    assert stitch["interpolated_point_count"] == 0
    assert stitch["point_count_before"] == stitch["point_count_after"] == 4

