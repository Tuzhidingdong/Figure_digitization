from __future__ import annotations

import pytest

from scientific_figure_data.profiles import load_task_profile, match_target_figure


@pytest.fixture
def ce_profile():
    return load_task_profile("example_azib_ce")


@pytest.mark.parametrize(
    "caption",
    (
        "CE of Zn//Cu cells",
        "CE of Zn||Cu cells",
        "CE of asymmetric cell",
        "average CE during cycling",
        "CE curves for Zn//Cu cells",
        "CE of Zn|Cu cells",
        "CE of Zn/Cu cells",
        "CE of Zn-Cu cells",
        "CE of Zn//Ti cells",
        "CE during plating/stripping",
        "stripping/plating CE",
        "initial CEs measured over 100 cycles",
        "cycling CE profile",
        "CE plots for the tested cells",
        "CE stability under repeated cycling",
        "CE tests and CE measurements",
        "CE performance during cycling",
    ),
)
def test_high_confidence_ce_caption_patterns_are_recalled(ce_profile, caption):
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "MATCHED"
    assert any(
        item["field"] == "caption_include_patterns" for item in result["evidence"]
    )


def test_multi_panel_caption_keeps_ce_panel_despite_unrelated_sibling_panels(ce_profile):
    caption = (
        "(a) SEM images of Zn anode. "
        "(b) Rate capability at different current densities. "
        "(c) CE of Zn//Cu cells."
    )
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "MATCHED"
    assert result["matched_panel_labels"] == ["C"]
    assert result["excluded_panel_labels"] == ["A", "B"]


def test_unlabelled_multi_sentence_caption_keeps_clean_ce_sentence(ce_profile):
    caption = (
        "SEM images of Zn anode. "
        "CE of Zn//Cu cells at 1 mA cm-2."
    )
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "MATCHED"
    assert any(
        item["field"] == "caption_include_patterns" for item in result["evidence"]
    )


@pytest.mark.parametrize(
    "caption",
    (
        "Pt foil as CE in three-electrode setup",
        "counter electrode (CE) in a three-electrode setup",
        "CE performance at different rates",
        "SEM morphology of the electrode",
        "Rate capability at different current densities",
    ),
)
def test_isolated_ce_counter_electrode_and_unrelated_captions_stay_rejected(
    ce_profile, caption,
):
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"


def test_sentence_level_exclusion_stays_fail_closed_when_all_ce_hits_are_excluded(
    ce_profile,
):
    caption = (
        "SEM morphology of the electrode. "
        "CE of Zn//Cu cells with SEM morphology."
    )
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"


def test_unrelated_exclusion_without_any_include_stays_fail_closed(ce_profile):
    caption = "Rate capability at different current densities. SEM morphology."
    result = match_target_figure(caption, {}, ce_profile)
    assert result["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert result["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"
