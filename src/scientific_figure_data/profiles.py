from __future__ import annotations

import json
import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPOSITORY_PROFILE_ROOT = Path(__file__).resolve().parents[2] / "configs" / "profiles"
_PACKAGE_PROFILE_ROOT = Path(__file__).resolve().parent / "configs" / "profiles"
PROFILE_ROOT = _REPOSITORY_PROFILE_ROOT if _REPOSITORY_PROFILE_ROOT.is_dir() else _PACKAGE_PROFILE_ROOT

_TASK_PROFILE_REQUIRED = ("profile_id", "version", "target_selection", "chart_morphology", "condition_slots")
_SELECTION_PATTERN_FIELDS = (
    "caption_include_patterns", "caption_exclude_patterns", "x_axis_patterns",
    "y_axis_patterns", "expected_units", "panel_exclude_y_axis_patterns",
)
_SELECTION_FIELDS = (
    *_SELECTION_PATTERN_FIELDS, "require_caption_match",
    "require_primary_target_match", "expected_y_range", "expected_x_range",
    "min_expected_y_max",
)
_MORPHOLOGY_FIELDS = ("continuous_line", "marker_line", "scatter", "dual_y_allowed")
_SLOT_FIELDS = (
    "slot_name", "value_type", "unit_patterns", "extraction_regexes",
    "inheritance_scope", "required", "explicit_absent_patterns",
    "context_anchor_patterns", "context_exclude_patterns",
)
_SLOT_REQUIRED_FIELDS = (
    "slot_name", "value_type", "unit_patterns", "extraction_regexes",
    "inheritance_scope", "required", "explicit_absent_patterns",
)
_VALUE_TYPES = {"string", "number", "integer", "boolean", "range", "categorical"}
_INHERITANCE_SCOPES = {"paper", "figure", "panel", "series", "none"}


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("PyYAML is required to load profile configuration files.") from exc
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        value = yaml.safe_load(handle) or {}
    if not isinstance(value, dict):
        raise ValueError(f"Profile configuration must be a mapping: {path}")
    return value


def _merge(parent: dict, child: dict) -> dict:
    result = dict(parent)
    for key, value in child.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        elif isinstance(value, list) and isinstance(result.get(key), list):
            result[key] = [*result[key], *[v for v in value if v not in result[key]]]
        else:
            result[key] = value
    return result


def load_profile(name: str, profile_root: Path | None = None, _seen: set[str] | None = None) -> dict:
    root = profile_root or PROFILE_ROOT
    key = name.lower()
    seen = _seen or set()
    if key in seen:
        raise ValueError(f"Profile inheritance cycle: {' -> '.join([*seen, key])}")
    directory = root / key
    metadata = _read_yaml(directory / "profile.yaml")
    if not metadata:
        raise KeyError(f"Unknown profile: {name}")
    seen = {*seen, key}
    combined: dict[str, Any] = {}
    for parent in metadata.get("inherits", []):
        combined = _merge(combined, load_profile(str(parent), root, seen))
    techniques = _read_yaml(directory / "techniques.yaml")
    analytes = _read_yaml(directory / "analytes.yaml")
    combined = _merge(combined, metadata)
    combined = _merge(combined, techniques)
    if analytes:
        combined = _merge(combined, analytes)
    combined["profile_name"] = key
    combined["profile_root"] = str(directory)
    return combined


def _resolve_task_profile_path(path_or_name: str | Path, profile_root: Path | None = None) -> Path:
    supplied = Path(path_or_name).expanduser()
    if supplied.is_file():
        return supplied.resolve()
    root = (profile_root or PROFILE_ROOT).expanduser().resolve()
    candidates = [root / supplied]
    if not supplied.suffix:
        candidates.extend(root / f"{supplied}{suffix}" for suffix in (".yaml", ".yml", ".json"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(f"Task Profile not found: {path_or_name}")


def _validate_pattern_list(value: Any, path: str, errors: list[str]) -> None:
    if not isinstance(value, list):
        errors.append(f"{path} must be an array of regular-expression strings")
        return
    for index, pattern in enumerate(value):
        if not isinstance(pattern, str) or not pattern:
            errors.append(f"{path}[{index}] must be a non-empty string")
            continue
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            errors.append(f"{path}[{index}] is not a valid regular expression: {exc}")


def validate_task_profile(profile: Any) -> dict[str, Any]:
    """Validate the portable Task Profile contract and all executable expressions."""
    if not isinstance(profile, dict):
        raise ValueError("Task Profile must be a mapping")
    errors: list[str] = []
    allowed_top_level = {*_TASK_PROFILE_REQUIRED, "description"}
    errors.extend(
        f"unsupported top-level field: {key}"
        for key in sorted(set(profile) - allowed_top_level)
    )
    for key in _TASK_PROFILE_REQUIRED:
        if key not in profile:
            errors.append(f"missing required field: {key}")
    if not isinstance(profile.get("profile_id"), str) or not profile.get("profile_id", "").strip():
        errors.append("profile_id must be a non-empty string")
    elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", profile["profile_id"]):
        errors.append("profile_id must contain only letters, digits, dot, underscore, or hyphen")
    if not isinstance(profile.get("version"), str) or not profile.get("version", "").strip():
        errors.append("version must be a non-empty string")
    if "description" in profile and not isinstance(profile["description"], str):
        errors.append("description must be a string")

    selection = profile.get("target_selection")
    if not isinstance(selection, dict):
        errors.append("target_selection must be a mapping")
    else:
        unknown = set(selection) - set(_SELECTION_FIELDS)
        errors.extend(f"target_selection contains unsupported field: {key}" for key in sorted(unknown))
        for field in _SELECTION_PATTERN_FIELDS:
            if field in selection:
                _validate_pattern_list(selection[field], f"target_selection.{field}", errors)
        for field in ("require_caption_match", "require_primary_target_match"):
            if field in selection and not isinstance(selection[field], bool):
                errors.append(f"target_selection.{field} must be a boolean")
        if "min_expected_y_max" in selection:
            minimum_y_max = selection["min_expected_y_max"]
            if (
                not isinstance(minimum_y_max, (int, float))
                or isinstance(minimum_y_max, bool)
                or not math.isfinite(float(minimum_y_max))
            ):
                errors.append(
                    "target_selection.min_expected_y_max must be a finite number"
                )
        for axis in ("x", "y"):
            range_field = f"expected_{axis}_range"
            if range_field not in selection:
                continue
            numeric_range = selection[range_field]
            range_path = f"target_selection.{range_field}"
            if not isinstance(numeric_range, dict):
                errors.append(f"{range_path} must be a mapping")
                continue
            unknown_range = set(numeric_range) - {"min", "max"}
            errors.extend(
                f"{range_path} contains unsupported field: {key}"
                for key in sorted(unknown_range)
            )
            bounds = {}
            for bound in ("min", "max"):
                number = numeric_range.get(bound)
                if (
                    not isinstance(number, (int, float)) or isinstance(number, bool)
                    or not math.isfinite(float(number))
                ):
                    errors.append(f"{range_path}.{bound} must be a finite number")
                else:
                    bounds[bound] = float(number)
            if "min" in bounds and "max" in bounds and bounds["min"] >= bounds["max"]:
                errors.append(f"{range_path}.min must be less than max")

    morphology = profile.get("chart_morphology")
    if not isinstance(morphology, dict):
        errors.append("chart_morphology must be a mapping")
    else:
        unknown = set(morphology) - set(_MORPHOLOGY_FIELDS)
        errors.extend(f"chart_morphology contains unsupported field: {key}" for key in sorted(unknown))
        for field in _MORPHOLOGY_FIELDS:
            if field not in morphology:
                errors.append(f"chart_morphology.{field} is required")
            elif not isinstance(morphology[field], bool):
                errors.append(f"chart_morphology.{field} must be a boolean")

    slots = profile.get("condition_slots")
    if not isinstance(slots, list):
        errors.append("condition_slots must be an array")
    else:
        seen_slots: set[str] = set()
        for index, slot in enumerate(slots):
            prefix = f"condition_slots[{index}]"
            if not isinstance(slot, dict):
                errors.append(f"{prefix} must be a mapping")
                continue
            unknown = set(slot) - set(_SLOT_FIELDS)
            errors.extend(f"{prefix} contains unsupported field: {key}" for key in sorted(unknown))
            for field in _SLOT_REQUIRED_FIELDS:
                if field not in slot:
                    errors.append(f"{prefix}.{field} is required")
            slot_name = slot.get("slot_name")
            if not isinstance(slot_name, str) or not slot_name.strip():
                errors.append(f"{prefix}.slot_name must be a non-empty string")
            elif slot_name in seen_slots:
                errors.append(f"{prefix}.slot_name must be unique: {slot_name}")
            else:
                seen_slots.add(slot_name)
            if slot.get("value_type") not in _VALUE_TYPES:
                errors.append(f"{prefix}.value_type must be one of {sorted(_VALUE_TYPES)}")
            if slot.get("inheritance_scope") not in _INHERITANCE_SCOPES:
                errors.append(f"{prefix}.inheritance_scope must be one of {sorted(_INHERITANCE_SCOPES)}")
            if "required" in slot and not isinstance(slot["required"], bool):
                errors.append(f"{prefix}.required must be a boolean")
            for field in (
                "unit_patterns", "extraction_regexes", "explicit_absent_patterns",
                "context_anchor_patterns", "context_exclude_patterns",
            ):
                if field in slot:
                    _validate_pattern_list(slot[field], f"{prefix}.{field}", errors)
    if errors:
        raise ValueError("Invalid Task Profile: " + "; ".join(errors))
    return profile


def load_task_profile(
    path_or_name: str | Path,
    profile_root: Path | None = None,
) -> dict[str, Any]:
    """Load and fail closed on an external YAML or JSON Task Profile."""
    path = _resolve_task_profile_path(path_or_name, profile_root)
    try:
        if path.suffix.lower() == ".json":
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        else:
            try:
                import yaml
            except ImportError as exc:
                raise RuntimeError("PyYAML is required to load YAML Task Profiles.") from exc
            value = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Unable to parse Task Profile {path}: {exc}") from exc
    return validate_task_profile(value)


def _plain_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return str(value)
    if isinstance(value, Mapping):
        return " ".join(_plain_text(item) for item in value.values())
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return " ".join(_plain_text(item) for item in value)
    return ""


def _normalize_match_text(value: Any) -> str:
    """Normalize Unicode compatibility characters and whitespace before regex matching."""
    text = unicodedata.normalize("NFKC", _plain_text(value))
    text = text.translate(str.maketrans({
        "−": "-",
        "–": "-",
        "—": "-",
    }))
    return re.sub(r"\s+", " ", text).strip()


def _match_priority_metadata(evidence: list[dict[str, str]]) -> dict[str, Any]:
    """Score simultaneous caption and axis matches above either source alone."""
    sources = {item.get("source") for item in evidence}
    components = []
    caption_hit = "caption" in sources
    axis_hit = bool(sources.intersection({"x_axis", "y_axis", "axis_hints"}))
    if caption_hit:
        components.append("caption")
    if axis_hit:
        components.append("axis_hints")
    score = (100 if caption_hit else 0) + (50 if axis_hit else 0)
    score += min(len(evidence), 49)
    if caption_hit and axis_hit:
        priority = "CAPTION_AND_AXIS"
    elif caption_hit:
        priority = "CAPTION_ONLY"
    elif axis_hit:
        priority = "AXIS_ONLY"
    else:
        priority = "NO_POSITIVE_EVIDENCE"
    return {
        "match_priority": priority,
        "match_priority_score": score,
        "match_components": components,
    }


def _axis_text(axis_hints: Any) -> tuple[str, str, str]:
    if not isinstance(axis_hints, Mapping):
        text = _plain_text(axis_hints)
        return "", "", text
    x_keys = ("x", "x_axis", "x_label", "x_axis_label", "x_title")
    y_keys = ("y", "y_axis", "y_label", "y_axis_label", "y_title")
    x_text = " ".join(_plain_text(axis_hints.get(key)) for key in x_keys)
    y_text = " ".join(_plain_text(axis_hints.get(key)) for key in y_keys)
    all_text = _plain_text(axis_hints)
    return x_text, y_text, all_text


def _pattern_evidence(patterns: Any, text: str, field: str, source: str) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    if not text:
        return evidence
    for pattern in patterns or []:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            evidence.append({
                "field": field,
                "pattern": pattern,
                "source": source,
                "matched_text": match.group(0),
            })
    return evidence


_PANEL_CLAUSE_MARKER = re.compile(
    r"(?<![A-Za-z0-9])(?:\(\s*(?P<parenthesized>[A-Za-z])\s*\)|(?P<closed>[A-Za-z])\s*\))"
)


def _caption_clauses(caption: str) -> list[dict[str, Any]]:
    """Split a multi-panel caption into labelled sub-captions.

    Only the conventional ``a) ...`` / ``(a) ...`` panel markers are used; no
    discipline vocabulary is involved. Returns an empty list when the caption
    does not contain at least two panel markers.
    """
    markers = list(_PANEL_CLAUSE_MARKER.finditer(caption))
    if len(markers) < 2:
        return []
    clauses: list[dict[str, Any]] = []
    lead_in = caption[:markers[0].start()].strip(" \t\r\n:;,.")
    if lead_in:
        clauses.append({"label": None, "text": lead_in,
                        "start": 0, "end": markers[0].start()})
    for index, marker in enumerate(markers):
        label = (marker.group("parenthesized") or marker.group("closed") or "").upper()
        end = markers[index + 1].start() if index + 1 < len(markers) else len(caption)
        text = caption[marker.end():end].strip(" \t\r\n:;,.")
        if text:
            clauses.append({"label": label, "text": text,
                            "start": marker.end(), "end": end})
    return clauses


def _caption_sentences(caption: str) -> list[str]:
    """Split a caption at sentence-ending periods or semicolons.

    This helper is intentionally vocabulary-agnostic. It is used only when
    labelled sub-caption parsing has not identified a multi-panel structure.
    """
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.;])\s+", caption.strip())
        if sentence.strip()
    ]


def _clause_match(
    clauses: list[dict[str, Any]],
    include_patterns: Any,
    exclude_patterns: Any,
) -> dict[str, Any]:
    """Evaluate include/exclude rules per sub-caption.

    A figure is retained when at least one positively matched sub-caption is
    not excluded. Exclusions apply to the individual sub-caption, never to the
    whole multi-panel caption.
    """
    matched_labels: list[str] = []
    excluded_labels: list[str] = []
    positive_labels: list[str] = []
    lead_positive = False
    evidence: list[dict[str, Any]] = []
    for clause in clauses:
        label = clause["label"]
        include_hits = _pattern_evidence(
            include_patterns, clause["text"], "caption_include_patterns", "caption")
        exclude_hits = _pattern_evidence(
            exclude_patterns, clause["text"], "caption_exclude_patterns", "caption")
        for item in include_hits:
            if label is not None:
                item["panel_label"] = label
        for item in exclude_hits:
            if label is not None:
                item["panel_label"] = label
        if include_hits:
            if label is None:
                lead_positive = True
            else:
                positive_labels.append(label)
        if exclude_hits and label is not None and label not in excluded_labels:
            excluded_labels.append(label)
        evidence.extend(include_hits)
        evidence.extend(exclude_hits)
    matched_labels = [
        label for label in positive_labels if label not in excluded_labels
    ]
    return {
        "matched_panel_labels": matched_labels,
        "excluded_panel_labels": excluded_labels,
        "has_positive_clause": bool(positive_labels) or lead_positive,
        "kept": bool(matched_labels) or lead_positive,
        "evidence": evidence,
    }



def match_target_figure(caption: Any, axis_hints: Any, profile: dict[str, Any]) -> dict[str, Any]:
    """Apply deterministic profile rules and return exact regex match evidence."""
    if not isinstance(profile, dict) or not isinstance(profile.get("target_selection"), dict):
        raise ValueError("A validated Task Profile is required for target matching")
    selection = profile["target_selection"]
    caption_text = _normalize_match_text(caption)
    raw_x_text, raw_y_text, raw_all_axis_text = _axis_text(axis_hints)
    x_text = _normalize_match_text(raw_x_text)
    y_text = _normalize_match_text(raw_y_text)
    all_axis_text = _normalize_match_text(raw_all_axis_text)

    include_patterns = selection.get("caption_include_patterns")
    exclude_patterns = selection.get("caption_exclude_patterns")
    clauses = _caption_clauses(caption_text)
    clause_result = (
        _clause_match(clauses, include_patterns, exclude_patterns) if clauses else None
    )
    if clause_result is None:
        sentences = _caption_sentences(caption_text)
        has_clean_positive_sentence = (
            len(sentences) >= 2
            and any(
                _pattern_evidence(
                    include_patterns, sentence,
                    "caption_include_patterns", "caption",
                )
                and not _pattern_evidence(
                    exclude_patterns, sentence,
                    "caption_exclude_patterns", "caption",
                )
                for sentence in sentences
            )
        )
        if not has_clean_positive_sentence:
            excluded = _pattern_evidence(
                exclude_patterns, caption_text, "caption_exclude_patterns", "caption",
            )
            if excluded:
                return {
                    "status": "SKIPPED_OUT_OF_PROFILE_SCOPE",
                    "profile_id": profile.get("profile_id"),
                    "reason": "EXCLUDED_BY_PROFILE_PATTERN",
                    "evidence": excluded,
                }
    elif clause_result["has_positive_clause"] and not clause_result["kept"]:
        return {
            "status": "SKIPPED_OUT_OF_PROFILE_SCOPE",
            "profile_id": profile.get("profile_id"),
            "reason": "EXCLUDED_BY_PROFILE_PATTERN",
            "evidence": clause_result["evidence"],
            "matched_panel_labels": clause_result["matched_panel_labels"],
            "excluded_panel_labels": clause_result["excluded_panel_labels"],
        }

    evidence: list[dict[str, str]] = []
    if clause_result is None:
        evidence.extend(_pattern_evidence(
            include_patterns, caption_text,
            "caption_include_patterns", "caption",
        ))
    else:
        evidence.extend(clause_result["evidence"])
    evidence.extend(_pattern_evidence(
        selection.get("x_axis_patterns"), x_text,
        "x_axis_patterns", "x_axis",
    ))
    evidence.extend(_pattern_evidence(
        selection.get("y_axis_patterns"), y_text,
        "y_axis_patterns", "y_axis",
    ))
    evidence.extend(_pattern_evidence(
        selection.get("expected_units"), all_axis_text or caption_text,
        "expected_units", "axis_hints" if all_axis_text else "caption",
    ))
    has_positive_rules = any(selection.get(field) for field in (
        "caption_include_patterns", "x_axis_patterns", "y_axis_patterns", "expected_units",
    ))
    matched = bool(evidence) or not has_positive_rules
    if clause_result is not None and clause_result["kept"]:
        matched = True
    require_caption_match = selection.get("require_caption_match", False)
    has_caption_include_match = any(
        item.get("field") == "caption_include_patterns" for item in evidence
    )
    if require_caption_match and not has_caption_include_match:
        matched = False
    result = {
        "status": "MATCHED" if matched else "SKIPPED_OUT_OF_PROFILE_SCOPE",
        "profile_id": profile.get("profile_id"),
        "reason": (
            "CAPTION_INCLUDE_PATTERN_REQUIRED"
            if require_caption_match and not has_caption_include_match else
            "POSITIVE_PATTERN_MATCH" if matched and evidence else
            "NO_POSITIVE_SELECTION_RULES" if matched else "NO_POSITIVE_PATTERN_MATCHED"
        ),
        "evidence": evidence,
        **_match_priority_metadata(evidence),
    }
    if clause_result is not None:
        result["matched_panel_labels"] = clause_result["matched_panel_labels"]
        result["excluded_panel_labels"] = clause_result["excluded_panel_labels"]
    return result



def match_panel_ocr_evidence(
    panel_ocr_texts: Any,
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Match one panel's OCR text against a validated external Task Profile.

    Raw OCR strings, OCR result rows, or structured caption/x-axis/y-axis text
    are accepted. All comparisons use NFKC-normalized profile rules. Negative
    evidence overrides a positive match for the same panel.
    """
    if not isinstance(profile, dict) or not isinstance(profile.get("target_selection"), dict):
        raise ValueError("A validated Task Profile is required for panel OCR matching")

    selection = profile["target_selection"]
    if isinstance(panel_ocr_texts, Mapping):
        raw_x_text, raw_y_text, raw_all_text = _axis_text(panel_ocr_texts)
        caption_text = _normalize_match_text(
            panel_ocr_texts.get("caption") or panel_ocr_texts.get("text") or ""
        )
        x_text = _normalize_match_text(raw_x_text)
        y_text = _normalize_match_text(raw_y_text)
        all_text = _normalize_match_text(" ".join(
            value for value in (caption_text, raw_all_text, raw_x_text, raw_y_text) if value
        ))
    else:
        all_text = _normalize_match_text(panel_ocr_texts)
        caption_text = all_text
        x_text = all_text
        y_text = all_text

    positive_evidence: list[dict[str, str]] = []
    positive_evidence.extend(_pattern_evidence(
        selection.get("caption_include_patterns"), caption_text,
        "caption_include_patterns", "panel_ocr",
    ))
    positive_evidence.extend(_pattern_evidence(
        selection.get("x_axis_patterns"), x_text,
        "x_axis_patterns", "panel_ocr",
    ))
    positive_evidence.extend(_pattern_evidence(
        selection.get("y_axis_patterns"), y_text,
        "y_axis_patterns", "panel_ocr",
    ))
    positive_evidence.extend(_pattern_evidence(
        selection.get("expected_units"), all_text,
        "expected_units", "panel_ocr",
    ))
    excluded_evidence = _pattern_evidence(
        selection.get("caption_exclude_patterns"), all_text,
        "caption_exclude_patterns", "panel_ocr",
    )
    has_primary_target_match = any(
        item.get("field") in {"caption_include_patterns", "y_axis_patterns"}
        for item in positive_evidence
    )
    require_primary = selection.get("require_primary_target_match", False)
    positive_match = (
        bool(positive_evidence)
        and not bool(excluded_evidence)
        and (not require_primary or has_primary_target_match)
    )
    status = (
        "EXCLUDED_BY_PROFILE_PATTERN" if excluded_evidence else
        "NO_PRIMARY_TARGET_MATCH"
        if require_primary and positive_evidence and not has_primary_target_match else
        "MATCHED" if positive_match else
        "NO_POSITIVE_OCR_MATCH"
    )
    return {
        "status": status,
        "reason": status,
        "profile_id": profile.get("profile_id"),
        "positive_match": positive_match,
        "has_positive_match": bool(positive_evidence),
        "has_primary_target_match": has_primary_target_match,
        "excluded": bool(excluded_evidence),
        "evidence": positive_evidence,
        "excluded_evidence": excluded_evidence,
        "expected_y_range": selection.get("expected_y_range"),
        "normalized_text": all_text,
    }


def profile_registry_fingerprint(profile_root: Path | None = None) -> str:
    from .hashing import sha256_file, sha256_json
    root = profile_root or PROFILE_ROOT
    files = []
    if root.is_dir():
        for path in sorted(root.glob("**/*.yaml")):
            files.append((path.relative_to(root).as_posix(), sha256_file(path)))
    return sha256_json(files)
