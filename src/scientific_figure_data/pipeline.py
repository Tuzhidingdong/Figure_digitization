from __future__ import annotations

import json
import math
import colorsys
import logging
import os
import re
import shutil
import stat
import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from .adapter import locate_pdf, snapshot_paper
from .calibration import calibration_to_dict, fit_linear_axis, map_pixel
from .axis_text import (extract_axis_labels, extract_native_numeric_axis_anchors,
                        extract_numeric_axis_anchors, split_axis_label_unit)
from .axis_recovery import (
    apply_shared_column_x_axis_inheritance, figure_axis_recovery_geometry,
    figure_plot_box_from_panel, has_vlm_axis_side_candidates,
    panel_bottom_sort_key, register_figure_axis_donor,
    run_figure_outer_margin_tick_rescue,
)
from .chart_classifier import classify_chart_family
from .context_index import PaperContextIndex
from .entities import SubjectEntity, link_series_to_subject
from .semantic_extraction import build_semantic_package, build_semantic_pass1
from .errors import OptionalDependencyError
from .hashing import atomic_write_json, sha256_file, sha256_json
from .models import AxisCalibration, JobState, PaperSnapshot, SeriesPoint, SeriesRecord, safe_id, namespaced_id
from .pdf_backend import PdfiumBackend
from .raster import (map_explicit_polyline, trace_monotonic_color,
                     detect_monotonic_color_branches)
from .profiles import (
    match_panel_ocr_evidence, match_target_figure, profile_registry_fingerprint,
)
from .condition_binding import (
    _panel_label_token, bind_conditions, extract_panel_caption_clause,
    extract_profile_matched_caption_clauses, normalize_condition_text,
)
from .plot_region import (
    detect_plot_box, extend_truncated_plot_box_right,
    detect_single_trace_color, detect_chromatic_color_families,
    detect_achromatic_trace_family, detect_colored_y_axis_spines,
    estimate_ocr_text_ink_color,
)
from .legend_mask import (
    _is_eligible_panel_legend_text, extract_panel_legend_entries,
)
from .panel_segmentation import detect_panel_regions
from .trace_spec import (
    generate_trace_specification, generate_vector_geometry_trace_specification,
)
from .reconstruction import render_series_artifacts, build_panel_comparison_sheet
from .qc import build_series_qc_report, load_thresholds
from .storage import write_paper_artifacts, append_panel_series_csv
from .taxonomy import context_pattern_kind
from .vector_paths import choose_vector_paths, pdf_points_to_crop_pixels


_LOGGER = logging.getLogger(__name__)


def _rmtree_readonly_onerror(func, path, exc_info):
    """Retry a failed rmtree operation after clearing a Windows read-only bit."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        original_error = exc_info[1] if isinstance(exc_info, tuple) else None
        if original_error is not None:
            raise original_error
        raise


def _safe_rmtree(path: str | Path) -> None:
    """Remove a directory tree, unlocking read-only files when Windows requires it."""
    shutil.rmtree(path, onerror=_rmtree_readonly_onerror)


def _run_axis_margin_strip_ocr(
    image_path: Path,
    plot_box_pixels: tuple[int, int, int, int],
    axes: list[str],
    *,
    ocr_runner=None,
    upscale: float = 3.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """OCR deficient plot-edge strips and map tiled OCR polygons to panel pixels."""
    if not 2.0 <= float(upscale) <= 3.0:
        raise ValueError("Axis margin OCR upscale must be between 2x and 3x")
    from PIL import Image, ImageOps

    with Image.open(image_path) as source:
        width, height = source.size
    x0, y0, x1, y1 = [int(round(float(value))) for value in plot_box_pixels]
    if x1 <= x0 or y1 <= y0:
        return [], {"status": "NOT_APPLIED", "reason": "INVALID_PLOT_BOX", "strips": []}
    plot_width, plot_height = x1 - x0, y1 - y0
    horizontal_pad = max(8, int(round(plot_width * 0.22)))
    x_axis_vertical_pad = max(14, int(round(plot_height * 0.30)))
    inner_x = max(4, int(round(plot_width * 0.035)))
    inner_y = max(4, int(round(plot_height * 0.035)))
    x_axis_inner_y = max(8, int(round(plot_height * 0.08)))
    requested = {str(axis).lower() for axis in axes if str(axis).lower() in {"x", "y"}}
    strip_specs = []
    if "y" in requested:
        y_inner_right = min(
            width, x0 + max(12, int(round(plot_width * 0.36)))
        )
        strip_specs.append((
            "y",
            (max(0, x0 - horizontal_pad), max(0, y0 - inner_y),
             y_inner_right, min(height, y1 + inner_y)),
        ))
    if "x" in requested:
        strip_specs.append((
            "x",
            (max(0, x0 - horizontal_pad), max(0, y1 - x_axis_inner_y),
             min(width, max(x1 + inner_x, width)),
             min(height, y1 + x_axis_vertical_pad)),
        ))

    if ocr_runner is None:
        from .ocr import run_ocr
        ocr_runner = run_ocr

    def _tile_bounds(bounds):
        left, top, right, bottom = bounds
        strip_width = right - left
        strip_height = bottom - top
        aspect_ratio = strip_width / float(max(1, strip_height))
        if aspect_ratio <= 4.0:
            return [bounds]
        tile_count = min(3, max(2, int(math.ceil(aspect_ratio / 3.5))))
        tile_width = min(
            strip_width,
            int(math.ceil(
                strip_width / (tile_count - 0.15 * (tile_count - 1))
            )),
        )
        max_start = max(0, strip_width - tile_width)
        starts = [
            int(round(index * max_start / float(tile_count - 1)))
            for index in range(tile_count)
        ]
        return [
            (left + start, top, left + min(strip_width, start + tile_width), bottom)
            for start in starts
        ]

    def _polygon_bounds(polygon):
        xs = [float(point[0]) for point in polygon]
        ys = [float(point[1]) for point in polygon]
        return min(xs), min(ys), max(xs), max(ys)

    def _same_ocr_record(first, second):
        first_text = " ".join(str(first.get("text", "")).casefold().split())
        second_text = " ".join(str(second.get("text", "")).casefold().split())
        if not first_text or first_text != second_text:
            return False
        first_box = _polygon_bounds(first["polygon"])
        second_box = _polygon_bounds(second["polygon"])
        ix0 = max(first_box[0], second_box[0])
        iy0 = max(first_box[1], second_box[1])
        ix1 = min(first_box[2], second_box[2])
        iy1 = min(first_box[3], second_box[3])
        intersection = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
        first_area = max(0.0, first_box[2] - first_box[0]) * max(
            0.0, first_box[3] - first_box[1]
        )
        second_area = max(0.0, second_box[2] - second_box[0]) * max(
            0.0, second_box[3] - second_box[1]
        )
        union = first_area + second_area - intersection
        if union > 0 and intersection / union >= 0.50:
            return True
        first_center = (
            (first_box[0] + first_box[2]) / 2.0,
            (first_box[1] + first_box[3]) / 2.0,
        )
        second_center = (
            (second_box[0] + second_box[2]) / 2.0,
            (second_box[1] + second_box[3]) / 2.0,
        )
        center_distance = math.hypot(
            first_center[0] - second_center[0],
            first_center[1] - second_center[1],
        )
        width_similarity = abs(
            (first_box[2] - first_box[0]) - (second_box[2] - second_box[0])
        )
        height_similarity = abs(
            (first_box[3] - first_box[1]) - (second_box[3] - second_box[1])
        )
        return (
            center_distance <= 2.0
            and width_similarity <= 3.0
            and height_similarity <= 3.0
        )

    def _confidence(row):
        try:
            return float(row.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            return 0.0

    mapped_rows: list[dict[str, Any]] = []
    strip_diagnostics: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="sfd-axis-margin-") as temp_root:
        for axis, bounds in strip_specs:
            left, top, right, bottom = bounds
            if right - left < 2 or bottom - top < 2:
                strip_diagnostics.append({
                    "axis": axis, "status": "SKIPPED_INVALID_STRIP",
                    "bbox_pixels": list(bounds), "record_count": 0,
                })
                continue

            tiles = _tile_bounds(bounds)
            tile_diagnostics = []
            strip_rows: list[dict[str, Any]] = []
            successful_tiles = 0
            failed_tiles = 0
            duplicate_count = 0
            with Image.open(image_path) as original:
                for tile_index, tile in enumerate(tiles, 1):
                    tile_left, tile_top = tile[0], tile[1]
                    tile_path = Path(temp_root) / f"{axis}-tile-{tile_index:02d}.png"
                    with original.crop(tile) as cropped:
                        grayscale = ImageOps.grayscale(cropped)
                        padded = ImageOps.expand(grayscale, border=20, fill=255)
                        scaled = padded.resize(
                            (max(1, int(round(padded.width * upscale))),
                             max(1, int(round(padded.height * upscale)))),
                            resample=Image.Resampling.LANCZOS,
                        )
                        scaled.save(tile_path, format="PNG")
                        scaled_size = list(scaled.size)
                        source_tile_size = list(cropped.size)
                        scaled.close()
                        padded.close()
                        grayscale.close()

                    tile_record_count = 0
                    try:
                        rows = ocr_runner(tile_path) or []
                    except Exception as exc:
                        failed_tiles += 1
                        tile_diagnostics.append({
                            "tile_index": tile_index,
                            "bbox_pixels": list(tile),
                            "status": "OCR_FAILED",
                            "upscale": float(upscale),
                            "white_padding_pixels": 20,
                            "source_size": source_tile_size,
                            "scaled_size": scaled_size,
                            "error_type": type(exc).__name__,
                            "message": str(exc)[:300],
                            "record_count": 0,
                        })
                        continue

                    successful_tiles += 1
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        polygon = row.get("polygon")
                        if not isinstance(polygon, (list, tuple)) or len(polygon) < 2:
                            continue
                        mapped_polygon = []
                        for point in polygon:
                            if not isinstance(point, (list, tuple)) or len(point) < 2:
                                continue
                            try:
                                mapped_polygon.append([
                                    tile_left + (float(point[0]) - 20.0 * upscale) / upscale,
                                    tile_top + (float(point[1]) - 20.0 * upscale) / upscale,
                                ])
                            except (TypeError, ValueError, OverflowError):
                                continue
                        if len(mapped_polygon) < 2:
                            continue
                        localized = dict(row)
                        localized["polygon"] = mapped_polygon
                        localized["axis_margin_strip"] = axis
                        localized["axis_margin_strip_bbox_pixels"] = list(bounds)
                        localized["axis_margin_strip_tile_bbox_pixels"] = list(tile)
                        duplicate_index = next((
                            index for index, previous in enumerate(strip_rows)
                            if _same_ocr_record(previous, localized)
                        ), None)
                        if duplicate_index is not None:
                            duplicate_count += 1
                            previous = strip_rows[duplicate_index]
                            if _confidence(localized) > _confidence(previous):
                                strip_rows[duplicate_index] = localized
                        else:
                            strip_rows.append(localized)
                            tile_record_count += 1
                    tile_diagnostics.append({
                        "tile_index": tile_index,
                        "bbox_pixels": list(tile),
                        "status": "OCR_COMPLETED",
                        "upscale": float(upscale),
                        "white_padding_pixels": 20,
                        "source_size": source_tile_size,
                        "scaled_size": scaled_size,
                        "record_count": tile_record_count,
                    })

            mapped_rows.extend(strip_rows)
            strip_status = (
                "OCR_FAILED" if successful_tiles == 0 and failed_tiles
                else "OCR_COMPLETED_WITH_ERRORS" if failed_tiles
                else "OCR_COMPLETED"
            )
            strip_diagnostics.append({
                "axis": axis,
                "status": strip_status,
                "bbox_pixels": list(bounds),
                "upscale": float(upscale),
                "white_padding_pixels": 20,
                "record_count": len(strip_rows),
                "tile_count": len(tiles),
                "tiling": "HORIZONTAL_OVERLAP" if len(tiles) > 1 else "NONE",
                "overlap_fraction": 0.15 if len(tiles) > 1 else 0.0,
                "duplicate_record_count": duplicate_count,
                "tiles": tile_diagnostics,
            })
    return mapped_rows, {
        "status": "APPLIED" if strip_specs else "NOT_APPLIED",
        "upscale": float(upscale),
        "requested_axes": sorted(requested),
        "rescued_ocr_record_count": len(mapped_rows),
        "strips": strip_diagnostics,
    }

def _merge_ocr_evidence_rows(
    original_rows: list[dict[str, Any]] | None,
    rescued_rows: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Merge OCR rows without duplicating the same text at the same pixel."""
    import unicodedata

    merged = [dict(row) for row in (original_rows or []) if isinstance(row, dict)]
    for row in rescued_rows or []:
        if not isinstance(row, dict):
            continue
        polygon = row.get("polygon") or []
        try:
            center = (
                sum(float(point[0]) for point in polygon) / len(polygon),
                sum(float(point[1]) for point in polygon) / len(polygon),
            )
        except (TypeError, ValueError, IndexError, ZeroDivisionError):
            center = (None, None)
        normalized_text = unicodedata.normalize(
            "NFKC", str(row.get("text") or row.get("txt") or "")
        ).strip().casefold()
        duplicate = False
        for existing in merged:
            existing_polygon = existing.get("polygon") or []
            try:
                existing_center = (
                    sum(float(point[0]) for point in existing_polygon) / len(existing_polygon),
                    sum(float(point[1]) for point in existing_polygon) / len(existing_polygon),
                )
            except (TypeError, ValueError, IndexError, ZeroDivisionError):
                existing_center = (None, None)
            existing_text = unicodedata.normalize(
                "NFKC", str(existing.get("text") or existing.get("txt") or "")
            ).strip().casefold()
            if (
                normalized_text == existing_text
                and center[0] is not None and existing_center[0] is not None
                and abs(center[0] - existing_center[0]) <= 3.0
                and abs(center[1] - existing_center[1]) <= 3.0
            ):
                duplicate = True
                break
        if not duplicate:
            merged.append(dict(row))
    return merged


def _filter_profile_sibling_panels(
    panels: list[dict[str, Any]],
    series: list[SeriesRecord],
    marker_series_candidates: list[dict[str, Any]],
    panel_comparison_items: list[dict[str, Any]],
    paper_output: Path,
) -> list[dict[str, Any]]:
    """Skip OCR-negative siblings only after one same-figure positive match."""
    by_figure: dict[str, list[dict[str, Any]]] = {}
    for panel in panels:
        if isinstance(panel, dict):
            by_figure.setdefault(str(panel.get("figure_id") or ""), []).append(panel)

    skipped_keys: set[tuple[str, str]] = set()
    diagnostics: list[dict[str, Any]] = []
    for figure_id, figure_panels in by_figure.items():
        if len(figure_panels) < 2:
            continue
        positive_panels = [
            panel for panel in figure_panels
            if isinstance(panel.get("profile_ocr_evidence"), dict)
            and panel["profile_ocr_evidence"].get("positive_match")
        ]
        if not positive_panels:
            diagnostics.append({
                "figure_id": figure_id,
                "status": "PRESERVED_NO_POSITIVE_OCR_MATCH",
                "panel_count": len(figure_panels),
                "skipped_panel_ids": [],
            })
            continue

        matched_labels = {
            str(label).strip().upper()
            for panel in figure_panels
            for label in (panel.get("matched_panel_labels") or [])
            if label not in (None, "")
        }
        positive_ids = {str(panel.get("panel_id") or "") for panel in positive_panels}
        skipped_ids = []
        for panel in figure_panels:
            panel_id = str(panel.get("panel_id") or "")
            label = str(panel.get("panel_label") or "").strip().upper()
            if panel_id in positive_ids or (label and label in matched_labels):
                panel["profile_filter_status"] = "RETAINED_PROFILE_OCR_MATCH"
                continue
            panel["status"] = "SKIPPED_NON_TARGET_SIBLING_PANEL"
            panel["profile_filter_status"] = "SKIPPED_NON_TARGET_SIBLING_PANEL"
            panel["profile_filter_diagnostic"] = {
                "reason": "SAME_FIGURE_HAS_POSITIVE_OCR_MATCH_AND_PANEL_HAS_NO_POSITIVE_OR_LABEL_MATCH",
                "positive_panel_ids": sorted(positive_ids),
                "matched_panel_labels": sorted(matched_labels),
            }
            skipped_keys.add((figure_id, panel_id))
            skipped_ids.append(panel_id)
        diagnostics.append({
            "figure_id": figure_id,
            "status": "APPLIED" if skipped_ids else "NO_SIBLING_REMOVED",
            "panel_count": len(figure_panels),
            "positive_panel_ids": sorted(positive_ids),
            "matched_panel_labels": sorted(matched_labels),
            "skipped_panel_ids": sorted(skipped_ids),
        })

    if skipped_keys:
        series[:] = [
            record for record in series
            if (
                str(getattr(record, "figure_id", "")),
                str(getattr(record, "panel_id", "")),
            ) not in skipped_keys
        ]
        marker_series_candidates[:] = [
            candidate for candidate in marker_series_candidates
            if (
                str(candidate.get("figure_id") or ""),
                str(candidate.get("panel_id") or ""),
            ) not in skipped_keys
        ]
        panel_comparison_items[:] = [
            item for item in panel_comparison_items
            if (
                str(item.get("figure_id") or ""),
                str(item.get("panel_id") or ""),
            ) not in skipped_keys
        ]
        for figure_id, panel_id in skipped_keys:
            series_path = paper_output / "series" / f"{figure_id}__{panel_id}"
            if series_path.exists():
                _safe_rmtree(series_path)
    return diagnostics



def _resolve_profile_matched_panel_caption_clause(
    figure_caption: Any,
    panel_caption_clause: str,
    panel_label: Any,
    task_profile: dict | None,
    panel_profile_ocr_match: dict | None,
    panel_ocr_texts: Any = None,
    condition_slots: Any = None,
) -> tuple[str, str | None]:
    """Resolve an unlabelled panel clause using profile rules and local OCR."""
    if panel_caption_clause or _panel_label_token(panel_label) is not None:
        return panel_caption_clause, None
    if (
        not isinstance(task_profile, dict)
        or not isinstance(panel_profile_ocr_match, dict)
        or panel_profile_ocr_match.get("positive_match") is not True
    ):
        return panel_caption_clause, None
    selected_clause, provenance = extract_profile_matched_caption_clauses(
        figure_caption,
        task_profile.get("target_selection"),
        panel_ocr_texts=panel_ocr_texts,
        condition_slots=condition_slots,
        return_provenance=True,
    )
    if not selected_clause:
        return panel_caption_clause, None
    return selected_clause, provenance


def _panel_caption_label(panel: dict, panel_index: int, figure: dict) -> str:
    """Resolve an explicit subfigure label or the segmenter's caption-label order."""
    for key in ("panel_label", "label", "letter"):
        value = panel.get(key)
        if value not in (None, ""):
            return str(value)

    segmentation = figure.get("panel_segmentation")
    labels = (
        segmentation.get("caption_panel_labels", [])
        if isinstance(segmentation, dict) else []
    )
    if isinstance(labels, list) and 0 < panel_index <= len(labels):
        value = labels[panel_index - 1]
        if value not in (None, ""):
            return str(value)
    return str(panel.get("panel_id") or panel.get("id") or panel_index)


def _attach_legend_ocr_context(
    series_records: list[Any], legend_text_rows: Any,
) -> None:
    """Attach the best-matching in-plot legend OCR line to each series context."""
    if not isinstance(legend_text_rows, list) or not series_records:
        return

    rows = []
    for row in legend_text_rows:
        if isinstance(row, dict):
            value = normalize_condition_text(row.get("text", "")).strip()
        else:
            value = normalize_condition_text(row).strip()
        if value and value.casefold() not in {item.casefold() for item in rows}:
            rows.append(value)
    if not rows:
        return

    def compact(value: Any) -> str:
        return re.sub(r"\s+", " ", normalize_condition_text(value)).strip().casefold()

    for index, record in enumerate(series_records):
        metadata = getattr(record, "metadata", None)
        if not isinstance(metadata, dict):
            metadata = {}
        contexts = metadata.get("condition_contexts")
        if not isinstance(contexts, dict):
            contexts = {}

        aliases = [
            metadata.get("legend_label"),
            metadata.get("series_context"),
            getattr(record, "label", None),
        ]
        normalized_aliases = [compact(value) for value in aliases if compact(value)]
        matched = [
            row for row in rows
            if any(
                alias == compact(row)
                or (len(alias) >= 3 and (alias in compact(row) or compact(row) in alias))
                for alias in normalized_aliases
            )
        ]
        if not matched and len(rows) == len(series_records):
            matched = [rows[index]]
        elif not matched and len(series_records) == 1:
            matched = rows

        fragments = [
            contexts.get("SERIES", ""),
            getattr(record, "label", ""),
            *matched,
        ]
        selected = []
        seen = set()
        for fragment in fragments:
            value = normalize_condition_text(fragment).strip()
            key = value.casefold()
            if value and key not in seen:
                seen.add(key)
                selected.append(value)
        if selected:
            contexts["SERIES"] = "\n".join(selected)
            metadata["condition_contexts"] = contexts
            metadata["legend_ocr_text_rows"] = matched
            record.metadata = metadata


ALGORITHM_VERSION = "2.1.0"


_ALGORITHM_SOURCE_FILES = (
    "pipeline.py", "adapter.py", "manifest.py", "models.py",
    "pdf_backend.py", "vector_paths.py", "plot_region.py", "chart_classifier.py",
    "axis_text.py", "raster.py", "calibration.py", "semantics.py",
    "entities.py", "context_index.py", "storage.py", "profiles.py",
    "qc.py", "hashing.py", "ocr.py", "panel_segmentation.py", "trace_spec.py",
    "reconstruction.py", "semantic_extraction.py", "marker_extractor.py",
    "condition_binding.py", "exporter.py",
)
_ALGORITHM_FINGERPRINT_CACHE: str | None = None


def algorithm_implementation_fingerprint() -> str:
    """Content fingerprint for all modules that can affect persisted scientific results."""
    global _ALGORITHM_FINGERPRINT_CACHE
    if _ALGORITHM_FINGERPRINT_CACHE is None:
        package_root = Path(__file__).resolve().parent
        files = []
        for name in _ALGORITHM_SOURCE_FILES:
            path = package_root / name
            if path.is_file():
                files.append((name, sha256_file(path)))
        repository_root = package_root.parents[1]
        for relative_path in (
            Path("schemas/v2.1_semantic_contract.schema.json"),
            Path("schemas/gold_benchmark_manifest.schema.json"),
        ):
            path = repository_root / relative_path
            if path.is_file():
                files.append((relative_path.as_posix(), sha256_file(path)))
        _ALGORITHM_FINGERPRINT_CACHE = sha256_json(files)
    return _ALGORITHM_FINGERPRINT_CACHE


def processing_stage_state(
    snapshot: PaperSnapshot, paper_dir: Path, output_root: Path, options: dict | None = None,
) -> dict:
    options = options or {}
    overrides = _load_overrides(paper_dir, output_root, snapshot.paper_id)
    threshold_path = Path(options["qc_thresholds"]) if options.get("qc_thresholds") else None
    thresholds = load_thresholds(threshold_path)
    algorithm_fingerprint = algorithm_implementation_fingerprint()
    profile_fingerprint = profile_registry_fingerprint()
    relevant_options = {
        "render_scale": float(options.get("render_scale", 1.5)),
        "max_render_pixels": int(options.get("max_render_pixels", 10_240_000)),
        "max_render_long_edge": int(options.get("max_render_long_edge", 3200)),
        "memory_soft_limit_mb": int(options.get("memory_soft_limit_mb", 1434)),
        "memory_hard_limit_mb": int(options.get("memory_hard_limit_mb", 1843)),
        "temp_disk_limit_mb": int(options.get("temp_disk_limit_mb", 2048)),
        "context_memory_budget": int(options.get("context_memory_budget", 500_000)),
        "ocr": bool(options.get("ocr", False)),
    }
    layout_backend = str(options.get("layout_backend", "none"))
    if layout_backend != "none":
        relevant_options["layout_backend"] = layout_backend
        relevant_options["layout_dpi"] = int(options.get("layout_dpi", 200))
        from .pdf_layout_adapter import __file__ as layout_adapter_path
        relevant_options["layout_adapter_sha256"] = sha256_file(Path(layout_adapter_path))
    semantic_provider_mode = str(options.get("semantic_provider", "none"))
    if semantic_provider_mode != "none":
        relevant_options["semantic_provider"] = semantic_provider_mode
        relevant_options["semantic_max_figure_calls_per_paper"] = int(
            options.get("semantic_max_figure_calls_per_paper", 8)
        )
        relevant_options["semantic_max_panel_calls"] = int(
            options.get("semantic_max_panel_calls", 30)
        )
        relevant_options["semantic_figure_fallback_policy"] = str(
            options.get("semantic_figure_fallback_policy", "zero-match-only")
        )
        from .semantic_provider import (
            SemanticProviderConfig,
            __file__ as semantic_provider_path,
        )
        try:
            environment_config = SemanticProviderConfig.from_env()
        except (TypeError, ValueError):
            environment_config = SemanticProviderConfig()
            relevant_options["semantic_configuration_status"] = "INVALID_ENVIRONMENT_CONFIGURATION"
        relevant_options["semantic_model"] = (
            options.get("semantic_model") or environment_config.model
        )
        relevant_options["semantic_base_url"] = (
            options.get("semantic_base_url") or environment_config.base_url
        )
        relevant_options["semantic_timeout_s"] = (
            options.get("semantic_timeout_s")
            if options.get("semantic_timeout_s") is not None
            else environment_config.timeout_s
        )
        relevant_options["semantic_provider_sha256"] = sha256_file(Path(semantic_provider_path))
    payload = {
        "input_fingerprint": snapshot.input_fingerprint,
        "algorithm_version": ALGORITHM_VERSION,
        "algorithm_implementation_fingerprint": algorithm_fingerprint,
        "profile_config_fingerprint": profile_fingerprint,
        "qc_thresholds": thresholds,
        "overrides": overrides,
        "options": relevant_options,
    }
    return {
        "stage_fingerprint": sha256_json(payload),
        "algorithm_version": ALGORITHM_VERSION,
        "algorithm_implementation_fingerprint": algorithm_fingerprint,
        "profile_config_fingerprint": profile_fingerprint,
        "qc_thresholds": thresholds,
        "overrides": overrides,
        "options": relevant_options,
    }


def bundle_is_intact(paper_root: Path) -> bool:
    bundle_path = paper_root / "paper_bundle.json"
    if not bundle_path.is_file():
        return False
    try:
        bundle = _json_file(bundle_path)
        digitization = _json_file(paper_root / "digitization.json")
        if (bundle.get("input_fingerprint") != digitization.get("input_fingerprint")
                or bundle.get("stage_fingerprint") != digitization.get("stage_fingerprint")):
            return False
        hashes = bundle.get("content_hashes", {})
        required = {
            "paper_manifest.json", "figure_inventory.json", "panel_layout.json",
            "digitization.json",
        }
        if not required.issubset(hashes):
            return False
        for relative, expected_hash in hashes.items():
            artifact = (paper_root / relative).resolve()
            try:
                artifact.relative_to(paper_root.resolve())
            except ValueError:
                return False
            if not artifact.is_file() or sha256_file(artifact) != expected_hash:
                return False
        return True
    except (OSError, ValueError, TypeError, KeyError):
        return False



def _json_file(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _paper_relative_artifact(artifact_path: str, paper_relative: str) -> str:
    path = Path(artifact_path)
    base = Path(paper_relative)
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def _inventory(paper_dir: Path, snapshot: PaperSnapshot) -> tuple[list[dict], Path | None]:
    preferred = {"figure_inventory": 0, "evidence_index": 1}
    candidates = sorted(
        (artifact for artifact in snapshot.artifacts
         if artifact.role in preferred and Path(artifact.path).suffix.lower() == ".json"),
        key=lambda item: (preferred[item.role], item.path.casefold()),
    )
    for artifact in candidates:
        rel = _paper_relative_artifact(artifact.path, snapshot.source_dir)
        path = paper_dir / rel
        if not path.is_file():
            continue
        try:
            data = _json_file(path)
        except (OSError, ValueError):
            continue
        if isinstance(data, list):
            figures = data
        elif isinstance(data, dict):
            figures = None
            for key in ("figures", "items", "figure_inventory", "figure_index"):
                value = data.get(key)
                if isinstance(value, list):
                    figures = value
                    break
                if isinstance(value, dict) and isinstance(value.get("figures"), list):
                    figures = value["figures"]
                    break
        else:
            figures = None
        if figures is not None:
            normalized = [dict(item) for item in figures if isinstance(item, dict)]
            # Chem-Literature links MAIN figure crops through media_assets. The
            # figure bbox may be a caption bbox, so failed asset verification must
            # not fall back to cropping that bbox from the source PDF.
            if isinstance(data, dict) and path.name == "evidence_index.json":
                assets_by_figure: dict[tuple[str, str], list[dict[str, Any]]] = {}
                media_assets = data.get("media_assets")
                if isinstance(media_assets, list):
                    for asset in media_assets:
                        if not isinstance(asset, dict) or asset.get("asset_type") != "figure":
                            continue
                        figure_id = str(asset.get("figure_id") or "").strip()
                        if not figure_id:
                            continue
                        doc_type = str(asset.get("doc_type") or "MAIN").upper()
                        relative_path = asset.get("relative_path")
                        status = "VERIFIED"
                        asset_path = _safe_local_file(paper_dir, relative_path)
                        if not isinstance(relative_path, str) or not relative_path:
                            status = "MISSING_PATH"
                        elif asset_path is None:
                            candidate = (paper_dir / relative_path).resolve()
                            try:
                                candidate.relative_to(paper_dir.resolve())
                                status = "MISSING_FILE"
                            except ValueError:
                                status = "PATH_OUTSIDE_PACKAGE"
                        else:
                            expected_hash = str(asset.get("sha256") or "").strip().lower()
                            if not expected_hash:
                                status = "MISSING_SHA256"
                            else:
                                try:
                                    if sha256_file(asset_path) != expected_hash:
                                        status = "HASH_MISMATCH"
                                except OSError:
                                    status = "UNREADABLE"
                        key = (figure_id, doc_type)
                        assets_by_figure.setdefault(key, []).append({
                            "asset": asset, "status": status,
                        })

                for figure in normalized:
                    key = (str(figure.get("figure_id") or figure.get("id") or "").strip(),
                           str(figure.get("doc_type") or "MAIN").upper())
                    candidates = assets_by_figure.get(key, [])
                    if not candidates:
                        if figure.get("image_path"):
                            local_image = _safe_local_file(paper_dir, str(figure["image_path"]))
                            figure["image_asset_status"] = (
                                "LOCAL_PATH_VERIFIED" if local_image else "MISSING_FILE"
                            )
                        else:
                            figure["image_asset_status"] = "NO_EXACT_ASSET"
                        continue
                    unique_claims = {
                        (item["asset"].get("relative_path"), item["asset"].get("sha256"))
                        for item in candidates
                    }
                    if len(unique_claims) > 1:
                        figure["image_asset_status"] = "AMBIGUOUS"
                        continue
                    selected = candidates[0]
                    asset = selected["asset"]
                    status = selected["status"]
                    figure["image_asset_status"] = status
                    figure["media_asset_metadata"] = {
                        key: asset.get(key) for key in (
                            "asset_id", "bbox", "page_number", "extraction_method",
                            "coordinate_space", "bbox_coordinate_space", "page_rotation_degrees",
                            "page_width_pdf", "page_height_pdf", "source_pdf_sha256",
                        ) if asset.get(key) is not None
                    }
                    if status == "VERIFIED" and asset.get("relative_path") and not figure.get("image_path"):
                        figure["image_path"] = asset["relative_path"]
                        figure["image_asset_sha256"] = asset.get("sha256")
                        figure["image_asset_id"] = asset.get("asset_id")
            for figure in normalized:
                if not figure.get("image_path"):
                    continue
                if figure.get("image_asset_status") not in {
                    None, "LOCAL_PATH_VERIFIED", "NO_EXACT_ASSET",
                }:
                    continue
                local_image = _safe_local_file(paper_dir, str(figure["image_path"]))
                if local_image is None:
                    figure["image_asset_status"] = "MISSING_FILE"
                    figure.pop("image_path", None)
                    continue
                relative_image = local_image.relative_to(paper_dir.resolve()).as_posix()
                source_prefix = (
                    "" if snapshot.source_dir in {"", ".", "root-paper"}
                    else snapshot.source_dir.replace("\\", "/").strip("/")
                )
                snapshot_path = "/".join(
                    part for part in (source_prefix, relative_image) if part
                )
                artifact = next(
                    (item for item in snapshot.artifacts if item.path == snapshot_path),
                    None,
                )
                if artifact is None:
                    figure["image_asset_status"] = "UNTRACKED_SOURCE_IMAGE"
                    figure.pop("image_path", None)
                    continue
                try:
                    actual_hash = sha256_file(local_image)
                except OSError:
                    figure["image_asset_status"] = "UNREADABLE"
                    figure.pop("image_path", None)
                    continue
                figure["image_asset_sha256"] = artifact.sha256
                if actual_hash != artifact.sha256:
                    figure["image_asset_status"] = "HASH_MISMATCH"
                    figure.pop("image_path", None)
                elif figure.get("image_asset_status") in {None, "LOCAL_PATH_VERIFIED", "NO_EXACT_ASSET"}:
                    figure["image_asset_status"] = "LOCAL_PATH_HASH_VERIFIED"
            return normalized, path
    return [], None


def _copy_image_asset_to_evidence(
    source_path: Path, destination: Path, expected_sha256: str | None = None,
) -> Path | None:
    """Copy a source image atomically, rechecking its upstream content hash."""
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source_hash = sha256_file(source_path)
        if expected_sha256 and source_hash != expected_sha256:
            return None
        shutil.copyfile(source_path, temporary)
        if expected_sha256 and sha256_file(temporary) != expected_sha256:
            temporary.unlink()
            return None
        temporary.replace(destination)
        return destination
    except OSError:
        try:
            temporary.unlink()
        except OSError:
            pass
        return None


def _may_use_source_pdf_bbox_fallback(source_figure: dict, panel: dict) -> bool:
    """Do not guess a PDF crop when an upstream evidence_index asset is unresolved."""
    return not source_figure.get("image_asset_status") or bool(panel.get("image_path"))




def _resolve_si_pdf_path(
    paper_dir: Path,
    input_root: Path,
    source_figure: dict,
    snapshot: PaperSnapshot,
    main_pdf_path: Path | None,
) -> Path | None:
    """Resolve only an SI PDF that belongs to the input package.

    Explicit source-figure references take precedence, followed by indexed SI
    artifacts and then the package's conventional supplementary/si folders.
    Known MAIN PDF paths are excluded even when their integrity check failed.
    """
    root = input_root.resolve()
    package = paper_dir.resolve()
    main_paths: set[Path] = set()

    def remember_main_path(value: Path | str | None) -> None:
        if not value:
            return
        try:
            candidate = Path(value).resolve()
            candidate.relative_to(root)
        except (OSError, RuntimeError, TypeError, ValueError):
            return
        main_paths.add(candidate)

    remember_main_path(main_pdf_path)
    remember_main_path(snapshot.resolved_main_pdf)
    for artifact in snapshot.artifacts:
        if artifact.role != "main_pdf":
            continue
        raw_path = Path(artifact.path)
        candidates = (
            (raw_path,) if raw_path.is_absolute()
            else (root / raw_path, package / raw_path)
        )
        for candidate in candidates:
            remember_main_path(candidate)

    def references(value: Any):
        if isinstance(value, (str, Path)):
            yield value
        elif isinstance(value, dict):
            for key in ("path", "pdf_path", "file_path", "relative_path", "source_path"):
                nested = value.get(key)
                if isinstance(nested, (str, Path)):
                    yield nested
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from references(item)

    def accept(value: Any, *, relative_to_package: bool) -> Path | None:
        if not isinstance(value, (str, Path)) or not str(value).strip():
            return None
        raw_path = Path(value).expanduser()
        if raw_path.is_absolute():
            candidates = (raw_path,)
        elif relative_to_package:
            candidates = (package / raw_path, root / raw_path)
        else:
            candidates = (root / raw_path, package / raw_path)
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                resolved.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved.suffix.lower() != ".pdf" or not resolved.is_file():
                continue
            if resolved in main_paths:
                continue
            return resolved
        return None

    explicit_fields = (
        "si_pdf_path",
        "supplementary_pdf_path",
        "supplement_pdf_path",
        "source_pdf_path",
        "source_document_pdf_path",
        "document_pdf_path",
        "pdf_path",
        "pdf_file",
        "source_pdf",
        "supplementary_pdf",
        "pdf",
    )
    for field in explicit_fields:
        for value in references(source_figure.get(field)):
            resolved = accept(value, relative_to_package=True)
            if resolved is not None:
                return resolved

    for artifact in sorted(
        (item for item in snapshot.artifacts if item.role == "si_pdf"),
        key=lambda item: item.path.casefold(),
    ):
        resolved = accept(artifact.path, relative_to_package=False)
        if resolved is not None:
            return resolved

    for relative_directory in (
        "supplementary",
        "si",
        "preprocessed/supplementary",
        "preprocessed/si",
    ):
        try:
            directory = (package / relative_directory).resolve()
            directory.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            continue
        if not directory.is_dir():
            continue
        candidates = sorted(
            (
                item for item in directory.rglob("*")
                if item.is_file() and item.suffix.lower() == ".pdf"
            ),
            key=lambda item: item.as_posix().casefold(),
        )
        for candidate in candidates:
            resolved = accept(candidate, relative_to_package=True)
            if resolved is not None:
                return resolved
    return None


def _safe_local_file(paper_dir: Path, value: str | None) -> Path | None:
    if not value:
        return None
    candidate = (paper_dir / value).resolve()
    try:
        candidate.relative_to(paper_dir.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _normalize_bbox(bbox: Any, width: int, height: int) -> tuple[int, int, int, int] | None:
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        x0, y0, x1, y1 = [float(v) for v in bbox]
    except (TypeError, ValueError, OverflowError):
        return None
    if max(abs(x0), abs(y0), abs(x1), abs(y1)) <= 1.01:
        x0, x1 = x0 * width, x1 * width
        y0, y1 = y0 * height, y1 * height
    coords = (max(0, int(x0)), max(0, int(y0)), min(width, int(x1)), min(height, int(y1)))
    if coords[2] <= coords[0] or coords[3] <= coords[1]:
        return None
    return coords



def _source_image_crop_mapping(
    source_path: Path, bbox: Any, crop_path: Path,
) -> dict | None:
    """Record an image-pixel crop transform without pretending it is a PDF mapping."""
    try:
        from PIL import Image
        with Image.open(source_path) as image:
            coords = _normalize_bbox(bbox, image.width, image.height)
            if not coords:
                return None
            x0, y0, x1, y1 = coords
            return {
                "coordinate_space": "SOURCE_IMAGE_PIXELS",
                "source_image_sha256": sha256_file(source_path),
                "source_image_size": [image.width, image.height],
                "crop_bbox_source_pixels": list(coords),
                "crop_width_pixels": x1 - x0,
                "crop_height_pixels": y1 - y0,
                "crop_image_path": crop_path.name,
                "render_scale": 1.0,
            }
    except (OSError, ImportError):
        return None


def _validated_normalized_bbox(value: Any) -> list[float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        coords = [float(item) for item in value]
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(item) and 0.0 <= item <= 1.0 for item in coords):
        return None
    x0, y0, x1, y1 = coords
    if x1 <= x0 or y1 <= y0:
        return None
    return coords


def _figure_panels(figure: dict) -> list[dict]:
    panels = figure.get("panels")
    if isinstance(panels, list) and panels:
        normalized = []
        for item in panels:
            panel = dict(item) if isinstance(item, dict) else {"label": str(item)}
            has_bbox = bool(panel.get("bbox") or panel.get("bounding_box"))
            panel.setdefault("segmentation_provenance", "UPSTREAM_PANEL_INVENTORY")
            panel.setdefault(
                "segmentation_status",
                "BOUNDARY_SUPPLIED" if has_bbox else "BOUNDARY_UNSPECIFIED",
            )
            normalized.append(panel)
        return normalized

    # A Chem-Literature evidence_index bbox can describe only the caption.
    # Never relabel it as panel geometry when the figure image is a separately
    # extracted media asset. Preserve the raw figure bbox on the Figure record.
    bbox = None if figure.get("image_asset_status") else (
        figure.get("bbox") or figure.get("bounding_box")
    )
    return [{
        "panel_id": "1",
        "label": figure.get("panel_label", "whole-figure"),
        "bbox": bbox,
        "segmentation_provenance": "SINGLE_PANEL_FALLBACK",
        "segmentation_status": "WHOLE_FIGURE_NOT_SEGMENTED",
    }]



def _native_vector_frame_candidates(native_payload: dict) -> list[list[float]]:
    """Extract only simple, closed, axis-aligned native PDF rectangles."""
    candidates = []
    objects = native_payload.get("objects") if isinstance(native_payload, dict) else None
    if not isinstance(objects, list):
        return candidates
    for item in objects:
        if not isinstance(item, dict) or item.get("object_type") != "PATH":
            continue
        if item.get("segments_truncated"):
            continue
        style = item.get("path_style") or {}
        if style.get("stroke_enabled") is not True or style.get("fill_mode") != 0:
            continue
        segments = item.get("segments")
        if not isinstance(segments, list) or not 4 <= len(segments) <= 5:
            continue
        points = []
        closed = False
        valid = True
        for index, segment in enumerate(segments):
            if not isinstance(segment, dict):
                valid = False
                break
            expected = "MOVE_TO" if index == 0 else "LINE_TO"
            if segment.get("type_name") != expected:
                valid = False
                break
            point = segment.get("point_pdf")
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                valid = False
                break
            try:
                coordinates = (float(point[0]), float(point[1]))
            except (TypeError, ValueError, OverflowError):
                valid = False
                break
            if not all(math.isfinite(value) for value in coordinates):
                valid = False
                break
            points.append(coordinates)
            if segment.get("closes_subpath"):
                if index != len(segments) - 1:
                    valid = False
                    break
                closed = True
        if not valid or not closed:
            continue
        if len(points) == 5 and math.dist(points[-1], points[0]) <= 0.05:
            points.pop()
        if len(points) != 4:
            continue
        x_values = sorted({round(point[0], 3) for point in points})
        y_values = sorted({round(point[1], 3) for point in points})
        if len(x_values) != 2 or len(y_values) != 2:
            continue
        min_x, max_x = x_values
        min_y, max_y = y_values
        expected_corners = {
            (min_x, min_y), (min_x, max_y),
            (max_x, min_y), (max_x, max_y),
        }
        if set((round(x, 3), round(y, 3)) for x, y in points) != expected_corners:
            continue
        tolerance = max(0.05, max(max_x - min_x, max_y - min_y) * 1e-5)
        edges = list(zip(points, points[1:] + points[:1]))
        if not all(
            abs(first[0] - second[0]) <= tolerance
            or abs(first[1] - second[1]) <= tolerance
            for first, second in edges
        ):
            continue
        if max_x - min_x < 8.0 or max_y - min_y < 8.0:
            continue
        candidates.append([min_x, min_y, max_x, max_y])
    return candidates


def _native_vector_frame_boxes_for_image(
    native_frame_candidates: list[list[float]],
    source_figure: dict,
    image_path: Path,
) -> list[list[int]]:
    """Map native PDF frame rectangles only when crop coordinates are explicit."""
    metadata = source_figure.get("media_asset_metadata")
    if not isinstance(metadata, dict):
        metadata = source_figure
    coordinate_space = (
        metadata.get("bbox_coordinate_space") or metadata.get("coordinate_space")
    )
    if coordinate_space != "PDF_PAGE_POINTS":
        return []
    try:
        rotation = float(metadata.get("page_rotation_degrees", 0) or 0) % 360.0
    except (TypeError, ValueError, OverflowError):
        return []
    if rotation != 0.0:
        return []
    crop = metadata.get("bbox")
    if not isinstance(crop, (list, tuple)) or len(crop) != 4:
        return []
    try:
        crop_x0, crop_y0, crop_x1, crop_y1 = [float(value) for value in crop]
    except (TypeError, ValueError, OverflowError):
        return []
    crop_width, crop_height = crop_x1 - crop_x0, crop_y1 - crop_y0
    if (
        not all(math.isfinite(value) for value in (crop_x0, crop_y0, crop_x1, crop_y1))
        or crop_width <= 0
        or crop_height <= 0
    ):
        return []
    try:
        from PIL import Image
        with Image.open(image_path) as image:
            image_width, image_height = image.size
    except (ImportError, OSError):
        return []
    if image_width <= 0 or image_height <= 0:
        return []

    mapped = []
    for candidate in native_frame_candidates:
        if not isinstance(candidate, (list, tuple)) or len(candidate) != 4:
            continue
        try:
            x0, y0, x1, y1 = [float(value) for value in candidate]
        except (TypeError, ValueError, OverflowError):
            continue
        if not all(math.isfinite(value) for value in (x0, y0, x1, y1)):
            continue
        if x1 <= x0 or y1 <= y0:
            continue
        overlap_width = max(0.0, min(x1, crop_x1) - max(x0, crop_x0))
        overlap_height = max(0.0, min(y1, crop_y1) - max(y0, crop_y0))
        if overlap_width * overlap_height < (x1 - x0) * (y1 - y0) * 0.95:
            continue
        pixel_box = [
            int(round((max(x0, crop_x0) - crop_x0) / crop_width * image_width)),
            int(round((crop_y1 - min(y1, crop_y1)) / crop_height * image_height)),
            int(round((min(x1, crop_x1) - crop_x0) / crop_width * image_width)),
            int(round((crop_y1 - max(y0, crop_y0)) / crop_height * image_height)),
        ]
        px0, py0, px1, py1 = pixel_box
        box_width, box_height = px1 - px0, py1 - py0
        if box_width <= 0 or box_height <= 0:
            continue
        width_fraction = box_width / float(image_width)
        height_fraction = box_height / float(image_height)
        area_fraction = width_fraction * height_fraction
        aspect_ratio = width_fraction / max(height_fraction, 1e-9)
        if (
            width_fraction < 0.18
            or height_fraction < 0.15
            or area_fraction < 0.045
            or area_fraction >= 0.92
            or not 0.35 <= aspect_ratio <= 5.0
        ):
            continue
        mapped.append(pixel_box)
    unique_boxes = sorted({tuple(box) for box in mapped})
    return [list(box) for box in unique_boxes]


def _load_overrides(paper_dir: Path, output_root: Path, paper_id: str) -> dict:
    # The upstream-side override is read-only. A separate downstream override takes precedence.
    candidates = [
        paper_dir / "digitization_overrides.json",
        output_root / "overrides" / paper_id / "digitization_overrides.json",
    ]
    merged = {}
    for path in candidates:
        if path.is_file():
            data = _json_file(path)
            if isinstance(data, dict):
                merged = {**merged, **data}
    return merged


def _series_overrides(overrides: dict, figure_id: str, panel_id: str) -> list[dict]:
    figures = overrides.get("figures", {})
    figure = figures.get(figure_id, {}) if isinstance(figures, dict) else {}
    panels = figure.get("panels", {}) if isinstance(figure, dict) else {}
    panel = panels.get(panel_id, {}) if isinstance(panels, dict) else {}
    series = panel.get("series", []) if isinstance(panel, dict) else []
    return series if isinstance(series, list) else []


def _cached_result(paper_root: Path, snapshot: PaperSnapshot, locked: bool = False,
                   expected_stage_fingerprint: str | None = None) -> dict | None:
    digitization_path = paper_root / "digitization.json"
    manifest_path = paper_root / "paper_manifest.json"
    figures_path = paper_root / "figure_inventory.json"
    panels_path = paper_root / "panel_layout.json"
    if not all(p.is_file() for p in (digitization_path, manifest_path, figures_path, panels_path)):
        return None
    digitization = _json_file(digitization_path)
    bundle_path = paper_root / "paper_bundle.json"
    if not bundle_path.is_file():
        return None
    bundle = _json_file(bundle_path)
    if (bundle.get("input_fingerprint") != digitization.get("input_fingerprint")
            or bundle.get("stage_fingerprint") != digitization.get("stage_fingerprint")):
        return None
    for relative, expected_hash in bundle.get("content_hashes", {}).items():
        artifact = (paper_root / relative).resolve()
        try:
            artifact.relative_to(paper_root.resolve())
        except ValueError:
            return None
        if not artifact.is_file() or sha256_file(artifact) != expected_hash:
            return None
    if not locked:
        if digitization.get("input_fingerprint") != snapshot.input_fingerprint:
            return None
        if expected_stage_fingerprint and digitization.get("stage_fingerprint") != expected_stage_fingerprint:
            return None
    figures = _json_file(figures_path).get("figures", [])
    panels = _json_file(panels_path).get("panels", [])
    series = []
    accepted_fields = {
        "series_id", "paper_id", "figure_id", "panel_id", "technique", "domain", "label",
        "x_label", "y_label", "x_unit", "y_unit", "measurement_id", "y_axis_side", "extraction_method",
        "extraction_status", "qc_status", "review_state", "subject_links", "conditions",
        "evidence", "metadata",
    }
    for item in digitization.get("series", []):
        payload = {key: value for key, value in item.items() if key in accepted_fields}
        payload.setdefault("points", [])
        series.append(payload)
    status = "BLOCKED_REVIEW_LOCKED" if locked else digitization.get("status", "COMPLETED")
    job_state = JobState.BLOCKED.value if locked else (
        JobState.NEEDS_REVIEW.value if status in {"NEEDS_REVIEW", "COMPLETED_WITH_REVIEW"} else JobState.COMPLETED.value
    )
    return {
        "cached": True, "snapshot": snapshot.to_dict(), "figures": figures, "panels": panels,
        "series": series, "status": status, "job_state": job_state,
        "reason": "REVIEWED_RESULT_PROTECTED" if locked else "UNCHANGED_INPUT_AND_ALGORITHM",
    }


def _check_memory_budget(soft_limit_mb: int, hard_limit_mb: int) -> dict[str, Any]:
    """Observe RSS, collect best-effort at the soft threshold, and enforce the hard stop."""
    try:
        import psutil
    except ImportError:
        return {"status": "PSUTIL_UNAVAILABLE", "rss_bytes": None, "soft_limit_exceeded": False}
    process = psutil.Process()
    rss_before = process.memory_info().rss
    soft_limit_triggered = bool(
        soft_limit_mb > 0 and rss_before > soft_limit_mb * 1024 * 1024
    )
    collected = 0
    if soft_limit_triggered:
        import gc
        collected = gc.collect()
    rss_after = process.memory_info().rss
    if hard_limit_mb > 0 and rss_after > hard_limit_mb * 1024 * 1024:
        raise MemoryError(
            f"Worker RSS {rss_after // (1024 * 1024)} MiB exceeds hard limit {hard_limit_mb} MiB"
        )
    return {
        "status": "SOFT_LIMIT_TRIGGERED" if soft_limit_triggered else "WITHIN_SOFT_LIMIT",
        "rss_before_gc_bytes": rss_before,
        "rss_bytes": rss_after,
        "soft_limit_triggered": soft_limit_triggered,
        "soft_limit_exceeded_after_gc": bool(
            soft_limit_mb > 0 and rss_after > soft_limit_mb * 1024 * 1024
        ),
        "soft_limit_exceeded": soft_limit_triggered,
        "soft_limit_mb": soft_limit_mb,
        "hard_limit_mb": hard_limit_mb,
        "gc_collected": collected,
    }


def _bounded_render_scale(
    render_scale: float, page_width: float, page_height: float,
    max_render_pixels: int, max_render_long_edge: int,
) -> float:
    if render_scale <= 0 or page_width <= 0 or page_height <= 0:
        raise ValueError("Render scale and page dimensions must be positive")
    if max_render_pixels <= 0 or max_render_long_edge <= 0:
        raise ValueError("Render pixel and long-edge limits must be positive")
    return min(
        render_scale,
        (max_render_pixels / max(1.0, page_width * page_height)) ** 0.5,
        max_render_long_edge / max(1.0, page_width, page_height),
    )


def _render_pdf_page_bbox_to_png(
    pdf_path: str | Path,
    page_number: Any,
    bbox: Any,
    output_path: str | Path,
    *,
    dpi: int = 200,
    max_render_pixels: int = 10_240_000,
    max_render_long_edge: int = 3200,
) -> Path | None:
    """Render one PDF page region to an isolated PNG; fail closed on any error."""
    try:
        source_pdf = Path(pdf_path).resolve()
        if not source_pdf.is_file():
            return None
        page_number_int = int(page_number)
        if page_number_int < 1:
            return None
        dpi_value = float(dpi)
        if not math.isfinite(dpi_value) or dpi_value <= 0:
            return None

        backend = PdfiumBackend()
        with backend.open(source_pdf) as doc:
            if page_number_int > len(doc):
                return None
            with doc.page(page_number_int) as pdf_page:
                page_width, page_height = pdf_page.size
                safe_scale = _bounded_render_scale(
                    dpi_value / 72.0,
                    page_width,
                    page_height,
                    int(max_render_pixels),
                    int(max_render_long_edge),
                )
                safe_scale = min(8.0, max(0.25, safe_scale))
                rendered = pdf_page.render(scale=safe_scale)
                try:
                    if bbox is None:
                        coords = (0, 0, rendered.width, rendered.height)
                    else:
                        values = [float(value) for value in bbox]
                        if (
                            len(values) != 4
                            or not all(math.isfinite(value) for value in values)
                        ):
                            return None
                        if max(abs(value) for value in values) <= 1.01:
                            coords = _normalize_bbox(
                                values, rendered.width, rendered.height,
                            )
                        else:
                            coords = _normalize_bbox(
                                [value * safe_scale for value in values],
                                rendered.width,
                                rendered.height,
                            )
                    if not coords:
                        return None

                    crop = rendered.crop(coords)
                    try:
                        destination = Path(output_path).resolve()
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        crop.save(destination, format="PNG")
                    finally:
                        crop.close()
                finally:
                    rendered.close()
        return destination if destination.is_file() else None
    except Exception:
        return None


def _detect_offset_stacked_spectra(
    series_records: list[Any], plot_box_pixels: tuple[int, int, int, int] | None,
) -> dict[str, Any]:
    """Conservatively detect vertically separated, X-overlapping relative spectra."""
    if not plot_box_pixels or len(series_records) < 2:
        return {"detected": False, "reason": "INSUFFICIENT_SERIES_OR_PLOT_GEOMETRY"}
    plot_height = max(1.0, float(plot_box_pixels[3] - plot_box_pixels[1]))
    traces = []
    for record in series_records:
        points = getattr(record, "points", [])
        xs = [
            float(point.pixel_x) for point in points
            if getattr(point, "pixel_x", None) is not None
        ]
        ys = [
            float(point.pixel_y) for point in points
            if getattr(point, "pixel_y", None) is not None
        ]
        if len(xs) < 3 or len(ys) < 3:
            return {"detected": False, "reason": "INSUFFICIENT_PIXEL_TRACE_POINTS"}
        traces.append({
            "series_id": getattr(record, "series_id", None),
            "x_min": min(xs), "x_max": max(xs),
            "y_min": min(ys), "y_max": max(ys),
            "y_median": sorted(ys)[len(ys) // 2],
        })
    traces.sort(key=lambda item: item["y_median"])
    minimum_gap = max(3.0, plot_height * 0.04)
    pair_checks = []
    for upper, lower in zip(traces, traces[1:]):
        if upper["y_max"] < lower["y_min"]:
            gap = lower["y_min"] - upper["y_max"]
        elif lower["y_max"] < upper["y_min"]:
            gap = upper["y_min"] - lower["y_max"]
        else:
            gap = 0.0
        overlap = max(0.0, min(upper["x_max"], lower["x_max"]) - max(
            upper["x_min"], lower["x_min"]
        ))
        smaller_width = max(1.0, min(
            upper["x_max"] - upper["x_min"], lower["x_max"] - lower["x_min"]
        ))
        overlap_ratio = overlap / smaller_width
        pair_checks.append({
            "series_ids": [upper["series_id"], lower["series_id"]],
            "vertical_gap_pixels": gap,
            "x_overlap_ratio": overlap_ratio,
            "passes": gap >= minimum_gap and overlap_ratio >= 0.80,
        })
    detected = bool(pair_checks) and all(item["passes"] for item in pair_checks)
    return {
        "detected": detected,
        "reason": "DISJOINT_VERTICAL_BANDS_WITH_SHARED_X_DOMAIN"
        if detected else "STACKING_NOT_PROVEN",
        "method": "relative_spectrum_disjoint_pixel_bands_v1",
        "minimum_vertical_gap_pixels": minimum_gap,
        "minimum_x_overlap_ratio": 0.80,
        "traces": traces,
        "pair_checks": pair_checks,
    }


def _plot_box_pixels(image_path: Path | None, plot_box: Any) -> tuple[int, int, int, int] | None:
    if image_path is None or not plot_box or len(plot_box) != 4:
        return None
    try:
        from PIL import Image
        with Image.open(image_path) as image:
            width, height = image.size
        return _normalize_bbox(plot_box, width, height)
    except (ImportError, OSError, TypeError, ValueError):
        return None


def _plot_box_to_pdf(
    plot_box_pixels: tuple[int, int, int, int] | None,
    crop_mapping: dict | None,
) -> tuple[float, float, float, float] | None:
    if not plot_box_pixels or not crop_mapping:
        return None
    if crop_mapping.get("coordinate_space", "PDF_PAGE_POINTS") != "PDF_PAGE_POINTS":
        return None
    if crop_mapping.get("page_rotation_degrees", 0) != 0:
        return None
    if not all(key in crop_mapping for key in ("crop_left_pdf", "crop_top_pdf", "render_scale")):
        return None
    scale = float(crop_mapping.get("render_scale", 0))
    if scale <= 0:
        return None
    left = float(crop_mapping["crop_left_pdf"])
    top = float(crop_mapping["crop_top_pdf"])
    x0, y0, x1, y1 = plot_box_pixels
    return (
        left + x0 / scale,
        top - y1 / scale,
        left + x1 / scale,
        top - y0 / scale,
    )




def _standardization_request_from_definition(definition: dict) -> dict | None:
    """Validate explicit per-axis target units without guessing any unit."""
    if "standardization" not in definition:
        return None
    supplied = definition.get("standardization")
    if not isinstance(supplied, dict):
        return {
            "status": "INVALID_CONFIGURATION",
            "configuration_errors": ["standardization must be an object"],
            "provided": supplied,
        }
    allowed = {"x_target_unit", "y_target_unit"}
    errors = [f"unsupported key: {key}" for key in sorted(set(supplied) - allowed)]
    targets: dict[str, str | None] = {"x_target_unit": None, "y_target_unit": None}
    for key in allowed:
        if key not in supplied:
            continue
        value = supplied[key]
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 64:
            errors.append(f"{key} must be a non-empty unit string of at most 64 characters")
        else:
            targets[key] = value.strip()
    if errors:
        return {"status": "INVALID_CONFIGURATION", "configuration_errors": errors, "provided": supplied}
    if not any(targets.values()):
        return {"status": "NOT_REQUESTED", **targets}
    return {"status": "REQUESTED", **targets}


def _attach_standardization_request(record: SeriesRecord, definition: dict) -> None:
    request = _standardization_request_from_definition(definition)
    if request is None:
        return
    if not isinstance(record.metadata, dict):
        record.metadata = {}
    record.metadata["standardization"] = request



def _expand_plot_box_from_ocr_x_ticks(
    ocr_rows: list[dict] | None,
    plot_box: tuple[int, int, int, int] | None,
    image_path: Path,
) -> tuple[tuple[int, int, int, int] | None, dict]:
    """Expand a partial plot frame only when OCR supplies a monotonic X-tick row."""
    if not plot_box or not isinstance(ocr_rows, list) or len(ocr_rows) < 4:
        return plot_box, {"status": "NOT_APPLIED", "reason": "INSUFFICIENT_OCR_OR_PLOT_GEOMETRY"}
    try:
        x0, y0, x1, y1 = [int(round(float(value))) for value in plot_box]
        from PIL import Image
        with Image.open(image_path) as source:
            image_width, image_height = source.size
    except (ImportError, OSError, TypeError, ValueError, OverflowError):
        return plot_box, {"status": "NOT_APPLIED", "reason": "IMAGE_OR_PLOT_GEOMETRY_UNAVAILABLE"}
    if x1 <= x0 or y1 <= y0 or image_width <= 0 or image_height <= 0:
        return plot_box, {"status": "NOT_APPLIED", "reason": "INVALID_PLOT_GEOMETRY"}

    vertical_margin = max(20.0, (y1 - y0) * 0.22)
    numeric_pattern = re.compile(
        r"^[+\-−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+\-]?\d+)?$"
    )
    candidates = []
    for row in ocr_rows:
        if not isinstance(row, dict):
            continue
        try:
            confidence = float(row.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            continue
        text = str(row.get("text", "")).strip().replace("−", "-").replace("–", "-")
        compact = text.replace(" ", "").replace(",", "")
        if confidence < 0.90 or not numeric_pattern.fullmatch(compact):
            continue
        try:
            value = float(compact)
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(value):
            continue
        polygon = row.get("polygon")
        if not isinstance(polygon, (list, tuple)) or len(polygon) < 4:
            continue
        try:
            points = [
                (float(point[0]), float(point[1]))
                for point in polygon
                if isinstance(point, (list, tuple)) and len(point) >= 2
            ]
        except (TypeError, ValueError, OverflowError, IndexError):
            continue
        if len(points) < 4 or not all(
            math.isfinite(coordinate)
            for point in points for coordinate in point
        ):
            continue
        center_x = sum(point[0] for point in points) / len(points)
        center_y = sum(point[1] for point in points) / len(points)
        if not (y1 < center_y <= y1 + vertical_margin):
            continue
        if not (0 <= center_x < image_width):
            continue
        candidates.append({
            "text": text,
            "value": value,
            "center_x": center_x,
            "center_y": center_y,
            "confidence": confidence,
        })

    # Group labels by their common OCR baseline. A single monotonic row with at
    # least four distinct ticks is stronger evidence than arbitrary nearby text.
    candidates.sort(key=lambda item: (item["center_y"], item["center_x"]))
    clusters = []
    for item in candidates:
        cluster = next(
            (
                value for value in clusters
                if abs(
                    item["center_y"]
                    - sum(row["center_y"] for row in value) / len(value)
                ) <= max(9.0, (y1 - y0) * 0.035)
            ),
            None,
        )
        if cluster is None:
            clusters.append([item])
        else:
            cluster.append(item)

    qualifying = []
    for cluster in clusters:
        by_x = {}
        for item in cluster:
            key = round(item["center_x"], 1)
            existing = by_x.get(key)
            if existing is None or item["confidence"] > existing["confidence"]:
                by_x[key] = item
        ordered = sorted(by_x.values(), key=lambda item: item["center_x"])
        if len(ordered) < 4:
            continue
        values = [item["value"] for item in ordered]
        differences = [right - left for left, right in zip(values, values[1:])]
        nonzero = [value for value in differences if abs(value) > 1e-9]
        if not nonzero:
            continue
        direction = 1 if nonzero[0] > 0 else -1
        if not all(direction * value > 0 for value in differences):
            continue
        pixels = [item["center_x"] for item in ordered]
        spacings = [right - left for left, right in zip(pixels, pixels[1:])]
        positive_spacings = [value for value in spacings if value > 1.0]
        if not positive_spacings:
            continue
        spacing = sorted(positive_spacings)[len(positive_spacings) // 2]
        tick_span = pixels[-1] - pixels[0]
        overlap = max(0.0, min(x1, pixels[-1]) - max(x0, pixels[0]))
        if (
            tick_span < (x1 - x0) * 1.25
            or overlap < (x1 - x0) * 0.30
        ):
            continue
        candidate_x0 = max(0, int(round(pixels[0] - spacing * 0.25)))
        candidate_x1 = min(
            image_width, int(round(pixels[-1] + spacing * 0.25))
        )
        if candidate_x1 <= candidate_x0:
            continue
        qualifying.append({
            "rows": ordered,
            "spacing": spacing,
            "bbox": [candidate_x0, y0, candidate_x1, y1],
        })

    if not qualifying:
        return (
            (x0, y0, x1, y1),
            {"status": "NOT_APPLIED", "reason": "NO_MONOTONIC_OCR_X_TICK_ROW"},
        )
    selected = max(
        qualifying,
        key=lambda item: (
            len(item["rows"]),
            item["rows"][-1]["center_x"] - item["rows"][0]["center_x"],
        ),
    )
    expanded = selected["bbox"]
    if expanded[2] - expanded[0] <= (x1 - x0) * 1.25:
        return (
            (x0, y0, x1, y1),
            {"status": "NOT_APPLIED", "reason": "OCR_TICK_ROW_DOES_NOT_EXTEND_PLOT_BOX"},
        )
    return (
        tuple(expanded),
        {
            "status": "APPLIED",
            "source": "MONOTONIC_OCR_X_TICK_ROW",
            "original_plot_box_pixels": [x0, y0, x1, y1],
            "expanded_plot_box_pixels": expanded,
            "tick_labels": [
                {"text": item["text"], "value": item["value"], "pixel_x": item["center_x"]}
                for item in selected["rows"]
            ],
            "tick_count": len(selected["rows"]),
        },
    )


_V5_MULTITRACK_METHOD = "V5_GLOBAL_MULTITRACK_RASTER"
_NON_MONOTONIC_TRACE_FAMILIES = {
    "CV", "EIS", "NON_MONOTONIC", "NON_MONOTONIC_CURVE",
}


def _profile_allows_continuous_trace(task_profile: dict | None) -> bool:
    """V5 multi-track fallback is opt-in through an explicit Task Profile."""
    if not isinstance(task_profile, dict):
        return False
    morphology = task_profile.get("chart_morphology")
    if not isinstance(morphology, dict):
        return False
    return bool(morphology.get("continuous_line") or morphology.get("marker_line"))


def _expected_range_pair(value: Any) -> tuple[float, float] | None:
    """Validate a profile-provided numeric interval without domain assumptions."""
    if isinstance(value, dict):
        value = (value.get("min"), value.get("max"))
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        lower, upper = float(value[0]), float(value[1])
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(lower) or not math.isfinite(upper) or upper <= lower:
        return None
    return lower, upper


def _task_profile_expected_axis_ranges(
    task_profile: dict | None,
) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    target_selection = (
        task_profile.get("target_selection")
        if isinstance(task_profile, dict) else None
    )
    if not isinstance(target_selection, dict):
        return None, None
    return (
        _expected_range_pair(target_selection.get("expected_x_range")),
        _expected_range_pair(target_selection.get("expected_y_range")),
    )


def _equivalent_dual_y_axis_side(
    y_axis_calibrations: dict[str, AxisCalibration],
    plot_box_pixels: tuple[float, float, float, float] | list[float] | None,
    axis_label_evidence: dict | None = None,
) -> str | None:
    """Collapse only mirrored scales with matching units/titles and 2.5% endpoint agreement."""
    left, right = y_axis_calibrations.get("LEFT"), y_axis_calibrations.get("RIGHT")
    if left is None or right is None or left.status != "CALIBRATED_NUMERIC" or right.status != "CALIBRATED_NUMERIC":
        return None
    def norm(value):
        return " ".join(str(value or "").casefold().split())
    if norm(left.unit) and norm(right.unit) and norm(left.unit) != norm(right.unit):
        return None
    labels = axis_label_evidence if isinstance(axis_label_evidence, dict) else {}
    if norm(labels.get("y_left_label")) and norm(labels.get("y_right_label")) and norm(labels.get("y_left_label")) != norm(labels.get("y_right_label")):
        return None
    try:
        slopes = (float(left.slope), float(right.slope))
        intercepts = (float(left.intercept), float(right.intercept))
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(value) for value in (*slopes, *intercepts)) or slopes[0] == 0 or slopes[1] == 0 or (slopes[0] > 0) != (slopes[1] > 0):
        return None
    endpoints = None
    if isinstance(plot_box_pixels, (list, tuple)) and len(plot_box_pixels) == 4:
        try:
            y0, y1 = float(plot_box_pixels[1]), float(plot_box_pixels[3])
            if math.isfinite(y0) and math.isfinite(y1) and y1 > y0:
                endpoints = (y0, y1)
        except (TypeError, ValueError, OverflowError):
            pass
    if endpoints is None:
        def anchor_pixels(calibration):
            result = []
            for anchor in calibration.anchors:
                raw = getattr(anchor, "pixel", None)
                if raw is None and isinstance(anchor, dict):
                    raw = anchor.get("pixel")
                try:
                    number = float(raw)
                except (TypeError, ValueError, OverflowError):
                    continue
                if math.isfinite(number):
                    result.append(number)
            return result
        lp, rp = anchor_pixels(left), anchor_pixels(right)
        if not lp or not rp:
            return None
        low, high = max(min(lp), min(rp)), min(max(lp), max(rp))
        if high <= low:
            return None
        endpoints = (low, high)
    lv = tuple(map_pixel(left, pixel) for pixel in endpoints)
    rv = tuple(map_pixel(right, pixel) for pixel in endpoints)
    span = min(abs(lv[1]-lv[0]), abs(rv[1]-rv[0]))
    if not math.isfinite(span) or span <= 0 or any(abs(x-y) > 0.025*span for x,y in zip(lv,rv)):
        return None
    return "LEFT"



def _valid_calibration_dict(value: Any) -> dict | None:
    if not isinstance(value, dict) or value.get("status") != "CALIBRATED_NUMERIC":
        return None
    for key in ("slope", "intercept"):
        if (
            not isinstance(value.get(key), (int, float))
            or isinstance(value.get(key), bool)
        ):
            return None
    return value


def _panel_axis_calibration(
    records: list[SeriesRecord], axis: str,
) -> tuple[dict | None, str | None, list[str]]:
    """Return a panel calibration only when every record agrees on one mapping."""
    candidates: dict[str, dict] = {}
    candidate_sides: dict[str, set[str]] = {}
    available_sides: list[str] = []
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        values: list[tuple[dict, str | None]] = []
        calibration = _valid_calibration_dict(metadata.get(f"{axis}_calibration"))
        if calibration is not None:
            values.append((calibration, record.y_axis_side if axis == "y" else None))
        if axis == "y":
            side_calibrations = metadata.get("y_axis_calibrations")
            if isinstance(side_calibrations, dict):
                for side, side_value in side_calibrations.items():
                    side_name = str(side).upper()
                    if side_name not in available_sides:
                        available_sides.append(side_name)
                    side_calibration = _valid_calibration_dict(side_value)
                    if side_calibration is not None:
                        values.append((side_calibration, side_name))
        for calibration, side in values:
            key = json.dumps(calibration, sort_keys=True, ensure_ascii=False)
            candidates.setdefault(key, calibration)
            if side:
                candidate_sides.setdefault(key, set()).add(str(side).upper())
    if len(candidates) != 1:
        return None, None, sorted(available_sides)
    key, calibration = next(iter(candidates.items()))
    selected_side = None
    if axis == "y":
        known_sides = {
            side for side in candidate_sides.get(key, set()) if side in {"LEFT", "RIGHT"}
        }
        if len(known_sides) == 1:
            selected_side = next(iter(known_sides))
    return calibration, selected_side, sorted(available_sides)


def _map_calibrated_pixel(calibration: dict | None, pixel: int) -> float | None:
    if calibration is None:
        return None
    return (
        float(calibration["slope"]) * float(pixel)
        + float(calibration["intercept"])
    )


def _legend_entries_with_swatch_color(
    image_path: Path, legend_exclusion: dict,
) -> list[dict]:
    """Pair accepted in-plot legend text with the colour of its adjacent swatch."""
    candidates = (
        legend_exclusion.get("candidates")
        if isinstance(legend_exclusion, dict) else None
    )
    accepted = [
        item for item in (candidates or [])
        if isinstance(item, dict) and item.get("accepted")
        and isinstance(item.get("text"), str) and item["text"].strip()
    ]
    if not accepted:
        return []
    try:
        import numpy as np
        from PIL import Image

        with Image.open(image_path) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except (ImportError, OSError, ValueError):
        return [
            {"text": item["text"], "box": item.get("box"), "color_rgb": None}
            for item in accepted
        ]
    entries = []
    for item in accepted:
        swatch = item.get("swatch") if isinstance(item.get("swatch"), dict) else {}
        box = swatch.get("box")
        color_rgb = None
        if isinstance(box, (list, tuple)) and len(box) == 4:
            try:
                bx0, by0, bx1, by1 = (int(round(float(value))) for value in box)
            except (TypeError, ValueError, OverflowError):
                bx0 = by0 = bx1 = by1 = 0
            bx0, by0 = max(0, bx0), max(0, by0)
            bx1, by1 = min(rgb.shape[1], bx1), min(rgb.shape[0], by1)
            if bx1 > bx0 and by1 > by0:
                region = rgb[by0:by1, bx0:bx1].reshape(-1, 3).astype(np.float32)
                distance = np.sqrt(((region - 255.0) ** 2).mean(axis=1))
                ink = region[distance >= 18.0]
                if len(ink):
                    chroma = ink.max(axis=1) - ink.min(axis=1)
                    chromatic = ink[chroma >= 24.0]
                    selected_ink = (
                        chromatic
                        if len(chromatic) >= max(3, int(len(ink) * 0.15))
                        else ink
                    )
                    color_rgb = [
                        int(round(value))
                        for value in np.median(selected_ink, axis=0)
                    ]
        entries.append({
            "text": item["text"], "box": item.get("box"),
            "color_rgb": color_rgb,
        })
    return entries


def _match_legend_entry(
    track: dict, entries: list[dict], *, allow_single_fallback: bool = True,
) -> dict | None:
    """Match a track to legend text by swatch colour, never by guessing a name."""
    if not entries:
        return None
    track_rgb = track.get("median_source_rgb")
    if isinstance(track_rgb, (list, tuple)) and len(track_rgb) == 3:
        scored = []
        for index, entry in enumerate(entries):
            entry_rgb = entry.get("color_rgb")
            if not isinstance(entry_rgb, (list, tuple)) or len(entry_rgb) != 3:
                continue
            distance = math.sqrt(sum(
                (float(track_rgb[channel]) - float(entry_rgb[channel])) ** 2
                for channel in range(3)
            ))
            scored.append((distance, index))
        if scored:
            distance, index = min(scored)
            if distance <= 96.0:
                return entries[index]
    if len(entries) == 1 and allow_single_fallback:
        return entries[0]
    return None


def _assign_legend_entries_to_tracks(
    tracks: list[dict],
    entries: list[dict],
    max_color_distance: float = 96.0,
    used_labels: set[str] | None = None,
) -> dict[str, dict]:
    """Assign legend entries to tracks with strict one-to-one colour matching."""
    if not tracks or not entries:
        return {}

    used_label_keys = {
        " ".join(str(label).casefold().split())
        for label in (used_labels or set())
        if str(label).strip()
    }

    def track_key(track: dict, index: int) -> str:
        return str(track.get("track_id") or f"TR{index + 1:02d}")

    def color_match(track: dict, entry: dict) -> tuple[float, float] | None:
        track_rgb = track.get("median_source_rgb")
        entry_rgb = entry.get("color_rgb")
        if not (
            isinstance(track_rgb, (list, tuple)) and len(track_rgb) == 3
            and isinstance(entry_rgb, (list, tuple)) and len(entry_rgb) == 3
        ):
            return None
        try:
            track_values = tuple(float(track_rgb[channel]) for channel in range(3))
            entry_values = tuple(float(entry_rgb[channel]) for channel in range(3))
            if not all(math.isfinite(value) for value in (*track_values, *entry_values)):
                return None
            track_chroma = max(track_values) - min(track_values)
            entry_chroma = max(entry_values) - min(entry_values)
            if track_chroma < 24.0 or entry_chroma < 24.0:
                if track_chroma >= 24.0 or entry_chroma >= 24.0:
                    return None
                track_lightness = sum(track_values) / 3.0
                entry_lightness = sum(entry_values) / 3.0
                if abs(track_lightness - entry_lightness) > min(float(max_color_distance), 48.0):
                    return None
                pair_limit = float(max_color_distance)
            else:
                track_hue = colorsys.rgb_to_hsv(
                    *(value / 255.0 for value in track_values)
                )[0]
                entry_hue = colorsys.rgb_to_hsv(
                    *(value / 255.0 for value in entry_values)
                )[0]
                hue_delta = abs(track_hue - entry_hue) * 360.0
                hue_delta = min(hue_delta, 360.0 - hue_delta)
                pair_limit = 130.0 if hue_delta <= 22.0 else float(max_color_distance)
            distance = math.sqrt(sum(
                (track_values[channel] - entry_values[channel]) ** 2
                for channel in range(3)
            ))
            return distance, pair_limit
        except (TypeError, ValueError, OverflowError):
            return None

    if len(tracks) == 1 and len(entries) == 1:
        entry_label = " ".join(
            str(entries[0].get("text") or "").casefold().split()
        )
        match = color_match(tracks[0], entries[0])
        if (
            match is not None
            and match[0] <= match[1]
            and entry_label
            and entry_label not in used_label_keys
        ):
            return {track_key(tracks[0], 0): entries[0]}
        return {}

    candidates = []
    for track_index, track in enumerate(tracks):
        for entry_index, entry in enumerate(entries):
            match = color_match(track, entry)
            if match is not None and match[0] <= match[1]:
                candidates.append((match[0], track_index, entry_index))

    assigned: dict[str, dict] = {}
    used_tracks = set()
    used_entries = set()
    for _, track_index, entry_index in sorted(candidates):
        if track_index in used_tracks or entry_index in used_entries:
            continue
        label_key = " ".join(
            str(entries[entry_index].get("text") or "").casefold().split()
        )
        if not label_key or label_key in used_label_keys:
            continue
        assigned[track_key(tracks[track_index], track_index)] = entries[entry_index]
        used_tracks.add(track_index)
        used_entries.add(entry_index)
        used_label_keys.add(label_key)
    return assigned


def _swatch_artifact_filter_records(
    records: list[SeriesRecord],
    plot_box_pixels: tuple[int, int, int, int] | None,
    legend_exclusion: dict,
    ocr_evidence: list[dict] | None,
) -> list[dict[str, Any]]:
    """Remove short near-horizontal traces geometrically attached to legend rows."""
    if not isinstance(plot_box_pixels, (list, tuple)) or len(plot_box_pixels) != 4:
        return []
    x0, y0, x1, y1 = [float(value) for value in plot_box_pixels]
    plot_width = x1 - x0
    if plot_width <= 0 or y1 <= y0 or len(records) < 2:
        return []

    raw_text_rows: list[dict[str, Any]] = []
    supplied_rows = (
        legend_exclusion.get("ocr_text_rows")
        if isinstance(legend_exclusion, dict) else None
    )
    for row in supplied_rows if isinstance(supplied_rows, list) else []:
        if not isinstance(row, dict):
            continue
        box = row.get("box")
        try:
            values = [float(value) for value in box]
        except (TypeError, ValueError, OverflowError):
            continue
        if len(values) == 4 and values[2] > values[0] and values[3] > values[1]:
            raw_text_rows.append({"text": str(row.get("text") or ""), "box": values})

    for row in ocr_evidence if isinstance(ocr_evidence, list) else []:
        if not isinstance(row, dict):
            continue
        polygon = row.get("polygon")
        try:
            points = [(float(point[0]), float(point[1])) for point in polygon]
        except (TypeError, ValueError, IndexError, OverflowError):
            continue
        if len(points) < 3:
            continue
        box = [
            min(point[0] for point in points), min(point[1] for point in points),
            max(point[0] for point in points), max(point[1] for point in points),
        ]
        if box[2] > box[0] and box[3] > box[1]:
            raw_text_rows.append({
                "text": str(row.get("text") or row.get("txt") or row.get("label") or ""),
                "box": box,
            })

    # OCR can expose tall vertical axis titles as enormous boxes. They must not
    # authorize swatch removal merely because their centre happens to align
    # with a short curve fragment. Restrict row evidence to plausible-height,
    # eligible legend identities; numeric ticks, statistical annotations and
    # generic axis titles are not legend rows.
    maximum_legend_text_height = max(14.0, (y1 - y0) * 0.15)
    duration_labels_by_unit: dict[str, set[str]] = {}
    for row in raw_text_rows:
        duration_unit = _panel_legend_duration_unit(row["text"])
        if duration_unit is not None:
            duration_labels_by_unit.setdefault(duration_unit, set()).add(
                " ".join(str(row["text"]).casefold().split())
            )
    profile_exclude_patterns = (
        legend_exclusion.get("profile_exclude_patterns")
        if isinstance(legend_exclusion, dict) else None
    )
    text_rows: list[dict[str, Any]] = []
    for row in raw_text_rows:
        text = " ".join(str(row["text"] or "").split()).strip()
        box = row["box"]
        text_height = box[3] - box[1]
        if text_height < 3.0 or text_height > maximum_legend_text_height:
            continue
        duration_unit = _panel_legend_duration_unit(text)
        allow_duration = bool(
            duration_unit is not None
            and len(duration_labels_by_unit.get(duration_unit, set())) >= 2
        )
        if not _is_eligible_panel_legend_text(
            text, profile_exclude_patterns, allow_duration=allow_duration,
        ):
            continue
        text_rows.append({"text": text, "box": box})

    def pixel_bounds(record: SeriesRecord) -> tuple[float, float, float, float] | None:
        pixels = []
        for point in getattr(record, "points", None) or []:
            try:
                px = float(point.pixel_x)
                py = float(point.pixel_y)
            except (AttributeError, TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(px) and math.isfinite(py):
                pixels.append((px, py))
        if len(pixels) < 2:
            return None
        return (
            min(point[0] for point in pixels),
            min(point[1] for point in pixels),
            max(point[0] for point in pixels),
            max(point[1] for point in pixels),
        )

    bounds_by_index = {
        index: pixel_bounds(record) for index, record in enumerate(records)
    }
    long_spans = [
        bounds[2] - bounds[0]
        for bounds in bounds_by_index.values()
        if bounds is not None and bounds[2] - bounds[0] >= plot_width * 0.35
    ]
    if not long_spans or not text_rows:
        return []

    removed: list[dict[str, Any]] = []
    remove_indices: set[int] = set()
    for index, bounds in bounds_by_index.items():
        if bounds is None:
            continue
        left, top, right, bottom = bounds
        span = right - left
        vertical_span = bottom - top
        if span <= 0 or span >= plot_width * 0.18:
            continue
        # Allow small raster/antialiasing spill beyond the detected plot edge.
        if not (
            x0 - 4.0 <= left and right <= x1 + 4.0
            and y0 - 4.0 <= top and bottom <= y1 + 4.0
        ):
            continue

        # Match the nearby OCR row before applying a vertical-span limit:
        # ball/square markers in a printed legend can be much taller than a
        # plain line swatch, while still being aligned with the legend text.
        matching_rows = []
        curve_center_y = (top + bottom) / 2.0
        for row in text_rows:
            tx0, ty0, tx1, ty1 = row["box"]
            text_height = max(1.0, ty1 - ty0)
            row_center_y = (ty0 + ty1) / 2.0
            if abs(curve_center_y - row_center_y) > max(3.0, text_height * 0.85):
                continue
            horizontal_gap = max(tx0 - right, left - tx1, 0.0)
            if horizontal_gap > text_height * 4.0:
                continue
            matching_rows.append(row)
        if not matching_rows:
            continue

        matched_text_height = max(
            max(1.0, row["box"][3] - row["box"][1])
            for row in matching_rows
        )
        maximum_legend_marker_height = max(
            6.0, matched_text_height * 1.45, (y1 - y0) * 0.09,
        )
        if vertical_span > maximum_legend_marker_height:
            continue

        larger_curve = max(long_spans, default=0.0)
        if larger_curve < max(plot_width * 0.35, span * 2.5):
            continue

        matched_row = max(
            matching_rows,
            key=lambda row: max(1.0, row["box"][3] - row["box"][1]),
        )
        record = records[index]
        remove_indices.add(index)
        removed.append({
            "series_id": str(getattr(record, "series_id", "") or ""),
            "reason": "INPLOT_LEGEND_SWATCH_SHORT_NEAR_HORIZONTAL_TRACE",
            "pixel_bounds": [round(value, 2) for value in bounds],
            "matched_legend_text": matched_row["text"],
            "horizontal_span_fraction": round(span / plot_width, 5),
        })

    if remove_indices:
        retained = [
            record for index, record in enumerate(records)
            if index not in remove_indices
        ]
        records[:] = retained
        for record in retained:
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            metadata["swatch_artifact_filter_diagnostics"] = list(removed)
            record.metadata = metadata
    return removed


def _bind_figure_shared_legend_identities(
    records: list[SeriesRecord],
    figures: list[dict] | None = None,
) -> int:
    """Inherit deterministic colour identities across anonymous sibling panels."""
    by_figure: dict[tuple[str, str], list[SeriesRecord]] = {}
    by_panel: dict[tuple[str, str, str], list[SeriesRecord]] = {}
    for record in records:
        figure_key = (str(record.paper_id), str(record.figure_id))
        panel_key = (*figure_key, str(record.panel_id))
        by_figure.setdefault(figure_key, []).append(record)
        by_panel.setdefault(panel_key, []).append(record)

    def color_for(record: SeriesRecord) -> list[float] | None:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        detection = metadata.get("color_detection")
        detection = detection if isinstance(detection, dict) else {}
        multitrack = metadata.get("v5_multitrack")
        multitrack = multitrack if isinstance(multitrack, dict) else {}
        for raw in (
            detection.get("color_rgb"), detection.get("target_rgb"),
            multitrack.get("median_source_rgb"),
        ):
            if not isinstance(raw, (list, tuple)) or len(raw) != 3:
                continue
            try:
                values = [float(value) for value in raw]
            except (TypeError, ValueError, OverflowError):
                continue
            if all(math.isfinite(value) and 0 <= value <= 255 for value in values):
                return values
        return None

    figure_entries: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for figure in figures or []:
        if not isinstance(figure, dict):
            continue
        key = (
            str(figure.get("paper_id") or ""),
            str(figure.get("figure_id") or ""),
        )
        legends = figure.get("shared_legends")
        for entry in legends if isinstance(legends, list) else []:
            if not isinstance(entry, dict):
                continue
            label = str(entry.get("text") or entry.get("label") or "").strip()
            rgb = entry.get("color_rgb") or entry.get("rgb")
            if not label or not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
                continue
            try:
                color = [float(value) for value in rgb]
            except (TypeError, ValueError, OverflowError):
                continue
            if all(math.isfinite(value) and 0 <= value <= 255 for value in color):
                figure_entries.setdefault(key, []).append({
                    "text": label,
                    "color_rgb": color,
                    "source": "FIGURE_SHARED_LEGEND",
                })

    bound_count = 0
    for figure_key, figure_records in by_figure.items():
        entries = list(figure_entries.get(figure_key, []))
        for record in figure_records:
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            binding = metadata.get("legend_identity_binding")
            binding = binding if isinstance(binding, dict) else {}
            local_entries = metadata.get("figure_shared_legend_color_entries")
            if not isinstance(local_entries, list):
                continue
            for entry in local_entries:
                if (
                    isinstance(entry, dict)
                    and isinstance(entry.get("color_rgb"), (list, tuple))
                    and len(entry["color_rgb"]) == 3
                    and str(entry.get("text") or "").strip()
                ):
                    entries.append(dict(entry))

        deduplicated = {}
        for entry in entries:
            label = " ".join(str(entry.get("text") or "").split())
            rgb = tuple(round(float(value)) for value in entry["color_rgb"])
            deduplicated[(label.casefold(), rgb)] = {
                **entry, "text": label, "color_rgb": list(rgb),
            }
        shared_entries = list(deduplicated.values())
        if not shared_entries:
            continue

        for panel_key, panel_records in by_panel.items():
            if panel_key[:2] != figure_key:
                continue
            panel_is_anonymous = True
            tracks = []
            for record in panel_records:
                metadata = record.metadata if isinstance(record.metadata, dict) else {}
                binding = metadata.get("legend_identity_binding")
                binding = binding if isinstance(binding, dict) else {}
                label = str(metadata.get("legend_label") or record.label or "").strip()
                try:
                    entry_count = int(binding.get("entry_count", -1))
                except (TypeError, ValueError, OverflowError):
                    entry_count = -1
                if label or entry_count != 0:
                    panel_is_anonymous = False
                    break
                color = color_for(record)
                if color is not None:
                    tracks.append({
                        "track_id": str(record.series_id),
                        "median_source_rgb": color,
                    })
            if not panel_is_anonymous or not tracks:
                continue

            # Shared-legend inheritance is deliberately stricter than
            # ordinary panel matching: Euclidean RGB distance must be <= 40,
            # with one-to-one track/entry and label claims.
            strict_candidates = []
            for track_index, track in enumerate(tracks):
                track_rgb = track["median_source_rgb"]
                for entry_index, entry in enumerate(shared_entries):
                    entry_rgb = entry["color_rgb"]
                    distance = math.sqrt(sum(
                        (float(track_rgb[channel]) - float(entry_rgb[channel])) ** 2
                        for channel in range(3)
                    ))
                    if distance <= 40.0:
                        strict_candidates.append((distance, track_index, entry_index))
            assignments = {}
            used_track_indices = set()
            used_entry_indices = set()
            used_shared_labels = set()
            for _distance, track_index, entry_index in sorted(strict_candidates):
                if track_index in used_track_indices or entry_index in used_entry_indices:
                    continue
                label_key = " ".join(
                    str(shared_entries[entry_index].get("text") or "").casefold().split()
                )
                if not label_key or label_key in used_shared_labels:
                    continue
                assignments[tracks[track_index]["track_id"]] = shared_entries[entry_index]
                used_track_indices.add(track_index)
                used_entry_indices.add(entry_index)
                used_shared_labels.add(label_key)
            if not assignments:
                continue
            track_to_record = {str(record.series_id): record for record in panel_records}
            for track_id, entry in assignments.items():
                record = track_to_record.get(track_id)
                if record is None:
                    continue
                label = " ".join(str(entry.get("text") or "").split()).strip()
                if not label:
                    continue
                record.label = label
                metadata = record.metadata if isinstance(record.metadata, dict) else {}
                metadata["legend_label"] = label
                metadata["series_context"] = label
                metadata["legend_identity_binding"] = {
                    "status": "BOUND",
                    "source": "FIGURE_SHARED_LEGEND_COLOR_MATCH",
                    "entry_count": 0,
                    "sources_available": ["FIGURE_SHARED_LEGEND_COLOR_MATCH"],
                }
                metadata["shared_legend_identity_provenance"] = {
                    "source": "FIGURE_SHARED_LEGEND_COLOR_MATCH",
                    "color_rgb": list(entry["color_rgb"]),
                }
                record.metadata = metadata
                bound_count += 1
    return bound_count


def _bind_panel_legend_identities_to_records(
    records: list[SeriesRecord],
    image_path: Path | None,
    ocr_evidence: list[dict] | None,
    task_profile: dict | None = None,
) -> None:
    """Bind panel legend entries to extracted records without changing raster masks."""
    if not records:
        return

    metadata_rows: list[dict] = []
    plot_box_pixels: tuple[int, int, int, int] | None = None

    def coerce_plot_box(value: Any) -> tuple[int, int, int, int] | None:
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            return None
        try:
            box = tuple(int(round(float(item))) for item in value)
        except (TypeError, ValueError, OverflowError):
            return None
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        return box

    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        if metadata is not record.metadata:
            record.metadata = metadata
        metadata_rows.append(metadata)
        if plot_box_pixels is None:
            plot_box_pixels = coerce_plot_box(metadata.get("plot_box_pixels"))
        if plot_box_pixels is None:
            plot_detection = metadata.get("plot_detection")
            if isinstance(plot_detection, dict):
                plot_box_pixels = coerce_plot_box(
                    plot_detection.get("plot_box_pixels")
                )

    # Prefer the complete detector evidence, not the compact V5 summary. The
    # detector below is read-only: no mask application or curve-pixel mutation.
    legend_exclusion = None
    for metadata in metadata_rows:
        candidate = metadata.get("legend_exclusion")
        if isinstance(candidate, dict) and any(
            key in candidate
            for key in ("candidates", "legend_exclusion_boxes")
        ):
            legend_exclusion = candidate
            break

    normalized_ocr = ocr_evidence if isinstance(ocr_evidence, list) else None
    if (
        legend_exclusion is None
        and image_path is not None
        and plot_box_pixels is not None
    ):
        try:
            from .legend_mask import detect_inplot_legend_exclusion

            legend_exclusion = detect_inplot_legend_exclusion(
                image_path,
                plot_box_pixels,
                ocr_rows=normalized_ocr if normalized_ocr else None,
            )
        except (
            OSError, ValueError, TypeError, ImportError, RuntimeError,
            OptionalDependencyError,
        ):
            legend_exclusion = {}

    selection = task_profile.get("target_selection") if isinstance(task_profile, dict) else {}
    profile_legend_patterns = (
        selection.get("legend_exclude_patterns")
        if isinstance(selection, dict) else None
    )
    legend_exclusion = dict(legend_exclusion) if isinstance(legend_exclusion, dict) else {}
    if isinstance(profile_legend_patterns, list) and profile_legend_patterns:
        legend_exclusion["profile_exclude_patterns"] = profile_legend_patterns

    swatch_artifact_diagnostics = _swatch_artifact_filter_records(
        records, plot_box_pixels, legend_exclusion, normalized_ocr,
    )
    if swatch_artifact_diagnostics:
        legend_exclusion = dict(legend_exclusion)
        legend_exclusion["swatch_artifact_filter_diagnostics"] = (
            swatch_artifact_diagnostics
        )
        metadata_rows = [
            record.metadata if isinstance(record.metadata, dict) else {}
            for record in records
        ]
        if plot_box_pixels is None:
            for metadata in metadata_rows:
                candidate_box = coerce_plot_box(metadata.get("plot_box_pixels"))
                if candidate_box is not None:
                    plot_box_pixels = candidate_box
                    break

    legend_entries: list[dict] = []
    if image_path is not None:
        try:
            legend_entries = extract_panel_legend_entries(
                Path(image_path),
                plot_box_pixels,
                normalized_ocr,
                legend_exclusion,
            )
        except (
            OSError, ValueError, TypeError, ImportError, RuntimeError,
            OptionalDependencyError,
        ):
            legend_entries = []

    def normalized_label(value: Any) -> str:
        return " ".join(str(value or "").casefold().split())

    def record_color(metadata: dict) -> tuple[float, float, float] | None:
        detection = metadata.get("color_detection")
        detection = detection if isinstance(detection, dict) else {}
        multitrack = metadata.get("v5_multitrack")
        multitrack = multitrack if isinstance(multitrack, dict) else {}
        for candidate in (
            detection.get("color_rgb"),
            detection.get("target_rgb"),
            multitrack.get("median_source_rgb"),
        ):
            if not isinstance(candidate, (list, tuple)) or len(candidate) != 3:
                continue
            try:
                rgb = tuple(float(channel) for channel in candidate)
            except (TypeError, ValueError, OverflowError):
                continue
            if all(math.isfinite(channel) for channel in rgb):
                return rgb
        return None

    used_labels = {
        normalized_label(metadata.get("legend_label"))
        for metadata in metadata_rows
        if normalized_label(metadata.get("legend_label"))
    }
    existing_sources = {
        normalized_label(entry.get("text")): entry.get("source")
        for entry in legend_entries
        if normalized_label(entry.get("text")) and entry.get("source")
    }

    candidate_groups: dict[tuple[int, int, int], list[int]] = {}
    candidate_colors: dict[int, tuple[float, float, float]] = {}
    for index, metadata in enumerate(metadata_rows):
        if normalized_label(metadata.get("legend_label")):
            continue
        color = record_color(metadata)
        if color is None:
            continue
        color_key = tuple(int(round(channel)) for channel in color)
        candidate_groups.setdefault(color_key, []).append(index)
        candidate_colors[index] = color

    # Several extraction routes can describe the same curve colour. If there
    # are calibrated points, only the longest source curve competes for that
    # colour's one-to-one legend assignment.
    selected_indices: set[int] = set()
    for indices in candidate_groups.values():
        if len(indices) > 1:
            with_points = [
                index for index in indices
                if len(getattr(records[index], "points", None) or []) > 0
            ]
            if with_points:
                selected_indices.add(max(
                    with_points,
                    key=lambda index: len(records[index].points or []),
                ))
                continue
        selected_indices.update(indices)

    tracks: list[dict] = []
    track_to_record: dict[str, SeriesRecord] = {}
    for index in sorted(selected_indices):
        record = records[index]
        track_id = str(record.series_id or f"panel-series-{index + 1}")
        if track_id in track_to_record:
            track_id = f"{track_id}#{index + 1}"
        track_to_record[track_id] = record
        tracks.append({
            "track_id": track_id,
            "median_source_rgb": list(candidate_colors[index]),
        })

    assignments = _assign_legend_entries_to_tracks(
        tracks,
        legend_entries,
        max_color_distance=96.0,
        used_labels=used_labels,
    )
    assigned_sources: dict[int, Any] = {}
    record_indices = {id(record): index for index, record in enumerate(records)}
    for track_id, entry in assignments.items():
        record = track_to_record.get(track_id)
        if record is None or not isinstance(entry, dict):
            continue
        legend_text = " ".join(str(entry.get("text") or "").split()).strip()
        label_key = normalized_label(legend_text)
        if not legend_text or not label_key or label_key in used_labels:
            continue
        record.label = legend_text
        record.metadata["legend_label"] = legend_text
        record.metadata["series_context"] = legend_text
        assigned_sources[record_indices[id(record)]] = entry.get("source")
        used_labels.add(label_key)

    sources_available = sorted({
        str(entry["source"])
        for entry in legend_entries
        if isinstance(entry, dict) and entry.get("source")
    })
    for index, (record, metadata) in enumerate(zip(records, metadata_rows)):
        legend_text = metadata.get("legend_label")
        label_key = normalized_label(legend_text)
        is_bound = bool(label_key)
        source = assigned_sources.get(index)
        if is_bound and source is None:
            source = metadata.get("legend_identity_binding", {}).get("source") \
                if isinstance(metadata.get("legend_identity_binding"), dict) else None
        if is_bound and source is None:
            source = existing_sources.get(label_key)
        metadata["legend_identity_binding"] = {
            "status": "BOUND" if is_bound else "UNBOUND",
            "source": source if is_bound else None,
            "entry_count": len(legend_entries),
            "sources_available": sources_available,
        }
        metadata["figure_shared_legend_color_entries"] = [
            {
                "text": str(entry.get("text") or ""),
                "color_rgb": list(entry["color_rgb"])
                if isinstance(entry.get("color_rgb"), (list, tuple))
                and len(entry["color_rgb"]) == 3 else None,
                "source": entry.get("source"),
            }
            for entry in legend_entries
            if str(entry.get("text") or "").strip()
        ]


def _panel_needs_v5_multitrack(records: list[SeriesRecord]) -> bool:
    """Detect panels whose monochrome trace stage produced no usable curve."""
    if not records or any(record.points for record in records):
        return False
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        classification = metadata.get("chart_family_classification")
        family = (
            str(classification.get("chart_family", "")).upper()
            if isinstance(classification, dict) else ""
        )
        if family in _NON_MONOTONIC_TRACE_FAMILIES:
            return False
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        if record.extraction_method == "PLOT_REGION_GEOMETRY_ONLY":
            return True
        detections = [metadata.get("color_detection")]
        trace_specification = metadata.get("trace_specification")
        if isinstance(trace_specification, dict):
            detections.append(
                trace_specification.get("automatic_color_family_detection")
            )
            specification = trace_specification.get("specification")
            if (
                isinstance(specification, dict)
                and specification.get("color_family_status")
                == "MULTIPLE_CHROMATIC_FAMILIES"
            ):
                return True
        for detection in detections:
            if not isinstance(detection, dict):
                continue
            if (
                detection.get("status") == "MULTIPLE_CHROMATIC_FAMILIES"
                or detection.get("reason") == "MULTIPLE_CHROMATIC_FAMILIES"
            ):
                return True
            inventory = detection.get("candidate_inventory")
            if isinstance(inventory, dict):
                chromatic = inventory.get("chromatic_detection")
                if (
                    isinstance(chromatic, dict)
                    and chromatic.get("status") == "MULTIPLE_CHROMATIC_FAMILIES"
                ):
                    return True
    return False


def _v5_multitrack_series_records(
    *,
    image_path: Path,
    plot_box_pixels: tuple[int, int, int, int],
    paper_id: str,
    figure_id: str,
    panel_id: str,
    panel: dict,
    figure: dict,
    records: list[SeriesRecord],
    ocr_evidence: list[dict] | None,
    evidence: dict,
    classification: dict | None = None,
    task_profile: dict | None = None,
) -> list[SeriesRecord]:
    """Convert V5 global multi-track hypotheses into review-only series records.

    Every point is an original integer raster column node. Tracks are never
    interpolated, extended, or promoted to accepted status here.
    """
    from .trajectory import detect_monotonic_raster_trajectories

    try:
        multitrack = detect_monotonic_raster_trajectories(
            image_path,
            tuple(int(value) for value in plot_box_pixels),
            legend_ocr_rows=ocr_evidence or None,
        )
    except OptionalDependencyError:
        return []
    except (OSError, TypeError, ValueError):
        return []
    tracks = [
        track for track in (multitrack.get("tracks") or [])
        if isinstance(track, dict)
        and (
            track.get("status") == "CANDIDATE_REVIEW"
            or (
                track.get("status") == "UNRESOLVED_FRAGMENT_PATH"
                and track.get("point_records")
            )
        )
    ]
    if not tracks:
        return []

    x_calibration, _, _ = _panel_axis_calibration(records, "x")
    y_calibration, y_axis_side, y_axis_sides = _panel_axis_calibration(
        records, "y"
    )
    legend_exclusion = (
        multitrack.get("legend_exclusion")
        if isinstance(multitrack.get("legend_exclusion"), dict) else {}
    )
    legend_exclusion = dict(legend_exclusion)
    selection = task_profile.get("target_selection") if isinstance(task_profile, dict) else {}
    profile_legend_patterns = (
        selection.get("legend_exclude_patterns")
        if isinstance(selection, dict) else None
    )
    if isinstance(profile_legend_patterns, list) and profile_legend_patterns:
        legend_exclusion["profile_exclude_patterns"] = profile_legend_patterns
    panel_ocr_rows = ocr_evidence if isinstance(ocr_evidence, list) else None
    legend_entries = extract_panel_legend_entries(
        image_path,
        tuple(int(value) for value in plot_box_pixels),
        panel_ocr_rows,
        legend_exclusion,
    )
    legend_bindings = _assign_legend_entries_to_tracks(tracks, legend_entries)
    legend_summary = {
        "status": legend_exclusion.get("status"),
        "reason": legend_exclusion.get("reason"),
        "exclusion_boxes": legend_exclusion.get("legend_exclusion_boxes", []),
        "ocr_text_rows": legend_exclusion.get("ocr_text_rows", []),
        "pixels_removed_total": legend_exclusion.get("pixels_removed_total", 0),
    }
    y_axis_calibrations: dict[str, dict] = {}
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        side_calibrations = metadata.get("y_axis_calibrations")
        if not isinstance(side_calibrations, dict):
            continue
        for side, side_value in side_calibrations.items():
            valid = _valid_calibration_dict(side_value)
            if valid is not None and side not in y_axis_calibrations:
                y_axis_calibrations[side] = valid
    series_axis_assignment = {
        "status": (
            "ASSIGNED"
            if y_calibration is not None and y_axis_side in {"LEFT", "RIGHT"}
            else "UNRESOLVED"
        ),
        "selected_side": y_axis_side,
        "available_sides": y_axis_sides,
        "reason": (
            None if y_calibration is not None
            else "PANEL_Y_AXIS_MAPPING_AMBIGUOUS_OR_UNAVAILABLE"
        ),
    }

    base = records[0] if records else None
    trigger_evidence = []
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        color_detection = metadata.get("color_detection")
        trigger_evidence.append({
            "extraction_method": record.extraction_method,
            "color_detection_status": (
                color_detection.get("status")
                if isinstance(color_detection, dict) else None
            ),
            "color_detection_reason": (
                color_detection.get("reason")
                if isinstance(color_detection, dict) else None
            ),
        })
    axis_metadata_sources = [
        record.metadata for record in records
        if isinstance(record.metadata, dict)
    ]
    axis_text_evidence = next(
        (
            metadata.get("axis_text_evidence")
            for metadata in axis_metadata_sources
            if metadata.get("axis_text_evidence") is not None
        ),
        None,
    )
    rescue_diagnostic_candidates = [
        (
            int(metadata.get("axis_margin_strip_ocr_rescue_new_tick_count", 0) or 0),
            metadata.get("axis_margin_strip_ocr_rescue_diagnostics"),
        )
        for metadata in axis_metadata_sources
        if isinstance(
            metadata.get("axis_margin_strip_ocr_rescue_diagnostics"), dict
        )
    ]
    axis_margin_rescue_diagnostics = (
        max(rescue_diagnostic_candidates, key=lambda item: item[0])[1]
        if rescue_diagnostic_candidates else {
            "status": "NOT_AVAILABLE",
            "attempted_axes": [],
            "new_tick_count": 0,
        }
    )
    axis_margin_rescue_new_tick_count = max(
        (
            int(metadata.get("axis_margin_strip_ocr_rescue_new_tick_count", 0) or 0)
            for metadata in axis_metadata_sources
        ),
        default=0,
    )
    axis_margin_rescue = any(
        bool(metadata.get("axis_margin_strip_ocr_rescue"))
        for metadata in axis_metadata_sources
    )

    produced: list[SeriesRecord] = []
    for track_index, track in enumerate(tracks):
        track_id = str(track.get("track_id") or f"TR{track_index + 1:02d}")
        track_status = str(track.get("status"))
        point_records = [
            point for point in track.get("point_records", [])
            if isinstance(point, dict)
        ]
        points: list[SeriesPoint] = []
        for point in point_records:
            try:
                pixel_x = int(point["pixel_x"])
                pixel_y = int(point["pixel_y"])
            except (KeyError, TypeError, ValueError):
                continue
            points.append(SeriesPoint(
                point_index=len(points),
                x=_map_calibrated_pixel(x_calibration, pixel_x),
                y=_map_calibrated_pixel(y_calibration, pixel_y),
                pixel_x=float(pixel_x),
                pixel_y=float(pixel_y),
            ))
        if not points:
            continue

        legend_entry = legend_bindings.get(track_id)
        raw_legend_text = legend_entry.get("text") if isinstance(legend_entry, dict) else None
        legend_text = (
            " ".join(str(raw_legend_text).split()).strip()
            if raw_legend_text is not None else None
        )
        if not legend_text:
            legend_text = None
        series_id = namespaced_id(
            paper_id, f"{figure_id}_{panel_id}_v5_{track_id}"
        )
        is_candidate = track_status == "CANDIDATE_REVIEW"
        path_segments = []
        cursor = 0
        track_segments = (
            track.get("segments") if isinstance(track.get("segments"), list) else []
        )
        for segment_index, segment in enumerate(track_segments):
            if not isinstance(segment, list) or not segment:
                continue
            path_segments.append({
                "segment_index": segment_index,
                "start_point_index": cursor,
                "end_point_index": cursor + len(segment) - 1,
                "point_count": len(segment),
                "path_kind": "V5_GLOBAL_MULTITRACK_SEGMENT",
            })
            cursor += len(segment)

        track_context = {
            "track_id": track_id,
            "track_status": track_status,
            "review_reason": track.get("review_reason"),
            "median_source_rgb": track.get("median_source_rgb"),
            "x_range": track.get("x_range"),
            "y_range": track.get("y_range"),
            "point_count": len(points),
            "line_style_candidate": track.get("line_style_candidate"),
            "fragment_association": track.get("fragment_association"),
            "generated_pixels": 0,
            "interpolated_pixels": 0,
            "source_pixel_policy": track.get("source_pixel_policy"),
            "multitrack_status": multitrack.get("status"),
            "multitrack_method": multitrack.get("method"),
            "legend_text": legend_text,
            "trigger_evidence": trigger_evidence,
        }
        metadata: dict[str, Any] = {
            "v5_multitrack": track_context,
            "plot_box_pixels": [int(value) for value in plot_box_pixels],
            "axis_text_evidence": axis_text_evidence,
            "axis_margin_strip_ocr_rescue": axis_margin_rescue,
            "axis_margin_strip_ocr_rescue_new_tick_count": (
                axis_margin_rescue_new_tick_count
            ),
            "axis_margin_strip_ocr_rescue_diagnostics": (
                dict(axis_margin_rescue_diagnostics)
            ),
            "x_calibration": x_calibration,
            "y_calibration": y_calibration,
            "y_axis_calibrations": y_axis_calibrations,
            "series_axis_assignment": series_axis_assignment,
            "legend_exclusion": legend_summary,
            "legend_label": legend_text,
            "series_context": legend_text,
            # Only legend text enters the condition-matching context. Colour and
            # position stay structured in v5_multitrack so regex slot binding
            # cannot mistake them for measured condition values.
            "condition_contexts": {
                "SERIES": "\n".join(
                    part for part in (
                        legend_text,
                        f"[{_V5_MULTITRACK_METHOD} {track_id}]",
                    ) if part
                ),
            },
            "color_detection": {
                "status": "V5_MULTITRACK_TRACK_COLOR",
                "color_rgb": track.get("median_source_rgb"),
                "source": "GLOBAL_MULTITRACK_PATH_MEDIAN_RGB",
            },
            "chart_family_classification": classification or {},
            "raster_qc": {
                "status": (
                    "EXTRACTED_PROVISIONAL_NEEDS_REVIEW" if is_candidate
                    else "UNRESOLVED_FRAGMENT_PATH"
                ),
                "method": _V5_MULTITRACK_METHOD,
                "path_segments": path_segments,
                "review_required": True,
                "qc_status": (
                    "PROVISIONAL_UNCALIBRATED" if is_candidate
                    else "NEEDS_REVIEW_PARTIAL_PATH"
                ),
                "source_pixel_integrity": {
                    "generated_pixels": 0,
                    "interpolated_pixels": 0,
                },
            },
            "trace_provenance": {
                "extraction_method": _V5_MULTITRACK_METHOD,
                "point_provenance": "ORIGINAL_RASTER_COLUMN_NODE",
                "generated_pixels": 0,
                "interpolated_pixels": 0,
            },
        }
        if (
            base is not None and isinstance(base.metadata, dict)
            and isinstance(base.metadata.get("standardization"), dict)
        ):
            metadata["standardization"] = base.metadata["standardization"]
        produced.append(SeriesRecord(
            series_id=series_id,
            paper_id=paper_id,
            figure_id=figure_id,
            panel_id=panel_id,
            technique=(base.technique if base else None)
            or panel.get("technique") or figure.get("technique"),
            domain=(base.domain if base else None)
            or panel.get("domain") or figure.get("domain"),
            label=legend_text,
            x_label=base.x_label if base else None,
            y_label=base.y_label if base else None,
            x_unit=base.x_unit if base else None,
            y_unit=base.y_unit if base else None,
            measurement_id=namespaced_id(
                paper_id, f"measurement:{series_id}"
            ),
            y_axis_side=y_axis_side or "UNASSIGNED",
            extraction_method=_V5_MULTITRACK_METHOD,
            extraction_status=(
                "EXTRACTED_PROVISIONAL_NEEDS_REVIEW" if is_candidate
                else "UNRESOLVED_FRAGMENT_PATH"
            ),
            qc_status=(
                "PROVISIONAL_UNCALIBRATED" if is_candidate
                else "NEEDS_REVIEW_PARTIAL_PATH"
            ),
            review_state="NEEDS_REVIEW",
            points=points,
            evidence=[evidence],
            metadata=metadata,
        ))
    return produced


def _sibling_panel_axis_boundary_bboxes(
    panel_sources: list[dict[str, Any]] | None,
    source_panel: dict[str, Any],
) -> tuple[
    list[tuple[float, float, float, float] | list[float]],
    list[tuple[float, float, float, float] | list[float]],
]:
    """Return sibling boundaries and identify which ones are actual plot frames."""
    sibling_bboxes = []
    plot_frame_bboxes = []
    for other_panel in panel_sources or []:
        if other_panel is source_panel or not isinstance(other_panel, dict):
            continue
        plot_frame_bbox = other_panel.get("plot_frame_bbox_pixels")
        if (
            isinstance(plot_frame_bbox, (list, tuple))
            and len(plot_frame_bbox) == 4
        ):
            sibling_bboxes.append(plot_frame_bbox)
            plot_frame_bboxes.append(plot_frame_bbox)
            continue
        other_bbox = (
            other_panel.get("bbox")
            or other_panel.get("bounding_box")
        )
        if isinstance(other_bbox, (list, tuple)) and len(other_bbox) == 4:
            sibling_bboxes.append(other_bbox)
    return sibling_bboxes, plot_frame_bboxes


def _collect_below_panel_axis_ocr_rows(
    figure_ocr_rows: list[dict[str, Any]] | None,
    panel_bbox: tuple[float, float, float, float] | list[float],
    sibling_bboxes: list[tuple[float, float, float, float] | list[float]] | None = None,
    *,
    plot_frame_sibling_bboxes: list[
        tuple[float, float, float, float] | list[float]
    ] | None = None,
) -> list[dict[str, Any]]:
    """Localize nearby below-panel OCR for axis calibration without widening panel OCR."""
    if not isinstance(figure_ocr_rows, list):
        return []
    try:
        x0, y0, x1, y1 = [float(value) for value in panel_bbox]
    except (TypeError, ValueError, OverflowError):
        return []
    if x1 <= x0 or y1 <= y0:
        return []

    panel_height = y1 - y0
    margin_x = max(12.0, (x1 - x0) * 0.15)
    plot_frame_bounds = set()
    for sibling_bbox in plot_frame_sibling_bboxes or []:
        try:
            frame_bounds = tuple(float(value) for value in sibling_bbox)
        except (TypeError, ValueError, OverflowError):
            continue
        if len(frame_bounds) == 4:
            plot_frame_bounds.add(frame_bounds)

    lower_boundary_caps = []
    for sibling_bbox in sibling_bboxes or []:
        try:
            sibling_bounds = tuple(float(value) for value in sibling_bbox)
            other_x0, other_y0, other_x1, _other_y1 = sibling_bounds
        except (TypeError, ValueError, OverflowError):
            continue
        # A crop that merely touches this panel is not a useful OCR-band cap.
        if other_x1 <= other_x0 or other_y0 <= y1 + 4.0:
            continue
        horizontal_overlap = max(
            0.0, min(x1, other_x1) - max(x0, other_x0)
        )
        narrower_width = min(x1 - x0, other_x1 - other_x0)
        if horizontal_overlap >= 0.25 * narrower_width:
            if sibling_bounds in plot_frame_bounds:
                # A real plot-frame top is the edge of the lower drawing area.
                lower_boundary_caps.append(other_y0 - 2.0)
            else:
                # A crop boundary includes the inter-panel gutter; keep the legacy
                # midpoint cap when no true plot-frame boundary was supplied.
                lower_boundary_caps.append((y1 + other_y0) / 2.0)

    if lower_boundary_caps:
        downward_cap = min(lower_boundary_caps)
    else:
        # Keep the fallback bounded even when panel crops are flush or absent.
        downward_cap = y1 + max(64.0, panel_height * 0.75)

    localized_rows = []
    for row in figure_ocr_rows:
        if not isinstance(row, dict):
            continue
        polygon = row.get("polygon")
        if not isinstance(polygon, list) or len(polygon) < 4:
            continue
        try:
            points = [
                [float(point[0]), float(point[1])]
                for point in polygon
                if isinstance(point, (list, tuple)) and len(point) >= 2
            ]
            if len(points) < 4:
                continue
            center_x = sum(point[0] for point in points) / len(points)
            center_y = sum(point[1] for point in points) / len(points)
        except (TypeError, ValueError, OverflowError, IndexError):
            continue
        if not (
            x0 - margin_x <= center_x <= x1 + margin_x
            and y1 <= center_y <= downward_cap
        ):
            continue
        localized = dict(row)
        localized["polygon"] = [
            [point[0] - x0, point[1] - y0] for point in points
        ]
        localized_rows.append(localized)
    return localized_rows


def _extract_below_panel_x_axis_evidence(
    axis_ocr_evidence: list[dict[str, Any]] | None,
    plot_box_pixels: tuple[float, float, float, float] | list[float] | None,
    x_axis_anchors: list[dict[str, Any]] | None,
    *,
    expected_x_range: tuple[float, float] | None = None,
    expected_y_range: tuple[float, float] | None = None,
) -> dict[str, Any] | None:
    """Retry X-axis OCR only when ordinary evidence did not calibrate that axis."""
    if len(x_axis_anchors or []) >= 2:
        return None
    if not axis_ocr_evidence or not plot_box_pixels:
        return None
    return extract_numeric_axis_anchors(
        axis_ocr_evidence,
        tuple(plot_box_pixels),
        expected_x_range=expected_x_range,
        expected_y_range=expected_y_range,
    )


def _extract_panel(
    image_path: Path | None, paper_id: str, figure_id: str, panel_id: str,
    panel: dict, figure: dict, overrides: dict, context: PaperContextIndex,
    pdf_page: int | None, native_page_evidence: dict | None = None,
    ocr_evidence: list[dict] | None = None,
    source_pdf_sha256: str | None = None, input_fingerprint: str | None = None,
    native_page_path: Path | None = None, crop_mapping: dict | None = None,
    task_profile: dict | None = None, ocr_enabled: bool = False,
    domain_taxonomy=None,
    axis_ocr_evidence: list[dict] | None = None,
    figure_image_path: Path | None = None,
    figure_crop_bbox: tuple[float, float, float, float] | list[float] | None = None,
    figure_sibling_plot_boxes: list[tuple[float, float, float, float]] | None = None,
) -> list[SeriesRecord]:
    expected_x_range, expected_y_range = _task_profile_expected_axis_ranges(
        task_profile
    )
    target_y_axis_side = str(
        panel.get("target_y_axis_side") or figure.get("target_y_axis_side") or ""
    ).upper()
    definitions = _series_overrides(overrides, figure_id, panel_id)
    generated_default_definition = not definitions
    native_text_preview = str((native_page_evidence or {}).get("native_text_preview", ""))
    base_technique = panel.get("technique") or figure.get("technique")
    if not definitions:
        definitions = [{
            "series_id": f"{figure_id}_{panel_id}_unassigned", "label": None,
            "technique": base_technique,
            "domain": panel.get("domain") or figure.get("domain"),
        }]

    # Expand only an unconfigured default record, and only when chart semantics
    # and plot geometry support ordered-X connected 2-D raster paths. Explicit series definitions
    # are never replaced or reinterpreted by this visual candidate pass.
    if (
        generated_default_definition and image_path and len(definitions) == 1
        and not definitions[0].get("color_rgb")
        and not definitions[0].get("pixel_points")
    ):
        base_definition = definitions[0]
        pre_plot_box = base_definition.get("plot_box") or panel.get("plot_box")
        pre_plot_detection = None
        if not pre_plot_box:
            try:
                pre_plot_detection = detect_plot_box(image_path)
                if pre_plot_detection.get("status") == "PROVISIONAL_PLOT_BOX":
                    pre_plot_box = pre_plot_detection.get("pixel_bbox")
            except OptionalDependencyError:
                pre_plot_detection = {"status": "UNAVAILABLE"}
        pre_plot_box_pixels = _plot_box_pixels(image_path, pre_plot_box) if pre_plot_box else None
        if pre_plot_box_pixels:
            continuation_diagnostics = {}
            pre_plot_box_pixels = extend_truncated_plot_box_right(
                image_path, tuple(pre_plot_box_pixels),
                diagnostics=continuation_diagnostics,
            )
            if continuation_diagnostics:
                pre_plot_detection = dict(pre_plot_detection or {
                    "status": "UPSTREAM_PANEL_GEOMETRY",
                })
                pre_plot_detection["pixel_bbox"] = list(pre_plot_box_pixels)
                plot_diagnostics = dict(pre_plot_detection.get("diagnostics") or {})
                plot_diagnostics.update(continuation_diagnostics)
                pre_plot_detection["diagnostics"] = plot_diagnostics
        pre_plot_box_pixels, pre_ocr_tick_extent = _expand_plot_box_from_ocr_x_ticks(
            ocr_evidence, pre_plot_box_pixels, image_path
        )
        pre_axis_labels = {}
        if ocr_evidence and pre_plot_box_pixels:
            try:
                pre_axis_labels = extract_axis_labels(ocr_evidence, tuple(pre_plot_box_pixels))
            except (TypeError, ValueError):
                pre_axis_labels = {}
        pre_x_label = (
            base_definition.get("x_label") or panel.get("x_label")
            or pre_axis_labels.get("x_label")
        )
        pre_classification = classify_chart_family(
            base_definition.get("technique") or panel.get("technique") or figure.get("technique"),
            pre_x_label,
            base_definition.get("y_label") or panel.get("y_label"),
            figure.get("caption"),
            native_text_preview,
            taxonomy=domain_taxonomy,
        )
        pre_family = str(
            base_definition.get("data_family")
            or pre_classification.get("chart_family")
            or "UNCLASSIFIED"
        ).upper()
        from .trace_spec import is_supported_monotonic_x_label
        ordered_x_supported = (
            is_supported_monotonic_x_label(pre_x_label)
            or pre_family in {"TIME_SERIES", "SPECTRUM"}
        )
        if (
            pre_plot_box_pixels and ordered_x_supported
            and pre_family not in {"CV", "EIS", "NON_MONOTONIC", "NON_MONOTONIC_CURVE"}
        ):
            chromatic_detection = detect_chromatic_color_families(
                image_path, tuple(pre_plot_box_pixels)
            )
            achromatic_detection = detect_achromatic_trace_family(
                image_path, tuple(pre_plot_box_pixels)
            )
            candidates = []
            if (
                chromatic_detection.get("status") in {
                    "UNIQUE_CHROMATIC_FAMILY", "MULTIPLE_CHROMATIC_FAMILIES",
                }
                and not chromatic_detection.get("truncated", False)
            ):
                candidates.extend({
                    **candidate, "family_type": "CHROMATIC",
                } for candidate in chromatic_detection.get("families", []))
            chromatic_family_count = int(
                chromatic_detection.get("family_count", len(chromatic_detection.get("families", [])))
            )
            achromatic_routing_allowed = chromatic_family_count <= 1
            if (
                achromatic_detection.get("status") == "UNIQUE_ACHROMATIC_FAMILY"
                and achromatic_routing_allowed
            ):
                candidates.extend({
                    **candidate, "family_type": "ACHROMATIC",
                } for candidate in achromatic_detection.get("families", []))
            candidate_inventory = {
                "status": (
                    "NO_TRACE_FAMILY_CANDIDATES" if not candidates else
                    "UNIQUE_TRACE_FAMILY_CANDIDATE" if len(candidates) == 1 else
                    "MULTIPLE_TRACE_FAMILY_CANDIDATES"
                ),
                "candidate_count": len(candidates),
                "families": candidates,
                "chromatic_detection": chromatic_detection,
                "achromatic_detection": achromatic_detection,
                "achromatic_routing": {
                    "status": (
                        "ROUTED" if achromatic_routing_allowed
                        else "NOT_ROUTED_MULTIPLE_CHROMATIC_FAMILIES_NEEDS_REVIEW"
                    ),
                    "chromatic_family_count": chromatic_family_count,
                },
                "acceptance_note": (
                    "Candidates require independent connected-path and review validation"
                ),
            }
            if candidates:
                expanded = []
                base_id = str(
                    base_definition.get("series_id")
                    or f"{figure_id}_{panel_id}_unassigned"
                )
                multiple_families = len(candidates) >= 2
                for color_index, candidate in enumerate(candidates, 1):
                    is_achromatic = candidate.get("family_type") == "ACHROMATIC"
                    branch_detection = detect_monotonic_color_branches(
                        str(image_path),
                        tuple(int(value) for value in candidate["color_rgb"]),
                        int(candidate.get("color_tolerance", 24)),
                        plot_box=tuple(pre_plot_box_pixels),
                        color_match=candidate.get("color_match"),
                        preserve_partial_fragments=is_achromatic,
                        associate_full_span_fragments=(
                            achromatic_routing_allowed
                            and achromatic_detection.get("status") == "UNIQUE_ACHROMATIC_FAMILY"
                        ),
                    )
                    branch_count = (
                        int(branch_detection.get("branch_count", 1))
                        if branch_detection.get("status") == "MULTIPLE_MONOTONIC_COLOR_BRANCHES"
                        else 1
                    )
                    for branch_index in range(branch_count):
                        definition = dict(base_definition)
                        family_id = (
                            f"{base_id}_auto_{candidate['family_type'].lower()}_{color_index:02d}"
                            if multiple_families else base_id
                        )
                        if multiple_families or branch_count > 1:
                            definition["series_id"] = (
                                f"{family_id}_branch_{branch_index + 1:02d}"
                                if branch_count > 1 else family_id
                            )
                        definition["color_rgb"] = list(candidate["color_rgb"])
                        definition["_auto_color_candidate"] = dict(candidate)
                        definition["_auto_color_detection"] = (
                            chromatic_detection if not is_achromatic
                            else achromatic_detection
                        )
                        definition["_auto_candidate_inventory"] = candidate_inventory
                        definition["_auto_preserve_partial_fragments"] = is_achromatic
                        definition["_auto_associate_full_span_fragments"] = (
                            achromatic_routing_allowed
                            and achromatic_detection.get("status") == "UNIQUE_ACHROMATIC_FAMILY"
                        )
                        definition["_auto_plot_box_pixels"] = list(pre_plot_box_pixels)
                        auto_plot_detection = dict(pre_plot_detection or {})
                        if pre_ocr_tick_extent.get("status") == "APPLIED":
                            auto_plot_detection["ocr_tick_extent_adjustment"] = (
                                pre_ocr_tick_extent
                            )
                        definition["_auto_plot_detection"] = auto_plot_detection
                        definition["_auto_trace_branch_detection"] = branch_detection
                        if branch_count > 1:
                            definition["_auto_trace_branch_index"] = branch_index
                            definition["_auto_trace_branch_count"] = branch_count
                        expanded.append(definition)
                if expanded:
                    definitions = expanded

    evidence = {
        "figure_id": figure_id, "panel_id": panel_id, "source_page": pdf_page,
        "source_image_asset_status": figure.get("source_asset_status"),
        "source_image": image_path.name if image_path else None,
        "source_image_upstream_path": figure.get("source_image_asset_path"),
        "source_pdf_integrity_status": figure.get("source_pdf_integrity_status"),
        "source_image_sha256": sha256_file(image_path) if image_path and image_path.is_file() else None,
        "source_pdf_sha256": source_pdf_sha256,
        "paper_input_fingerprint": input_fingerprint,
        "extraction_channel": "UNRESOLVED",
        "algorithm_version": ALGORITHM_VERSION,
        "context_reference_candidates": context.search(context_pattern_kind("reference", domain_taxonomy)),
        "context_statistics_candidates": context.search("statistics"),
        "native_page_evidence": native_page_evidence or {},
        "ocr_evidence": ocr_evidence or [],
    }
    results: list[SeriesRecord] = []
    resolved_plot_box_pixels: tuple[int, int, int, int] | None = None
    for index, definition in enumerate(definitions, 1):
        local_series_id = str(definition.get("series_id") or f"{figure_id}_{panel_id}_series{index}")
        series_id = namespaced_id(paper_id, local_series_id)
        record = SeriesRecord(
            series_id=series_id, paper_id=paper_id, figure_id=figure_id, panel_id=panel_id,
            technique=definition.get("technique") or panel.get("technique") or figure.get("technique"),
            domain=definition.get("domain") or panel.get("domain") or figure.get("domain"),
            label=definition.get("label"), x_label=definition.get("x_label"),
            y_label=definition.get("y_label"), x_unit=definition.get("x_unit"),
            y_unit=definition.get("y_unit"),
            measurement_id=namespaced_id(
                paper_id, str(definition.get("measurement_id") or f"measurement:{series_id}")
            ),
            y_axis_side=definition.get("y_axis_side", "UNASSIGNED"),
            extraction_method="UNRESOLVED", extraction_status="NEEDS_REVIEW",
            qc_status="PROVISIONAL_UNCALIBRATED", review_state="NEEDS_REVIEW",
            evidence=[evidence], metadata={"reason": "INSUFFICIENT_EXPLICIT_DIGITIZATION_EVIDENCE"},
        )
        if target_y_axis_side in {"LEFT", "RIGHT"}:
            record.metadata["target_y_axis_side"] = target_y_axis_side
        for link in definition.get("subject_links", []):
            entity_data = link.get("entity") or {}
            source_entity_id = str(entity_data.get("entity_id") or "").strip()
            requested_scope = str(
                entity_data.get("identity_scope") or link.get("identity_scope") or "PAPER"
            ).upper()
            if entity_data and source_entity_id and source_entity_id != "UNKNOWN":
                scoped_entity_id = (
                    source_entity_id if requested_scope == "GLOBAL"
                    else namespaced_id(paper_id, source_entity_id)
                )
                entity = SubjectEntity(
                    entity_id=scoped_entity_id,
                    canonical_name=str(entity_data.get("canonical_name", "")),
                    entity_type=str(entity_data.get("entity_type", "unknown")),
                    domain=entity_data.get("domain"), aliases=entity_data.get("aliases", []),
                )
            else:
                entity = None
                requested_scope = "PAPER"
            linked = link_series_to_subject(
                series_id, entity, str(link.get("role_in_series", "unknown")),
                link.get("evidence"), exact_match=bool(link.get("exact_match", False)),
            )
            if linked.get("status") == "ASSIGNED_WITH_EVIDENCE":
                linked["identity_scope"] = "GLOBAL" if requested_scope == "GLOBAL" else "PAPER"
                linked["source_entity_id"] = source_entity_id
            record.subject_links.append(linked)
        record.conditions = []
        for condition_index, source_condition in enumerate(definition.get("conditions", [])):
            condition = dict(source_condition)
            local_condition_id = str(
                condition.get("condition_id") or f"{series_id}:condition:{condition_index}"
            )
            condition["source_condition_id"] = local_condition_id
            condition["condition_id"] = namespaced_id(paper_id, local_condition_id)
            record.conditions.append(condition)
        relationships = []
        for source_relationship in definition.get("entity_relationships", []):
            relationship = dict(source_relationship)
            scope = str(relationship.get("identity_scope") or "PAPER").upper()
            for id_key in ("parent_entity_id", "child_entity_id"):
                if relationship.get(id_key) and scope != "GLOBAL":
                    relationship[f"source_{id_key}"] = relationship[id_key]
                    relationship[id_key] = namespaced_id(paper_id, relationship[id_key])
            relationship["identity_scope"] = "GLOBAL" if scope == "GLOBAL" else "PAPER"
            relationships.append(relationship)
        if relationships:
            record.metadata["entity_relationships"] = relationships
        explicit_semantics = definition.get("measurement_semantics")
        if isinstance(explicit_semantics, dict):
            record.metadata["measurement_semantics"] = dict(explicit_semantics)
        explicit_compatibility = definition.get("compatibility_warnings")
        if isinstance(explicit_compatibility, list):
            record.metadata["compatibility_warnings"] = [
                str(item) for item in explicit_compatibility if isinstance(item, str)
            ]
        classification = classify_chart_family(
            definition.get("technique") or panel.get("technique") or figure.get("technique"),
            definition.get("x_label") or panel.get("x_label"),
            definition.get("y_label") or panel.get("y_label"),
            figure.get("caption"), native_text_preview,
            taxonomy=domain_taxonomy,
        )
        if not record.technique and classification.get("technique"):
            record.technique = classification["technique"]
        explicit_family = str(definition.get("data_family", "")).upper()
        family = explicit_family or str(classification.get("chart_family", "UNCLASSIFIED")).upper()
        record.metadata["chart_family_classification"] = classification

        plot_box = (
            definition.get("plot_box")
            or definition.get("_auto_plot_box_pixels")
            or panel.get("plot_box")
        )
        plot_detection = definition.get("_auto_plot_detection")
        if not plot_box and image_path:
            try:
                plot_detection = detect_plot_box(image_path)
                if plot_detection.get("status") == "PROVISIONAL_PLOT_BOX":
                    plot_box = plot_detection["pixel_bbox"]
            except OptionalDependencyError:
                plot_detection = {"status": "UNAVAILABLE", "reason": "OPTIONAL_IMAGE_DEPENDENCY_MISSING"}
        plot_box_pixels = _plot_box_pixels(image_path, plot_box)
        if plot_box_pixels and image_path:
            continuation_diagnostics = {}
            plot_box_pixels = extend_truncated_plot_box_right(
                image_path, tuple(plot_box_pixels),
                diagnostics=continuation_diagnostics,
            )
            if continuation_diagnostics:
                plot_detection = dict(plot_detection or {
                    "status": "UPSTREAM_PANEL_GEOMETRY",
                })
                plot_detection["pixel_bbox"] = list(plot_box_pixels)
                plot_diagnostics = dict(plot_detection.get("diagnostics") or {})
                plot_diagnostics.update(continuation_diagnostics)
                plot_detection["diagnostics"] = plot_diagnostics
        if resolved_plot_box_pixels is None and plot_box_pixels is not None:
            resolved_plot_box_pixels = tuple(int(value) for value in plot_box_pixels)
        if (plot_box_pixels is None and image_path is None
                and isinstance(plot_box, (list, tuple)) and len(plot_box) == 4):
            try:
                numeric_plot_box = tuple(float(value) for value in plot_box)
                if max(abs(value) for value in numeric_plot_box) > 1.01:
                    plot_box_pixels = tuple(int(round(value)) for value in numeric_plot_box)
            except (TypeError, ValueError, OverflowError):
                plot_box_pixels = None
        if plot_box and image_path and plot_box_pixels is None:
            plot_detection = {"status": "NEEDS_REVIEW", "reason": "INVALID_MANUAL_PLOT_BOX"}


        axis_label_evidence = {
            "status": "NOT_RUN",
            "reason": "OCR_EVIDENCE_OR_PLOT_REGION_UNAVAILABLE",
        }
        x_axis_label_text = definition.get("x_label") or panel.get("x_label")
        y_axis_label_text = definition.get("y_label") or panel.get("y_label")
        if _is_obvious_x_axis_sequence_title(y_axis_label_text):
            record.y_label = None
            y_axis_label_text = None

        # Resolve only units explicitly present in the selected axis-title text.
        # This also covers labels supplied upstream by definitions or panels,
        # which do not enter the OCR-only axis-title branch below.
        if x_axis_label_text and not record.x_unit:
            parsed_label, parsed_unit = split_axis_label_unit(x_axis_label_text)
            if parsed_unit:
                record.x_label = parsed_label
                record.x_unit = parsed_unit
                x_axis_label_text = parsed_label
        if y_axis_label_text and not record.y_unit:
            parsed_label, parsed_unit = split_axis_label_unit(y_axis_label_text)
            if parsed_unit:
                record.y_label = parsed_label
                record.y_unit = parsed_unit
                y_axis_label_text = parsed_label

        if ocr_evidence and plot_box_pixels:
            try:
                axis_label_evidence = extract_axis_labels(ocr_evidence, tuple(plot_box_pixels))
            except (TypeError, ValueError):
                axis_label_evidence = {"status": "NEEDS_REVIEW", "reason": "AXIS_LABEL_PARSE_ERROR"}
            ocr_x_label = axis_label_evidence.get("x_label")
            if not x_axis_label_text and ocr_x_label:
                x_axis_label_text = ocr_x_label
                parsed_label, parsed_unit = split_axis_label_unit(ocr_x_label)
                record.x_label = parsed_label
                if not record.x_unit:
                    record.x_unit = parsed_unit
            requested_y_side = str(
                definition.get("y_axis_side") or panel.get("y_axis_side") or "UNASSIGNED"
            ).upper()
            left_y_label = axis_label_evidence.get("y_left_label")
            right_y_label = axis_label_evidence.get("y_right_label")
            target_y_axis_side = str(panel.get("target_y_axis_side") or figure.get("target_y_axis_side") or "").upper()
            requested_y_side = _profile_preferred_y_side(
                requested_y_side, target_y_axis_side,
                bool(left_y_label or panel.get("y_left_label") or panel.get("y_left")),
                bool(right_y_label or panel.get("y_right_label") or panel.get("y_right")),
            )
            selected_y_label = (
                right_y_label if requested_y_side == "RIGHT" else
                left_y_label if requested_y_side == "LEFT" else
                left_y_label if left_y_label and not right_y_label else
                right_y_label if right_y_label and not left_y_label else None
            )
            if _is_obvious_x_axis_sequence_title(selected_y_label):
                selected_y_label = None
            if not y_axis_label_text and selected_y_label:
                y_axis_label_text = selected_y_label
                parsed_label, parsed_unit = split_axis_label_unit(selected_y_label)
                record.y_label = parsed_label
                if not record.y_unit:
                    record.y_unit = parsed_unit
            if requested_y_side == "UNASSIGNED" and selected_y_label:
                record.y_axis_side = "RIGHT" if selected_y_label == right_y_label else "LEFT"

        classification = classify_chart_family(
            definition.get("technique") or panel.get("technique") or figure.get("technique"),
            x_axis_label_text, y_axis_label_text, figure.get("caption"), native_text_preview,
            taxonomy=domain_taxonomy,
        )
        if not record.technique and classification.get("technique"):
            record.technique = classification["technique"]
        explicit_family = str(definition.get("data_family", "")).upper()
        family = explicit_family or str(classification.get("chart_family", "UNCLASSIFIED")).upper()
        record.metadata["chart_family_classification"] = classification
        record.metadata["axis_label_evidence"] = axis_label_evidence

        plot_bbox_pdf = definition.get("plot_bbox_pdf")
        if plot_bbox_pdf is None:
            plot_bbox_pdf = _plot_box_to_pdf(plot_box_pixels, crop_mapping)
        vector_indices = definition.get("vector_object_indices")
        axis_text_evidence = None
        native_axis_evidence = None
        ocr_axis_evidence = None
        native_payload = None
        x_axis_anchors = definition.get("x_axis_anchors", [])
        y_axis_anchors = definition.get("y_axis_anchors", [])
        explicit_y_side = definition.get("y_axis_side") or panel.get("y_axis_side")
        automatic_color_candidate = isinstance(
            definition.get("_auto_color_candidate"), dict
        )
        requested_y_side = str(
            explicit_y_side
            or (record.y_axis_side if not automatic_color_candidate else "UNASSIGNED")
            or "UNASSIGNED"
        ).upper()
        target_y_axis_side = str(panel.get("target_y_axis_side") or figure.get("target_y_axis_side") or "").upper()
        requested_side_before_profile = requested_y_side
        requested_y_side = _profile_preferred_y_side(
            requested_y_side, target_y_axis_side,
            bool(panel.get("y_left_label") or panel.get("y_left") or panel.get("y_left_anchors") or definition.get("y_left_anchors")),
            bool(panel.get("y_right_label") or panel.get("y_right") or panel.get("y_right_anchors") or definition.get("y_right_anchors")),
        )
        if (
            automatic_color_candidate and explicit_y_side is None
            and requested_side_before_profile == "UNASSIGNED"
            and requested_y_side == target_y_axis_side
            and target_y_axis_side in {"LEFT", "RIGHT"}
        ):
            record.metadata["profile_target_side_fallback"] = True
            record.metadata["target_y_axis_side"] = target_y_axis_side
        if requested_y_side not in {"LEFT", "RIGHT"}:
            requested_y_side = "UNASSIGNED"
        # An OCR axis title identifies a panel axis, not necessarily the Y axis
        # used by every automatically discovered color family. For dual-axis
        # plots, leave each automatic family unassigned until color evidence is
        # evaluated against both calibrated sides.
        if automatic_color_candidate and explicit_y_side is None:
            record.y_axis_side = "UNASSIGNED"
        y_axis_anchors_by_side = {"LEFT": [], "RIGHT": []}
        if len(y_axis_anchors) >= 2 and requested_y_side in y_axis_anchors_by_side:
            y_axis_anchors_by_side[requested_y_side] = list(y_axis_anchors)
        x_anchor_source = "MANUAL_OVERRIDE" if x_axis_anchors else None
        y_anchor_source = "MANUAL_OVERRIDE" if y_axis_anchors else None
        explicit_relative_signal = str(definition.get("y_signal_mode", "")).upper() in {
            "ARBITRARY_RELATIVE", "SERIES_RELATIVE_SIGNAL"
        }
        relative_signal = explicit_relative_signal or (
            family == "SPECTRUM" and len(y_axis_anchors) < 2
            and not any(len(values) >= 2 for values in y_axis_anchors_by_side.values())
        )

        if (native_page_path and native_page_path.is_file() and plot_bbox_pdf and crop_mapping
                and crop_mapping.get("coordinate_space", "PDF_PAGE_POINTS") == "PDF_PAGE_POINTS"
                and crop_mapping.get("page_rotation_degrees", 0) == 0):
            try:
                native_payload = _json_file(native_page_path)
                native_axis_evidence = extract_native_numeric_axis_anchors(
                    native_payload,
                    tuple(float(value) for value in plot_bbox_pdf),
                    crop_mapping,
                    expected_x_range=expected_x_range,
                    expected_y_range=expected_y_range,
                )
            except (OSError, KeyError, TypeError, ValueError):
                native_axis_evidence = None

        def use_y_axis_candidates(axis_candidates):
            nonlocal y_axis_anchors, requested_y_side
            if explicit_relative_signal or not axis_candidates:
                return
            for side, key in (("LEFT", "y_left_anchors"), ("RIGHT", "y_right_anchors")):
                values = axis_candidates.get(key, [])
                if len(values) >= 2 and len(y_axis_anchors_by_side[side]) < 2:
                    y_axis_anchors_by_side[side] = list(values)

            available = [
                side for side, values in y_axis_anchors_by_side.items()
                if len(values) >= 2
            ]
            requested_side_before_profile = requested_y_side
            requested_y_side = _profile_preferred_y_side(
                requested_y_side, target_y_axis_side,
                "LEFT" in available, "RIGHT" in available,
            )
            if (
                automatic_color_candidate and explicit_y_side is None
                and requested_side_before_profile == "UNASSIGNED"
                and requested_y_side == target_y_axis_side
                and set(available) == {"LEFT", "RIGHT"}
            ):
                record.metadata["profile_target_side_fallback"] = True
                record.metadata["target_y_axis_side"] = target_y_axis_side
            if len(y_axis_anchors) >= 2 and requested_y_side == "UNASSIGNED":
                return
            if requested_y_side in {"LEFT", "RIGHT"}:
                if len(y_axis_anchors_by_side[requested_y_side]) >= 2:
                    y_axis_anchors = y_axis_anchors_by_side[requested_y_side]
                    record.y_axis_side = requested_y_side
                else:
                    y_axis_anchors = []
            elif len(available) == 1:
                selected_side = available[0]
                y_axis_anchors = y_axis_anchors_by_side[selected_side]
                record.y_axis_side = selected_side
            elif len(available) == 2:
                y_axis_anchors = []
                record.y_axis_side = "UNASSIGNED"

        if native_axis_evidence:
            if len(x_axis_anchors) < 2 and len(native_axis_evidence["x_anchors"]) >= 2:
                x_axis_anchors = native_axis_evidence["x_anchors"]
                x_anchor_source = "PDF_NATIVE_TEXT"
            previous_y_state = tuple(len(values) for values in y_axis_anchors_by_side.values())
            use_y_axis_candidates(native_axis_evidence)
            current_y_state = tuple(len(values) for values in y_axis_anchors_by_side.values())
            if current_y_state != previous_y_state or len(y_axis_anchors) >= 2:
                y_anchor_source = "PDF_NATIVE_TEXT"
        if not explicit_relative_signal and family == "SPECTRUM":
            relative_signal = len(y_axis_anchors) < 2 and not any(
                len(values) >= 2 for values in y_axis_anchors_by_side.values()
            )

        if ocr_evidence and plot_box_pixels and (
            len(x_axis_anchors) < 2 or (not explicit_relative_signal and len(y_axis_anchors) < 2)
        ):
            ocr_axis_evidence = extract_numeric_axis_anchors(
                ocr_evidence,
                tuple(plot_box_pixels),
                expected_x_range=expected_x_range,
                expected_y_range=expected_y_range,
            )
            if len(x_axis_anchors) < 2 and len(ocr_axis_evidence["x_anchors"]) >= 2:
                x_axis_anchors = ocr_axis_evidence["x_anchors"]
                x_anchor_source = "OCR"
            previous_y_state = tuple(len(values) for values in y_axis_anchors_by_side.values())
            use_y_axis_candidates(ocr_axis_evidence)
            current_y_state = tuple(len(values) for values in y_axis_anchors_by_side.values())
            if current_y_state != previous_y_state or len(y_axis_anchors) >= 2:
                y_anchor_source = "OCR"
            if not explicit_relative_signal and family == "SPECTRUM":
                relative_signal = len(y_axis_anchors) < 2 and not any(
                    len(values) >= 2 for values in y_axis_anchors_by_side.values()
                )

        below_panel_x_axis_evidence = _extract_below_panel_x_axis_evidence(
            axis_ocr_evidence,
            plot_box_pixels,
            x_axis_anchors,
            expected_x_range=expected_x_range,
            expected_y_range=expected_y_range,
        )
        if (
            below_panel_x_axis_evidence
            and len(x_axis_anchors) < 2
            and len(below_panel_x_axis_evidence.get("x_anchors", [])) >= 2
        ):
            x_axis_anchors = below_panel_x_axis_evidence["x_anchors"]
            x_anchor_source = "OCR_BELOW_PANEL_FALLBACK"
            ocr_axis_evidence = dict(ocr_axis_evidence or {})
            ocr_axis_evidence["x_anchors"] = x_axis_anchors
            ocr_axis_evidence["below_panel_fallback"] = {
                "status": "APPLIED",
                "selected_count": len(x_axis_anchors),
                "diagnostics": (
                    below_panel_x_axis_evidence.get("diagnostics", {}).get("x", {})
                ),
            }

        if native_axis_evidence or ocr_axis_evidence:
            axis_text_evidence = {
                "native": native_axis_evidence,
                "ocr": ocr_axis_evidence,
                "source": (
                    "PDF_NATIVE_TEXT" if native_axis_evidence and (
                        native_axis_evidence["x_anchors"] or native_axis_evidence["y_left_anchors"]
                        or native_axis_evidence["y_right_anchors"]
                    ) else "OCR" if ocr_axis_evidence else "NONE"
                ),
                "provisional": True,
            }

        x_cal = None
        y_cal = None
        calibration_errors = {}
        y_axis_side_resolution = None
        axis_margin_rescue_info = {
            "axis_margin_strip_ocr_rescue": False,
            "attempted_axes": [],
            "new_tick_count": 0,
            "new_ticks_by_axis": {"x": 0, "y": 0},
            "status": "NOT_NEEDED",
        }
        try:
            x_cal = fit_linear_axis(
                "x", x_axis_anchors, record.x_unit or definition.get("x_unit")
            )
        except (ValueError, TypeError) as exc:
            calibration_errors["x"] = f"{type(exc).__name__}: {exc}"

        y_axis_calibrations = {}
        if relative_signal:
            try:
                if not plot_box_pixels:
                    raise ValueError("Relative signal requires a resolved plot box and panel image")
                _, by0, _, by1 = plot_box_pixels
                y_cal = AxisCalibration(
                    "y", None, -1.0 / (by1 - by0), by1 / (by1 - by0), [],
                    0.0, status="SERIES_RELATIVE_SIGNAL",
                )
            except (ValueError, TypeError, ImportError) as exc:
                calibration_errors["y"] = f"{type(exc).__name__}: {exc}"
        else:
            for side, anchors in y_axis_anchors_by_side.items():
                if len(anchors) < 2:
                    continue
                try:
                    y_axis_calibrations[side] = fit_linear_axis(
                        "y", anchors, record.y_unit or definition.get("y_unit")
                    )
                except (ValueError, TypeError) as exc:
                    calibration_errors[f"y_{side.lower()}"] = f"{type(exc).__name__}: {exc}"

            y_cal = None
            if len(y_axis_anchors) >= 2:
                try:
                    y_cal = fit_linear_axis(
                        "y", y_axis_anchors, record.y_unit or definition.get("y_unit")
                    )
                except (ValueError, TypeError) as exc:
                    calibration_errors["y"] = f"{type(exc).__name__}: {exc}"
            elif requested_y_side in {"LEFT", "RIGHT"}:
                y_cal = y_axis_calibrations.get(requested_y_side)
                if y_cal is None:
                    calibration_errors["y"] = f"REQUESTED_{requested_y_side}_Y_AXIS_NOT_CALIBRATED"
            elif len(y_axis_calibrations) == 1:
                selected_side, y_cal = next(iter(y_axis_calibrations.items()))
                record.y_axis_side = selected_side
            elif len(y_axis_calibrations) > 1:
                equivalent_side = _equivalent_dual_y_axis_side(
                    y_axis_calibrations, plot_box_pixels, axis_label_evidence
                )
                if equivalent_side == "LEFT":
                    y_cal = y_axis_calibrations[equivalent_side]
                    y_axis_anchors = y_axis_anchors_by_side[equivalent_side]
                    record.y_axis_side = equivalent_side
                    y_axis_side_resolution = (
                        "EQUIVALENT_DUAL_Y_COLLAPSED_TO_LEFT"
                    )
                    calibration_errors.pop("y", None)
                else:
                    calibration_errors["y"] = (
                        "AMBIGUOUS_DUAL_Y_AXIS_SERIES_ASSOCIATION"
                    )
            else:
                try:
                    y_cal = fit_linear_axis(
                        "y", y_axis_anchors, record.y_unit or definition.get("y_unit")
                    )
                except (ValueError, TypeError) as exc:
                    calibration_errors["y"] = f"{type(exc).__name__}: {exc}"



        # Retry only axes that failed numeric calibration. This is a narrow
        # plot-edge pass, not another full-panel OCR invocation.
        deficient_axes = []
        if x_cal is None:
            deficient_axes.append("x")
        if y_cal is None and not relative_signal and not explicit_relative_signal:
            deficient_axes.append("y")
        if ocr_enabled and image_path is not None and plot_box_pixels and deficient_axes:
            axis_margin_rescue_info = {
                "axis_margin_strip_ocr_rescue": True,
                "attempted_axes": list(deficient_axes),
                "new_tick_count": 0,
                "new_ticks_by_axis": {"x": 0, "y": 0},
                "status": "ATTEMPTED",
            }
            try:
                rescued_rows, strip_diagnostics = _run_axis_margin_strip_ocr(
                    image_path, tuple(plot_box_pixels), deficient_axes,
                )
                merged_ocr_rows = _merge_ocr_evidence_rows(ocr_evidence, rescued_rows)
                rescue_axis_evidence = extract_numeric_axis_anchors(
                    merged_ocr_rows,
                    tuple(plot_box_pixels),
                    expected_x_range=expected_x_range,
                    expected_y_range=expected_y_range,
                )
                base_x_anchors = list(x_axis_anchors or [])
                base_y_anchors = [
                    anchor for anchors in y_axis_anchors_by_side.values()
                    for anchor in anchors
                ]
                base_y_anchors.extend(list(y_axis_anchors or []))

                def _new_anchor_count(candidates, previous):
                    return sum(
                        1 for candidate in candidates
                        if not any(
                            abs(float(candidate.get("pixel", 0.0)) - float(old.get("pixel", 0.0))) <= 2.0
                            and abs(float(candidate.get("value", 0.0)) - float(old.get("value", 0.0))) <= 1e-6
                            for old in previous
                        )
                    )

                if "x" in deficient_axes:
                    rescue_x = rescue_axis_evidence.get("x_anchors", [])
                    axis_margin_rescue_info["new_ticks_by_axis"]["x"] = (
                        _new_anchor_count(rescue_x, base_x_anchors)
                    )
                    if len(rescue_x) >= 2:
                        x_axis_anchors = rescue_x
                        try:
                            x_cal = fit_linear_axis(
                                "x", x_axis_anchors, record.x_unit or definition.get("x_unit")
                            )
                            calibration_errors.pop("x", None)
                            x_anchor_source = "OCR_AXIS_MARGIN_STRIP"
                        except (ValueError, TypeError) as exc:
                            calibration_errors["x"] = f"{type(exc).__name__}: {exc}"

                if "y" in deficient_axes:
                    rescue_y = (
                        list(rescue_axis_evidence.get("y_left_anchors", []))
                        + list(rescue_axis_evidence.get("y_right_anchors", []))
                    )
                    axis_margin_rescue_info["new_ticks_by_axis"]["y"] = (
                        _new_anchor_count(rescue_y, base_y_anchors)
                    )
                    use_y_axis_candidates(rescue_axis_evidence)
                    y_axis_calibrations = {}
                    for side, anchors in y_axis_anchors_by_side.items():
                        if len(anchors) < 2:
                            continue
                        try:
                            y_axis_calibrations[side] = fit_linear_axis(
                                "y", anchors, record.y_unit or definition.get("y_unit")
                            )
                        except (ValueError, TypeError) as exc:
                            calibration_errors[f"y_{side.lower()}"] = (
                                f"{type(exc).__name__}: {exc}"
                            )
                    y_cal = None
                    if len(y_axis_anchors) >= 2:
                        try:
                            y_cal = fit_linear_axis(
                                "y", y_axis_anchors, record.y_unit or definition.get("y_unit")
                            )
                        except (ValueError, TypeError) as exc:
                            calibration_errors["y"] = f"{type(exc).__name__}: {exc}"
                    elif requested_y_side in {"LEFT", "RIGHT"}:
                        y_cal = y_axis_calibrations.get(requested_y_side)
                        if y_cal is None:
                            calibration_errors["y"] = (
                                f"REQUESTED_{requested_y_side}_Y_AXIS_NOT_CALIBRATED"
                            )
                    elif len(y_axis_calibrations) == 1:
                        selected_side, y_cal = next(iter(y_axis_calibrations.items()))
                        record.y_axis_side = selected_side
                        y_axis_anchors = y_axis_anchors_by_side[selected_side]
                    elif len(y_axis_calibrations) > 1:
                        equivalent_side = _equivalent_dual_y_axis_side(
                            y_axis_calibrations, plot_box_pixels, axis_label_evidence
                        )
                        if equivalent_side == "LEFT":
                            y_cal = y_axis_calibrations[equivalent_side]
                            y_axis_anchors = y_axis_anchors_by_side[equivalent_side]
                            record.y_axis_side = equivalent_side
                            y_axis_side_resolution = (
                                "EQUIVALENT_DUAL_Y_COLLAPSED_TO_LEFT"
                            )
                            calibration_errors.pop("y", None)
                        else:
                            calibration_errors["y"] = (
                                "AMBIGUOUS_DUAL_Y_AXIS_SERIES_ASSOCIATION"
                            )
                    if y_cal is not None:
                        y_anchor_source = "OCR_AXIS_MARGIN_STRIP"
                        calibration_errors.pop("y", None)

                axis_margin_rescue_info["new_tick_count"] = sum(
                    axis_margin_rescue_info["new_ticks_by_axis"].values()
                )
                axis_margin_rescue_info["strip_ocr_record_count"] = len(rescued_rows)
                axis_margin_rescue_info["strip_diagnostics"] = strip_diagnostics
                axis_margin_rescue_info["status"] = (
                    "CALIBRATION_RESCUED"
                    if any(
                        (axis == "x" and x_cal is not None)
                        or (axis == "y" and y_cal is not None)
                        for axis in deficient_axes
                    ) else "NO_CALIBRATION_RESCUE"
                )
                if isinstance(ocr_evidence, list):
                    ocr_evidence[:] = merged_ocr_rows
                ocr_axis_evidence = rescue_axis_evidence
                axis_text_evidence = {
                    "native": native_axis_evidence,
                    "ocr": ocr_axis_evidence,
                    "source": "OCR_AXIS_MARGIN_STRIP",
                    "provisional": True,
                }
            except Exception as exc:
                axis_margin_rescue_info["status"] = "FAILED"
                axis_margin_rescue_info["error_type"] = type(exc).__name__
                axis_margin_rescue_info["message"] = str(exc)[:500]

        figure_outer_margin_rescue_info = {
            "status": "NOT_NEEDED",
            "rescue_source": "FIGURE_OUTER_MARGIN_TICK_RESCUE",
            "attempted_axes": [],
            "record_count": 0,
        }
        outer_deficient_axes = []
        if x_cal is None:
            outer_deficient_axes.append("x")
        if not relative_signal and not explicit_relative_signal:
            y_left_declared = bool(
                (axis_label_evidence or {}).get("y_left_label")
                or panel.get("y_left_label") or panel.get("y_left")
                or definition.get("y_left_label") or definition.get("y_left")
            )
            y_right_declared = bool(
                (axis_label_evidence or {}).get("y_right_label")
                or panel.get("y_right_label") or panel.get("y_right")
                or definition.get("y_right_label") or definition.get("y_right")
            )
            missing_declared_side = (
                y_left_declared and len(y_axis_anchors_by_side.get("LEFT", [])) < 2
            ) or (
                y_right_declared and len(y_axis_anchors_by_side.get("RIGHT", [])) < 2
            )
            no_numeric_side = not any(
                _valid_calibration_dict(value) is not None
                for value in y_axis_calibrations.values()
            )
            if (y_cal is None and no_numeric_side) or missing_declared_side:
                outer_deficient_axes.append("y")
        if (
            ocr_enabled and figure_image_path is not None
            and figure_crop_bbox is not None and plot_box_pixels
            and outer_deficient_axes
        ):
            figure_outer_margin_rescue_info["status"] = "ATTEMPTED"
            figure_outer_margin_rescue_info["attempted_axes"] = list(outer_deficient_axes)
            try:
                outer_rows, outer_diagnostics = run_figure_outer_margin_tick_rescue(
                    figure_image_path, figure_crop_bbox, tuple(plot_box_pixels),
                    outer_deficient_axes, figure_sibling_plot_boxes,
                )
                outer_axis_evidence = extract_numeric_axis_anchors(
                    _merge_ocr_evidence_rows(ocr_evidence, outer_rows),
                    tuple(plot_box_pixels),
                    expected_x_range=expected_x_range,
                    expected_y_range=expected_y_range,
                ) if outer_rows else {}
                if "x" in outer_deficient_axes:
                    outer_x = outer_axis_evidence.get("x_anchors", [])
                    if len(outer_x) >= 2:
                        try:
                            x_cal = fit_linear_axis("x", outer_x, record.x_unit or definition.get("x_unit"))
                            x_axis_anchors = outer_x
                            x_anchor_source = "FIGURE_OUTER_MARGIN_TICK_RESCUE"
                            calibration_errors.pop("x", None)
                        except (ValueError, TypeError) as exc:
                            calibration_errors["x"] = f"{type(exc).__name__}: {exc}"
                if "y" in outer_deficient_axes:
                    use_y_axis_candidates(outer_axis_evidence)
                    y_axis_calibrations = {}
                    for side, anchors in y_axis_anchors_by_side.items():
                        if len(anchors) < 2:
                            continue
                        try:
                            y_axis_calibrations[side] = fit_linear_axis(
                                "y", anchors, record.y_unit or definition.get("y_unit")
                            )
                        except (ValueError, TypeError) as exc:
                            calibration_errors[f"y_{side.lower()}"] = f"{type(exc).__name__}: {exc}"
                    y_cal = None
                    if requested_y_side in {"LEFT", "RIGHT"}:
                        y_cal = y_axis_calibrations.get(requested_y_side)
                    elif len(y_axis_calibrations) == 1:
                        record.y_axis_side, y_cal = next(iter(y_axis_calibrations.items()))
                        y_axis_anchors = y_axis_anchors_by_side[record.y_axis_side]
                    elif len(y_axis_calibrations) > 1:
                        equivalent_side = _equivalent_dual_y_axis_side(
                            y_axis_calibrations, plot_box_pixels, axis_label_evidence
                        )
                        if equivalent_side == "LEFT":
                            y_cal = y_axis_calibrations["LEFT"]
                            y_axis_anchors = y_axis_anchors_by_side["LEFT"]
                            record.y_axis_side = "LEFT"
                            y_axis_side_resolution = "EQUIVALENT_DUAL_Y_COLLAPSED_TO_LEFT"
                    if y_cal is not None:
                        y_anchor_source = "FIGURE_OUTER_MARGIN_TICK_RESCUE"
                        calibration_errors.pop("y", None)
                if outer_rows and isinstance(ocr_evidence, list):
                    ocr_evidence[:] = _merge_ocr_evidence_rows(ocr_evidence, outer_rows)
                rescued = any(
                    (axis == "x" and x_cal is not None) or (axis == "y" and y_cal is not None)
                    for axis in outer_deficient_axes
                )
                figure_outer_margin_rescue_info.update(outer_diagnostics)
                figure_outer_margin_rescue_info["status"] = "CALIBRATION_RESCUED" if rescued else "NO_CALIBRATION_RESCUE"
                figure_outer_margin_rescue_info["rescue_source"] = "FIGURE_OUTER_MARGIN_TICK_RESCUE"
                if outer_axis_evidence:
                    ocr_axis_evidence = outer_axis_evidence
            except Exception as exc:
                figure_outer_margin_rescue_info.update({
                    "status": "FAILED", "error_type": type(exc).__name__,
                    "message": str(exc)[:240],
                })

        series_axis_assignment = {
            "status": (
                "RELATIVE_SIGNAL" if relative_signal else
                "ASSIGNED" if y_cal is not None and record.y_axis_side in {"LEFT", "RIGHT"} else
                "AMBIGUOUS_DUAL_Y_AXIS" if len(y_axis_calibrations) > 1 else
                "UNRESOLVED"
            ),
            "selected_side": record.y_axis_side if y_cal is not None else None,
            "available_sides": list(y_axis_calibrations),
            "reason": (
                "SERIES_TO_Y_AXIS_MAPPING_REQUIRED"
                if len(y_axis_calibrations) > 1 and y_cal is None else None
            ),
        }
        pixel_points = definition.get("pixel_points")
        color_rgb = definition.get("color_rgb")
        color_detection = None
        if definition.get("_auto_color_candidate"):
            candidate = definition["_auto_color_candidate"]
            is_achromatic_candidate = candidate.get("family_type") == "ACHROMATIC"
            color_detection = {
                "status": (
                    "UNIQUE_ACHROMATIC_FAMILY"
                    if is_achromatic_candidate else "UNIQUE_CHROMATIC_FAMILY"
                ),
                "family_type": "ACHROMATIC" if is_achromatic_candidate else "CHROMATIC",
                "color_rgb": list(candidate["color_rgb"]),
                "color_tolerance": int(candidate.get("color_tolerance", 24)),
                "color_match": candidate.get("color_match"),
                "source": (
                    "AUTOMATIC_ACHROMATIC_PIXEL_FAMILY_CANDIDATE"
                    if is_achromatic_candidate else "AUTOMATIC_HUE_COLOR_FAMILY_CANDIDATE"
                ),
                "candidate_evidence": candidate,
                "family_detection": definition.get("_auto_color_detection"),
                "candidate_inventory": definition.get("_auto_candidate_inventory"),
            }
        if (not color_rgb and image_path and plot_box_pixels
                and family not in {"NON_MONOTONIC", "NON_MONOTONIC_CURVE", "CV", "EIS"}):
            try:
                color_detection = detect_single_trace_color(image_path, plot_box_pixels)
                if color_detection.get("status") == "UNIQUE_CHROMATIC_FAMILY":
                    color_rgb = color_detection["color_rgb"]
            except OptionalDependencyError:
                color_detection = {"status": "UNAVAILABLE", "reason": "OPTIONAL_IMAGE_DEPENDENCY_MISSING"}
        y_axis_text_color_association = {"status": "NOT_EVALUATED"}
        trace_color_rgb = (
            color_detection.get("color_rgb") if isinstance(color_detection, dict)
            else color_rgb
        )
        if (
            y_cal is None
            and len(y_axis_calibrations) > 1
            and image_path is not None
            and isinstance(trace_color_rgb, (list, tuple))
            and len(trace_color_rgb) == 3
            and isinstance(axis_label_evidence, dict)
            and isinstance(axis_label_evidence.get("candidates"), dict)
        ):
            axis_ocr_rows = ocr_axis_evidence if isinstance(ocr_axis_evidence, dict) else {}
            side_matches = []
            side_color_evidence = {}
            try:
                axis_spine_detection = detect_colored_y_axis_spines(
                    image_path, tuple(plot_box_pixels)
                )
            except OptionalDependencyError:
                axis_spine_detection = {
                    "status": "UNAVAILABLE",
                    "reason": "OPTIONAL_IMAGE_DEPENDENCY_MISSING",
                    "sides": {},
                }
            curve_color_match = (
                color_detection.get("color_match")
                if isinstance(color_detection, dict) else None
            )
            curve_hue = (
                float(curve_color_match["hue_center_degrees"])
                if isinstance(curve_color_match, dict)
                and curve_color_match.get("space") == "HSV_HUE_FAMILY"
                and curve_color_match.get("hue_center_degrees") is not None
                else None
            )
            for side, evidence_key, label_key in (
                ("LEFT", "y_left_evidence", "y_left"),
                ("RIGHT", "y_right_evidence", "y_right"),
            ):
                tick_ink = estimate_ocr_text_ink_color(
                    image_path, axis_ocr_rows.get(evidence_key, [])
                )
                label_rows = (
                    axis_label_evidence.get("candidates", {}).get(label_key, [])
                    if isinstance(axis_label_evidence, dict) else []
                )
                title_ink = estimate_ocr_text_ink_color(
                    image_path, label_rows[:1], minimum_colored_labels=1
                ) if label_rows else {
                    "status": "NO_AXIS_TITLE_COLOR_EVIDENCE",
                    "colored_label_count": 0,
                }
                spine_evidence = (
                    axis_spine_detection.get("sides", {}).get(side, {})
                    if isinstance(axis_spine_detection, dict) else {}
                )
                spine_ink = {
                    "status": (
                        "CHROMATIC_TEXT_COLOR_DETECTED"
                        if spine_evidence.get("status") == "CHROMATIC_Y_AXIS_SPINE_DETECTED"
                        else spine_evidence.get("status", "NO_AXIS_SPINE_COLOR_EVIDENCE")
                    ),
                    "color_rgb": spine_evidence.get("color_rgb"),
                    "hue_degrees": spine_evidence.get("hue_center_degrees"),
                    "hue_purity": spine_evidence.get("hue_purity"),
                    "vertical_row_coverage": spine_evidence.get("vertical_row_coverage"),
                    "longest_vertical_run_fraction": spine_evidence.get(
                        "longest_vertical_run_fraction"
                    ),
                    "chromatic_pixel_count": spine_evidence.get("chromatic_pixel_count", 0),
                }
                candidate_inks = []
                for source_name, ink in (
                    ("NUMERIC_TICK_LABELS", tick_ink),
                    ("AXIS_TITLE", title_ink),
                    ("AXIS_SPINE", spine_ink),
                ):
                    if (
                        ink.get("status") == "CHROMATIC_TEXT_COLOR_DETECTED"
                        and isinstance(ink.get("color_rgb"), (list, tuple))
                        and len(ink["color_rgb"]) == 3
                    ):
                        candidate_inks.append({"source": source_name, **ink})

                def ink_distance(ink):
                    if curve_hue is not None and ink.get("hue_degrees") is not None:
                        return abs(
                            (float(ink["hue_degrees"]) - curve_hue + 180.0) % 360.0 - 180.0
                        ), "HUE_DEGREES"
                    return math.sqrt(sum(
                        (float(trace_color_rgb[index]) - float(ink["color_rgb"][index])) ** 2
                        for index in range(3)
                    )), "RGB_DISTANCE"

                distances = [
                    (ink_distance(ink)[0], ink, ink_distance(ink)[1])
                    for ink in candidate_inks
                ]
                conflicting_sources = (
                    len(distances) > 1
                    and any(
                        abs(
                            (float(first[1]["hue_degrees"]) -
                             float(second[1]["hue_degrees"]) + 180.0) % 360.0 - 180.0
                        ) > 16.0
                        for index, first in enumerate(distances)
                        for second in distances[index + 1:]
                        if first[1].get("hue_degrees") is not None
                        and second[1].get("hue_degrees") is not None
                    )
                )
                matching = [
                    item for item in distances
                    if item[0] <= (14.0 if item[2] == "HUE_DEGREES" else 68.0)
                ]
                side_color_evidence[side] = {
                    "tick_labels": tick_ink,
                    "axis_title": title_ink,
                    "axis_spine": spine_evidence,
                    "candidate_inks": candidate_inks,
                    "conflicting_color_sources": conflicting_sources,
                }
                if not conflicting_sources and matching:
                    selected_ink = min(matching, key=lambda item: item[0])
                    side_matches.append((
                        side, selected_ink[0], selected_ink[1], selected_ink[2]
                    ))

            y_axis_text_color_association = {
                "status": "MATCHED" if len(side_matches) == 1 else
                          "AMBIGUOUS" if len(side_matches) > 1 else "NO_UNIQUE_MATCH",
                "curve_color_rgb": [int(value) for value in trace_color_rgb],
                "curve_hue_degrees": curve_hue,
                "side_color_evidence": side_color_evidence,
                "side_match_distances": {
                    side: round(distance, 3)
                    for side, distance, _, _ in side_matches
                },
                "axis_spine_detection": axis_spine_detection,
                "matching_rule": "UNIQUE_CURVE_TO_CHROMATIC_Y_AXIS_TEXT_OR_SPINE_COLOR",
            }
            if len(side_matches) == 1:
                selected_side, distance, selected_ink, distance_kind = side_matches[0]
                y_cal = y_axis_calibrations[selected_side]
                y_axis_anchors = y_axis_anchors_by_side[selected_side]
                record.y_axis_side = selected_side
                y_axis_text_color_association["status"] = "MATCHED"
                y_axis_text_color_association["selected_side"] = selected_side
                calibration_errors.pop("y", None)
            elif not side_matches and automatic_color_candidate and len(y_axis_calibrations) == 2:
                # Some dual-axis figures color only one Y axis. If exactly two
                # independently detected hue families exist and exactly one
                # family is uniquely tied to one chromatic axis, the other hue
                # family may be assigned to the sole remaining axis by
                # exclusion. This is recorded as provisional evidence, never
                # treated as an explicit user-side assignment.
                family_detection = (
                    definition.get("_auto_color_detection")
                    or (color_detection.get("family_detection")
                        if isinstance(color_detection, dict) else None)
                )
                family_candidates = (
                    family_detection.get("families", [])
                    if isinstance(family_detection, dict) else []
                )
                if len(family_candidates) == 2 and curve_hue is not None:
                    sibling_hues = [
                        float(item["color_match"]["hue_center_degrees"])
                        for item in family_candidates
                        if isinstance(item.get("color_match"), dict)
                        and item["color_match"].get("hue_center_degrees") is not None
                        and abs(
                            (float(item["color_match"]["hue_center_degrees"])
                             - curve_hue + 180.0) % 360.0 - 180.0
                        ) > 2.0
                    ]
                    if len(sibling_hues) == 1:
                        sibling_matches = []
                        for side, evidence in side_color_evidence.items():
                            for ink in evidence.get("candidate_inks", []):
                                ink_hue = ink.get("hue_degrees")
                                if ink_hue is None:
                                    continue
                                distance = abs(
                                    (float(ink_hue) - sibling_hues[0] + 180.0) % 360.0 - 180.0
                                )
                                if distance <= 14.0:
                                    sibling_matches.append(side)
                                    break
                        sibling_sides = sorted(set(sibling_matches))
                        if len(sibling_sides) == 1:
                            sibling_side = sibling_sides[0]
                            residual_side = next(
                                side for side in ("LEFT", "RIGHT")
                                if side != sibling_side
                            )
                            sibling_evidence = side_color_evidence.get(sibling_side, {})
                            residual_evidence = side_color_evidence.get(residual_side, {})
                            sibling_has_spine = (
                                sibling_evidence.get("axis_spine", {}).get("status")
                                == "CHROMATIC_Y_AXIS_SPINE_DETECTED"
                            )
                            residual_has_color = bool(
                                residual_evidence.get("candidate_inks")
                            )
                            if (
                                sibling_has_spine
                                and not residual_has_color
                                and not sibling_evidence.get("conflicting_color_sources")
                                and not residual_evidence.get("conflicting_color_sources")
                            ):
                                y_cal = y_axis_calibrations[residual_side]
                                y_axis_anchors = y_axis_anchors_by_side[residual_side]
                                record.y_axis_side = residual_side
                                y_axis_text_color_association = {
                                    **y_axis_text_color_association,
                                    "status": "ASSIGNED_BY_DUAL_AXIS_EXCLUSION",
                                    "selected_side": residual_side,
                                    "sibling_color_hue_degrees": sibling_hues[0],
                                    "sibling_selected_side": sibling_side,
                                    "assignment_basis": (
                                        "TWO_HUE_FAMILIES_ONE_CHROMATIC_Y_AXIS_SPINE"
                                    ),
                                }
                                calibration_errors.pop("y", None)
            association_status = y_axis_text_color_association.get("status")
            if association_status == "MATCHED":
                selected_side = y_axis_text_color_association["selected_side"]
                selected_match = next(
                    item for item in side_matches if item[0] == selected_side
                )
                distance, selected_ink, distance_kind = selected_match[1:]
                series_axis_assignment = {
                    "status": "COLOR_MATCHED_TO_Y_AXIS_TEXT",
                    "selected_side": selected_side,
                    "available_sides": list(y_axis_calibrations),
                    "reason": None,
                    "evidence": {
                        "curve_color_rgb": [int(value) for value in trace_color_rgb],
                        "axis_color_evidence_rgb": selected_ink["color_rgb"],
                        "axis_color_evidence_source": selected_ink["source"],
                        # Preserve prior text-specific keys without
                        # mislabelling an axis spine as text.
                        "axis_text_color_rgb": (
                            selected_ink["color_rgb"]
                            if selected_ink["source"] != "AXIS_SPINE" else None
                        ),
                        "axis_text_evidence_source": (
                            selected_ink["source"]
                            if selected_ink["source"] != "AXIS_SPINE" else None
                        ),
                        "distance_kind": distance_kind,
                        "color_distance": round(distance, 3),
                    },
                }
            elif association_status == "ASSIGNED_BY_DUAL_AXIS_EXCLUSION":
                series_axis_assignment = {
                    "status": "ASSIGNED_BY_DUAL_AXIS_EXCLUSION",
                    "selected_side": y_axis_text_color_association["selected_side"],
                    "available_sides": list(y_axis_calibrations),
                    "reason": None,
                    "evidence": y_axis_text_color_association,
                }
            else:
                series_axis_assignment = {
                    "status": "AMBIGUOUS_DUAL_Y_AXIS",
                    "selected_side": None,
                    "available_sides": list(y_axis_calibrations),
                    "reason": "SERIES_TO_Y_AXIS_MAPPING_REQUIRED",
                    "evidence": y_axis_text_color_association,
                }

        plot_box_source = (
            "AUTO_PLOT_FRAME" if plot_detection and plot_detection.get("status") == "PROVISIONAL_PLOT_BOX"
            else "UPSTREAM_PANEL_GEOMETRY" if panel.get("plot_box") is not None
            else "MANUAL_OVERRIDE" if definition.get("plot_box") is not None else "UNRESOLVED"
        )
        manual_monotonic_override = (
            bool(definition.get("color_rgb"))
            and not definition.get("_auto_color_candidate")
            and isinstance(definition.get("x_axis_anchors"), list)
            and len(definition.get("x_axis_anchors", [])) >= 2
            and isinstance(definition.get("y_axis_anchors"), list)
            and len(definition.get("y_axis_anchors", [])) >= 2
        )
        trace_specification = generate_trace_specification(
            image_path, plot_box_pixels, color_detection, x_cal, y_cal, family,
            record.x_label or x_axis_label_text,
            allow_unlabelled_manual_override=manual_monotonic_override,
            allow_geometry_only=True,
        ) if image_path else {"status": "NEEDS_REVIEW", "reason": "SOURCE_IMAGE_UNAVAILABLE"}
        if definition.get("_auto_color_candidate"):
            trace_specification["automatic_color_family_candidate"] = definition["_auto_color_candidate"]
            trace_specification["automatic_color_family_detection"] = definition.get("_auto_color_detection")
        trace_specification["series_axis_assignment"] = series_axis_assignment
        trace_specification["y_axis_text_color_association"] = y_axis_text_color_association
        trace_specification["input_provenance"] = {
            "plot_box": plot_box_source,
            "x_axis_anchors": x_anchor_source or "UNRESOLVED",
            "y_axis_anchors": y_anchor_source or "UNRESOLVED",
            "color": "AUTOMATIC_COLOR_DETECTOR" if color_detection else "UNRESOLVED",
            "ocr": "OCR_EVIDENCE_PRESENT" if ocr_evidence else "NO_OCR_EVIDENCE",
        }
        if any(value == "MANUAL_OVERRIDE" for value in trace_specification["input_provenance"].values()):
            trace_specification["input_provenance"]["automation_status"] = "CONTAINS_MANUAL_OVERRIDE"
        elif trace_specification.get("status") == "READY":
            trace_specification["input_provenance"]["automation_status"] = (
                "FULLY_AUTOMATIC" if (
                    trace_specification["specification"].get("numeric_mapping_status")
                    == "CALIBRATED_NUMERIC"
                    and trace_specification["specification"].get("specification_type")
                    != "PLOT_REGION_GEOMETRY_ONLY"
                ) else "FULLY_AUTOMATIC_GEOMETRY_ONLY"
            )
        else:
            trace_specification["input_provenance"]["automation_status"] = "NOT_READY"
        vector_selection = None
        vector_requested = bool(vector_indices) or (
            bool(plot_bbox_pdf) and not pixel_points
        )
        if (vector_requested and native_page_path and native_page_path.is_file() and plot_bbox_pdf
                and crop_mapping and crop_mapping.get("page_rotation_degrees", 0) == 0):
            try:
                if native_payload is None:
                    native_payload = _json_file(native_page_path)
                selected_paths, vector_selection = choose_vector_paths(
                    native_payload, tuple(float(value) for value in plot_bbox_pdf),
                    [int(value) for value in vector_indices] if vector_indices else None,
                )
                if selected_paths and len(selected_paths) == 1:
                    vector_candidate = selected_paths[0]
                    if trace_specification.get("status") != "READY":
                        trace_specification = generate_vector_geometry_trace_specification(
                            tuple(float(value) for value in plot_bbox_pdf),
                            vector_candidate,
                            source_pdf_sha256=source_pdf_sha256,
                            x_calibration=x_cal,
                            y_calibration=y_cal,
                        )
                        has_manual_axis_override = any(
                            value == "MANUAL_OVERRIDE"
                            for value in (x_anchor_source, y_anchor_source)
                        )
                        numeric_mapping_status = trace_specification.get(
                            "specification", {}
                        ).get("numeric_mapping_status")
                        if has_manual_axis_override:
                            vector_automation_status = "CONTAINS_MANUAL_OVERRIDE"
                        elif numeric_mapping_status == "CALIBRATED_NUMERIC":
                            vector_automation_status = "FULLY_AUTOMATIC"
                        else:
                            vector_automation_status = "FULLY_AUTOMATIC_GEOMETRY_ONLY"
                        trace_specification["input_provenance"] = {
                            "native_vector": vector_candidate.point_provenance,
                            "x_axis_anchors": x_anchor_source or "UNRESOLVED",
                            "y_axis_anchors": y_anchor_source or "UNRESOLVED",
                            "ocr": "OCR_EVIDENCE_PRESENT" if ocr_evidence else "NO_OCR_EVIDENCE",
                            "automation_status": vector_automation_status,
                        }
                    clean_points = pdf_points_to_crop_pixels(
                        vector_candidate.points_pdf,
                        crop_left_pdf=float(crop_mapping["crop_left_pdf"]),
                        crop_top_pdf=float(crop_mapping["crop_top_pdf"]),
                        render_scale=float(crop_mapping["render_scale"]),
                    )
                    geometry_only_trace = (
                        trace_specification.get("specification", {}).get("specification_type")
                        == "PLOT_REGION_GEOMETRY_ONLY"
                    )
                    if geometry_only_trace:
                        record.y_axis_side = "UNASSIGNED"
                        series_axis_assignment = {
                            "status": "UNRESOLVED",
                            "selected_side": None,
                            "available_sides": list(y_axis_calibrations),
                            "reason": "TRACE_IDENTITY_NOT_ESTABLISHED",
                        }
                    record.points = [
                        SeriesPoint(
                            point_index=point_index,
                            x=map_pixel(x_cal, point[0]) if x_cal and not geometry_only_trace else None,
                            y=map_pixel(y_cal, point[1]) if y_cal and not geometry_only_trace else None,
                            pixel_x=float(point[0]), pixel_y=float(point[1]),
                        )
                        for point_index, point in enumerate(clean_points)
                    ]
                    record.extraction_method = (
                        "PDFIUM_NATIVE_VECTOR_BEZIER_SAMPLED"
                        if vector_candidate.point_provenance == "VECTOR_BEZIER_SAMPLED"
                        else "PDFIUM_NATIVE_VECTOR_POLYLINE"
                    )
                    record.extraction_status = (
                        "EXTRACTED_PROVISIONAL"
                        if x_cal and y_cal and len(record.points) >= 2 and not geometry_only_trace
                        else "GEOMETRY_ONLY_NEEDS_REVIEW"
                    )
                    record.metadata = {
                        "path_order": "PRESERVED",
                        "data_family": family,
                        "chart_family_classification": classification,
                        "vector_object_index": vector_candidate.object_index,
                        "vector_subpath_index": vector_candidate.subpath_index,
                        "vector_bbox_pdf": list(vector_candidate.bbox_pdf),
                        "vector_point_provenance": vector_candidate.point_provenance,
                        "vector_stroke_rgba": vector_candidate.stroke_rgba,
                        "vector_stroke_width_pdf": vector_candidate.stroke_width_pdf,
                        "vector_dash_pattern_pdf": (
                            list(vector_candidate.dash_pattern_pdf)
                            if vector_candidate.dash_pattern_pdf is not None else None
                        ),
                        "vector_dash_phase_pdf": vector_candidate.dash_phase_pdf,
                        "vector_selection": vector_selection,
                        "trace_specification": trace_specification,
                        "plot_detection": plot_detection,
                        "color_detection": color_detection,
                        "axis_text_evidence": axis_text_evidence,
                        "crop_mapping": crop_mapping,
                        "x_calibration": (
                            calibration_to_dict(x_cal) if x_cal else None
                        ),
                        "y_calibration": (
                            calibration_to_dict(y_cal) if y_cal else None
                        ),
                        "axis_calibration_evidence_available": {
                            "x": x_cal is not None, "y": y_cal is not None,
                        },
                        "y_axis_calibrations": {
                            side: calibration_to_dict(calibration)
                            for side, calibration in y_axis_calibrations.items()
                        },
                        "series_axis_assignment": series_axis_assignment,
                        "y_axis_text_color_association": y_axis_text_color_association,
                        "calibration_errors": calibration_errors,
                    }
                else:
                    record.metadata = {
                        "reason": "VECTOR_PATH_CANDIDATES_REQUIRE_REVIEW",
                        "vector_selection": vector_selection,
                        "trace_specification": trace_specification,
                        "plot_detection": plot_detection,
                        "data_family": family,
                        "chart_family_classification": classification,
                        "x_calibration": calibration_to_dict(x_cal) if x_cal else None,
                        "y_calibration": calibration_to_dict(y_cal) if y_cal else None,
                        "y_axis_calibrations": {
                            side: calibration_to_dict(calibration)
                            for side, calibration in y_axis_calibrations.items()
                        },
                        "series_axis_assignment": series_axis_assignment,
                        "y_axis_text_color_association": y_axis_text_color_association,
                        "calibration_errors": calibration_errors,
                    }
            except (OSError, KeyError, TypeError, ValueError) as exc:
                record.metadata = {
                    "reason": "VECTOR_PATH_SELECTION_ERROR",
                    "detail": f"{type(exc).__name__}: {exc}",
                    "data_family": family,
                    "chart_family_classification": classification,
                }
            if record.points:
                record.qc_status = "PROVISIONAL_UNCALIBRATED"
                record.review_state = "NEEDS_REVIEW"
                _attach_standardization_request(record, definition)
                results.append(record)
                continue
            if vector_selection and vector_selection.get("status") == "NEEDS_REVIEW":
                if vector_indices or not color_rgb:
                    _attach_standardization_request(record, definition)
                    results.append(record)
                    continue
                record.metadata["vector_fallback"] = "UNIQUE_RASTER_COLOR_FAMILY_AVAILABLE"
        elif vector_requested and (vector_indices or not color_rgb):
            record.metadata = {
                "reason": "VECTOR_PATH_MAPPING_UNAVAILABLE",
                "note": "Vector extraction requires an unrotated PDF page, explicit plot_bbox_pdf, crop geometry, and PDFium native path evidence.",
                "vector_object_indices": vector_indices,
                "plot_bbox_pdf": plot_bbox_pdf,
                "chart_family_classification": classification,
                "plot_detection": plot_detection,
                "calibration_errors": calibration_errors,
            }
            _attach_standardization_request(record, definition)
            results.append(record)
            continue
        record.metadata.setdefault("trace_specification", trace_specification)
        record.metadata.setdefault("axis_label_evidence", axis_label_evidence)
        if isinstance(pixel_points, list) and len(pixel_points) >= 2:
            clean_points = [(float(p[0]), float(p[1])) for p in pixel_points
                            if isinstance(p, (list, tuple)) and len(p) == 2]
            record.points = [
                SeriesPoint(
                    point_index=point_index,
                    x=map_pixel(x_cal, point[0]) if x_cal else None,
                    y=map_pixel(y_cal, point[1]) if y_cal else None,
                    pixel_x=float(point[0]), pixel_y=float(point[1]),
                )
                for point_index, point in enumerate(clean_points)
            ]
            record.extraction_method = "EXPLICIT_ORDERED_PIXEL_POLYLINE"
            record.extraction_status = (
                "EXTRACTED_PROVISIONAL" if x_cal and y_cal and len(record.points) >= 2
                else "GEOMETRY_ONLY_NEEDS_REVIEW"
            )
            record.metadata = {"path_order": "PRESERVED", "data_family": family,
                               "chart_family_classification": classification,
                               "plot_detection": plot_detection, "color_detection": color_detection,
                               "axis_text_evidence": axis_text_evidence,
                               "x_calibration": calibration_to_dict(x_cal) if x_cal else None,
                               "y_calibration": calibration_to_dict(y_cal) if y_cal else None,
                        "y_axis_calibrations": {
                            side: calibration_to_dict(calibration)
                            for side, calibration in y_axis_calibrations.items()
                        },
                        "series_axis_assignment": series_axis_assignment,
                        "y_axis_text_color_association": y_axis_text_color_association,
                               "calibration_errors": calibration_errors}
        elif (
            image_path
            and trace_specification.get("status") == "READY"
            and trace_specification.get("specification", {}).get("specification_type")
            != "PLOT_REGION_GEOMETRY_ONLY"
        ):
            specification = trace_specification["specification"]
            branch_index = definition.get("_auto_trace_branch_index")
            branch_count = definition.get("_auto_trace_branch_count")
            record.points, qc = trace_monotonic_color(
                str(image_path), tuple(int(v) for v in specification["color_rgb"]),
                int(specification["color_tolerance"]),
                x_cal, y_cal,
                plot_box=tuple(specification["plot_box_pixels"]),
                color_match=specification.get("color_match"),
                branch_index=int(branch_index) if branch_index is not None else None,
                branch_count=int(branch_count) if branch_count is not None else None,
                preserve_partial_fragments=bool(
                    definition.get("_auto_preserve_partial_fragments", False)
                ),
                associate_full_span_fragments=bool(
                    definition.get("_auto_associate_full_span_fragments", False)
                ),
            )
            if definition.get("_auto_trace_branch_detection"):
                qc["branch_detection"] = definition["_auto_trace_branch_detection"]
            record.extraction_method = qc.get("method", "RASTER_COLOR")
            if record.points and (
                qc.get("review_required")
                or qc.get("status") == "EXTRACTED_PROVISIONAL_NEEDS_REVIEW"
            ):
                record.extraction_status = "EXTRACTED_PROVISIONAL_NEEDS_REVIEW"
                record.qc_status = qc.get("qc_status", "NEEDS_REVIEW_PARTIAL_PATH")
                record.review_state = "NEEDS_REVIEW"
            else:
                record.extraction_status = (
                    "EXTRACTED_PROVISIONAL" if record.points and x_cal and y_cal
                    else "GEOMETRY_ONLY_NEEDS_REVIEW" if record.points else "NEEDS_REVIEW"
                )
            record.metadata = {"x_calibration": calibration_to_dict(x_cal) if x_cal else None,
                               "y_calibration": calibration_to_dict(y_cal) if y_cal else None,
                        "y_axis_calibrations": {
                            side: calibration_to_dict(calibration)
                            for side, calibration in y_axis_calibrations.items()
                        },
                        "series_axis_assignment": series_axis_assignment,
                        "y_axis_text_color_association": y_axis_text_color_association,
                               "calibration_errors": calibration_errors,
                               "raster_qc": qc, "axis_text_evidence": axis_text_evidence,
                               "vector_selection": vector_selection,
                               "vector_fallback": (
                                   "UNIQUE_RASTER_COLOR_FAMILY_AVAILABLE"
                                   if vector_selection and vector_selection.get("status") == "NEEDS_REVIEW"
                                   and color_rgb else None
                               ),
                               "plot_detection": plot_detection, "color_detection": color_detection,
                               "chart_family_classification": classification,
                               "axis_label_evidence": axis_label_evidence,
                               "trace_specification": trace_specification,
                               "crop_mapping": crop_mapping,
                               "plot_box_pixels": list(plot_box_pixels) if plot_box_pixels else None,
                               "y_signal_mode": "SERIES_RELATIVE_SIGNAL" if relative_signal else "CALIBRATED_NUMERIC"}
        elif (
            trace_specification.get("status") == "READY"
            and trace_specification.get("specification", {}).get("specification_type")
            == "PLOT_REGION_GEOMETRY_ONLY"
        ):
            record.extraction_method = "PLOT_REGION_GEOMETRY_ONLY"
            record.extraction_status = "GEOMETRY_ONLY_NEEDS_REVIEW"
            record.qc_status = "PROVISIONAL_UNCALIBRATED"
            record.review_state = "NEEDS_REVIEW"
            record.metadata = {
                "reason": "GEOMETRY_ONLY_SPECIFICATION_NO_TRACE_IDENTITY",
                "trace_specification": trace_specification,
                "color_detection": color_detection,
                "vector_selection": vector_selection,
                "chart_family_classification": classification,
                "plot_detection": plot_detection,
                "plot_box_pixels": list(plot_box_pixels) if plot_box_pixels else None,
                "x_calibration": calibration_to_dict(x_cal) if x_cal else None,
                "y_calibration": calibration_to_dict(y_cal) if y_cal else None,
                "y_axis_calibrations": {
                    side: calibration_to_dict(calibration)
                    for side, calibration in y_axis_calibrations.items()
                },
                "axis_calibration_evidence_available": {
                    "x": x_cal is not None, "y": y_cal is not None,
                },
                "calibration_errors": calibration_errors,
                "axis_label_evidence": axis_label_evidence,
                "axis_calibration_status": {
                    "x": "EVIDENCE_AVAILABLE_NOT_APPLIED" if x_cal else "UNRESOLVED",
                    "y": "EVIDENCE_AVAILABLE_NOT_APPLIED" if y_cal else "UNRESOLVED",
                },
            }
        else:
            record.metadata = {
                "reason": "NO_SUPPORTED_TRACE_SPECIFICATION",
                "note": "Automatic tracing requires supported monotonic X-axis semantics, a resolved plot region, and a separable chromatic family. Numeric axis mapping is recorded separately and may remain unresolved.",
                "trace_specification": trace_specification,
                "data_family": family,
                "plot_detection": plot_detection,
                "color_detection": color_detection,
                "chart_family_classification": classification,
                "axis_label_evidence": axis_label_evidence,
                "color_detection": color_detection,
                "trace_specification": trace_specification,
                "crop_mapping": crop_mapping,
                "plot_box_pixels": list(plot_box_pixels) if plot_box_pixels else None,
                "x_calibration": calibration_to_dict(x_cal) if x_cal else None,
                "y_calibration": calibration_to_dict(y_cal) if y_cal else None,
                        "y_axis_calibrations": {
                            side: calibration_to_dict(calibration)
                            for side, calibration in y_axis_calibrations.items()
                        },
                        "series_axis_assignment": series_axis_assignment,
                        "y_axis_text_color_association": y_axis_text_color_association,
                "calibration_errors": calibration_errors,
            }
        if not isinstance(record.metadata, dict):
            record.metadata = {}
        if y_axis_side_resolution:
            record.metadata["y_axis_side_resolution"] = y_axis_side_resolution
        record.metadata["axis_margin_strip_ocr_rescue"] = bool(
            axis_margin_rescue_info.get("axis_margin_strip_ocr_rescue")
        )
        record.metadata["axis_margin_strip_ocr_rescue_new_tick_count"] = int(
            axis_margin_rescue_info.get("new_tick_count", 0)
        )
        record.metadata["axis_margin_strip_ocr_rescue_diagnostics"] = axis_margin_rescue_info
        record.metadata["figure_outer_margin_tick_rescue"] = figure_outer_margin_rescue_info
        if record.points:
            raster_qc = record.metadata.get("raster_qc", {})
            if (
                raster_qc.get("review_required")
                or raster_qc.get("status") == "EXTRACTED_PROVISIONAL_NEEDS_REVIEW"
            ):
                # Never downgrade an explicitly partial raster trace to a
                # successful/provisional-unreviewed state in the pipeline tail.
                record.extraction_status = "EXTRACTED_PROVISIONAL_NEEDS_REVIEW"
                record.qc_status = raster_qc.get(
                    "qc_status", "NEEDS_REVIEW_PARTIAL_PATH"
                )
                record.review_state = "NEEDS_REVIEW"
            else:
                record.qc_status = "PROVISIONAL_UNCALIBRATED"
                record.review_state = "NEEDS_REVIEW"
        _attach_standardization_request(record, definition)
        results.append(record)

    if (
        image_path is not None
        and resolved_plot_box_pixels is not None
        and _profile_allows_continuous_trace(task_profile)
        and _panel_needs_v5_multitrack(results)
    ):
        multitrack_records = _v5_multitrack_series_records(
            image_path=image_path,
            plot_box_pixels=resolved_plot_box_pixels,
            paper_id=paper_id,
            figure_id=figure_id,
            panel_id=panel_id,
            panel=panel,
            figure=figure,
            records=results,
            ocr_evidence=ocr_evidence,
            evidence=evidence,
            classification=(
                results[0].metadata.get("chart_family_classification")
                if results and isinstance(results[0].metadata, dict) else None
            ),
            task_profile=task_profile,
        )
        if multitrack_records:
            # Geometry-only placeholders carry no curve identity or points; the
            # V5 hypotheses supersede them. Original track statuses are kept on
            # every produced record and remain review-only.
            results = multitrack_records
    return results


def _directory_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for directory, _, filenames in __import__("os").walk(path):
        for name in filenames:
            try:
                total += (Path(directory) / name).stat().st_size
            except OSError:
                continue
    return total


def _paper_disk_usage(paper_output: Path) -> dict[str, int]:
    evidence_bytes = _directory_size(paper_output / "evidence")
    context_bytes = _directory_size(paper_output / "context")
    return {
        "evidence_bytes": evidence_bytes,
        "context_index_bytes": context_bytes,
        "budgeted_storage_bytes": evidence_bytes + context_bytes,
        "paper_output_bytes": _directory_size(paper_output),
    }


def _within_paper_disk_budget(
    paper_output: Path, budget_mb: int, context_index_bytes: int,
    additional_bytes: int = 0,
) -> bool:
    if budget_mb <= 0:
        return True
    evidence_bytes = _directory_size(paper_output / "evidence")
    projected_bytes = (
        evidence_bytes + max(0, context_index_bytes) + max(0, int(additional_bytes))
    )
    return projected_bytes < budget_mb * 1024 * 1024


def _crop_local_image(source_path: Path, bbox: Any, output_path: Path) -> Path | None:
    try:
        from PIL import Image
    except ImportError:
        return source_path
    with Image.open(source_path) as image:
        coords = _normalize_bbox(bbox, image.width, image.height)
        if not coords:
            return source_path
        crop = image.crop(coords)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        crop.save(output_path, format="PNG")
        crop.close()
    return output_path


def _looks_like_si_pdf(value: str | Path) -> bool:
    path = Path(str(value).replace("\\", "/"))
    name = path.stem.casefold().replace(" ", "_")
    parts = {part.casefold() for part in path.parts}
    if parts.intersection({"si", "supplement", "supplementary", "supporting_information"}):
        return True
    return (
        name in {"si", "esi", "supplement", "supplementary", "supporting_information"}
        or name.startswith(("si_", "si-", "esi_", "esi-", "supplement_", "supplement-",
                            "supplementary_", "supplementary-", "supporting_information_",
                            "supporting_information-"))
    )



def _profile_source_uses_si_pdf(source_figure: dict) -> bool:
    """Recognize supplementary figure/document metadata independently of its file name."""
    figure_id = str(source_figure.get("figure_id") or source_figure.get("id") or "").strip().upper()
    if figure_id.startswith("SI_"):
        return True
    values = []
    for key in ("document_role", "source_document", "source_doc_type", "doc_type"):
        value = source_figure.get(key)
        if isinstance(value, dict):
            values.extend(value.get(name) for name in ("role", "document_role", "doc_type", "type", "path", "name"))
        elif value not in (None, ""):
            values.append(value)
    for value in values:
        text = str(value).strip().casefold().replace("_", " ").replace("-", " ")
        if text in {"si", "supplement", "supplementary", "supplementary information", "supporting information"} or "supplement" in text or text.endswith("/si.pdf") or text.endswith("\\si.pdf") or text.startswith("si "):
            return True
        try:
            if _looks_like_si_pdf(value):
                return True
        except (TypeError, ValueError):
            pass
    return False


def _resolve_layout_pdf_sources(
    paper_dir: Path,
    input_root: Path,
    snapshot: PaperSnapshot,
    figures: list[dict],
) -> tuple[Path | None, list[Path]]:
    """Find a hash-checked Main PDF and associated SI PDFs without trusting file order."""
    root = input_root.resolve()
    indexed: dict[Path, tuple[str, str | None]] = {}
    for artifact in snapshot.artifacts:
        if not str(artifact.path).lower().endswith(".pdf"):
            continue
        raw = Path(artifact.path)
        candidates = (raw,) if raw.is_absolute() else (root / raw,)
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                resolved.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                continue
            if not resolved.is_file():
                continue
            try:
                actual_hash = sha256_file(resolved)
            except OSError:
                continue
            expected = str(artifact.sha256 or "").strip().lower()
            if expected and actual_hash != expected:
                continue
            indexed[resolved] = (str(artifact.role), expected or actual_hash)

    main_candidates = [
        path for path, (role, _) in indexed.items()
        if role == "main_pdf" and not _looks_like_si_pdf(path)
    ]
    si_candidates = [
        path for path, (role, _) in indexed.items()
        if role == "si_pdf" or _looks_like_si_pdf(path)
    ]

    external_main = snapshot.resolved_main_pdf
    if external_main is not None:
        try:
            external_main = external_main.resolve()
            if external_main.is_file() and not _looks_like_si_pdf(external_main):
                if external_main not in main_candidates:
                    main_candidates.append(external_main)
        except OSError:
            external_main = None

    if not main_candidates:
        located = locate_pdf(paper_dir, input_root, snapshot)
        if located is not None and not _looks_like_si_pdf(located):
            main_candidates.append(located.resolve())

    if main_candidates:
        def main_priority(path: Path) -> tuple[int, str]:
            stem = path.stem.casefold()
            preferred = ("main", "manuscript", "article", "fulltext", "full_text", "paper")
            rank = next((index for index, token in enumerate(preferred) if token in stem), len(preferred))
            return rank, path.as_posix().casefold()
        main_path = sorted(set(main_candidates), key=main_priority)[0]
    else:
        main_path = None

    for path in indexed:
        if path != main_path and path not in si_candidates:
            # A package with multiple PDFs normally has one Main document and
            # supplementary documents; unknown secondary PDFs are retained as SI candidates.
            if main_path is not None:
                si_candidates.append(path)

    for figure in figures:
        if not isinstance(figure, dict):
            continue
        if str(figure.get("doc_type") or "MAIN").upper() not in {"SI", "SUPPLEMENT", "SUPPLEMENTARY"}:
            continue
        associated = _resolve_si_pdf_path(
            paper_dir, input_root, figure, snapshot, main_path,
        )
        if associated is not None:
            si_candidates.append(associated.resolve())

    # A zero-SI-figure inventory may still carry a document-level SI reference.
    # Inspect only indexed metadata already inside the paper package.
    explicit_si_fields = (
        "si_pdf_path", "supplementary_pdf_path", "supplement_pdf_path",
    )
    for artifact in snapshot.artifacts:
        if artifact.role not in {"figure_inventory", "evidence_index"}:
            continue
        candidate = _safe_local_file(
            paper_dir, _paper_relative_artifact(artifact.path, snapshot.source_dir),
        )
        if candidate is None:
            continue
        try:
            payload = _json_file(candidate)
        except (OSError, ValueError):
            continue
        references = []
        if isinstance(payload, dict):
            references.extend(payload.get(field) for field in explicit_si_fields)
            documents = payload.get("source_documents")
            if isinstance(documents, list):
                references.extend(
                    item for item in documents
                    if isinstance(item, dict)
                    and str(item.get("source_role") or item.get("role") or "").casefold()
                    in {"si_pdf", "supplement", "supplementary"}
                )
        for reference in references:
            associated = _resolve_si_pdf_path(
                paper_dir, input_root, {"si_pdf_path": reference},
                snapshot, main_path,
            )
            if associated is not None:
                si_candidates.append(associated.resolve())

    si_paths = []
    for path in sorted(set(si_candidates), key=lambda item: item.as_posix().casefold()):
        if path == main_path or not path.is_file():
            continue
        try:
            path.resolve().relative_to(root)
        except ValueError:
            # An explicit SI reference outside the input package is not opened.
            continue
        si_paths.append(path.resolve())
    return main_path, si_paths


def _layout_temp_image_path(
    figure: dict,
    layout_temp_root: Path | None,
) -> Path | None:
    raw = figure.get("_layout_image_source")
    if not isinstance(raw, str) or not raw or layout_temp_root is None:
        return None
    try:
        candidate = Path(raw).resolve()
        candidate.relative_to(layout_temp_root.resolve())
        if not candidate.is_file():
            return None
        expected = str(figure.get("image_asset_sha256") or "").strip().lower()
        if expected and sha256_file(candidate) != expected:
            return None
        return candidate
    except (OSError, RuntimeError, ValueError):
        return None


def _source_figure_image_path(
    paper_dir: Path,
    figure: dict,
    layout_temp_root: Path | None,
) -> Path | None:
    return (
        _layout_temp_image_path(figure, layout_temp_root)
        or _safe_local_file(paper_dir, str(figure.get("image_path") or ""))
    )


def _source_figure_image_is_valid(
    paper_dir: Path,
    figure: dict,
    layout_temp_root: Path | None = None,
) -> bool:
    status = figure.get("image_asset_status")
    valid_statuses = {
        None, "LOCAL_PATH_VERIFIED", "LOCAL_PATH_HASH_VERIFIED",
        "VERIFIED", "PDF_LAYOUT_TEMP_ASSET", "OUTPUT_EVIDENCE_ASSET",
    }
    if status not in valid_statuses:
        return False
    if status == "PDF_LAYOUT_TEMP_ASSET" and layout_temp_root is None:
        return False
    image = _source_figure_image_path(paper_dir, figure, layout_temp_root)
    if image is None:
        return False
    expected = str(figure.get("image_asset_sha256") or "").strip().lower()
    if expected:
        try:
            return sha256_file(image) == expected
        except OSError:
            return False
    # A locally tracked image is accepted only after the manifest adapter has
    # upgraded its status to LOCAL_PATH_HASH_VERIFIED.
    return status in {"PDF_LAYOUT_TEMP_ASSET", "OUTPUT_EVIDENCE_ASSET", "VERIFIED"}


def _layout_bbox_iou(first: Any, second: Any) -> float:
    try:
        ax0, ay0, ax1, ay1 = (float(value) for value in first)
        bx0, by0, bx1, by1 = (float(value) for value in second)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if ax1 <= ax0 or ay1 <= ay0 or bx1 <= bx0 or by1 <= by0:
        return 0.0
    intersection = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(
        0.0, min(ay1, by1) - max(ay0, by0)
    )
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - intersection
    return intersection / union if union > 0 else 0.0


def _layout_records_with_temp_sources(
    inventory: dict[str, Any],
    layout_temp_root: Path,
    input_root: Path,
    si_pdfs: list[Path],
) -> list[dict[str, Any]]:
    media_by_figure = {
        str(item.get("figure_id")): item
        for item in inventory.get("media_assets", [])
        if isinstance(item, dict) and item.get("figure_id")
    }
    records = []
    for raw in inventory.get("figures", []):
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        image_relative = item.get("image_path")
        if not isinstance(image_relative, str) or not image_relative:
            continue
        relative = Path(image_relative)
        if relative.is_absolute() or ".." in relative.parts:
            continue
        image_path = (layout_temp_root / relative).resolve()
        try:
            image_path.relative_to(layout_temp_root.resolve())
        except ValueError:
            continue
        asset = media_by_figure.get(str(item.get("figure_id") or ""))
        if not image_path.is_file() or not isinstance(asset, dict):
            continue
        expected_hash = str(asset.get("sha256") or "").strip().lower()
        if not expected_hash:
            continue
        try:
            if sha256_file(image_path) != expected_hash:
                continue
        except OSError:
            continue
        item.update({
            "_layout_image_source": str(image_path),
            "image_asset_status": "PDF_LAYOUT_TEMP_ASSET",
            "image_asset_sha256": expected_hash,
            "image_asset_id": asset.get("asset_id"),
            "layout_backend": asset.get("extraction_method") or inventory.get("backend"),
            "media_asset_metadata": {
                key: asset.get(key)
                for key in (
                    "asset_id", "bbox", "page_number", "extraction_method",
                    "coordinate_space", "bbox_coordinate_space", "has_vector_drawings",
                )
                if asset.get(key) is not None
            },
        })
        if str(item.get("doc_type") or "").upper() in {"SI", "SUPPLEMENT", "SUPPLEMENTARY"}:
            match = re.match(r"SI_(\d+)_", str(item.get("figure_id") or ""))
            if match:
                index = int(match.group(1)) - 1
                if 0 <= index < len(si_pdfs):
                    try:
                        item["si_pdf_path"] = si_pdfs[index].resolve().relative_to(
                            input_root.resolve()
                        ).as_posix()
                    except ValueError:
                        continue
        records.append(item)
    return records


def _si_figure_reference_tokens(figure: dict) -> set[str]:
    """Extract generic SI/Figure numbering tokens without relying on subject matter."""
    tokens: set[str] = set()
    texts = (
        figure.get("caption"),
        figure.get("title"),
        figure.get("figure_id"),
        figure.get("id"),
    )

    def add_token(prefix: str, number_text: str) -> None:
        parts = re.findall(r"\d+", number_text)
        if parts:
            tokens.add(prefix + ".".join(str(int(part)) for part in parts))

    for raw_text in texts:
        value = str(raw_text or "")
        for match in re.finditer(
            r"(?i)(?<![A-Z0-9])S\s*0*(\d+(?:[.-]\d+)*)", value
        ):
            add_token("S", match.group(1))
        for match in re.finditer(
            r"(?i)(?<![A-Z0-9])SI[_ -]?0*(\d+)(?=$|[_ -])", value
        ):
            add_token("S", match.group(1))
        for match in re.finditer(
            r"(?i)(?<![A-Z0-9])fig(?:ure)?\.?\s*(S?\s*0*\d+(?:[.-]\d+)*)",
            value,
        ):
            number_text = match.group(1).strip()
            prefix = "S" if number_text[:1].casefold() == "s" else "F"
            add_token(prefix, number_text)
    return tokens


def _layout_figure_top_edge(figure: dict) -> float:
    for key in ("bbox", "bounding_box", "bbox_pdf_pt"):
        bbox = figure.get(key)
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            continue
        try:
            return float(bbox[1])
        except (TypeError, ValueError, OverflowError):
            continue
    return float("inf")


def _merge_layout_si_figures(
    paper_dir: Path,
    existing_figures: list[dict],
    extracted_si_figures: list[dict],
    layout_temp_root: Path,
) -> list[dict]:
    """Fill missing SI image assets using same-page evidence and conservative 1:1 pairing."""
    merged = [dict(item) for item in existing_figures if isinstance(item, dict)]
    used_existing: set[int] = set()
    matched_candidates: set[int] = set()

    def is_si(figure: dict) -> bool:
        return str(figure.get("doc_type") or "MAIN").upper() in {
            "SI", "SUPPLEMENT", "SUPPLEMENTARY",
        }

    def page_key(figure: dict) -> str | None:
        value = figure.get("page") or figure.get("page_number")
        return str(value) if value is not None else None

    def attach(existing_index: int, candidate: dict) -> None:
        current = merged[existing_index]
        used_existing.add(existing_index)
        if not _source_figure_image_is_valid(paper_dir, current, layout_temp_root):
            for key in (
                "image_path", "saved_crop", "image_asset_status",
                "image_asset_sha256", "image_asset_id", "media_asset_metadata",
                "_layout_image_source", "layout_backend", "si_pdf_path",
            ):
                if candidate.get(key) is not None:
                    current[key] = candidate[key]
        # Upstream identifiers and complete captions remain authoritative.
        if not (current.get("caption") or current.get("title")) and candidate.get("caption"):
            current["caption"] = candidate["caption"]

    # Priority 1: coordinate overlap or normalized caption equality.
    for candidate_index, candidate in enumerate(extracted_si_figures):
        candidate_page = page_key(candidate)
        caption = " ".join(str(candidate.get("caption") or "").split()).casefold()
        ranked: list[tuple[float, int]] = []
        for existing_index, current in enumerate(merged):
            if existing_index in used_existing or not is_si(current):
                continue
            if page_key(current) != candidate_page:
                continue
            overlap = _layout_bbox_iou(
                current.get("bbox") or current.get("bounding_box") or current.get("bbox_pdf_pt"),
                candidate.get("bbox") or candidate.get("bounding_box") or candidate.get("bbox_pdf_pt"),
            )
            current_caption = " ".join(
                str(current.get("caption") or current.get("title") or "").split()
            ).casefold()
            if overlap >= 0.10 or (caption and caption == current_caption):
                ranked.append((
                    overlap + (0.25 if caption and caption == current_caption else 0.0),
                    existing_index,
                ))
        match_index = max(ranked, default=(0.0, -1))[1]
        if match_index >= 0:
            attach(match_index, candidate)
            matched_candidates.add(candidate_index)

    # Priority 2: a generic, same-page S-number or Fig/Figure-number match.
    for candidate_index, candidate in enumerate(extracted_si_figures):
        if candidate_index in matched_candidates:
            continue
        candidate_tokens = _si_figure_reference_tokens(candidate)
        if not candidate_tokens:
            continue
        candidate_page = page_key(candidate)
        ranked_matches: list[tuple[int, int]] = []
        for existing_index, current in enumerate(merged):
            if existing_index in used_existing or not is_si(current):
                continue
            if page_key(current) != candidate_page:
                continue
            shared = candidate_tokens & _si_figure_reference_tokens(current)
            if shared:
                ranked_matches.append((len(shared), existing_index))
        if ranked_matches:
            best_score = max(score for score, _index in ranked_matches)
            best_indices = [
                index for score, index in ranked_matches if score == best_score
            ]
            if len(best_indices) == 1:
                attach(best_indices[0], candidate)
                matched_candidates.add(candidate_index)

    # Priority 3: only when each remaining same-page upstream image gap has
    # exactly one layout counterpart per item, pair in top-edge reading order.
    remaining_pages = {
        page_key(candidate)
        for index, candidate in enumerate(extracted_si_figures)
        if index not in matched_candidates and page_key(candidate) is not None
    }
    for candidate_page in remaining_pages:
        candidate_indices = [
            index for index, candidate in enumerate(extracted_si_figures)
            if index not in matched_candidates and page_key(candidate) == candidate_page
        ]
        existing_indices = [
            index for index, current in enumerate(merged)
            if index not in used_existing
            and is_si(current)
            and page_key(current) == candidate_page
            and not _source_figure_image_is_valid(paper_dir, current, layout_temp_root)
        ]
        if len(candidate_indices) != len(existing_indices):
            continue
        candidate_indices.sort(
            key=lambda index: _layout_figure_top_edge(extracted_si_figures[index])
        )
        existing_indices.sort(
            key=lambda index: _layout_figure_top_edge(merged[index])
        )
        for existing_index, candidate_index in zip(existing_indices, candidate_indices):
            attach(existing_index, extracted_si_figures[candidate_index])
            matched_candidates.add(candidate_index)

    for candidate_index, candidate in enumerate(extracted_si_figures):
        if candidate_index not in matched_candidates:
            merged.append(dict(candidate))
    return merged

def _create_pdf_layout_backend(name: str, dpi: int):
    from .pdf_layout_adapter import DocLayoutYoloPyMuPdfBackend, DoclingBackend

    if name not in {"auto", "yolo", "docling"}:
        raise ValueError("layout backend must be none, auto, yolo, or docling")
    if name in {"auto", "yolo"}:
        yolo = DocLayoutYoloPyMuPdfBackend(dpi=dpi)
        if name == "yolo":
            return yolo
        try:
            yolo._load_dependencies()
            return yolo
        except RuntimeError:
            docling = DoclingBackend(dpi=dpi)
            docling._load_dependencies()
            return docling
    return DoclingBackend(dpi=dpi)


def _extract_optional_pdf_layout(
    paper_dir: Path,
    input_root: Path,
    snapshot: PaperSnapshot,
    existing_figures: list[dict],
    backend_name: str,
    dpi: int,
) -> tuple[list[dict], Path | None, tempfile.TemporaryDirectory | None, Path | None, list[Path], str | None]:
    """Extract raw Main+SI PDFs or just incomplete SI figures into an isolated temp directory."""
    if backend_name == "none":
        return existing_figures, None, None, None, [], None
    main_pdf, si_pdfs = _resolve_layout_pdf_sources(
        paper_dir, input_root, snapshot, existing_figures,
    )
    si_figures = [
        item for item in existing_figures
        if isinstance(item, dict)
        and str(item.get("doc_type") or "MAIN").upper() in {"SI", "SUPPLEMENT", "SUPPLEMENTARY"}
    ]
    raw_inventory_mode = not existing_figures and main_pdf is not None
    missing_si_assets = bool(si_pdfs) and (
        not si_figures
        or any(not _source_figure_image_is_valid(paper_dir, figure) for figure in si_figures)
    )
    if not raw_inventory_mode and not missing_si_assets:
        return existing_figures, None, None, main_pdf, si_pdfs, None
    temp_owner = tempfile.TemporaryDirectory(prefix="sfd-pdf-layout-")
    temp_root = Path(temp_owner.name).resolve()
    try:
        if raw_inventory_mode:
            from .adapter import build_raw_pdf_inventory
            if main_pdf is None:
                return existing_figures, None, None, None, si_pdfs, None
            inventory = build_raw_pdf_inventory(
                main_pdf=main_pdf,
                si_pdfs=si_pdfs,
                output_dir=temp_root,
                backend=backend_name,
                dpi=dpi,
            )
            generated = _layout_records_with_temp_sources(
                inventory, temp_root, input_root, si_pdfs,
            )
            snapshot.missing_roles = [
                role for role in snapshot.missing_roles if role != "figure_inventory"
            ]
            snapshot.warnings.append("PDF_LAYOUT_RAW_MAIN_SI_INVENTORY_CREATED")
            return generated, temp_root / "figure_inventory.json", temp_owner, main_pdf, si_pdfs, str(inventory.get("backend") or backend_name)

        # Existing package: only SI documents enter the optional layout engine.
        selected = _create_pdf_layout_backend(backend_name, dpi)
        from .pdf_layout_adapter import _record_to_inventory_item, _sha256_file
        records = []
        for index, path in enumerate(si_pdfs, start=1):
            records.extend(selected.extract_pdf(path, "si_pdf", index, temp_root))
        figures = [_record_to_inventory_item(record) for record in records]
        assets = []
        for index, (record, figure) in enumerate(zip(records, figures), start=1):
            image_path = (temp_root / record.image_path).resolve()
            image_path.relative_to(temp_root)
            assets.append({
                "asset_id": f"PDF_LAYOUT_ASSET_{index:05d}",
                "asset_type": "figure",
                "doc_type": "SI",
                "relative_path": record.image_path,
                "sha256": _sha256_file(image_path),
                "extraction_method": record.backend_name,
                "page_number": record.page_number,
                "bbox": list(record.bbox_pdf_pt),
                "figure_id": record.figure_id,
            })
        inventory = {"backend": getattr(selected, "name", type(selected).__name__),
                     "figures": figures, "media_assets": assets}
        inventory_path = temp_root / "figure_inventory.json"
        inventory_path.write_text(
            json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        generated = _layout_records_with_temp_sources(
            inventory, temp_root, input_root, si_pdfs,
        )
        merged = _merge_layout_si_figures(
            paper_dir, existing_figures, generated, temp_root,
        )
        snapshot.warnings.append("PDF_LAYOUT_SI_ASSETS_SUPPLEMENTED")
        return merged, inventory_path, temp_owner, main_pdf, si_pdfs, str(inventory.get("backend") or backend_name)
    except Exception:
        temp_owner.cleanup()
        raise


def _excerpt_context_for_pending_slots(
    text: str,
    pending_slots: list[dict],
    *,
    max_chars: int = 6000,
) -> str:
    """Select exact source-text windows relevant to unresolved Profile slots."""
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text

    keywords: list[str] = []
    patterns: list[Any] = []
    for slot in pending_slots:
        if not isinstance(slot, dict):
            continue
        raw_keywords = slot.get("keywords", [])
        if isinstance(raw_keywords, str):
            raw_keywords = [raw_keywords]
        if isinstance(raw_keywords, (list, tuple, set)):
            keywords.extend(
                value.strip() for value in raw_keywords
                if isinstance(value, str) and value.strip()
            )
        slot_name = slot.get("slot_name")
        if isinstance(slot_name, str) and slot_name.strip():
            separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", slot_name)
            keywords.extend(re.findall(r"[^\W_]+", separated, flags=re.UNICODE))
        for pattern_key in ("unit_patterns", "patterns"):
            raw_patterns = slot.get(pattern_key, [])
            if isinstance(raw_patterns, str):
                raw_patterns = [raw_patterns]
            if isinstance(raw_patterns, (list, tuple)):
                for pattern in raw_patterns:
                    if not isinstance(pattern, str) or not pattern:
                        continue
                    try:
                        patterns.append(re.compile(pattern, re.IGNORECASE))
                    except re.error:
                        continue

    hits: list[tuple[int, int]] = []
    seen_keywords: set[str] = set()
    for keyword in keywords:
        normalized = keyword.casefold()
        if normalized in seen_keywords:
            continue
        seen_keywords.add(normalized)
        try:
            hits.extend(
                (match.start(), match.end())
                for match in re.finditer(re.escape(keyword), text, flags=re.IGNORECASE)
            )
        except re.error:
            continue
    for pattern in patterns:
        hits.extend(
            (match.start(), match.end())
            for match in pattern.finditer(text)
            if match.end() > match.start()
        )

    windows: list[tuple[int, int]] = []
    for start, end in hits:
        paragraph_start = text.rfind("\n\n", 0, start)
        paragraph_start = 0 if paragraph_start < 0 else paragraph_start + 2
        paragraph_end = text.find("\n\n", end)
        paragraph_end = len(text) if paragraph_end < 0 else paragraph_end
        if paragraph_end - paragraph_start <= 900:
            window = (paragraph_start, paragraph_end)
        else:
            window = (max(0, start - 300), min(len(text), end + 300))
        windows.append(window)

    windows.sort()
    merged: list[tuple[int, int]] = []
    for start, end in windows:
        if (
            merged
            and start <= merged[-1][1]
            and max(merged[-1][1], end) - merged[-1][0] <= max_chars
        ):
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    separator = "\n...\n"
    excerpts: list[str] = []
    used = 0
    for start, end in merged:
        piece = text[start:end]
        cost = len(piece) + (len(separator) if excerpts else 0)
        if used + cost <= max_chars:
            excerpts.append(piece)
            used += cost

    if excerpts:
        return separator.join(excerpts)
    if max_chars <= len(separator):
        return text[:max_chars]
    first_chars = (max_chars - len(separator)) // 2
    last_chars = max_chars - len(separator) - first_chars
    return text[:first_chars] + separator + text[-last_chars:]


def _semantic_condition_blocks(contexts: dict[str, Any]) -> list[dict[str, str]]:
    blocks = []
    for key, scope in (("PAPER", "PAPER"), ("FIGURE", "FIGURE"),
                       ("PANEL", "PANEL"), ("PANEL_OCR", "PANEL"),
                       ("SERIES", "SERIES")):
        value = contexts.get(key)
        raw_text = str(value or "")
        text = raw_text if key == "PAPER" else raw_text.strip()
        if text.strip():
            blocks.append({"scope": scope, "text": text})
    return blocks


def _semantic_usage_metadata(provider: Any) -> dict[str, Any] | None:
    """Return sanitized, machine-reported OpenCode usage for artifact metadata."""
    last_usage = getattr(provider, "last_usage", None)
    if not isinstance(last_usage, dict):
        last_usage = {}
    calls = int(getattr(provider, "usage_calls", 0))
    totals = getattr(provider, "usage_totals", None)
    if not last_usage and not (isinstance(totals, dict) and totals) and calls <= 0:
        return None
    result: dict[str, Any] = {"provider": "opencode-cli", "calls": calls}
    if last_usage:
        result["last_call"] = dict(last_usage)
    if isinstance(totals, dict) and totals:
        result["totals"] = {**totals, "calls": calls}
    elif calls > 0:
        result["totals"] = {"calls": calls}
    return result


def _should_assess_semantic_figure(
    task_profile: Any,
    figure_profile_match: Any,
    *,
    image_available: bool,
) -> bool:
    """Gate figure-level VLM calls behind deterministic Profile and asset checks."""
    if not isinstance(task_profile, dict) or not image_available:
        return False
    match = figure_profile_match if isinstance(figure_profile_match, dict) else {}
    if match.get("status") == "MATCHED":
        return False
    if match.get("reason") == "EXCLUDED_BY_PROFILE_PATTERN":
        return False
    return True


def _has_figure_ocr_text(value: Any) -> bool:
    """Return whether nested OCR evidence contains any non-empty text."""
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        for key in ("text", "txt", "label", "value"):
            if _has_figure_ocr_text(value.get(key)):
                return True
        return any(_has_figure_ocr_text(nested) for nested in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_figure_ocr_text(item) for item in value)
    return False


def _has_figure_text_evidence(source_figure: dict) -> bool:
    """Prioritize figures with captions or pre-existing OCR text, without domain rules."""
    caption = source_figure.get("caption") or source_figure.get("title")
    if isinstance(caption, str) and caption.strip():
        return True
    return any(
        _has_figure_ocr_text(value)
        for key, value in source_figure.items()
        if isinstance(key, str)
        and ("ocr" in key.casefold() or key.casefold() in {"panels", "panel_sources"})
    )



def _profile_vector_pdf_path(paper_dir: Path, input_root: Path, snapshot: PaperSnapshot, source_figure: dict, main_pdf_path: Path | None = None) -> Path | None:
    """Resolve a figure's role-specific PDF without ever substituting Main for SI."""
    if _profile_source_uses_si_pdf(source_figure):
        try:
            return _resolve_si_pdf_path(paper_dir, input_root, source_figure, snapshot, main_pdf_path)
        except Exception:
            return None
    candidates = [main_pdf_path, snapshot.resolved_main_pdf]
    if not any(candidate is not None for candidate in candidates):
        try:
            candidates.append(locate_pdf(paper_dir, input_root, snapshot))
        except Exception:
            pass
    for candidate in candidates:
        if candidate is None:
            continue
        try:
            resolved = Path(candidate).resolve()
            if resolved.is_file() and not _looks_like_si_pdf(resolved):
                return resolved
        except (OSError, RuntimeError, TypeError, ValueError):
            continue
    return None


def _profile_vector_axis_hints(pdf_path: Path | None, source_figure: dict, scan_cache: dict[Path, dict]) -> tuple[dict[str, list[str]], bool]:
    """Read one page from a per-paper cached PDF scan; all invalid input fails closed."""
    import math
    if pdf_path is None:
        return {}, False
    page_value = source_figure.get("page") or source_figure.get("page_number")
    try:
        if isinstance(page_value, bool):
            return {}, False
        page_number = int(page_value)
        if page_number < 1 or float(page_value) != page_number:
            return {}, False
        resolved_pdf = Path(pdf_path).resolve()
        if not resolved_pdf.is_file():
            return {}, False
        if resolved_pdf not in scan_cache:
            from .vector_axis_scan import scan_pdf_vector_axes_by_page
            try:
                scan_cache[resolved_pdf] = scan_pdf_vector_axes_by_page(resolved_pdf)
            except Exception:
                scan_cache[resolved_pdf] = {}
        page_result = scan_cache[resolved_pdf].get(page_number)
        if not isinstance(page_result, dict):
            return {}, False
        hints: dict[str, list[str]] = {}
        raw_bbox = source_figure.get("bbox") or source_figure.get("bounding_box")
        bbox = None
        try:
            values = tuple(float(value) for value in raw_bbox)
            if len(values) == 4 and all(math.isfinite(value) for value in values) and values[2] > values[0] and values[3] > values[1]:
                bbox = values
        except (TypeError, ValueError, OverflowError):
            bbox = None
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            expanded = (x0 - 24.0, y0 - 24.0, x1 + 24.0, y1 + 24.0)
            width = x1 - x0
            left, right = [], []
            for line in page_result.get("all_lines", []):
                if not isinstance(line, dict):
                    continue
                try:
                    line_bbox = tuple(float(value) for value in line.get("bbox", ()))
                    if len(line_bbox) != 4 or not all(math.isfinite(value) for value in line_bbox):
                        continue
                    center_x = (line_bbox[0] + line_bbox[2]) / 2.0
                    center_y = (line_bbox[1] + line_bbox[3]) / 2.0
                except (TypeError, ValueError, OverflowError):
                    continue
                if not (expanded[0] <= center_x <= expanded[2] and expanded[1] <= center_y <= expanded[3]):
                    continue
                label = str(line.get("text") or "").strip()
                if not label:
                    continue
                if center_x <= x0 + 0.45 * width:
                    left.append(label)
                elif center_x >= x0 + 0.55 * width:
                    right.append(label)
            if left:
                hints["vector_y_left"] = left
            if right:
                hints["vector_y_right"] = right
        else:
            for side in ("left", "right"):
                values = page_result.get(f"y_{side}")
                if isinstance(values, str):
                    values = [values]
                if isinstance(values, (list, tuple)):
                    labels = [str(value).strip() for value in values if str(value).strip()]
                    if labels:
                        hints[f"vector_y_{side}"] = labels
        return hints, True
    except (OSError, RuntimeError, TypeError, ValueError, OverflowError):
        return {}, False


def _profile_preferred_y_side(requested_y_side: str, target_y_axis_side: str, has_left_y_axis: bool, has_right_y_axis: bool) -> str:
    """Route only genuinely dual-sided, otherwise-unassigned panels to the target side."""
    requested = str(requested_y_side or "UNASSIGNED").upper()
    target = str(target_y_axis_side or "").upper()
    if requested == "UNASSIGNED" and target in {"LEFT", "RIGHT"} and has_left_y_axis and has_right_y_axis:
        return target
    return requested


def _profile_sided_y_texts(
    ocr_evidence: list[dict],
    image_width: int | float | None,
    plot_box: Any = None,
) -> dict[str, list[str]] | None:
    """Split OCR rows by side while requiring their centers inside the plot box."""
    try:
        width = float(image_width)
        if not math.isfinite(width) or width <= 0:
            return None
        if plot_box is None:
            plot_y_limits = None
        else:
            plot_values = tuple(float(value) for value in plot_box)
            if (
                len(plot_values) != 4
                or not all(math.isfinite(value) for value in plot_values)
                or plot_values[2] <= plot_values[0]
                or plot_values[3] <= plot_values[1]
            ):
                return None
            plot_y_limits = (plot_values[1], plot_values[3])
    except (TypeError, ValueError, OverflowError):
        return None
    sided = {"LEFT": [], "RIGHT": []}
    for row in ocr_evidence:
        if not isinstance(row, dict):
            continue
        raw_bbox = row.get("bbox")
        try:
            if isinstance(raw_bbox, dict):
                if all(key in raw_bbox for key in ("x0", "y0", "x1", "y1")):
                    x0, y0, x1, y1 = (
                        float(raw_bbox["x0"]), float(raw_bbox["y0"]),
                        float(raw_bbox["x1"]), float(raw_bbox["y1"]),
                    )
                elif all(key in raw_bbox for key in ("left", "top", "right", "bottom")):
                    x0, y0, x1, y1 = (
                        float(raw_bbox["left"]), float(raw_bbox["top"]),
                        float(raw_bbox["right"]), float(raw_bbox["bottom"]),
                    )
                else:
                    continue
            else:
                values = tuple(float(value) for value in raw_bbox)
                if len(values) != 4:
                    continue
                x0, y0, x1, y1 = values
            if (
                not all(math.isfinite(value) for value in (x0, y0, x1, y1))
                or x1 < x0 or y1 < y0
            ):
                continue
            center_x, center_y = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            if (
                plot_y_limits is not None
                and not (plot_y_limits[0] <= center_y <= plot_y_limits[1])
            ):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        text_value = str(row.get("text") or row.get("txt") or row.get("label") or "").strip()
        if not text_value:
            continue
        if center_x <= 0.45 * width:
            sided["LEFT"].append(text_value)
        elif center_x >= 0.55 * width:
            sided["RIGHT"].append(text_value)
    return sided if sided["LEFT"] or sided["RIGHT"] else None


def _panel_scoped_sided_y_texts(
    figure: dict,
    panel: dict,
    panel_index: int,
    panel_count: int,
    ocr_evidence: list[dict] | None = None,
    image_width: int | float | None = None,
    plot_box: Any = None,
) -> tuple[dict[str, list[str]] | None, str | None]:
    """Collect Y-axis text only from the current panel's own evidence."""
    sided: dict[str, list[str]] = {"LEFT": [], "RIGHT": []}
    source = None

    def add_values(side: str, raw: Any) -> None:
        values = [raw] if isinstance(raw, str) else raw
        if not isinstance(values, (list, tuple)):
            return
        for value in values:
            text = " ".join(str(value or "").split()).strip()
            if text and text.casefold() not in {
                item.casefold() for item in sided[side]
            }:
                sided[side].append(text)

    if panel_count <= 1:
        axis_hints = figure.get("axis_hints")
        axis_hints = axis_hints if isinstance(axis_hints, dict) else {}
        for side in ("LEFT", "RIGHT"):
            suffix = side.lower()
            add_values(side, axis_hints.get(f"y_{suffix}"))
            vector_values = axis_hints.get(f"vector_y_{suffix}")
            add_values(side, vector_values)
            if vector_values:
                source = "VECTOR_AXIS_TITLE_MATCH"
        axis_strip = figure.get("axis_strip_ocr")
        axis_strip = axis_strip if isinstance(axis_strip, dict) else {}
        sided_strip = axis_strip.get("sided_y_texts")
        if isinstance(sided_strip, dict):
            for side in ("LEFT", "RIGHT"):
                add_values(side, sided_strip.get(side))
            if any(sided.values()) and axis_strip.get("status") == "MATCHED":
                source = "RASTER_AXIS_TITLE_MATCH"
        if (
            figure.get("profile_match_reason") == "VECTOR_AXIS_TITLE_MATCH"
            and any(sided.values())
        ):
            source = "VECTOR_AXIS_TITLE_MATCH"
    else:
        panel_hints = panel.get("axis_hints")
        panel_hints = panel_hints if isinstance(panel_hints, dict) else {}
        for side in ("LEFT", "RIGHT"):
            suffix = side.lower()
            for key in (f"y_{suffix}", f"y_{suffix}_label", f"vector_y_{suffix}"):
                add_values(side, panel_hints.get(key))
                if key.startswith("vector_") and panel_hints.get(key):
                    source = "VECTOR_AXIS_TITLE_MATCH"
            for key in (f"y_{suffix}", f"y_{suffix}_label"):
                add_values(side, panel.get(key))
        axis_strip = figure.get("axis_strip_ocr")
        axis_strip = axis_strip if isinstance(axis_strip, dict) else {}
        records = axis_strip.get("records")
        try:
            mapped_panel_count = int(axis_strip.get("panel_count") or 0)
        except (TypeError, ValueError, OverflowError):
            mapped_panel_count = 0
        if mapped_panel_count == panel_count and isinstance(records, list):
            for item in records:
                if not isinstance(item, dict):
                    continue
                try:
                    item_panel_index = int(item.get("panel_index"))
                except (TypeError, ValueError, OverflowError):
                    continue
                side = str(item.get("side") or "").upper()
                if item_panel_index != panel_index - 1 or side not in sided:
                    continue
                add_values(side, item.get("text"))
                source = "RASTER_AXIS_TITLE_MATCH"

    if ocr_evidence and image_width:
        local_ocr_sides = _profile_sided_y_texts(
            ocr_evidence, image_width, plot_box,
        )
        if isinstance(local_ocr_sides, dict):
            for side in ("LEFT", "RIGHT"):
                add_values(side, local_ocr_sides.get(side))
            if source is None and any(local_ocr_sides.values()):
                source = "PANEL_LOCAL_OCR"
    return (sided if any(sided.values()) else None), source


def _is_obvious_x_axis_sequence_title(value: str | None) -> bool:
    """Recognize common X-axis sequence captions without domain-specific terms."""
    text = " ".join(str(value or "").split()).strip()
    parsed_label, _parsed_unit = split_axis_label_unit(text)
    if parsed_label:
        text = parsed_label
    text = re.sub(r"\s*\([^)]{1,20}\)\s*$", "", text)
    normalized = " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())
    return normalized in {
        "cycle number", "sample number", "iteration number",
    }


def _panel_axis_title_from_match(
    sided_y_texts: dict[str, list[str]] | None,
    panel_match: dict | None,
    task_profile: dict | None,
) -> str | None:
    """Return a unique target-side Y title, preferring the one with an explicit unit."""
    if (
        not isinstance(sided_y_texts, dict)
        or not isinstance(panel_match, dict)
        or panel_match.get("positive_match") is not True
        or not isinstance(task_profile, dict)
    ):
        return None
    evidence = panel_match.get("evidence")
    if not isinstance(evidence, list) or not any(
        isinstance(item, dict)
        and item.get("field") in {"y_axis_patterns", "y_axis_title_patterns"}
        for item in evidence
    ):
        return None
    selection = task_profile.get("target_selection")
    if not isinstance(selection, dict):
        return None
    patterns = [
        pattern
        for field in ("y_axis_patterns", "y_axis_title_patterns")
        for pattern in (selection.get(field) or [])
        if isinstance(pattern, str) and pattern
    ]
    if not patterns:
        return None
    matched_side = str(panel_match.get("target_y_axis_side") or "").upper()
    sides = [matched_side] if matched_side in {"LEFT", "RIGHT"} else ["LEFT", "RIGHT"]
    candidates = []
    seen = set()
    for side in sides:
        values = sided_y_texts.get(side, [])
        values = [values] if isinstance(values, str) else values
        if not isinstance(values, (list, tuple)):
            continue
        for value in values:
            title = " ".join(str(value or "").split()).strip()
            if (
                not title or not any(character.isalpha() for character in title)
                or _is_obvious_x_axis_sequence_title(title)
            ):
                continue
            matched = False
            for pattern in patterns:
                try:
                    if re.search(pattern, title, flags=re.IGNORECASE):
                        matched = True
                        break
                except re.error:
                    continue
            key = title.casefold()
            if matched and key not in seen:
                seen.add(key)
                label, unit = split_axis_label_unit(title)
                if _is_obvious_x_axis_sequence_title(label):
                    continue
                candidates.append((title, label, unit))
    if len(candidates) == 1:
        return candidates[0][0]
    unitful = [candidate for candidate in candidates if candidate[2]]
    units = {str(candidate[2]).casefold() for candidate in unitful}
    if len(unitful) == 1 and len(units) == 1:
        return unitful[0][0]
    if len(units) > 1:
        return None
    return None


def _backfill_panel_y_axis_fields(
    record: SeriesRecord,
    axis_title: str,
    source: str | None = None,
) -> None:
    """Backfill only missing Y-axis label/unit fields from a panel-local title."""
    title = " ".join(str(axis_title or "").split()).strip()
    if not title:
        return
    if _is_obvious_x_axis_sequence_title(title):
        return
    parsed_label, parsed_unit = split_axis_label_unit(title)
    if _is_obvious_x_axis_sequence_title(parsed_label):
        return
    if not getattr(record, "y_label", None) and parsed_label:
        record.y_label = parsed_label
    if not getattr(record, "y_unit", None) and parsed_unit:
        record.y_unit = parsed_unit
    metadata = record.metadata if isinstance(record.metadata, dict) else {}
    record.metadata = metadata
    if record.y_label:
        metadata["y_label"] = record.y_label
    metadata["panel_target_y_axis_title_evidence"] = {
        "text": title,
        "source": source or "PANEL_PROFILE_AXIS_MATCH",
    }
    y_calibration = metadata.get("y_calibration")
    if isinstance(y_calibration, dict) and record.y_unit and not y_calibration.get("unit"):
        y_calibration["unit"] = record.y_unit
    axis_calibration = metadata.get("axis_calibration")
    axis_calibration = dict(axis_calibration) if isinstance(axis_calibration, dict) else {}
    axis_y_calibration = axis_calibration.get("y")
    axis_y_calibration = (
        dict(axis_y_calibration) if isinstance(axis_y_calibration, dict) else {}
    )
    if isinstance(y_calibration, dict):
        axis_y_calibration.update(y_calibration)
    if record.y_unit:
        axis_y_calibration["unit"] = record.y_unit
    if axis_y_calibration:
        axis_calibration["y"] = axis_y_calibration
    if axis_calibration:
        metadata["axis_calibration"] = axis_calibration


def _supplement_panel_y_axis_from_vertical_strips(
    image_path: Path | str | None,
    records: list[SeriesRecord],
    panel: dict,
    figure: dict,
    *,
    target_side: str | None = None,
    ocr_runner=None,
    scanner=None,
) -> dict[str, Any]:
    """Use a strictly panel-local Rec-only vertical-strip scan as a final fallback."""
    if not image_path or not records:
        return {"status": "NOT_APPLIED", "reason": "PANEL_IMAGE_OR_RECORDS_UNAVAILABLE"}
    if any(record.y_label or record.y_unit for record in records):
        return {"status": "NOT_APPLIED", "reason": "Y_AXIS_FIELDS_ALREADY_PRESENT"}
    try:
        from PIL import Image
        with Image.open(image_path) as source:
            width, height = source.size
    except (ImportError, OSError, TypeError, ValueError):
        return {"status": "NOT_APPLIED", "reason": "PANEL_IMAGE_UNAVAILABLE"}

    plot_box = None
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        candidate = metadata.get("plot_box_pixels")
        if isinstance(candidate, (list, tuple)) and len(candidate) == 4:
            plot_box = candidate
            break
    if plot_box is None:
        candidate = panel.get("plot_box") or panel.get("plot_box_pixels")
        if isinstance(candidate, (list, tuple)) and len(candidate) == 4:
            plot_box = candidate
    if scanner is None:
        from .axis_strip_ocr import scan_figure_axis_strips
        scanner = scan_figure_axis_strips
    try:
        scan = scanner(
            image_path,
            panels=[{
                "bbox": [0, 0, width, height],
                "plot_box": plot_box,
                "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
            }],
            ocr_runner=ocr_runner,
            max_strips=2,
            max_recognition_calls=24,
        )
    except Exception as exc:
        return {
            "status": "UNAVAILABLE",
            "reason": f"{type(exc).__name__}: {exc}",
            "recognition_count": 0,
        }
    if not isinstance(scan, dict):
        return {"status": "NO_TEXT", "recognition_count": 0}
    sided = scan.get("sided_y_texts")
    if not isinstance(sided, dict):
        return {"status": "NO_TEXT", "recognition_count": scan.get("recognition_count", 0)}
    parsed_by_side: dict[str, dict[str, tuple[str, str]]] = {"LEFT": {}, "RIGHT": {}}
    for side in ("LEFT", "RIGHT"):
        values = sided.get(side, [])
        values = [values] if isinstance(values, str) else values
        if not isinstance(values, (list, tuple)):
            continue
        for value in values:
            title = " ".join(str(value or "").split()).strip()
            label, unit = split_axis_label_unit(title)
            if label and unit and not _is_obvious_x_axis_sequence_title(label):
                parsed_by_side[side][title] = (label, unit)
    preferred = str(
        target_side or panel.get("target_y_axis_side")
        or figure.get("target_y_axis_side") or ""
    ).upper()
    if preferred in {"LEFT", "RIGHT"}:
        selected_side = preferred
    else:
        valid_sides = [
            side for side, values in parsed_by_side.items() if values
        ]
        selected_side = valid_sides[0] if len(valid_sides) == 1 else None
    if selected_side not in {"LEFT", "RIGHT"}:
        return {
            "status": "AMBIGUOUS_OR_NO_EXPLICIT_UNIT",
            "recognition_count": scan.get("recognition_count", 0),
            "sided_y_texts": sided,
        }
    candidates = parsed_by_side[selected_side]
    distinct_pairs = set(candidates.values())
    if len(distinct_pairs) != 1:
        return {
            "status": "AMBIGUOUS_OR_NO_EXPLICIT_UNIT",
            "side": selected_side,
            "recognition_count": scan.get("recognition_count", 0),
            "sided_y_texts": sided,
        }
    parsed_label, parsed_unit = next(iter(distinct_pairs))
    selected_titles = [
        title for title, pair in candidates.items()
        if pair == (parsed_label, parsed_unit)
    ]
    title = max(selected_titles, key=len)
    selected_records = []
    unassigned_records = []
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        side = str(record.y_axis_side or "").upper()
        assignment = metadata.get("series_axis_assignment")
        if side not in {"LEFT", "RIGHT"} and isinstance(assignment, dict):
            side = str(assignment.get("selected_side") or "").upper()
        if side == selected_side:
            selected_records.append(record)
        elif side not in {"LEFT", "RIGHT"}:
            unassigned_records.append(record)
    if not selected_records and len(records) == 1 and len(unassigned_records) == 1:
        selected_records = unassigned_records
        selected_records[0].y_axis_side = selected_side
    if not selected_records:
        return {
            "status": "NO_RECORD_ASSIGNED_TO_SELECTED_SIDE",
            "side": selected_side,
            "recognition_count": scan.get("recognition_count", 0),
        }
    for record in selected_records:
        _backfill_panel_y_axis_fields(
            record, title, "PANEL_LOCAL_VERTICAL_STRIP_REC_ONLY",
        )
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        metadata["panel_vertical_axis_strip_ocr"] = {
            "status": scan.get("status"),
            "side": selected_side,
            "text": title,
            "recognition_count": scan.get("recognition_count", 0),
            "recognition_limit": 24,
            "method": "RAPIDOCR_REC_ONLY",
        }
    return {
        "status": "BACKFILLED",
        "side": selected_side,
        "text": title,
        "recognition_count": scan.get("recognition_count", 0),
    }


def _branch_numeric_calibration_span(calibration: Any) -> float | None:
    if not isinstance(calibration, dict) or calibration.get("status") != "CALIBRATED_NUMERIC":
        return None
    anchors = calibration.get("anchors")
    if not isinstance(anchors, list) or len(anchors) < 2:
        return None
    try:
        values = [float(item["value"]) for item in anchors if isinstance(item, dict)]
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if len(values) < 2 or not all(math.isfinite(value) for value in values):
        return None
    span = max(values) - min(values)
    return span if span > 0 else None


def _branch_numeric_calibration_signature(calibration: dict) -> tuple[Any, ...] | None:
    span = _branch_numeric_calibration_span(calibration)
    if span is None:
        return None
    try:
        slope = float(calibration["slope"])
        intercept = float(calibration["intercept"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(slope) or not math.isfinite(intercept):
        return None
    return (
        round(slope, 9), round(intercept, 7),
        str(calibration.get("unit") or "").casefold(),
    )


def _stitch_calibrated_branch_series(
    records: list[SeriesRecord],
    expected_x_range: tuple[float, float] | None = None,
    expected_y_range: tuple[float, float] | None = None,
) -> list[SeriesRecord]:
    """Join only same-parent, same-colour, same-side calibrated branch fragments."""
    branch_pattern = re.compile(r"^(?P<parent>.+)_branch_(?P<index>\d{2,})$")
    grouped: dict[tuple[str, str, tuple[int, int, int]], list[tuple[int, SeriesRecord]]] = {}
    for position, record in enumerate(records):
        match = branch_pattern.fullmatch(str(record.series_id or ""))
        if match is None:
            continue
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        side = str(record.y_axis_side or "").upper()
        if side not in {"LEFT", "RIGHT"}:
            continue
        detection = metadata.get("color_detection")
        detection = detection if isinstance(detection, dict) else {}
        specification = metadata.get("trace_specification")
        specification = specification if isinstance(specification, dict) else {}
        specification = specification.get("specification")
        specification = specification if isinstance(specification, dict) else {}
        raw_color = detection.get("color_rgb") or specification.get("color_rgb")
        try:
            color = tuple(int(value) for value in raw_color)
        except (TypeError, ValueError, OverflowError):
            continue
        if len(color) != 3 or any(value < 0 or value > 255 for value in color):
            continue
        grouped.setdefault((match.group("parent"), side, color), []).append(
            (position, record)
        )

    replacements: dict[int, SeriesRecord] = {}
    consumed: set[int] = set()
    for (parent, side, _color), entries in grouped.items():
        if len(entries) < 2:
            continue
        valid = []
        reference_x_signature = reference_y_signature = None
        x_span = y_span = None
        for position, record in entries:
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            x_calibration = metadata.get("x_calibration")
            y_calibrations = metadata.get("y_axis_calibrations")
            y_calibration = (
                y_calibrations.get(side)
                if isinstance(y_calibrations, dict) else None
            )
            if not isinstance(y_calibration, dict):
                y_calibration = metadata.get("y_calibration")
            x_signature = (
                _branch_numeric_calibration_signature(x_calibration)
                if isinstance(x_calibration, dict) else None
            )
            y_signature = (
                _branch_numeric_calibration_signature(y_calibration)
                if isinstance(y_calibration, dict) else None
            )
            current_x_span = _branch_numeric_calibration_span(x_calibration)
            current_y_span = _branch_numeric_calibration_span(y_calibration)
            if (
                x_signature is None or y_signature is None
                or current_x_span is None or current_y_span is None
                or not record.points
            ):
                valid = []
                break
            if reference_x_signature is None:
                reference_x_signature = x_signature
                reference_y_signature = y_signature
                x_span, y_span = current_x_span, current_y_span
            elif (
                x_signature != reference_x_signature
                or y_signature != reference_y_signature
            ):
                valid = []
                break
            numeric_points = []
            within_profile_bounds = True
            try:
                for point in record.points:
                    x_value, y_value = float(point.x), float(point.y)
                    if not math.isfinite(x_value) or not math.isfinite(y_value):
                        raise ValueError("non-finite physical point")
                    if (
                        expected_x_range is not None
                        and not expected_x_range[0] <= x_value <= expected_x_range[1]
                    ) or (
                        expected_y_range is not None
                        and not expected_y_range[0] <= y_value <= expected_y_range[1]
                    ):
                        within_profile_bounds = False
                    numeric_points.append((x_value, y_value, point))
            except (TypeError, ValueError, OverflowError):
                valid = []
                break
            if not within_profile_bounds:
                # Leave this fragment for the identity-aware deduper/quarantine path.
                continue
            numeric_points.sort(key=lambda item: item[0])
            valid.append({
                "position": position,
                "record": record,
                "branch_index": int(branch_pattern.fullmatch(record.series_id).group("index")),
                "points": numeric_points,
                "x0": numeric_points[0][0],
                "x1": numeric_points[-1][0],
                "y0": numeric_points[0][1],
                "y1": numeric_points[-1][1],
            })
        if len(valid) < 2 or x_span is None or y_span is None:
            continue
        valid.sort(key=lambda item: (item["x0"], item["branch_index"], item["record"].series_id))
        clusters: list[list[dict]] = []
        current_cluster: list[dict] = []
        for fragment in valid:
            if not current_cluster:
                current_cluster = [fragment]
                continue
            previous = current_cluster[-1]
            overlap = max(0.0, min(previous["x1"], fragment["x1"])
                          - max(previous["x0"], fragment["x0"]))
            endpoint_jump = abs(fragment["y0"] - previous["y1"])
            if overlap <= 0.01 * x_span and endpoint_jump <= 0.15 * y_span:
                current_cluster.append(fragment)
            else:
                if len(current_cluster) > 1:
                    clusters.append(current_cluster)
                current_cluster = [fragment]
        if len(current_cluster) > 1:
            clusters.append(current_cluster)
        for cluster in clusters:
            cluster_records = [item["record"] for item in cluster]
            labels = {" ".join(str(item.label or "").split()).casefold()
                      for item in cluster_records}
            if len(labels) > 1:
                continue
            primary = cluster_records[0]
            point_count_before = sum(len(fragment["points"]) for fragment in cluster)
            merged_points = [
                item[2]
                for fragment in cluster
                for item in fragment["points"]
            ]
            merged_points.sort(key=lambda point: float(point.x))
            for point_index, point in enumerate(merged_points):
                point.point_index = point_index
            primary.points = merged_points
            branch_ids = [item.series_id for item in cluster_records]
            primary_metadata = (
                primary.metadata if isinstance(primary.metadata, dict) else {}
            )
            primary.metadata = primary_metadata
            provenance = primary_metadata.get("trace_provenance")
            provenance = dict(provenance) if isinstance(provenance, dict) else {}
            provenance["merged_branch_ids"] = branch_ids
            provenance["stitch_parent_id"] = parent
            primary_metadata["trace_provenance"] = provenance
            primary_metadata["merged_branch_ids"] = branch_ids
            primary_metadata["branch_stitch"] = {
                "status": "MERGED",
                "merged_branch_ids": branch_ids,
                "point_count_before": point_count_before,
                "point_count_after": len(merged_points),
                "interpolated_point_count": 0,
                "same_y_axis_side": side,
            }
            for removed in cluster_records[1:]:
                removed_position = next(
                    item["position"] for item in cluster if item["record"] is removed
                )
                consumed.add(removed_position)
                replacements[min(item["position"] for item in cluster)] = primary
    output = []
    seen_replacements = set()
    for position, record in enumerate(records):
        if position in consumed:
            continue
        replacement = replacements.get(position, record)
        if id(replacement) in seen_replacements:
            continue
        seen_replacements.add(id(replacement))
        output.append(replacement)
    return output


def _dedupe_same_named_branch_records(
    records: list[SeriesRecord],
    expected_x_range: Any = None,
    expected_y_range: Any = None,
) -> list[SeriesRecord]:
    """Merge safe same-name sibling fragments or quarantine duplicate fragments.

    The function only reorders/reuses original point objects. It never creates,
    interpolates, smooths, or estimates a coordinate.
    """
    branch_pattern = re.compile(
        r"^(?P<parent>.+)_branch_(?P<index>\d+)$", re.IGNORECASE,
    )

    def bounds(value: Any) -> tuple[float, float] | None:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            return None
        try:
            low, high = float(value[0]), float(value[1])
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(low) or not math.isfinite(high):
            return None
        return (min(low, high), max(low, high))

    x_bounds = bounds(expected_x_range)
    y_bounds = bounds(expected_y_range)
    groups: dict[tuple[str, str], list[tuple[int, SeriesRecord, int]]] = {}
    for position, record in enumerate(records):
        match = branch_pattern.fullmatch(str(record.series_id or ""))
        if match is None:
            continue
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        label = str(
            record.label or metadata.get("legend_label")
            or metadata.get("series_context") or ""
        ).strip()
        if not label:
            continue
        groups.setdefault(
            (match.group("parent").casefold(), " ".join(label.casefold().split())),
            [],
        ).append((position, record, int(match.group("index"))))

    consumed: set[int] = set()
    replacement_by_position: dict[int, SeriesRecord] = {}
    for (parent_key, label_key), entries in groups.items():
        if len(entries) < 2:
            continue
        fragments = []
        for position, record, branch_index in entries:
            numeric_points = []
            coordinates_valid = True
            inside = True
            for point in record.points or []:
                try:
                    x_value, y_value = float(point.x), float(point.y)
                except (TypeError, ValueError, OverflowError):
                    coordinates_valid = False
                    break
                if not math.isfinite(x_value) or not math.isfinite(y_value):
                    coordinates_valid = False
                    break
                if x_bounds and not x_bounds[0] <= x_value <= x_bounds[1]:
                    inside = False
                if y_bounds and not y_bounds[0] <= y_value <= y_bounds[1]:
                    inside = False
                numeric_points.append((x_value, y_value, point))
            numeric_points.sort(key=lambda item: item[0])
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            side = str(record.y_axis_side or "").upper()
            x_calibration = metadata.get("x_calibration")
            y_calibrations = metadata.get("y_axis_calibrations")
            y_calibration = (
                y_calibrations.get(side)
                if isinstance(y_calibrations, dict) else None
            )
            if not isinstance(y_calibration, dict):
                y_calibration = metadata.get("y_calibration")
            x_signature = (
                _branch_numeric_calibration_signature(x_calibration)
                if isinstance(x_calibration, dict) else None
            )
            y_signature = (
                _branch_numeric_calibration_signature(y_calibration)
                if isinstance(y_calibration, dict) else None
            )
            fragments.append({
                "position": position,
                "record": record,
                "branch_index": branch_index,
                "points": numeric_points,
                "coordinates_valid": coordinates_valid and bool(numeric_points),
                "in_bounds": inside and coordinates_valid and bool(numeric_points),
                "x0": numeric_points[0][0] if numeric_points else None,
                "x1": numeric_points[-1][0] if numeric_points else None,
                "y0": min((item[1] for item in numeric_points), default=None),
                "y1": max((item[1] for item in numeric_points), default=None),
                "calibration_signature": (x_signature, y_signature, side),
            })

        fragments.sort(key=lambda item: (
            item["x0"] if item["x0"] is not None else math.inf,
            item["branch_index"],
        ))
        all_coordinates_valid = all(item["coordinates_valid"] for item in fragments)
        all_in_bounds = all(item["in_bounds"] for item in fragments)
        signatures = {item["calibration_signature"] for item in fragments}
        calibration_compatible = (
            len(signatures) == 1
            and all(value is not None for value in next(iter(signatures), (None, None, None))[:2])
            and next(iter(signatures), (None, None, None))[2] in {"LEFT", "RIGHT"}
        )
        aggregate_x0 = min(
            (item["x0"] for item in fragments if item["x0"] is not None),
            default=0.0,
        )
        aggregate_x1 = max(
            (item["x1"] for item in fragments if item["x1"] is not None),
            default=0.0,
        )
        x_span = (
            x_bounds[1] - x_bounds[0] if x_bounds else aggregate_x1 - aggregate_x0
        )
        x_span = x_span if x_span > 0 else max(1.0, abs(aggregate_x1))
        overlaps = []
        for previous, current in zip(fragments, fragments[1:]):
            if previous["x1"] is None or current["x0"] is None:
                overlaps.append(math.inf)
            else:
                overlaps.append(max(0.0, previous["x1"] - current["x0"]))
        intervals_compatible = all(overlap <= 0.01 * x_span for overlap in overlaps)
        safe_to_merge = (
            all_coordinates_valid and all_in_bounds
            and calibration_compatible and intervals_compatible
        )

        if safe_to_merge:
            primary_fragment = fragments[0]
            primary = primary_fragment["record"]
            merged_points = [
                item[2] for fragment in fragments for item in fragment["points"]
            ]
            merged_points.sort(key=lambda point: float(point.x))
            for point_index, point in enumerate(merged_points):
                point.point_index = point_index
            primary.points = merged_points
            branch_ids = [fragment["record"].series_id for fragment in fragments]
            primary_metadata = (
                primary.metadata if isinstance(primary.metadata, dict) else {}
            )
            primary.metadata = primary_metadata
            provenance = primary_metadata.get("trace_provenance")
            provenance = dict(provenance) if isinstance(provenance, dict) else {}
            provenance["merged_branch_ids"] = branch_ids
            provenance["stitch_parent_id"] = primary_fragment["record"].series_id.rsplit("_branch_", 1)[0]
            primary_metadata["trace_provenance"] = provenance
            primary_metadata["merged_branch_ids"] = branch_ids
            primary_metadata["branch_stitch"] = {
                "status": "MERGED",
                "merged_branch_ids": branch_ids,
                "point_count_before": sum(len(fragment["points"]) for fragment in fragments),
                "point_count_after": len(merged_points),
                "interpolated_point_count": 0,
                "same_object_name": label_key,
            }
            for fragment in fragments[1:]:
                consumed.add(fragment["position"])
            replacement_by_position[primary_fragment["position"]] = primary
            continue

        # Keep one representative active; preserve other siblings as auditable
        # quarantined records so the exporter cannot count the same identity twice.
        primary_fragment = max(
            fragments,
            key=lambda item: (
                item["in_bounds"], len(item["points"]), -item["branch_index"],
            ),
        )
        primary = primary_fragment["record"]
        parent_id = str(primary.series_id or "").rsplit("_branch_", 1)[0]
        for fragment in fragments:
            if fragment is primary_fragment:
                continue
            if not fragment["in_bounds"]:
                reason = "PHYSICAL_RANGE_OUT_OF_BOUNDS"
            elif not intervals_compatible:
                reason = "X_INTERVAL_OVERLAP"
            elif not calibration_compatible:
                reason = "INCOMPATIBLE_AXIS_CALIBRATION"
            else:
                reason = "INVALID_OR_EMPTY_COORDINATES"
            duplicate = fragment["record"]
            metadata = duplicate.metadata if isinstance(duplicate.metadata, dict) else {}
            metadata["branch_identity_dedup"] = {
                "status": "QUARANTINED_DUPLICATE_FRAGMENT",
                "reason": reason,
                "parent_series_id": parent_id,
                "retained_series_id": str(primary.series_id or ""),
                "object_name": str(duplicate.label or metadata.get("legend_label") or ""),
                "source_series_id": str(duplicate.series_id or ""),
                "point_count": len(duplicate.points or []),
                "x_range": [fragment["x0"], fragment["x1"]],
                "y_range": [fragment["y0"], fragment["y1"]],
                "provenance": {
                    "existing_trace_provenance": metadata.get("trace_provenance"),
                    "branch_index": fragment["branch_index"],
                },
            }
            duplicate.metadata = metadata

    output = []
    for position, record in enumerate(records):
        if position in consumed:
            continue
        output.append(replacement_by_position.get(position, record))
    return output



def _semantic_figure_budget_selection(
    figures_raw: list[Any],
    task_profile: Any,
    paper_dir: Path,
    layout_temp_root: Path | None,
    max_calls: int,
    fallback_policy: str = "zero-match-only",
    *,
    snapshot: PaperSnapshot | None = None,
    input_root: Path | None = None,
    main_pdf_path: Path | None = None,
    vector_scan_cache: dict[Path, dict] | None = None,
    vector_scan_pdf_paths: dict[str, Path] | None = None,
    deferred_profile_filter: bool = False,
) -> tuple[dict[int, dict[str, Any]], set[int], set[int]]:
    """Preselect call-eligible figures by caption/OCR evidence, then source order."""
    if fallback_policy not in {"zero-match-only", "always"}:
        raise ValueError("semantic_figure_fallback_policy must be zero-match-only or always")
    profile_matches: dict[int, dict[str, Any]] = {}
    candidates: list[tuple[int, int]] = []
    vector_scan_cache = vector_scan_cache if isinstance(vector_scan_cache, dict) else {}
    target_selection = (
        task_profile.get("target_selection")
        if isinstance(task_profile, dict) else {}
    )
    allow_axis_title_override = bool(
        isinstance(target_selection, dict)
        and target_selection.get("allow_axis_title_override") is True
    )
    has_axis_title_patterns = bool(
        isinstance(target_selection, dict)
        and target_selection.get("y_axis_title_patterns")
    )
    remaining_raster_axis_ocr_calls = 2400
    if not isinstance(task_profile, dict):
        return profile_matches, set(), set()

    figure_entries = list(enumerate(figures_raw, 1))
    if deferred_profile_filter:
        # Process Main figures first so SI scans cannot consume their OCR budget.
        figure_entries.sort(key=lambda item: (
            isinstance(item[1], dict)
            and str(item[1].get("doc_type") or "MAIN").upper() == "SI",
            item[0],
        ))

    for figure_index, source_figure in figure_entries:
        if not isinstance(source_figure, dict):
            continue
        axis_hints: dict[str, Any] = {}
        if isinstance(source_figure.get("axis_hints"), dict):
            axis_hints.update(source_figure["axis_hints"])
        if isinstance(source_figure.get("axes"), dict):
            axis_hints.update(source_figure["axes"])
        for axis_key in (
            "x_label", "x_axis_label", "x_axis_title", "x_axis",
            "y_label", "y_axis_label", "y_axis_title", "y_axis",
        ):
            if source_figure.get(axis_key) not in (None, ""):
                axis_hints[axis_key] = source_figure[axis_key]
        caption = str(source_figure.get("caption") or source_figure.get("title") or "")
        profile_match = match_target_figure(caption, axis_hints, task_profile)
        vector_axis_scan_used = bool(source_figure.get("vector_axis_scan_used"))
        if allow_axis_title_override and profile_match.get("status") != "MATCHED" and snapshot is not None and input_root is not None:
            vector_pdf = None
            if isinstance(vector_scan_pdf_paths, dict):
                vector_pdf = vector_scan_pdf_paths.get(
                    "SI" if _profile_source_uses_si_pdf(source_figure) else "MAIN"
                )
            if vector_pdf is None:
                vector_pdf = _profile_vector_pdf_path(
                    paper_dir, input_root, snapshot, source_figure, main_pdf_path,
                )
            vector_hints, scan_used = _profile_vector_axis_hints(
                vector_pdf, source_figure, vector_scan_cache,
            )
            vector_axis_scan_used = vector_axis_scan_used or scan_used
            if vector_hints:
                axis_hints.update(vector_hints)
                existing_axis_hints = source_figure.get("axis_hints")
                merged_axis_hints = (
                    dict(existing_axis_hints)
                    if isinstance(existing_axis_hints, dict) else {}
                )
                merged_axis_hints.update(vector_hints)
                source_figure["axis_hints"] = merged_axis_hints
                profile_match = match_target_figure(caption, axis_hints, task_profile)

        image_path = _source_figure_image_path(
            paper_dir, source_figure, layout_temp_root,
        )
        try:
            image_available = image_path is not None and image_path.is_file()
        except OSError:
            image_available = False

        raster_axis_title_match = False
        if (
            deferred_profile_filter
            and allow_axis_title_override
            and has_axis_title_patterns
            and profile_match.get("status") != "MATCHED"
            and image_available
            and remaining_raster_axis_ocr_calls > 0
        ):
            try:
                from .scheduler import (
                    _match_raster_axis_strip_profile,
                    _profile_raster_axis_scan,
                )

                raster_scan = _profile_raster_axis_scan(
                    paper_dir,
                    source_figure,
                    max_recognition_calls=min(remaining_raster_axis_ocr_calls, 320),
                    resolved_image_path=image_path,
                )
            except Exception as exc:
                raster_scan = {
                    "status": "UNAVAILABLE",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "recognition_count": 0,
                    "sided_y_texts": {"LEFT": [], "RIGHT": []},
                    "records": [],
                }
            used_calls = int(raster_scan.get("recognition_count") or 0)
            remaining_raster_axis_ocr_calls = max(
                0, remaining_raster_axis_ocr_calls - max(0, used_calls),
            )
            try:
                raster_axes, raster_match = _match_raster_axis_strip_profile(
                    caption, axis_hints, raster_scan, task_profile,
                )
            except Exception:
                raster_axes, raster_match = dict(axis_hints), None
            if (
                isinstance(raster_match, dict)
                and raster_match.get("status") == "MATCHED"
            ):
                axis_hints = raster_axes
                existing_axis_hints = source_figure.get("axis_hints")
                merged_axis_hints = (
                    dict(existing_axis_hints)
                    if isinstance(existing_axis_hints, dict) else {}
                )
                merged_axis_hints.update({
                    key: value for key, value in raster_axes.items()
                    if key in {"y_left", "y_right"}
                })
                source_figure["axis_hints"] = merged_axis_hints
                source_figure["axis_strip_ocr"] = {
                    "status": "MATCHED",
                    "method": "RAPIDOCR_REC_ONLY",
                    "recognition_count": used_calls,
                    "sided_y_texts": raster_scan.get("sided_y_texts", {}),
                    "records": raster_scan.get("records", []),
                    "panel_count": raster_scan.get("panel_count", 0),
                }
                profile_match = raster_match
                raster_axis_title_match = True

        source_figure["vector_axis_scan_used"] = bool(vector_axis_scan_used)
        if profile_match.get("status") == "MATCHED":
            source_figure["profile_match_reason"] = (
                "RASTER_AXIS_TITLE_MATCH" if raster_axis_title_match
                else profile_match.get("reason")
            )
            if raster_axis_title_match:
                source_figure["profile_axis_match_reason"] = profile_match.get("reason")
            if profile_match.get("target_y_axis_side"):
                source_figure["target_y_axis_side"] = profile_match.get("target_y_axis_side")
            source_figure["profile_layout_decision"] = "DETERMINISTIC_PROFILE_MATCH"
        profile_matches[figure_index] = profile_match
        if _should_assess_semantic_figure(
            task_profile, profile_match, image_available=image_available,
        ):
            priority = 0 if _has_figure_text_evidence(source_figure) else 1
            candidates.append((priority, figure_index))

    candidates.sort(key=lambda item: (item[0], item[1]))
    eligible = {index for _, index in candidates}
    deterministic_match_present = any(
        isinstance(match, dict) and match.get("status") == "MATCHED"
        for match in profile_matches.values()
    )
    if fallback_policy == "zero-match-only" and deterministic_match_present:
        selected: set[int] = set()
    else:
        selected = eligible if max_calls == 0 else {
            index for _, index in candidates[:max_calls]
        }
    return profile_matches, eligible, selected


def _claim_semantic_figure_call(
    call_state: dict[str, int],
    max_calls: int,
) -> bool:
    """Atomically claim one per-paper figure assessment slot."""
    calls = int(call_state.get("calls", 0))
    if max_calls > 0 and calls >= max_calls:
        return False
    call_state["calls"] = calls + 1
    return True


def _assess_semantic_figure_with_budget(
    provider: Any,
    task_profile: dict,
    caption: str,
    ocr_text: str,
    *,
    semantic_mode: str,
    image_path: Path,
    image_bytes: bytes | None,
    call_state: dict[str, int],
    max_calls: int,
) -> tuple[Any, bool]:
    """Call the selected semantic provider only after claiming a per-paper slot."""
    if not _claim_semantic_figure_call(call_state, max_calls):
        return None, False
    try:
        if semantic_mode == "opencode-cli":
            return provider.assess_figure(
                task_profile, caption, ocr_text, image_path=image_path,
            ), True
        return provider.assess_figure(
            task_profile, caption, ocr_text,
            image_bytes=image_bytes, image_mime_type="image/png",
        ), True
    except Exception:
        return None, True


def _attach_semantic_panel_metadata(
    metadata: dict[str, Any],
    semantic_panel_assessment: Any,
) -> None:
    """Add VLM panel metadata without replacing deterministic extraction signals."""
    if semantic_panel_assessment is None:
        return
    if hasattr(semantic_panel_assessment, "to_dict"):
        payload = semantic_panel_assessment.to_dict()
    elif isinstance(semantic_panel_assessment, dict):
        payload = dict(semantic_panel_assessment)
    elif hasattr(semantic_panel_assessment, "__dataclass_fields__"):
        payload = asdict(semantic_panel_assessment)
    else:
        payload = None
    if isinstance(payload, dict) and payload:
        metadata.setdefault("semantic_panel_assessment", payload)


def _prepare_semantic_condition_bindings(
    record: SeriesRecord,
    task_profile: dict,
    contexts: dict[str, Any],
) -> tuple[dict[str, Any], set[str]]:
    """Bind deterministic evidence for one Series before any panel-level VLM call."""
    deterministic = bind_conditions(task_profile.get("condition_slots", []), contexts)
    existing_bindings = record.metadata.get("condition_bindings")
    if isinstance(existing_bindings, dict):
        for slot_name, binding in existing_bindings.items():
            if (
                isinstance(binding, dict)
                and binding.get("status") == "REPORTED"
                and deterministic.get(slot_name, {}).get("status") != "REPORTED"
            ):
                deterministic[slot_name] = dict(binding)
    record.metadata["condition_bindings"] = deterministic
    pending = {
        name for name, binding in deterministic.items()
        if binding.get("status") in {"NOT_REPORTED", "CONFLICTING_EVIDENCE"}
    }
    if not pending:
        record.metadata.setdefault("semantic_condition_attributions", [])
    return deterministic, pending


def _apply_verified_semantic_condition_attributions(
    record: SeriesRecord,
    deterministic: dict[str, Any],
    pending: set[str],
    verified: list[Any],
) -> dict[str, Any]:
    """Apply already-verified attributions without repeating provider or verifier work."""
    grouped: dict[str, list[Any]] = {}
    for item in verified:
        name = getattr(item, "slot_name", "")
        if name in pending:
            grouped.setdefault(name, []).append(item)
    verification_rows = []
    for slot_name, candidates in grouped.items():
        reported = [
            item for item in candidates
            if getattr(item, "status", None) == "REPORTED"
            and getattr(item, "verification_reason", None) is None
            and getattr(item, "value", None) is not None
            and bool(getattr(item, "evidence_quote", ""))
        ]
        distinct = {
            (str(item.value), str(item.unit or ""), item.scope, item.evidence_quote)
            for item in reported
        }
        if len(distinct) != 1:
            for item in candidates:
                verification_rows.append(item.to_dict() if hasattr(item, "to_dict") else item)
            continue
        selected = reported[0]
        previous = deterministic[slot_name]
        deterministic[slot_name] = {
            "slot": slot_name,
            "status": "REPORTED",
            "value": selected.value,
            "unit": selected.unit,
            "source_level": selected.scope,
            "source_span": None,
            "evidence_quote": selected.evidence_quote,
            "deterministic_status": previous.get("status"),
            "extraction_method": "semantic_provider_verified",
            "source": "semantic_provider_verified",
            "confidence": selected.confidence,
        }
        condition = {
            "condition_id": f"semantic:{slot_name}:{selected.scope}",
            "slot_name": slot_name,
            "name": slot_name,
            "value": selected.value,
            "unit": selected.unit,
            "condition_scope": selected.scope,
            "binding_status": "REPORTED",
            "source": "semantic_provider_verified",
            "evidence": {
                "quote": selected.evidence_quote,
                "confidence": selected.confidence,
                "verification_status": "VERIFIED",
                "deterministic_status": previous.get("status"),
            },
        }
        existing = [
            row for row in record.conditions
            if isinstance(row, dict)
            and str(row.get("slot_name") or row.get("name") or "") == slot_name
        ]
        exact_existing = any(
            str(row.get("value")) == str(condition["value"])
            and str(row.get("unit") or "") == str(condition["unit"] or "")
            for row in existing
        )
        if not exact_existing:
            for row in existing:
                row["binding_status"] = "SUPERSEDED_BY_SEMANTIC_VERIFIED"
            record.conditions.append(condition)
        verification_rows.append(selected.to_dict())
    for candidates in grouped.values():
        for item in candidates:
            if item.status != "REPORTED" or item.verification_reason:
                row = item.to_dict()
                if row not in verification_rows:
                    verification_rows.append(row)
    record.metadata["condition_bindings"] = deterministic
    record.metadata["semantic_condition_attributions"] = verification_rows
    return deterministic


def _apply_semantic_condition_fallback(
    record: SeriesRecord,
    task_profile: dict,
    contexts: dict[str, Any],
    provider: Any,
) -> dict[str, Any]:
    """Supplement only deterministically unresolved/conflicting Profile slots."""
    deterministic, pending = _prepare_semantic_condition_bindings(
        record, task_profile, contexts,
    )
    if not pending:
        return deterministic

    subset_profile = dict(task_profile)
    subset_profile["condition_slots"] = [
        slot for slot in task_profile.get("condition_slots", [])
        if isinstance(slot, dict) and slot.get("slot_name") in pending
    ]
    context_blocks = _semantic_condition_blocks(contexts)
    try:
        raw = provider.attribute_conditions(subset_profile, context_blocks)
        usage_metadata = _semantic_usage_metadata(provider)
        if usage_metadata is not None:
            record.metadata["semantic_usage"] = usage_metadata
        from .semantic_provider import verify_semantic_evidence
        verified = verify_semantic_evidence(raw or [], task_profile, context_blocks)
    except Exception as exc:
        usage_metadata = _semantic_usage_metadata(provider)
        if usage_metadata is not None:
            record.metadata["semantic_usage"] = usage_metadata
        record.metadata["semantic_condition_attributions"] = [{
            "status": "ABSTAIN", "reason_code": type(exc).__name__,
        }]
        return deterministic
    return _apply_verified_semantic_condition_attributions(
        record, deterministic, pending, verified,
    )


def _has_calibrated_physical_xy(record: SeriesRecord) -> bool:
    """Return true only for a series with finite numeric x/y points and both calibrated axes."""
    metadata = record.metadata if isinstance(record.metadata, dict) else {}
    for axis in ("x", "y"):
        calibration = metadata.get(f"{axis}_calibration")
        if not isinstance(calibration, dict) or calibration.get("status") != "CALIBRATED_NUMERIC":
            return False

    for point in record.points or []:
        x_value = getattr(point, "x", None)
        y_value = getattr(point, "y", None)
        if (
            isinstance(x_value, (int, float)) and not isinstance(x_value, bool)
            and isinstance(y_value, (int, float)) and not isinstance(y_value, bool)
            and math.isfinite(float(x_value)) and math.isfinite(float(y_value))
        ):
            return True
    return False


def _record_main_color_rgb(record: SeriesRecord) -> tuple[float, float, float] | None:
    metadata = record.metadata if isinstance(record.metadata, dict) else {}
    detection = metadata.get("color_detection")
    detection = detection if isinstance(detection, dict) else {}
    multitrack = metadata.get("v5_multitrack")
    multitrack = multitrack if isinstance(multitrack, dict) else {}
    for candidate in (
        detection.get("color_rgb"), detection.get("target_rgb"),
        multitrack.get("median_source_rgb"),
    ):
        if not isinstance(candidate, (list, tuple)) or len(candidate) != 3:
            continue
        try:
            rgb = tuple(float(channel) for channel in candidate)
        except (TypeError, ValueError, OverflowError):
            continue
        if all(math.isfinite(channel) and 0 <= channel <= 255 for channel in rgb):
            return rgb
    return None


def _panel_series_visual_summary(records: list[SeriesRecord]) -> list[dict[str, Any]]:
    """Describe extracted appearance only; never serialize curve points or geometry."""
    palette = (
        ("red", (210, 35, 35)), ("orange", (230, 125, 25)),
        ("yellow", (220, 190, 35)), ("green", (35, 150, 65)),
        ("cyan", (35, 165, 175)), ("blue", (35, 80, 190)),
        ("purple", (125, 55, 165)), ("magenta", (190, 45, 145)),
        ("brown", (130, 85, 45)), ("gray", (125, 125, 125)),
        ("black", (25, 25, 25)),
    )
    summary: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        rgb = _record_main_color_rgb(record)
        color_name = None
        if rgb is not None:
            color_name = min(
                palette,
                key=lambda item: sum((rgb[channel] - item[1][channel]) ** 2 for channel in range(3)),
            )[0]
        classification = metadata.get("chart_family_classification")
        classification = classification if isinstance(classification, dict) else {}
        style = (
            metadata.get("marker_or_style")
            or metadata.get("line_style")
            or metadata.get("trace_style")
        )
        scatter = (
            metadata.get("scatter_features")
            or classification.get("chart_family")
            or metadata.get("marker_characteristics")
        )
        row: dict[str, Any] = {"series_index": index}
        if rgb is not None:
            row["color_rgb"] = [int(round(value)) for value in rgb]
        if color_name:
            row["color_name"] = color_name
        if isinstance(style, str) and style.strip():
            row["marker_or_style"] = style.strip()[:160]
        if isinstance(scatter, str) and scatter.strip():
            row["scatter_features"] = scatter.strip()[:160]
        summary.append(row)
    return summary


def _vlm_color_description_rgb(value: Any) -> tuple[int, int, int] | None:
    """Resolve common colour names, explicit RGB values, or HSV hue angles."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().casefold()

    hex_match = re.search(r"(?:#|0x)([0-9a-f]{6})\b", text)
    if hex_match:
        raw = hex_match.group(1)
        return tuple(int(raw[offset:offset + 2], 16) for offset in (0, 2, 4))

    rgb_match = re.search(
        r"\brgb\s*\(\s*(\d{1,3})\s*[,;]\s*(\d{1,3})\s*[,;]\s*(\d{1,3})\s*\)",
        text,
    )
    if rgb_match:
        values = tuple(int(part) for part in rgb_match.groups())
        if all(0 <= channel <= 255 for channel in values):
            return values

    hue_match = re.search(
        r"\b(?:hue(?:\s+angle)?|hsv(?:\s+hue)?)\s*[:=]?\s*(-?\d+(?:\.\d+)?)",
        text,
    )
    if hue_match is None:
        hue_match = re.search(
            r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?)?)(?![a-z])",
            text,
        )
    if hue_match is not None:
        try:
            hue = float(hue_match.group(1)) % 360.0
        except (TypeError, ValueError, OverflowError):
            return None
        rgb = colorsys.hsv_to_rgb(hue / 360.0, 0.88, 0.86)
        return tuple(int(round(channel * 255.0)) for channel in rgb)

    words = set(re.findall(r"[a-z]+", text))
    palette = (
        ({"black", "charcoal", "jet", "ink"}, (32, 32, 32)),
        ({"gray", "grey", "silver", "slate", "ash", "neutral"}, (128, 128, 128)),
        ({"white", "ivory", "cream"}, (232, 232, 232)),
        ({"red", "crimson", "scarlet", "ruby", "maroon", "burgundy", "rose"}, (210, 35, 45)),
        ({"orange", "amber", "coral", "salmon"}, (230, 125, 30)),
        ({"yellow", "gold", "lemon"}, (225, 195, 35)),
        ({"green", "lime", "olive", "forest", "emerald", "mint"}, (35, 150, 65)),
        ({"cyan", "turquoise", "teal", "aqua"}, (35, 165, 175)),
        ({"blue", "navy", "indigo", "azure", "cobalt", "sky"}, (35, 80, 190)),
        ({"purple", "violet", "lavender", "plum"}, (125, 55, 165)),
        ({"magenta", "pink", "fuchsia"}, (190, 45, 145)),
        ({"brown", "tan", "beige", "chocolate"}, (130, 85, 45)),
    )
    matches = [rgb for names, rgb in palette if words.intersection(names)]
    return matches[0] if len(matches) == 1 else None


def _panel_legend_duration_unit(value: Any) -> str | None:
    """Return a canonical unit for a pure numeric time-gradient label."""
    text = " ".join(str(value or "").split()).strip()
    match = re.fullmatch(
        r"[+\-−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)\s*"
        r"(?P<unit>milliseconds?|msecs?|ms|seconds?|secs?|s|"
        r"minutes?|mins?|min|hours?|hrs?|h|days?|d)",
        text,
        flags=re.IGNORECASE,
    )
    if match is None:
        return None
    unit = match.group("unit").casefold()
    if unit in {"ms", "msec", "msecs", "millisecond", "milliseconds"}:
        return "ms"
    if unit in {"s", "sec", "secs", "second", "seconds"}:
        return "s"
    if unit in {"min", "mins", "minute", "minutes"}:
        return "min"
    if unit in {"h", "hr", "hrs", "hour", "hours"}:
        return "h"
    if unit in {"d", "day", "days"}:
        return "d"
    return None


def _bind_vlm_panel_legend_identities_to_records(
    records: list[SeriesRecord],
    legend_entries: list[dict[str, Any]],
    task_profile: dict[str, Any] | None = None,
) -> int:
    """Bind Panel legend identities by explicit index, colour, then unique residual."""
    if not records or not legend_entries:
        return 0

    from .semantic_provider import _is_panel_prompt_placeholder_text

    selection = (
        task_profile.get("target_selection")
        if isinstance(task_profile, dict) else {}
    )
    selection = selection if isinstance(selection, dict) else {}
    profile_legend_patterns = selection.get("legend_exclude_patterns")
    duration_labels_by_unit: dict[str, set[str]] = {}
    for item in legend_entries:
        if not isinstance(item, dict) or item.get("entry_kind") != "SERIES_IDENTITY":
            continue
        label = item.get("label")
        if not isinstance(label, str):
            continue
        duration_unit = _panel_legend_duration_unit(label)
        if duration_unit is not None:
            label_key = " ".join(label.casefold().split())
            duration_labels_by_unit.setdefault(duration_unit, set()).add(label_key)
    duration_gradient_units = {
        unit for unit, labels in duration_labels_by_unit.items()
        if len(labels) >= 2
    }

    identity_entries = []
    for item in legend_entries:
        if not isinstance(item, dict) or item.get("entry_kind") != "SERIES_IDENTITY":
            continue
        label = item.get("label")
        if not isinstance(label, str) or _is_panel_prompt_placeholder_text(label):
            continue
        duration_unit = _panel_legend_duration_unit(label)
        allow_duration = bool(
            duration_unit is not None and duration_unit in duration_gradient_units
        )
        if not _is_eligible_panel_legend_text(
            label, profile_legend_patterns, allow_duration=allow_duration,
        ):
            continue
        identity_entries.append(item)
    if not identity_entries:
        return 0
    entry_count = len(identity_entries)

    branch_groups: dict[str, list[int]] = {}
    by_id: dict[str, int] = {}
    for index, record in enumerate(records):
        series_id = str(record.series_id or "")
        if series_id:
            by_id.setdefault(series_id, index)
        match = re.match(r"^(?P<parent>.+)_branch_\d+$", series_id, re.IGNORECASE)
        if match:
            branch_groups.setdefault(match.group("parent"), []).append(index)

    root_by_parent: dict[str, int] = {}
    root_indices = {
        index for index, record in enumerate(records)
        if not re.match(
            r"^.+_branch_\d+$", str(record.series_id or ""), re.IGNORECASE
        )
    }
    for parent_id, branch_indices in branch_groups.items():
        root_index = by_id.get(parent_id)
        if root_index is None:
            root_index = max(
                branch_indices,
                key=lambda item: len(getattr(records[item], "points", None) or []),
            )
        root_by_parent[parent_id] = root_index
        root_indices.add(root_index)

    def canonical_index(index: int) -> int:
        series_id = str(records[index].series_id or "")
        match = re.match(r"^(.+)_branch_\d+$", series_id, re.IGNORECASE)
        if match:
            return root_by_parent.get(match.group(1), index)
        return index

    used_labels = {
        " ".join(str(
            (record.metadata if isinstance(record.metadata, dict) else {}).get("legend_label") or ""
        ).casefold().split())
        for record in records
    }
    used_labels.discard("")
    bound_root_indices = {
        canonical_index(index)
        for index, record in enumerate(records)
        if str(
            (record.metadata if isinstance(record.metadata, dict) else {}).get("legend_label") or ""
        ).strip()
    }

    root_assignments: dict[int, dict[str, Any]] = {}
    fallback_entries: list[dict[str, Any]] = []
    for item in identity_entries:
        label = " ".join(str(item.get("label") or "").split()).strip()
        label_key = " ".join(label.casefold().split())
        if not label or label_key in used_labels:
            continue
        if "matched_series_index" in item:
            matched_index = item.get("matched_series_index")
            if (
                isinstance(matched_index, bool)
                or not isinstance(matched_index, int)
                or not 0 <= matched_index < len(records)
            ):
                # An explicit but invalid index is not silently reinterpreted by colour.
                continue
            root_index = canonical_index(matched_index)
            if root_index in bound_root_indices:
                continue
            root_assignments[root_index] = {
                "text": label,
                "match_method": "MATCHED_SERIES_INDEX",
                "y_axis_side": item.get("y_axis_side"),
            }
            bound_root_indices.add(root_index)
            used_labels.add(label_key)
            continue

        color_rgb = _vlm_color_description_rgb(item.get("color_description"))
        if color_rgb is not None:
            fallback_entries.append({
                "text": label,
                "color_rgb": list(color_rgb),
                "source": "VLM_PANEL_SEMANTIC_READER",
                "y_axis_side": item.get("y_axis_side"),
            })

    # Reduce stitched same-parent branches to one representative before colour
    # matching. Branch identity is inherited only from that representative/parent.
    grouped: dict[tuple[int, int, int], list[int]] = {}
    colors: dict[int, tuple[float, float, float]] = {}
    colorless_roots: set[int] = set()
    for index in sorted(root_indices):
        if index in bound_root_indices:
            continue
        record = records[index]
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        if str(metadata.get("legend_label") or "").strip():
            continue
        color = _record_main_color_rgb(record)
        if color is None:
            colorless_roots.add(index)
            continue
        color_key = tuple(int(round(channel)) for channel in color)
        grouped.setdefault(color_key, []).append(index)
        colors[index] = color

    selected_roots: set[int] = set()
    branch_parent_ids = set(branch_groups)
    for indices in grouped.values():
        parent_indices = [
            index for index in indices
            if str(records[index].series_id or "") in branch_parent_ids
        ]
        if len(parent_indices) == 1:
            selected_roots.add(parent_indices[0])
            continue
        if len(parent_indices) > 1:
            # Independent same-colour multi-branch parents remain ambiguous.
            continue
        with_points = [
            index for index in indices
            if len(getattr(records[index], "points", None) or []) > 0
        ]
        selected_roots.add(
            max(with_points, key=lambda index: len(records[index].points or []))
            if with_points else min(indices)
        )

    tracks = []
    track_to_index: dict[str, int] = {}
    for index in sorted(selected_roots):
        track_id = str(records[index].series_id or f"panel-series-{index + 1}")
        if track_id in track_to_index:
            track_id = f"{track_id}#{index + 1}"
        tracks.append({
            "track_id": track_id,
            "median_source_rgb": list(colors[index]),
        })
        track_to_index[track_id] = index

    colour_assignments = _assign_legend_entries_to_tracks(
        tracks,
        fallback_entries,
        max_color_distance=96.0,
        used_labels=used_labels,
    )
    for track_id, entry in colour_assignments.items():
        index = track_to_index.get(track_id)
        if index is None or index in bound_root_indices:
            continue
        label = " ".join(str(entry.get("text") or "").split()).strip()
        label_key = " ".join(label.casefold().split())
        if not label or label_key in used_labels:
            continue
        root_assignments[index] = {
            "text": label,
            "match_method": "COLOR_TOLERANCE_FALLBACK",
            "y_axis_side": entry.get("y_axis_side"),
        }
        bound_root_indices.add(index)
        used_labels.add(label_key)

    # Never guess unless one distinct unbound curve and one unused identity remain.
    remaining_roots = sorted(
        (selected_roots | colorless_roots) - bound_root_indices
    )
    remaining_labels: dict[str, dict[str, Any]] = {}
    for item in identity_entries:
        label = " ".join(str(item.get("label") or "").split()).strip()
        label_key = " ".join(label.casefold().split())
        if label and label_key not in used_labels:
            remaining_labels.setdefault(label_key, item)
    if len(remaining_roots) == 1 and len(remaining_labels) == 1:
        root_index = remaining_roots[0]
        remaining_entry = next(iter(remaining_labels.values()))
        label = " ".join(str(remaining_entry.get("label") or "").split()).strip()
        label_key = " ".join(label.casefold().split())
        root_assignments[root_index] = {
            "text": label,
            "match_method": "UNIQUE_RESIDUAL",
            "binding_method": "UNIQUE_RESIDUAL",
            "y_axis_side": remaining_entry.get("y_axis_side"),
        }
        bound_root_indices.add(root_index)
        used_labels.add(label_key)

    assigned = 0
    for index, entry in sorted(root_assignments.items()):
        record = records[index]
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        label = str(entry.get("text") or "").strip()
        if not label:
            continue
        record.label = label
        metadata["legend_label"] = label
        metadata["series_context"] = label
        vlm_axis_side = str(entry.get("y_axis_side") or "").strip().upper()
        if vlm_axis_side in {"LEFT", "RIGHT"}:
            metadata["vlm_panel_legend_axis_side"] = {
                "side": vlm_axis_side,
                "source": "VLM_PANEL_SEMANTIC_READER",
            }
        identity_binding = {
            "status": "BOUND",
            "source": "VLM_PANEL_SEMANTIC_READER",
            "match_method": entry.get("match_method"),
            "entry_count": entry_count,
            "sources_available": ["VLM_PANEL_SEMANTIC_READER"],
        }
        if entry.get("binding_method"):
            identity_binding["binding_method"] = entry["binding_method"]
        metadata["legend_identity_binding"] = identity_binding
        record.metadata = metadata
        assigned += 1

    # Every branch of a stitched parent may inherit only that parent's identity,
    # and only when its extracted colour agrees with the established parent colour.
    for parent_id, branch_indices in branch_groups.items():
        root_index = root_by_parent[parent_id]
        candidate_sources = [records[root_index]] + [
            records[index] for index in branch_indices
        ]
        identity_source = next(
            (
                item for item in candidate_sources
                if str(
                    (item.metadata if isinstance(item.metadata, dict) else {}).get("legend_label") or ""
                ).strip()
            ),
            None,
        )
        if identity_source is None:
            continue
        parent_metadata = identity_source.metadata if isinstance(identity_source.metadata, dict) else {}
        parent_label = str(parent_metadata.get("legend_label") or "").strip()
        parent_color = _record_main_color_rgb(identity_source)
        if not parent_label or parent_color is None:
            continue
        parent_binding = parent_metadata.get("legend_identity_binding")
        parent_binding = parent_binding if isinstance(parent_binding, dict) else {}
        inherited_source = str(
            parent_binding.get("source") or "PARENT_BRANCH_IDENTITY_INHERITANCE"
        )
        for branch_index in branch_indices:
            branch_record = records[branch_index]
            if branch_record is identity_source:
                continue
            branch_metadata = branch_record.metadata if isinstance(branch_record.metadata, dict) else {}
            if str(branch_metadata.get("legend_label") or "").strip():
                continue
            branch_color = _record_main_color_rgb(branch_record)
            if branch_color is None or math.dist(parent_color, branch_color) > 12.0:
                continue
            branch_record.label = parent_label
            branch_metadata["legend_label"] = parent_label
            branch_metadata["series_context"] = parent_label
            source_axis_assignment = parent_metadata.get("vlm_panel_legend_axis_side")
            if isinstance(source_axis_assignment, dict):
                source_side = str(source_axis_assignment.get("side") or "").upper()
                if source_side in {"LEFT", "RIGHT"}:
                    branch_metadata["vlm_panel_legend_axis_side"] = dict(source_axis_assignment)
            branch_metadata["legend_identity_binding"] = {
                "status": "BOUND",
                "source": inherited_source,
                "match_method": "PARENT_BRANCH_IDENTITY_INHERITANCE",
                "entry_count": entry_count,
                "sources_available": [inherited_source],
                "inherited_from": str(identity_source.series_id or parent_id),
            }
            branch_record.metadata = branch_metadata
    return assigned


_VLM_NUMERIC_UNIT_CLAUSE_PATTERN = re.compile(
    r"^[+\-−]?(?:(?:\d+(?:[.,]\d*)?)|(?:[.,]\d+))"
    r"(?:[eE][+\-]?\d+)?\s*"
    r"[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*"
    r"(?:\s+[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*)*$"
)
_VLM_NUMERIC_UNIT_EXPRESSION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[+\-−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)"
    r"(?:[eE][+\-]?\d+)?\s*"
    r"[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻−+\-{}]*"
    r"(?:\s+[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%/·⋅^⁰¹²³⁴⁵⁶⁷⁸⁹⁻+\-{}]*){0,2}",
    re.IGNORECASE,
)



def _vlm_axis_text_is_numeric_condition(value: Any) -> bool:
    """Recognize numeric operating expressions without treating them as axis units."""
    if not isinstance(value, str) or not value.strip():
        return False
    text = " ".join(value.split())
    statistical_prefix = re.match(
        r"^(?:avg\.?|average|mean|median|std\.?|sd)\b",
        text,
        flags=re.IGNORECASE,
    )
    if statistical_prefix:
        # A statistic label alone is not a condition, but a statistic followed
        # by an explicit numeric value and unit is an annotation, not an axis.
        return bool(
            _VLM_NUMERIC_UNIT_EXPRESSION_PATTERN.search(
                text[statistical_prefix.end():]
            )
        )
    return bool(
        _VLM_NUMERIC_UNIT_CLAUSE_PATTERN.fullmatch(text)
        or _VLM_NUMERIC_UNIT_EXPRESSION_PATTERN.search(text)
    )


def _normalize_vlm_panel_axis_fields(
    axes: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Return normalized axis fields and side annotations without mutating input."""
    axis_values = dict(axes) if isinstance(axes, dict) else {}
    side_conditions: dict[str, list[str]] = {"LEFT": [], "RIGHT": []}

    for side_key in ("left", "right"):
        title_key = f"{side_key}_y_title"
        unit_key = f"{side_key}_y_unit"
        raw_title = axis_values.get(title_key)
        raw_unit = axis_values.get(unit_key)
        title = " ".join(raw_title.split()).strip() if isinstance(raw_title, str) else None
        unit = " ".join(raw_unit.split()).strip() if isinstance(raw_unit, str) else None
        has_explicit_unit_field = bool(unit)
        conditions = side_conditions[side_key.upper()]

        if unit and (
            re.match(r"^[+\-−]?\s*\d", unit)
            or _vlm_axis_text_is_numeric_condition(unit)
        ):
            conditions.append(unit)
            unit = None

        statistical_numeric_title = bool(
            title
            and re.match(
                r"^(?:avg\.?|average|mean|median|std\.?|sd)\b",
                title,
                flags=re.IGNORECASE,
            )
            and _vlm_axis_text_is_numeric_condition(title)
        )
        if title and _vlm_axis_text_is_numeric_condition(title) and not (
            statistical_numeric_title and has_explicit_unit_field
        ):
            conditions.append(title)
            title = None
        elif title:
            parsed_title, embedded_unit = split_axis_label_unit(title)
            if embedded_unit:
                title = parsed_title
                if (
                    re.match(r"^[+\-−]?\s*\d", embedded_unit)
                    or _vlm_axis_text_is_numeric_condition(embedded_unit)
                ):
                    conditions.append(f"{parsed_title} ({embedded_unit})")
                elif not unit:
                    unit = embedded_unit

        axis_values[title_key] = title or None
        axis_values[unit_key] = unit or None

    return axis_values, side_conditions



def _resolve_vlm_panel_axis_sides(
    records: list[SeriesRecord],
    axes: dict[str, Any],
) -> None:
    """Resolve visual curve sides without reusing a different side's calibration."""
    normalized_axes, _ = _normalize_vlm_panel_axis_fields(axes)

    def normalized_unit(value: Any) -> str:
        if not isinstance(value, str):
            return ""
        return "".join(value.casefold().split())

    left_unit = normalized_unit(normalized_axes.get("left_y_unit"))
    right_unit = normalized_unit(normalized_axes.get("right_y_unit"))
    distinct_dual_y_units = bool(
        left_unit and right_unit and left_unit != right_unit
    )

    def clear_previous_axis_values(record: SeriesRecord) -> None:
        # The physical Y values were mapped using the prior calibration. Do not
        # relabel those values with another side's unit without recalibrating them.
        record.y_label = None
        record.y_unit = None
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        metadata.pop("y_axis_title", None)
        metadata.pop("y_axis_unit", None)
        y_calibration = metadata.get("y_calibration")
        if isinstance(y_calibration, dict):
            y_calibration.pop("unit", None)
        record.metadata = metadata

    def confirmed_curve_side_evidence(record: SeriesRecord) -> bool:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        visual_side_info = metadata.get("vlm_panel_legend_axis_side")
        visual_side = (
            str(visual_side_info.get("side") or "").upper()
            if isinstance(visual_side_info, dict) else ""
        )
        if visual_side in {"LEFT", "RIGHT"}:
            return True

        association = metadata.get("y_axis_text_color_association")
        if not isinstance(association, dict):
            return False
        association_status = str(association.get("status") or "").upper()
        association_side = str(association.get("selected_side") or "").upper()
        return (
            association_status in {"MATCHED", "ASSIGNED_BY_DUAL_AXIS_EXCLUSION"}
            and association_side in {"LEFT", "RIGHT"}
        )

    def assigned_side(record: SeriesRecord) -> str:
        side = str(record.y_axis_side or "").upper()
        if side in {"LEFT", "RIGHT"}:
            return side
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        assignment = metadata.get("series_axis_assignment")
        if isinstance(assignment, dict):
            side = str(assignment.get("selected_side") or "").upper()
            if side in {"LEFT", "RIGHT"}:
                return side
        return side

    calibrated_records = [
        record for record in records if _has_calibrated_physical_xy(record)
    ]
    calibrated_sides = [assigned_side(record) for record in calibrated_records]
    panel_single_side_default = bool(
        calibrated_records
        and all(side in {"LEFT", "RIGHT"} for side in calibrated_sides)
        and len(set(calibrated_sides)) == 1
        and all(
            not confirmed_curve_side_evidence(record)
            for record in calibrated_records
        )
    )

    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        visual_side_info = metadata.get("vlm_panel_legend_axis_side")
        visual_side = (
            str(visual_side_info.get("side") or "").upper()
            if isinstance(visual_side_info, dict) else ""
        )
        previous_side = str(record.y_axis_side or "").upper()
        assignment = metadata.get("series_axis_assignment")
        assignment_side = (
            str(assignment.get("selected_side") or "").upper()
            if isinstance(assignment, dict) else ""
        )
        fallback_side = str(
            metadata.get("target_y_axis_side") or previous_side
        ).upper()
        is_profile_fallback = metadata.get("profile_target_side_fallback") is True
        prior_calibration_side = (
            previous_side if previous_side in {"LEFT", "RIGHT"}
            else assignment_side if assignment_side in {"LEFT", "RIGHT"}
            else fallback_side if is_profile_fallback else previous_side
        )

        association = metadata.get("y_axis_text_color_association")
        association_side = str(association.get("selected_side") or "").upper() if isinstance(association, dict) else ""
        association_status = str(association.get("status") or "").upper() if isinstance(association, dict) else ""
        confirmed_side = visual_side if visual_side in {"LEFT", "RIGHT"} else (
            association_side
            if association_status in {"MATCHED", "ASSIGNED_BY_DUAL_AXIS_EXCLUSION"}
            and association_side in {"LEFT", "RIGHT"} else ""
        )
        if confirmed_side in {"LEFT", "RIGHT"}:
            side_calibrations = metadata.get("y_axis_calibrations")
            side_calibrations = side_calibrations if isinstance(side_calibrations, dict) else {}
            confirmed_calibration = _valid_calibration_dict(side_calibrations.get(confirmed_side))
            previous_y_calibration = _valid_calibration_dict(metadata.get("y_calibration"))
            if confirmed_calibration is None and prior_calibration_side == confirmed_side:
                # Older records may store only the already-assigned panel Y mapping.
                confirmed_calibration = previous_y_calibration
            mapping_mismatch = bool(
                previous_y_calibration is not None
                and (
                    abs(float(previous_y_calibration["slope"]) - float(confirmed_calibration["slope"])) > 1e-9
                    or abs(float(previous_y_calibration["intercept"]) - float(confirmed_calibration["intercept"])) > 1e-7
                    or (
                        previous_y_calibration.get("unit")
                        and confirmed_calibration.get("unit")
                        and str(previous_y_calibration.get("unit")).casefold()
                        != str(confirmed_calibration.get("unit")).casefold()
                    )
                )
            ) if confirmed_calibration is not None else False
            mismatch = bool(
                (prior_calibration_side in {"LEFT", "RIGHT"} and prior_calibration_side != confirmed_side)
                or mapping_mismatch
            )
            if mismatch:
                clear_previous_axis_values(record)
                metadata = record.metadata if isinstance(record.metadata, dict) else metadata
            if confirmed_calibration is not None:
                needs_remap = mismatch or _valid_calibration_dict(metadata.get("y_calibration")) is None or any(
                    getattr(point, "y", None) is None for point in (record.points or [])
                )
                if needs_remap:
                    slope, intercept = float(confirmed_calibration["slope"]), float(confirmed_calibration["intercept"])
                    for point in record.points or []:
                        try:
                            pixel_y = float(point.pixel_y)
                        except (AttributeError, TypeError, ValueError, OverflowError):
                            continue
                        if math.isfinite(pixel_y):
                            point.y = slope * pixel_y + intercept
                    metadata["y_calibration"] = dict(confirmed_calibration)
                    metadata["y_calibration_side"] = confirmed_side
                    resolution_status = "RECALIBRATED_TO_CONFIRMED_SIDE"
                else:
                    resolution_status = "RESOLVED_BY_VLM_LEGEND" if visual_side else "RESOLVED_BY_AXIS_TEXT_COLOR_ASSOCIATION"
                record.y_axis_side = confirmed_side
                axis_assignment = metadata.get("series_axis_assignment")
                axis_assignment = dict(axis_assignment) if isinstance(axis_assignment, dict) else {}
                axis_assignment.update({"status": "ASSIGNED", "selected_side": confirmed_side, "reason": None})
                metadata["series_axis_assignment"] = axis_assignment
                metadata["calibration_side_mismatch"] = False
                metadata["dual_y_axis_side_resolution"] = {
                    "status": resolution_status, "side": confirmed_side,
                    "calibration_side_mismatch": False,
                    "calibration_side_before_resolution": prior_calibration_side,
                }
            else:
                record.y_axis_side = confirmed_side
                metadata["calibration_side_mismatch"] = True
                metadata["dual_y_axis_side_resolution"] = {
                    "status": "CONFIRMED_SIDE_CALIBRATION_UNAVAILABLE",
                    "side": confirmed_side, "calibration_side_mismatch": True,
                    "calibration_side_before_resolution": prior_calibration_side,
                }
        elif (
            distinct_dual_y_units
            and not confirmed_curve_side_evidence(record)
            and prior_calibration_side in {"LEFT", "RIGHT"}
        ):
            available_sides = None
            if isinstance(assignment, dict):
                available_sides = assignment.get("available_sides")
            if not isinstance(available_sides, (list, tuple, set)):
                y_axis_calibrations = metadata.get("y_axis_calibrations")
                available_sides = (
                    list(y_axis_calibrations)
                    if isinstance(y_axis_calibrations, dict) else []
                )
            normalized_available_sides = {
                str(side).upper() for side in available_sides
                if str(side).upper() in {"LEFT", "RIGHT"}
            }
            single_side_default = (
                normalized_available_sides == {prior_calibration_side}
                or panel_single_side_default
            )
            if single_side_default:
                clear_previous_axis_values(record)
                record.y_axis_side = "UNASSIGNED"
                metadata["dual_y_axis_side_resolution"] = {
                    "status": "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE",
                    "distinct_dual_y_units_single_side_blocked": True,
                    "calibration_side_mismatch": True,
                    "calibration_side_before_resolution": prior_calibration_side,
                }
        record.metadata = metadata



def _backfill_vlm_panel_axis_fields(
    records: list[SeriesRecord],
    axes: dict[str, Any],
    *,
    side_conditions: dict[str, list[str]] | None = None,
) -> list[SeriesRecord]:
    """Backfill normalized axis labels/units and route annotations to conditions."""
    axis_values, normalized_side_conditions = _normalize_vlm_panel_axis_fields(axes)
    # Preserve the legacy backfill contract for direct callers: normalization
    # itself is side-effect-free, while backfill publishes the cleaned fields
    # on its mutable axes mapping for downstream filters and diagnostics.
    if isinstance(axes, dict):
        axes.update(axis_values)
    if isinstance(side_conditions, dict):
        side_conditions = {
            side: [
                value for value in values
                if isinstance(value, str) and value.strip()
            ] if isinstance(values, (list, tuple)) else []
            for side in ("LEFT", "RIGHT")
            for values in [side_conditions.get(side)]
        }
    else:
        side_conditions = normalized_side_conditions

    panel_condition_texts = list(dict.fromkeys(
        value for values in side_conditions.values() for value in values
    ))
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        if panel_condition_texts:
            contexts = metadata.get("condition_contexts")
            contexts = dict(contexts) if isinstance(contexts, dict) else {}
            for context_key in ("PANEL_OCR", "PANEL"):
                existing = str(contexts.get(context_key) or "").strip()
                existing_lines = {
                    " ".join(line.casefold().split())
                    for line in existing.splitlines() if line.strip()
                }
                additions = []
                for value in panel_condition_texts:
                    normalized = " ".join(value.casefold().split())
                    if normalized not in existing_lines:
                        additions.append(value)
                        existing_lines.add(normalized)
                contexts[context_key] = "\n".join(
                    item for item in (existing, *additions) if item
                )
            metadata["condition_contexts"] = contexts
        record.metadata = metadata

        vlm_axis_titles = metadata.get("vlm_panel_axis_titles")
        vlm_axis_titles = dict(vlm_axis_titles) if isinstance(vlm_axis_titles, dict) else {}
        for axis_side in ("LEFT", "RIGHT"):
            axis_key = axis_side.lower()
            vlm_axis_titles[axis_side] = {
                "title": axis_values.get(f"{axis_key}_y_title"),
                "unit": axis_values.get(f"{axis_key}_y_unit"),
                "source": "VLM_PANEL_SEMANTIC_READER",
            }
        metadata["vlm_panel_axis_titles"] = vlm_axis_titles
        record.metadata = metadata

        side = str(getattr(record, "y_axis_side", "") or "").upper()
        side_key = "left" if side == "LEFT" else "right" if side == "RIGHT" else None
        axis_resolution = metadata.get("dual_y_axis_side_resolution")
        axis_resolution = axis_resolution if isinstance(axis_resolution, dict) else {}
        calibration_side_mismatch = (
            axis_resolution.get("calibration_side_mismatch") is True
        )
        if side_key is not None and not calibration_side_mismatch:
            title = axis_values.get(f"{side_key}_y_title")
            unit = axis_values.get(f"{side_key}_y_unit")
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            panel_axis_titles = metadata.get("panel_axis_titles")
            panel_axis_titles = panel_axis_titles if isinstance(panel_axis_titles, dict) else {}
            existing_panel_axis = panel_axis_titles.get(side)
            existing_panel_axis = (
                existing_panel_axis if isinstance(existing_panel_axis, dict) else {}
            )
            deterministic_evidence = metadata.get("deterministic_y_axis_evidence")
            deterministic_evidence = (
                deterministic_evidence
                if isinstance(deterministic_evidence, dict) else {}
            )
            if side not in deterministic_evidence:
                deterministic_title = (
                    str(record.y_label or "").strip()
                    or str(metadata.get("y_axis_title") or "").strip()
                    or str(existing_panel_axis.get("title") or "").strip()
                    or None
                )
                deterministic_unit = (
                    str(record.y_unit or "").strip()
                    or str(metadata.get("y_axis_unit") or "").strip()
                    or str(existing_panel_axis.get("unit") or "").strip()
                    or None
                )
                deterministic_evidence[side] = {
                    "title": deterministic_title,
                    "unit": deterministic_unit,
                    "target_y_axis_side": metadata.get("target_y_axis_side"),
                }
            metadata["deterministic_y_axis_evidence"] = deterministic_evidence

            if isinstance(title, str) and title.strip() and not str(record.y_label or "").strip():
                record.y_label = title.strip()
            if isinstance(unit, str) and unit.strip() and not str(record.y_unit or "").strip():
                record.y_unit = unit.strip()

            vlm_axis_titles = metadata.get("vlm_panel_axis_titles")
            vlm_axis_titles = vlm_axis_titles if isinstance(vlm_axis_titles, dict) else {}
            vlm_axis_titles[side] = {
                "title": title.strip() if isinstance(title, str) else None,
                "unit": unit.strip() if isinstance(unit, str) else None,
                "source": "VLM_PANEL_SEMANTIC_READER",
            }
            metadata["vlm_panel_axis_titles"] = vlm_axis_titles
            if side not in panel_axis_titles:
                panel_axis_titles[side] = dict(vlm_axis_titles[side])
            metadata["panel_axis_titles"] = panel_axis_titles

            y_calibration = metadata.get("y_calibration")
            if isinstance(y_calibration, dict) and unit and not y_calibration.get("unit"):
                y_calibration["unit"] = unit.strip()

            record.metadata = metadata

        if isinstance(axis_values.get("x_title"), str) and axis_values["x_title"].strip():
            if not str(record.x_label or "").strip():
                record.x_label = axis_values["x_title"].strip()
        if isinstance(axis_values.get("x_unit"), str) and axis_values["x_unit"].strip():
            if not str(record.x_unit or "").strip():
                record.x_unit = axis_values["x_unit"].strip()

    return records


def _filter_vlm_non_target_axis_records(
    records: list[SeriesRecord],
    axes: dict[str, Any],
    task_profile: dict[str, Any],
) -> list[SeriesRecord]:
    """Apply profile exclusions without deleting deterministic target-axis evidence."""
    selection = task_profile.get("target_selection")
    selection = selection if isinstance(selection, dict) else {}
    patterns = [
        *(selection.get("exclude_axis_title_patterns") or []),
        *(selection.get("panel_exclude_y_axis_patterns") or []),
    ]
    if not patterns:
        return records

    target_patterns = [
        *(selection.get("y_axis_patterns") or []),
        *(selection.get("y_axis_title_patterns") or []),
    ]
    expected_units = selection.get("expected_units") or []
    axes = axes if isinstance(axes, dict) else {}

    def matches_any(value: str, candidates: list[Any]) -> bool:
        for pattern in candidates:
            try:
                if re.search(str(pattern), value, flags=re.IGNORECASE):
                    return True
            except re.error:
                continue
        return False

    kept: list[SeriesRecord] = []
    for record in records:
        side = str(getattr(record, "y_axis_side", "") or "").upper()
        side_key = "left" if side == "LEFT" else "right" if side == "RIGHT" else None
        vlm_side_text = ""
        if side_key is not None:
            vlm_side_text = " ".join(
                str(axes.get(f"{side_key}_y_{field}") or "")
                for field in ("title", "unit")
            )
        record_y_label = str(record.y_label or "").strip()
        record_y_unit = str(record.y_unit or "").strip()
        record_y_label_unit = " ".join(
            value for value in (record_y_label, record_y_unit) if value
        )
        side_text = " ".join(
            part for part in (vlm_side_text, record_y_label_unit) if part
        )
        excluded_by = None
        for pattern in patterns:
            try:
                if re.search(str(pattern), side_text, flags=re.IGNORECASE):
                    excluded_by = str(pattern)
                    break
            except re.error:
                continue

        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        deterministic_by_side = metadata.get("deterministic_y_axis_evidence")
        deterministic_by_side = (
            deterministic_by_side if isinstance(deterministic_by_side, dict) else {}
        )
        deterministic_axis = deterministic_by_side.get(side)
        deterministic_axis = (
            deterministic_axis if isinstance(deterministic_axis, dict) else None
        )
        side_axis_titles = metadata.get("panel_axis_titles")
        side_axis_titles = side_axis_titles if isinstance(side_axis_titles, dict) else {}
        prior_axis = side_axis_titles.get(side, {})
        prior_axis = prior_axis if isinstance(prior_axis, dict) else {}
        deterministic_titles = (
            [str(deterministic_axis.get("title") or "").strip()]
            if deterministic_axis is not None else [
                record_y_label,
                str(metadata.get("y_axis_title") or "").strip(),
                str(prior_axis.get("title") or "").strip(),
            ]
        )
        deterministic_units = (
            [str(deterministic_axis.get("unit") or "").strip()]
            if deterministic_axis is not None else [record_y_unit]
        )
        title_matches_target = any(
            title and matches_any(title, target_patterns)
            for title in deterministic_titles
        )
        unit_matches_expected = any(
            unit and matches_any(unit, expected_units)
            for unit in deterministic_units
        )
        vlm_axis_titles = metadata.get("vlm_panel_axis_titles")
        vlm_axis_titles = vlm_axis_titles if isinstance(vlm_axis_titles, dict) else {}
        vlm_axis = vlm_axis_titles.get(side, {})
        vlm_axis = vlm_axis if isinstance(vlm_axis, dict) else {}
        vlm_title_matches_target = bool(
            vlm_axis.get("title")
            and matches_any(str(vlm_axis.get("title")), target_patterns)
        )
        vlm_unit_matches_expected = bool(
            vlm_axis.get("unit")
            and matches_any(str(vlm_axis.get("unit")), expected_units)
        )
        axis_resolution = metadata.get("dual_y_axis_side_resolution")
        axis_resolution = axis_resolution if isinstance(axis_resolution, dict) else {}
        calibration_side_mismatch = (
            axis_resolution.get("calibration_side_mismatch") is True
        )
        vlm_target_evidence = (
            vlm_title_matches_target and vlm_unit_matches_expected
            and not calibration_side_mismatch
        )
        if calibration_side_mismatch:
            title_matches_target = False
            unit_matches_expected = False
        target_side_value = (
            deterministic_axis.get("target_y_axis_side")
            if deterministic_axis is not None else metadata.get("target_y_axis_side")
        )
        confirmed_target_side = (
            not calibration_side_mismatch
            and side in {"LEFT", "RIGHT"}
            and str(target_side_value or "").upper() == side
        )
        has_clear_non_target_unit = bool(
            expected_units
            and any(deterministic_units)
            and not unit_matches_expected
        )
        deterministic_target_evidence = (
            (title_matches_target and unit_matches_expected)
            or (confirmed_target_side and not has_clear_non_target_unit)
            or vlm_target_evidence
        )

        if excluded_by is not None and deterministic_target_evidence:
            metadata["panel_semantic_axis_exclusion"] = {
                "status": (
                    "RETAINED_VLM_TARGET_EVIDENCE"
                    if vlm_target_evidence and not (
                        (title_matches_target and unit_matches_expected)
                        or (confirmed_target_side and not has_clear_non_target_unit)
                    ) else "RETAINED_DETERMINISTIC_TARGET_EVIDENCE"
                ),
                "vlm_target_evidence": vlm_target_evidence,
                "conflicting_pattern": excluded_by,
                "axis_side": side,
                "axis_text": side_text,
                "target_title_match": title_matches_target,
                "expected_unit_match": unit_matches_expected,
                "confirmed_target_side": confirmed_target_side,
            }
            record.metadata = metadata
            kept.append(record)
            continue

        if excluded_by is not None:
            metadata["panel_semantic_axis_exclusion"] = {
                "status": "EXCLUDED_BY_PROFILE_PATTERN",
                "pattern": excluded_by,
                "axis_side": side,
                "axis_text": side_text,
            }
            record.metadata = metadata
            continue

        metadata["panel_semantic_axis_exclusion"] = {
            "status": "RETAINED",
            "axis_side": side,
            "axis_text": side_text,
        }
        record.metadata = metadata
        kept.append(record)
    return kept


def _panel_was_explicitly_excluded_by_profile(panel: Any) -> bool:
    """Respect a prior Panel-level rejection before considering semantic signals."""
    if not isinstance(panel, dict):
        return False
    rejected_statuses = {
        "SKIPPED_NON_TARGET_SIBLING_PANEL",
        "REJECTED_BY_TASK_PROFILE",
    }
    return any(
        str(panel.get(key) or "").strip().upper() in rejected_statuses
        for key in ("status", "profile_filter_status", "profile_layout_decision")
    )


def _profile_selects_panel_for_extracted_records(
    records: list[SeriesRecord],
    *,
    figure_level_selected: bool,
    panel_count: int,
    panel_label_profile_selected: bool,
) -> bool:
    """Select a figure-matched Panel when any extracted curve can be semantically resolved."""
    dual_axis_profile_rescue = bool(
        figure_level_selected
        and any(
            _has_calibrated_physical_xy(record)
            or has_vlm_axis_side_candidates(record)
            for record in records
        )
    )
    return bool(
        (figure_level_selected and (panel_count <= 1 or panel_label_profile_selected))
        or dual_axis_profile_rescue
    )


def _read_and_apply_panel_semantics(
    records: list[SeriesRecord],
    provider: Any,
    task_profile: dict[str, Any],
    panel_image_path: Path | None,
    call_state: dict[str, int],
    max_calls: int,
    *,
    profile_selected: bool,
) -> tuple[list[SeriesRecord], dict[str, Any]]:
    """Run one fail-closed Panel read and persist an outcome for every record."""
    started_at = time.perf_counter()
    result: dict[str, Any] = {
        "status": "SKIPPED",
        "reason": "NO_ELIGIBLE_PANEL",
        "attempted": False,
    }

    def finish(output_records: list[SeriesRecord] | None = None):
        elapsed_s = round(max(0.0, time.perf_counter() - started_at), 3)
        result["elapsed_s"] = elapsed_s
        for record in records:
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            diagnostic = metadata.get("panel_semantics")
            diagnostic = dict(diagnostic) if isinstance(diagnostic, dict) else {}
            diagnostic.update({
                "status": result.get("status", "SKIPPED"),
                "reason": result.get("reason"),
                "elapsed_s": elapsed_s,
                "attempted": bool(result.get("attempted")),
            })
            error_type = result.get("error_type")
            if error_type:
                diagnostic["error_type"] = str(error_type)[:80]
            else:
                diagnostic.pop("error_type", None)
            error_detail = result.get("error_detail")
            if isinstance(error_detail, str) and error_detail:
                diagnostic["error_detail"] = error_detail[:120]
            else:
                diagnostic.pop("error_detail", None)
            metadata["panel_semantics"] = diagnostic
            record.metadata = metadata
        return (records if output_records is None else output_records), result

    if not profile_selected or not records or panel_image_path is None:
        return finish()
    from .semantic_provider import NullSemanticProvider
    reader = getattr(provider, "read_panel_semantics", None)
    if isinstance(provider, NullSemanticProvider) or not callable(reader):
        result["reason"] = "PANEL_READER_NOT_ENABLED"
        return finish()
    valid_records = [
        record for record in records
        if (
            _has_calibrated_physical_xy(record)
            or has_vlm_axis_side_candidates(record)
        )
        and not (
            isinstance(record.metadata, dict)
            and (record.metadata.get("branch_identity_dedup") or {}).get("status")
            == "QUARANTINED_DUPLICATE_FRAGMENT"
        )
    ]
    if not valid_records:
        result["reason"] = "NO_CALIBRATED_PHYSICAL_SERIES"
        return finish()

    anonymous = False
    missing_unit = any(not str(record.y_unit or "").strip() for record in valid_records)
    sides = {
        str(getattr(record, "y_axis_side", "") or "").upper()
        for record in valid_records
        if str(getattr(record, "y_axis_side", "") or "").upper() in {"LEFT", "RIGHT"}
    }
    for record in valid_records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        binding = metadata.get("legend_identity_binding")
        binding = binding if isinstance(binding, dict) else {}
        label = str(metadata.get("legend_label") or "").strip()
        if not label or binding.get("entry_count", 0) == 0:
            anonymous = True
            break

    slot_specs = task_profile.get("condition_slots", [])
    panel_slot_names = {
        str(slot.get("slot_name") or slot.get("name") or "")
        for slot in slot_specs if isinstance(slot, dict)
        and str(slot.get("inheritance_scope", slot.get("scope", "paper"))).casefold()
        in {"panel", "figure"}
    } if isinstance(slot_specs, list) else set()
    missing_panel_condition = False
    for record in valid_records:
        bindings = record.metadata.get("condition_bindings") if isinstance(record.metadata, dict) else {}
        bindings = bindings if isinstance(bindings, dict) else {}
        if any(
            not isinstance(bindings.get(name), dict)
            or bindings[name].get("status") in {"NOT_REPORTED", "CONFLICTING_EVIDENCE"}
            for name in panel_slot_names if name
        ):
            missing_panel_condition = True
            break

    side_titles = {}
    for side in sides:
        side_records = [record for record in valid_records if str(record.y_axis_side).upper() == side]
        side_titles[side] = any(
            str(record.y_label or "").strip()
            or str((record.metadata if isinstance(record.metadata, dict) else {}).get("y_axis_title") or "").strip()
            for record in side_records
        )
    dual_axis_ambiguity = len(sides) > 1 and not all(side_titles.values())
    target_selection = task_profile.get("target_selection")
    target_selection = target_selection if isinstance(target_selection, dict) else {}
    excluded_title_patterns = [
        *(target_selection.get("exclude_axis_title_patterns") or []),
        *(target_selection.get("panel_exclude_y_axis_patterns") or []),
    ]
    short_axis_title_needs_rescue = False
    if any(_has_calibrated_physical_xy(record) for record in valid_records):
        for record in valid_records:
            title = str(record.y_label or "").strip()
            if not title:
                metadata = record.metadata if isinstance(record.metadata, dict) else {}
                title = str(metadata.get("y_axis_title") or "").strip()
            compact_title = "".join(character for character in title if character.isalnum())
            explicitly_excluded = False
            for pattern in excluded_title_patterns:
                try:
                    if title and re.search(str(pattern), title, flags=re.IGNORECASE):
                        explicitly_excluded = True
                        break
                except re.error:
                    continue
            if not explicitly_excluded and len(compact_title) <= 4:
                short_axis_title_needs_rescue = True
                break
    unresolved_y_candidates = any(
        has_vlm_axis_side_candidates(record)
        and not _has_calibrated_physical_xy(record)
        for record in valid_records
    )
    if not (
        anonymous or missing_unit or dual_axis_ambiguity or missing_panel_condition
        or short_axis_title_needs_rescue or unresolved_y_candidates
    ):
        result["reason"] = "NO_SEMANTIC_GAP"
        return finish()
    if max_calls <= 0 or call_state.get("calls", 0) >= max_calls:
        result["reason"] = "PANEL_CALL_BUDGET_EXHAUSTED"
        return finish()

    try:
        if not Path(panel_image_path).is_file():
            result["reason"] = "PANEL_IMAGE_UNAVAILABLE"
            return finish()
        image_path = Path(panel_image_path)
        if image_path.suffix.casefold() != ".png":
            try:
                from PIL import Image
                png_path = image_path.with_name(image_path.stem + "_semantic.png")
                with Image.open(image_path) as source_image:
                    source_image.convert("RGB").save(png_path, format="PNG")
                image_path = png_path
            except Exception as exc:
                result.update({
                    "status": "FAILED",
                    "reason": "PANEL_PNG_CONVERSION_FAILED",
                    "error_type": type(exc).__name__,
                })
                return finish()
        summary = _panel_series_visual_summary(valid_records)
        call_state["calls"] = call_state.get("calls", 0) + 1
        result["attempted"] = True
        payload = reader(image_path, summary)
    except Exception as exc:
        _LOGGER.warning(
            "Panel semantic read failed; retaining CV result (%s)",
            type(exc).__name__,
        )
        result.update({
            "status": "FAILED",
            "reason": "PANEL_READER_FAILURE",
            "error_type": type(exc).__name__,
        })
        return finish()

    if not isinstance(payload, dict):
        provider_error_type = getattr(provider, "last_panel_error_type", None)
        provider_error_status = getattr(provider, "last_panel_error_status", None)
        safe_error_types = {
            "TimeoutError", "ConnectionError", "RuntimeError",
            "ValueError", "TypeError", "OSError",
        }
        is_invalid_response = provider_error_status == "INVALID_RESPONSE"
        if is_invalid_response:
            from .semantic_provider import _safe_panel_error_detail
            provider_error_detail = getattr(provider, "last_panel_error_detail", None)
            result["error_detail"] = _safe_panel_error_detail(
                provider_error_detail
                if isinstance(provider_error_detail, str) and provider_error_detail
                else provider_error_type or "Panel response rejected"
            )
        result.update({
            "status": "INVALID_RESPONSE" if is_invalid_response else "FAILED",
            "reason": (
                "PANEL_READER_INVALID_RESPONSE"
                if is_invalid_response else "PANEL_READER_ABSTAINED"
            ),
            "error_type": (
                provider_error_type
                if provider_error_type in safe_error_types
                else "ProviderAbstained"
            ),
        })
        return finish()

    try:
        from .semantic_provider import parse_panel_semantics_payload
        payload = parse_panel_semantics_payload(payload)
    except Exception as exc:
        from .semantic_provider import _safe_panel_error_detail
        result.update({
            "status": "INVALID_RESPONSE",
            "reason": "PANEL_READER_INVALID_RESPONSE",
            "error_type": type(exc).__name__,
            "error_detail": _safe_panel_error_detail(exc),
        })
        return finish()

    legend_entries = payload.get("legend_entries", [])
    assigned = _bind_vlm_panel_legend_identities_to_records(
        valid_records, legend_entries, task_profile=task_profile,
    )
    axes, side_conditions = _normalize_vlm_panel_axis_fields(
        payload.get("axes", {})
    )
    expected_x_range, expected_y_range = _task_profile_expected_axis_ranges(task_profile)
    records = _dedupe_same_named_branch_records(
        records, expected_x_range, expected_y_range,
    )
    _resolve_vlm_panel_axis_sides(records, axes)
    valid_records = [
        record for record in records
        if _has_calibrated_physical_xy(record)
        and not (
            isinstance(record.metadata, dict)
            and (record.metadata.get("branch_identity_dedup") or {}).get("status")
            == "QUARANTINED_DUPLICATE_FRAGMENT"
        )
    ]
    _backfill_vlm_panel_axis_fields(
        valid_records, axes, side_conditions=side_conditions,
    )
    filtered_records = _filter_vlm_non_target_axis_records(records, axes, task_profile)
    inline_text = "\n".join(
        item["text"] for item in payload.get("inline_conditions", [])
        if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip()
    )
    panel_legend_labels = sorted({
        str((record.metadata if isinstance(record.metadata, dict) else {}).get("legend_label") or "").strip()
        for record in filtered_records
        if str((record.metadata if isinstance(record.metadata, dict) else {}).get("legend_label") or "").strip()
    }, key=str.casefold)
    usage_metadata = _semantic_usage_metadata(provider)
    for record in filtered_records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        contexts = metadata.get("condition_contexts")
        contexts = dict(contexts) if isinstance(contexts, dict) else {}
        contexts["PANEL_LEGEND"] = "\n".join(panel_legend_labels)
        if inline_text:
            existing_ocr = str(contexts.get("PANEL_OCR") or "").strip()
            if inline_text not in existing_ocr:
                contexts["PANEL_OCR"] = "\n".join(
                    value for value in (existing_ocr, inline_text) if value
                )
            existing_panel = str(contexts.get("PANEL") or "").strip()
            if inline_text not in existing_panel:
                contexts["PANEL"] = "\n".join(
                    value for value in (existing_panel, inline_text) if value
                )
        label = str(metadata.get("legend_label") or "").strip()
        if label:
            contexts["SERIES"] = label
        metadata["condition_contexts"] = contexts
        metadata["panel_semantics"] = {
            "legend_identity_bindings": assigned,
            "inline_condition_text": [item for item in inline_text.splitlines() if item],
            "axis_fields": dict(axes) if isinstance(axes, dict) else {},
        }
        if usage_metadata is not None:
            metadata["semantic_usage"] = usage_metadata
        record.metadata = metadata
        _prepare_semantic_condition_bindings(record, task_profile, contexts)

    result.update({
        "status": "READ",
        "reason": None,
        "legend_identity_bindings": assigned,
        "retained_series_count": len(filtered_records),
        "excluded_series_count": len(records) - len(filtered_records),
    })
    return finish(filtered_records)


def _apply_panel_semantic_condition_fallback_for_mode(
    semantic_mode: str,
    records: list[SeriesRecord],
    task_profile: dict,
    provider: Any,
) -> None:
    """Run one verified attribution per pending-slot/public-context group in a Panel."""
    if semantic_mode not in {"openai-compatible", "opencode-cli"} or not records:
        return

    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    for record in records:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        deterministic = metadata.get("condition_bindings")
        if not isinstance(deterministic, dict):
            contexts = metadata.get("condition_contexts")
            deterministic, pending = _prepare_semantic_condition_bindings(
                record, task_profile,
                contexts if isinstance(contexts, dict) else {},
            )
        else:
            pending = {
                name for name, binding in deterministic.items()
                if isinstance(binding, dict)
                and binding.get("status") in {"NOT_REPORTED", "CONFLICTING_EVIDENCE"}
            }
        if not pending:
            continue

        contexts = metadata.get("condition_contexts")
        contexts = contexts if isinstance(contexts, dict) else {}
        public_contexts = {
            key: contexts.get(key)
            for key in ("PAPER", "FIGURE", "PANEL", "PANEL_OCR")
        }
        paper_text = public_contexts.get("PAPER")
        if isinstance(paper_text, str) and paper_text:
            pending_slots = [
                slot for slot in task_profile.get("condition_slots", [])
                if isinstance(slot, dict) and slot.get("slot_name") in pending
            ]
            public_contexts["PAPER"] = _excerpt_context_for_pending_slots(
                paper_text, pending_slots,
            )
        context_blocks = _semantic_condition_blocks(public_contexts)
        normalized_context_blocks = tuple(
            (block["scope"], normalize_condition_text(block["text"]))
            for block in context_blocks
        )
        pending_key = tuple(sorted(pending))
        group_key = (pending_key, normalized_context_blocks)
        group = groups.setdefault(group_key, {
            "pending": set(pending),
            "context_blocks": context_blocks,
            "records": [],
        })
        group["records"].append(record)

    # Do not spend VLM time on a Panel that cannot yield a calibrated physical curve.
    if not any(_has_calibrated_physical_xy(record) for record in records):
        for record in records:
            if isinstance(record.metadata, dict):
                record.metadata.setdefault("semantic_condition_attributions", [])
        return

    for group in groups.values():
        pending = group["pending"]
        subset_profile = dict(task_profile)
        subset_profile["condition_slots"] = [
            slot for slot in task_profile.get("condition_slots", [])
            if isinstance(slot, dict) and slot.get("slot_name") in pending
        ]
        context_blocks = group["context_blocks"]
        usage_metadata = None
        try:
            raw = provider.attribute_conditions(subset_profile, context_blocks)
            usage_metadata = _semantic_usage_metadata(provider)
            from .semantic_provider import verify_semantic_evidence
            verified = verify_semantic_evidence(raw or [], task_profile, context_blocks)
        except Exception as exc:
            usage_metadata = _semantic_usage_metadata(provider)
            for record in group["records"]:
                if usage_metadata is not None:
                    record.metadata["semantic_usage"] = usage_metadata
                record.metadata["semantic_condition_attributions"] = [{
                    "status": "ABSTAIN", "reason_code": type(exc).__name__,
                }]
            continue

        for record in group["records"]:
            if usage_metadata is not None:
                record.metadata["semantic_usage"] = usage_metadata
            deterministic = record.metadata.get("condition_bindings")
            if not isinstance(deterministic, dict):
                deterministic, _ = _prepare_semantic_condition_bindings(
                    record, task_profile, record.metadata.get("condition_contexts", {}),
                )
            record_pending = {
                name for name, binding in deterministic.items()
                if isinstance(binding, dict)
                and binding.get("status") in {"NOT_REPORTED", "CONFLICTING_EVIDENCE"}
            }
            _apply_verified_semantic_condition_attributions(
                record, deterministic, record_pending, verified,
            )

def _apply_semantic_condition_fallback_for_mode(
    semantic_mode: str,
    record: SeriesRecord,
    task_profile: dict,
    contexts: dict[str, Any],
    provider: Any,
) -> dict[str, Any]:
    """Run the verified fallback for every explicitly enabled semantic backend."""
    if semantic_mode not in {"openai-compatible", "opencode-cli"}:
        existing = record.metadata.get("condition_bindings")
        return existing if isinstance(existing, dict) else {}
    return _apply_semantic_condition_fallback(
        record, task_profile, contexts, provider,
    )


def _semantic_panel_for_label(
    assessment: Any,
    panel_label: Any,
    panel_index: int,
    panel_count: int,
) -> Any:
    def key(value: Any) -> str:
        return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())
    target = key(panel_label)
    for item in getattr(assessment, "panels", ()):
        if target and key(getattr(item, "label", "")) == target:
            return item
    panels = getattr(assessment, "panels", ())
    if len(panels) == panel_count and 0 < panel_index <= len(panels):
        return panels[panel_index - 1]
    return None


def _semantic_profile_signal(assessment: Any) -> dict[str, Any]:
    matched = bool(getattr(assessment, "matches_target", False))
    axis_text = " ".join(
        str(value)
        for axis in (
            getattr(assessment, "x_axis", None),
            getattr(assessment, "y_axis", None),
        )
        if axis is not None
        for value in (
            getattr(axis, "quantity", None),
            getattr(axis, "unit", None),
        )
        if value
    )
    reason_code = str(getattr(assessment, "reason_code", "SEMANTIC_ASSESSMENT"))
    return {
        "status": "SEMANTIC_ASSESSED",
        "reason": reason_code,
        "positive_match": matched,
        "has_positive_match": matched,
        "has_primary_target_match": matched,
        "normalized_text": axis_text,
        "evidence": [{
            "source": "SEMANTIC_PROVIDER",
            "reason_code": reason_code,
            "confidence": float(getattr(assessment, "confidence", 0.0)),
        }],
        "semantic_provider": True,
    }


def _create_semantic_provider(
    semantic_mode: str,
    task_profile: Any,
    options: dict,
):
    """Construct the explicitly selected optional semantic provider."""
    if semantic_mode == "none":
        from .semantic_provider import get_default_semantic_provider
        return get_default_semantic_provider()
    if semantic_mode not in {"openai-compatible", "opencode-cli"}:
        raise ValueError(f"Unsupported semantic provider: {semantic_mode}")
    if not isinstance(task_profile, dict):
        raise ValueError("The semantic provider requires a Task Profile")
    if options.get("semantic_provider_instance") is not None:
        return options["semantic_provider_instance"]
    try:
        if semantic_mode == "openai-compatible":
            from .semantic_provider import OpenAICompatibleSemanticProvider
            return OpenAICompatibleSemanticProvider(
                base_url=options.get("semantic_base_url"),
                model=options.get("semantic_model"),
                timeout_s=options.get("semantic_timeout_s"),
            )
        from .semantic_provider import OpencodeCliSemanticProvider
        return OpencodeCliSemanticProvider(
            model=options.get("semantic_model"),
            timeout_s=options.get("semantic_timeout_s"),
        )
    except Exception:
        from .semantic_provider import NullSemanticProvider
        return NullSemanticProvider()


def process_paper(input_root: Path, paper_relative: Path, output_root: Path,
                  options: dict | None = None, input_snapshot: PaperSnapshot | None = None) -> dict:
    """Process one paper with lazy pages, compact text context, and immutable inputs."""
    options = dict(options or {})
    vector_scan_cache = options.pop("_sfd_vector_scan_cache", None)
    vector_scan_pdf_paths = options.pop("_sfd_vector_scan_pdf_paths", None)
    vector_axis_page_fallbacks_prepared = bool(
        options.pop("_sfd_vector_axis_page_fallbacks_prepared", False)
    )
    deferred_profile_filter = (
        options.pop("_sfd_deferred_profile_filter", False) is True
    )
    input_root = input_root.resolve()
    output_root = output_root.resolve()
    paper_dir = (input_root / paper_relative).resolve()
    try:
        paper_dir.relative_to(input_root)
    except ValueError as exc:
        raise ValueError("Paper path escapes input root") from exc
    relative_source = paper_dir.relative_to(input_root).as_posix()
    if input_snapshot is not None:
        if input_snapshot.source_dir != relative_source:
            raise ValueError("Supplied input snapshot does not match the requested paper directory")
        snapshot = input_snapshot
    else:
        snapshot = snapshot_paper(paper_dir, input_root)

    task_profile = options.get("task_profile")
    semantic_mode = str(options.get("semantic_provider", "none"))
    semantic_provider = _create_semantic_provider(
        semantic_mode, task_profile, options,
    )
    semantic_figure_call_limit = int(
        options.get("semantic_max_figure_calls_per_paper", 8)
    )
    if semantic_figure_call_limit < 0:
        raise ValueError("semantic_max_figure_calls_per_paper must be non-negative")
    semantic_figure_fallback_policy = str(
        options.get("semantic_figure_fallback_policy", "zero-match-only")
    )
    if semantic_figure_fallback_policy not in {"zero-match-only", "always"}:
        raise ValueError(
            "semantic_figure_fallback_policy must be zero-match-only or always"
        )
    semantic_figure_call_state = {"calls": 0}
    semantic_panel_call_limit = int(options.get("semantic_max_panel_calls", 30))
    if semantic_panel_call_limit < 0:
        raise ValueError("semantic_max_panel_calls must be non-negative")
    semantic_panel_call_state = {"calls": 0}

    layout_backend = str(options.get("layout_backend", "none"))
    layout_dpi = int(options.get("layout_dpi", 200))
    if layout_backend not in {"none", "auto", "yolo", "docling"}:
        raise ValueError(f"Unsupported PDF layout backend: {layout_backend}")
    if layout_dpi < 36 or layout_dpi > 1200:
        raise ValueError("layout_dpi must be between 36 and 1200")
    layout_temp_owner = None
    layout_temp_root = None
    layout_backend_resolved = None
    layout_main_pdf = None
    layout_si_pdfs: list[Path] = []
    preloaded_figures = None
    preloaded_inventory_path = None
    paper_output = output_root / "papers" / snapshot.paper_id
    existing = paper_output / "digitization.json"
    force_reviewed = bool(options.get("force_recompute_reviewed", False))
    stage_state = processing_stage_state(snapshot, paper_dir, output_root, options)
    overrides = stage_state["overrides"]
    thresholds = stage_state["qc_thresholds"]
    stage_fingerprint = stage_state["stage_fingerprint"]
    if existing.is_file():
        old = _json_file(existing)
        accepted = any(s.get("review_state") == "REVIEWED_ACCEPTED" for s in old.get("series", []))
        unchanged = (old.get("input_fingerprint") == snapshot.input_fingerprint
                     and old.get("algorithm_version") == ALGORITHM_VERSION
                     and old.get("stage_fingerprint") == stage_fingerprint)
        if unchanged and not (force_reviewed and accepted):
            cached = _cached_result(paper_output, snapshot, expected_stage_fingerprint=stage_fingerprint)
            if cached:
                cached["artifact_paths"] = {
                    "manifest_path": str(paper_output / "paper_manifest.json"),
                    "bundle_path": str(paper_output / "paper_bundle.json"),
                }
                cached["resource_usage"] = _paper_disk_usage(paper_output)
                return cached
        elif accepted and not force_reviewed:
            locked = _cached_result(paper_output, snapshot, locked=True)
            if locked:
                locked["artifact_paths"] = {
                    "manifest_path": str(paper_output / "paper_manifest.json"),
                    "bundle_path": str(paper_output / "paper_bundle.json"),
                }
                locked["resource_usage"] = _paper_disk_usage(paper_output)
                return locked
            # A broken or mismatched bundle must never cause accepted data to be
            # silently recomputed. Stop and preserve the reviewed files for recovery.
            return {
                "cached": True,
                "snapshot": snapshot.to_dict(),
                "figures": [], "panels": [], "series": [],
                "status": "BLOCKED_REVIEW_LOCKED",
                "job_state": JobState.BLOCKED.value,
                "reason": "REVIEWED_ARTIFACT_INTEGRITY_FAILURE",
                "resource_usage": _paper_disk_usage(paper_output),
            }
    if existing.is_file() and (force_reviewed or not accepted or old.get("input_fingerprint") != snapshot.input_fingerprint
                                or old.get("algorithm_version") != ALGORITHM_VERSION):
        version_key = snapshot.input_fingerprint[:12] + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        version_dir = paper_output / "versions" / f"pre-recompute-{version_key}"
        version_dir.mkdir(parents=True, exist_ok=True)
        for name in ("digitization.json", "paper_manifest.json", "figure_inventory.json", "panel_layout.json"):
            candidate = paper_output / name
            if candidate.is_file():
                shutil.copy2(candidate, version_dir / candidate.name)
        series_dir = paper_output / "series"
        if series_dir.exists():
            shutil.copytree(series_dir, version_dir / "series", dirs_exist_ok=True)
            _safe_rmtree(series_dir)
        evidence_dir = paper_output / "evidence"
        if evidence_dir.exists():
            shutil.copytree(evidence_dir, version_dir / "evidence", dirs_exist_ok=True)
            _safe_rmtree(evidence_dir)
    elif not existing.is_file():
        # A previous worker may have died after streaming panel CSVs but before
        # committing digitization.json. Such partial rows are not resumable truth.
        for partial_name in ("series", "evidence"):
            partial_path = paper_output / partial_name
            if partial_path.exists():
                _safe_rmtree(partial_path)

    if layout_backend != "none":
        preloaded_figures, preloaded_inventory_path = _inventory(paper_dir, snapshot)
        (
            preloaded_figures, generated_inventory_path, layout_temp_owner,
            layout_main_pdf, layout_si_pdfs, layout_backend_resolved,
        ) = _extract_optional_pdf_layout(
            paper_dir, input_root, snapshot, preloaded_figures,
            layout_backend, layout_dpi,
        )
        layout_temp_root = (
            Path(layout_temp_owner.name).resolve() if layout_temp_owner is not None else None
        )
        if generated_inventory_path is not None:
            preloaded_inventory_path = generated_inventory_path

    memory_soft_limit_mb = int(options.get("memory_soft_limit_mb", 1434))
    memory_hard_limit_mb = int(options.get("memory_hard_limit_mb", 1843))
    memory_observations = []
    def check_worker_memory():
        observation = _check_memory_budget(memory_soft_limit_mb, memory_hard_limit_mb)
        memory_observations.append(observation)
        return observation
    render_scale = float(options.get("render_scale", 1.5))
    max_render_pixels = int(options.get("max_render_pixels", 10_240_000))
    max_render_long_edge = int(options.get("max_render_long_edge", 3200))
    temp_disk_limit_mb = int(options.get("temp_disk_limit_mb", 2048))
    check_worker_memory()
    context = PaperContextIndex.build(
        paper_dir, paper_output / "context",
        memory_budget_bytes=int(options.get("context_memory_budget", 500_000)),
        taxonomy=options.get("domain_taxonomy"),
    )
    paper_condition_text = ""
    if isinstance(task_profile, dict):
        paper_condition_text = "\n".join(
            str(row.get("value") or row.get("snippet") or "")
            for row in context.search("statement", limit=1000)
            if isinstance(row, dict) and (row.get("value") or row.get("snippet"))
        )[:120000]
    context_index_bytes = _directory_size(paper_output / "context")
    if preloaded_figures is None:
        figures_raw, inventory_path = _inventory(paper_dir, snapshot)
    else:
        figures_raw, inventory_path = preloaded_figures, preloaded_inventory_path

    if layout_backend == "none":
        pdf_expected = "main_pdf" not in snapshot.missing_roles
        pdf_path = locate_pdf(paper_dir, input_root, snapshot)
    else:
        main_roles = [
            item for item in snapshot.artifacts
            if item.role == "main_pdf" and not _looks_like_si_pdf(item.path)
        ]
        pdf_expected = bool(
            main_roles or (
                snapshot.resolved_main_pdf
                and not _looks_like_si_pdf(snapshot.resolved_main_pdf)
            )
        )
        pdf_path = layout_main_pdf

    vector_scan_cache = vector_scan_cache if isinstance(vector_scan_cache, dict) else {}
    vector_scan_pdf_paths = (
        vector_scan_pdf_paths if isinstance(vector_scan_pdf_paths, dict) else {}
    )
    si_pdf_path = vector_scan_pdf_paths.get("SI")
    if si_pdf_path is None and layout_si_pdfs:
        try:
            si_pdf_path = Path(layout_si_pdfs[0]).resolve()
        except (OSError, RuntimeError, TypeError, ValueError):
            si_pdf_path = None
    if si_pdf_path is None:
        try:
            si_source_figure = next(
                (
                    item for item in figures_raw
                    if isinstance(item, dict) and _profile_source_uses_si_pdf(item)
                ),
                {"doc_type": "SI"},
            )
            si_pdf_path = _resolve_si_pdf_path(
                paper_dir, input_root, si_source_figure, snapshot, pdf_path,
            )
        except Exception:
            si_pdf_path = None
    for doc_role, candidate_pdf in (("MAIN", pdf_path), ("SI", si_pdf_path)):
        if vector_scan_pdf_paths.get(doc_role) is not None or candidate_pdf is None:
            continue
        try:
            vector_scan_pdf_paths[doc_role] = Path(candidate_pdf).resolve()
        except (OSError, RuntimeError, TypeError, ValueError):
            continue
    if (
        not vector_axis_page_fallbacks_prepared
        and isinstance(task_profile, dict)
        and isinstance(task_profile.get("target_selection"), dict)
        and task_profile["target_selection"].get("allow_axis_title_override") is True
    ):
        try:
            from .scheduler import _append_vector_axis_page_fallbacks
            _append_vector_axis_page_fallbacks(
                figures_raw, task_profile,
                {
                    "MAIN": vector_scan_pdf_paths.get("MAIN") or pdf_path,
                    "SI": vector_scan_pdf_paths.get("SI") or si_pdf_path,
                },
                vector_scan_cache,
            )
        except Exception:
            pass
    (
        semantic_figure_profile_matches,
        _semantic_figure_eligible_indices,
        semantic_figure_selected_indices,
    ) = _semantic_figure_budget_selection(
        figures_raw,
        task_profile,
        paper_dir,
        layout_temp_root,
        semantic_figure_call_limit,
        fallback_policy=semantic_figure_fallback_policy,
        snapshot=snapshot,
        input_root=input_root,
        main_pdf_path=pdf_path,
        vector_scan_cache=vector_scan_cache,
        vector_scan_pdf_paths=vector_scan_pdf_paths,
        deferred_profile_filter=deferred_profile_filter,
    )
    semantic_figure_fallback_skipped = (
        semantic_figure_fallback_policy == "zero-match-only"
        and any(
            isinstance(match, dict) and match.get("status") == "MATCHED"
            for match in semantic_figure_profile_matches.values()
        )
    )
    semantic_figures_for_pass1 = [
        {
            "figure_id": safe_id(str(item.get("figure_id") or item.get("id") or f"Figure{index}")),
            "caption": item.get("caption") or item.get("title"),
        }
        for index, item in enumerate(figures_raw, 1) if isinstance(item, dict)
    ]
    semantic_pass1 = build_semantic_pass1(
        snapshot.paper_id, semantic_figures_for_pass1, context,
        taxonomy=options.get("domain_taxonomy"),
    )
    pdf_integrity_issue = pdf_path is None and pdf_expected
    if pdf_integrity_issue:
        snapshot.warnings.append("MAIN_PDF_CHANGED_OR_UNAVAILABLE_AFTER_SNAPSHOT")
        if "main_pdf" not in snapshot.missing_roles:
            snapshot.missing_roles.append("main_pdf")
        for source in snapshot.external_sources:
            if source.get("status") in {"HASH_VERIFIED", "HASH_COMPUTED_NO_EXPECTED_SHA256"}:
                source["status"] = "CHANGED_AFTER_SNAPSHOT"
    pdf_sha256 = None
    if pdf_path is not None:
        resolved_pdf = pdf_path.resolve()
        pdf_sha256 = next(
            (artifact.sha256 for artifact in snapshot.artifacts
             if artifact.role == "main_pdf"
             and (input_root / artifact.path).resolve() == resolved_pdf),
            None,
        )
        if pdf_sha256 is None:
            pdf_sha256 = next(
                (str(source.get("sha256")) for source in snapshot.external_sources
                 if source.get("status") in {"HASH_VERIFIED", "HASH_COMPUTED_NO_EXPECTED_SHA256"}
                 and source.get("sha256")),
                None,
            )

    figures: list[dict] = []
    panels: list[dict] = []
    series: list[SeriesRecord] = []
    marker_series_candidates: list[dict[str, Any]] = []
    marker_extraction_diagnostics: list[dict[str, Any]] = []
    review_needed = pdf_integrity_issue or "main_pdf" in snapshot.missing_roles
    backend = None
    native_evidence_by_page: dict[int, dict] = {}
    native_vector_frame_candidates_by_page: dict[int, list[list[float]]] = {}
    si_pdf_hashes_by_figure: dict[str, dict[str, Any]] = {}
    panel_comparison_items: list[dict[str, Any]] = []
    panel_segmentation_temp_owner: tempfile.TemporaryDirectory | None = None
    panel_segmentation_temp_root: Path | None = None
    for figure_index, source_figure in enumerate(figures_raw, 1):
        if not isinstance(source_figure, dict):
            continue
        figure_id = safe_id(str(source_figure.get("figure_id") or source_figure.get("id") or f"Figure{figure_index}"))
        page_number = source_figure.get("page") or source_figure.get("page_number")
        source_doc_type = str(source_figure.get("doc_type") or source_figure.get("document_role") or "MAIN").strip().upper()
        is_main_pdf_figure = not _profile_source_uses_si_pdf(source_figure)
        if not is_main_pdf_figure:
            source_doc_type = "SI"
        si_pdf_path = (
            _resolve_si_pdf_path(
                paper_dir, input_root, source_figure, snapshot, pdf_path,
            )
            if not is_main_pdf_figure else None
        )
        target_pdf_path = pdf_path if is_main_pdf_figure else si_pdf_path
        target_pdf_sha256 = pdf_sha256 if is_main_pdf_figure else None
        target_pdf_integrity_status = (
            "CHANGED_AFTER_SNAPSHOT" if is_main_pdf_figure and pdf_integrity_issue
            else "HASH_VERIFIED" if is_main_pdf_figure and target_pdf_sha256 is not None
            else "NOT_AVAILABLE"
        )
        if not is_main_pdf_figure and si_pdf_path is not None:
            try:
                target_pdf_sha256 = sha256_file(si_pdf_path)
            except OSError:
                target_pdf_path = None
                snapshot.warnings.append(f"SI_PDF_HASH_UNAVAILABLE:{figure_id}")
                review_needed = True
            else:
                target_pdf_integrity_status = "HASH_COMPUTED_NO_EXPECTED_SHA256"
                si_pdf_hashes_by_figure[figure_id] = {
                    "path": si_pdf_path,
                    "sha256": target_pdf_sha256,
                }
        figure = {
            "paper_id": snapshot.paper_id,
            "figure_id": figure_id, "page": int(page_number) if page_number else None,
            "source_doc_type": source_doc_type,
            "source_asset_status": source_figure.get("image_asset_status"),
            "source_pdf_integrity_status": target_pdf_integrity_status,
            "source_image_asset_path": source_figure.get("image_path"),
            **({"_layout_image_source": source_figure.get("_layout_image_source")} if source_figure.get("_layout_image_source") else {}),
            "source_image_asset_sha256": source_figure.get("image_asset_sha256"),
            "source_image_asset_id": source_figure.get("image_asset_id"),
            "source_media_asset_metadata": source_figure.get("media_asset_metadata"),
            "source_bbox": source_figure.get("bbox") or source_figure.get("bounding_box"),
            "source_bbox_role": (
                "PDF_LAYOUT_BBOX" if source_figure.get("image_asset_status") == "PDF_LAYOUT_TEMP_ASSET"
                else "UPSTREAM_EVIDENCE_INDEX_BBOX_UNRESOLVED"
                if source_figure.get("image_asset_status") else "UPSTREAM_FIGURE_BBOX"
            ),
            "caption": source_figure.get("caption") or source_figure.get("title"),
            "shared_legends": source_figure.get("shared_legends") or source_figure.get("legend") or [],
            "technique": source_figure.get("technique"), "domain": source_figure.get("domain"),
        }
        if source_figure.get("source") not in (None, ""):
            figure["source"] = str(source_figure["source"])
        if isinstance(figure["shared_legends"], str):
            figure["shared_legends"] = [{"text": figure["shared_legends"], "scope": "FIGURE"}]
        figures.append(figure)
        if pdf_path and figure["page"] and is_main_pdf_figure:
            page_number_int = int(figure["page"])
            if page_number_int not in native_evidence_by_page:
                try:
                    if backend is None:
                        backend = PdfiumBackend()
                    with backend.open(pdf_path) as doc:
                        with doc.page(page_number_int) as native_page:
                            native_payload = native_page.inspect_native_objects(
                                max_objects=5000, max_total_path_segments=12000,
                                max_segments_per_path=1500,
                            )
                    native_path = paper_output / "evidence" / f"page_{page_number_int:04d}_native.json"
                    if _within_paper_disk_budget(paper_output, temp_disk_limit_mb, context_index_bytes):
                        atomic_write_json(native_path, native_payload)
                        native_artifact = native_path.relative_to(paper_output).as_posix()
                        native_hash = sha256_file(native_path)
                    else:
                        native_artifact = None
                        native_hash = None
                    native_evidence_by_page[page_number_int] = {
                        "artifact": native_artifact,
                        "sha256": native_hash,
                        "status": "STORED" if native_artifact else "EVIDENCE_DISK_BUDGET_EXCEEDED",
                        "object_inventory_status": native_payload.get("object_inventory_status"),
                        "object_count": native_payload.get("object_count"),
                        "object_type_counts": native_payload.get("object_type_counts", {}),
                        "path_segment_count": native_payload.get("path_segment_count", 0),
                        "native_text_preview": native_payload.get("native_text", "")[:3000],
                    }
                    native_vector_frame_candidates_by_page[page_number_int] = (
                        _native_vector_frame_candidates(native_payload)
                    )
                except Exception as exc:
                    native_vector_frame_candidates_by_page[page_number_int] = []
                    native_evidence_by_page[page_number_int] = {
                        "status": "NATIVE_EVIDENCE_UNAVAILABLE",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
        figure_profile_match = semantic_figure_profile_matches.get(
            figure_index, {},
        )
        source_profile_match_reason = source_figure.get("profile_match_reason")
        figure["profile_match_reason"] = (
            "RASTER_AXIS_TITLE_MATCH"
            if source_profile_match_reason == "RASTER_AXIS_TITLE_MATCH"
            else figure_profile_match.get("reason") or source_profile_match_reason
        )
        figure["vector_axis_scan_used"] = bool(
            source_figure.get("vector_axis_scan_used")
            or figure_profile_match.get("reason") == "VECTOR_AXIS_TITLE_MATCH"
        )
        matched_target_y_side = (
            figure_profile_match.get("target_y_axis_side")
            if figure_profile_match.get("status") == "MATCHED" else None
        )
        target_y_axis_side = matched_target_y_side or source_figure.get("target_y_axis_side")
        if target_y_axis_side in {"LEFT", "RIGHT", "BOTH"}:
            figure["target_y_axis_side"] = target_y_axis_side
        if figure_profile_match.get("status") == "MATCHED":
            figure["profile_layout_decision"] = "DETERMINISTIC_PROFILE_MATCH"
        profile_matched_panel_labels = {
            str(value).strip().upper()
            for value in figure_profile_match.get("matched_panel_labels", [])
            if value not in (None, "")
        }
        panel_sources = _figure_panels(source_figure)
        figure_layout_ocr_evidence: list[dict] = []
        figure_layout_image_path: Path | None = None
        profile_rejection_gate_applies = (
            layout_temp_root is not None and isinstance(task_profile, dict)
        )
        profile_allows_pdf_render = (
            not profile_rejection_gate_applies
            or figure_profile_match.get("status") == "MATCHED"
        )
        has_profile_or_bbox_evidence = (
            figure_profile_match.get("status") == "MATCHED"
            or bool(source_figure.get("bbox") or source_figure.get("bounding_box"))
        )
        try:
            page_number_int = int(figure.get("page") or 0)
        except (TypeError, ValueError, OverflowError):
            page_number_int = 0
        try:
            target_pdf_available = (
                target_pdf_path is not None
                and Path(target_pdf_path).is_file()
            )
        except (OSError, RuntimeError, TypeError, ValueError):
            target_pdf_available = False
        if (
            len(panel_sources) == 1
            and panel_sources[0].get("segmentation_provenance") == "SINGLE_PANEL_FALLBACK"
            and not source_figure.get("image_path")
            and not source_figure.get("_layout_image_source")
            and profile_allows_pdf_render
            and has_profile_or_bbox_evidence
            and target_pdf_available
            and page_number_int >= 1
        ):
            try:
                if panel_segmentation_temp_owner is None:
                    panel_segmentation_temp_owner = tempfile.TemporaryDirectory(
                        prefix="sfd-panel-segmentation-",
                    )
                    panel_segmentation_temp_root = Path(
                        panel_segmentation_temp_owner.name
                    ).resolve()
                figure_layout_image_path = _render_pdf_page_bbox_to_png(
                    target_pdf_path,
                    page_number_int,
                    source_figure.get("bbox") or source_figure.get("bounding_box"),
                    panel_segmentation_temp_root / f"figure_{figure_index:05d}.png",
                    dpi=layout_dpi,
                    max_render_pixels=max_render_pixels,
                    max_render_long_edge=max_render_long_edge,
                )
            except Exception:
                figure_layout_image_path = None

        if (
            len(panel_sources) == 1
            and panel_sources[0].get("segmentation_provenance") == "SINGLE_PANEL_FALLBACK"
            and (
                source_figure.get("image_path")
                or source_figure.get("_layout_image_source")
                or figure_layout_image_path is not None
            )
        ):
            figure_image = figure_layout_image_path or _source_figure_image_path(
                paper_dir, source_figure, layout_temp_root,
            )
            if figure_image is not None:
                try:
                    # OCR boxes are useful layout evidence: axis titles, ticks and
                    # subfigure labels can otherwise bridge otherwise empty
                    # inter-panel whitespace in geometric projections. Reuse
                    # this one full-figure OCR pass for each resulting crop.
                    if options.get("ocr"):
                        try:
                            from .ocr import run_ocr
                            figure_layout_ocr_evidence = run_ocr(figure_image)
                        except Exception as ocr_exc:
                            snapshot.warnings.append(
                                f"OCR_LAYOUT_PROBE_FAILED:{figure_id}:{type(ocr_exc).__name__}"
                            )
                    # Always inspect the complete figure for multiple panel frames
                    # before accepting any one large rectangle as the only plot.
                    native_frame_candidates = (
                        native_vector_frame_candidates_by_page.get(
                            int(figure["page"]), []
                        )
                        if figure.get("page") and is_main_pdf_figure else []
                    )
                    vector_frame_boxes = _native_vector_frame_boxes_for_image(
                        native_frame_candidates, source_figure, figure_image
                    )
                    segmentation = detect_panel_regions(
                        figure_image,
                        ocr_rows=figure_layout_ocr_evidence or None,
                        caption=figure.get("caption"),
                        vector_frame_boxes=vector_frame_boxes or None,
                    )
                    figure["panel_segmentation"] = segmentation
                    if segmentation.get("status") == "REJECTED_BODY_TEXT_REGION":
                        body_text_diagnostic = (
                            segmentation.get("body_text_rejection_diagnostic") or {}
                        )
                        figure["panel_processing_status"] = (
                            "SKIPPED_REJECTED_BODY_TEXT_REGION"
                        )
                        figure["panel_processing_diagnostic"] = {
                            "status": "REJECTED_BODY_TEXT_REGION",
                            "reason": body_text_diagnostic.get("reason")
                            or "HIGH_TEXT_LINE_COVERAGE_WITHOUT_FIGURE_OR_DRAWING_ANCHOR",
                            "evidence": body_text_diagnostic,
                        }
                        snapshot.warnings.append(
                            f"FIGURE_SKIPPED_BODY_TEXT_REGION:{figure_id}:"
                            f"{body_text_diagnostic.get('reason', 'BODY_TEXT_GATE_REJECTED')}"
                        )
                        continue
                    if segmentation.get("status") == "PROVISIONAL_PANELS_DETECTED":
                        panel_sources = segmentation["panels"]
                    elif segmentation.get("status") == "SINGLE_PLOT_FRAME_DETECTED":
                        frame_box = segmentation.get("plot_frame_bbox_pixels")
                        if isinstance(frame_box, list) and len(frame_box) == 4:
                            panel_sources = [{
                                "panel_id": "auto-single-frame",
                                "plot_box": frame_box,
                                "segmentation_provenance": "AUTO_SINGLE_PLOT_FRAME_CANDIDATE",
                                "segmentation_status": "SINGLE_PLOT_FRAME_RETAINED",
                            }]
                            figure["panel_segmentation"] = {
                                "status": "SINGLE_PANEL_FRAME_RETAINED",
                                "reason": "ONE_SUPPORTED_PLOT_FRAME",
                                "plot_frame_detection": segmentation.get("plot_frame_detection"),
                                "plot_frame_bbox_pixels": frame_box,
                            }
                    else:
                        whole_plot = detect_plot_box(figure_image)
                        if whole_plot.get("status") == "PROVISIONAL_PLOT_BOX":
                            panel_sources = [{
                                "panel_id": "auto-whole-frame",
                                "plot_box": whole_plot.get("pixel_bbox"),
                                "segmentation_provenance": "AUTO_SINGLE_PLOT_FRAME_FALLBACK",
                                "segmentation_status": "SINGLE_PLOT_FRAME_RETAINED",
                            }]
                            figure["panel_segmentation"] = {
                                "status": "SINGLE_PANEL_FRAME_RETAINED",
                                "reason": "ONE_PLOT_FRAME_FALLBACK_AFTER_MULTI_PANEL_SCAN",
                                "plot_detection": whole_plot,
                                "multi_panel_detection": segmentation,
                            }
                except OptionalDependencyError as exc:
                    figure["panel_segmentation"] = {
                        "status": "UNAVAILABLE", "reason": str(exc),
                    }

        figure_semantic_assessment = None
        figure_semantic_budget_exhausted = False
        semantic_image_path = None
        if semantic_mode in {"openai-compatible", "opencode-cli"} and isinstance(task_profile, dict):
            semantic_image_path = _source_figure_image_path(
                paper_dir, source_figure, layout_temp_root,
            )
            image_available = False
            try:
                image_available = (
                    semantic_image_path is not None and semantic_image_path.is_file()
                )
            except OSError:
                image_available = False

            should_assess_figure = _should_assess_semantic_figure(
                task_profile, figure_profile_match,
                image_available=image_available,
            )
            if should_assess_figure and semantic_figure_fallback_skipped:
                figure["semantic_assessment"] = {
                    "status": "SKIPPED",
                    "reason_code": (
                        "SEMANTIC_FIGURE_FALLBACK_SKIPPED_DETERMINISTIC_MATCH_PRESENT"
                    ),
                }
                figure["semantic_decision"] = "SKIPPED_DETERMINISTIC_MATCH_PRESENT"
            elif should_assess_figure:
                image_bytes = None
                if semantic_mode == "openai-compatible":
                    try:
                        image_bytes = semantic_image_path.read_bytes()
                    except OSError:
                        image_bytes = None
                    image_available = image_bytes is not None

                if image_available:
                    semantic_ocr_text = "\n".join(
                        str(row.get("text") or row.get("txt") or row.get("label") or "")
                        for row in figure_layout_ocr_evidence if isinstance(row, dict)
                    )
                    budget_selected = (
                        semantic_figure_call_limit == 0
                        or figure_index in semantic_figure_selected_indices
                    )
                    if not budget_selected:
                        figure_semantic_budget_exhausted = True
                    else:
                        figure_semantic_assessment, attempted = (
                            _assess_semantic_figure_with_budget(
                                semantic_provider,
                                task_profile,
                                str(figure.get("caption") or ""),
                                semantic_ocr_text,
                                semantic_mode=semantic_mode,
                                image_path=semantic_image_path,
                                image_bytes=image_bytes,
                                call_state=semantic_figure_call_state,
                                max_calls=semantic_figure_call_limit,
                            )
                        )
                        figure_semantic_budget_exhausted = not attempted

                    if figure_semantic_budget_exhausted:
                        figure["semantic_assessment"] = {
                            "status": "SKIPPED",
                            "reason_code": "SEMANTIC_FIGURE_BUDGET_EXHAUSTED",
                            "max_figure_calls_per_paper": semantic_figure_call_limit,
                        }
                        figure["semantic_decision"] = "SKIPPED_SEMANTIC_FIGURE_BUDGET"
                        snapshot.warnings.append(
                            f"SEMANTIC_FIGURE_BUDGET_EXHAUSTED:{figure_id}:"
                            f"{semantic_figure_call_limit}"
                        )
                    else:
                        usage_metadata = _semantic_usage_metadata(semantic_provider)
                        if usage_metadata is not None:
                            figure["semantic_usage"] = usage_metadata

                        if figure_semantic_assessment is not None:
                            assessment_payload = (
                                figure_semantic_assessment.to_dict()
                                if hasattr(figure_semantic_assessment, "to_dict")
                                else dict(figure_semantic_assessment)
                                if isinstance(figure_semantic_assessment, dict) else None
                            )
                            if assessment_payload is not None:
                                figure["semantic_assessment"] = assessment_payload
                            if getattr(figure_semantic_assessment, "status", None) == "ASSESSED":
                                positive_panel_assessments = [
                                    item for item in getattr(figure_semantic_assessment, "panels", ())
                                    if getattr(item, "matches_target", False)
                                ]
                                if (
                                    getattr(figure_semantic_assessment, "matches_target", None) is False
                                    and not positive_panel_assessments
                                ):
                                    figure["semantic_decision"] = "REJECTED_NON_TARGET"
                                    snapshot.warnings.append(
                                        f"SEMANTIC_FIGURE_REJECTED:{figure_id}"
                                    )
                                    continue
                        else:
                            figure["semantic_assessment"] = {
                                "status": "ABSTAIN",
                                "reason_code": "PROVIDER_FAILURE",
                            }

        if (layout_temp_root is not None or deferred_profile_filter) and isinstance(task_profile, dict):
            semantic_decided = (
                figure_semantic_assessment is not None
                and getattr(figure_semantic_assessment, "status", None) == "ASSESSED"
            )
            if (
                not semantic_decided
                and figure_profile_match.get("status") != "MATCHED"
            ):
                figure["profile_layout_decision"] = "REJECTED_BY_TASK_PROFILE"
                snapshot.warnings.append(
                    f"PDF_LAYOUT_FIGURE_OUT_OF_PROFILE_SCOPE:{figure_id}"
                )
                continue
            figure["profile_layout_decision"] = (
                "SEMANTIC_BUDGET_SKIPPED_DETERMINISTIC_FALLBACK"
                if figure_semantic_budget_exhausted
                else "SEMANTIC_MATCH" if semantic_decided
                else "DETERMINISTIC_PROFILE_MATCH"
            )

        figure_axis_donors: list[dict[str, Any]] = []
        panel_processing_order = sorted(enumerate(panel_sources, 1), key=panel_bottom_sort_key)
        for panel_index, source_panel in panel_processing_order:
            panel = dict(source_panel)
            panel_id = safe_id(str(panel.get("panel_id") or panel.get("id") or panel.get("label") or panel_index))
            panel["panel_id"] = panel_id
            figure_sibling_plot_boxes = [
                plot_box for sibling in panel_sources
                if sibling is not source_panel
                if (plot_box := figure_plot_box_from_panel(sibling)) is not None
            ]
            if target_y_axis_side in {"LEFT", "RIGHT"}:
                panel["target_y_axis_side"] = target_y_axis_side
            bbox = panel.get("bbox") or panel.get("bounding_box")
            if bbox is None and not source_figure.get("image_asset_status"):
                bbox = source_figure.get("bbox") or source_figure.get("bounding_box")
            panel_specific_image = bool(
                panel.get("image_path") or source_figure.get("image_path")
                or source_figure.get("_layout_image_source")
            )
            panel_path = _layout_temp_image_path(
                source_figure, layout_temp_root,
            ) or _safe_local_file(
                paper_dir, panel.get("image_path") or source_figure.get("image_path")
            )
            panel_bbox_pixels = panel.get("bbox")
            if (
                figure_layout_image_path is not None
                and str(panel.get("segmentation_provenance") or "").startswith("AUTO_")
                and isinstance(panel_bbox_pixels, (list, tuple))
                and len(panel_bbox_pixels) == 4
            ):
                panel_path = figure_layout_image_path
            saved_crop = None
            crop_mapping = None
            auto_panel_bbox = panel.get("segmentation_provenance") in {
                "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                "AUTO_PLOT_FRAME_CANDIDATE_SEGMENTATION",
            }
            if panel_path and bbox and (not panel_specific_image or auto_panel_bbox):
                if _within_paper_disk_budget(paper_output, temp_disk_limit_mb, context_index_bytes):
                    saved_crop = _crop_local_image(
                        panel_path, bbox, paper_output / "evidence" / f"{figure_id}_{panel_id}.png")
                    if saved_crop is not None:
                        crop_mapping = _source_image_crop_mapping(panel_path, bbox, saved_crop)
            elif panel_path:
                try:
                    source_image_bytes = int(panel_path.stat().st_size)
                except OSError:
                    source_image_bytes = -1
                if source_image_bytes >= 0 and _within_paper_disk_budget(
                    paper_output, temp_disk_limit_mb, context_index_bytes,
                    additional_bytes=source_image_bytes,
                ):
                    suffix = panel_path.suffix.lower()
                    if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
                        suffix = ".img"
                    evidence_image = (
                        paper_output / "evidence" / f"{figure_id}_{panel_id}{suffix}"
                    )
                    saved_crop = _copy_image_asset_to_evidence(
                        panel_path, evidence_image,
                        expected_sha256=figure.get("source_image_asset_sha256"),
                    )
                    if saved_crop is not None:
                        try:
                            from PIL import Image
                            with Image.open(panel_path) as source_image:
                                identity_bbox = (0, 0, source_image.width, source_image.height)
                            crop_mapping = _source_image_crop_mapping(
                                panel_path, identity_bbox, saved_crop
                            )
                        except (OSError, ImportError):
                            crop_mapping = None
                    if saved_crop is None:
                        figure["source_asset_status"] = "COPY_FAILED_OR_HASH_CHANGED_AFTER_INVENTORY"
                        source_figure["image_asset_status"] = (
                            "COPY_FAILED_OR_HASH_CHANGED_AFTER_INVENTORY"
                        )
            if (
                saved_crop is None
                and target_pdf_path
                and figure["page"]
                and _may_use_source_pdf_bbox_fallback(source_figure, panel)
                and _within_paper_disk_budget(paper_output, temp_disk_limit_mb, context_index_bytes)
            ):
                if backend is None:
                    backend = PdfiumBackend()
                with backend.open(target_pdf_path) as doc:
                    page_number_int = int(figure["page"])
                    page_is_available = 1 <= page_number_int <= len(doc)
                    if page_is_available:
                        with doc.page(page_number_int) as pdf_page:
                            page_width, page_height = pdf_page.size
                            safe_scale = _bounded_render_scale(
                                render_scale, page_width, page_height,
                                max_render_pixels, max_render_long_edge,
                            )
                            safe_scale = max(0.25, safe_scale)
                            rendered = pdf_page.render(scale=safe_scale)
                            try:
                                coords = _normalize_bbox(bbox, rendered.width, rendered.height)
                                if coords:
                                    crop = rendered.crop(coords)
                                    saved_crop = paper_output / "evidence" / f"{figure_id}_{panel_id}.png"
                                    saved_crop.parent.mkdir(parents=True, exist_ok=True)
                                    crop.save(saved_crop, format="PNG")
                                    crop.close()
                                    crop_mapping = {
                                        "crop_left_pdf": coords[0] / safe_scale,
                                        "crop_top_pdf": page_height - coords[1] / safe_scale,
                                        "crop_right_pdf": coords[2] / safe_scale,
                                        "crop_bottom_pdf": page_height - coords[3] / safe_scale,
                                        "render_scale": safe_scale,
                                        "page_width_pdf": page_width,
                                        "page_height_pdf": page_height,
                                        "page_rotation_degrees": pdf_page.rotation_degrees,
                                    }
                            finally:
                                rendered.close()
                    elif not is_main_pdf_figure:
                        snapshot.warnings.append(
                            f"SI_PDF_PAGE_OUT_OF_RANGE:{figure_id}:{page_number_int}"
                        )
                        review_needed = True
            check_worker_memory()
            ocr_evidence = []
            below_panel_axis_ocr = []
            ocr_status = {"status": "NOT_REQUESTED"}
            if options.get("ocr"):
                if (
                    saved_crop
                    and figure_layout_ocr_evidence
                    and auto_panel_bbox
                    and isinstance(bbox, (list, tuple))
                    and len(bbox) == 4
                ):
                    # Localize full-figure OCR polygons into the saved panel crop.
                    # The crop is an unscaled pixel slice of the source image.
                    x0, y0, x1, y1 = [float(value) for value in bbox]
                    for row in figure_layout_ocr_evidence:
                        if not isinstance(row, dict):
                            continue
                        polygon = row.get("polygon")
                        if not isinstance(polygon, list) or len(polygon) < 4:
                            continue
                        try:
                            points = [
                                [float(point[0]), float(point[1])]
                                for point in polygon
                                if isinstance(point, (list, tuple)) and len(point) >= 2
                            ]
                            if len(points) < 4:
                                continue
                            center_x = sum(point[0] for point in points) / len(points)
                            center_y = sum(point[1] for point in points) / len(points)
                        except (TypeError, ValueError, OverflowError, IndexError):
                            continue
                        if x0 <= center_x < x1 and y0 <= center_y < y1:
                            localized = dict(row)
                            localized["polygon"] = [
                                [point[0] - x0, point[1] - y0]
                                for point in points
                            ]
                            ocr_evidence.append(localized)
                    (
                        sibling_panel_bboxes,
                        sibling_plot_frame_bboxes,
                    ) = _sibling_panel_axis_boundary_bboxes(
                        panel_sources, source_panel,
                    )
                    below_panel_axis_ocr = _collect_below_panel_axis_ocr_rows(
                        figure_layout_ocr_evidence,
                        bbox,
                        sibling_panel_bboxes,
                        plot_frame_sibling_bboxes=sibling_plot_frame_bboxes,
                    )
                    ocr_status = {
                        "status": "FIGURE_OCR_REUSED" if ocr_evidence else "FIGURE_OCR_EMPTY_FOR_PANEL",
                        "record_count": len(ocr_evidence),
                        "source": "FULL_FIGURE_OCR",
                    }
                if saved_crop and not ocr_evidence:
                    try:
                        from .ocr import run_ocr
                        ocr_evidence = run_ocr(saved_crop)
                        ocr_status = {
                            "status": "SUCCEEDED" if ocr_evidence else "SUCCEEDED_EMPTY",
                            "record_count": len(ocr_evidence),
                            "source": "PANEL_CROP_OCR",
                        }
                    except Exception as exc:
                        error_message = str(exc).strip() or "No error message supplied."
                        ocr_status = {
                            "status": "FAILED",
                            "error_type": type(exc).__name__,
                            "message": error_message[:500],
                        }
                        snapshot.warnings.append(
                            f"OCR_FAILED:{figure_id}/{panel_id}:{type(exc).__name__}"
                        )
                        review_needed = True
                elif not saved_crop:
                    ocr_status = {
                        "status": "NOT_RUN",
                        "reason": "NO_SAVED_PANEL_IMAGE",
                    }
            native_summary = (
                native_evidence_by_page.get(int(figure["page"]))
                if figure["page"] and is_main_pdf_figure else None
            )
            native_file_path = (
                paper_output / native_summary["artifact"]
                if native_summary and native_summary.get("artifact") else None
            )
            panel_label = _panel_caption_label(panel, panel_index, figure)
            semantic_panel_assessment = (
                _semantic_panel_for_label(
                    figure_semantic_assessment, panel_label,
                    panel_index, len(panel_sources),
                )
                if figure_semantic_assessment is not None else None
            )
            # Panel-level semantic assessments are metadata only. Deterministic
            # OCR matching remains the sole source of profile_ocr_evidence.
            panel_profile_ocr_match = None
            panel_axis_match_source = None
            panel_target_y_axis_label = None
            raster_axis_ocr = (
                figure.get("axis_strip_ocr")
                if isinstance(figure.get("axis_strip_ocr"), dict) else {}
            )
            has_raster_axis_ocr = raster_axis_ocr.get("status") == "MATCHED"
            figure_axis_hints = (
                figure.get("axis_hints")
                if isinstance(figure.get("axis_hints"), dict) else {}
            )
            has_vector_axis_hints = any(
                figure_axis_hints.get(key)
                for key in ("y_left", "y_right", "vector_y_left", "vector_y_right")
            )
            if (
                isinstance(task_profile, dict)
                and (
                    (len(panel_sources) > 1 and options.get("ocr"))
                    or has_raster_axis_ocr
                    or has_vector_axis_hints
                )
            ):
                panel_ocr_texts_for_match = [
                    row.get("text") or row.get("txt") or row.get("label") or ""
                    for row in ocr_evidence if isinstance(row, dict)
                ]
                sided_y_texts = None
                allow_sided_panel_ocr = bool(
                    isinstance(task_profile.get("target_selection"), dict)
                    and task_profile["target_selection"].get("allow_axis_title_override") is True
                )
                if allow_sided_panel_ocr:
                    panel_image_width = None
                    has_ocr_bboxes = any(
                        isinstance(row, dict) and row.get("bbox") is not None
                        for row in ocr_evidence
                    )
                    if has_ocr_bboxes:
                        for image_candidate in (saved_crop, panel_path):
                            if image_candidate is None:
                                continue
                            try:
                                from PIL import Image
                                with Image.open(image_candidate) as panel_image:
                                    panel_image_width = panel_image.width
                                break
                            except (OSError, ImportError, TypeError, ValueError):
                                continue
                    panel_plot_box_for_ocr = (
                        panel.get("plot_box") or panel.get("plot_box_pixels")
                    )
                    sided_y_texts, panel_axis_match_source = _panel_scoped_sided_y_texts(
                        figure, panel, panel_index, len(panel_sources),
                        ocr_evidence, panel_image_width, panel_plot_box_for_ocr,
                    )
                match_kwargs = (
                    {"sided_y_texts": sided_y_texts}
                    if sided_y_texts is not None else {}
                )
                panel_profile_ocr_match = match_panel_ocr_evidence(
                    panel_ocr_texts_for_match, task_profile, **match_kwargs,
                )
                panel_target_y_axis_label = _panel_axis_title_from_match(
                    sided_y_texts, panel_profile_ocr_match, task_profile,
                )
                if panel_target_y_axis_label and panel_axis_match_source is None:
                    panel_axis_match_source = "PANEL_PROFILE_AXIS_MATCH"
            panel_semantic_profile_signal = (
                _semantic_profile_signal(semantic_panel_assessment)
                if semantic_panel_assessment is not None else None
            )
            panel_matched_labels = sorted(
                profile_matched_panel_labels
                | {
                    str(value).strip().upper()
                    for value in panel.get("matched_panel_labels", [])
                    if value not in (None, "")
                }
            )
            axis_ocr_evidence = [*ocr_evidence, *below_panel_axis_ocr]
            extracted = _extract_panel(
                saved_crop, snapshot.paper_id, figure_id, panel_id, panel, figure,
                overrides, context, figure["page"],
                native_summary, ocr_evidence, target_pdf_sha256, snapshot.input_fingerprint,
                native_file_path, crop_mapping, task_profile=task_profile,
                ocr_enabled=bool(options.get("ocr")),
                domain_taxonomy=options.get("domain_taxonomy"),
                axis_ocr_evidence=axis_ocr_evidence,
                figure_image_path=panel_path if auto_panel_bbox else None,
                figure_crop_bbox=bbox if auto_panel_bbox else None,
                figure_sibling_plot_boxes=figure_sibling_plot_boxes,
            )
            if panel_target_y_axis_label:
                for item in extracted:
                    _backfill_panel_y_axis_fields(
                        item, panel_target_y_axis_label, panel_axis_match_source,
                    )
            vertical_axis_strip_backfill = _supplement_panel_y_axis_from_vertical_strips(
                saved_crop,
                extracted,
                panel,
                figure,
                target_side=(
                    panel_profile_ocr_match.get("target_y_axis_side")
                    if isinstance(panel_profile_ocr_match, dict) else None
                ) or target_y_axis_side,
            )
            if vertical_axis_strip_backfill.get("status") == "BACKFILLED":
                snapshot.warnings.append(
                    f"PANEL_VERTICAL_AXIS_STRIP_BACKFILL:{figure_id}/{panel_id}"
                )
            figure_caption = str(
                source_figure.get("caption") or source_figure.get("title") or ""
            )
            panel_caption_clause = extract_panel_caption_clause(
                figure_caption, panel_label
            )
            panel_ocr_texts = [
                row.get("text") or row.get("txt") or row.get("label") or ""
                for row in ocr_evidence if isinstance(row, dict)
            ]
            panel_caption_clause, panel_caption_clause_provenance = (
                _resolve_profile_matched_panel_caption_clause(
                    figure_caption, panel_caption_clause, panel_label,
                    task_profile, panel_profile_ocr_match,
                    panel_ocr_texts=panel_ocr_texts,
                    condition_slots=(
                        task_profile.get("condition_slots")
                        if isinstance(task_profile, dict) else None
                    ),
                )
            )
            figure_axis_geometry = figure_axis_recovery_geometry(
                panel, crop_mapping, extracted,
            )
            shared_x_inherited_count = apply_shared_column_x_axis_inheritance(
                extracted, figure_axis_donors, figure_axis_geometry,
            )
            if shared_x_inherited_count:
                for inherited_record in extracted:
                    inherited_metadata = inherited_record.metadata if isinstance(inherited_record.metadata, dict) else {}
                    if inherited_metadata.get("x_calibration_source") == "SHARED_COLUMN_X_AXIS_INHERITANCE":
                        inherited_metadata["shared_column_x_axis_inheritance"] = {
                            "status": "APPLIED",
                            "donor_panel_id": inherited_metadata.get("x_calibration_donor_panel_id"),
                        }
                        inherited_record.metadata = inherited_metadata
            register_figure_axis_donor(
                figure_axis_donors, extracted, figure_axis_geometry,
            )
            expected_x_range, expected_y_range = _task_profile_expected_axis_ranges(
                task_profile
            )
            extracted = _stitch_calibrated_branch_series(
                extracted, expected_x_range, expected_y_range,
            )
            _bind_panel_legend_identities_to_records(
                extracted, saved_crop, ocr_evidence, task_profile=task_profile,
            )
            extracted = _dedupe_same_named_branch_records(
                extracted, expected_x_range, expected_y_range,
            )
            for item in extracted:
                if (
                    panel_target_y_axis_label
                    and panel_axis_match_source in {
                        "RASTER_AXIS_TITLE_MATCH", "VECTOR_AXIS_TITLE_MATCH",
                    }
                ):
                    item.metadata["panel_axis_title_match_reason"] = panel_axis_match_source
                if target_y_axis_side in {"LEFT", "RIGHT"}:
                    item.metadata["target_y_axis_side"] = target_y_axis_side
                item.metadata["ocr_status"] = ocr_status
                if (
                    panel_profile_ocr_match is not None
                    and item.metadata.get("profile_ocr_evidence") is None
                ):
                    item.metadata["profile_ocr_evidence"] = panel_profile_ocr_match
                if panel_semantic_profile_signal is not None:
                    item.metadata.setdefault(
                        "semantic_profile_assessment", panel_semantic_profile_signal,
                    )
                _attach_semantic_panel_metadata(
                    item.metadata, semantic_panel_assessment,
                )
                item.metadata["panel_caption_clause"] = panel_caption_clause
                item.metadata["panel_caption_clause_provenance"] = (
                    panel_caption_clause_provenance
                )
                item.metadata["matched_panel_labels"] = panel_matched_labels
                item.metadata["panel_label"] = panel_label
                if isinstance(task_profile, dict):
                    panel_clause_context = (
                        f"{panel_caption_clause_provenance}: {panel_caption_clause}"
                        if panel_caption_clause_provenance else panel_caption_clause
                    )
                    panel_axis_text = [
                        panel.get("caption") or panel.get("title"),
                        panel_clause_context,
                        panel.get("x_axis_label") or panel.get("x_label") or item.x_label,
                        panel.get("y_axis_label") or panel.get("y_label") or item.y_label,
                    ]
                    panel_legend_labels = sorted({
                        str((candidate.metadata if isinstance(candidate.metadata, dict) else {}).get("legend_label") or "").strip()
                        for candidate in extracted
                        if str((candidate.metadata if isinstance(candidate.metadata, dict) else {}).get("legend_label") or "").strip()
                    }, key=str.casefold)
                    proposed_contexts = {
                        "PAPER": paper_condition_text,
                        "FIGURE": figure_caption,
                        "PANEL": "\n".join(
                            str(value) for value in panel_axis_text if value
                        ),
                        "PANEL_OCR": "\n".join(
                            str(value) for value in panel_ocr_texts if value
                        ),
                        "SERIES": str(
                            item.metadata.get("legend_label")
                            or item.metadata.get("series_context")
                            or item.label or ""
                        ),
                        "PANEL_LEGEND": "\n".join(panel_legend_labels),
                        "FIGURE_ID": str(figure_id),
                    }
                    existing_contexts = item.metadata.get("condition_contexts")
                    condition_contexts = (
                        dict(existing_contexts) if isinstance(existing_contexts, dict) else {}
                    )
                    for context_key, context_value in proposed_contexts.items():
                        if condition_contexts.get(context_key) in (None, ""):
                            condition_contexts[context_key] = context_value
                    item.metadata["condition_contexts"] = condition_contexts
                    if semantic_mode in {"openai-compatible", "opencode-cli"}:
                        _prepare_semantic_condition_bindings(
                            item, task_profile, condition_contexts,
                        )

            if isinstance(task_profile, dict):
                figure_level_selected = (
                    isinstance(figure_profile_match, dict)
                    and (
                        figure_profile_match.get("status") in {
                            "MATCHED", "POSITIVE_PATTERN_MATCH",
                            "VECTOR_AXIS_TITLE_MATCH", "RASTER_AXIS_TITLE_MATCH",
                        }
                        or figure_profile_match.get("positive_match") is True
                    )
                )
                panel_label_profile_selected = str(panel_label or "").strip().upper() in (
                    profile_matched_panel_labels
                    if isinstance(profile_matched_panel_labels, set) else set()
                )
                profile_selected_for_panel = _profile_selects_panel_for_extracted_records(
                    extracted,
                    figure_level_selected=figure_level_selected,
                    panel_count=len(panel_sources),
                    panel_label_profile_selected=panel_label_profile_selected,
                )
                panel_profile_excluded = (
                    _panel_was_explicitly_excluded_by_profile(panel)
                    or (
                        isinstance(panel_profile_ocr_match, dict)
                        and panel_profile_ocr_match.get("excluded") is True
                    )
                )
                if panel_profile_excluded:
                    profile_selected_for_panel = False
                else:
                    if (
                        isinstance(panel_profile_ocr_match, dict)
                        and panel_profile_ocr_match.get("positive_match") is True
                    ):
                        profile_selected_for_panel = True
                    if semantic_panel_assessment is not None:
                        semantic_panel_match = getattr(
                            semantic_panel_assessment, "matches_target", None,
                        )
                        if semantic_panel_match is False:
                            profile_selected_for_panel = False
                        elif semantic_panel_match is True:
                            profile_selected_for_panel = True
                extracted, panel_semantic_read = _read_and_apply_panel_semantics(
                    extracted,
                    semantic_provider,
                    task_profile,
                    saved_crop,
                    semantic_panel_call_state,
                    semantic_panel_call_limit,
                    profile_selected=profile_selected_for_panel,
                )
                panel["panel_semantic_read"] = panel_semantic_read
                # Once the Panel image reader has been attempted, do not
                # immediately spend a second CLI invocation re-reading the same
                # Panel as plain text. Skipped (never-attempted) reads retain the
                # legacy condition fallback.
                if not panel_semantic_read.get("attempted"):
                    _apply_panel_semantic_condition_fallback_for_mode(
                        semantic_mode, extracted, task_profile, semantic_provider,
                    )

            legend_context_result = None
            if saved_crop is not None and isinstance(task_profile, dict):
                context_plot_box = None
                for extracted_item in extracted:
                    candidate_box = extracted_item.metadata.get("plot_box_pixels")
                    if isinstance(candidate_box, (list, tuple)) and len(candidate_box) == 4:
                        context_plot_box = tuple(
                            int(round(float(value))) for value in candidate_box
                        )
                        break
                if context_plot_box is None:
                    try:
                        context_detection = detect_plot_box(saved_crop)
                        candidate_box = context_detection.get("pixel_bbox")
                        if isinstance(candidate_box, (list, tuple)) and len(candidate_box) == 4:
                            context_plot_box = tuple(
                                int(round(float(value))) for value in candidate_box
                            )
                    except (
                        OSError, ValueError, TypeError, ImportError,
                        OptionalDependencyError,
                    ) as exc:
                        marker_extraction_diagnostics.append({
                            "figure_id": figure_id, "panel_id": panel_id,
                            "status": "LEGEND_CONTEXT_PLOT_BOX_UNAVAILABLE",
                            "reason": f"{type(exc).__name__}: {exc}",
                        })
                if context_plot_box is not None:
                    try:
                        from .legend_mask import detect_inplot_legend_exclusion

                        legend_context_result = detect_inplot_legend_exclusion(
                            saved_crop, context_plot_box, ocr_rows=ocr_evidence,
                        )
                        _attach_legend_ocr_context(
                            extracted, legend_context_result.get("ocr_text_rows", [])
                        )
                    except (
                        OSError, ValueError, TypeError, ImportError, RuntimeError,
                        OptionalDependencyError,
                    ) as exc:
                        marker_extraction_diagnostics.append({
                            "figure_id": figure_id, "panel_id": panel_id,
                            "status": "LEGEND_CONTEXT_UNAVAILABLE",
                            "reason": f"{type(exc).__name__}: {exc}",
                        })

            if saved_crop is not None and isinstance(task_profile, dict):
                morphology = task_profile.get("chart_morphology")
                morphology = morphology if isinstance(morphology, dict) else {}
                if morphology.get("marker_line") or morphology.get("scatter"):
                    marker_plot_box = None
                    for extracted_item in extracted:
                        candidate_box = extracted_item.metadata.get("plot_box_pixels")
                        if isinstance(candidate_box, (list, tuple)) and len(candidate_box) == 4:
                            marker_plot_box = tuple(int(round(float(v))) for v in candidate_box)
                            break
                    if marker_plot_box is None:
                        try:
                            marker_detection = detect_plot_box(saved_crop)
                            candidate_box = marker_detection.get("pixel_bbox")
                            if isinstance(candidate_box, (list, tuple)) and len(candidate_box) == 4:
                                marker_plot_box = tuple(int(round(float(v))) for v in candidate_box)
                        except (OSError, ValueError, TypeError, ImportError, OptionalDependencyError) as exc:
                            marker_extraction_diagnostics.append({
                                "figure_id": figure_id, "panel_id": panel_id,
                                "status": "PLOT_BOX_UNAVAILABLE",
                                "reason": f"{type(exc).__name__}: {exc}",
                            })
                    if marker_plot_box is not None:
                        try:
                            from .legend_mask import detect_inplot_legend_exclusion
                            from .marker_extractor import extract_marker_series

                            legend_result = legend_context_result or detect_inplot_legend_exclusion(
                                saved_crop, marker_plot_box, ocr_rows=ocr_evidence,
                            )
                            if legend_context_result is None:
                                _attach_legend_ocr_context(
                                    extracted, legend_result.get("ocr_text_rows", [])
                                )
                            legend_boxes = legend_result.get("legend_exclusion_boxes", [])
                            marker_audit_path = (
                                paper_output / "evidence" / f"{figure_id}_{panel_id}_marker_audit.png"
                            )
                            marker_result = extract_marker_series(
                                saved_crop, marker_plot_box,
                                legend_exclusion_boxes=legend_boxes,
                                audit_path=marker_audit_path,
                            )
                            source_image = saved_crop.relative_to(paper_output).as_posix()
                            marker_axis_calibration = {"x": None, "y": None}
                            marker_condition_contexts = {}
                            for extracted_item in extracted:
                                item_metadata = (
                                    extracted_item.metadata
                                    if isinstance(extracted_item.metadata, dict) else {}
                                )
                                if not marker_condition_contexts:
                                    candidate_contexts = item_metadata.get("condition_contexts")
                                    if isinstance(candidate_contexts, dict):
                                        marker_condition_contexts = dict(candidate_contexts)
                                for axis in ("x", "y"):
                                    if marker_axis_calibration[axis] is not None:
                                        continue
                                    calibration = item_metadata.get(f"{axis}_calibration")
                                    if (
                                        isinstance(calibration, dict)
                                        and calibration.get("status") == "CALIBRATED_NUMERIC"
                                    ):
                                        marker_axis_calibration[axis] = dict(calibration)
                            run_fingerprint = sha256_json({
                                "paper_id": snapshot.paper_id, "figure_id": figure_id,
                                "panel_id": panel_id, "plot_box": marker_result.get("plot_box"),
                            })[:20]
                            for marker_series in marker_result.get("series", []):
                                marker_points = [
                                    {**point, "point_provenance": "DIRECT_MARKER_CENTROID"}
                                    for point in marker_series.get("points", [])
                                ]
                                series_digest = sha256_json({
                                    "run": run_fingerprint,
                                    "source_series_id": marker_series.get("series_id"),
                                    "points": marker_points,
                                })[:20]
                                marker_series_candidates.append({
                                    "candidate_id": f"marker-{series_digest}",
                                    "candidate_type": "RASTER_MARKER_SERIES",
                                    "paper_id": snapshot.paper_id,
                                    "figure_id": figure_id,
                                    "panel_id": panel_id,
                                    "source_image": source_image,
                                    "source_series_id": marker_series.get("series_id"),
                                    "label": None,
                                    "axis_calibration": marker_axis_calibration,
                                    "condition_contexts": {
                                        **marker_condition_contexts,
                                        "SERIES": "",
                                    },
                                    "extraction_method": "DIRECT_MARKER_CENTROID",
                                    "extraction_status": marker_result.get("status"),
                                    "point_count": len(marker_points),
                                    "points": marker_points,
                                    "trace_provenance": {
                                        "point_provenance": "DIRECT_MARKER_CENTROID",
                                        "source_pixel_integrity": marker_result.get("source_pixel_integrity", {}),
                                        "overlap_regions": marker_result.get("overlap_regions", []),
                                    },
                                    "legend_exclusion": {
                                        "status": legend_result.get("status"),
                                        "reason": legend_result.get("reason"),
                                        "boxes": legend_boxes,
                                        "pixels_removed": marker_result.get("diagnostics", {}).get(
                                            "legend_pixels_removed", 0
                                        ),
                                    },
                                    "diagnostics": marker_result.get("diagnostics", {}),
                                    "audit_image": (
                                        marker_audit_path.relative_to(paper_output).as_posix()
                                        if marker_result.get("audit_image_path") else None
                                    ),
                                })
                            if marker_result.get("overlap_regions"):
                                marker_series_candidates.append({
                                    "candidate_id": f"marker-overlap-{run_fingerprint}",
                                    "candidate_type": "UNRESOLVED_RASTER_MARKER_REGION",
                                    "paper_id": snapshot.paper_id,
                                    "figure_id": figure_id,
                                    "panel_id": panel_id,
                                    "source_image": source_image,
                                    "axis_calibration": marker_axis_calibration,
                                    "condition_contexts": {
                                        **marker_condition_contexts,
                                        "SERIES": "",
                                    },
                                    "extraction_method": "DIRECT_MARKER_CENTROID",
                                    "extraction_status": "DENSE_OVERLAP_UNCERTAIN",
                                    "point_count": 0,
                                    "points": [],
                                    "provenance": "DENSE_OVERLAP_UNCERTAIN",
                                    "trace_provenance": {
                                        "point_provenance": "DENSE_OVERLAP_UNCERTAIN",
                                        "overlap_regions": marker_result.get("overlap_regions", []),
                                    },
                                    "legend_exclusion": {
                                        "status": legend_result.get("status"),
                                        "boxes": legend_boxes,
                                    },
                                })
                        except (OSError, ValueError, TypeError, ImportError, OptionalDependencyError) as exc:
                            marker_extraction_diagnostics.append({
                                "figure_id": figure_id, "panel_id": panel_id,
                                "status": "MARKER_EXTRACTION_FAILED",
                                "reason": f"{type(exc).__name__}: {exc}",
                            })
                            snapshot.warnings.append(
                                f"MARKER_EXTRACTION_FAILED:{figure_id}/{panel_id}:"
                                f"{type(exc).__name__}"
                            )

            append_panel_series_csv(paper_output, figure_id, panel_id, extracted)
            has_points = any(item.points for item in extracted)
            needs_series_review = any(
                item.review_state != "REVIEWED_ACCEPTED" for item in extracted
            )
            panel_status = (
                "EXTRACTED_NEEDS_REVIEW" if has_points and needs_series_review
                else "EXTRACTED" if has_points
                else "NEEDS_REVIEW"
            )
            panel_renderings: list[dict[str, Any]] = []
            for item in extracted:
                item.evidence[0]["extraction_channel"] = item.extraction_method
                if saved_crop is not None and item.points:
                    try:
                        rendering = render_series_artifacts(
                            item, saved_crop, paper_output / "reconstructed",
                            plot_box=tuple(item.metadata.get("plot_box_pixels") or ()),
                        )
                    except (OSError, ValueError, TypeError, ImportError, OptionalDependencyError) as exc:
                        rendering = {
                            "status": "RENDER_FAILED",
                            "reason": f"{type(exc).__name__}: {exc}",
                        }
                    if rendering.get("status") in {"RENDERED", "GEOMETRY_ONLY_OVERLAY"}:
                        for path_key in ("reconstructed_path", "overlay_path"):
                            path_value = rendering.get(path_key)
                            if not path_value:
                                rendering[path_key] = None
                                continue
                            try:
                                rendering[path_key] = Path(path_value).resolve().relative_to(
                                    paper_output.resolve()
                                ).as_posix()
                            except (OSError, ValueError, TypeError):
                                rendering[path_key] = None
                    item.metadata["reconstruction"] = rendering
                    panel_renderings.append(rendering)
                segmentation_confidence = panel.get("segmentation_confidence")
                segmentation_confidence_status = panel.get(
                    "segmentation_confidence_status",
                    "PROVIDED_UNCALIBRATED" if segmentation_confidence is not None else "NOT_CALIBRATED",
                )
                qc_panel_context = {
                    "bbox": bbox,
                    "status": panel_status,
                    "segmentation_confidence": segmentation_confidence,
                    "segmentation_confidence_status": segmentation_confidence_status,
                    "segmentation_provenance": panel.get("segmentation_provenance"),
                    "shared_legend_refs": figure["shared_legends"],
                }
                qc_report = build_series_qc_report(item, qc_panel_context, thresholds)
                item.metadata["qc_report"] = qc_report
                item.metadata["qc_components"] = qc_report["components"]
            # Keep only compact per-series metadata in the paper worker; point batches are already persisted.
            for item in extracted:
                item.metadata.setdefault("points_count", len(item.points))
            reconstructed_absolute = None
            overlay_absolute = None
            for rendering in panel_renderings:
                if rendering.get("status") == "RENDERED":
                    relative = rendering.get("reconstructed_path")
                    candidate = paper_output / relative if relative else None
                    if candidate and candidate.is_file():
                        reconstructed_absolute = candidate
                        break
                if rendering.get("status") == "GEOMETRY_ONLY_OVERLAY":
                    relative = rendering.get("overlay_path")
                    candidate = paper_output / relative if relative else None
                    if candidate and candidate.is_file():
                        overlay_absolute = candidate
            first_metadata = extracted[0].metadata if extracted else {}
            trace_info = first_metadata.get("trace_specification") or {}
            failure_reason = (
                "AUTOMATIC_DIGITIZATION_AND_RECONSTRUCTION_COMPLETED"
                if reconstructed_absolute else
                "PIXEL_GEOMETRY_EXTRACTED_NUMERIC_AXIS_MAPPING_UNRESOLVED"
                if overlay_absolute else
                trace_info.get("reason")
                or first_metadata.get("reason")
                or first_metadata.get("raster_qc", {}).get("reason")
                or "NO_AUTOMATIC_DATA_POINTS"
            )
            panel_comparison_items.append({
                "figure_id": figure_id,
                "panel_id": panel_id,
                "original_path": str(saved_crop) if saved_crop else None,
                "reconstructed_path": (
                    str(reconstructed_absolute or overlay_absolute)
                    if reconstructed_absolute or overlay_absolute else None
                ),
                "status": (
                    "RECONSTRUCTED" if reconstructed_absolute else
                    "GEOMETRY_ONLY_TRACE_OVERLAY" if overlay_absolute else
                    trace_info.get("status", "NEEDS_REVIEW")
                ),
                "reason": failure_reason,
            })
            panel_classification = first_metadata.get("chart_family_classification") or {}
            panel_family = panel_classification.get("chart_family", "UNCLASSIFIED")
            panel_relative_signal = (
                str(first_metadata.get("y_signal_mode", "")).upper()
                == "SERIES_RELATIVE_SIGNAL"
            )
            raw_plot_box_pixels = first_metadata.get("plot_box_pixels")
            panel_plot_box_pixels = (
                tuple(int(round(float(value))) for value in raw_plot_box_pixels)
                if isinstance(raw_plot_box_pixels, (list, tuple)) and len(raw_plot_box_pixels) == 4
                else None
            )
            stacked_offset_evidence = (
                _detect_offset_stacked_spectra(extracted, panel_plot_box_pixels)
                if panel_family == "SPECTRUM" and panel_relative_signal
                else {"detected": False, "reason": "NOT_A_RELATIVE_SPECTRUM"}
            )
            if stacked_offset_evidence.get("detected"):
                for extracted_record in extracted:
                    extracted_record.metadata["vertical_offset_stacked_detected"] = True
                    extracted_record.metadata["stacked_offset_evidence"] = stacked_offset_evidence
            visual_legend_candidates = []
            ignored_visual_labels = {
                "potential", "voltage", "current", "intensity", "wavenumber",
                "frequency", "capacity", "time", "temperature", "sample",
                "scan rate", "current density", "cycle number", "vs", "figure",
            }
            for ocr_row in ocr_evidence:
                if not isinstance(ocr_row, dict):
                    continue
                visual_text = " ".join(str(
                    ocr_row.get("text") or ocr_row.get("txt") or ocr_row.get("label") or ""
                ).split())
                if (
                    len(visual_text) < 2 or len(visual_text) > 64
                    or visual_text.casefold() in ignored_visual_labels
                    or not any(character.isalpha() for character in visual_text)
                    or re.fullmatch(r"[+-]?[0-9.,]+", visual_text)
                ):
                    continue
                visual_legend_candidates.append({
                    "label": visual_text,
                    "figure_id": figure_id, "panel_id": panel_id,
                    "source_type": "OCR_TEXT_CANDIDATE",
                    "evidence_id": "visual_" + sha256_json({
                        "paper_id": snapshot.paper_id, "figure_id": figure_id,
                        "panel_id": panel_id, "text": visual_text,
                        "polygon": ocr_row.get("polygon"),
                    })[:16],
                    "polygon": ocr_row.get("polygon"),
                    "confidence": ocr_row.get("score"),
                })
            deduplicated_visual = {
                (item["label"].casefold(), json.dumps(item.get("polygon"), sort_keys=True)): item
                for item in visual_legend_candidates
            }
            visual_legend_candidates = list(deduplicated_visual.values())
            for item in extracted:
                item.metadata["visual_legend_candidates"] = visual_legend_candidates
                item.points.clear()
            series.extend(extracted)
            review_needed = review_needed or panel_status in {"NEEDS_REVIEW", "EXTRACTED_NEEDS_REVIEW"}
            bbox_values_valid = (
                isinstance(bbox, (list, tuple)) and len(bbox) == 4
                and all(isinstance(value, (int, float)) for value in bbox)
            )
            inferred_normalized_bbox = (
                _validated_normalized_bbox(bbox) if bbox_values_valid else None
            )
            bbox_is_normalized = inferred_normalized_bbox is not None
            normalized_bbox = _validated_normalized_bbox(panel.get("normalized_bbox"))
            explicit_normalized_bbox_invalid = (
                panel.get("normalized_bbox") is not None and normalized_bbox is None
            )
            if normalized_bbox is None and bbox_is_normalized:
                normalized_bbox = inferred_normalized_bbox
            source_bbox = panel.get("source_bbox")
            if source_bbox is None and bbox is not None and not bbox_is_normalized:
                source_bbox = bbox
            bbox_coordinate_space = panel.get("bbox_coordinate_space")
            if explicit_normalized_bbox_invalid:
                bbox_coordinate_space = "INVALID_NORMALIZED_BBOX"
            elif not bbox_coordinate_space:
                bbox_coordinate_space = (
                    "NORMALIZED_0_1" if bbox_is_normalized
                    else "UNSPECIFIED_SOURCE_COORDINATES" if bbox is not None
                    else "NOT_PROVIDED"
                )
            segmentation_confidence = panel.get("segmentation_confidence")
            segmentation_confidence_status = panel.get(
                "segmentation_confidence_status",
                "PROVIDED_UNCALIBRATED" if segmentation_confidence is not None else "NOT_CALIBRATED",
            )
            segmentation_status = (
                "INVALID_NORMALIZED_BBOX" if explicit_normalized_bbox_invalid
                else panel.get("segmentation_status", "UNSPECIFIED")
            )
            if explicit_normalized_bbox_invalid:
                panel_status = "NEEDS_REVIEW"
                review_needed = True
            panels.append({
                "figure_id": figure_id, "panel_id": panel_id,
                "panel_label": panel_label,
                "matched_panel_labels": panel_matched_labels,
                "profile_ocr_evidence": next(
                    (
                        item.metadata.get("profile_ocr_evidence")
                        for item in extracted
                        if item.metadata.get("profile_ocr_evidence") is not None
                    ),
                    panel_profile_ocr_match,
                ),
                **({
                    "semantic_assessment": asdict(semantic_panel_assessment)
                    if semantic_panel_assessment is not None else None
                } if semantic_mode in {"openai-compatible", "opencode-cli"} else {}),
                "bbox": bbox,
                "source_bbox": source_bbox,
                "normalized_bbox": normalized_bbox,
                "bbox_coordinate_space": bbox_coordinate_space,
                "bbox_provenance": panel.get(
                    "bbox_provenance",
                    (
                        "FIGURE_BBOX_FALLBACK"
                        if panel.get("segmentation_provenance") == "SINGLE_PANEL_FALLBACK" and bbox is not None
                        else "UPSTREAM_PANEL_BOUNDARY" if bbox is not None else "NOT_PROVIDED"
                    ),
                ),
                "segmentation_provenance": panel.get("segmentation_provenance", "UNKNOWN"),
                "segmentation_status": segmentation_status,
                "plot_box": panel.get("plot_box"),
                "plot_box_coordinate_space": panel.get(
                    "plot_box_coordinate_space",
                    "PANEL_IMAGE_PIXELS" if auto_panel_bbox else "SOURCE_IMAGE_PIXELS",
                ),
                "plot_frame_bbox_pixels": panel.get("plot_frame_bbox_pixels"),
                "plot_frame_score": panel.get("plot_frame_score"),
                "evidence_image_path": (
                    saved_crop.relative_to(paper_output).as_posix() if saved_crop else None
                ),
                "crop_mapping": crop_mapping,
                "status": panel_status,
                "ocr_status": ocr_status,
                "segmentation_confidence": segmentation_confidence,
                "segmentation_confidence_status": segmentation_confidence_status,
                "chart_family": (
                    extracted[0].metadata.get("chart_family_classification", {}).get("chart_family", "UNCLASSIFIED")
                    if extracted else "UNCLASSIFIED"
                ),
                "chart_family_status": (
                    extracted[0].metadata.get("chart_family_classification", {}).get("status", "NEEDS_REVIEW")
                    if extracted else "NEEDS_REVIEW"
                ),
                "shared_legend_refs": figure["shared_legends"],
                "panel_caption_clause": panel_caption_clause,
                "panel_caption_clause_provenance": (
                    panel_caption_clause_provenance
                ),
                "panel_segmentation_diagnostics": figure.get(
                    "panel_segmentation"
                ),
                "failed_panel_plot_frame_split": (
                    (
                        figure.get("panel_segmentation") or {}
                    ).get("failed_panel_plot_frame_split")
                    or (
                        (
                            (figure.get("panel_segmentation") or {}).get(
                                "multi_panel_detection"
                            ) or {}
                        ).get("failed_panel_plot_frame_split")
                    )
                ),
            })

    profile_panel_filter_diagnostics = []
    if isinstance(task_profile, dict):
        profile_panel_filter_diagnostics = _filter_profile_sibling_panels(
            panels, series, marker_series_candidates, panel_comparison_items,
            paper_output,
        )

    panel_comparison = {"status": "NOT_CREATED", "panel_count": len(panel_comparison_items)}
    if panel_comparison_items:
        comparison_path = paper_output / "comparisons" / "ALL_PANELS_COMPARISON.png"
        try:
            panel_comparison = build_panel_comparison_sheet(
                panel_comparison_items, comparison_path
            )
            panel_comparison["path"] = comparison_path.relative_to(paper_output).as_posix()
        except (OSError, ValueError, TypeError, ImportError, OptionalDependencyError) as exc:
            panel_comparison = {
                "status": "RENDER_FAILED",
                "reason": f"{type(exc).__name__}: {exc}",
                "panel_count": len(panel_comparison_items),
            }

    if pdf_path is not None and pdf_sha256:
        try:
            final_pdf_hash = sha256_file(pdf_path)
        except OSError:
            final_pdf_hash = None
        if final_pdf_hash != pdf_sha256:
            snapshot.warnings.append("MAIN_PDF_CHANGED_DURING_PROCESSING")
            if "main_pdf" not in snapshot.missing_roles:
                snapshot.missing_roles.append("main_pdf")
            for source in snapshot.external_sources:
                if source.get("sha256") == pdf_sha256:
                    source["status"] = "CHANGED_DURING_PROCESSING"
            main_figure_ids = {
                figure.get("figure_id") for figure in figures
                if str(figure.get("source_doc_type") or "MAIN").upper()
                not in {"SI", "SUPPLEMENT", "SUPPLEMENTARY"}
            }
            for figure in figures:
                if figure.get("figure_id") in main_figure_ids:
                    figure["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            for panel in panels:
                if panel.get("figure_id") in main_figure_ids:
                    panel["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            for record in series:
                for evidence in record.evidence:
                    if evidence.get("figure_id") in main_figure_ids:
                        evidence["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            review_needed = True

    for figure_id, source_pdf in si_pdf_hashes_by_figure.items():
        try:
            final_si_hash = sha256_file(source_pdf["path"])
        except OSError:
            final_si_hash = None
        if final_si_hash != source_pdf["sha256"]:
            snapshot.warnings.append(f"SI_PDF_CHANGED_DURING_PROCESSING:{figure_id}")
            for figure in figures:
                if figure.get("figure_id") == figure_id:
                    figure["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            for panel in panels:
                if panel.get("figure_id") == figure_id:
                    panel["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            for record in series:
                for evidence in record.evidence:
                    if evidence.get("figure_id") == figure_id:
                        evidence["source_pdf_integrity_status"] = "CHANGED_DURING_PROCESSING"
            review_needed = True

    _bind_figure_shared_legend_identities(series, figures)

    if panel_segmentation_temp_owner is not None:
        panel_segmentation_temp_owner.cleanup()
        panel_segmentation_temp_owner = None
        panel_segmentation_temp_root = None

    if not figures:
        status = "NEEDS_REVIEW"
        review_needed = True
    else:
        status = "COMPLETED_WITH_REVIEW" if review_needed else "COMPLETED"
    job_state = JobState.NEEDS_REVIEW.value if review_needed else JobState.COMPLETED.value
    semantic_package = build_semantic_package(
        snapshot.paper_id, snapshot.input_fingerprint, figures, panels, series, context,
        pass1_state=semantic_pass1,
        taxonomy=options.get("domain_taxonomy"),
    )
    check_worker_memory()
    disk_usage = _paper_disk_usage(paper_output)
    if memory_observations:
        disk_usage["worker_memory"] = {
            "max_observed_checkpoint_rss_bytes": max(
                (int(item.get("rss_bytes") or 0) for item in memory_observations),
                default=0,
            ),
            "soft_limit_exceeded": any(
                item.get("soft_limit_exceeded") for item in memory_observations
            ),
            "observations": memory_observations,
            "recycle_policy": "ONE_PAPER_PER_WORKER_PROCESS",
        }
    if layout_temp_root is not None:
        evidence_root = paper_output / "evidence"
        evidence_root.mkdir(parents=True, exist_ok=True)
        for figure in figures:
            if not isinstance(figure, dict):
                continue
            raw_image = figure.pop("_layout_image_source", None)
            if not isinstance(raw_image, str) or not raw_image:
                continue
            try:
                source_image = Path(raw_image).resolve()
                source_image.relative_to(layout_temp_root.resolve())
                if not source_image.is_file():
                    raise FileNotFoundError("Temporary PDF layout image is missing")
                suffix = source_image.suffix.lower() if source_image.suffix else ".png"
                safe_figure_id = safe_id(str(figure.get("figure_id") or "figure"))
                destination = evidence_root / f"{safe_figure_id}_layout{suffix}"
                shutil.copy2(source_image, destination)
                persisted_relative = destination.relative_to(paper_output).as_posix()
                figure["image_path"] = persisted_relative
                figure["source_image_asset_path"] = persisted_relative
                figure["image_asset_status"] = "OUTPUT_EVIDENCE_ASSET"
                figure["source_asset_status"] = "OUTPUT_EVIDENCE_ASSET"
                figure["source_bbox_role"] = "PDF_LAYOUT_BBOX"
                figure["image_asset_sha256"] = sha256_file(destination)
                figure["source_image_asset_sha256"] = figure["image_asset_sha256"]
            except (OSError, RuntimeError, ValueError):
                figure["image_path"] = None
                figure["source_image_asset_path"] = None
                figure["source_image_asset_sha256"] = None
                figure["image_asset_status"] = "LAYOUT_ASSET_PERSISTENCE_FAILED"
                figure["source_asset_status"] = "LAYOUT_ASSET_PERSISTENCE_FAILED"
        layout_temp_owner.cleanup()
        layout_temp_owner = None
        layout_temp_root = None

    artifacts = write_paper_artifacts(
        output_root, snapshot, figures, panels, series, status,
        semantic_artifacts=semantic_package,
        extra={"algorithm_version": ALGORITHM_VERSION,
               "context_index_fingerprint": context.fingerprint,
               "figure_inventory_source": inventory_path.name if inventory_path else None,
               "pdf_source": pdf_path.name if pdf_path else None,
               "native_page_evidence": native_evidence_by_page,
               "stage_fingerprint": stage_fingerprint,
               "memory_soft_limit_mb": memory_soft_limit_mb,
               "memory_hard_limit_mb": memory_hard_limit_mb,
               "max_render_long_edge": max_render_long_edge,
               "render_scale": render_scale,
               "temp_disk_limit_mb": temp_disk_limit_mb,
               "evidence_bytes": disk_usage["evidence_bytes"],
               "context_index_bytes": disk_usage["context_index_bytes"],
               "budgeted_storage_bytes": disk_usage["budgeted_storage_bytes"],
               "qc_threshold_status": thresholds["status"],
               "profile_panel_filter_diagnostics": profile_panel_filter_diagnostics,
               "qc_thresholds": thresholds,
               "algorithm_implementation_fingerprint": stage_state["algorithm_implementation_fingerprint"],
               "profile_config_fingerprint": stage_state["profile_config_fingerprint"],
               **({
                   "optional_backends": {
                       "layout": {
                           "requested": layout_backend,
                           "resolved": layout_backend_resolved,
                           "dpi": layout_dpi,
                           "status": "EXTRACTED" if layout_temp_root is not None else "NOT_REQUIRED_OR_DISABLED",
                       },
                       "semantic_provider": semantic_mode,
                   }
               } if layout_backend != "none" or semantic_mode != "none" else {}),
               "llm_tokens": 0,
               "panel_comparison": panel_comparison,
               **({
                   "marker_series_candidates": marker_series_candidates,
                   "marker_extraction_diagnostics": marker_extraction_diagnostics,
               } if isinstance(task_profile, dict) else {})},
    )
    return {
        "cached": False, "snapshot": snapshot.to_dict(), "figures": figures, "panels": panels,
        "series": [asdict(s) for s in series], "status": status, "job_state": job_state,
        "artifact_paths": {
            "manifest_path": str(Path(artifacts["paper_root"]) / "paper_manifest.json"),
            "bundle_path": str(Path(artifacts["paper_root"]) / "paper_bundle.json"),
        },
        "context_fingerprint": context.fingerprint,
        "resource_usage": disk_usage,
        "figure_count": len(figures), "panel_count": len(panels), "series_count": len(series),
        "panel_comparison": panel_comparison,
        "semantic_status": semantic_package["cross_validation"]["status"],
        "semantic_artifacts": {
            "caption_semantics": str(Path(artifacts["paper_root"]) / "caption_semantics.json"),
            "sample_registry": str(Path(artifacts["paper_root"]) / "sample_registry.json"),
            "synthesis_processes": str(Path(artifacts["paper_root"]) / "synthesis_processes.json"),
            "experiments": str(Path(artifacts["paper_root"]) / "experiments.json"),
            "cross_validation": str(Path(artifacts["paper_root"]) / "cross_validation.json"),
        },
    }
