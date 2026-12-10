from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scientific_figure_data.panel_segmentation import detect_panel_regions
from scientific_figure_data.plot_region import detect_plot_box_candidates


# These are byte-identical copies of the two published CLI input figures.
FIXTURES = Path(__file__).parent / "fixtures" / "real_figures"


def test_p8_real_image_axis_ticks_keep_x_endpoints_out_of_y_axes() -> None:
    """Real P8_06 tick labels at plot corners must stay on their own axes."""
    from scientific_figure_data.axis_text import extract_numeric_axis_anchors

    cached = json.loads(
        (FIXTURES / "P8_06_ocr.json").read_text(encoding="utf-8")
    )["rows"]
    panel_bbox = (955, 544, 1391, 895)
    x0, y0, x1, y1 = panel_bbox
    local_rows = []
    for row in cached:
        polygon = row.get("polygon")
        if not isinstance(polygon, list) or not polygon:
            continue
        points = [(float(point[0]), float(point[1])) for point in polygon]
        center_x = sum(point[0] for point in points) / len(points)
        center_y = sum(point[1] for point in points) / len(points)
        if not (x0 <= center_x < x1 and y0 <= center_y < y1):
            continue
        local = dict(row)
        local["polygon"] = [
            [point[0] - x0, point[1] - y0] for point in points
        ]
        local_rows.append(local)

    anchors = extract_numeric_axis_anchors(
        local_rows, (53, 50, 383, 301)
    )
    assert [item["value"] for item in anchors["x_anchors"]] == [
        0.0, 50.0, 100.0, 150.0,
    ], anchors
    assert [item["value"] for item in anchors["y_left_anchors"]] == [
        100.0, 80.0, 60.0, 40.0, 20.0, 0.0,
    ], anchors
    assert [item["value"] for item in anchors["y_right_anchors"]] == [
        20.0, 15.0, 10.0,
    ], anchors


def test_p8_real_figure_detects_two_red_branches_and_one_blue_band(
    tmp_path: Path,
) -> None:
    """The published P8_06 panel d contains two red traces and one blue trace."""
    from PIL import Image
    from scientific_figure_data.plot_region import detect_chromatic_color_families
    from scientific_figure_data.raster import detect_monotonic_color_branches

    fixture_root = Path(__file__).parent / "fixtures" / "real_figures"
    source_image = fixture_root / "P8_06.png"
    crop_path = tmp_path / "P8_06_panel_d.png"
    with Image.open(source_image) as source:
        source.crop((955, 544, 1391, 895)).save(crop_path)

    families = detect_chromatic_color_families(
        crop_path, (53, 50, 383, 301)
    )
    assert families["status"] == "MULTIPLE_CHROMATIC_FAMILIES", families
    red = min(
        families["families"],
        key=lambda item: abs(
            (item["color_match"]["hue_center_degrees"] - 356.0 + 180.0)
            % 360.0 - 180.0
        ),
    )
    blue = min(
        families["families"],
        key=lambda item: abs(
            (item["color_match"]["hue_center_degrees"] - 209.0 + 180.0)
            % 360.0 - 180.0
        ),
    )
    red_branches = detect_monotonic_color_branches(
        str(crop_path), tuple(red["color_rgb"]), int(red["color_tolerance"]),
        plot_box=(53, 50, 383, 301), color_match=red["color_match"],
    )
    blue_branches = detect_monotonic_color_branches(
        str(crop_path), tuple(blue["color_rgb"]), int(blue["color_tolerance"]),
        plot_box=(53, 50, 383, 301), color_match=blue["color_match"],
    )
    print("P8_D_RED_PATH_DIAGNOSTIC " + json.dumps({
        "status": red_branches.get("status"),
        "branch_count": red_branches.get("branch_count"),
        "branches": red_branches.get("branches", []),
        "rejected": [
            {
                "bbox": item.get("bbox"),
                "pixel_count": item.get("pixel_count"),
                "x_span": item.get("x_span"),
                "reason": item.get("rejection_reason"),
                "path_qc": item.get("path_qc"),
            }
            for item in red_branches.get("rejected_components", [])
            if item.get("x_span", 0) >= 12 or item.get("pixel_count", 0) >= 30
        ],
    }, sort_keys=True))
    assert red_branches["status"] == "MULTIPLE_MONOTONIC_COLOR_BRANCHES", red_branches
    assert red_branches["branch_count"] == 2, red_branches
    assert len(red_branches["branches"]) == 2, red_branches
    assert blue_branches["status"] == "SINGLE_MONOTONIC_COLOR_BAND", blue_branches
    assert blue_branches["branch_count"] == 1, blue_branches


@pytest.mark.parametrize(
    ("filename", "minimum_panels"),
    [
        ("P8_06.png", 4),
        ("P3_02.png", 5),
    ],
)
def test_real_scientific_figures_are_not_collapsed_to_one_panel(
    filename: str, minimum_panels: int,
) -> None:
    """Each actual subplot in the real scientific figure must be separated."""
    image_path = FIXTURES / filename
    assert image_path.is_file(), f"Missing real-image fixture: {image_path}"

    cached_ocr_path = FIXTURES / f"{Path(filename).stem}_ocr.json"
    cached_ocr_rows = (
        json.loads(cached_ocr_path.read_text(encoding="utf-8")).get("rows", [])
        if cached_ocr_path.is_file() else []
    )
    result = detect_panel_regions(
        image_path, ocr_rows=cached_ocr_rows or None
    )
    print(f"REAL_IMAGE_PANEL_DIAGNOSTIC {filename}: {json.dumps(result, sort_keys=True)}")

    panels = result.get("panels", [])
    assert len(panels) >= minimum_panels, (
        f"{filename} still collapses to {len(panels)} automatic panel(s); "
        f"detector result={json.dumps(result, sort_keys=True)}"
    )
    if filename == "P8_06.png":
        width, height = result["image_size"]
        frames = [
            panel.get("plot_frame_bbox_pixels") or panel.get("bbox")
            for panel in panels
            if isinstance(
                panel.get("plot_frame_bbox_pixels") or panel.get("bbox"), list
            )
        ]
        top_frames = [
            box for box in frames
            if (box[1] + box[3]) / 2 < height * 0.55
        ]
        lower_frames = [
            box for box in frames
            if (box[1] + box[3]) / 2 >= height * 0.55
        ]
        lower_centers = sorted(
            ((box[0] + box[2]) / (2.0 * width)) for box in lower_frames
        )
        assert len(top_frames) == 1 and len(lower_frames) == 3, (
            f"P8_06 must resolve one upper and three lower plots; "
            f"frames={frames}"
        )
        assert (
            0.08 < lower_centers[0] < 0.36
            and 0.36 < lower_centers[1] < 0.68
            and 0.68 < lower_centers[2] < 0.96
        ), f"P8_06 lower plot frames are not spatially distinct: {frames}"
    for panel in panels:
        bbox = panel.get("bbox")
        assert isinstance(bbox, list) and len(bbox) == 4, panel
        x0, y0, x1, y1 = bbox
        assert 0 <= x0 < x1 <= result["image_size"][0], panel
        assert 0 <= y0 < y1 <= result["image_size"][1], panel


def test_p3_real_figure_pipeline_replays_archived_ocr_and_extracts_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run P3_02 through the production pipeline using archived OCR rows."""
    import shutil
    from PIL import Image

    from scientific_figure_data import ocr
    from scientific_figure_data.pipeline import process_paper

    source_image = FIXTURES / "P3_02.png"
    import hashlib

    ocr_payload = json.loads(
        (FIXTURES / "P3_02_ocr.json").read_text(encoding="utf-8")
    )
    cached_ocr = ocr_payload["rows"]
    source_image_sha256 = hashlib.sha256(source_image.read_bytes()).hexdigest()
    assert ocr_payload.get("source_image_sha256") == source_image_sha256, (
        "The archived OCR evidence must belong to the exact committed image bytes."
    )
    segmentation = detect_panel_regions(
        source_image, ocr_rows=cached_ocr
    )
    panel_map = {
        panel["panel_id"]: panel
        for panel in segmentation.get("panels", [])
    }
    assert len(panel_map) >= 5, segmentation

    # Diagnose the X-monotonic upper-right panel independently. It contains
    # several colored capacity traces and is expected to be eligible for
    # automatic hue-family extraction; keep this evidence compact and derived
    # from the detected panel geometry rather than hard-coded source pixels.
    def is_upper_right_plot(panel):
        frame_box = panel.get("plot_frame_bbox_pixels") or panel.get("bbox")
        return (
            isinstance(frame_box, list)
            and len(frame_box) == 4
            and frame_box[0] >= segmentation["image_size"][0] * 0.60
            and frame_box[1] < segmentation["image_size"][1] * 0.25
        )

    panel_c = next(
        (panel for panel in panel_map.values() if is_upper_right_plot(panel)),
        None,
    )
    panel_candidates = [
        {
            "panel_id": item.get("panel_id"),
            "bbox": item.get("bbox"),
            "plot_frame_bbox_pixels": item.get("plot_frame_bbox_pixels"),
            "ocr_tick_labels_included": item.get("ocr_tick_labels_included", 0),
            "score": item.get("plot_frame_score"),
        }
        for item in panel_map.values()
    ]
    panel_c_diagnostic = {
        "status": "PANEL_C_NOT_FOUND",
        "panel_candidates": panel_candidates,
    }
    if panel_c is not None:
        from scientific_figure_data.plot_region import (
            detect_chromatic_color_families, detect_plot_box,
        )
        panel_c_crop = tmp_path / "p3_panel_c_diagnostic.png"
        with Image.open(source_image) as source:
            source.crop(tuple(panel_c["bbox"])).save(panel_c_crop)
        panel_c_plot = detect_plot_box(panel_c_crop)
        panel_c_families = (
            detect_chromatic_color_families(
                panel_c_crop, tuple(panel_c_plot["pixel_bbox"])
            )
            if panel_c_plot.get("status") == "PROVISIONAL_PLOT_BOX"
            else {"status": "PLOT_BOX_UNRESOLVED", "families": []}
        )
        panel_c_diagnostic = {
            "panel_candidates": panel_candidates,
            "panel_bbox": panel_c["bbox"],
            "ocr_tick_labels_included": panel_c.get("ocr_tick_labels_included", 0),
            "plot_detection": panel_c_plot,
            "family_detection": {
                key: panel_c_families.get(key)
                for key in (
                    "status", "family_count", "truncated", "saturated_pixel_count",
                    "residual_pixel_count", "residual_pixel_fraction",
                    "family_limit_reached",
                )
            },
            "families": [
                {
                    "color_rgb": family.get("color_rgb"),
                    "hue": family.get("color_match", {}).get("hue_center_degrees"),
                    "pixels": family.get("pixel_count"),
                    "fraction": family.get("pixel_fraction"),
                }
                for family in panel_c_families.get("families", [])
            ],
        }
    frame_debug = segmentation.get("plot_frame_detection", {})
    print("P3_UPPER_REGION_FRAME_DIAGNOSTIC " + json.dumps([
        {
            "region_bbox": item.get("region_bbox"),
            "mode": item.get("detection_mode"),
            "candidate_count": item.get("detection", {}).get("candidate_count"),
            "candidates": [
                {
                    "pixel_bbox": candidate.get("pixel_bbox"),
                    "candidate_type": candidate.get("candidate_type"),
                    "score": candidate.get("score"),
                    "side_coverage": candidate.get("side_coverage"),
                }
                for candidate in item.get("detection", {}).get("candidates", [])
            ],
        }
        for item in frame_debug.get("region_detections", [])
        if item.get("region_bbox", [0, 0, 0, 0])[1] < 420
    ], sort_keys=True))
    print("P3_PANEL_C_COLOR_DIAGNOSTIC " + json.dumps(panel_c_diagnostic, sort_keys=True))
    assert panel_c_diagnostic.get("family_detection", {}).get("status") == "MULTIPLE_CHROMATIC_FAMILIES", panel_c_diagnostic
    assert panel_c_diagnostic.get("family_detection", {}).get("family_count", 0) >= 2, panel_c_diagnostic
    assert panel_c_diagnostic.get("family_detection", {}).get("truncated") is False, panel_c_diagnostic
    assert panel_c_diagnostic.get("ocr_tick_labels_included", 0) >= 4, panel_c_diagnostic
    assert panel_c["bbox"][2] > panel_c["plot_frame_bbox_pixels"][2], panel_c_diagnostic

    # Exercise the actual Chem-Literature 1.1 package contract, not the
    # simplified standalone figure_inventory.json test layout.
    input_root = tmp_path / "runs" / "preprocessed"
    paper_dir = input_root / "paper-p3-real" / "01_preprocessing"
    image_relative = "extracted_figures/MAIN/P3_02.png"
    image_path = paper_dir / image_relative
    image_path.parent.mkdir(parents=True)
    shutil.copy2(source_image, image_path)

    # The adapter validates a referenced MAIN PDF by magic bytes and SHA256.
    # Keep this minimal fixture outside the upstream package; no source paper is
    # reopened or downloaded by this deterministic regression.
    source_pdf = tmp_path / "papers_pdf" / "paper-p3-real.pdf"
    source_pdf.parent.mkdir(parents=True)
    source_pdf_bytes = b"%PDF-1.7\narchived test fixture only\n"
    source_pdf.write_bytes(source_pdf_bytes)
    source_pdf_sha256 = hashlib.sha256(source_pdf_bytes).hexdigest()
    image_sha256 = hashlib.sha256(image_path.read_bytes()).hexdigest()
    with Image.open(image_path) as source:
        image_width, image_height = source.size

    (paper_dir / "main_analysis.md").write_text(
        "# Main Analysis\nP3_02 real-image regression fixture.\n",
        encoding="utf-8",
    )
    evidence_index = {
        "package_version": "1.1.0",
        "paper_id": "paper-p3-real",
        "metadata": {
            "doi": "10.0000/p3-real-regression",
            "title": "P3_02 real-image regression fixture",
            "has_si": False,
        },
        "inventory": {
            "main_pdf": {
                "path": str(source_pdf.resolve()),
                "sha256": source_pdf_sha256,
                "size_bytes": len(source_pdf_bytes),
                "page_count": 1,
            },
            "si_pdf": None,
            "supplementary_files": [],
        },
        "pages": [],
        "tables": [],
        "figures": [{
            "figure_id": "MAIN_FIG_P3_02",
            "doc_type": "MAIN",
            "page_number": 1,
            "bbox": [0.0, 0.0, 500.0, 350.0],
            "caption": "P3_02 archived figure used for regression testing",
        }],
        "si_references": [],
        "media_assets": [{
            "asset_id": "ASSET_P3_02",
            "doc_type": "MAIN",
            "asset_type": "figure",
            "source_file": source_pdf.name,
            "source_sha256": source_pdf_sha256,
            "relative_path": image_relative,
            "sha256": image_sha256,
            "extraction_method": "archived_real_image_fixture",
            "page_number": 1,
            "bbox": [0.0, 0.0, 500.0, 350.0],
            "figure_id": "MAIN_FIG_P3_02",
            "table_id": None,
            "caption": "P3_02 archived figure used for regression testing",
            "width": image_width,
            "height": image_height,
            "mime_type": "image/png",
            "is_tiny_icon": False,
        }],
        "processing_summary": {
            "total_main_pages": 1,
            "total_si_pages": 0,
            "total_tables_detected": 0,
            "total_figures_detected": 1,
            "total_si_references": 0,
            "scanned_pages_detected": 0,
            "images_extracted": 1,
            "grobid_status": "DISABLED",
            "warnings": [],
            "status": "COMPLETE",
        },
    }
    (paper_dir / "evidence_index.json").write_text(
        json.dumps(evidence_index, ensure_ascii=False),
        encoding="utf-8",
    )
    from scientific_figure_data.adapter import snapshot_paper
    snapshot = snapshot_paper(paper_dir, input_root)
    assert snapshot.detected_upstream_version == "1.1.0"
    assert "main_pdf" not in snapshot.missing_roles
    assert "figure_inventory" not in snapshot.missing_roles
    assert snapshot.external_sources[0]["status"] == "HASH_VERIFIED"

    def source_tree_hashes() -> dict[str, str]:
        return {
            path.relative_to(input_root).as_posix(): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in input_root.rglob("*")
            if path.is_file()
        }

    source_tree_before = source_tree_hashes()
    external_pdf_before = hashlib.sha256(source_pdf.read_bytes()).hexdigest()

    def cached_panel_ocr(panel_image_path: Path) -> list[dict]:
        if Path(panel_image_path).name == "P3_02.png":
            return [dict(row) for row in cached_ocr]
        stem = Path(panel_image_path).stem
        matched_panel = next(
            (
                panel for panel_id, panel in panel_map.items()
                if stem.endswith("_" + panel_id)
            ),
            None,
        )
        if matched_panel is None:
            return []
        x0, y0, x1, y1 = matched_panel["bbox"]
        local_rows = []
        for row in cached_ocr:
            polygon = row.get("polygon")
            if not isinstance(polygon, list) or not polygon:
                continue
            try:
                points = [
                    (float(point[0]), float(point[1]))
                    for point in polygon
                ]
            except (TypeError, ValueError, IndexError):
                continue
            center_x = sum(point[0] for point in points) / len(points)
            center_y = sum(point[1] for point in points) / len(points)
            if not (x0 <= center_x < x1 and y0 <= center_y < y1):
                continue
            local_row = dict(row)
            local_row["polygon"] = [
                [point[0] - x0, point[1] - y0]
                for point in points
            ]
            local_rows.append(local_row)
        return local_rows

    monkeypatch.setattr(ocr, "run_ocr", cached_panel_ocr)
    output_root = tmp_path / "output"
    result = process_paper(
        input_root,
        Path("paper-p3-real/01_preprocessing"),
        output_root,
        options={
            "ocr": True,
            "memory_limit_mb": 1024,
            "temp_disk_limit_mb": 512,
        },
        input_snapshot=snapshot,
    )
    source_tree_after = source_tree_hashes()
    external_pdf_after = hashlib.sha256(source_pdf.read_bytes()).hexdigest()
    assert source_tree_after == source_tree_before, (
        "The upstream Chem-Literature package must remain byte-identical."
    )
    assert external_pdf_after == external_pdf_before == source_pdf_sha256, (
        "The externally referenced MAIN PDF must remain byte-identical."
    )
    assert result["snapshot"]["detected_upstream_version"] == "1.1.0"
    assert result["snapshot"]["external_sources"][0]["status"] == "HASH_VERIFIED"
    assert str(source_pdf.resolve()) not in json.dumps(result["snapshot"]), (
        "Absolute external PDF paths must not leak into the serialized snapshot."
    )
    paper_output = output_root / "papers" / result["snapshot"]["paper_id"]
    layout = json.loads(
        (paper_output / "panel_layout.json").read_text(encoding="utf-8")
    )
    digitization = json.loads(
        (paper_output / "digitization.json").read_text(encoding="utf-8")
    )
    panel_rows = layout.get("panels", [])
    series_rows = digitization.get("series", [])
    width, height = segmentation["image_size"]
    assert result["figures"][0]["source_asset_status"] == "VERIFIED"
    assert result["figures"][0]["source_image_asset_sha256"] == image_sha256
    assert result["figures"][0]["source_pdf_integrity_status"] == "HASH_VERIFIED"
    summary = {
        "pipeline_result": {
            key: result.get(key)
            for key in ("status", "figure_count", "panel_count", "series_count")
        },
        "detected_panels": [
            {
                "panel_id": panel_id,
                "bbox": panel.get("bbox"),
                "plot_box": panel.get("plot_box"),
                "plot_frame": panel.get("plot_frame_bbox_pixels"),
                "score": panel.get("plot_frame_score"),
                "provenance": panel.get("segmentation_provenance"),
            }
            for panel_id, panel in panel_map.items()
        ],
        "frame_candidates": [
            {
                "bbox": candidate.get("pixel_bbox"),
                "score": candidate.get("score"),
                "type": candidate.get("candidate_type"),
                "source_region": candidate.get("source_region_bbox"),
                "parent": candidate.get("parent_plot_frame_bbox"),
                "local_gutter": candidate.get("local_gutter_axis"),
                "side_coverage": candidate.get("side_coverage"),
            }
            for candidate in segmentation.get("plot_frame_detection", {}).get(
                "candidates", []
            )
        ],
        "whitespace_split": segmentation.get("whitespace_split_diagnostic"),
        "region_detections": [
            {
                "region_bbox": item.get("region_bbox"),
                "mode": item.get("detection_mode"),
                "candidates": [
                    {
                        "bbox": candidate.get("pixel_bbox"),
                        "score": candidate.get("score"),
                        "side_coverage": candidate.get("side_coverage"),
                    }
                    for candidate in item.get("detection", {}).get("candidates", [])[:3]
                ],
            }
            for item in segmentation.get("plot_frame_detection", {}).get(
                "region_detections", []
            )
        ],
        "pipeline_panels": [
            {
                "panel_id": panel.get("panel_id"),
                "bbox": panel.get("bbox"),
                "plot_box": panel.get("plot_box"),
                "ocr_status": panel.get("ocr_status"),
            }
            for panel in panel_rows
        ],
        "series": [
            {
                "series_id": row.get("series_id"),
                "panel_id": row.get("panel_id"),
                "points_count": row.get("points_count", row.get("metadata", {}).get("points_count", 0)),
                "status": row.get("extraction_status"),
                "trace": row.get("metadata", {}).get("trace_specification"),
                "plot_box": row.get("metadata", {}).get("plot_box_pixels"),
                "x_calibration": row.get("metadata", {}).get("x_calibration"),
                "y_calibration": row.get("metadata", {}).get("y_calibration"),
                "y_axis_calibrations": row.get("metadata", {}).get("y_axis_calibrations"),
                "y_axis_side": row.get("y_axis_side"),
                "raster_qc": row.get("metadata", {}).get("raster_qc"),
                "trace_axis_assignment": row.get("metadata", {}).get("trace_specification", {}).get("series_axis_assignment"),
                "color": row.get("metadata", {}).get("color_detection"),
            }
            for row in series_rows
        ],
        "cached_ocr_rows": len(cached_ocr),
        "ocr_layout_evidence": segmentation.get("ocr_layout_evidence"),
        "source_image_size": [width, height],
    }
    print("P3_REAL_PIPELINE_SUMMARY " + json.dumps(summary, sort_keys=True))

    assert len(panel_rows) >= 5, json.dumps(summary, sort_keys=True)
    assert segmentation.get("ocr_layout_evidence", {}).get("status") == "APPLIED", json.dumps(summary, sort_keys=True)
    p3_c_series = [
        row for row in series_rows
        if row.get("panel_id") == next(
            (
                panel_id for panel_id, panel in panel_map.items()
                if panel is panel_c
            ),
            None,
        )
    ]
    assert any(row.get("points_count", 0) > 0 for row in p3_c_series), json.dumps(summary, sort_keys=True)
    calibrated_sides = set()
    for row in p3_c_series:
        calibrations = row.get("metadata", {}).get("y_axis_calibrations", {})
        if isinstance(calibrations, dict):
            calibrated_sides.update(
                side for side, calibration in calibrations.items()
                if isinstance(calibration, dict)
                and calibration.get("status") == "CALIBRATED_NUMERIC"
            )
    assert calibrated_sides >= {"LEFT", "RIGHT"}, json.dumps(summary, sort_keys=True)
    geometry_series = [
        row for row in p3_c_series
        if row.get("points_count", 0) >= 50
    ]
    # Connected-path tracing deliberately returns path fragments separately
    # when colour strokes touch or become ambiguous. Do not require the old
    # per-column median's inflated point/branch counts; require multiple
    # substantial, independently ordered paths without assigning a Y scale.
    assert len(geometry_series) >= 4, json.dumps(summary, sort_keys=True)
    assert sum(row.get("points_count", 0) >= 100 for row in geometry_series) >= 2, json.dumps(summary, sort_keys=True)
    for row in geometry_series:
        assert row.get("metadata", {}).get("y_calibration") is None, json.dumps(summary, sort_keys=True)
        assert row.get("y_axis_side") == "UNASSIGNED", json.dumps(summary, sort_keys=True)

    # The panel has two calibrated Y axes, but its axis text is achromatic and
    # the cached legend does not encode a unique axis-to-curve mapping. Keep
    # the measured pixel paths and both numeric calibrations, while ensuring
    # the pipeline does not silently choose one Y scale without evidence.
    for row in geometry_series:
        if row.get("y_axis_side") == "UNASSIGNED":
            assert row.get("metadata", {}).get("y_calibration") is None, json.dumps(summary, sort_keys=True)
            assert row.get("metadata", {}).get("trace_specification", {}).get(
                "series_axis_assignment", {}
            ).get("status") == "AMBIGUOUS_DUAL_Y_AXIS", json.dumps(summary, sort_keys=True)

    panel_csv = paper_output / "series" / f"MAIN_FIG_P3_02__{panel_c['panel_id']}" / "panel_series.csv"
    assert panel_csv.is_file(), str(panel_csv)
    with panel_csv.open("r", newline="", encoding="utf-8") as handle:
        csv_rows = list(csv.DictReader(handle))
    geometry_series_ids = {row["series_id"] for row in geometry_series}
    candidate_rows = [
        row for row in csv_rows
        if row.get("series_id") in geometry_series_ids
    ]
    assert candidate_rows, json.dumps(summary, sort_keys=True)
    for row in candidate_rows:
        assert row.get("y_mapping_status") == "AMBIGUOUS_DUAL_Y_AXIS", row
        assert row.get("y_axis_side") == "UNASSIGNED", row
        left_candidate = float(row["y_left_candidate"])
        right_candidate = float(row["y_right_candidate"])
        assert left_candidate != right_candidate, row
        assert row.get("y_value", "") == "", row


def test_p8_real_figure_pipeline_uses_panel_local_ocr_and_dual_y_mapping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the real published P8_06 input through the production paper pipeline.

    OCR rows are replayed from the already archived first run and translated
    into each automatically generated panel crop. This keeps the test
    deterministic and tests coordinate provenance/algorithm behavior without
    rerunning an OCR engine.
    """
    import shutil
    from PIL import Image

    from scientific_figure_data import ocr
    from scientific_figure_data.panel_segmentation import detect_panel_regions
    from scientific_figure_data.pipeline import process_paper

    fixture_root = Path(__file__).parent / "fixtures" / "real_figures"
    source_image = fixture_root / "P8_06.png"
    cached_ocr = json.loads(
        (fixture_root / "P8_06_ocr.json").read_text(encoding="utf-8")
    )["rows"]

    segmentation = detect_panel_regions(source_image)
    panel_map = {
        panel["panel_id"]: panel
        for panel in segmentation.get("panels", [])
    }
    assert len(panel_map) >= 4, segmentation

    # Focused diagnostic: P8_06 panel d is a single dual-Y plot. Inspect its
    # local frame candidates without changing production thresholds.
    p8_d_panel = next(
        (
            panel for panel in panel_map.values()
            if panel.get("bbox")
            and panel["bbox"][0] > segmentation["image_size"][0] * 0.55
            and panel["bbox"][1] > segmentation["image_size"][1] * 0.50
        ),
        None,
    )
    nested_plot_diagnostic = {"status": "P8_D_PANEL_NOT_FOUND", "candidates": []}
    if p8_d_panel is not None:
        p8_d_crop = tmp_path / "p8_d_panel_crop.png"
        with Image.open(source_image) as source:
            source.crop(tuple(p8_d_panel["bbox"])).save(p8_d_crop)

        # Inspect whether the red hue family contains multiple distinguishable
        # shades and whether blue marker columns are genuinely thick or merely
        # a connected sequence of small scatter markers.
        import numpy as np
        from scientific_figure_data.plot_region import _rgb_to_hsv_arrays
        with Image.open(p8_d_crop) as crop_image:
            crop_rgb = np.asarray(crop_image.convert("RGB"), dtype=np.uint8)
        plot_rgb = crop_rgb[50:301, 53:383]
        flat_rgb = plot_rgb.reshape(-1, 3)
        plot_hue, plot_sat, plot_val = _rgb_to_hsv_arrays(flat_rgb)
        color_probe = {}
        for family_name, hue_center in (("red", 356.085), ("blue", 209.087)):
            distance = np.abs((plot_hue - hue_center + 180.0) % 360.0 - 180.0)
            family_mask = (
                (distance <= 12.0) & (plot_sat >= 0.14) & (plot_val >= 0.20)
            ).reshape(plot_rgb.shape[:2])
            selected = plot_rgb[family_mask]
            bins = {}
            for color in selected:
                key = tuple(int(value // 16) for value in color)
                bins[key] = bins.get(key, 0) + 1
            top_bins = sorted(
                bins.items(), key=lambda item: (-item[1], item[0])
            )[:12]
            columns = {}
            for x in (54, 80, 120, 160, 200, 240, 280, 320, 350, 378):
                ys = np.flatnonzero(family_mask[:, x - 53])
                segments = []
                for y_value in ys:
                    y_int = int(y_value) + 50
                    if not segments or y_int - segments[-1][-1] > 2:
                        segments.append([y_int])
                    else:
                        segments[-1].append(y_int)
                columns[str(x)] = {
                    "count": int(len(ys)),
                    "span": int(ys.max() - ys.min()) if len(ys) else 0,
                    "segments": [
                        [segment[0], segment[-1]] for segment in segments
                    ],
                }
            color_probe[family_name] = {
                "pixel_count": int(selected.shape[0]),
                "rgb_bins_16": [
                    {"bin": list(key), "count": count}
                    for key, count in top_bins
                ],
                "saturation_quantiles": (
                    np.quantile(plot_sat[family_mask.reshape(-1)], [0.1, 0.5, 0.9]).round(3).tolist()
                    if len(selected) else []
                ),
                "value_quantiles": (
                    np.quantile(plot_val[family_mask.reshape(-1)], [0.1, 0.5, 0.9]).round(3).tolist()
                    if len(selected) else []
                ),
                "columns": columns,
            }
        print(
            "REAL_IMAGE_P8_D_COLOR_PROBE "
            + json.dumps(color_probe, sort_keys=True)
        )
        nested_plot_diagnostic = {
            "panel_bbox": p8_d_panel["bbox"],
            "default": detect_plot_box_candidates(p8_d_crop),
            "relaxed": detect_plot_box_candidates(
                p8_d_crop,
                max_candidates=24,
                minimum_line_fraction=0.06,
                minimum_adjacent_coverage=0.34,
                max_axis_lines=48,
            ),
        }
    print(
        "REAL_IMAGE_NESTED_PLOT_DIAGNOSTIC "
        + json.dumps(nested_plot_diagnostic, sort_keys=True)
    )

    input_root = tmp_path / "input"
    paper_dir = input_root / "paper-p8-real"
    paper_dir.mkdir(parents=True)
    shutil.copy2(source_image, paper_dir / "P8_06.png")
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps({
            "figures": [{
                "figure_id": "P8_06",
                "image_path": "P8_06.png",
                "panels": [],
            }]
        }),
        encoding="utf-8",
    )

    def cached_panel_ocr(panel_image_path: Path) -> list[dict]:
        if Path(panel_image_path).name == "P8_06.png":
            return [dict(row) for row in cached_ocr]
        stem = Path(panel_image_path).stem
        matched_panel = next(
            (
                panel for panel_id, panel in panel_map.items()
                if stem.endswith("_" + panel_id)
            ),
            None,
        )
        if matched_panel is None:
            return []
        x0, y0, x1, y1 = matched_panel["bbox"]
        local_rows = []
        for row in cached_ocr:
            polygon = row.get("polygon")
            if not isinstance(polygon, list) or not polygon:
                continue
            try:
                points = [
                    (float(point[0]), float(point[1]))
                    for point in polygon
                ]
            except (TypeError, ValueError, IndexError):
                continue
            center_x = sum(point[0] for point in points) / len(points)
            center_y = sum(point[1] for point in points) / len(points)
            if not (x0 <= center_x < x1 and y0 <= center_y < y1):
                continue
            local_row = dict(row)
            local_row["polygon"] = [
                [point[0] - x0, point[1] - y0]
                for point in points
            ]
            local_rows.append(local_row)
        return local_rows

    # Verify the translated OCR coordinates used by the pipeline for panel d.
    # This isolates whether right-axis tick labels are lost in crop mapping or
    # rejected by the numeric-anchor classifier.
    if p8_d_panel is not None:
        p8_local_rows = cached_panel_ocr(
            Path("diagnostic_" + p8_d_panel["panel_id"])
        )
        from scientific_figure_data.axis_text import extract_numeric_axis_anchors
        p8_anchor_probe = extract_numeric_axis_anchors(
            p8_local_rows, (53, 50, 383, 301)
        )
        p8_right_numeric_rows = []
        for row in p8_local_rows:
            polygon = row.get("polygon") or []
            if not polygon:
                continue
            cx = sum(float(point[0]) for point in polygon) / len(polygon)
            cy = sum(float(point[1]) for point in polygon) / len(polygon)
            if cx >= 380:
                p8_right_numeric_rows.append({
                    "text": row.get("text"),
                    "confidence": row.get("confidence"),
                    "center": [cx, cy],
                })
        print(
            "REAL_IMAGE_P8_D_AXIS_OCR_PROBE "
            + json.dumps({
                "row_count": len(p8_local_rows),
                "right_edge_rows": p8_right_numeric_rows,
                "anchors": p8_anchor_probe,
            }, sort_keys=True)
        )

    monkeypatch.setattr(ocr, "run_ocr", cached_panel_ocr)
    output_root = tmp_path / "output"
    result = process_paper(
        input_root,
        Path("paper-p8-real"),
        output_root,
        options={
            "ocr": True,
            "memory_limit_mb": 1024,
            "temp_disk_limit_mb": 512,
        },
    )

    paper_output = output_root / "papers" / result["snapshot"]["paper_id"]
    layout = json.loads(
        (paper_output / "panel_layout.json").read_text(encoding="utf-8")
    )
    digitization = json.loads(
        (paper_output / "digitization.json").read_text(encoding="utf-8")
    )
    panel_rows = layout.get("panels", [])
    series_rows = digitization.get("series", [])
    p8_bottom_right = {
        panel["panel_id"]
        for panel in panel_rows
        if panel.get("bbox")
        and panel["bbox"][0] + panel["bbox"][2] > 1.35 * segmentation["image_size"][0]
        and panel["bbox"][1] > 0.52 * segmentation["image_size"][1]
    }
    p8_dual_axis_series = [
        row for row in series_rows if row.get("panel_id") in p8_bottom_right
    ]
    summary = {
        "pipeline_result": {
            key: result.get(key)
            for key in ("status", "figure_count", "panel_count", "series_count")
        },
        "panels": [
            {
                "panel_id": row.get("panel_id"),
                "bbox": row.get("bbox"),
                "plot_box": row.get("plot_box"),
                "ocr_status": row.get("ocr_status"),
            }
            for row in panel_rows
        ],
        "series": [
            {
                "panel_id": row.get("panel_id"),
                "y_axis_side": row.get("y_axis_side"),
                "points_count": row.get("points_count", row.get("metadata", {}).get("points_count", 0)),
                "extraction_status": row.get("extraction_status"),
                "trace_status": row.get("metadata", {})
                    .get("trace_specification", {}).get("status"),
                "trace_reason": row.get("metadata", {})
                    .get("trace_specification", {}).get("reason"),
                "trace_specification": row.get("metadata", {})
                    .get("trace_specification"),
                "raster_qc": row.get("metadata", {}).get("raster_qc"),
                "axis_text_evidence": row.get("metadata", {})
                    .get("axis_text_evidence"),
                "calibration_errors": row.get("metadata", {})
                    .get("calibration_errors"),
                "x_calibration": row.get("metadata", {}).get("x_calibration"),
                "y_calibration": row.get("metadata", {}).get("y_calibration"),
                "plot_box_pixels": row.get("metadata", {}).get("plot_box_pixels"),
                "axis_assignment": row.get("metadata", {})
                    .get("series_axis_assignment"),
                "auto_color_candidate": row.get("metadata", {})
                    .get("trace_specification", {}).get("automatic_color_family_candidate"),
                "branch_detection": row.get("metadata", {}).get("raster_qc", {})
                    .get("branch_detection"),
                "branch_index": row.get("metadata", {}).get("raster_qc", {})
                    .get("branch_index"),
                "x_label": row.get("x_label"),
                "y_label": row.get("y_label"),
                "chart_family": row.get("metadata", {})
                    .get("chart_family_classification"),
                "axis_label_evidence": row.get("metadata", {})
                    .get("axis_label_evidence"),
                "axis_text_color_association": row.get("metadata", {})
                    .get("y_axis_text_color_association"),
                "x_axis_anchors": row.get("metadata", {})
                    .get("x_axis_anchors"),
                "y_axis_anchors": row.get("metadata", {})
                    .get("y_axis_anchors_by_side"),
                "color_detection": row.get("metadata", {})
                    .get("color_detection"),
                "color_families": row.get("metadata", {})
                    .get("color_family_detection"),
                "y_calibrations": list(row.get("metadata", {})
                    .get("y_axis_calibrations", {})),
            }
            for row in series_rows
        ],
    }

    assert result.get("panel_count", 0) >= 4, json.dumps(summary, sort_keys=True)
    assert len(panel_rows) >= 4, json.dumps(summary, sort_keys=True)
    assert all(row.get("plot_box") for row in panel_rows), json.dumps(summary, sort_keys=True)
    assert p8_bottom_right, json.dumps(summary, sort_keys=True)
    assert p8_dual_axis_series, json.dumps(summary, sort_keys=True)
    assert {row.get("y_axis_side") for row in p8_dual_axis_series} >= {
        "LEFT", "RIGHT",
    }, json.dumps(summary, sort_keys=True)
    assert len(p8_dual_axis_series) >= 3, json.dumps(summary, sort_keys=True)
    assert sum(row.get("points_count", 0) > 0 for row in p8_dual_axis_series) >= 3, json.dumps(summary, sort_keys=True)
    assert {
        row.get("y_axis_side") for row in p8_dual_axis_series if row.get("points_count", 0) > 0
    } >= {"LEFT", "RIGHT"}, json.dumps(summary, sort_keys=True)
