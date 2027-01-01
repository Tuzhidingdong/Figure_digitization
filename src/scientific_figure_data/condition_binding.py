from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

CONTEXT_LEVELS = ("PAPER", "FIGURE", "PANEL", "SERIES")
EXTRACTION_METHOD = "RULE_EXTRACTED"

_TEXT_TRANSLATION = str.maketrans({
    "\u2212": "-",
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\uFE63": "-",
    "\uFF0D": "-",
    "\u00B7": " ",
    "\u22C5": " ",
    "\u2219": " ",
    "\u2022": " ",
    "\u30FB": " ",
})
_PANEL_MARKER = re.compile(
    r"(?<![A-Za-z0-9])(?:\(\s*(?P<parenthesized>[A-Za-z])\s*\)"
    r"|(?P<closed>[A-Za-z])\s*\))"
)
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])|\n+")


def normalize_condition_text(value: Any) -> str:
    """Apply compatibility normalization before deterministic condition matching."""
    return unicodedata.normalize("NFKC", str(value or "")).translate(
        _TEXT_TRANSLATION
    )


def _panel_label_token(panel_label: Any) -> str | None:
    label = normalize_condition_text(panel_label).strip().casefold()
    if not label:
        return None
    match = re.search(r"(?:subpanel|panel|p)[\s_-]*([a-z])$", label)
    if match:
        return match.group(1)
    match = re.fullmatch(r"\(?([a-z])\)?", label)
    return match.group(1) if match else None


def extract_panel_caption_clause(
    figure_caption: Any, panel_label: Any,
) -> str:
    """Return the sub-caption belonging to one alphabetically labelled panel.

    Both "(a) ... (b) ..." and "a) ... b) ..." forms are supported. Unknown
    panel labels or captions without sub-caption markers return an empty string.
    """
    caption = normalize_condition_text(figure_caption).strip()
    token = _panel_label_token(panel_label)
    if not caption or token is None:
        return ""

    markers = list(_PANEL_MARKER.finditer(caption))
    for index, marker in enumerate(markers):
        marker_label = (
            marker.group("parenthesized") or marker.group("closed") or ""
        ).casefold()
        if marker_label != token:
            continue
        end = markers[index + 1].start() if index + 1 < len(markers) else len(caption)
        return caption[marker.end():end].strip(" \t\r\n :;,")
    return ""



def _caption_panel_ocr_text(value: Any) -> str:
    """Normalize OCR input supplied as text, records, or a sequence of either."""
    if isinstance(value, str):
        return normalize_condition_text(value)
    if isinstance(value, Mapping):
        selected = (
            value.get("text") or value.get("txt") or value.get("label") or ""
        )
        return normalize_condition_text(selected)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return "\n".join(
            text for item in value
            if (text := _caption_panel_ocr_text(item)).strip()
        )
    return ""


_NUMERIC_UNIT_CONDITION = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<value>[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+-]?\d+)?)"
    r"\s*"
    r"(?P<unit>(?:[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%*/^._-]*"
    r"(?:\s+[A-Za-zµμΩ°%][A-Za-z0-9µμΩ°%*/^._-]*){0,2}))"
)


def _caption_numeric_unit_signatures(
    text: str,
    condition_slots: Any,
) -> set[tuple[str, str]]:
    """Extract domain-neutral normalized value/unit pairs from caller patterns."""
    signatures: set[tuple[str, str]] = set()
    normalized_text = normalize_condition_text(text)

    for match in _NUMERIC_UNIT_CONDITION.finditer(normalized_text):
        unit = re.sub(r"\s+", "", match.group("unit")).rstrip(".,;:")
        if unit.casefold() in {"and", "or", "at", "in", "for", "during", "with"}:
            continue
        raw_value = match.group("value")
        if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw_value):
            raw_value = raw_value.replace(",", "")
        else:
            raw_value = raw_value.replace(",", ".")
        try:
            numeric_value = Decimal(raw_value).normalize().to_eng_string()
        except InvalidOperation:
            continue
        value_key, unit_key = _normalized_value(numeric_value, unit)
        signatures.add((value_key, re.sub(r"\s+", "", unit_key)))

    try:
        slots = _slot_items(condition_slots) if condition_slots is not None else []
    except (TypeError, ValueError):
        slots = []
    for _slot_name, spec in slots:
        patterns = (
            spec.get("regex") or spec.get("pattern") or spec.get("patterns")
            or spec.get("extraction_regexes")
        )
        try:
            for pattern_value in _as_patterns(patterns):
                expression, options = _pattern_value(pattern_value)
                flags = re.MULTILINE
                if options.get("case_sensitive") is not True:
                    flags |= re.IGNORECASE
                for match in re.finditer(expression, normalized_text, flags):
                    unit_value = (
                        _captured_unit(match)
                        or options.get("unit")
                        or spec.get("unit")
                    )
                    if unit_value in (None, ""):
                        continue
                    value_key, unit_key = _normalized_value(
                        _captured_value(match), unit_value
                    )
                    signatures.add((
                        value_key, re.sub(r"\s+", "", unit_key)
                    ))
        except (TypeError, ValueError, re.error, InvalidOperation):
            continue
    return signatures


_CAPTION_TOKEN_STOPWORDS = {
    "about", "after", "also", "and", "are", "been", "before", "between",
    "both", "but", "can", "data", "each", "figure", "from", "into", "its",
    "more", "most", "over", "same", "show", "shows", "such", "than", "that",
    "the", "their", "there", "these", "this", "those", "through", "under",
    "using", "were", "what", "when", "where", "which", "while", "with",
}


def _caption_discriminative_tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text)
        if token.casefold() not in _CAPTION_TOKEN_STOPWORDS
    }


def _ocr_disambiguated_caption_clause(
    clauses: list[str],
    panel_ocr_texts: Any,
    condition_slots: Any,
) -> str:
    """Return a clause only when normalized OCR evidence gives one strict winner."""
    ocr_text = _caption_panel_ocr_text(panel_ocr_texts)
    if not ocr_text.strip():
        return ""

    ocr_signatures = _caption_numeric_unit_signatures(ocr_text, condition_slots)
    ocr_tokens = _caption_discriminative_tokens(ocr_text)
    candidate_tokens = [
        _caption_discriminative_tokens(clause) for clause in clauses
    ]
    token_frequency: dict[str, int] = {}
    for tokens in candidate_tokens:
        for token in tokens:
            token_frequency[token] = token_frequency.get(token, 0) + 1

    scores = []
    for index, clause in enumerate(clauses):
        clause_signatures = _caption_numeric_unit_signatures(
            clause, condition_slots
        )
        condition_overlap = len(clause_signatures & ocr_signatures)
        unique_clause_tokens = {
            token for token in candidate_tokens[index]
            if token_frequency.get(token) == 1
        }
        token_overlap = len(unique_clause_tokens & ocr_tokens)
        scores.append(4 * condition_overlap + token_overlap)

    if not scores:
        return ""
    best_score = max(scores)
    if best_score <= 0 or scores.count(best_score) != 1:
        return ""
    return clauses[scores.index(best_score)]


def extract_profile_matched_caption_clauses(
    figure_caption: Any,
    target_selection: Any,
    panel_ocr_texts: Any = None,
    condition_slots: Any = None,
    *,
    return_provenance: bool = False,
) -> str | tuple[str, str | None]:
    """Return one profile-matched clause; OCR may resolve multiple matches."""
    if not isinstance(target_selection, Mapping):
        result = ("", None)
        return result if return_provenance else result[0]
    caption = normalize_condition_text(figure_caption).strip()
    if not caption:
        result = ("", None)
        return result if return_provenance else result[0]

    markers = list(_PANEL_MARKER.finditer(caption))
    if not markers:
        result = ("", None)
        return result if return_provenance else result[0]

    positive_fields = (
        "caption_include_patterns",
        "x_axis_patterns",
        "y_axis_patterns",
        "expected_units",
    )
    try:
        positive_patterns = {
            field: _as_patterns(target_selection.get(field))
            for field in positive_fields
        }
        exclude_patterns = _as_patterns(
            target_selection.get("caption_exclude_patterns")
        )
    except (TypeError, ValueError):
        result = ("", None)
        return result if return_provenance else result[0]
    if not any(positive_patterns.values()):
        result = ("", None)
        return result if return_provenance else result[0]

    require_caption_match = target_selection.get("require_caption_match") is True
    matched_clauses: list[str] = []
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(caption)
        clause = caption[marker.end():end].strip(" \t\r\n :;,.")
        if not clause:
            continue
        try:
            field_matches = {
                field: _matches_any_pattern(clause, patterns)
                for field, patterns in positive_patterns.items()
            }
            excluded = _matches_any_pattern(clause, exclude_patterns)
        except (TypeError, ValueError, re.error):
            result = ("", None)
            return result if return_provenance else result[0]
        positive_match = any(field_matches.values())
        if require_caption_match and not field_matches["caption_include_patterns"]:
            positive_match = False
        if positive_match and not excluded:
            matched_clauses.append(clause)

    if len(matched_clauses) == 1:
        result = (matched_clauses[0], "PROFILE_MATCHED_SUBCLAUSE")
    elif len(matched_clauses) > 1 and panel_ocr_texts is not None:
        selected = _ocr_disambiguated_caption_clause(
            matched_clauses, panel_ocr_texts, condition_slots
        )
        result = (
            (selected, "OCR_DISAMBIGUATED_SUBCLAUSE")
            if selected else ("", None)
        )
    else:
        result = ("", None)
    return result if return_provenance else result[0]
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
        return normalize_condition_text(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return normalize_condition_text(
            "\n".join(str(part) for part in value if part is not None)
        )
    raise TypeError(f"{level} context must be text or a sequence of text fragments")


def _escape_ambiguous_class_hyphens(expression: str) -> str:
    """Escape a hyphen that sits next to another hyphen inside a character class.

    A class such as ``[---]`` (which is what dash normalization can produce) is
    read as a range and makes :mod:`re` emit ``FutureWarning: Possible set
    difference``. Ordinary ranges such as ``[0-9]`` contain no adjacent hyphen
    and are left untouched.
    """
    output: list[str] = []
    in_class = False
    escaped = False
    for index, char in enumerate(expression):
        if escaped:
            output.append(char)
            escaped = False
            continue
        if char == "\\":
            output.append(char)
            escaped = True
            continue
        if char == "[" and not in_class:
            in_class = True
        elif char == "]" and in_class:
            in_class = False
        elif in_class and char == "-":
            previous = expression[index - 1] if index else ""
            following = expression[index + 1] if index + 1 < len(expression) else ""
            if previous == "-" or following == "-":
                output.append("\\-")
                continue
        output.append(char)
    return "".join(output)


def _pattern_value(pattern: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(pattern, Mapping):
        expression = pattern.get("regex") or pattern.get("pattern")
        if not isinstance(expression, str) or not expression:
            raise ValueError("A condition pattern mapping must define regex or pattern")
        return (
            _escape_ambiguous_class_hyphens(normalize_condition_text(expression)),
            dict(pattern),
        )
    if not isinstance(pattern, str) or not pattern:
        raise ValueError("Condition patterns must be non-empty regular expressions")
    return _escape_ambiguous_class_hyphens(normalize_condition_text(pattern)), {}


def _captured_value(match: re.Match[str]) -> Any:
    """Prefer an explicitly named value group, retaining legacy positional support."""
    groups = match.groupdict()
    selected = next(
        (groups[key] for key in ("value", "number", "amount") if groups.get(key) is not None),
        None,
    )
    if selected is None:
        selected = next((value for value in match.groups() if value is not None), match.group(0))
    raw = normalize_condition_text(selected).strip()
    # External patterns may capture grouped thousands (for example "1,000").
    # Remove grouping separators before Decimal parsing so the numeric value
    # remains an integer rather than a truncated textual fragment.
    try:
        numeric = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return raw
    if not numeric.is_finite():
        return raw
    if numeric == numeric.to_integral_value():
        return int(numeric)
    return float(numeric)


def _captured_unit(match: re.Match[str]) -> str | None:
    """Prefer a named unit group; infer a legacy positional unit when unambiguous."""
    named_unit = match.groupdict().get("unit")
    if named_unit not in (None, ""):
        return normalize_condition_text(named_unit).strip()

    named_value_index = next(
        (
            match.re.groupindex[name]
            for name in ("value", "number", "amount")
            if name in match.re.groupindex
        ),
        1,
    )
    for group_index in range(1, match.re.groups + 1):
        if group_index == named_value_index:
            continue
        candidate = match.group(group_index)
        if candidate in (None, ""):
            continue
        normalized = normalize_condition_text(candidate).strip()
        # Avoid mistaking a second numeric endpoint in a range for a unit.
        if re.search(r"[^\d\s.,+\-−–]", normalized):
            return normalized
    return None


def _match_span(match: re.Match[str], level: str) -> dict[str, Any]:
    return {
        "level": level,
        "start": match.start(),
        "end": match.end(),
        "text": match.group(0),
    }


def _normalized_unit_key(unit: Any) -> str:
    """Normalize unit spelling without erasing case-sensitive SI symbols."""
    normalized = normalize_condition_text(unit).strip() if unit else ""
    # Uppercase letters can distinguish a prefix or unit symbol (for example,
    # m vs M, mM vs MM, or Pa vs pa). Keep the complete spelling whenever the
    # source contains uppercase; all-lowercase spellings retain legacy folding.
    if any(char.isupper() for char in normalized):
        return normalized
    return normalized.casefold()


def _normalized_value(value: Any, unit: Any) -> tuple[str, str]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        normalized_value = Decimal(str(value)).normalize().to_eng_string()
    else:
        normalized_value = normalize_condition_text(value).strip().casefold()
    normalized_unit = _normalized_unit_key(unit)
    return normalized_value, normalized_unit


def _corroboration_key(value: Any, unit: Any) -> tuple[str, str]:
    """Build a case-preserving key tolerant of common OCR unit typography loss."""
    value_key, unit_key = _normalized_value(value, unit)
    compact_unit = re.sub(r"[\s·⋅/]+", "", unit_key)
    # OCR may drop the minus sign in a trailing unit exponent (for example,
    # cm-2 -> cm2). Remove only that letter-to-exponent separator.
    compact_unit = re.sub(
        r"(?<=[A-Za-zµμΩ°%])-(?=\d+(?:$|[A-Za-zµμΩ°%]))",
        "",
        compact_unit,
    )
    return value_key, compact_unit


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    start = 0
    for boundary in _SENTENCE_BOUNDARY.finditer(text):
        if boundary.start() > start:
            spans.append((start, boundary.start()))
        start = boundary.end()
    if start < len(text):
        spans.append((start, len(text)))
    return spans


def _figure_reference_pattern(contexts: Mapping[str, Any]) -> re.Pattern[str] | None:
    figure_id = contexts.get("FIGURE_ID", contexts.get("figure_id", ""))
    number_match = re.search(r"\d+", str(figure_id or ""))
    if not number_match:
        return None
    figure_number = str(int(number_match.group(0)))
    expression = (
        r"\b(?:fig(?:ure)?\.?)\s*0*" + re.escape(figure_number)
        + r"(?:\s*(?:[a-z]|\([a-z]\)))?(?=$|[^A-Za-z0-9])"
    )
    return re.compile(expression, re.IGNORECASE)


def _matches_any_pattern(text: str, patterns: list[Any]) -> bool:
    for pattern_value in patterns:
        expression, options = _pattern_value(pattern_value)
        flags = re.IGNORECASE | re.MULTILINE
        if options.get("case_sensitive") is True:
            flags &= ~re.IGNORECASE
        if re.search(expression, text, flags):
            return True
    return False


def _paper_scoped_text(
    slot_spec: Mapping[str, Any],
    text: str,
    contexts: Mapping[str, Any],
) -> str:
    """Keep figure/slot-anchored sentences while preserving original offsets."""
    if not text:
        return ""
    sentences = [
        (start, end, text[start:end])
        for start, end in _sentence_spans(text)
        if text[start:end].strip()
    ]
    if not sentences:
        return ""

    anchor_patterns = _as_patterns(slot_spec.get("context_anchor_patterns"))
    exclude_patterns = _as_patterns(slot_spec.get("context_exclude_patterns"))
    figure_pattern = _figure_reference_pattern(contexts)

    eligible = []
    eligible_indices = set()
    figure_hits = []
    anchor_hit_indices = []
    for index, (start, end, sentence) in enumerate(sentences):
        if _matches_any_pattern(sentence, exclude_patterns):
            continue
        eligible.append((start, end))
        eligible_indices.add(index)
        has_figure_reference = bool(
            figure_pattern and figure_pattern.search(sentence)
        )
        has_anchor = _matches_any_pattern(sentence, anchor_patterns)
        if has_figure_reference:
            figure_hits.append((start, end))
        if has_anchor:
            anchor_hit_indices.append(index)

    if anchor_patterns:
        # Paper text extraction can separate a numeric condition from its
        # descriptive anchor into adjacent sentences. Retain one neighboring
        # sentence on either side, but never re-admit a sentence excluded above.
        selected_indices = {
            candidate
            for anchor_index in anchor_hit_indices
            for candidate in range(
                max(0, anchor_index - 1),
                min(len(sentences), anchor_index + 2),
            )
            if candidate in eligible_indices
        }
        selected = {
            (sentences[index][0], sentences[index][1])
            for index in selected_indices
        }
    elif figure_hits:
        selected = set(figure_hits)
    else:
        # Backward compatibility: without a usable Figure reference or explicit
        # anchors, non-excluded PAPER text remains searchable.
        selected = set(eligible)

    if not selected:
        return ""
    retained = list(text)
    for start, end in sentences_to_mask(sentences, selected):
        for index in range(start, end):
            if retained[index] not in "\r\n":
                retained[index] = " "
    return "".join(retained)


def sentences_to_mask(
    sentences: list[tuple[int, int, str]],
    selected: set[tuple[int, int]],
) -> list[tuple[int, int]]:
    return [
        (start, end)
        for start, end, _ in sentences
        if (start, end) not in selected
    ]


def _slot_absent_spans(
    spec: Mapping[str, Any], text: str, level: str,
) -> list[dict[str, Any]]:
    absent_spans: list[dict[str, Any]] = []
    for pattern_value in _as_patterns(spec.get("explicit_absent_patterns")):
        expression, pattern_options = _pattern_value(pattern_value)
        flags = re.IGNORECASE | re.MULTILINE
        if pattern_options.get("case_sensitive") is True:
            flags &= ~re.IGNORECASE
        for match in re.finditer(expression, text, flags):
            absent_spans.append(_match_span(match, level))
    return absent_spans


def _slot_value_matches(
    spec: Mapping[str, Any], text: str, level: str,
) -> list[dict[str, Any]]:
    value_matches: list[dict[str, Any]] = []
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
            unit = (
                _captured_unit(match)
                or pattern_options.get("unit")
                or spec.get("unit")
            )
            value_matches.append({
                "value": _captured_value(match),
                "unit": normalize_condition_text(unit).strip()
                if unit not in (None, "") else None,
                "span": _match_span(match, level),
            })
    return value_matches


def _is_configuration_slot(slot_name: str) -> bool:
    components = tuple(
        part for part in re.split(r"[^a-z0-9]+", slot_name.casefold()) if part
    )
    return components == ("cell", "configuration")


def _filter_configuration_noise_text(
    text: str,
    contexts: Mapping[str, Any],
) -> str:
    """Remove ratios and all already-bound Panel/Series legend identities."""
    cleaned = re.sub(
        r"(?<![A-Za-z0-9])[A-Z]\s*/\s*[A-Z](?![A-Za-z0-9])",
        " ",
        text,
    )
    # Panel-level legend labels must be removed even when the current record is
    # a different Series; SERIES remains as a compatibility fallback.
    labels = []
    for context_key in ("PANEL_LEGEND", "SERIES"):
        raw_value = contexts.get(context_key, "")
        raw_text = _context_text(contexts, context_key) if context_key == "SERIES" else str(raw_value or "")
        labels.extend(raw_text.splitlines())
    seen = set()
    for raw_label in labels:
        label = " ".join(raw_label.split()).strip()
        key = label.casefold()
        if not label or key in seen:
            continue
        seen.add(key)
        cleaned = re.sub(
            rf"(?<![A-Za-z0-9]){re.escape(label)}(?![A-Za-z0-9])",
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )
    return normalize_condition_text(cleaned)


def _extract_at_level(
    slot_name: str, spec: Mapping[str, Any], text: str, level: str,
) -> dict[str, Any] | None:
    absent_spans = _slot_absent_spans(spec, text, level)
    value_matches = _slot_value_matches(spec, text, level)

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


def _corroborate_figure_conflict_with_panel(
    slot_name: str,
    spec: Mapping[str, Any],
    figure_binding: Mapping[str, Any],
    figure_text: str,
    corroboration_text: str,
) -> dict[str, Any]:
    """Resolve a Figure conflict only on one exact Panel-context intersection."""
    if _slot_absent_spans(spec, figure_text, "FIGURE"):
        return dict(figure_binding)

    figure_matches = _slot_value_matches(spec, figure_text, "FIGURE")
    figure_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in figure_matches:
        key = _corroboration_key(item["value"], item["unit"])
        figure_by_key.setdefault(key, []).append(item)
    if len(figure_by_key) <= 1:
        return dict(figure_binding)

    if _slot_absent_spans(spec, corroboration_text, "PANEL"):
        return dict(figure_binding)

    panel_matches = _slot_value_matches(spec, corroboration_text, "PANEL")
    panel_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in panel_matches:
        key = _corroboration_key(item["value"], item["unit"])
        panel_by_key.setdefault(key, []).append(item)

    corroborated = set(figure_by_key) & set(panel_by_key)
    if len(corroborated) != 1:
        return dict(figure_binding)

    selected_key = next(iter(corroborated))
    selected_figure_matches = figure_by_key[selected_key]
    selected_panel_matches = panel_by_key[selected_key]
    selected = selected_figure_matches[0]
    return {
        "slot": slot_name,
        "status": "REPORTED",
        "value": selected["value"],
        "unit": selected["unit"],
        "source_level": "FIGURE",
        "source_span": selected["span"],
        "evidence_spans": [item["span"] for item in selected_figure_matches],
        "extraction_method": EXTRACTION_METHOD,
        "corroborated_by": "PANEL",
        "corroborating_evidence_spans": [
            item["span"] for item in selected_panel_matches
        ],
    }


def _panel_corroboration_text(contexts: Mapping[str, Any]) -> str:
    """Combine caption/axis Panel text with OCR used only as corroboration."""
    parts = []
    for value in (
        _context_text(contexts, "PANEL"),
        normalize_condition_text(contexts.get("PANEL_OCR", contexts.get("panel_ocr", ""))),
    ):
        text = str(value or "").strip()
        if text:
            parts.append(text)
    return "\n".join(parts)


def _derive_from_x_axis_max(
    slot_name: str,
    spec: Mapping[str, Any],
    contexts: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Derive one SERIES condition only from a fully calibrated numeric XY curve."""
    if spec.get("derive_from_x_axis_max") is not True:
        return None

    axis_title = str(
        contexts.get("X_AXIS_TITLE", contexts.get("x_axis_title", "")) or ""
    ).strip()
    axis_patterns = _as_patterns(spec.get("x_axis_patterns"))
    if not axis_patterns or not axis_title or not _matches_any_pattern(
        axis_title, axis_patterns,
    ):
        return None

    if contexts.get("X_AXIS_CALIBRATED") is not True or contexts.get(
        "Y_AXIS_CALIBRATED"
    ) is not True:
        return None
    try:
        point_count = int(contexts.get("XY_CALIBRATED_POINT_COUNT", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    if point_count < 5:
        return None

    raw_values = contexts.get("X_AXIS_VALUES", contexts.get("x_axis_values", []))
    if not isinstance(raw_values, Sequence) or isinstance(raw_values, (str, bytes)):
        return None
    numeric_values = []
    for value in raw_values:
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(number):
            numeric_values.append(number)
    if len(numeric_values) < 5:
        return None

    return {
        "slot": slot_name,
        "status": "REPORTED",
        "value": int(round(max(numeric_values))),
        "unit": None,
        "source_level": "SERIES",
        "source_span": None,
        "evidence_spans": [],
        "extraction_method": "AXIS_RANGE_DERIVED",
        "derivation_evidence": {
            "axis_title": axis_title,
            "x_max": max(numeric_values),
            "calibrated_xy_point_count": point_count,
        },
    }


def bind_conditions(
    slot_specs: Any,
    contexts: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Bind generic condition slots by the most-specific available text context.

    Matching is deterministic, uses caller-supplied regular expressions only,
    and has no LLM/VLM or discipline-specific vocabulary dependency.
    """
    if not isinstance(contexts, Mapping):
        raise TypeError("contexts must map PAPER, FIGURE, PANEL, and SERIES to source text")

    result: dict[str, dict[str, Any]] = {}
    for slot_name, spec in _slot_items(slot_specs):
        inheritance_scope = str(
            spec.get("inheritance_scope", spec.get("scope", "paper")) or "paper"
        ).upper()
        if inheritance_scope not in {*CONTEXT_LEVELS, "NONE"}:
            raise ValueError(
                f"Unsupported inheritance scope for {slot_name}: {inheritance_scope}"
            )
        # inheritance_scope is a hard upper bound on fallback breadth. Search
        # remains most-specific-first (SERIES -> PANEL -> FIGURE -> PAPER), but
        # never crosses the declared ceiling. PANEL and FIGURE both permit the
        # owning Figure caption; neither permits a paper-wide scan.
        scope_levels = {
            "NONE": (),
            "SERIES": ("SERIES",),
            "PANEL": ("FIGURE", "PANEL", "SERIES"),
            "FIGURE": ("FIGURE", "PANEL", "SERIES"),
            "PAPER": CONTEXT_LEVELS,
        }
        active_levels = scope_levels[inheritance_scope]

        binding = None
        # Keep the narrowest context authoritative. A unique Panel report or
        # explicit absence wins immediately; only a Panel conflict may be
        # corroborated against a conflicting Figure-level candidate set.
        for level in reversed(active_levels):
            level_text = _context_text(contexts, level)
            if _is_configuration_slot(slot_name):
                level_text = _filter_configuration_noise_text(
                    level_text, contexts,
                )
            if level == "PANEL":
                panel_extracted = _extract_at_level(
                    slot_name, spec, level_text, "PANEL"
                )
                if panel_extracted is not None:
                    if (
                        panel_extracted["status"] == "CONFLICTING_EVIDENCE"
                        and "FIGURE" in active_levels
                    ):
                        figure_text = _context_text(contexts, "FIGURE")
                        if _is_configuration_slot(slot_name):
                            figure_text = _filter_configuration_noise_text(
                                figure_text, contexts,
                            )
                        figure_extracted = _extract_at_level(
                            slot_name, spec, figure_text, "FIGURE"
                        )
                        if (
                            figure_extracted is not None
                            and figure_extracted["status"] == "CONFLICTING_EVIDENCE"
                        ):
                            corroboration_text = _panel_corroboration_text(contexts)
                            if _is_configuration_slot(slot_name):
                                corroboration_text = _filter_configuration_noise_text(
                                    corroboration_text, contexts,
                                )
                            binding = _corroborate_figure_conflict_with_panel(
                                slot_name, spec, figure_extracted,
                                figure_text, corroboration_text,
                            )
                        else:
                            binding = panel_extracted
                    else:
                        binding = panel_extracted
                    break
                # No PANEL match: continue to FIGURE. PANEL_OCR remains
                # corroboration-only and is considered only for a Figure conflict.
                continue

            if level == "PAPER":
                level_text = _paper_scoped_text(spec, level_text, contexts)
            extracted = _extract_at_level(slot_name, spec, level_text, level)
            if extracted is not None:
                if (
                    level == "FIGURE"
                    and extracted["status"] == "CONFLICTING_EVIDENCE"
                    and "PANEL" in active_levels
                ):
                    corroboration_text = _panel_corroboration_text(contexts)
                    binding = _corroborate_figure_conflict_with_panel(
                        slot_name, spec, extracted, level_text, corroboration_text
                    )
                else:
                    binding = extracted
                break

        # An exact Series identity is the narrowest available evidence. It may
        # disambiguate a broader Panel/Figure/Paper conflict, but only when the
        # configured extraction expression returns one unique value from the
        # Series text itself.
        if not isinstance(binding, dict) or binding.get("status") == "CONFLICTING_EVIDENCE":
            series_extracted = _extract_at_level(
                slot_name, spec, _context_text(contexts, "SERIES"), "SERIES",
            )
            if (
                isinstance(series_extracted, dict)
                and series_extracted.get("status") == "REPORTED"
            ):
                series_extracted["disambiguation_method"] = "SERIES_IDENTITY_MATCH"
                if isinstance(binding, dict):
                    series_extracted["superseded_conflict_source_level"] = (
                        binding.get("source_level")
                    )
                    series_extracted["superseded_conflicting_evidence"] = (
                        binding.get("conflicting_evidence", [])
                    )
                binding = series_extracted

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
        if isinstance(binding, dict) and binding.get("status") == "NOT_REPORTED":
            derived = _derive_from_x_axis_max(slot_name, spec, contexts)
            if derived is not None:
                binding = derived
        result[slot_name] = binding
    return result
