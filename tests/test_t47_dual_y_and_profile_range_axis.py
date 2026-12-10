from __future__ import annotations

import inspect

from scientific_figure_data.calibration import calibration_to_dict, fit_linear_axis
from scientific_figure_data.axis_text import _robust_monotonic_subset
from scientific_figure_data.pipeline import (
    _equivalent_dual_y_axis_side,
    _task_profile_expected_axis_ranges,
)


def _axis_items(
    values: list[float],
    *,
    x_offset: float = 0.0,
    pixels: list[float] | None = None,
) -> list[dict]:
    pixels = pixels or [76.0, 110.5, 145.0, 179.5, 214.0]
    return [
        {
            "pixel": pixel,
            "value": value,
            "evidence": {
                "text": str(value),
                "confidence": 0.99,
                "pixel_x": x_offset,
                "pixel_y": pixel,
            },
        }
        for pixel, value in zip(pixels, values)
    ]


def _competing_scales(
    primary: list[float], secondary: list[float]
) -> list[dict]:
    return _axis_items(
        primary,
        x_offset=18.0,
        pixels=[100.0, 250.0, 400.0, 550.0, 700.0],
    ) + _axis_items(
        secondary,
        x_offset=480.0,
        pixels=[180.0, 220.0, 260.0, 300.0, 340.0],
    )


def test_equivalent_dual_y_calibrations_collapse_to_left():
    left = fit_linear_axis(
        "y",
        [{"pixel": 76.0, "value": 100.0}, {"pixel": 214.0, "value": 0.0}],
    )
    right = fit_linear_axis(
        "y",
        [{"pixel": 76.0, "value": 100.0}, {"pixel": 213.5, "value": 0.0}],
    )

    selected_side = _equivalent_dual_y_axis_side(
        {"LEFT": left, "RIGHT": right}, (20.0, 76.0, 480.0, 214.0)
    )

    assert selected_side == "LEFT"
    selected_y_calibration = calibration_to_dict(
        {"LEFT": left, "RIGHT": right}[selected_side]
    )
    assert selected_y_calibration["status"] == "CALIBRATED_NUMERIC"
    assert selected_y_calibration["slope"] < 0


def test_truly_different_dual_y_calibrations_remain_ambiguous():
    left = fit_linear_axis(
        "y",
        [{"pixel": 76.0, "value": 100.0}, {"pixel": 214.0, "value": 0.0}],
    )
    right = fit_linear_axis(
        "y",
        [{"pixel": 76.0, "value": 2.0}, {"pixel": 213.5, "value": 0.0}],
    )

    assert _equivalent_dual_y_axis_side(
        {"LEFT": left, "RIGHT": right}, (20.0, 76.0, 480.0, 214.0)
    ) is None


def test_profile_ranges_are_read_from_task_profile_target_selection():
    expected_x, expected_y = _task_profile_expected_axis_ranges({
        "target_selection": {
            "expected_x_range": {"min": 0.0, "max": 100000.0},
            "expected_y_range": {"min": 0.0, "max": 110.0},
        }
    })

    assert expected_x == (0.0, 100000.0)
    assert expected_y == (0.0, 110.0)


def test_profile_expected_range_selects_the_unique_matching_scale():
    items = _competing_scales(
        [120.0, 90.0, 60.0, 30.0, 0.0],
        [0.2, 0.1, 0.0, -0.1, -0.2],
    )

    selected, diagnostics = _robust_monotonic_subset(
        items, expected_value_range=(0.0, 110.0)
    )

    assert diagnostics["status"] == "ROBUST_LINEAR_CONSENSUS_SELECTED"
    assert diagnostics["disambiguation_reason"] == (
        "PROFILE_EXPECTED_RANGE_DISAMBIGUATION"
    )
    assert sorted(item["value"] for item in selected) == [
        0.0, 30.0, 60.0, 90.0, 120.0
    ]
    assert diagnostics["consensus_candidate_count"] == 5
    assert diagnostics["geometric_suppressed_count"] == 5


def test_profile_range_absent_keeps_ambiguous_scales_fail_closed():
    items = _competing_scales(
        [120.0, 90.0, 60.0, 30.0, 0.0],
        [0.2, 0.1, 0.0, -0.1, -0.2],
    )

    selected, diagnostics = _robust_monotonic_subset(items)

    assert selected == []
    assert diagnostics["status"] == "AMBIGUOUS_SLOPE_SCALE_COMPETITION"


def test_profile_range_with_two_matching_scales_remains_fail_closed():
    items = _competing_scales(
        [110.0, 82.5, 55.0, 27.5, 0.0],
        [80.0, 60.0, 40.0, 20.0, 0.0],
    )

    selected, diagnostics = _robust_monotonic_subset(
        items, expected_value_range=(0.0, 110.0)
    )

    assert selected == []
    assert diagnostics["status"] == "AMBIGUOUS_SLOPE_SCALE_COMPETITION"
    assert diagnostics["profile_range_selection"]["status"] == (
        "AMBIGUOUS_OR_NO_MATCH"
    )


def test_profile_range_core_selection_remains_domain_agnostic():
    source = inspect.getsource(_robust_monotonic_subset).casefold()
    for domain_marker in (
        "chem. commun.", "acsami", "copper", "uranium", "battery",
        "electrochemistry", "catalyst",
    ):
        assert domain_marker not in source
