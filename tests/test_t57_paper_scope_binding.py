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
    slot = _profile_slot(profile, "electrolyte_concentration")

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
    slot = _profile_slot(profile, "electrolyte_concentration")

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
    slot = _profile_slot(profile, "electrolyte_concentration")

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
