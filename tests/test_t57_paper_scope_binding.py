from pathlib import Path

import scientific_figure_data.condition_binding as condition_binding
from scientific_figure_data.condition_binding import bind_conditions
from scientific_figure_data.profiles import load_task_profile


def _profile_slot(profile, name):
    return next(
        slot for slot in profile["condition_slots"]
        if slot["slot_name"] == name
    )


def _bind_paper(slot, paper_text):
    return bind_conditions(
        [slot],
        {
            "PAPER": paper_text,
            "FIGURE": "",
            "PANEL": "",
            "SERIES": "",
        },
    )[slot["slot_name"]]


def test_paper_scope_binds_compact_and_salt_anchored_electrolyte_values():
    profile = load_task_profile("example_azib_ce")
    slot = dict(_profile_slot(profile, "electrolyte_concentration"), inheritance_scope="paper")

    paper_text = (
        "The electrolyte was prepared from 0.5M Zn(OTf)2 in H2O/DMF. "
        "The electrolyte contained 0.5 M Zn(CF3SO3)2."
    )
    binding = _bind_paper(slot, paper_text)

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 0.5
    assert binding["unit"] == "M"
    assert binding["source_level"] == "PAPER"
    assert len(binding["evidence_spans"]) == 2


def test_paper_scope_keeps_adjacent_anchor_context_for_numeric_evidence():
    profile = load_task_profile("example_azib_ce")
    slot = dict(_profile_slot(profile, "electrolyte_concentration"), inheritance_scope="paper")

    binding = _bind_paper(
        slot,
        "The reported concentration was 0.5M. "
        "Zn(OTf)2 was used in the aqueous electrolyte.",
    )

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 0.5
    assert binding["unit"] == "M"
    assert binding["source_level"] == "PAPER"


def test_paper_scope_fails_closed_for_competing_electrolyte_concentrations():
    profile = load_task_profile("example_azib_ce")
    slot = dict(_profile_slot(profile, "electrolyte_concentration"), inheritance_scope="paper")

    binding = _bind_paper(
        slot,
        "The electrolyte contains 0.2 M Zn(OTf)2 in aqueous solution. "
        "A second formulation contains 2 M Zn(TFSI)2 in H2O/DMF.",
    )

    assert binding["status"] == "CONFLICTING_EVIDENCE"
    assert binding["value"] is None
    assert binding["unit"] is None
    assert binding["source_level"] == "PAPER"
    assert len(binding["conflicting_evidence"]) == 2



def _bind_contexts(slot, *, paper="", figure="", panel="", series=""):
    return bind_conditions(
        [slot],
        {
            "PAPER": paper,
            "FIGURE": figure,
            "PANEL": panel,
            "SERIES": series,
        },
    )[slot["slot_name"]]


def test_profile_electrolyte_concentration_binds_from_figure_or_panel():
    profile = load_task_profile("example_azib_ce")
    slot = _profile_slot(profile, "electrolyte_concentration")
    assert slot["inheritance_scope"] == "figure"

    figure_binding = _bind_contexts(
        slot,
        figure="The electrolyte concentration was 2 M ZnSO4.",
    )
    assert figure_binding["status"] == "REPORTED"
    assert figure_binding["value"] == 2
    assert figure_binding["unit"] == "M"
    assert figure_binding["source_level"] == "FIGURE"

    panel_binding = _bind_contexts(
        slot,
        panel="Electrolyte: 2 M ZnSO4.",
    )
    assert panel_binding["status"] == "REPORTED"
    assert panel_binding["value"] == 2
    assert panel_binding["unit"] == "M"
    assert panel_binding["source_level"] == "PANEL"


def test_lowercase_m_does_not_create_electrolyte_concentration_evidence():
    profile = load_task_profile("example_azib_ce")
    slot = _profile_slot(profile, "electrolyte_concentration")

    for figure_text in ("The reported value was 10 m.", "The speed was 10 m/min.", "The size was 10 nm."):
        binding = _bind_contexts(slot, figure=figure_text)
        assert binding["status"] == "NOT_REPORTED", figure_text
        assert binding["value"] is None


def test_other_figure_concentrations_do_not_conflict_with_current_figure_binding():
    profile = load_task_profile("example_azib_ce")
    slot = _profile_slot(profile, "electrolyte_concentration")
    paper_text = (
        "Figure 1 used 0.2 M ZnSO4 for a comparison experiment. "
        "Figure 2 used 2 M ZnSO4 for the cycle-resolved CE measurement."
    )

    binding = _bind_contexts(
        slot,
        paper=paper_text,
        figure="Figure 2. Cycle-resolved CE measured with 2 M ZnSO4.",
    )

    assert binding["status"] == "REPORTED"
    assert binding["value"] == 2
    assert binding["unit"] == "M"
    assert binding["source_level"] == "FIGURE"
    assert binding.get("conflicting_evidence", []) == []


def test_paper_anchor_window_does_not_re_admit_excluded_process_temperature():
    profile = load_task_profile("example_azib_ce")
    slot = _profile_slot(profile, "temperature")

    binding = _bind_paper(
        slot,
        "The precursor was heated to 80 °C during synthesis. "
        "The electrochemical cell was then cycled.",
    )

    assert binding["status"] == "NOT_REPORTED"
    assert binding["value"] is None


def test_condition_binding_kernel_remains_discipline_agnostic():
    source = Path(condition_binding.__file__).read_text(encoding="utf-8").casefold()

    for domain_token in (
        "electrolyte",
        "zn(otf)2",
        "zn(cf3so3)2",
        "zn(tfsi)2",
        "h2o/dmf",
        "aqueous",
    ):
        assert domain_token not in source
