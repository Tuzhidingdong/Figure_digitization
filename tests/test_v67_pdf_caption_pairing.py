from __future__ import annotations

import inspect

import pytest

from scientific_figure_data.pdf_layout_adapter import (
    DocLayoutYoloPyMuPdfBackend,
    _CAPTION_PREFIX_RE,
    _caption_distance,
    _pair_captions_to_figures,
    extract_figures_from_pdfs,
)


@pytest.mark.parametrize(
    "caption",
    [
        "Fig. 1. A caption",
        "Figure 2. A caption",
        "Scheme 3. A caption",
        "Chart 4. A caption",
        "S1. A caption",
        "Supplementary Fig. 1. A caption",
        "Supplementary Figure 2. A caption",
        "Supporting Fig. 3. A caption",
        "Supporting Figure 4. A caption",
        "Extended Data Fig. 5. A caption",
        "Extended Data Figure 6. A caption",
        "Extended Data Figure 2-1A. A caption",
    ],
)
def test_main_and_supplementary_caption_prefixes_are_recognized(caption: str):
    assert _CAPTION_PREFIX_RE.match(caption)


@pytest.mark.parametrize(
    "caption_bbox",
    [
        (20.0, 85.0, 180.0, 110.0),
        (20.0, 490.0, 180.0, 515.0),
    ],
)
def test_small_caption_with_light_top_or_bottom_edge_overlap_is_kept(caption_bbox):
    figure_bbox = (0.0, 100.0, 200.0, 500.0)

    assert _caption_distance(figure_bbox, caption_bbox) == 0.0


def test_caption_entirely_inside_outer_edge_band_is_kept():
    figure_bbox = (0.0, 100.0, 200.0, 500.0)
    caption_bbox = (20.0, 430.0, 180.0, 450.0)

    assert _caption_distance(figure_bbox, caption_bbox) == 0.0


def test_caption_intruding_into_figure_center_is_rejected():
    figure_bbox = (0.0, 100.0, 200.0, 500.0)
    caption_bbox = (20.0, 280.0, 180.0, 320.0)

    assert _caption_distance(figure_bbox, caption_bbox) is None


def test_overlapping_caption_without_horizontal_overlap_is_rejected():
    figure_bbox = (0.0, 100.0, 200.0, 500.0)
    caption_bbox = (205.0, 490.0, 250.0, 515.0)

    assert _caption_distance(figure_bbox, caption_bbox) is None


def test_caption_distance_defaults_to_72_points_and_can_be_overridden():
    figure_bbox = (0.0, 0.0, 100.0, 100.0)
    caption = {"text": "Fig. 1. Nearby", "bbox": (0.0, 150.0, 100.0, 160.0)}

    assert _pair_captions_to_figures([figure_bbox], [caption]) == [
        ("Fig. 1. Nearby", 50.0)
    ]
    assert _pair_captions_to_figures(
        [figure_bbox], [caption], max_distance_pt=35.0
    ) == [(None, None)]
    assert DocLayoutYoloPyMuPdfBackend().caption_distance_pt == 72.0
    assert (
        inspect.signature(extract_figures_from_pdfs)
        .parameters["caption_distance_pt"].default
        == 72.0
    )


def test_caption_pairing_remains_one_to_one_and_nearest_first():
    figures = [
        (0.0, 0.0, 100.0, 100.0),
        (0.0, 130.0, 100.0, 230.0),
    ]
    captions = [
        {"text": "Fig. 1. Nearest", "bbox": (10.0, 101.0, 90.0, 111.0)},
        {"text": "Figure 9. Unrelated", "bbox": (10.0, 340.0, 90.0, 350.0)},
    ]

    assert _pair_captions_to_figures(figures, captions) == [
        ("Fig. 1. Nearest", 1.0),
        (None, None),
    ]


def test_non_overlapping_caption_distance_is_unchanged():
    figure_bbox = (10.0, 80.0, 100.0, 180.0)

    assert _caption_distance(
        figure_bbox, (10.0, 55.0, 100.0, 70.0)
    ) == 10.0
    assert _caption_distance(
        figure_bbox, (10.0, 190.0, 100.0, 205.0)
    ) == 10.0
