from __future__ import annotations

import copy
import csv
import json
import math
import re
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path
from typing import Any

from .hashing import atomic_write_json
from .storage import Catalog
from .semantics import semantic_warnings, standardize_measurement_value

MIN_CAUSAL_SERIES_POINTS = 5

FIELDS = [
    "paper_id", "input_fingerprint", "series_id", "measurement_id", "figure_id", "panel_id",
    "technique", "domain", "series_label", "point_index",
    "x_value", "x_label", "y_value", "x_unit", "y_unit",
    "x_value_raw", "x_label_raw", "y_value_raw", "x_unit_raw", "y_unit_raw",
    "x_value_standardized", "y_value_standardized", "x_unit_standardized", "y_unit_standardized",
    "standardization_method_id", "standardization_evidence_id",
    "standardization_status", "x_standardization_status", "y_standardization_status",
    "y_axis_side", "scale_type", "baseline_comparable", "offset_value",
    "normalization_provenance_json",
    "pixel_x", "pixel_y", "y_err_low", "y_err_high", "err_type",
    "subject_entity_ids_json", "subject_links_json", "conditions_json",
    "synthesis_processes_json", "measurement_links_json", "cross_validation_json",
    "unresolved_conditions_json",
    "compatibility_status", "compatibility_warnings_json",
    "qc_status", "review_state", "extraction_status",
    "source_manifest", "source_digitization",
]


def _decode_json(value: Any, fallback: Any):
    if value in (None, ""):
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _branch_fragment_requires_quarantine(item: dict[str, Any]) -> bool:
    """Identify duplicate named branch fragments retained only for provenance."""
    trace_provenance = item.get("trace_provenance")
    trace_provenance = trace_provenance if isinstance(trace_provenance, dict) else {}
    metadata = trace_provenance.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    deduplication = metadata.get("branch_identity_dedup")
    deduplication = deduplication if isinstance(deduplication, dict) else {}
    return deduplication.get("status") == "QUARANTINED_DUPLICATE_FRAGMENT"



def _is_synthetic_series_identity(value: str) -> bool:
    """Return whether a candidate identity is a generated or empty placeholder."""
    if not isinstance(value, str):
        return False
    normalized = value.strip().casefold()
    if not normalized:
        return False
    return (
        normalized.startswith("marker:")
        or normalized.startswith("marker-overlap-")
        or re.fullmatch(r"(?:track|series|curve|trace)[-_ ]?\d+", normalized) is not None
        or re.match(r"auto[-_ ].*", normalized) is not None
        or re.match(r"v5_track.*", normalized) is not None
        or re.match(r"unnamed.*", normalized) is not None
        or re.match(r"unlabeled.*", normalized) is not None
        or re.match(r"unlabelled.*", normalized) is not None
        or normalized == "unknown"
        or re.match(r"placeholder.*", normalized) is not None
        or normalized in {"null", "none", "n/a"}
    )

def _causal_object_name(value: Any) -> str | None:
    """Return a real source identity while clearing machine-generated placeholders."""
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    if not normalized:
        return None
    # Keep human-readable labels such as "Series 1" for backward compatibility.
    # Generated placeholder IDs use compact separators (series_01 / series-01).
    if re.fullmatch(r"series\s+\d+", normalized, flags=re.IGNORECASE):
        return normalized
    if _is_synthetic_series_identity(normalized):
        return None
    return normalized






def _prune_by_series_references(
    variables: dict,
    valid_series_ids: set[str],
    *,
    drop_redundant_contrasts: bool = False,
) -> None:
    """Remove absent panel-series references and optionally redundant contrasts."""
    if not isinstance(variables, dict):
        return
    for slot_name, slot in list(variables.items()):
        if not isinstance(slot, dict):
            continue
        by_series = slot.get("by_series")
        if not isinstance(by_series, dict):
            continue
        cleaned = {
            str(series_id): value
            for series_id, value in by_series.items()
            if str(series_id) in valid_series_ids
        }
        slot["by_series"] = cleaned
        if drop_redundant_contrasts:
            distinct = {
                json.dumps(
                    value, ensure_ascii=False, sort_keys=True, default=str,
                )
                for value in cleaned.values()
            }
            if len(distinct) <= 1:
                variables.pop(slot_name, None)


def _merge_verified_semantic_bindings(bound_conditions: dict, metadata: dict) -> dict:
    """Supplement unresolved rule bindings with independently verified semantic values."""
    merged = dict(bound_conditions)
    semantic_bindings = (
        metadata.get("condition_bindings") if isinstance(metadata, dict) else None
    )
    if not isinstance(semantic_bindings, dict):
        return merged

    for slot_name, deterministic in merged.items():
        if (
            not isinstance(deterministic, dict)
            or deterministic.get("status") not in {
                "NOT_REPORTED", "CONFLICTING_EVIDENCE",
            }
        ):
            continue
        verified = semantic_bindings.get(slot_name)
        if (
            not isinstance(verified, dict)
            or verified.get("status") != "REPORTED"
            or verified.get("source") != "semantic_provider_verified"
        ):
            continue
        value = verified.get("value")
        if (
            value is None
            or (isinstance(value, str) and not value.strip())
            or (isinstance(value, (dict, list, tuple, set)) and not value)
        ):
            continue
        merged[slot_name] = copy.deepcopy(verified)

    return merged


def _normalized_associations(associations: dict) -> dict:
    subjects = []
    for item in associations.get("subject_links", []):
        subjects.append({
            "entity_id": item.get("entity_id"),
            "canonical_name": item.get("canonical_name"),
            "entity_type": item.get("entity_type"),
            "domain": item.get("domain"),
            "aliases": _decode_json(item.get("aliases_json"), []),
            "role_in_series": item.get("role_in_series"),
            "link_status": item.get("link_status"),
            "identity_scope": item.get("identity_scope") or "PAPER",
            "evidence": _decode_json(item.get("evidence_json"), {}),
        })
    conditions = []
    for item in associations.get("conditions", []):
        conditions.append({
            "condition_id": item.get("condition_id"),
            "name": item.get("name"),
            "value": _decode_json(item.get("value_json"), {}),
            "evidence": _decode_json(item.get("evidence_json"), {}),
        })
    processes = []
    for item in associations.get("synthesis_processes", []):
        process = dict(item)
        process["evidence"] = _decode_json(process.get("evidence_json"), [])
        process["conditions"] = [
            {
                **dict(condition),
                "value": _decode_json(condition.get("value_json"), {}),
                "evidence": _decode_json(condition.get("evidence_json"), []),
            }
            for condition in process.get("conditions", [])
        ]
        processes.append(process)
    measurement_links = [
        {
            **dict(item),
            "evidence": _decode_json(item.get("evidence_json"), []),
        }
        for item in associations.get("measurement_links", [])
    ]
    unresolved_conditions = [
        {
            **dict(item),
            "value": _decode_json(item.get("value_json"), {}),
            "evidence": _decode_json(item.get("evidence_json"), []),
        }
        for item in associations.get("unresolved_paper_conditions", [])
    ]
    return {
        "subject_links": subjects, "conditions": conditions,
        "synthesis_processes": processes, "measurement_links": measurement_links,
        "cross_validation": associations.get("cross_validation"),
        "unresolved_paper_conditions": unresolved_conditions,
    }


def _series_compatibility_warnings(record: dict, associations: dict, metadata: dict) -> list[str]:
    warnings = []
    if record.get("qc_status") == "PROVISIONAL_UNCALIBRATED":
        warnings.append("QC_PROVISIONAL_UNCALIBRATED")
    if record.get("review_state") != "REVIEWED_ACCEPTED":
        warnings.append("NOT_REVIEWED_ACCEPTED")
    if record.get("y_axis_side") == "UNASSIGNED":
        warnings.append("DUAL_AXIS_UNASSIGNED")
    subject_links = associations.get("subject_links", [])
    if not subject_links or all(
        item.get("link_status") != "ASSIGNED_WITH_EVIDENCE" for item in subject_links
    ):
        warnings.append("SUBJECT_LINK_UNASSIGNED")
    if not associations.get("conditions"):
        warnings.append("CONDITIONS_NOT_LINKED")
    if "REFERENCE_CONVERSION_UNRESOLVED" in json.dumps(metadata, ensure_ascii=False):
        warnings.append("REFERENCE_CONVERSION_UNRESOLVED")
    for warning in semantic_warnings(
        record.get("domain"), metadata, record.get("technique")
    ):
        if warning not in warnings:
            warnings.append(warning)
    standardization = metadata.get("standardization")
    if isinstance(standardization, dict) and standardization.get("status") == "INVALID_CONFIGURATION":
        warnings.append("STANDARDIZATION_CONFIGURATION_INVALID")
    explicit = metadata.get("compatibility_warnings", [])
    if isinstance(explicit, list):
        for warning in explicit:
            if isinstance(warning, str) and warning not in warnings:
                warnings.append(warning)
    return warnings


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _optional_int(value: Any) -> int | None:
    number = _optional_float(value)
    if number is None or not number.is_integer():
        return None
    return int(number)




def _resolved_x_axis_title(record: Any, metadata: Any) -> str:
    """Resolve an X-axis title from persisted evidence without assuming a schema."""
    record = record if isinstance(record, dict) else {}
    metadata = metadata if isinstance(metadata, dict) else {}
    axis_label_evidence = metadata.get("axis_label_evidence")
    axis_label_evidence = (
        axis_label_evidence if isinstance(axis_label_evidence, dict) else {}
    )
    panel_semantics = metadata.get("panel_semantics")
    panel_semantics = panel_semantics if isinstance(panel_semantics, dict) else {}
    axis_fields = panel_semantics.get("axis_fields")
    axis_fields = axis_fields if isinstance(axis_fields, dict) else {}
    trace_specification = metadata.get("trace_specification")
    trace_specification = (
        trace_specification if isinstance(trace_specification, dict) else {}
    )
    specification = trace_specification.get("specification")
    specification = specification if isinstance(specification, dict) else {}

    for candidate in (
        record.get("x_label"),
        metadata.get("x_axis_title"),
        metadata.get("x_axis_label"),
        metadata.get("x_label"),
        axis_label_evidence.get("x_label"),
        axis_fields.get("x_title"),
        specification.get("x_axis_label"),
    ):
        if candidate in (None, ""):
            continue
        title = str(candidate).strip()
        if title:
            return title
    return ""


def _apply_axis_condition_contexts(
    contexts: dict[str, Any],
    record: dict[str, Any],
    metadata: dict[str, Any],
    points: Any,
) -> dict[str, Any]:
    """Populate the shared axis context used by deterministic condition rules."""
    metadata = metadata if isinstance(metadata, dict) else {}
    x_calibration = metadata.get("x_calibration")
    x_calibration = x_calibration if isinstance(x_calibration, dict) else {}
    y_calibration = metadata.get("y_calibration")
    y_calibration = y_calibration if isinstance(y_calibration, dict) else {}
    axis_calibration = metadata.get("axis_calibration")
    axis_calibration = axis_calibration if isinstance(axis_calibration, dict) else {}
    if not x_calibration and isinstance(axis_calibration.get("x"), dict):
        x_calibration = axis_calibration["x"]
    if not y_calibration and isinstance(axis_calibration.get("y"), dict):
        y_calibration = axis_calibration["y"]

    numeric_xy = []
    for point in points or []:
        if not isinstance(point, dict):
            continue
        x_value = _optional_float(point.get("x"))
        y_value = _optional_float(point.get("y"))
        if x_value is not None and y_value is not None:
            numeric_xy.append((x_value, y_value))

    x_calibrated = (
        str(x_calibration.get("status") or "").upper() == "CALIBRATED_NUMERIC"
    )
    y_calibrated = (
        str(y_calibration.get("status") or "").upper() == "CALIBRATED_NUMERIC"
    )
    contexts["X_AXIS_TITLE"] = _resolved_x_axis_title(record, metadata)
    contexts["X_AXIS_VALUES"] = [x_value for x_value, _ in numeric_xy]
    contexts["X_AXIS_CALIBRATED"] = x_calibrated
    contexts["Y_AXIS_CALIBRATED"] = y_calibrated
    contexts["XY_CALIBRATED_POINT_COUNT"] = (
        len(numeric_xy) if x_calibrated and y_calibrated else 0
    )
    return contexts


def _calibrated_physical_point_count(points: Any) -> int:
    """Count finite numeric x/y pairs; labels and pixel-only points are not physical data."""
    count = 0
    for point in points or []:
        if not isinstance(point, dict):
            continue
        x_value, y_value = point.get("x"), point.get("y")
        if (
            not isinstance(x_value, (int, float)) or isinstance(x_value, bool)
            or not isinstance(y_value, (int, float)) or isinstance(y_value, bool)
        ):
            continue
        if math.isfinite(float(x_value)) and math.isfinite(float(y_value)):
            count += 1
    return count


def _is_valid_calibrated_curve(item: dict) -> bool:
    """Return whether a series contains a complete, usable calibrated curve."""
    curve = item.get("raw_curve") or {}
    points = curve.get("points") or []
    if curve.get("status") != "AVAILABLE" or not points:
        return False
    if _calibrated_physical_point_count(points) < MIN_CAUSAL_SERIES_POINTS:
        return False
    if {
        "Y_CONSTANT", "X_CONSTANT", "SINGLE_POINT_ONLY",
        "OUT_OF_PROFILE_X_BOUNDS", "OUT_OF_PROFILE_Y_BOUNDS",
        "INSUFFICIENT_PHYSICAL_POINTS",
    }.intersection(curve.get("curve_sanity_flags") or []):
        return False
    for point in points:
        x_value, y_value = point.get("x"), point.get("y")
        if (
            not isinstance(x_value, (int, float)) or isinstance(x_value, bool)
            or not isinstance(y_value, (int, float)) or isinstance(y_value, bool)
            or not math.isfinite(float(x_value)) or not math.isfinite(float(y_value))
        ):
            return False
    return True


def _profile_gate_text(value: Any) -> str:
    """Flatten caller/profile evidence without assigning domain semantics."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return " ".join(
            part for part in (_profile_gate_text(item) for item in value.values()) if part
        )
    if isinstance(value, (list, tuple)):
        return " ".join(
            part for part in (_profile_gate_text(item) for item in value) if part
        )
    return str(value).strip()


def _profile_pattern_matches(patterns: Any, text: str) -> bool:
    if not text or not isinstance(patterns, list):
        return False
    for pattern in patterns:
        if not isinstance(pattern, str) or not pattern:
            continue
        try:
            if re.search(pattern, text, flags=re.IGNORECASE):
                return True
        except re.error:
            # Profiles are validated before use; malformed external patterns
            # must not crash the exporter if a caller bypasses that boundary.
            continue
    return False


def _causal_series_quarantine_reason(
    item: dict[str, Any],
    target_selection: Any,
) -> str | None:
    """Return a deterministic reason when a series' physical Y mapping is unsafe."""
    provenance = item.get("trace_provenance")
    provenance = provenance if isinstance(provenance, dict) else {}
    metadata = provenance.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    side_resolution = metadata.get("dual_y_axis_side_resolution")
    side_resolution = side_resolution if isinstance(side_resolution, dict) else {}
    if (
        side_resolution.get("calibration_side_mismatch") is True
        or str(side_resolution.get("status") or "").strip().upper()
        == "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE"
    ):
        return "CALIBRATION_AXIS_SIDE_MISMATCH"

    if not isinstance(target_selection, dict):
        return None
    excluded_patterns = target_selection.get("panel_exclude_y_axis_patterns")
    expected_units = target_selection.get("expected_units")
    target_title_patterns = [
        *(
            target_selection.get("y_axis_patterns")
            if isinstance(target_selection.get("y_axis_patterns"), list) else []
        ),
        *(
            target_selection.get("y_axis_title_patterns")
            if isinstance(target_selection.get("y_axis_title_patterns"), list) else []
        ),
    ]

    axis_label_evidence = metadata.get("axis_label_evidence")
    axis_label_evidence = (
        axis_label_evidence if isinstance(axis_label_evidence, dict) else {}
    )
    side = str(provenance.get("y_axis_side") or "").strip().upper()
    side_label = (
        axis_label_evidence.get("y_left_label") if side == "LEFT" else
        axis_label_evidence.get("y_right_label") if side == "RIGHT" else None
    )
    y_label = " ".join(
        str(value).strip()
        for value in (
            item.get("y_label"), metadata.get("y_axis_label"),
            metadata.get("y_label"), metadata.get("y_axis_text"), side_label,
        )
        if value not in (None, "")
    )
    y_unit = " ".join(
        str(value).strip()
        for value in (
            item.get("y_unit"), metadata.get("y_unit"),
            (metadata.get("y_calibration") or {}).get("unit")
            if isinstance(metadata.get("y_calibration"), dict) else None,
        )
        if value not in (None, "")
    )
    physical_axis_text = " ".join(part for part in (y_label, y_unit) if part)
    excluded_match = _profile_pattern_matches(excluded_patterns, physical_axis_text)
    expected_unit_match = _profile_pattern_matches(expected_units, y_unit)
    target_title_match = _profile_pattern_matches(
        target_title_patterns, y_label,
    )
    unit_conflict = bool(
        expected_units and y_unit and not expected_unit_match
    )
    if unit_conflict or (
        excluded_match and not (expected_unit_match and target_title_match)
    ):
        return "NON_TARGET_Y_AXIS_SERIES"
    return None


def _profile_panel_ocr_confirms_dual_axis(
    panel_series: list[dict],
    target_selection: Any,
) -> bool:
    """Check whether this Panel's OCR explicitly contains target and excluded Y axes."""
    if not isinstance(target_selection, dict):
        return False
    panel_ocr_parts = []
    for item in panel_series:
        provenance = item.get("trace_provenance")
        provenance = provenance if isinstance(provenance, dict) else {}
        metadata = provenance.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        ocr_evidence = metadata.get("profile_ocr_evidence")
        if isinstance(ocr_evidence, dict):
            text = _profile_gate_text(ocr_evidence.get("normalized_text"))
            if text:
                panel_ocr_parts.append(text)
        contexts = item.get("_panel_contexts")
        if isinstance(contexts, dict):
            text = _profile_gate_text(
                contexts.get("PANEL_OCR", contexts.get("panel_ocr"))
            )
            if text:
                panel_ocr_parts.append(text)
    panel_ocr = "\\n".join(panel_ocr_parts)
    return (
        _profile_pattern_matches(
            target_selection.get("panel_exclude_y_axis_patterns"), panel_ocr,
        )
        and _profile_pattern_matches(target_selection.get("y_axis_patterns"), panel_ocr)
    )


def _profile_panel_gate_reasons(
    panel_series: list[dict],
    target_selection: Any,
    *,
    multi_panel_figure: bool = False,
) -> list[str]:
    """Apply optional, domain-neutral Panel constraints from an external profile."""
    reasons = []
    calibrated_series = [
        item for item in panel_series if _is_valid_calibrated_curve(item)
    ]
    unresolved_curve_sides = []
    for item in calibrated_series:
        provenance = item.get("trace_provenance")
        provenance = provenance if isinstance(provenance, dict) else {}
        metadata = provenance.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        side_resolution = metadata.get("dual_y_axis_side_resolution")
        side_resolution = side_resolution if isinstance(side_resolution, dict) else {}
        unresolved_curve_sides.append(
            side_resolution.get("status") == "UNRESOLVED_NO_CURVE_SIDE_EVIDENCE"
            or side_resolution.get("calibration_side_mismatch") is True
        )
    if unresolved_curve_sides and all(unresolved_curve_sides):
        reasons.append("DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED")

    if not isinstance(target_selection, dict):
        return reasons
    target_sides = set()
    assigned_sides = []
    for item in calibrated_series:
        provenance = item.get("trace_provenance")
        provenance = provenance if isinstance(provenance, dict) else {}
        metadata = provenance.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        target_side = str(metadata.get("target_y_axis_side") or "").strip().upper()
        if target_side in {"LEFT", "RIGHT"}:
            target_sides.add(target_side)
        assignment = metadata.get("series_axis_assignment")
        assignment = assignment if isinstance(assignment, dict) else {}
        assigned_sides.append((
            str(assignment.get("status") or "").strip().upper(),
            str(assignment.get("selected_side") or "").strip().upper(),
        ))
    if len(calibrated_series) > 0 and len(target_sides) == 1:
        target_side = next(iter(target_sides))
        opposite_side = "LEFT" if target_side == "RIGHT" else "RIGHT"
        if all(
            status == "ASSIGNED" and selected_side == opposite_side
            for status, selected_side in assigned_sides
        ):
            reasons.append("TARGET_Y_AXIS_SIDE_SERIES_MISMATCH")
    minimum_y_max = _optional_float(target_selection.get("min_expected_y_max"))
    if minimum_y_max is not None:
        calibrated_y_maxima = []
        for item in panel_series:
            if not _is_valid_calibrated_curve(item):
                continue
            y_values = [
                float(point["y"])
                for point in (item.get("raw_curve") or {}).get("points") or []
            ]
            if y_values:
                calibrated_y_maxima.append(max(y_values))
        if calibrated_y_maxima and max(calibrated_y_maxima) < minimum_y_max:
            reasons.append("PANEL_Y_RANGE_BELOW_TARGET_MIN")

    excluded_patterns = target_selection.get("panel_exclude_y_axis_patterns")
    target_patterns = target_selection.get("y_axis_patterns")
    axis_text_parts = []
    panel_ocr_parts = []

    # Preserve a genuine dual-Y target when the opposite side has its own
    # expected unit and side-specific target-axis label evidence. Panel-wide
    # titles and figure-level OCR alone are deliberately insufficient.
    explicit_target_unit_sides: set[str] = set()
    for candidate in panel_series:
        candidate_provenance = candidate.get("trace_provenance")
        candidate_provenance = (
            candidate_provenance if isinstance(candidate_provenance, dict) else {}
        )
        candidate_metadata = candidate_provenance.get("metadata")
        candidate_metadata = (
            candidate_metadata if isinstance(candidate_metadata, dict) else {}
        )
        candidate_side = str(
            candidate_provenance.get("y_axis_side") or ""
        ).strip().upper()
        candidate_unit = _profile_gate_text(
            candidate.get("y_unit") or candidate_metadata.get("y_unit")
        )
        candidate_axis_labels = candidate_metadata.get("axis_label_evidence")
        if (
            candidate_side in {"LEFT", "RIGHT"}
            and isinstance(candidate_axis_labels, dict)
            and _profile_pattern_matches(
                target_selection.get("expected_units"), candidate_unit,
            )
        ):
            side_label_field = (
                "y_left_label" if candidate_side == "LEFT" else "y_right_label"
            )
            side_label = _profile_gate_text(
                candidate_axis_labels.get(side_label_field)
            )
            if _profile_pattern_matches(target_patterns, side_label):
                explicit_target_unit_sides.add(candidate_side)

    explicit_non_target_axis = False
    for item in panel_series:
        provenance = item.get("trace_provenance")
        provenance = provenance if isinstance(provenance, dict) else {}
        metadata = provenance.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}

        for field in ("y_axis_label", "y_label", "y_axis_text", "y_axis", "axis_text"):
            text = _profile_gate_text(
                metadata.get(field) or (item.get("y_label") if field == "y_label" else None)
            )
            if text:
                axis_text_parts.append(text)

        panel_target_title = _profile_gate_text(
            metadata.get("panel_target_y_axis_title_evidence")
        )
        if panel_target_title:
            axis_text_parts.append(panel_target_title)

        y_unit_text = _profile_gate_text(
            item.get("y_unit") or metadata.get("y_unit")
        )
        y_label_text = _profile_gate_text(
            item.get("y_label")
            or metadata.get("y_axis_label")
            or metadata.get("y_label")
            or metadata.get("y_axis_text")
        )
        if y_unit_text:
            axis_text_parts.append(y_unit_text)
        # Evaluate the physical Y quantity and its unit as one expression too;
        # some Task Profile exclusions intentionally span both fields.
        if y_label_text and y_unit_text:
            axis_text_parts.append(f"{y_label_text} {y_unit_text}")

        # A positive title/OCR elsewhere in this Panel must not override an
        # explicitly excluded physical quantity on an individual exported curve.
        series_axis_text = " ".join(
            part for part in (
                y_unit_text,
                f"{y_label_text} {y_unit_text}" if y_label_text and y_unit_text else "",
            )
            if part
        )
        if (
            _profile_pattern_matches(excluded_patterns, series_axis_text)
            and not _profile_pattern_matches(
                target_selection.get("expected_units"), y_unit_text,
            )
        ):
            current_side = str(
                provenance.get("y_axis_side") or ""
            ).strip().upper()
            opposite_side = (
                "RIGHT" if current_side == "LEFT" else
                "LEFT" if current_side == "RIGHT" else None
            )
            if opposite_side not in explicit_target_unit_sides:
                explicit_non_target_axis = True

        # Axis calibration may be attached to the exported series or carried
        # in trace metadata. Preserve the profile's existing two-sided rule by
        # adding only the unit evidence to the same aggregate text.
        for calibration_container in (
            item.get("axis_calibration"),
            metadata.get("axis_calibration"),
        ):
            if not isinstance(calibration_container, dict):
                continue
            y_calibration = calibration_container.get("y")
            if isinstance(y_calibration, dict):
                text = _profile_gate_text(y_calibration.get("unit"))
                if text:
                    axis_text_parts.append(text)

        metadata_y_calibration = metadata.get("y_calibration")
        if isinstance(metadata_y_calibration, dict):
            text = _profile_gate_text(metadata_y_calibration.get("unit"))
            if text:
                axis_text_parts.append(text)
        side_calibrations = metadata.get("y_axis_calibrations")
        if isinstance(side_calibrations, dict):
            for side_calibration in side_calibrations.values():
                if isinstance(side_calibration, dict):
                    text = _profile_gate_text(side_calibration.get("unit"))
                    if text:
                        axis_text_parts.append(text)

        label_evidence = metadata.get("axis_label_evidence")
        if isinstance(label_evidence, dict):
            side = str(provenance.get("y_axis_side") or "").upper()
            label_fields = (
                ("y_left_label",) if side == "LEFT" else
                ("y_right_label",) if side == "RIGHT" else
                ("y_left_label", "y_right_label")
            )
            for field in label_fields:
                text = _profile_gate_text(label_evidence.get(field))
                if text:
                    axis_text_parts.append(text)

        ocr_evidence = metadata.get("profile_ocr_evidence")
        if isinstance(ocr_evidence, dict):
            text = _profile_gate_text(ocr_evidence.get("normalized_text"))
            if text:
                panel_ocr_parts.append(text)
        contexts = item.get("_panel_contexts")
        if isinstance(contexts, dict):
            text = _profile_gate_text(
                contexts.get("PANEL_OCR", contexts.get("panel_ocr"))
            )
            if text:
                panel_ocr_parts.append(text)
            # The pipeline's generic PANEL context preserves caption, X-axis,
            # and Y-axis text as ordered lines. When no separate label/evidence
            # field exists, the final line is the available Y-axis label.
            panel_context = contexts.get("PANEL")
            if isinstance(panel_context, str):
                panel_lines = [
                    line.strip() for line in panel_context.splitlines()
                    if line.strip()
                ]
                if len(panel_lines) >= 2:
                    axis_text_parts.append(panel_lines[-1])

    axis_text = "\n".join(axis_text_parts)
    panel_ocr = "\n".join(panel_ocr_parts)
    exclusion_text = "\n".join(part for part in (axis_text, panel_ocr) if part)
    # Keep per-series quarantine strict, but do not classify the entire
    # Panel as a non-target panel when its own OCR explicitly contains both
    # the excluded axis quantity and the configured target-axis quantity.
    # This is the dual-Y case: the wrong-side curve remains quarantined while
    # the Panel itself is not discarded as an unrelated plot.
    panel_ocr_confirms_dual_axis = (
        _profile_pattern_matches(excluded_patterns, panel_ocr)
        and _profile_pattern_matches(target_patterns, panel_ocr)
    )
    panel_ocr_confirms_dual_axis = _profile_panel_ocr_confirms_dual_axis(
        panel_series, target_selection,
    )
    if explicit_non_target_axis and not panel_ocr_confirms_dual_axis:
        reasons.append("NON_TARGET_PANEL_AXIS_MISMATCH")
    elif (
        _profile_pattern_matches(excluded_patterns, exclusion_text)
        and not _profile_pattern_matches(target_patterns, exclusion_text)
    ):
        reasons.append("NON_TARGET_PANEL_AXIS_MISMATCH")

    if multi_panel_figure and target_selection.get("require_primary_target_match") is True:
        primary_patterns = [
            *(
                target_selection.get("y_axis_patterns")
                if isinstance(target_selection.get("y_axis_patterns"), list) else []
            ),
            *(
                target_selection.get("y_axis_title_patterns")
                if isinstance(target_selection.get("y_axis_title_patterns"), list) else []
            ),
        ]
        primary_match = (
            _profile_pattern_matches(primary_patterns, axis_text)
            or _profile_pattern_matches(primary_patterns, panel_ocr)
        )
        expected_unit_match = _profile_pattern_matches(
            target_selection.get("expected_units"), exclusion_text,
        )
        direct_axis_match = False
        for item in panel_series:
            provenance = item.get("trace_provenance")
            provenance = provenance if isinstance(provenance, dict) else {}
            metadata = provenance.get("metadata")
            metadata = metadata if isinstance(metadata, dict) else {}
            reason = str(
                metadata.get("panel_axis_title_match_reason") or ""
            ).strip().upper()
            if reason in {"RASTER_AXIS_TITLE_MATCH", "VECTOR_AXIS_TITLE_MATCH"}:
                direct_axis_match = True
                break
        if not primary_match and not expected_unit_match and not direct_axis_match:
            reasons.append("PANEL_MISSING_PRIMARY_TARGET_EVIDENCE")
    return reasons


def _validated_expected_range(value: Any) -> dict[str, float] | None:
    if not isinstance(value, dict):
        return None
    minimum, maximum = value.get("min"), value.get("max")
    if (
        not isinstance(minimum, (int, float)) or isinstance(minimum, bool)
        or not isinstance(maximum, (int, float)) or isinstance(maximum, bool)
    ):
        return None
    minimum, maximum = float(minimum), float(maximum)
    if not math.isfinite(minimum) or not math.isfinite(maximum) or minimum >= maximum:
        return None
    return {"min": minimum, "max": maximum}


def _validated_expected_y_range(value: Any) -> dict[str, float] | None:
    return _validated_expected_range(value)


def _validated_expected_x_range(value: Any) -> dict[str, float] | None:
    return _validated_expected_range(value)


def _load_profile_target_selection(destination: Path) -> dict[str, Any]:
    """Resolve generic Panel-gate settings from the external profile audit."""
    try:
        audit = json.loads(
            (destination / "profile_prefilter_audit.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return {}
    profile_id = audit.get("profile_id") if isinstance(audit, dict) else None
    if not isinstance(profile_id, str) or not profile_id.strip():
        return {}
    try:
        from .profiles import load_task_profile
        profile = load_task_profile(profile_id)
    except (FileNotFoundError, KeyError, ValueError, RuntimeError):
        return {}
    selection = profile.get("target_selection")
    return dict(selection) if isinstance(selection, dict) else {}


def _load_profile_expected_range(
    destination: Path, axis: str,
) -> dict[str, float] | None:
    """Resolve one optional physical-coordinate range from the profile audit."""
    selection = _load_profile_target_selection(destination)
    return _validated_expected_range(selection.get(f"expected_{axis}_range"))


def _load_profile_expected_y_range(destination: Path) -> dict[str, float] | None:
    return _load_profile_expected_range(destination, "y")


def _load_profile_expected_x_range(destination: Path) -> dict[str, float] | None:
    return _load_profile_expected_range(destination, "x")

def _curve_sanity_flags(
    points: Any, expected_y_range: Any = None, expected_x_range: Any = None,
) -> list[str]:
    """Flag degenerate geometry using only finite physical x/y coordinates."""
    raw_points = list(points or [])
    physical_points = []
    for point in raw_points:
        if not isinstance(point, dict):
            continue
        x_value, y_value = point.get("x"), point.get("y")
        if (
            not isinstance(x_value, (int, float)) or isinstance(x_value, bool)
            or not isinstance(y_value, (int, float)) or isinstance(y_value, bool)
        ):
            continue
        x_numeric, y_numeric = float(x_value), float(y_value)
        if math.isfinite(x_numeric) and math.isfinite(y_numeric):
            physical_points.append((x_numeric, y_numeric))

    flags = []
    if len(raw_points) < 2:
        flags.append("SINGLE_POINT_ONLY")
    if len(physical_points) >= 2:
        x_values = [point[0] for point in physical_points]
        if max(x_values) - min(x_values) <= 1e-9:
            flags.append("X_CONSTANT")
    if len(physical_points) >= 10:
        y_values = [point[1] for point in physical_points]
        if max(y_values) - min(y_values) <= 1e-9:
            flags.append("Y_CONSTANT")
    valid_x_range = _validated_expected_x_range(expected_x_range)
    if valid_x_range and physical_points:
        x_values = [point[0] for point in physical_points]
        if (
            min(x_values) < valid_x_range["min"]
            or max(x_values) > valid_x_range["max"]
        ):
            flags.append("OUT_OF_PROFILE_X_BOUNDS")
    valid_y_range = _validated_expected_y_range(expected_y_range)
    if valid_y_range and physical_points:
        y_values = [point[1] for point in physical_points]
        if (
            min(y_values) < valid_y_range["min"]
            or max(y_values) > valid_y_range["max"]
        ):
            flags.append("OUT_OF_PROFILE_Y_BOUNDS")
    return flags


def _standardize_axis(value: float | None, source_unit: Any, target_unit: Any) -> dict[str, Any]:
    if target_unit is None:
        return {"standardized_value": None, "standardized_unit": None,
                "standardization_status": "NOT_REQUESTED", "method_id": None, "evidence_id": None}
    if not isinstance(target_unit, str) or not target_unit.strip():
        return {"standardized_value": None, "standardized_unit": None,
                "standardization_status": "INVALID_CONFIGURATION", "method_id": None, "evidence_id": None}
    if value is None:
        return {"standardized_value": None, "standardized_unit": None,
                "standardization_status": "UNRESOLVED_MISSING_NUMERIC_VALUE",
                "method_id": None, "evidence_id": None}
    result = standardize_measurement_value(value, source_unit, target_unit.strip())
    if result["standardization_status"] != "DETERMINISTIC_DIMENSIONAL_CONVERSION":
        result["standardized_value"] = None
        result["standardized_unit"] = None
        result["method_id"] = None
        result["evidence_id"] = None
    return result


def _standardization_summary(
    standardization: dict, x_value: float | None, y_value: float | None,
    x_unit: Any, y_unit: Any, point: dict,
) -> dict[str, Any]:
    status = standardization.get("status", "NOT_PERFORMED")
    if status == "INVALID_CONFIGURATION":
        invalid = {"standardized_value": None, "standardized_unit": None,
                   "standardization_status": "INVALID_CONFIGURATION",
                   "method_id": None, "evidence_id": None}
        return {"x": invalid, "y": dict(invalid), "status": "INVALID_CONFIGURATION",
                "method_id": None, "evidence_id": None}
    if status == "REQUESTED":
        x_result = _standardize_axis(x_value, x_unit, standardization.get("x_target_unit"))
        y_result = _standardize_axis(y_value, y_unit, standardization.get("y_target_unit"))
        requested = [r for r in (x_result, y_result) if r["standardization_status"] != "NOT_REQUESTED"]
        converted = [r for r in requested if r["standardization_status"] == "DETERMINISTIC_DIMENSIONAL_CONVERSION"]
        if requested and len(converted) == len(requested):
            overall = "DETERMINISTIC_DIMENSIONAL_CONVERSION"
        elif converted:
            overall = "PARTIAL_DIMENSIONAL_STANDARDIZATION"
        elif requested:
            statuses = {r["standardization_status"] for r in requested}
            overall = next(iter(statuses)) if len(statuses) == 1 else "UNRESOLVED_STANDARDIZATION"
        else:
            overall = "NOT_PERFORMED"
        methods = sorted({r["method_id"] for r in converted if r.get("method_id")})
        evidences = [
            f"{axis}:{r['evidence_id']}"
            for axis, r in (("x", x_result), ("y", y_result)) if r.get("evidence_id")
        ]
        return {"x": x_result, "y": y_result, "status": overall,
                "method_id": ";".join(methods) if methods else None,
                "evidence_id": ";".join(evidences) if evidences else None}

    # Backward compatibility for materialized point values with explicit method/evidence IDs.
    legacy_method = standardization.get("method_id")
    legacy_evidence = standardization.get("evidence_id")
    legacy_ok = (status == "DETERMINISTIC_DIMENSIONAL_CONVERSION"
                 and bool(legacy_method) and bool(legacy_evidence))
    if legacy_ok:
        x_std = _optional_float(point.get("x_value_standardized"))
        y_std = _optional_float(point.get("y_value_standardized"))
        x_unit_std = point.get("x_unit_standardized") if x_std is not None else None
        y_unit_std = point.get("y_unit_standardized") if y_std is not None else None
        x_result = {
            "standardized_value": x_std, "standardized_unit": x_unit_std,
            "standardization_status": (
                "DETERMINISTIC_DIMENSIONAL_CONVERSION"
                if x_std is not None and x_unit_std else "NOT_REQUESTED"
            ), "method_id": legacy_method, "evidence_id": legacy_evidence,
        }
        y_result = {
            "standardized_value": y_std, "standardized_unit": y_unit_std,
            "standardization_status": (
                "DETERMINISTIC_DIMENSIONAL_CONVERSION"
                if y_std is not None and y_unit_std else "NOT_REQUESTED"
            ), "method_id": legacy_method, "evidence_id": legacy_evidence,
        }
        return {"x": x_result, "y": y_result, "status": status,
                "method_id": legacy_method, "evidence_id": legacy_evidence}
    no_request = {"standardized_value": None, "standardized_unit": None,
                  "standardization_status": "NOT_REQUESTED", "method_id": None, "evidence_id": None}
    return {"x": no_request, "y": dict(no_request), "status": "NOT_PERFORMED",
            "method_id": None, "evidence_id": None}


def _make_row(record: dict, point: dict, associations: dict) -> dict[str, Any]:
    metadata = _decode_json(record.get("metadata_json"), {})
    warnings = _series_compatibility_warnings(record, associations, metadata)
    standardization = metadata.get("standardization") if isinstance(metadata.get("standardization"), dict) else {}
    subject_ids = sorted({
        item["entity_id"] for item in associations.get("subject_links", [])
        if item.get("entity_id")
    })
    x_value = _optional_float(point.get("x_value"))
    x_label = point.get("x_label") or None
    y_value = _optional_float(point.get("y_value"))
    standardization_result = _standardization_summary(
        standardization, x_value, y_value, record.get("x_unit"), record.get("y_unit"), point
    )
    x_standardized = standardization_result["x"]
    y_standardized = standardization_result["y"]
    point_index = _optional_int(point.get("point_index"))
    pixel_x = _optional_float(point.get("pixel_x"))
    pixel_y = _optional_float(point.get("pixel_y"))
    y_err_low = _optional_float(point.get("y_err_low"))
    y_err_high = _optional_float(point.get("y_err_high"))
    return {
        "paper_id": record["paper_id"],
        "input_fingerprint": record.get("input_fingerprint"),
        "series_id": record["series_id"],
        "measurement_id": record.get("measurement_id"),
        "figure_id": record["figure_id"],
        "panel_id": record["panel_id"],
        "technique": record["technique"],
        "domain": record["domain"],
        "series_label": record["label"],
        "point_index": point_index,
        "x_value": x_value,
        "x_label": x_label,
        "y_value": y_value,
        "x_unit": record["x_unit"],
        "y_unit": record["y_unit"],
        "x_value_raw": x_value,
        "x_label_raw": x_label,
        "y_value_raw": y_value,
        "x_unit_raw": record["x_unit"],
        "y_unit_raw": record["y_unit"],
        "x_value_standardized": x_standardized.get("standardized_value"),
        "y_value_standardized": y_standardized.get("standardized_value"),
        "x_unit_standardized": x_standardized.get("standardized_unit"),
        "y_unit_standardized": y_standardized.get("standardized_unit"),
        "standardization_method_id": standardization_result["method_id"],
        "standardization_evidence_id": standardization_result["evidence_id"],
        "standardization_status": standardization_result["status"],
        "x_standardization_status": x_standardized["standardization_status"],
        "y_standardization_status": y_standardized["standardization_status"],
        "y_axis_side": record["y_axis_side"],
        "scale_type": record.get("scale_type", "UNKNOWN"),
        "baseline_comparable": record.get("baseline_comparable"),
        "offset_value": _optional_float(record.get("offset_value")),
        "normalization_provenance_json": record.get("normalization_provenance_json"),
        "pixel_x": pixel_x,
        "pixel_y": pixel_y,
        "y_err_low": y_err_low,
        "y_err_high": y_err_high,
        "err_type": point.get("err_type") or "UNKNOWN",
        "subject_entity_ids_json": json.dumps(subject_ids, ensure_ascii=False, sort_keys=True),
        "subject_links_json": json.dumps(
            associations.get("subject_links", []), ensure_ascii=False, sort_keys=True
        ),
        "conditions_json": json.dumps(
            associations.get("conditions", []), ensure_ascii=False, sort_keys=True
        ),
        "synthesis_processes_json": json.dumps(
            associations.get("synthesis_processes", []), ensure_ascii=False, sort_keys=True
        ),
        "measurement_links_json": json.dumps(
            associations.get("measurement_links", []), ensure_ascii=False, sort_keys=True
        ),
        "cross_validation_json": json.dumps(
            associations.get("cross_validation"), ensure_ascii=False, sort_keys=True
        ),
        "unresolved_conditions_json": json.dumps(
            associations.get("unresolved_paper_conditions", []),
            ensure_ascii=False, sort_keys=True,
        ),
        "compatibility_status": "NOT_HARMONIZED",
        "compatibility_warnings_json": json.dumps(warnings, ensure_ascii=False),
        "qc_status": record["qc_status"],
        "review_state": record["review_state"],
        "extraction_status": record.get("extraction_status"),
        "source_manifest": f"papers/{record['paper_id']}/paper_manifest.json",
        "source_digitization": f"papers/{record['paper_id']}/digitization.json",
    }


def export_dataset(catalog: Catalog, output_root: Path, destination: Path,
                   filters: dict, include_review_required: bool = True,
                   fmt: str = "csv", series_batch_size: int = 250) -> dict:
    selected_filters = dict(filters)
    if not include_review_required:
        selected_filters["review_state"] = "REVIEWED_ACCEPTED"

    if fmt not in {"csv", "json"}:
        raise ValueError("format must be csv or json")
    destination.mkdir(parents=True, exist_ok=True)
    data_path = destination / ("dataset.csv" if fmt == "csv" else "dataset.json")
    series_metadata_path = destination / "series_metadata.jsonl"
    warning_path = destination / "warnings.jsonl"
    series_count = 0
    point_count = 0
    warning_counts: dict[str, int] = {}
    warning_samples: list[dict] = []

    def add_warning(series_id: str, code: str, detail: str | None = None):
        warning_counts[code] = warning_counts.get(code, 0) + 1
        warning = {"series_id": series_id, "warning": code}
        if detail:
            warning["detail"] = detail
        if len(warning_samples) < 500:
            warning_samples.append(warning)
        warning_stream.write(json.dumps(warning, ensure_ascii=False) + "\n")

    with warning_path.open("w", encoding="utf-8") as warning_stream, \
         series_metadata_path.open("w", encoding="utf-8") as metadata_stream:
        data_stream = (
            data_path.open("w", newline="", encoding="utf-8")
            if fmt == "csv" else data_path.open("w", encoding="utf-8")
        )
        try:
            csv_writer = csv.DictWriter(data_stream, fieldnames=FIELDS) if fmt == "csv" else None
            if csv_writer:
                csv_writer.writeheader()
            else:
                data_stream.write("[")
            first_json_row = True
            series_iterator = catalog.iter_query_series(selected_filters, batch_size=series_batch_size)

            def panel_key(row):
                return (row["paper_id"], row["figure_id"], row["panel_id"])

            for key, grouped_records in groupby(series_iterator, key=panel_key):
                panel_records = list(grouped_records)
                record_map = {record["series_id"]: record for record in panel_records}
                associations_map = {}
                for record in panel_records:
                    series_count += 1
                    raw_associations = catalog.series_associations(record["series_id"])
                    associations = _normalized_associations(raw_associations)
                    associations_map[record["series_id"]] = associations
                    series_metadata = _decode_json(record.get("metadata_json"), {})
                    warnings = _series_compatibility_warnings(record, associations, series_metadata)
                    for warning in warnings:
                        add_warning(record["series_id"], warning)

                    metadata_record = {
                        "export_schema_version": "1.2",
                        "paper_id": record["paper_id"],
                        "input_fingerprint": record.get("input_fingerprint"),
                        "series_id": record["series_id"],
                        "measurement_id": record.get("measurement_id"),
                        "figure_id": record["figure_id"],
                        "panel_id": record["panel_id"],
                        "technique": record.get("technique"),
                        "domain": record.get("domain"),
                        "label": record.get("label"),
                        "x_unit": record.get("x_unit"),
                        "y_unit": record.get("y_unit"),
                        "x_unit_raw": record.get("x_unit"),
                        "y_unit_raw": record.get("y_unit"),
                        "standardization_status": (
                            series_metadata.get("standardization", {}).get("status", "NOT_PERFORMED")
                            if isinstance(series_metadata.get("standardization"), dict)
                            else "NOT_PERFORMED"
                        ),
                        "standardization_request": series_metadata.get("standardization"),
                        "x_value_standardized": None,
                        "y_value_standardized": None,
                        "x_unit_standardized": None,
                        "y_unit_standardized": None,
                        "standardization_method_id": None,
                        "standardization_evidence_id": None,
                        "y_axis_side": record.get("y_axis_side"),
                        "scale_type": record.get("scale_type", "UNKNOWN"),
                        "baseline_comparable": record.get("baseline_comparable"),
                        "offset_value": record.get("offset_value"),
                        "normalization_provenance": _decode_json(
                            record.get("normalization_provenance_json"), None
                        ),
                        "subject_links": associations["subject_links"],
                        "conditions": associations["conditions"],
                        "series_metadata": series_metadata,
                        "qc_status": record.get("qc_status"),
                        "review_state": record.get("review_state"),
                        "extraction_status": record.get("extraction_status"),
                        "compatibility_status": "NOT_HARMONIZED",
                        "compatibility_warnings": warnings,
                        "source_manifest": f"papers/{record['paper_id']}/paper_manifest.json",
                        "source_digitization": f"papers/{record['paper_id']}/digitization.json",
                    }
                    metadata_stream.write(json.dumps(metadata_record, ensure_ascii=False) + "\n")

                paper_id, figure_id, panel_id = key
                points_path = (
                    output_root / "papers" / paper_id / "series" /
                    f"{figure_id}__{panel_id}" / "panel_series.csv"
                )
                if not points_path.is_file():
                    for series_id in record_map:
                        add_warning(series_id, "CANONICAL_POINTS_FILE_MISSING")
                    continue
                with points_path.open("r", newline="", encoding="utf-8") as points_stream:
                    for point in csv.DictReader(points_stream):
                        record = record_map.get(point["series_id"])
                        if record is None:
                            continue
                        row = _make_row(record, point, associations_map[record["series_id"]])
                        for axis in ("x", "y"):
                            axis_status = row[f"{axis}_standardization_status"]
                            if axis_status.startswith("UNRESOLVED") or axis_status == "INVALID_CONFIGURATION":
                                add_warning(
                                    record["series_id"],
                                    f"STANDARDIZATION_{axis.upper()}_{axis_status}",
                                )
                        if csv_writer:
                            csv_writer.writerow(row)
                        else:
                            if not first_json_row:
                                data_stream.write(",")
                            data_stream.write(json.dumps(row, ensure_ascii=False))
                            first_json_row = False
                        point_count += 1
            if fmt == "json":
                data_stream.write("]\n")
            data_stream.flush()
        finally:
            data_stream.close()

    manifest = {
        "schema_version": "1.2",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "row_granularity": "one_row_per_digitized_series_point",
        "raw_value_policy": (
            "x_value/y_value and *_raw columns retain the reconstructed original axis values "
            "and units. Standardized columns are populated only when digitization_overrides.json "
            "explicitly requests a target unit and the deterministic dimensional factor table "
            "supports the exact conversion. The original columns are never overwritten."
        ),
        "standardization_policy": (
            "Per-axis x_target_unit/y_target_unit requests are opt-in. Each axis reports its own "
            "status. Unsupported or missing-unit conversions remain unresolved. Electrode-reference "
            "scale conversions are separate and are never performed by dimensional unit factors."
        ),
        "subject_condition_policy": (
            "Every point row carries its series-level subject links and measurement conditions "
            "as JSON; series_metadata.jsonl remains a companion audit record."
        ),
        "format": fmt,
        "filters": selected_filters,
        "include_review_required": include_review_required,
        "series_count": series_count,
        "point_count": point_count,
        "data_file": data_path.name,
        "series_metadata_file": series_metadata_path.name,
        "warnings_file": warning_path.name,
        "warning_counts": warning_counts,
        "warning_sample_count": len(warning_samples),
        "warning_samples": warning_samples,
        "compatibility_policy": (
            "No automatic merging or conversion across unresolved reference scales, units, "
            "capacity bases, cell scopes, analyte metrics, or experimental conditions. "
            "Rows carry compatibility_status=NOT_HARMONIZED until a separate validated "
            "harmonization stage is implemented."
        ),
        "qc_policy": (
            "Only REVIEWED_ACCEPTED records are included when include_review_required=false. "
            "Unreviewed rows remain explicitly flagged otherwise."
        ),
        "streaming": {
            "series_batch_size": series_batch_size,
            "point_rows_buffered": 1,
            "warnings_written_incrementally": True,
        },
    }
    atomic_write_json(destination / "export_manifest.json", manifest)
    return manifest


def _causal_contexts_for_series(
    record: dict, metadata: dict, contexts_by_series: dict[str, dict] | None,
) -> dict[str, str]:
    supplied = {}
    if isinstance(contexts_by_series, dict):
        candidate = contexts_by_series.get(str(record.get("series_id")))
        if isinstance(candidate, dict):
            supplied = candidate
    embedded = metadata.get("condition_contexts")
    if isinstance(embedded, dict):
        supplied = {**embedded, **supplied}

    panel_parts = [
        metadata.get("panel_caption"),
        metadata.get("panel_context"),
        metadata.get("axis_text"),
        metadata.get("x_axis_label"),
        metadata.get("y_axis_label"),
    ]
    defaults = {
        "PAPER": metadata.get("paper_context") or metadata.get("paper_text") or "",
        "FIGURE": metadata.get("figure_caption") or metadata.get("figure_context") or "",
        "PANEL": "\n".join(str(value) for value in panel_parts if value),
        "SERIES": (
            metadata.get("legend_label") or record.get("legend_label")
            or metadata.get("object_name") or record.get("object_name")
            or record.get("label") or metadata.get("series_context") or ""
        ),
    }
    result = {}
    for level, default in defaults.items():
        value = supplied.get(level, supplied.get(level.lower(), default))
        if isinstance(value, (list, tuple)):
            result[level] = "\n".join(str(part) for part in value if part is not None)
        else:
            result[level] = str(value or "")
    figure_id = supplied.get(
        "FIGURE_ID", supplied.get("figure_id", metadata.get("figure_id") or record.get("figure_id") or "")
    )
    result["FIGURE_ID"] = str(figure_id or "")
    panel_ocr = supplied.get(
        "PANEL_OCR",
        supplied.get(
            "panel_ocr",
            (metadata.get("profile_ocr_evidence") or {}).get("normalized_text")
            if isinstance(metadata.get("profile_ocr_evidence"), dict) else "",
        ),
    )
    result["PANEL_OCR"] = str(panel_ocr or "")
    panel_legend = supplied.get(
        "PANEL_LEGEND",
        supplied.get("panel_legend", metadata.get("panel_legend") or ""),
    )
    if isinstance(panel_legend, (list, tuple)):
        result["PANEL_LEGEND"] = "\n".join(
            str(part) for part in panel_legend if part is not None
        )
    else:
        result["PANEL_LEGEND"] = str(panel_legend or "")
    return result


def _causal_condition_identity(condition: dict) -> str:
    return json.dumps(
        {
            "status": condition.get("status"),
            "value": condition.get("value"),
            "unit": condition.get("unit"),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _causal_csv_value(value: Any) -> Any:
    if value in (None, ""):
        return None
    number = _optional_float(value)
    return number if number is not None else value


def _read_causal_curve(
    output_root: Path, record: dict,
) -> tuple[list[dict], str | None, str]:
    paper_id = str(record["paper_id"])
    figure_id = str(record["figure_id"])
    panel_id = str(record["panel_id"])
    series_id = str(record["series_id"])
    points_path = (
        output_root / "papers" / paper_id / "series"
        / f"{figure_id}__{panel_id}" / "panel_series.csv"
    )
    relative_path = points_path.relative_to(output_root).as_posix()
    if not points_path.is_file():
        return [], relative_path, "CANONICAL_POINTS_FILE_MISSING"

    points = []
    with points_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row.get("series_id") != series_id:
                continue
            x_numeric = _optional_float(row.get("x_value"))
            x_label = row.get("x_label") or None
            x_value = x_numeric if x_numeric is not None else x_label
            points.append({
                "point_index": _optional_int(row.get("point_index")),
                "x": x_value,
                "y": _optional_float(row.get("y_value")),
                "x_raw": row.get("x_value") or None,
                "x_label_raw": x_label,
                "y_raw": row.get("y_value") or None,
                "pixel_x": _optional_float(row.get("pixel_x")),
                "pixel_y": _optional_float(row.get("pixel_y")),
                "pixel_xy": [
                    _optional_float(row.get("pixel_x")),
                    _optional_float(row.get("pixel_y")),
                ],
                "path_segment_index": _optional_int(row.get("path_segment_index")),
                "y_axis_side": row.get("y_axis_side") or None,
                "y_mapping_status": row.get("y_mapping_status") or None,
                "source_reference": {
                    "file": relative_path,
                    "csv_row": reader.line_num,
                },
            })
    status = "AVAILABLE" if points else "NO_EXTRACTED_TRACE"
    return points, relative_path, status


def export_causal_ready_bundle(
    catalog: Catalog,
    output_root: Path,
    destination: Path,
    filters: dict | None = None,
    condition_slots: list[dict] | dict | None = None,
    contexts_by_series: dict[str, dict] | None = None,
    include_review_required: bool = True,
    series_batch_size: int = 250,
) -> dict:
    """Export raw curves, condition bindings, and deterministic within-panel groups.

    Condition text is supplied through contexts_by_series or the series metadata
    condition_contexts object. The rule engine uses only caller-supplied slot
    specifications; it contains no discipline-specific vocabulary.
    """
    import hashlib

    from .condition_binding import bind_conditions

    selected_filters = dict(filters or {})
    if not include_review_required:
        selected_filters["review_state"] = "REVIEWED_ACCEPTED"
    destination.mkdir(parents=True, exist_ok=True)

    # Slot specifications are caller-supplied configuration. Unspecified slots
    # stay conservative (required); optional categorical conflicts are retained
    # as warnings, while all other conflicts remain fail-closed.
    slot_specs: dict[str, dict] = {}
    if isinstance(condition_slots, dict):
        for name, spec in condition_slots.items():
            slot_specs[str(name)] = dict(spec) if isinstance(spec, dict) else {"regex": spec}
    elif isinstance(condition_slots, (list, tuple)):
        for spec in condition_slots:
            if not isinstance(spec, dict):
                continue
            name = (
                spec.get("slot_name") or spec.get("name")
                or spec.get("slot") or spec.get("id")
            )
            if name:
                slot_specs[str(name)] = spec

    panels = []
    series_count = 0
    point_count = 0
    missing_curve_count = 0

    def panel_key(row):
        return (row["paper_id"], row["figure_id"], row["panel_id"])

    series_iterator = catalog.iter_query_series(
        selected_filters, batch_size=series_batch_size
    )
    marker_candidates_by_panel = _load_marker_candidates_by_panel(
        destination, selected_filters
    )
    profile_target_selection = _load_profile_target_selection(destination)
    profile_expected_y_range = _validated_expected_range(
        profile_target_selection.get("expected_y_range")
    )
    profile_expected_x_range = _validated_expected_range(
        profile_target_selection.get("expected_x_range")
    )

    def append_marker_candidates(key, panel_series):
        nonlocal series_count, point_count, missing_curve_count
        if not include_review_required:
            return
        for candidate in marker_candidates_by_panel.pop(key, []):
            candidate_id = str(candidate.get("candidate_id") or "marker-candidate")
            if candidate_id.strip().casefold().startswith("marker-overlap-"):
                continue
            marker_series_id = f"marker:{candidate_id}"
            paper_id, figure_id, panel_id = key
            marker_label = (
                candidate.get("label") or candidate.get("source_series_id") or candidate_id
            )
            axis_calibration = candidate.get("axis_calibration")
            axis_calibration = axis_calibration if isinstance(axis_calibration, dict) else {}
            candidate_trace = candidate.get("trace_provenance")
            candidate_trace = candidate_trace if isinstance(candidate_trace, dict) else {}
            candidate_metadata = {
                "candidate_id": candidate_id,
                "candidate_type": candidate.get("candidate_type"),
                "source_image": candidate.get("source_image"),
                "axis_calibration": axis_calibration,
                "condition_contexts": (
                    candidate.get("condition_contexts")
                    if isinstance(candidate.get("condition_contexts"), dict) else {}
                ),
                "trace_provenance": candidate_trace,
                "legend_exclusion": candidate.get("legend_exclusion", {}),
                "diagnostics": candidate.get("diagnostics", {}),
                "audit_image": candidate.get("audit_image"),
            }
            candidate_semantic_metadata = candidate.get("metadata")
            if not isinstance(candidate_semantic_metadata, dict):
                candidate_semantic_metadata = candidate_trace.get("metadata")
            candidate_condition_bindings = candidate.get("condition_bindings")
            if not isinstance(candidate_condition_bindings, dict):
                candidate_condition_bindings = candidate_trace.get("condition_bindings")
            if (
                not isinstance(candidate_condition_bindings, dict)
                and isinstance(candidate_semantic_metadata, dict)
            ):
                candidate_condition_bindings = candidate_semantic_metadata.get(
                    "condition_bindings"
                )
            candidate_metadata["condition_bindings"] = candidate_condition_bindings
            marker_record = {
                "paper_id": paper_id,
                "figure_id": figure_id,
                "panel_id": panel_id,
                "series_id": marker_series_id,
                "label": marker_label,
                "x_label": candidate.get("x_label"),
                "extraction_method": candidate.get("extraction_method"),
                "extraction_status": candidate.get("extraction_status"),
            }
            contexts = _causal_contexts_for_series(
                marker_record, candidate_metadata, contexts_by_series
            )
            panel_legend_labels = set(
                identity
                for line in str(contexts.get("PANEL_LEGEND") or "").splitlines()
                if (identity := _causal_object_name(line)) is not None
            )
            for panel_item in panel_series:
                data_object = panel_item.get("data_object")
                data_object = data_object if isinstance(data_object, dict) else {}
                panel_label = data_object.get("object_name") or data_object.get("series_label")
                panel_identity = _causal_object_name(panel_label)
                if panel_identity is not None:
                    panel_legend_labels.add(panel_identity)
            contexts["PANEL_LEGEND"] = "\n".join(sorted(
                panel_legend_labels, key=str.casefold,
            ))
            marker_points = []
            source_image = candidate.get("source_image")
            source_file = f"papers/{paper_id}/{source_image}" if source_image else None
            for point_index, point in enumerate(candidate.get("points") or []):
                if not isinstance(point, dict):
                    continue
                pixel_x = _optional_float(point.get("pixel_x"))
                pixel_y = _optional_float(point.get("pixel_y"))
                physical_x = _map_marker_axis_value(axis_calibration.get("x"), pixel_x)
                physical_y = _map_marker_axis_value(axis_calibration.get("y"), pixel_y)
                point_provenance = (
                    point.get("point_provenance")
                    or candidate_trace.get("point_provenance")
                    or "DIRECT_MARKER_CENTROID"
                )
                marker_points.append({
                    "point_index": (
                        _optional_int(point.get("point_index"))
                        if point.get("point_index") is not None else point_index
                    ),
                    "x": physical_x,
                    "y": physical_y,
                    "x_raw": str(physical_x) if physical_x is not None else None,
                    "y_raw": str(physical_y) if physical_y is not None else None,
                    "x_unit": (
                        axis_calibration.get("x", {}).get("unit")
                        if isinstance(axis_calibration.get("x"), dict) else None
                    ),
                    "y_unit": (
                        axis_calibration.get("y", {}).get("unit")
                        if isinstance(axis_calibration.get("y"), dict) else None
                    ),
                    "pixel_x": pixel_x,
                    "pixel_y": pixel_y,
                    "pixel_xy": [pixel_x, pixel_y],
                    "point_provenance": point_provenance,
                    "source_reference": {
                        "file": source_file,
                        "candidate_id": candidate_id,
                    },
                })
            axis_metadata = dict(candidate_metadata)
            if isinstance(candidate_semantic_metadata, dict):
                axis_metadata.update(candidate_semantic_metadata)
            axis_metadata["axis_calibration"] = axis_calibration
            _apply_axis_condition_contexts(
                contexts, marker_record, axis_metadata, marker_points
            )
            bound_conditions = bind_conditions(condition_slots or [], contexts)
            bound_conditions = _merge_verified_semantic_bindings(
                bound_conditions, candidate_metadata
            )
            point_count += len(marker_points)
            if not marker_points:
                missing_curve_count += 1
            series_count += 1
            provenance = (
                candidate_trace.get("point_provenance")
                or candidate.get("provenance")
                or (
                    "DENSE_OVERLAP_UNCERTAIN"
                    if candidate.get("candidate_type") == "UNRESOLVED_RASTER_MARKER_REGION"
                    else "DIRECT_MARKER_CENTROID"
                )
            )
            panel_series.append({
                "series_id": marker_series_id,
                "data_object": {
                    "series_id": marker_series_id,
                    "measurement_id": None,
                    "object_name": _causal_object_name(marker_label),
                    "series_label": _causal_object_name(marker_label),
                    "technique": None,
                    "domain": None,
                    "object_type": candidate.get("candidate_type"),
                    "subject_links": [],
                    "measurement_links": [],
                },
                "conditions": {
                    "rule_bound_conditions": bound_conditions,
                    "linked_experiment_conditions": [],
                    "linked_unresolved_paper_conditions": [],
                    "linked_synthesis_processes": [],
                },
                "raw_curve": {
                    "status": "AVAILABLE" if marker_points else "NO_EXTRACTED_TRACE",
                    "source_file": source_file,
                    "points": marker_points,
                    "point_count": len(marker_points),
                    "curve_sanity_flags": _curve_sanity_flags(marker_points, profile_expected_y_range, profile_expected_x_range),
                    "point_semantics": (
                        "Direct marker-centroid coordinates; physical values are populated "
                        "only when the corresponding numeric axis calibration is valid."
                    ),
                },
                "trace_provenance": {
                    "extraction_method": candidate.get("extraction_method"),
                    "extraction_status": candidate.get("extraction_status"),
                    "point_provenance": provenance,
                    "qc_status": "PROVISIONAL_MARKER_CANDIDATE",
                    "review_state": "NEEDS_REVIEW",
                    "y_axis_side": None,
                    "metadata": candidate_metadata,
                    "source_digitization": f"papers/{paper_id}/digitization.json",
                },
                "_bound_conditions": bound_conditions,
                "_panel_contexts": contexts,
            })

    def append_panel(key, panel_series):
        paper_id, figure_id, panel_id = key
        group_key = json.dumps(
            [str(paper_id), str(figure_id), str(panel_id)],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        group_digest = hashlib.sha256(group_key.encode("utf-8")).hexdigest()[:20]
        panel_contrast_group_id = f"pcg-{group_digest}"
        quarantined_out_of_bounds_series = []
        in_bounds_panel_series = []
        profile_diagnostic_series = []
        out_of_bounds_flags = {
            "OUT_OF_PROFILE_X_BOUNDS",
            "OUT_OF_PROFILE_Y_BOUNDS",
        }
        for item in panel_series:
            curve = item.get("raw_curve") or {}
            diagnostic_item = dict(item)
            diagnostic_curve = dict(curve)
            diagnostic_curve["status"] = (
                curve.get("original_status") or curve.get("status")
            )
            diagnostic_item["raw_curve"] = diagnostic_curve
            profile_diagnostic_series.append(diagnostic_item)
            flags = set(curve.get("curve_sanity_flags") or [])
            quarantine_reason = _causal_series_quarantine_reason(
                item, profile_target_selection,
            )
            if (
                quarantine_reason is not None
                or flags.intersection(out_of_bounds_flags)
                or _branch_fragment_requires_quarantine(item)
            ):
                # A wrong-side calibration can leave numerically plausible
                # physical Y values behind after its unit/title are cleared.
                # Retain the original evidence only in the explicit quarantine
                # collection; never expose it as an active AVAILABLE series.
                if quarantine_reason is not None:
                    item["quarantine_reason"] = quarantine_reason
                    curve["original_status"] = curve.get("status")
                    curve["status"] = "QUARANTINED_UNTRUSTED_AXIS_MAPPING"
                    item["raw_curve"] = curve
                item.pop("_bound_conditions", None)
                item.pop("_panel_contexts", None)
                quarantined_out_of_bounds_series.append(item)
            else:
                in_bounds_panel_series.append(item)
        panel_series = in_bounds_panel_series
        panel_count_row = None
        catalog_connection = getattr(catalog, "con", None)
        if catalog_connection is not None:
            try:
                panel_count_row = catalog_connection.execute(
                    "SELECT COUNT(DISTINCT panel_id) FROM series WHERE paper_id=? AND figure_id=?",
                    (key[0], key[1]),
                ).fetchone()
            except Exception:
                panel_count_row = None
        is_multi_panel_figure = bool(
            panel_count_row and int(panel_count_row[0] or 0) > 1
        )
        profile_diagnostic_input = panel_series or profile_diagnostic_series
        profile_gate_reasons = _profile_panel_gate_reasons(
            profile_diagnostic_input,
            profile_target_selection,
            multi_panel_figure=is_multi_panel_figure,
        )
        panel_ocr_confirms_dual_axis = _profile_panel_ocr_confirms_dual_axis(
            profile_diagnostic_input, profile_target_selection,
        )
        if not panel_series:
            quarantine_reasons = {
                str(item.get("quarantine_reason") or "")
                for item in quarantined_out_of_bounds_series
            }
            if (
                "CALIBRATION_AXIS_SIDE_MISMATCH" in quarantine_reasons
                and "DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED" not in profile_gate_reasons
            ):
                profile_gate_reasons.append("DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED")
            if (
                "NON_TARGET_Y_AXIS_SERIES" in quarantine_reasons
                and not panel_ocr_confirms_dual_axis
                and "NON_TARGET_PANEL_AXIS_MISMATCH" not in profile_gate_reasons
            ):
                profile_gate_reasons.append("NON_TARGET_PANEL_AXIS_MISMATCH")
        for item in panel_series:
            curve = item.get("raw_curve") or {}
            points = curve.get("points") or []
            if (
                curve.get("status") == "AVAILABLE"
                and _calibrated_physical_point_count(points) < MIN_CAUSAL_SERIES_POINTS
            ):
                flags = list(curve.get("curve_sanity_flags") or [])
                if "INSUFFICIENT_PHYSICAL_POINTS" not in flags:
                    flags.append("INSUFFICIENT_PHYSICAL_POINTS")
                curve["curve_sanity_flags"] = flags
                item["raw_curve"] = curve

        slot_names = sorted({
            slot for item in panel_series for slot in item["_bound_conditions"]
        })
        shared_controls = {}
        contrast_variables = {}
        unresolved_variables = {}
        for slot_name in slot_names:
            by_series = {
                item["series_id"]: item["_bound_conditions"][slot_name]
                for item in panel_series
            }
            conditions = list(by_series.values())
            statuses = {item.get("status") for item in conditions}
            identities = {_causal_condition_identity(item) for item in conditions}
            fully_known = statuses.issubset({"REPORTED", "EXPLICIT_ABSENT"})
            if fully_known and len(identities) == 1:
                shared_controls[slot_name] = conditions[0]
            elif fully_known and len(identities) > 1:
                contrast_variables[slot_name] = {
                    "comparison_status": "CONFIRMED_DIFFERENCE",
                    "by_series": by_series,
                }
            else:
                unresolved_variables[slot_name] = {
                    "comparison_status": "INCOMPLETE_OR_CONFLICTING_EVIDENCE",
                    "by_series": by_series,
                }

        # A distinct object or OCR legend identity is itself a valid SERIES-level
        # contrast, even when every configured numeric condition is shared.
        object_identity_by_series = {}
        normalized_object_identities = set()
        for item in panel_series:
            data_object = item.get("data_object")
            data_object = data_object if isinstance(data_object, dict) else {}
            trace_provenance = item.get("trace_provenance")
            trace_provenance = trace_provenance if isinstance(trace_provenance, dict) else {}
            metadata = trace_provenance.get("metadata")
            metadata = metadata if isinstance(metadata, dict) else {}
            identity = None
            identity_source = None
            for candidate, source in (
                (metadata.get("legend_label"), "trace_provenance.metadata.legend_label"),
                (metadata.get("series_context"), "trace_provenance.metadata.series_context"),
                (data_object.get("object_name"), "data_object.object_name"),
                (data_object.get("series_label"), "data_object.series_label"),
            ):
                candidate_text = str(candidate).strip() if candidate is not None else ""
                if (
                    candidate_text
                    and not _is_synthetic_series_identity(candidate_text)
                ):
                    identity = candidate_text
                    identity_source = source
                    break
            if identity is None:
                continue
            series_id = str(item.get("series_id") or "")
            object_identity_by_series[series_id] = {
                "value": identity,
                "source": identity_source,
                "source_level": "SERIES",
            }
            normalized_object_identities.add(" ".join(identity.split()).casefold())
        if len(normalized_object_identities) > 1:
            contrast_variables["data_object_identity"] = {
                "comparison_status": "CONFIRMED_DIFFERENCE",
                "source_level": "SERIES",
                "by_series": object_identity_by_series,
            }

        valid_series_ids = {
            str(item["series_id"])
            for item in panel_series
            if item.get("series_id") is not None
        }
        _prune_by_series_references(
            contrast_variables,
            valid_series_ids,
            drop_redundant_contrasts=True,
        )
        _prune_by_series_references(
            unresolved_variables,
            valid_series_ids,
            drop_redundant_contrasts=False,
        )

        for item in panel_series:
            item["panel_contrast_group_id"] = panel_contrast_group_id
            item.pop("_bound_conditions", None)
            item.pop("_panel_contexts", None)

        def has_calibrated_points(item):
            return _is_valid_calibrated_curve(item)

        has_calibrated_curve_points = bool(panel_series) and any(
            has_calibrated_points(item) for item in panel_series
        )
        required_slots = {
            name for name, spec in slot_specs.items()
            if bool(spec.get("required", True))
        }
        condition_pairs = [
            (slot_name, condition.get("status"))
            for item in panel_series
            for slot_name, condition
            in item["conditions"]["rule_bound_conditions"].items()
        ]
        blocking_conflict_slots = set()
        optional_conflict_slots = set()
        optional_categorical_conflict_slots = set()
        for slot_name, status in condition_pairs:
            if status != "CONFLICTING_EVIDENCE":
                continue
            spec = slot_specs.get(slot_name, {})
            value_type = str(spec.get("value_type") or "").strip().lower()
            if spec.get("required") is False:
                optional_conflict_slots.add(slot_name)
                if value_type == "categorical":
                    optional_categorical_conflict_slots.add(slot_name)
            else:
                # Required and unspecified slots retain strict fail-closed behavior.
                blocking_conflict_slots.add(slot_name)
        has_conflict = bool(blocking_conflict_slots)
        readiness_warnings = []
        if optional_conflict_slots:
            readiness_warnings.append("OPTIONAL_CONDITION_MULTI_VALUE")
        if optional_categorical_conflict_slots:
            readiness_warnings.append("OPTIONAL_CATEGORICAL_MULTI_VALUE")
        reported_condition_slot_count = sum(
            status == "REPORTED" for _, status in condition_pairs
        )
        optional_multi_value_slot_count = len(optional_conflict_slots)
        has_reported_conditions = reported_condition_slot_count > 0
        has_condition_evidence = (
            has_reported_conditions or optional_multi_value_slot_count > 0
        )
        has_unresolved_required = any(
            slot_name in required_slots
            and status not in {"REPORTED", "EXPLICIT_ABSENT"}
            for slot_name, status in condition_pairs
        )
        readiness_reasons = list(profile_gate_reasons)
        if has_conflict:
            readiness_reasons.append("CONFLICTING_CONDITION_EVIDENCE")
        if reported_condition_slot_count == 0:
            readiness_reasons.append("NO_REPORTED_CONDITIONS")
        if has_unresolved_required:
            readiness_reasons.append("REQUIRED_CONDITION_NOT_REPORTED")
        if any(
            "OUT_OF_PROFILE_Y_BOUNDS" in (
                item.get("raw_curve", {}).get("curve_sanity_flags") or []
            )
            for item in panel_series
        ):
            readiness_reasons.append("CURVES_OUT_OF_PROFILE_Y_BOUNDS")
        if not has_calibrated_curve_points:
            readiness_reasons.append("CURVES_MISSING_OR_UNCALIBRATED")
        panels.append({
            "panel_contrast_group_id": panel_contrast_group_id,
            "paper_id": paper_id,
            "figure_id": figure_id,
            "panel_id": panel_id,
            "series_count": len(panel_series),
            "quarantined_out_of_bounds_series": quarantined_out_of_bounds_series,
            "reported_condition_slot_count": reported_condition_slot_count,
            "shared_controls": shared_controls,
            "contrast_variables": contrast_variables,
            "unresolved_variables": unresolved_variables,
            "causal_readiness_warnings": readiness_warnings,
            "causal_readiness": (
                "READY_FOR_CAUSAL_REVIEW" if not readiness_reasons else
                "NOT_READY_PROFILE_PANEL_GATE" if profile_gate_reasons else
                "NOT_READY_UNRESOLVED_CONDITIONS"
                if (
                    has_conflict or has_unresolved_required
                    or reported_condition_slot_count == 0 or not has_condition_evidence
                ) else
                "NOT_READY_UNCALIBRATED_CURVES"
            ),
            "causal_readiness_reasons": readiness_reasons,
            "series": panel_series,
        })

    for key, grouped_records in groupby(series_iterator, key=panel_key):
        panel_series = []
        for record in list(grouped_records):
            series_count += 1
            series_id = str(record["series_id"])
            metadata = _decode_json(record.get("metadata_json"), {})
            metadata = metadata if isinstance(metadata, dict) else {}
            metadata_trace_provenance = metadata.get("trace_provenance")
            metadata_extraction_method = (
                metadata_trace_provenance.get("extraction_method")
                if isinstance(metadata_trace_provenance, dict) else None
            )
            if not metadata_extraction_method:
                metadata_raster_qc = metadata.get("raster_qc")
                if isinstance(metadata_raster_qc, dict):
                    metadata_extraction_method = metadata_raster_qc.get("method")
            extraction_method = (
                record.get("extraction_method") or metadata_extraction_method
            )
            associations = _normalized_associations(catalog.series_associations(series_id))
            contexts = _causal_contexts_for_series(record, metadata, contexts_by_series)
            points, source_file, curve_status = _read_causal_curve(output_root, record)
            point_count += len(points)
            if curve_status != "AVAILABLE":
                missing_curve_count += 1
            _apply_axis_condition_contexts(contexts, record, metadata, points)
            bound_conditions = bind_conditions(condition_slots or [], contexts)
            bound_conditions = _merge_verified_semantic_bindings(bound_conditions, metadata)
            data_object = {
                "series_id": series_id,
                "measurement_id": record.get("measurement_id"),
                "object_name": _causal_object_name(record.get("label")),
                "series_label": _causal_object_name(record.get("label")),
                "technique": record.get("technique"),
                "domain": record.get("domain"),
                "subject_links": associations["subject_links"],
                "measurement_links": associations["measurement_links"],
            }
            panel_series.append({
                "series_id": series_id,
                "y_label": record.get("y_label"),
                "y_unit": record.get("y_unit"),
                "data_object": data_object,
                "conditions": {
                    "rule_bound_conditions": bound_conditions,
                    "linked_experiment_conditions": associations["conditions"],
                    "linked_unresolved_paper_conditions": associations["unresolved_paper_conditions"],
                    "linked_synthesis_processes": associations["synthesis_processes"],
                },
                "raw_curve": {
                    "status": curve_status,
                    "source_file": source_file,
                    "points": points,
                    "point_count": len(points),
                    "curve_sanity_flags": _curve_sanity_flags(points, profile_expected_y_range, profile_expected_x_range),
                    "point_semantics": (
                        "Original reconstructed x/y values; no interpolation, "
                        "smoothing, normalization, or derived metrics."
                    ),
                },
                "trace_provenance": {
                    "extraction_method": extraction_method,
                    "extraction_status": record.get("extraction_status"),
                    "qc_status": record.get("qc_status"),
                    "review_state": record.get("review_state"),
                    "y_axis_side": record.get("y_axis_side"),
                    "merged_branch_ids": metadata.get("merged_branch_ids"),
                    "metadata": metadata,
                    "source_digitization": f"papers/{record['paper_id']}/digitization.json",
                },
                "_bound_conditions": bound_conditions,
                "_panel_contexts": contexts,
            })
        append_marker_candidates(key, panel_series)
        append_panel(key, panel_series)

    # Also retain panels where marker candidates are the only extracted series.
    for marker_only_key in sorted(marker_candidates_by_panel):
        marker_only_series = []
        append_marker_candidates(marker_only_key, marker_only_series)
        if marker_only_series:
            append_panel(marker_only_key, marker_only_series)

    bundle = {
        "schema_version": "1.0",
        "bundle_type": "CAUSAL_READY_FIGURE_DATA",
        "extraction_method": "DETERMINISTIC_RULES_ONLY",
        "llm_vlm_dependency": False,
        "condition_binding_levels": ["PAPER", "FIGURE", "PANEL", "SERIES"],
        "condition_status_contract": [
            "REPORTED", "EXPLICIT_ABSENT", "NOT_REPORTED",
            "CONFLICTING_EVIDENCE",
        ],
        "curve_status_contract": [
            "AVAILABLE", "NO_EXTRACTED_TRACE", "CANONICAL_POINTS_FILE_MISSING",
            "QUARANTINED_UNTRUSTED_AXIS_MAPPING",
        ],
        "raw_curve_policy": (
            "Preserve original canonical point values and pixel coordinates. "
            "No derived metrics, interpolation, smoothing, or curve normalization."
        ),
        "filters": selected_filters,
        "panel_count": len(panels),
        "series_count": series_count,
        "point_count": point_count,
        "missing_curve_count": missing_curve_count,
        "panels": panels,
    }
    bundle_path = destination / "causal_ready_bundle.json"
    atomic_write_json(bundle_path, bundle)
    return {
        "bundle": bundle,
        "bundle_path": str(bundle_path),
        "panel_count": len(panels),
        "series_count": series_count,
        "point_count": point_count,
        "missing_curve_count": missing_curve_count,
    }


def _load_marker_candidates_by_panel(
    destination: Path, filters: dict,
) -> dict[tuple[str, str, str], list[dict]]:
    """Read marker candidates persisted by the profile-enabled extraction pipeline."""
    try:
        digitization = json.loads(
            (destination / "digitization.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return {}
    if not isinstance(digitization, dict):
        return {}
    extra = digitization.get("extra")
    candidates = extra.get("marker_series_candidates") if isinstance(extra, dict) else None
    if not isinstance(candidates, list):
        return {}
    selected_paper = filters.get("paper_id")
    grouped: dict[tuple[str, str, str], list[dict]] = {}
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        paper_id = str(candidate.get("paper_id") or selected_paper or "")
        figure_id = str(candidate.get("figure_id") or "")
        panel_id = str(candidate.get("panel_id") or "")
        if not paper_id or not figure_id or not panel_id:
            continue
        if selected_paper is not None and paper_id != str(selected_paper):
            continue
        candidate_id = str(candidate.get("candidate_id") or "").strip().casefold()
        if candidate_id.startswith("marker-overlap-"):
            continue
        if candidate.get("candidate_type") not in {
            "RASTER_MARKER_SERIES", "UNRESOLVED_RASTER_MARKER_REGION",
        }:
            continue
        grouped.setdefault((paper_id, figure_id, panel_id), []).append(candidate)
    return grouped


def _map_marker_axis_value(calibration: Any, pixel_value: Any) -> float | None:
    """Map a marker centroid only when a numeric calibration is explicitly valid."""
    if not isinstance(calibration, dict) or pixel_value is None:
        return None
    if calibration.get("status") != "CALIBRATED_NUMERIC":
        return None
    try:
        value = float(calibration["slope"]) * float(pixel_value) + float(calibration["intercept"])
    except (KeyError, TypeError, ValueError):
        return None
    return round(value, 12) if math.isfinite(value) else None

