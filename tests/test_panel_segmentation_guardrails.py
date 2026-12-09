from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

from scientific_figure_data.chart_classifier import classify_figure_region
from scientific_figure_data.context_index import (
    PaperContextIndex,
    extract_figure_caption_evidence,
)
from scientific_figure_data.panel_segmentation import detect_panel_regions


def _ocr_row(text: str, width: int, center_y: int, *, margin: int = 20) -> dict:
    return {
        "text": text,
        "confidence": 0.99,
        "polygon": [
            [margin, center_y - 5],
            [width - margin, center_y - 5],
            [width - margin, center_y + 5],
            [margin, center_y + 5],
        ],
    }


def test_caption_parser_expands_figure_panel_ranges_and_context_index(tmp_path: Path):
    parsed = extract_figure_caption_evidence("Figure 5(A–C) shows the measured response.")
    assert parsed == {
        "has_figure_anchor": True,
        "figure_numbers": ["5"],
        "panel_labels": ["A", "B", "C"],
    }

    paper_dir = tmp_path / "paper"
    analysis_dir = paper_dir / "main_analysis"
    analysis_dir.mkdir(parents=True)
    (analysis_dir / "captions.md").write_text(
        "Figure 5(A–C) shows the measured response.\n",
        encoding="utf-8",
    )
    index = PaperContextIndex.build(paper_dir, tmp_path / "context")
    anchors = index.search("figure_caption_anchor")
    labels = index.search("figure_panel_label")
    assert anchors and "Figure 5(A–C)" in anchors[0]["value"]
    assert [item["value"] for item in labels] == ["A", "B", "C"]


def test_body_text_region_is_rejected_before_panel_segmentation(tmp_path: Path):
    image_path = tmp_path / "body_text_region.png"
    image = Image.new("RGB", (640, 440), "white")
    draw = ImageDraw.Draw(image)
    lines = [
        "The electrochemical performance was evaluated under identical conditions.",
        "The resulting data indicate a gradual increase in measured activity.",
        "Additional experiments were conducted to verify the observed response.",
        "The samples were prepared using the same experimental procedure.",
        "These results are consistent with previously reported observations.",
        "Further analysis confirms the proposed interpretation of the data.",
    ]
    rows = []
    for index, text in enumerate(lines):
        y = 28 + index * 67
        draw.text((25, y), text, fill=(30, 30, 30))
        rows.append(_ocr_row(text, 640, y + 4))

    image.save(image_path, format="PNG")
    decision = classify_figure_region(rows, (640, 440))
    assert decision["status"] == "REJECTED_BODY_TEXT_REGION"
    assert decision["should_reject"] is True

    result = detect_panel_regions(image_path, ocr_rows=rows)
    assert result["status"] == "REJECTED_BODY_TEXT_REGION"
    assert result["reason"] == "REJECTED_BODY_TEXT_REGION"
    assert result["panels"] == []
    assert result["body_text_rejection_diagnostic"]["wide_text_line_count"] >= 4


def test_single_cv_plot_with_large_legend_whitespace_is_not_oversegmented(
    tmp_path: Path,
):
    image_path = tmp_path / "single_cv_with_legend.png"
    image = Image.new("RGB", (720, 440), "white")
    draw = ImageDraw.Draw(image)

    # One complete plot frame surrounds the data and a deliberately large
    # empty legend region. The legend is not an independent coordinate frame.
    draw.rectangle((42, 36, 680, 340), outline=(20, 20, 20), width=4)
    curve = []
    for x in range(70, 650):
        fraction = (x - 70) / 580.0
        y = int(220 - 90 * math.sin(fraction * 6.0 * math.pi))
        curve.append((x, y))
    draw.line(curve, fill=(205, 25, 35), width=4)
    draw.line((470, 70, 535, 70), fill=(205, 25, 35), width=4)
    draw.text((545, 62), "CV sample", fill=(20, 20, 20))
    draw.text((70, 365), "Potential (V)", fill=(20, 20, 20))
    draw.text((6, 178), "Current", fill=(20, 20, 20))
    image.save(image_path, format="PNG")

    result = detect_panel_regions(
        image_path,
        caption="Cyclic voltammogram with a single plot and legend.",
    )
    assert result["status"] == "SINGLE_PLOT_FRAME_DETECTED", result
    assert result["panel_budget"] == 1
    assert result.get("panel_count", 0) <= 1


def test_caption_three_panel_prior_prevents_nine_way_split(tmp_path: Path):
    image_path = tmp_path / "three_panels.png"
    image = Image.new("RGB", (640, 380), "white")
    draw = ImageDraw.Draw(image)
    starts = (18, 228, 438)
    for index, left in enumerate(starts):
        draw.rectangle((left, 52, left + 184, 320), outline=(20, 20, 20), width=3)
        points = [
            (x, int(270 - 115 * ((x - (left + 18)) / 148.0) ** (index + 1)))
            for x in range(left + 18, left + 166)
        ]
        draw.line(points, fill=(210, 25 + index * 45, 35), width=3)
        draw.text((left + 84, 22), f"({chr(65 + index)})", fill=(20, 20, 20))
    image.save(image_path, format="PNG")

    result = detect_panel_regions(image_path, caption="Figure 5(A–C)")
    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    assert result["panel_count"] == 3, result
    assert result["panel_budget"] == 3
    assert result["panel_budget_source"] == "CAPTION_PANEL_LABELS"
    assert result["caption_panel_labels"] == ["A", "B", "C"]


def test_auto_frame_crop_keeps_left_y_ticks_without_entering_sibling_frame(
    tmp_path: Path, monkeypatch,
):
    from scientific_figure_data import plot_region

    image_path = tmp_path / "auto_frame_left_ticks.png"
    image = Image.new("RGB", (640, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 50, 150, 360), outline=(20, 20, 20), width=3)
    draw.rectangle((220, 50, 350, 360), outline=(20, 20, 20), width=3)

    rows = []
    for center_y in (125, 205, 285):
        draw.text((196, center_y - 5), "120", fill=(20, 20, 20))
        rows.append({
            "text": "120",
            "confidence": 0.99,
            "polygon": [
                [196, center_y - 5], [214, center_y - 5],
                [214, center_y + 5], [196, center_y + 5],
            ],
        })
    image.save(image_path, format="PNG")

    frame_boxes = ([20, 50, 150, 360], [220, 50, 350, 360])

    def _frame_candidate(box):
        return {
            "pixel_bbox": list(box),
            "score": 0.92,
            "candidate_type": "RECTANGULAR_FRAME",
            "side_coverage": {
                "top": 0.95, "bottom": 0.95, "left": 0.95, "right": 0.95,
            },
        }

    def _no_global_frame(_image_path):
        return {"status": "NEEDS_REVIEW", "reason": "TEST_FIXTURE"}

    def _candidate_frames(_image_path, **kwargs):
        if kwargs.get("_source_image") is not None:
            return {"status": "NEEDS_REVIEW", "candidates": [], "image_size": [640, 420]}
        return {
            "status": "CANDIDATES_FOUND",
            "image_size": [640, 420],
            "candidates": [_frame_candidate(box) for box in frame_boxes],
        }

    monkeypatch.setattr(plot_region, "detect_plot_box", _no_global_frame)
    monkeypatch.setattr(
        plot_region, "detect_plot_box_candidates", _candidate_frames
    )

    result = detect_panel_regions(
        image_path,
        ocr_rows=rows,
        minimum_child_fraction=0.50,
    )

    assert result["status"] == "PROVISIONAL_PANELS_DETECTED", result
    right_panel = next(
        panel for panel in result["panels"]
        if panel["plot_frame_bbox_pixels"][0] == 220
    )
    crop_x0, _crop_y0, _crop_x1, crop_y1 = right_panel["bbox"]
    assert 150 <= crop_x0 < 196, right_panel
    assert all(crop_x0 <= row["polygon"][0][0] for row in rows), right_panel
    assert crop_y1 - right_panel["plot_frame_bbox_pixels"][3] >= 18, right_panel
    assert right_panel["plot_box"][0] == (
        right_panel["plot_frame_bbox_pixels"][0] - crop_x0
    ), right_panel


def test_vector_frame_evidence_prevents_body_text_rejection(tmp_path: Path):
    image_path = tmp_path / "vector_backed_text.png"
    image = Image.new("RGB", (640, 440), "white")
    draw = ImageDraw.Draw(image)
    rows = []
    for index in range(6):
        text = f"The measured response was evaluated across the complete experimental series {index}."
        y = 30 + index * 65
        draw.text((20, y), text, fill=(25, 25, 25))
        rows.append(_ocr_row(text, 640, y + 4))
    image.save(image_path, format="PNG")

    result = detect_panel_regions(
        image_path,
        ocr_rows=rows,
        vector_frame_boxes=[[80, 70, 560, 350]],
    )
    assert result["status"] != "REJECTED_BODY_TEXT_REGION"
