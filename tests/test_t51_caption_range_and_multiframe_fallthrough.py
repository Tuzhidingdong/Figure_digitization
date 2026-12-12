from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scientific_figure_data import panel_segmentation, plot_region
from scientific_figure_data.context_index import extract_figure_caption_evidence
from scientific_figure_data.panel_segmentation import (
    _split_failed_panel_plot_frames,
    detect_panel_regions,
)


IMAGE_SIZE = (1200, 800)
FRAME_BOXES = (
    (40, 45, 240, 265),
    (330, 45, 530, 265),
    (620, 45, 820, 265),
    (910, 45, 1110, 265),
    (40, 450, 240, 670),
    (330, 450, 530, 670),
    (620, 450, 820, 670),
    (910, 450, 1110, 670),
)
SIDE_COVERAGE = {
    "top": 0.96,
    "bottom": 0.96,
    "left": 0.96,
    "right": 0.96,
}


def _image_file(tmp_path: Path, name: str = "figure.png") -> Path:
    path = tmp_path / name
    Image.new("RGB", IMAGE_SIZE, "white").save(path)
    return path


def _candidate(box: tuple[int, int, int, int]) -> dict:
    return {
        "pixel_bbox": list(box),
        "score": 0.94,
        "candidate_type": "RECTANGULAR_FRAME",
        "side_coverage": dict(SIDE_COVERAGE),
    }


def _patch_whitespace_bands(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        panel_segmentation,
        "_ink_mask",
        lambda _image: np.ones((IMAGE_SIZE[1], IMAGE_SIZE[0]), dtype=bool),
    )

    def split_once(_mask, rect, *_args, **_kwargs):
        if tuple(rect) == (0, 0, IMAGE_SIZE[0], IMAGE_SIZE[1]):
            return {
                "boxes": [
                    (0, 0, IMAGE_SIZE[0], 360),
                    (0, 440, IMAGE_SIZE[0], IMAGE_SIZE[1]),
                ],
                "score": 0.90,
                "axis": "horizontal",
            }
        return None

    monkeypatch.setattr(panel_segmentation, "_best_split", split_once)


def _patch_ambiguous_single_detector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box",
        lambda _path: {
            "status": "NEEDS_REVIEW",
            "reason": "MULTIPLE_SPATIALLY_DISTINCT_PLOT_FRAMES",
        },
    )


def _patch_frame_candidate_scan(
    monkeypatch: pytest.MonkeyPatch,
    global_candidates: list[dict],
) -> None:
    def scan(_path, **kwargs):
        if kwargs.get("_source_image") is not None:
            return {"status": "NEEDS_REVIEW", "candidates": []}
        return {
            "status": "PLOT_FRAME_CANDIDATES_FOUND" if global_candidates else "NEEDS_REVIEW",
            "candidates": [dict(item) for item in global_candidates],
        }

    monkeypatch.setattr(plot_region, "detect_plot_box_candidates", scan)


@pytest.mark.parametrize(
    ("caption", "expected_source"),
    [
        ("Figure 5. (A-H) show the measured response.", "CAPTION_PANEL_LABELS"),
        ("Figure 5. (a)-(h) show the measured response.", "CAPTION_PANEL_LABELS"),
        ("Figure 5. a–h show the measured response.", "CAPTION_PANEL_LABELS"),
        ("Figure 5. A to H show the measured response.", "CAPTION_PANEL_LABELS"),
    ],
)
def test_caption_letter_ranges_expand_to_eight_panel_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caption: str,
    expected_source: str,
) -> None:
    parsed_labels = extract_figure_caption_evidence(caption)["panel_labels"]
    labels, exact, upper_bound = panel_segmentation._caption_panel_label_metadata(
        caption, parsed_labels
    )
    assert labels == list("ABCDEFGH")
    assert exact == 8
    assert upper_bound == 8

    image_path = _image_file(tmp_path)
    monkeypatch.setattr(
        panel_segmentation,
        "_ink_mask",
        lambda _image: np.ones((IMAGE_SIZE[1], IMAGE_SIZE[0]), dtype=bool),
    )

    full_frame = _candidate((60, 60, 1140, 740))
    _patch_frame_candidate_scan(monkeypatch, [full_frame])
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box",
        lambda _path: {
            "status": "PROVISIONAL_PLOT_BOX",
            "pixel_bbox": [60, 60, 1140, 740],
            "score": 0.94,
            "side_coverage": dict(SIDE_COVERAGE),
        },
    )

    result = detect_panel_regions(image_path, caption=caption)

    assert result["caption_panel_labels"] == list("ABCDEFGH"), result
    assert result["panel_budget"] == 8, result
    assert result["panel_budget"] != 2
    assert result["panel_budget_source"] == expected_source


def test_dense_noncontiguous_caption_labels_preserve_exact_panel_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caption = "Figure 5. Panels (A, B, C, D, E, F, H) are shown."
    parsed_labels = extract_figure_caption_evidence(caption)["panel_labels"]
    labels, exact, upper_bound = panel_segmentation._caption_panel_label_metadata(
        caption, parsed_labels
    )
    assert labels == ["A", "B", "C", "D", "E", "F", "H"]
    assert exact == 7
    assert upper_bound == 7

    image_path = _image_file(tmp_path)
    monkeypatch.setattr(
        panel_segmentation,
        "_ink_mask",
        lambda _image: np.ones((IMAGE_SIZE[1], IMAGE_SIZE[0]), dtype=bool),
    )
    full_frame = _candidate((60, 60, 1140, 740))
    _patch_frame_candidate_scan(monkeypatch, [full_frame])
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box",
        lambda _path: {
            "status": "PROVISIONAL_PLOT_BOX",
            "pixel_bbox": [60, 60, 1140, 740],
            "score": 0.94,
            "side_coverage": dict(SIDE_COVERAGE),
        },
    )

    result = detect_panel_regions(image_path, caption=caption)

    assert result["caption_panel_labels"] == ["A", "B", "C", "D", "E", "F", "H"], result
    assert result["panel_budget"] == 7, result
    assert result["panel_budget_source"] == "CAPTION_PANEL_LABELS", result


def test_sparse_caption_labels_do_not_short_circuit_native_multi_frame_detection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = _image_file(tmp_path)
    _patch_whitespace_bands(monkeypatch)
    _patch_ambiguous_single_detector(monkeypatch)
    _patch_frame_candidate_scan(
        monkeypatch, [_candidate(box) for box in FRAME_BOXES]
    )

    def unexpected_failed_panel_split(*_args, **_kwargs):
        pytest.fail("Sparse A/H labels must not become an exact two-panel early return.")

    monkeypatch.setattr(
        panel_segmentation,
        "_split_failed_panel_plot_frames",
        unexpected_failed_panel_split,
    )

    result = detect_panel_regions(
        image_path,
        caption="Figure 5. (A) and (H) are shown in the composite figure.",
    )

    assert result["caption_panel_labels"] == ["A", "H"], result
    assert result["panel_budget"] == 8, result
    assert result["panel_budget_source"] == "CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND"
    assert result["reason"] == "MULTIPLE_PLOT_FRAME_CANDIDATES", result
    assert result["panel_count"] >= 4, result
    assert len(result["panels"]) >= 4, result
    assert all(
        panel_segmentation._has_valid_panel_plot_box(panel)
        for panel in result["panels"]
    ), result



def test_sparse_caption_labels_do_not_create_an_exact_two_panel_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sparse_caption = "Figure 5. Panels (A) and (H) are referenced separately."
    sparse_labels = extract_figure_caption_evidence(sparse_caption)["panel_labels"]
    labels, exact, upper_bound = panel_segmentation._caption_panel_label_metadata(
        sparse_caption, sparse_labels
    )
    assert labels == ["A", "H"]
    assert exact is None
    assert upper_bound == 8

    image_path = _image_file(tmp_path)
    monkeypatch.setattr(
        panel_segmentation,
        "_ink_mask",
        lambda _image: np.ones((IMAGE_SIZE[1], IMAGE_SIZE[0]), dtype=bool),
    )
    full_frame = _candidate((60, 60, 1140, 740))
    _patch_frame_candidate_scan(monkeypatch, [full_frame])
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box",
        lambda _path: {
            "status": "PROVISIONAL_PLOT_BOX",
            "pixel_bbox": [60, 60, 1140, 740],
            "score": 0.94,
            "side_coverage": dict(SIDE_COVERAGE),
        },
    )

    result = detect_panel_regions(
        image_path,
        caption="Figure 5. Panels (A) and (H) are referenced separately.",
    )

    assert result["status"] == "SINGLE_PLOT_FRAME_DETECTED", result
    assert result["panel_budget"] == 8, result
    assert result["panel_budget_source"] == "CAPTION_PANEL_LABEL_SPAN_UPPER_BOUND"
    assert result["panel_count_prior"]["expected_panel_count"] is None
    assert result["panel_count_prior"]["count_mismatch"] is False

def test_failed_exact_two_panel_whitespace_split_falls_through_to_native_frames(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = _image_file(tmp_path)
    _patch_whitespace_bands(monkeypatch)
    _patch_ambiguous_single_detector(monkeypatch)
    _patch_frame_candidate_scan(
        monkeypatch, [_candidate(box) for box in FRAME_BOXES[:4]]
    )

    def scan_with_failed_crop_split(_path, **kwargs):
        if kwargs.get("_luminance_threshold") is not None:
            return {"status": "NEEDS_REVIEW", "candidates": []}
        if kwargs.get("_source_image") is not None:
            return {"status": "NEEDS_REVIEW", "candidates": []}
        return {
            "status": "PLOT_FRAME_CANDIDATES_FOUND",
            "candidates": [_candidate(box) for box in FRAME_BOXES[:4]],
        }

    monkeypatch.setattr(
        plot_region, "detect_plot_box_candidates", scan_with_failed_crop_split
    )

    result = detect_panel_regions(
        image_path,
        caption="Figure 5. (A)-(B) two panels.",
    )

    assert result["reason"] == "MULTIPLE_PLOT_FRAME_CANDIDATES", result
    assert result["panel_count"] == 2, result
    assert len(result["panels"]) == 2, result
    assert all(
        panel_segmentation._has_valid_panel_plot_box(panel)
        for panel in result["panels"]
    ), result
    diagnostics = result["failed_panel_plot_frame_split"]
    assert len(diagnostics) == 2, diagnostics
    assert all(item["status"] == "NO_INDEPENDENT_FRAMES" for item in diagnostics)
    assert all(item["nms_selected_count"] < 2 for item in diagnostics)


def test_failed_native_multi_frame_detection_preserves_whitespace_parent_panels(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = _image_file(tmp_path)
    _patch_whitespace_bands(monkeypatch)
    _patch_ambiguous_single_detector(monkeypatch)

    def no_candidates(_path, **_kwargs):
        return {"status": "NEEDS_REVIEW", "candidates": []}

    monkeypatch.setattr(
        plot_region, "detect_plot_box_candidates", no_candidates
    )

    result = detect_panel_regions(
        image_path,
        caption="Figure 5. (A)-(B) two panels.",
    )

    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    assert result["reason"] == "BROAD_WHITESPACE_GUTTERS", result
    assert result["panel_count"] == 2, result
    assert len(result["panels"]) == 2, result
    assert all(not panel.get("plot_box") for panel in result["panels"]), result
    assert result["native_multiframe_fallback"]["status"] == (
        "NO_TWO_INDEPENDENT_PLOT_FRAMES"
    )
    assert all(
        item["status"] == "NO_INDEPENDENT_FRAMES"
        for item in result["failed_panel_plot_frame_split"]
    )


def test_failed_panel_frame_split_records_no_independent_frames(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_path = tmp_path / "no-independent-frame-candidates.png"
    Image.new("RGB", (500, 300), "white").save(image_path)
    parent = {
        "panel_id": "auto-01",
        "label": None,
        "bbox": [0, 0, 500, 300],
        "bbox_coordinate_space": "IMAGE_PIXELS",
    }
    _patch_ambiguous_single_detector(monkeypatch)
    monkeypatch.setattr(
        plot_region,
        "_frame_side_support",
        lambda *_args, **_kwargs: {
            side: {"support": 0.96}
            for side in ("top", "bottom", "left", "right")
        },
    )
    monkeypatch.setattr(
        plot_region,
        "detect_plot_box_candidates",
        lambda *_args, **_kwargs: {
            "status": "PLOT_FRAME_CANDIDATES_FOUND",
            "candidates": [
                {
                    "pixel_bbox": [100, 60, 400, 250],
                    "score": 0.90,
                    "candidate_type": "RECTANGULAR_FRAME",
                }
            ],
        },
    )

    updated, diagnostics = _split_failed_panel_plot_frames(
        image_path, [parent], (500, 300), max_panels=12
    )

    assert updated == [parent]
    assert len(diagnostics) == 1, diagnostics
    diagnostic = diagnostics[0]
    assert diagnostic["source_panel_id"] == "auto-01"
    assert diagnostic["status"] == "NO_INDEPENDENT_FRAMES"
    assert diagnostic["trigger_reason"] == (
        "MULTIPLE_SPATIALLY_DISTINCT_PLOT_FRAMES"
    )
    assert diagnostic["raw_candidate_count"] == 2
    assert diagnostic["candidate_count"] == 1
    assert diagnostic["nms_selected_count"] == 1
