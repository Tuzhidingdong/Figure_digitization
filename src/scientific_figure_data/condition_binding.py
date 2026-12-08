from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

CONTEXT_LEVELS = ("PAPER", "FIGURE", "PANEL", "SERIES")
EXTRACTION_METHOD = "RULE_EXTRACTED"


def _as_patterns(value: Any) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, (str, Mapping)):
        return [value]
    if isinstance(value, Sequence):
        return list(value)
    raise TypeError("Condition patterns must be strings, mappings, or sequences")


def _slot_items(slot_specs: Any) -> list[tuple[str, dict[str, Any]]]:
    if isinstance(slot_specs, Mapping):
        items = []
        for key, value in slot_specs.items():
            spec = dict(value) if isinstance(value, Mapping) else {"regex": value}
            spec.setdefault("name", str(key))
            items.append((str(key), spec))
        return items
    if not isinstance(slot_specs, Sequence) or isinstance(slot_specs, (str, bytes)):
        raise TypeError("slot_specs must be a mapping or a sequence of slot mappings")
    items = []
    for spec_value in slot_specs:
        if not isinstance(spec_value, Mapping):
            raise TypeError("Each condition slot must be a mapping")
        spec = dict(spec_value)
        name = (
            spec.get("name") or spec.get("slot") or spec.get("id")
            or spec.get("slot_name")
        )
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Every condition slot must define a non-empty name or slot")
        items.append((name.strip(), spec))
    return items


def _context_text(contexts: Mapping[str, Any], level: str) -> str:
    value = contexts.get(level, contexts.get(level.lower(), ""))
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return "\n".join(str(part) for part in value if part is not None)
    raise TypeError(f"{level} context must be text or a sequence of text fragments")


def _pattern_value(pattern: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(pattern, Mapping):
        expression = pattern.get("regex") or pattern.get("pattern")
        if not isinstance(expression, str) or not expression:
            raise ValueError("A condition pattern mapping must define regex or pattern")
        return expression, dict(pattern)
    if not isinstance(pattern, str) or not pattern:
        raise ValueError("Condition patterns must be non-empty regular expressions")
    return pattern, {}


def _captured_value(match: re.Match[str]) -> Any:
    groups = match.groupdict()
    selected = next(
        (groups[key] for key in ("value", "number", "amount") if groups.get(key) is not None),
        None,
    )
    if selected is None:
        selected = next((value for value in match.groups() if value is not None), match.group(0))
    raw = str(selected).strip()
    try:
        numeric = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return raw
    if not numeric.is_finite():
        return raw
    if numeric == numeric.to_integral_value():
        return int(numeric)
    return float(numeric)


def _match_span(match: re.Match[str], level: str) -> dict[str, Any]:
    return {
        "level": level,
        "start": match.start(),
        "end": match.end(),
        "text": match.group(0),
    }


def _normalized_value(value: Any, unit: Any) -> tuple[str, str]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        normalized_value = Decimal(str(value)).normalize().to_eng_string()
    else:
        normalized_value = str(value).strip().casefold()
    normalized_unit = str(unit or "").strip().casefold()
    return normalized_value, normalized_unit


def _extract_at_level(
    slot_name: str, spec: Mapping[str, Any], text: str, level: str,
) -> dict[str, Any] | None:
    absent_spans: list[dict[str, Any]] = []
    value_matches: list[dict[str, Any]] = []

    for pattern_value in _as_patterns(spec.get("explicit_absent_patterns")):
        expression, pattern_options = _pattern_value(pattern_value)
        flags = re.IGNORECASE | re.MULTILINE
        if pattern_options.get("case_sensitive") is True:
            flags &= ~re.IGNORECASE
        for match in re.finditer(expression, text, flags):
            absent_spans.append(_match_span(match, level))

    pattern_values = (
        spec.get("regex") or spec.get("pattern") or spec.get("patterns")
        or spec.get("extraction_regexes")
    )
    for pattern_value in _as_patterns(pattern_values):
        expression, pattern_options = _pattern_value(pattern_value)
        flags = re.IGNORECASE | re.MULTILINE
        if pattern_options.get("case_sensitive") is True:
            flags &= ~re.IGNORECASE
        for match in re.finditer(expression, text, flags):
            groups = match.groupdict()
            unit = groups.get("unit") or pattern_options.get("unit") or spec.get("unit")
            value_matches.append({
                "value": _captured_value(match),
                "unit": str(unit).strip() if unit not in (None, "") else None,
                "span": _match_span(match, level),
            })

    # A single source statement that asserts both presence and explicit absence
    # is contradictory, just like multiple distinct values at the same level.
    distinct_values = {
        _normalized_value(item["value"], item["unit"]) for item in value_matches
    }
    if len(distinct_values) > 1 or (absent_spans and value_matches):
        spans = [item["span"] for item in value_matches] + absent_spans
        spans.sort(key=lambda item: (item["start"], item["end"]))
        return {
            "slot": slot_name,
            "status": "CONFLICTING_EVIDENCE",
            "value": None,
            "unit": None,
            "source_level": level,
            "source_span": spans[0] if spans else None,
            "conflicting_evidence": spans,
            "extraction_method": EXTRACTION_METHOD,
        }

    if absent_spans:
        absent_spans.sort(key=lambda item: (item["start"], item["end"]))
        return {
            "slot": slot_name,
            "status": "EXPLICIT_ABSENT",
            "value": None,
            "unit": None,
            "source_level": level,
            "source_span": absent_spans[0],
            "evidence_spans": absent_spans,
            "extraction_method": EXTRACTION_METHOD,
        }

    if value_matches:
        value_matches.sort(
            key=lambda item: (item["span"]["start"], item["span"]["end"])
        )
        chosen = value_matches[0]
        return {
            "slot": slot_name,
            "status": "REPORTED",
            "value": chosen["value"],
            "unit": chosen["unit"],
            "source_level": level,
            "source_span": chosen["span"],
            "evidence_spans": [item["span"] for item in value_matches],
            "extraction_method": EXTRACTION_METHOD,
        }
    return None


def bind_conditions(
    slot_specs: Any,
    contexts: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Bind generic condition slots through PAPER → SERIES text contexts.

    Each lower-level mention overrides the inherited value. An explicit absence
    and same-level conflicts are values in the evidence model, not missing data.
    The function is deterministic and does not call an LLM/VLM or infer from
    domain names.
    """
    if not isinstance(contexts, Mapping):
        raise TypeError("contexts must map PAPER, FIGURE, PANEL, and SERIES to source text")

    result: dict[str, dict[str, Any]] = {}
    for slot_name, spec in _slot_items(slot_specs):
        binding: dict[str, Any] | None = None
        inheritance_scope = str(
            spec.get("inheritance_scope", spec.get("scope", "paper")) or "paper"
        ).upper()
        if inheritance_scope not in {*CONTEXT_LEVELS, "NONE"}:
            raise ValueError(
                f"Unsupported inheritance scope for {slot_name}: {inheritance_scope}"
            )
        active_levels = (
            CONTEXT_LEVELS[CONTEXT_LEVELS.index(inheritance_scope):]
            if inheritance_scope in CONTEXT_LEVELS else ()
        )
        for level in active_levels:
            extracted = _extract_at_level(
                slot_name, spec, _context_text(contexts, level), level
            )
            if extracted is not None:
                binding = extracted
        if binding is None:
            binding = {
                "slot": slot_name,
                "status": "NOT_REPORTED",
                "value": None,
                "unit": None,
                "source_level": None,
                "source_span": None,
                "extraction_method": EXTRACTION_METHOD,
            }
        result[slot_name] = binding
    return result
