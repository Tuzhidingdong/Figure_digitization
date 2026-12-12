from __future__ import annotations

from scientific_figure_data.axis_text import _robust_monotonic_subset
from scientific_figure_data.condition_binding import (
    bind_conditions,
    extract_profile_matched_caption_clauses,
)


def _y_tick(value: float, pixel_y: float, *, pixel_x: float = 65.0) -> dict:
    return {
        "pixel": pixel_y,
        "value": value,
        "evidence": {
            "text": str(value),
            "confidence": 0.99,
            "pixel_x": pixel_x,
            "pixel_y": pixel_y,
        },
    }


def test_primary_frame_span_dominance_selects_main_multiscale_axis():
    main_axis = [
        _y_tick(value, pixel)
        for value, pixel in zip(
            (120, 90, 60, 30, 0),
            (100, 250, 400, 550, 700),
        )
    ]
    inset_axis = [
        _y_tick(value, pixel, pixel_x=180.0)
        for value, pixel in zip(
            (0.2, 0.1, 0.0, -0.1, -0.2),
            (360, 416, 472, 528, 584),
        )
    ]

    selected, diagnostics = _robust_monotonic_subset(
        main_axis + inset_axis,
        min_confidence=0.90,
        axis_span_pixels=800.0,
        spine_pixel=60.0,
    )

    assert [item["value"] for item in selected] == [120, 90, 60, 30, 0]
    assert diagnostics["status"] == "ROBUST_LINEAR_CONSENSUS_SELECTED"
    assert diagnostics["disambiguation_reason"] == "PRIMARY_FRAME_SPAN_DOMINANCE"
    assert diagnostics["disambiguation_basis"] == "PIXEL_SPAN_DOMINANCE"
    assert diagnostics["geometric_suppressed_count"] == 5
    assert diagnostics["consensus_fraction"] >= 0.65



def test_primary_spine_proximity_resolves_without_span_dominance():
    main_axis = [
        _y_tick(value, pixel)
        for value, pixel in zip(
            (120, 90, 60, 30, 0),
            (100, 250, 400, 550, 700),
        )
    ]
    inset_axis = [
        _y_tick(value, pixel, pixel_x=180.0)
        for value, pixel in zip(
            (0.2, 0.1, 0.0, -0.1, -0.2),
            (120, 260, 400, 540, 680),
        )
    ]

    selected, diagnostics = _robust_monotonic_subset(
        main_axis + inset_axis,
        min_confidence=0.90,
        axis_span_pixels=800.0,
        spine_pixel=60.0,
    )

    assert [item["value"] for item in selected] == [120, 90, 60, 30, 0]
    assert diagnostics["disambiguation_reason"] == "PRIMARY_FRAME_SPAN_DOMINANCE"
    assert diagnostics["disambiguation_basis"] == "SPINE_PROXIMITY_DOMINANCE"


def test_equal_span_and_equal_spine_multiscale_axes_remain_fail_closed():
    first_scale = [
        _y_tick(value, pixel)
        for value, pixel in zip(
            (120, 90, 60, 30, 0),
            (100, 250, 400, 550, 700),
        )
    ]
    second_scale = [
        _y_tick(value, pixel)
        for value, pixel in zip(
            (1000, 750, 500, 250, 50),
            (100, 250, 400, 550, 700),
        )
    ]

    selected, diagnostics = _robust_monotonic_subset(
        first_scale + second_scale,
        min_confidence=0.90,
        axis_span_pixels=800.0,
        spine_pixel=60.0,
    )

    assert selected == [], diagnostics
    assert diagnostics["status"] == "AMBIGUOUS_SLOPE_SCALE_COMPETITION", diagnostics
    assert diagnostics["disambiguation_reason"] is None


def _caption_slots() -> list[dict]:
    return [
        {
            "name": "current_density",
            "regex": (
                r"(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>mA\s*cm-2)"
            ),
            "inheritance_scope": "panel",
        },
        {
            "name": "areal_capacity",
            "regex": (
                r"(?P<value>\d+(?:\.\d+)?)\s*"
                r"(?P<unit>mAh\s*cm-2)"
            ),
            "inheritance_scope": "panel",
        },
    ]


def _composite_caption() -> str:
    return (
        "Figure 6. (a) Cycling response at 5 mA cm-2, 1 mAh cm-2. "
        "(b) Cycling response at 10 mA cm-2, 10 mAh cm-2."
    )


def _target_selection() -> dict:
    return {
        "caption_include_patterns": [r"cycling response"],
        "expected_units": [r"mA\s*cm-2", r"mAh\s*cm-2"],
        "require_caption_match": True,
    }


def test_panel_ocr_disambiguates_caption_clause_and_binds_without_conflicts():
    caption = _composite_caption()
    slots = _caption_slots()
    selected_clause, provenance = extract_profile_matched_caption_clauses(
        caption,
        _target_selection(),
        panel_ocr_texts=["CE trace", "5 mA cm-2", "1 mAh cm-2"],
        condition_slots=slots,
        return_provenance=True,
    )

    assert "5 mA cm-2" in selected_clause
    assert "1 mAh cm-2" in selected_clause
    assert "10 mA cm-2" not in selected_clause
    assert provenance == "OCR_DISAMBIGUATED_SUBCLAUSE"

    bound = bind_conditions(
        slots,
        {
            "FIGURE": caption,
            "PANEL": f"{provenance}: {selected_clause}",
            "SERIES": "",
        },
    )
    assert bound["current_density"]["status"] == "REPORTED"
    assert bound["current_density"]["value"] == 5
    assert bound["current_density"]["source_level"] == "PANEL"
    assert bound["areal_capacity"]["status"] == "REPORTED"
    assert bound["areal_capacity"]["value"] == 1
    assert bound["areal_capacity"]["source_level"] == "PANEL"
    assert all(
        item["status"] != "CONFLICTING_EVIDENCE"
        for item in bound.values()
    )


def test_caption_matching_does_not_guess_without_discriminative_panel_ocr():
    caption = _composite_caption()
    selected_clause, provenance = extract_profile_matched_caption_clauses(
        caption,
        _target_selection(),
        panel_ocr_texts=["cycling response"],
        condition_slots=_caption_slots(),
        return_provenance=True,
    )

    assert selected_clause == ""
    assert provenance is None

    bound = bind_conditions(
        _caption_slots(),
        {
            "FIGURE": caption,
            "PANEL": "",
            "SERIES": "",
        },
    )
    assert bound["current_density"]["status"] == "CONFLICTING_EVIDENCE"
    assert bound["areal_capacity"]["status"] == "CONFLICTING_EVIDENCE"
