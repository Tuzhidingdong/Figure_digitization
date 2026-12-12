import scientific_figure_data.condition_binding as condition_binding
from scientific_figure_data.condition_binding import bind_conditions


def _loading_slot(**extra):
    slot = {
        "name": "areal_loading",
        "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mAh\s*cm-2)",
    }
    slot.update(extra)
    return slot


def _bind(slot, figure_text, panel_text, paper_text=""):
    return bind_conditions(
        [slot],
        {
            "PAPER": paper_text,
            "FIGURE": figure_text,
            "PANEL": panel_text,
            "SERIES": "",
        },
    )[slot["name"]]


def test_figure_conflict_is_resolved_by_one_panel_intersection():
    binding = _bind(
        _loading_slot(),
        "Figure 1 compares 1 mAh cm-2 with 10 mAh cm-2.",
        "Panel (a): 1 mAh cm-2.",
    )

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 1
    assert binding["unit"] == "mAh cm-2"
    assert binding["source_level"] == "FIGURE"
    assert binding["corroborated_by"] == "PANEL"
    assert binding["corroborating_evidence_spans"]


def test_panel_matching_both_figure_candidates_keeps_conflict():
    binding = _bind(
        _loading_slot(),
        "Figure 1 compares 1 mAh cm-2 with 10 mAh cm-2.",
        "Panel (a): 1 mAh cm-2 and 10 mAh cm-2.",
    )

    assert binding["status"] == "CONFLICTING_EVIDENCE"
    assert binding["value"] is None
    assert binding["source_level"] == "FIGURE"


def test_panel_noise_outside_figure_candidates_keeps_conflict():
    binding = _bind(
        _loading_slot(),
        "Figure 1 compares 1 mAh cm-2 with 10 mAh cm-2.",
        "Panel OCR noise: 7 mAh cm-2.",
        paper_text="Figure 1 reports two alternative loadings.",
    )

    assert binding["status"] == "CONFLICTING_EVIDENCE"
    assert binding["value"] is None
    assert binding["unit"] is None
    assert binding["source_level"] == "FIGURE"


def test_explicit_absence_prevents_panel_corroboration():
    binding = _bind(
        _loading_slot(
            explicit_absent_patterns=[r"\bloading\s+not\s+reported\b"]
        ),
        "Loadings were 1 mAh cm-2 and 10 mAh cm-2; loading not reported.",
        "Panel OCR: 1 mAh cm-2.",
    )

    assert binding["status"] == "CONFLICTING_EVIDENCE"
    assert binding["value"] is None
    assert binding["source_level"] == "FIGURE"


def test_single_character_unit_case_is_preserved_and_reported_verbatim():
    slot = {
        "name": "unit_value",
        "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>[mM])",
    }

    assert condition_binding._normalized_value(2, "m") != (
        condition_binding._normalized_value(2, "M")
    )

    conflicting = _bind(
        slot,
        "Figure 2 compares 2 m and 2 M.",
        "",
    )
    assert conflicting["status"] == "CONFLICTING_EVIDENCE"
    assert conflicting["value"] is None

    reported = _bind(slot, "Figure 2 reports 2 m.", "")
    assert reported["status"] == "REPORTED"
    assert reported["value"] == 2
    assert reported["unit"] == "m"

def test_unique_panel_value_takes_precedence_over_figure_conflict():
    slot = {
        "name": "concentration",
        "regex": r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>mM)",
    }

    binding = _bind(
        slot,
        "Figure 3 compares 10 mM and 20 mM.",
        "Panel (a) reports 12.5 mM.",
    )

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 12.5
    assert binding["unit"] == "mM"
    assert binding["source_level"] == "PANEL"
    assert "corroborated_by" not in binding


def test_panel_conflict_can_be_resolved_by_one_figure_intersection():
    binding = _bind(
        _loading_slot(),
        "Figure 4 compares 1 mAh cm-2 and 10 mAh cm-2.",
        "Panel (a) shows 1 mAh cm-2 and OCR noise 0.5 mAh cm-2.",
    )

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 1
    assert binding["unit"] == "mAh cm-2"
    assert binding["source_level"] == "FIGURE"
    assert binding["corroborated_by"] == "PANEL"

