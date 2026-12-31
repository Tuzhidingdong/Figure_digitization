"""Pluggable, fail-closed semantic assessment for scientific figures.

The semantic layer returns descriptive metadata only. Numeric curve extraction remains
owned by deterministic components and is deliberately outside this module's contract.
"""
from __future__ import annotations
import base64
import json
import logging
import math
import mimetypes
import os
import re
import socket
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
import queue
import signal
import threading
import time
_LOGGER = logging.getLogger(__name__)
_ORIGINAL_SUBPROCESS_RUN = subprocess.run
_SCOPES = {'PAPER', 'FIGURE', 'PANEL', 'SERIES'}
_CONDITION_STATUSES = {'REPORTED', 'EXPLICIT_ABSENT', 'AMBIGUOUS', 'ABSTAIN'}
# Keep axis names such as x_title/x_unit/y_title legal; only explicit numeric
# coordinate and sampled-point payload keys are forbidden here.
_FORBIDDEN_OUTPUT_KEYS = {
    'points', 'xy', 'series_values', 'coordinates', 'coordinate',
    'curve_points', 'data_points', 'xy_values', 'coordinate_values',
    'x_values', 'y_values', 'x_points', 'y_points',
    'x_coordinates', 'y_coordinates',
}
_NUMERIC_TOKEN = re.compile('(?<![A-Za-z0-9_.])[+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][+-]?\\d+)?(?![A-Za-z0-9_.])')

def _contains_forbidden_output_key(value: Any, path: str='$') -> str | None:
    """Return the first path containing a key reserved for numeric payloads."""
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = str(key).strip().casefold().replace('-', '_')
            if normalized in _FORBIDDEN_OUTPUT_KEYS:
                return f'{path}.{key}'
            nested = _contains_forbidden_output_key(child, f'{path}.{key}')
            if nested:
                return nested
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            nested = _contains_forbidden_output_key(child, f'{path}[{index}]')
            if nested:
                return nested
    return None

def _confidence(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('confidence must be a finite number from 0 to 1')
    result = float(value)
    if not 0.0 <= result <= 1.0:
        raise ValueError('confidence must be a finite number from 0 to 1')
    return result

def _optional_text(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f'{field_name} must be a string or null')
    return value.strip() or None

@dataclass(frozen=True)
class SemanticAxisAssessment:
    """Semantic label for one axis; it never contains sampled values."""
    quantity: str | None = None
    unit: str | None = None
    evidence_quote: str | None = None
    confidence: float = 0.0

    @classmethod
    def from_dict(cls, value: Any) -> 'SemanticAxisAssessment':
        if not isinstance(value, Mapping):
            raise ValueError('axis assessment must be an object')
        allowed = {'quantity', 'unit', 'evidence_quote', 'confidence'}
        extra = set(value) - allowed
        if extra:
            raise ValueError(f"unsupported axis fields: {', '.join(sorted(map(str, extra)))}")
        return cls(quantity=_optional_text(value.get('quantity'), 'quantity'), unit=_optional_text(value.get('unit'), 'unit'), evidence_quote=_optional_text(value.get('evidence_quote'), 'evidence_quote'), confidence=_confidence(value.get('confidence', 0.0)))

@dataclass(frozen=True)
class SemanticPanelAssessment:
    """One labelled panel decision, including explicit rejection rationale."""
    label: str
    matches_target: bool
    reason_code: str
    reason: str
    confidence: float
    x_axis: SemanticAxisAssessment = field(default_factory=SemanticAxisAssessment)
    y_axis: SemanticAxisAssessment = field(default_factory=SemanticAxisAssessment)

    @classmethod
    def from_dict(cls, value: Any) -> 'SemanticPanelAssessment':
        if not isinstance(value, Mapping):
            raise ValueError('panel assessment must be an object')
        allowed = {'label', 'matches_target', 'reason_code', 'reason', 'confidence', 'x_axis', 'y_axis'}
        extra = set(value) - allowed
        if extra:
            raise ValueError(f"unsupported panel fields: {', '.join(sorted(map(str, extra)))}")
        label = value.get('label')
        matches = value.get('matches_target')
        if not isinstance(label, str) or not label.strip():
            raise ValueError('panel label must be a non-empty string')
        if not isinstance(matches, bool):
            raise ValueError('panel matches_target must be boolean')
        reason_code = value.get('reason_code')
        reason = value.get('reason')
        if not isinstance(reason_code, str) or not reason_code.strip():
            raise ValueError('panel reason_code must be a non-empty string')
        if not isinstance(reason, str):
            raise ValueError('panel reason must be a string')
        return cls(label=label.strip(), matches_target=matches, reason_code=reason_code.strip(), reason=reason, confidence=_confidence(value.get('confidence', 0.0)), x_axis=SemanticAxisAssessment.from_dict(value.get('x_axis', {})), y_axis=SemanticAxisAssessment.from_dict(value.get('y_axis', {})))

@dataclass(frozen=True)
class SemanticFigureAssessment:
    """Figure-level semantic decision and panel map, with no numeric trace data."""
    status: str
    matches_target: bool | None
    confidence: float
    reason_code: str
    reason: str
    x_axis: SemanticAxisAssessment = field(default_factory=SemanticAxisAssessment)
    y_axis: SemanticAxisAssessment = field(default_factory=SemanticAxisAssessment)
    panels: tuple[SemanticPanelAssessment, ...] = ()

    @classmethod
    def abstain(cls, reason_code: str='PROVIDER_UNAVAILABLE', reason: str='') -> 'SemanticFigureAssessment':
        return cls(status='ABSTAIN', matches_target=None, confidence=0.0, reason_code=reason_code, reason=reason)

    @classmethod
    def from_dict(cls, value: Any) -> 'SemanticFigureAssessment':
        forbidden = _contains_forbidden_output_key(value)
        if forbidden:
            raise ValueError(f'numeric payload field is forbidden: {forbidden}')
        if not isinstance(value, Mapping):
            raise ValueError('figure assessment must be an object')
        allowed = {'status', 'matches_target', 'confidence', 'reason_code', 'reason', 'x_axis', 'y_axis', 'panels'}
        extra = set(value) - allowed
        if extra:
            raise ValueError(f"unsupported figure fields: {', '.join(sorted(map(str, extra)))}")
        status = value.get('status', 'ASSESSED')
        matches = value.get('matches_target')
        if status not in {'ASSESSED', 'ABSTAIN'}:
            raise ValueError('figure status must be ASSESSED or ABSTAIN')
        if status == 'ASSESSED' and (not isinstance(matches, bool)):
            raise ValueError('assessed figure matches_target must be boolean')
        if status == 'ABSTAIN' and matches is not None:
            raise ValueError('abstained figure matches_target must be null')
        reason_code = value.get('reason_code', 'UNSPECIFIED')
        reason = value.get('reason', '')
        if not isinstance(reason_code, str) or not reason_code.strip() or (not isinstance(reason, str)):
            raise ValueError('figure reason fields are invalid')
        panels = value.get('panels', [])
        if not isinstance(panels, list):
            raise ValueError('panels must be an array')
        return cls(status=status, matches_target=matches, confidence=_confidence(value.get('confidence', 0.0)), reason_code=reason_code.strip(), reason=reason, x_axis=SemanticAxisAssessment.from_dict(value.get('x_axis', {})), y_axis=SemanticAxisAssessment.from_dict(value.get('y_axis', {})), panels=tuple((SemanticPanelAssessment.from_dict(item) for item in panels)))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

@dataclass(frozen=True)
class SemanticConditionAttribution:
    """A profile-slot claim tied to a verbatim source quotation."""
    slot_name: str
    value: str | int | float | bool | None
    unit: str | None
    scope: str
    evidence_quote: str
    status: str
    confidence: float = 0.0
    verification_reason: str | None = None
    verification_details: tuple[str, ...] = ()

    @classmethod
    def abstain(cls, slot_name: str, reason: str='VERIFICATION_FAILED', details: Sequence[str]=(), scope: str='PAPER') -> 'SemanticConditionAttribution':
        safe_scope = scope if scope in _SCOPES else 'PAPER'
        return cls(slot_name=slot_name, value=None, unit=None, scope=safe_scope, evidence_quote='', status='ABSTAIN', confidence=0.0, verification_reason=reason, verification_details=tuple(details))

    @classmethod
    def from_dict(cls, value: Any) -> 'SemanticConditionAttribution':
        forbidden = _contains_forbidden_output_key(value)
        if forbidden:
            raise ValueError(f'numeric payload field is forbidden: {forbidden}')
        if not isinstance(value, Mapping):
            raise ValueError('condition attribution must be an object')
        allowed = {'slot_name', 'value', 'unit', 'scope', 'evidence_quote', 'status', 'confidence'}
        extra = set(value) - allowed
        if extra:
            names = ', '.join(sorted(map(str, extra)))
            raise ValueError(f'unsupported attribution fields: {names}')
        slot_name = value.get('slot_name')
        scalar = value.get('value')
        if scalar is not None and (not isinstance(scalar, (str, int, float, bool))):
            raise ValueError('value must be a scalar or null')
        if isinstance(scalar, float) and (not (scalar == scalar and abs(scalar) != float('inf'))):
            raise ValueError('value must be finite')
        unit = value.get('unit')
        scope = value.get('scope')
        quote = value.get('evidence_quote')
        status = value.get('status')
        if not isinstance(slot_name, str) or not slot_name.strip():
            raise ValueError('slot_name must be a non-empty string')
        if unit is not None and (not isinstance(unit, str)):
            raise ValueError('unit must be a string or null')
        if scope not in _SCOPES:
            raise ValueError('scope must be PAPER, FIGURE, PANEL, or SERIES')
        if not isinstance(quote, str):
            raise ValueError('evidence_quote must be a string')
        if status not in _CONDITION_STATUSES:
            raise ValueError('unsupported condition status')
        return cls(slot_name=slot_name.strip(), value=scalar, unit=unit.strip() or None if unit is not None else None, scope=scope, evidence_quote=quote, status=status, confidence=_confidence(value.get('confidence', 0.0)))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

@dataclass(frozen=True)
class SemanticProviderConfig:
    """OpenAI-compatible endpoint settings; no credentials are logged."""
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    timeout_s: float = 30.0
    max_retries: int = 1

    @classmethod
    def from_env(cls, prefix: str='SFD_SEMANTIC_') -> 'SemanticProviderConfig':

        def env(primary: str, fallback: str | None=None) -> str | None:
            return os.environ.get(prefix + primary) or (os.environ.get(fallback) if fallback else None)
        try:
            timeout = float(env('TIMEOUT_S') or '30')
            retries = int(env('MAX_RETRIES') or '1')
        except ValueError as exc:
            raise ValueError('Semantic provider timeout/retry environment settings are invalid') from exc
        return cls(base_url=env('BASE_URL', 'OPENAI_BASE_URL'), api_key=env('API_KEY', 'OPENAI_API_KEY'), model=env('MODEL', 'OPENAI_MODEL'), timeout_s=timeout, max_retries=retries)

    def __post_init__(self) -> None:
        if self.timeout_s <= 0:
            raise ValueError('timeout_s must be greater than zero')
        if self.max_retries < 0 or self.max_retries > 10:
            raise ValueError('max_retries must be between 0 and 10')

@runtime_checkable
class SemanticProvider(Protocol):
    """Protocol for optional semantic metadata providers."""

    def assess_figure(self, task_profile: Mapping[str, Any], caption: str, ocr_text: str, image_bytes: bytes | None=None, image_mime_type: str='image/png') -> SemanticFigureAssessment:
        ...

    def attribute_conditions(self, task_profile: Mapping[str, Any], context_blocks: Any) -> list[SemanticConditionAttribution]:
        ...

def _profile_prompt_view(task_profile: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(task_profile, Mapping):
        raise TypeError('task_profile must be a mapping')
    return {'profile_id': task_profile.get('profile_id'), 'version': task_profile.get('version'), 'description': task_profile.get('description', ''), 'target_selection': task_profile.get('target_selection', {}), 'chart_morphology': task_profile.get('chart_morphology', {}), 'condition_slots': task_profile.get('condition_slots', [])}

def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=str)

def build_figure_assessment_prompt(task_profile: Mapping[str, Any], caption: str, ocr_text: str) -> str:
    """Build a profile-driven prompt for figure, axis, and panel semantics."""
    profile_view = _profile_prompt_view(task_profile)
    return f"""Assess the supplied figure only against the external Task Profile below. Use the profile's target description, expected units, axis patterns, and morphology as the complete task definition. Identify axis quantity names and units from visible labels or supplied OCR; do not infer them from curve shape. Map labelled panels and explicitly reject panels that do not match, with a structured reason and confidence. Return JSON only. Do not generate, estimate, transcribe, or include sampled numeric curve values or any coordinate arrays. Use null when evidence is insufficient.\n\nTASK_PROFILE:\n{_json_text(profile_view)}\n\nCAPTION:\n{caption}\n\nOCR_TEXT:\n{ocr_text}\n\nRequired JSON object: {{"status":"ASSESSED|ABSTAIN","matches_target":true|false|null,"confidence":0.0,"reason_code":"...","reason":"...","x_axis":{{"quantity":null,"unit":null,"evidence_quote":null,"confidence":0.0}},"y_axis":{{"quantity":null,"unit":null,"evidence_quote":null,"confidence":0.0}},"panels":[{{"label":"a","matches_target":false,"reason_code":"...","reason":"...","confidence":0.0,"x_axis":{{}},"y_axis":{{}}}}]}}"""

def _panel_visual_summary_for_prompt(series_visual_summary: Any) -> list[dict[str, Any]]:
    """Keep Panel-reader inputs to visual descriptors; never accept point payloads."""
    if not isinstance(series_visual_summary, Sequence) or isinstance(
        series_visual_summary, (str, bytes, bytearray)
    ):
        raise ValueError("series_visual_summary must be a sequence")
    allowed = {
        "series_index", "color_rgb", "color_name",
        "line_style", "marker_or_style", "scatter_features",
    }
    output: list[dict[str, Any]] = []
    for row in series_visual_summary:
        if not isinstance(row, Mapping) or set(row) - allowed:
            raise ValueError("unsupported series visual summary fields")
        index = row.get("series_index")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError("series_index must be a non-negative integer")
        item: dict[str, Any] = {"series_index": index}
        rgb = row.get("color_rgb")
        if rgb is not None:
            if not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
                raise ValueError("color_rgb must contain three channels")
            channels = []
            for channel in rgb:
                if isinstance(channel, bool) or not isinstance(channel, (int, float)):
                    raise ValueError("color_rgb channels must be numeric")
                number = float(channel)
                if not math.isfinite(number) or not 0 <= number <= 255:
                    raise ValueError("color_rgb channel is outside 0..255")
                channels.append(int(round(number)))
            item["color_rgb"] = channels
        for key in ("color_name", "line_style", "marker_or_style", "scatter_features"):
            value = row.get(key)
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError(f"{key} must be text or null")
                item[key] = value.strip()[:160]
        output.append(item)
    return output


_PANEL_PROMPT_PLACEHOLDER_FRAGMENTS = (
    "verbatim legend text",
    "exact printed text",
    "visible colour name",
    "visible color name",
    "visible line or marker appearance",
)


def _is_panel_prompt_placeholder_text(value: Any) -> bool:
    """Identify text copied from instructional placeholders in the Panel prompt."""
    if not isinstance(value, str):
        return False
    normalized = " ".join(value.casefold().split())
    return any(fragment in normalized for fragment in _PANEL_PROMPT_PLACEHOLDER_FRAGMENTS)


def _safe_panel_error_detail(error: Any) -> str:
    """Return a short parser diagnostic with paths, URLs, and credentials removed."""
    detail = str(error)
    detail = re.sub(r"(?i)\b(?:https?|file)://[^\s]+", "[url]", detail)
    detail = re.sub(
        r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*",
        "Bearer [redacted]",
        detail,
    )
    detail = re.sub(
        r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|authorization|secret|password)\b\s*[:=]\s*[^\s,;]+",
        r"\1=[redacted]",
        detail,
    )
    detail = re.sub(
        r"(?<![A-Za-z0-9])(?:[A-Za-z]:[\\/]|/)[^\s,;]+",
        "[path]",
        detail,
    )
    return " ".join(detail.split()).strip()[:120]


def build_panel_semantics_prompt(series_visual_summary: Any) -> str:
    """Build a domain-neutral Panel prompt using visual descriptors only."""
    visual_summary = _panel_visual_summary_for_prompt(series_visual_summary)
    return f"""Read the supplied single chart panel as a visual document. Report only text and visual identity metadata directly legible in the image. Exhaustively inspect every visible series identity, including legend boxes, labels printed beside curves, and legends placed above or below the plot. List each visible curve/sample name separately; do not omit entries merely because the legend is outside the plotting rectangle. For each SERIES_IDENTITY, use the supplied series visual summary to provide the exact zero-based series_index as matched_series_index whenever visual evidence supports that association. Also provide color_description and marker_or_style when visible. A label must reproduce printed text verbatim: never use a bare color name or a color-only phrase as a series label or object identity. Color is supporting evidence only, never an identity substitute. Do not infer identity from curve shape. Distinguish series identities from inline annotations and statistical summaries.

Read the horizontal axis and both vertical axis titles and units when visible. In a dual-Y-axis panel, determine whether each visible legend entry belongs to the LEFT or RIGHT vertical axis when visual evidence supports that assignment; report y_axis_side as LEFT, RIGHT, or null when unresolved. Never assign a side solely because it is the profile's target side. Copy every printed experimental/operating-condition annotation exactly as shown, including rates, loads or capacities, concentrations, temperatures, voltage/potential windows, cycle counts, and other numeric or textual settings. Include all such annotations individually; do not summarize or infer missing text. Use null for any axis field that is not legible.

The supplied series descriptors contain no sampled values or geometry. Never produce, estimate, reconstruct, or transcribe any curve coordinates, point sequences, sampled values, arrays, or plotted measurements. Return JSON only, with exactly the supported fields and no additional keys. matched_series_index must be a non-negative integer copied from a supplied series_index, never an invented index, and must be omitted for non-series legend entries or uncertain matches. label is the printed legend/sample text, not a description of its color. If no visible legend identity or condition annotation exists, the corresponding array may be empty.

SERIES_VISUAL_SUMMARY:
{_json_text(visual_summary)}

Field and type constraints:
- legend_entries is an array of objects. Each object has label (string), color_description (string or null), marker_or_style (string or null), entry_kind (SERIES_IDENTITY, INLINE_ANNOTATION, or STATISTICAL_SUMMARY), and optional matched_series_index (integer) and y_axis_side (LEFT, RIGHT, or null).
- axes is an object with x_title, x_unit, left_y_title, left_y_unit, right_y_title, and right_y_unit; each value is a string or null.
- inline_conditions is an array of objects; each object contains text (string) copied verbatim from one printed condition annotation."""


def parse_panel_semantics_payload(payload: Any) -> dict[str, Any]:
    """Normalize harmless lightweight-VLM schema drift while rejecting numeric payloads."""
    forbidden = _contains_forbidden_output_key(payload)
    if forbidden:
        raise ValueError(f"numeric payload field is forbidden: {forbidden}")
    if not isinstance(payload, dict):
        raise ValueError("Panel response must be an object")
    allowed_root_keys = {"legend_entries", "axes", "inline_conditions"}
    if set(payload) - allowed_root_keys:
        raise ValueError("Panel response must contain exactly the supported fields")

    legend_entries = payload.get("legend_entries", [])
    if legend_entries is None:
        legend_entries = []
    if not isinstance(legend_entries, list):
        raise ValueError("legend_entries must be an array")
    parsed_entries: list[dict[str, Any]] = []
    allowed_kinds = {"SERIES_IDENTITY", "INLINE_ANNOTATION", "STATISTICAL_SUMMARY"}
    allowed_entry_keys = {
        "label", "color_description", "marker_or_style",
        "entry_kind", "matched_series_index", "y_axis_side",
    }
    for item in legend_entries:
        if not isinstance(item, dict) or set(item) - allowed_entry_keys:
            continue
        label = item.get("label")
        if (
            not isinstance(label, str)
            or not label.strip()
            or _is_panel_prompt_placeholder_text(label)
        ):
            continue
        entry_kind = item.get("entry_kind", "SERIES_IDENTITY")
        if not isinstance(entry_kind, str) or entry_kind not in allowed_kinds:
            continue
        color_description = item.get("color_description")
        marker_or_style = item.get("marker_or_style")
        parsed_entry: dict[str, Any] = {
            "label": label.strip(),
            "color_description": (
                color_description.strip()
                if isinstance(color_description, str)
                and not _is_panel_prompt_placeholder_text(color_description)
                else ""
            ),
            "marker_or_style": (
                marker_or_style.strip()
                if isinstance(marker_or_style, str)
                and not _is_panel_prompt_placeholder_text(marker_or_style)
                else ""
            ),
            "entry_kind": entry_kind,
        }
        raw_axis_side = item.get("y_axis_side")
        axis_side = (
            raw_axis_side.strip().upper()
            if isinstance(raw_axis_side, str)
            and raw_axis_side.strip().upper() in {"LEFT", "RIGHT"}
            else None
        )
        parsed_entry["y_axis_side"] = axis_side
        matched_index = item.get("matched_series_index")
        if (
            entry_kind == "SERIES_IDENTITY"
            and isinstance(matched_index, int)
            and not isinstance(matched_index, bool)
            and matched_index >= 0
        ):
            parsed_entry["matched_series_index"] = matched_index
        parsed_entries.append(parsed_entry)

    axis_fields = (
        "x_title", "x_unit", "left_y_title", "left_y_unit",
        "right_y_title", "right_y_unit",
    )
    axes = payload.get("axes", {})
    axes = axes if isinstance(axes, Mapping) else {}
    parsed_axes: dict[str, str | None] = {}
    for key in axis_fields:
        value = axes.get(key)
        parsed_axes[key] = (
            value.strip() or None
            if isinstance(value, str)
            and not _is_panel_prompt_placeholder_text(value)
            else None
        )

    inline_conditions = payload.get("inline_conditions", [])
    if inline_conditions is None:
        inline_conditions = []
    if not isinstance(inline_conditions, list):
        inline_conditions = []
    parsed_conditions: list[dict[str, str]] = []
    for item in inline_conditions:
        if isinstance(item, str):
            value = item
        elif isinstance(item, dict) and set(item) == {"text"}:
            value = item.get("text")
        else:
            continue
        if (
            not isinstance(value, str)
            or not value.strip()
            or _is_panel_prompt_placeholder_text(value)
        ):
            continue
        parsed_conditions.append({"text": value.strip()})
    return {
        "legend_entries": parsed_entries,
        "axes": parsed_axes,
        "inline_conditions": parsed_conditions,
    }

def build_condition_attribution_prompt(task_profile: Mapping[str, Any], context_blocks: Any) -> str:
    """Build a slot-specific prompt whose allowed vocabulary comes from the profile."""
    profile_view = _profile_prompt_view(task_profile)
    return f'Attribute reported conditions only to the condition_slots defined in the external Task Profile. Treat each slot independently and preserve its declared value type, unit constraints, inheritance scope, extraction expressions, and context rules. Distinguish a reported value from explicit absence, ambiguity, and abstention. Every non-abstaining claim must include an exact verbatim evidence_quote copied from one supplied context block; never paraphrase or invent a quote. Do not infer a value from nearby unrelated text. Return JSON only and semantic metadata only.\n\nTASK_PROFILE:\n{_json_text(profile_view)}\n\nCONTEXT_BLOCKS:\n{_json_text(context_blocks)}\n\nRequired JSON object: {{"attributions":[{{"slot_name":"...","value":null,"unit":null,"scope":"PAPER|FIGURE|PANEL|SERIES","evidence_quote":"exact source text","status":"REPORTED|EXPLICIT_ABSENT|AMBIGUOUS|ABSTAIN","confidence":0.0}}]}}'

def _normalize_whitespace(value: str) -> str:
    """Collapse whitespace only; all other source characters remain exact."""
    return re.sub(r'\s+', ' ', value).strip()


_CONDITION_PROMPT_SLOT_FIELDS = (
    "slot_name", "description", "allowed_units", "inheritance_scope",
)
_CONDITION_CONTEXT_TEXT_FIELDS = {
    "text", "content", "body", "caption", "ocr_text",
}


def _opencode_condition_profile_view(
    task_profile: Mapping[str, Any],
) -> dict[str, Any]:
    """Keep only compact, model-relevant metadata for CLI condition attribution."""
    if not isinstance(task_profile, Mapping):
        raise TypeError("task_profile must be a mapping")
    view = {
        key: task_profile[key]
        for key in ("profile_id", "version", "description")
        if key in task_profile
    }
    slots = task_profile.get("condition_slots", [])
    view["condition_slots"] = [
        {
            key: slot[key]
            for key in _CONDITION_PROMPT_SLOT_FIELDS
            if key in slot
        }
        for slot in slots
        if isinstance(slots, list) and isinstance(slot, Mapping)
    ] if isinstance(slots, list) else []
    return view


def _compact_opencode_context(
    context_blocks: Any,
    *,
    paper_limit: int,
    allowed_scopes: set[str] | None = None,
) -> Any:
    """Normalize CLI context text and enforce per-PAPER-block character budgets."""
    drop = object()

    def compact(
        value: Any,
        inherited_scope: str | None = None,
        paper_remaining: list[int] | None = None,
        text_field: bool = False,
    ) -> Any:
        if isinstance(value, Mapping):
            raw_scope = value.get("scope", value.get("level"))
            declared_scope = str(raw_scope).strip().upper() if raw_scope is not None else None
            scope = declared_scope if declared_scope in _SCOPES else inherited_scope
            if allowed_scopes is not None and declared_scope is not None:
                if declared_scope not in allowed_scopes:
                    return drop
            if scope == "PAPER" and inherited_scope != "PAPER":
                paper_remaining = [paper_limit]
            result: dict[str, Any] = {}
            for key, child in value.items():
                key_text = str(key)
                key_scope = key_text.upper() if key_text.upper() in _SCOPES else scope
                if allowed_scopes is not None and key_text.upper() in _SCOPES:
                    if key_text.upper() not in allowed_scopes:
                        continue
                if key in {"scope", "level"}:
                    result[key] = child
                    continue
                is_text = key_text.casefold() in _CONDITION_CONTEXT_TEXT_FIELDS
                child_budget = paper_remaining if key_scope == "PAPER" else None
                if key_scope == "PAPER" and child_budget is None:
                    child_budget = [paper_limit]
                compacted = compact(
                    child,
                    key_scope,
                    child_budget,
                    is_text or (key_text.upper() in _SCOPES and isinstance(child, str)),
                )
                if compacted is not drop:
                    result[key] = compacted
            return result
        if isinstance(value, (list, tuple)):
            output = []
            for child in value:
                compacted = compact(child, inherited_scope, paper_remaining, text_field)
                if compacted is not drop:
                    output.append(compacted)
            return output if isinstance(value, list) else tuple(output)
        if isinstance(value, str):
            normalized = _normalize_whitespace(value)
            if inherited_scope == "PAPER" and text_field and paper_remaining is not None:
                kept = normalized[:max(0, paper_remaining[0])]
                paper_remaining[0] -= len(kept)
                return kept
            return normalized
        return value

    compacted = compact(context_blocks)
    return [] if compacted is drop else compacted


def _build_opencode_condition_prompt(
    task_profile: Mapping[str, Any],
    context_blocks: Any,
) -> str:
    """Build a compact JSON-only prompt for OpenCode CLI condition attribution."""
    profile_view = _opencode_condition_profile_view(task_profile)
    profile_json = json.dumps(
        profile_view, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    )
    context_json = json.dumps(
        context_blocks, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    )
    return (
        "Attribute only condition slots defined below. Emit one compact JSON object only: "
        "no prose, Markdown, explanation, or repetition of source text. "
        "Include a slot only when the supplied text gives conclusive evidence; otherwise "
        "omit it or emit status ABSTAIN. Never guess, infer, or invent evidence. "
        "Every non-abstaining claim must carry the shortest exact verbatim evidence_quote "
        "from one supplied block. Preserve the declared scope and allowed units. "
        "Return semantic metadata only; never output numeric curve data or coordinates.\n\n"
        f"TASK_PROFILE:\n{profile_json}\n\n"
        f"CONTEXT_BLOCKS:\n{context_json}\n\n"
        'Required compact JSON: {"attributions":[{"slot_name":"...","value":null,'
        '"unit":null,"scope":"PAPER|FIGURE|PANEL|SERIES",'
        '"evidence_quote":"exact source text","status":"REPORTED|EXPLICIT_ABSENT|'
        'AMBIGUOUS|ABSTAIN","confidence":0.0}]}'
    )


def _context_sources(context_blocks: Any) -> list[tuple[str | None, str]]:
    """Collect text blocks while retaining optional declared evidence scope."""
    if isinstance(context_blocks, str):
        return [(None, context_blocks)]
    if isinstance(context_blocks, Mapping):
        declared_scope = context_blocks.get('scope', context_blocks.get('level'))
        scope = str(declared_scope).upper() if declared_scope is not None else None
        scope = scope if scope in _SCOPES else None
        texts = [context_blocks[key] for key in ('text', 'content', 'body', 'caption', 'ocr_text') if isinstance(context_blocks.get(key), str)]
        if texts:
            return [(scope, text) for text in texts]
        sources: list[tuple[str | None, str]] = []
        for key, value in context_blocks.items():
            if isinstance(value, str):
                key_scope = str(key).upper()
                sources.append((key_scope if key_scope in _SCOPES else scope, value))
            elif isinstance(value, (Mapping, list, tuple)):
                sources.extend(_context_sources(value))
        return sources
    if isinstance(context_blocks, Sequence) and (not isinstance(context_blocks, (str, bytes, bytearray))):
        sources: list[tuple[str | None, str]] = []
        for block in context_blocks:
            sources.extend(_context_sources(block))
        return sources
    return []

def _numeric_value_is_locatable(value: Any, quote: str, value_type: str) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    try:
        target = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return False
    if not target.is_finite():
        return False
    tokens = _NUMERIC_TOKEN.findall(_normalize_whitespace(quote))
    try:
        numeric_tokens = [Decimal(token) for token in tokens]
    except InvalidOperation:
        return False
    if not any((token == target for token in numeric_tokens)):
        return False
    return value_type != 'integer' or target == target.to_integral_value()

def _value_is_locatable(value: Any, quote: str, value_type: str) -> bool:
    if value_type in {'number', 'integer'}:
        return _numeric_value_is_locatable(value, quote, value_type)
    if value_type == 'boolean':
        return isinstance(value, bool) and str(value).casefold() in quote.casefold()
    if value is None:
        return False
    literal = str(value).strip()
    if not literal:
        return False
    return literal.casefold() in _normalize_whitespace(quote).casefold()

def _scope_allowed(scope: str, inheritance_scope: str) -> bool:
    limits = {'NONE': set(), 'SERIES': {'SERIES'}, 'PANEL': {'PANEL', 'SERIES'}, 'FIGURE': {'FIGURE', 'PANEL', 'SERIES'}, 'PAPER': set(_SCOPES)}
    return scope in limits.get(str(inheritance_scope or 'PAPER').upper(), set())

def _verification_failure(item: SemanticConditionAttribution, *details: str) -> SemanticConditionAttribution:
    return SemanticConditionAttribution.abstain(item.slot_name, reason='VERIFICATION_FAILED', details=details, scope=item.scope)

def verify_semantic_evidence(attributions: Sequence[SemanticConditionAttribution | Mapping[str, Any]], task_profile: Mapping[str, Any], context_blocks: Any) -> list[SemanticConditionAttribution]:
    """Verify every claim against exact source text and the external slot contract.

    Invalid claims are converted to ABSTAIN records. This function never repairs a quote,
    changes a value, expands a slot definition, or infers missing evidence.
    """
    if not isinstance(task_profile, Mapping):
        raise TypeError('task_profile must be a mapping')
    slots_raw = task_profile.get('condition_slots', [])
    slots = {str(slot.get('slot_name')): slot for slot in slots_raw if isinstance(slot, Mapping) and isinstance(slot.get('slot_name'), str)} if isinstance(slots_raw, list) else {}
    source_blocks = [(scope, _normalize_whitespace(text)) for scope, text in _context_sources(context_blocks)]
    source_texts = [text for _, text in source_blocks]
    verified: list[SemanticConditionAttribution] = []
    for raw in attributions:
        try:
            forbidden = _contains_forbidden_output_key(raw)
            if forbidden:
                raise ValueError(f'FORBIDDEN_NUMERIC_PAYLOAD:{forbidden}')
            item = raw if isinstance(raw, SemanticConditionAttribution) else SemanticConditionAttribution.from_dict(raw)
        except (TypeError, ValueError) as exc:
            slot_name = raw.get('slot_name', '') if isinstance(raw, Mapping) else ''
            slot_name = slot_name if isinstance(slot_name, str) else ''
            scope = raw.get('scope', 'PAPER') if isinstance(raw, Mapping) else 'PAPER'
            verified.append(SemanticConditionAttribution.abstain(slot_name, details=(str(exc),), scope=scope if isinstance(scope, str) else 'PAPER'))
            continue
        spec = slots.get(item.slot_name)
        if spec is None:
            verified.append(_verification_failure(item, 'UNKNOWN_PROFILE_SLOT'))
            continue
        if item.status == 'ABSTAIN':
            if item.value is not None or item.unit is not None or item.evidence_quote:
                verified.append(_verification_failure(item, 'ABSTAIN_MUST_NOT_CARRY_CLAIM'))
            else:
                verified.append(item)
            continue
        quote = _normalize_whitespace(item.evidence_quote)
        if not quote:
            verified.append(_verification_failure(item, 'EMPTY_EVIDENCE_QUOTE'))
            continue
        matching_scopes = {scope for scope, source in source_blocks if quote in source and scope is not None}
        if not any((quote in source for source in source_texts)):
            verified.append(_verification_failure(item, 'EVIDENCE_QUOTE_NOT_FOUND'))
            continue
        if matching_scopes and item.scope not in matching_scopes:
            verified.append(_verification_failure(item, 'SCOPE_DOES_NOT_MATCH_EVIDENCE_BLOCK'))
            continue
        value_type = str(spec.get('value_type', 'string'))
        if item.status == 'REPORTED':
            if not _value_is_locatable(item.value, quote, value_type):
                verified.append(_verification_failure(item, 'VALUE_NOT_LOCATABLE_OR_TYPE_MISMATCH'))
                continue
            extraction_patterns = spec.get('extraction_regexes', [])
            if extraction_patterns:
                try:
                    extraction_matches = any((re.search(str(pattern), quote, flags=re.IGNORECASE) for pattern in extraction_patterns))
                except re.error:
                    extraction_matches = False
                if not extraction_matches:
                    verified.append(_verification_failure(item, 'VALUE_DOES_NOT_MATCH_PROFILE_EXTRACTION'))
                    continue
            unit_patterns = spec.get('unit_patterns', [])
            if unit_patterns:
                if not item.unit or item.unit not in quote:
                    verified.append(_verification_failure(item, 'UNIT_NOT_PRESENT_IN_EVIDENCE'))
                    continue
                try:
                    unit_matches = any((re.search(str(pattern), item.unit, flags=re.IGNORECASE) for pattern in unit_patterns))
                except re.error:
                    unit_matches = False
                if not unit_matches:
                    verified.append(_verification_failure(item, 'UNIT_DOES_NOT_MATCH_PROFILE'))
                    continue
            elif item.unit and item.unit not in quote:
                verified.append(_verification_failure(item, 'UNIT_NOT_PRESENT_IN_EVIDENCE'))
                continue
        elif item.status == 'EXPLICIT_ABSENT':
            patterns = spec.get('explicit_absent_patterns', [])
            try:
                absent_match = bool(patterns) and any((re.search(str(pattern), quote, flags=re.IGNORECASE) for pattern in patterns))
            except re.error:
                absent_match = False
            if not absent_match:
                verified.append(_verification_failure(item, 'EXPLICIT_ABSENCE_NOT_PROFILE_SUPPORTED'))
                continue
            if item.value is not None or item.unit is not None:
                verified.append(_verification_failure(item, 'EXPLICIT_ABSENCE_MUST_NOT_CARRY_VALUE'))
                continue
        elif item.status == 'AMBIGUOUS':
            if item.value is not None and (not _value_is_locatable(item.value, quote, value_type)):
                verified.append(_verification_failure(item, 'AMBIGUOUS_VALUE_NOT_LOCATABLE'))
                continue
            if item.unit and item.unit not in quote:
                verified.append(_verification_failure(item, 'UNIT_NOT_PRESENT_IN_EVIDENCE'))
                continue
        inheritance_scope = str(spec.get('inheritance_scope', 'paper') or 'paper')
        if not _scope_allowed(item.scope, inheritance_scope):
            verified.append(_verification_failure(item, 'SCOPE_EXCEEDS_PROFILE_LIMIT'))
            continue
        verified.append(item)
    return verified

class NullSemanticProvider:
    """Default provider: offline, deterministic, and always abstaining."""

    def assess_figure(self, task_profile: Mapping[str, Any], caption: str, ocr_text: str, image_bytes: bytes | None=None, image_mime_type: str='image/png') -> SemanticFigureAssessment:
        del task_profile, caption, ocr_text, image_bytes, image_mime_type
        return SemanticFigureAssessment.abstain()

    def attribute_conditions(self, task_profile: Mapping[str, Any], context_blocks: Any) -> list[SemanticConditionAttribution]:
        del context_blocks
        slots = task_profile.get('condition_slots', []) if isinstance(task_profile, Mapping) else []
        results = []
        for slot in slots if isinstance(slots, list) else []:
            if isinstance(slot, Mapping) and isinstance(slot.get('slot_name'), str):
                inheritance = str(slot.get('inheritance_scope', 'paper')).upper()
                scope = inheritance if inheritance in _SCOPES else 'PAPER'
                results.append(SemanticConditionAttribution.abstain(slot['slot_name'], reason='NULL_PROVIDER', scope=scope))
        return results

class OpenAICompatibleSemanticProvider:
    """Optional OpenAI-compatible JSON provider using only Python's standard library."""

    def __init__(self, config: SemanticProviderConfig | None=None, *, base_url: str | None=None, api_key: str | None=None, model: str | None=None, timeout_s: float | None=None, max_retries: int | None=None) -> None:
        environment = SemanticProviderConfig.from_env()
        supplied = config or SemanticProviderConfig()
        configured_url = base_url if base_url is not None else supplied.base_url
        self.base_url = configured_url or environment.base_url
        self.api_key = (api_key if api_key is not None else supplied.api_key) or environment.api_key
        self.model = (model if model is not None else supplied.model) or environment.model
        self.timeout_s = timeout_s if timeout_s is not None else supplied.timeout_s if config is not None else environment.timeout_s
        self.max_retries = max_retries if max_retries is not None else supplied.max_retries if config is not None else environment.max_retries
        SemanticProviderConfig(timeout_s=float(self.timeout_s), max_retries=int(self.max_retries))
        self.last_panel_error_status: str | None = None
        self.last_panel_error_type: str | None = None
        self.last_panel_error_detail: str | None = None

    def _endpoint(self) -> str:
        if not self.base_url:
            raise ValueError('semantic endpoint is not configured')
        base = self.base_url.rstrip('/')
        if base.endswith('/chat/completions'):
            return base
        if base.endswith('/v1'):
            return base + '/chat/completions'
        return base + '/v1/chat/completions'

    def _request_json(self, prompt: str, image_bytes: bytes | None=None, image_mime_type: str='image/png') -> Any:
        if not self.model:
            raise ValueError('semantic model is not configured')
        content: Any = prompt
        if image_bytes is not None:
            image_data = base64.b64encode(image_bytes).decode('ascii')
            content = [{'type': 'text', 'text': prompt}, {'type': 'image_url', 'image_url': {'url': f'data:{image_mime_type};base64,{image_data}'}}]
        payload = {'model': self.model, 'messages': [{'role': 'user', 'content': content}], 'temperature': 0, 'response_format': {'type': 'json_object'}}
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
        if self.api_key:
            headers['Authorization'] = f'Bearer {self.api_key}'
        request = urllib.request.Request(self._endpoint(), data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
        last_error: Exception | None = None
        for attempt in range(int(self.max_retries) + 1):
            try:
                with urllib.request.urlopen(request, timeout=float(self.timeout_s)) as response:
                    envelope = json.loads(response.read().decode('utf-8'))
                message = envelope['choices'][0]['message']['content']
                if isinstance(message, list):
                    message = ''.join((part.get('text', '') for part in message if isinstance(part, Mapping)))
                if not isinstance(message, str):
                    raise ValueError('provider message content is not text')
                try:
                    return json.loads(message)
                except json.JSONDecodeError:
                    return _parse_json_document(message)
            except urllib.error.HTTPError as exc:
                last_error = exc
                retryable = exc.code == 429 or exc.code >= 500
                if not retryable or attempt >= int(self.max_retries):
                    break
            except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
                last_error = exc
                if attempt >= int(self.max_retries):
                    break
            except (KeyError, IndexError, TypeError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                break
        raise RuntimeError(type(last_error).__name__ if last_error else 'provider request failed') from last_error

    def assess_figure(self, task_profile: Mapping[str, Any], caption: str, ocr_text: str, image_bytes: bytes | None=None, image_mime_type: str='image/png') -> SemanticFigureAssessment:
        try:
            payload = self._request_json(build_figure_assessment_prompt(task_profile, caption, ocr_text), image_bytes=image_bytes, image_mime_type=image_mime_type)
            return SemanticFigureAssessment.from_dict(payload)
        except Exception as exc:
            _LOGGER.warning('Semantic figure request failed; returning ABSTAIN (%s)', type(exc).__name__)
            return SemanticFigureAssessment.abstain('PROVIDER_FAILURE', 'Semantic assessment unavailable')

    def attribute_conditions(self, task_profile: Mapping[str, Any], context_blocks: Any) -> list[SemanticConditionAttribution]:
        try:
            payload = self._request_json(build_condition_attribution_prompt(task_profile, context_blocks))
            forbidden = _contains_forbidden_output_key(payload)
            if forbidden:
                raise ValueError(f'numeric payload field is forbidden: {forbidden}')
            if not isinstance(payload, Mapping) or not isinstance(payload.get('attributions'), list):
                raise ValueError('provider response must contain an attributions array')
            parsed: list[SemanticConditionAttribution] = []
            for item in payload['attributions']:
                try:
                    parsed.append(SemanticConditionAttribution.from_dict(item))
                except (TypeError, ValueError):
                    slot_name = item.get('slot_name', '') if isinstance(item, Mapping) else ''
                    parsed.append(SemanticConditionAttribution.abstain(slot_name if isinstance(slot_name, str) else '', details=('INVALID_PROVIDER_SCHEMA',)))
            return verify_semantic_evidence(parsed, task_profile, context_blocks)
        except Exception as exc:
            _LOGGER.warning('Semantic condition request failed; returning ABSTAIN (%s)', type(exc).__name__)
            return NullSemanticProvider().attribute_conditions(task_profile, context_blocks)


    def read_panel_semantics(
        self,
        panel_image_path: str | Path,
        series_visual_summary: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any] | None:
        """Read one Panel image using an OpenAI-compatible vision endpoint.

        Failures preserve deterministic computer-vision output. No semantic
        response is allowed to provide sampled curve coordinates.
        """
        self.last_panel_error_status = None
        self.last_panel_error_type = None
        self.last_panel_error_detail = None
        try:
            prompt = build_panel_semantics_prompt(series_visual_summary)
            image_bytes = Path(panel_image_path).read_bytes()
            payload = self._request_json(
                prompt,
                image_bytes=image_bytes,
                image_mime_type="image/png",
            )
            try:
                return parse_panel_semantics_payload(payload)
            except (TypeError, ValueError) as exc:
                self.last_panel_error_status = "INVALID_RESPONSE"
                self.last_panel_error_type = type(exc).__name__
                self.last_panel_error_detail = _safe_panel_error_detail(exc)
                raise
        except Exception as exc:
            if self.last_panel_error_status is None:
                self.last_panel_error_status = "FAILED"
                cause = exc.__cause__
                self.last_panel_error_type = (
                    type(cause).__name__
                    if isinstance(exc, RuntimeError) and cause is not None
                    else type(exc).__name__
                )
            _LOGGER.warning(
                "Semantic Panel request failed; preserving deterministic output (%s)",
                self.last_panel_error_type or type(exc).__name__,
            )
            return None



class _OpencodeCliFailure(RuntimeError):
    """A sanitized, non-sensitive OpenCode CLI failure category."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _content_text(value: Any) -> str:
    """Extract text from common assistant content containers."""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        for key in ("text", "content", "output"):
            if key in value:
                extracted = _content_text(value[key])
                if extracted:
                    return extracted
        return ""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "".join(_content_text(item) for item in value)
    return ""


def _assistant_event_text(event: Any) -> str:
    """Extract assistant text while ignoring tool and lifecycle events."""
    if not isinstance(event, Mapping):
        return ""
    message = event.get("message")
    part = event.get("part")
    properties = event.get("properties")
    role = event.get("role")
    if role is None and isinstance(message, Mapping):
        role = message.get("role")
    if role is None and isinstance(properties, Mapping):
        info = properties.get("info")
        if isinstance(info, Mapping):
            role = info.get("role")
    event_type = str(event.get("type", "")).casefold()
    if event_type == "text":
        return _content_text(part if part is not None else event)
    if str(role or "").casefold() == "assistant":
        for candidate in (
            event.get("content"),
            event.get("text"),
            event.get("output"),
            message.get("content") if isinstance(message, Mapping) else None,
            part,
            properties,
        ):
            extracted = _content_text(candidate)
            if extracted:
                return extracted
    return ""


def _parse_json_document(text: str) -> Any:
    """Parse JSON returned directly or inside a Markdown JSON code fence."""
    candidate = text.strip()
    fenced = re.search(r"\x60{3}(?:json)?\s*(.*?)\x60{3}", candidate, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        candidate = fenced.group(1).strip()
    decoded = json.loads(candidate)
    if isinstance(decoded, str):
        return _parse_json_document(decoded)
    if isinstance(decoded, Mapping):
        result = decoded.get("result")
        if isinstance(result, Mapping) and (
            "status" in result or "attributions" in result
        ):
            return result
    return decoded


def _close_process_pipes(proc: subprocess.Popen[Any]) -> None:
    """Close every pipe owned by a child after its process tree has been stopped."""
    for name in ("stdin", "stdout", "stderr"):
        stream = getattr(proc, name, None)
        if stream is not None:
            try:
                stream.close()
            except (OSError, ValueError):
                pass


def _terminate_process_tree(
    proc: subprocess.Popen[Any],
    *,
    close_pipes: bool = True,
) -> None:
    """Stop a CLI process and all descendants created in its isolated process group."""
    if os.name == "nt":
        taskkill = shutil.which("taskkill") or "taskkill"
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        killer: subprocess.Popen[Any] | None = None
        try:
            killer = subprocess.Popen(
                [taskkill, "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            try:
                killer.wait(timeout=5)
            except subprocess.TimeoutExpired:
                killer.kill()
                killer.wait(timeout=1)
        except (OSError, subprocess.SubprocessError):
            if killer is not None and killer.poll() is None:
                try:
                    killer.kill()
                    killer.wait(timeout=1)
                except (OSError, subprocess.SubprocessError):
                    pass
        if proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=1)
            except (OSError, subprocess.SubprocessError):
                pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except OSError:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        try:
            proc.wait(timeout=0.25)
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            pass
        # The group leader may have exited while a descendant still owns the pipes.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            pass
        if proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=1)
            except (OSError, subprocess.SubprocessError):
                pass
    if close_pipes:
        _close_process_pipes(proc)


def _is_step_finish_event(line: bytes) -> bool:
    """Recognize OpenCode step completion variants in one NDJSON record."""
    try:
        event = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(event, Mapping):
        return False
    event_type = str(event.get("type") or event.get("event") or "").casefold()
    normalized = event_type.replace("_", "-").replace(".", "-")
    return "step" in normalized and "finish" in normalized



class OpencodeCliSemanticProvider:
    """Read-only semantic provider that reuses an installed OpenCode CLI session."""

    def __init__(
        self,
        *,
        executable: str | None = None,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> None:
        self.executable = executable
        self.model = model or os.environ.get("SFD_SEMANTIC_MODEL")
        try:
            configured_timeout = (
                timeout_s
                if timeout_s is not None
                else float(os.environ.get("SFD_SEMANTIC_TIMEOUT_S") or 30.0)
            )
            SemanticProviderConfig(timeout_s=float(configured_timeout))
        except (TypeError, ValueError) as exc:
            raise ValueError("OpenCode semantic timeout configuration is invalid") from exc
        self.timeout_s = float(configured_timeout)
        self.last_usage: dict[str, int | float] = {}
        self._last_run_timed_out = False
        self._usage_totals: dict[str, int | float] = {}
        # Keep the established public attribute as an alias for compatibility.
        self.usage_totals = self._usage_totals
        self.usage_calls = 0

    def _resolve_command(self) -> list[str]:
        requested = self.executable or os.environ.get("SFD_SEMANTIC_CLI_BIN")
        resolved = shutil.which(requested) if requested else shutil.which("opencode")
        if resolved is None and requested and os.path.isfile(requested):
            resolved = requested
        if not resolved:
            raise _OpencodeCliFailure("CLI_NOT_FOUND")

        suffix = os.path.splitext(resolved)[1].casefold()
        if suffix == ".ps1":
            powershell = shutil.which("powershell") or shutil.which("pwsh")
            if powershell:
                return [
                    powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", resolved,
                ]
            command_script = resolved[:-4] + ".cmd"
            if os.path.isfile(command_script):
                resolved = command_script
                suffix = ".cmd"
            else:
                raise _OpencodeCliFailure("POWERSHELL_NOT_FOUND")
        if suffix in {".cmd", ".bat"}:
            command_processor = (
                os.environ.get("COMSPEC")
                or shutil.which("cmd.exe")
                or shutil.which("cmd")
                or "cmd.exe"
            )
            return [command_processor, "/d", "/c", "call", resolved]
        return [resolved]

    @staticmethod
    def _extract_usage(events: Sequence[Any]) -> dict[str, int | float]:
        """Aggregate safe usage fields from legacy envelopes and OpenCode step events."""
        totals: dict[str, int | float] = {}
        allowed = ("input", "output", "reasoning", "cache_read", "cache_write", "cost")
        for event in events:
            if not isinstance(event, Mapping):
                continue
            event_type = str(event.get("type") or event.get("event") or "").casefold()
            normalized_type = event_type.replace("_", "-").replace(".", "-")
            # Explicit usage envelopes remain backward compatible. Event streams are
            # restricted to completed steps so partial token updates are not counted.
            if event_type and not (
                "step" in normalized_type and "finish" in normalized_type
            ):
                continue

            containers: list[Mapping[str, Any]] = [event]
            for container_key in ("properties", "part", "data", "result"):
                nested = event.get(container_key)
                if isinstance(nested, Mapping):
                    containers.append(nested)

            usage = next(
                (container.get("usage") for container in containers
                 if isinstance(container.get("usage"), Mapping)),
                None,
            )
            token_owner = next(
                (container for container in containers
                 if isinstance(container.get("tokens"), Mapping)),
                None,
            )
            tokens = token_owner.get("tokens") if token_owner is not None else None

            # Prefer the established flat usage envelope when a field is present,
            # while allowing the newer step_finish.part.tokens representation.
            values: dict[str, Any] = {}
            if isinstance(tokens, Mapping):
                values.update(tokens)
                cache = tokens.get("cache")
                if isinstance(cache, Mapping):
                    if "cache_read" not in values and "read" in cache:
                        values["cache_read"] = cache.get("read")
                    if "cache_write" not in values and "write" in cache:
                        values["cache_write"] = cache.get("write")
            if isinstance(usage, Mapping):
                values.update(usage)
                cache = usage.get("cache")
                if isinstance(cache, Mapping):
                    if "cache_read" not in usage and "cache_read" not in values:
                        values["cache_read"] = cache.get("read")
                    if "cache_write" not in usage and "cache_write" not in values:
                        values["cache_write"] = cache.get("write")

            cost_containers = ([token_owner] if token_owner is not None else []) + containers
            event_cost = next(
                (
                    container.get("cost") for container in cost_containers
                    if isinstance(container.get("cost"), (int, float))
                    and not isinstance(container.get("cost"), bool)
                    and (
                        isinstance(container.get("cost"), int)
                        or math.isfinite(container.get("cost"))
                    )
                ),
                None,
            )
            if event_cost is not None:
                values["cost"] = event_cost

            for key in allowed:
                value = values.get(key)
                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and (isinstance(value, int) or math.isfinite(value))
                ):
                    totals[key] = totals.get(key, 0) + value
        return totals

    @staticmethod
    def _parse_output_with_usage(
        stdout: str,
    ) -> tuple[Any, dict[str, int | float]]:
        """Parse the response and independently extract safe usage telemetry."""
        try:
            decoded = json.loads(stdout)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, Mapping) and (
            "status" in decoded or "attributions" in decoded
        ):
            return decoded, OpencodeCliSemanticProvider._extract_usage([decoded])
        if isinstance(decoded, Mapping):
            result = decoded.get("result")
            if isinstance(result, Mapping) and (
                "status" in result or "attributions" in result
            ):
                return result, OpencodeCliSemanticProvider._extract_usage([decoded])
        events: list[Any]
        if decoded is not None:
            events = decoded if isinstance(decoded, list) else [decoded]
        else:
            events = []
            for line in stdout.splitlines():
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise _OpencodeCliFailure("INVALID_JSON") from exc
        assistant_text = "".join(
            _assistant_event_text(event) for event in events
        ).strip()
        if not assistant_text:
            raise _OpencodeCliFailure("INVALID_JSON")
        try:
            payload = _parse_json_document(assistant_text)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise _OpencodeCliFailure("INVALID_JSON") from exc
        return payload, OpencodeCliSemanticProvider._extract_usage(events)

    @staticmethod
    def _parse_output(stdout: str) -> Any:
        """Backward-compatible response-only parser."""
        return OpencodeCliSemanticProvider._parse_output_with_usage(stdout)[0]

    @staticmethod
    def _extract_partial_usage(output: Any) -> dict[str, int | float]:
        """Extract completed-step telemetry from any output captured before timeout."""
        if isinstance(output, bytes):
            try:
                text = output.decode("utf-8")
            except UnicodeDecodeError:
                return {}
        elif isinstance(output, str):
            text = output
        else:
            return {}
        if not text.strip():
            return {}
        try:
            decoded = json.loads(text)
            events = decoded if isinstance(decoded, list) else [decoded]
        except json.JSONDecodeError:
            events = []
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return OpencodeCliSemanticProvider._extract_usage(events)

    def _record_usage(self, usage: Mapping[str, int | float]) -> None:
        """Accumulate parsed token/cost telemetry without exposing process output."""
        self.last_usage = dict(usage)
        for key, value in usage.items():
            self._usage_totals[key] = self._usage_totals.get(key, 0) + value

    def _run_prompt_legacy(
        self,
        command: list[str],
        prompt: str,
    ) -> Any:
        """Preserve callers and tests that deliberately replace subprocess.run."""
        try:
            completed = subprocess.run(
                command,
                input=prompt.encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self.timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            captured = exc.stdout if exc.stdout is not None else exc.output
            try:
                if isinstance(captured, bytes):
                    stdout = captured.decode("utf-8")
                elif isinstance(captured, str):
                    stdout = captured
                else:
                    stdout = ""
                payload, usage = self._parse_output_with_usage(stdout)
                self._record_usage(usage)
                return payload
            except Exception:
                partial_usage = self._extract_partial_usage(captured)
                if partial_usage:
                    self._record_usage(partial_usage)
                raise _OpencodeCliFailure("TIMEOUT_EXPIRED") from exc
        except TimeoutError as exc:
            raise _OpencodeCliFailure("TIMEOUT") from exc
        except FileNotFoundError as exc:
            raise _OpencodeCliFailure("CLI_NOT_FOUND") from exc
        except OSError as exc:
            raise _OpencodeCliFailure("CLI_EXECUTION_FAILED") from exc
        if completed.returncode != 0:
            raise _OpencodeCliFailure("NONZERO_EXIT")
        raw_stdout = completed.stdout
        if isinstance(raw_stdout, bytes):
            try:
                stdout = raw_stdout.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise _OpencodeCliFailure("INVALID_JSON") from exc
        elif isinstance(raw_stdout, str):
            stdout = raw_stdout
        else:
            raise _OpencodeCliFailure("INVALID_JSON")
        try:
            payload, usage = self._parse_output_with_usage(stdout)
            self._record_usage(usage)
            return payload
        except _OpencodeCliFailure:
            raise
        except Exception as exc:
            raise _OpencodeCliFailure("INVALID_JSON") from exc

    def _run_prompt_streaming(
        self,
        command: list[str],
        prompt: str,
    ) -> Any:
        """Stream NDJSON under a hard deadline and preserve complete timed-out output."""
        popen_kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "bufsize": 0,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0,
            )
        else:
            popen_kwargs["start_new_session"] = True

        try:
            proc = subprocess.Popen(command, **popen_kwargs)
        except FileNotFoundError as exc:
            raise _OpencodeCliFailure("CLI_NOT_FOUND") from exc
        except OSError as exc:
            raise _OpencodeCliFailure("CLI_EXECUTION_FAILED") from exc

        output_queue: queue.Queue[bytes | None] = queue.Queue()
        threads: list[threading.Thread] = []
        cleanup_done = False

        def read_stdout() -> None:
            try:
                assert proc.stdout is not None
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    output_queue.put(chunk)
            except (OSError, ValueError):
                pass
            finally:
                output_queue.put(None)

        def drain_stderr() -> None:
            try:
                assert proc.stderr is not None
                while proc.stderr.read(4096):
                    pass
            except (OSError, ValueError):
                pass

        def write_stdin() -> None:
            try:
                assert proc.stdin is not None
                remaining = memoryview(prompt.encode("utf-8"))
                while remaining:
                    written = proc.stdin.write(remaining)
                    if not written:
                        break
                    remaining = remaining[written:]
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                pass
            finally:
                if proc.stdin is not None:
                    try:
                        proc.stdin.close()
                    except (OSError, ValueError):
                        pass

        def cleanup(*, terminate: bool) -> None:
            nonlocal cleanup_done
            if cleanup_done:
                return
            if terminate:
                # Keep stdout open until the reader has drained bytes already in the pipe.
                _terminate_process_tree(proc, close_pipes=False)
            for thread in threads:
                thread.join(timeout=1)
            _close_process_pipes(proc)
            cleanup_done = True

        stdout_thread = threading.Thread(
            target=read_stdout, name="opencode-stdout-reader", daemon=True,
        )
        stderr_thread = threading.Thread(
            target=drain_stderr, name="opencode-stderr-drainer", daemon=True,
        )
        stdin_thread = threading.Thread(
            target=write_stdin, name="opencode-stdin-writer", daemon=True,
        )
        threads.extend((stdout_thread, stderr_thread, stdin_thread))
        deadline = time.monotonic() + self.timeout_s
        for thread in threads:
            thread.start()

        collected = bytearray()
        pending_line = bytearray()
        saw_step_finish = False
        timed_out = False
        reader_eof = False

        def parse_after_step_finish(line: bytes) -> tuple[Any, dict[str, int | float]] | None:
            nonlocal saw_step_finish
            if _is_step_finish_event(line):
                saw_step_finish = True
            if not saw_step_finish:
                return None
            try:
                return self._parse_output_with_usage(
                    collected.decode("utf-8"),
                )
            except (UnicodeDecodeError, _OpencodeCliFailure):
                return None

        def consume_chunk(chunk: bytes) -> tuple[Any, dict[str, int | float]] | None:
            collected.extend(chunk)
            pending_line.extend(chunk)
            while b"\n" in pending_line:
                line, _, remainder = pending_line.partition(b"\n")
                pending_line[:] = remainder
                parsed = parse_after_step_finish(line.rstrip(b"\r"))
                if parsed is not None:
                    return parsed
            return None

        try:
            while not reader_eof:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                try:
                    chunk = output_queue.get(timeout=remaining)
                except queue.Empty:
                    timed_out = True
                    break
                if chunk is None:
                    reader_eof = True
                    if pending_line:
                        parsed = parse_after_step_finish(bytes(pending_line).rstrip(b"\r"))
                        if parsed is not None:
                            cleanup(terminate=True)
                            payload, usage = parsed
                            self._record_usage(usage)
                            return payload
                    break
                parsed = consume_chunk(chunk)
                if parsed is not None:
                    cleanup(terminate=True)
                    payload, usage = parsed
                    self._record_usage(usage)
                    return payload

            if not timed_out:
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    timed_out = True

            if timed_out:
                self._last_run_timed_out = True
                cleanup(terminate=True)
                # The reader thread may have queued its final buffered bytes on EOF.
                while True:
                    try:
                        chunk = output_queue.get_nowait()
                    except queue.Empty:
                        break
                    if chunk is not None:
                        collected.extend(chunk)
                try:
                    payload, usage = self._parse_output_with_usage(
                        collected.decode("utf-8"),
                    )
                except Exception as exc:
                    partial_usage = self._extract_partial_usage(bytes(collected))
                    if partial_usage:
                        self._record_usage(partial_usage)
                    raise _OpencodeCliFailure("TIMEOUT_EXPIRED") from exc
                self._record_usage(usage)
                return payload

            cleanup(terminate=False)
            if proc.returncode != 0:
                raise _OpencodeCliFailure("NONZERO_EXIT")
            try:
                payload, usage = self._parse_output_with_usage(
                    collected.decode("utf-8"),
                )
            except (UnicodeDecodeError, _OpencodeCliFailure):
                raise
            except Exception as exc:
                raise _OpencodeCliFailure("INVALID_JSON") from exc
            self._record_usage(usage)
            return payload
        finally:
            if not cleanup_done:
                cleanup(terminate=proc.poll() is None)

    def _run_prompt(
        self,
        prompt: str,
        *,
        image_path: str | Path | None = None,
    ) -> Any:
        self.last_usage = {}
        self._last_run_timed_out = False
        command = self._resolve_command()
        command.extend(["run", "--format", "json"])
        if self.model:
            command.extend(["--model", self.model])
        if image_path is not None:
            image = Path(image_path)
            if not image.is_file():
                raise _OpencodeCliFailure("IMAGE_FILE_UNAVAILABLE")
            command.extend(["--file", str(image)])
        self.usage_calls += 1
        # Existing tests and integrations often patch subprocess.run to supply a CLI
        # response. Keep that established seam while production uses Popen streaming.
        if subprocess.run is not _ORIGINAL_SUBPROCESS_RUN:
            return self._run_prompt_legacy(command, prompt)
        return self._run_prompt_streaming(command, prompt)

    @staticmethod
    def _abstain_conditions(
        task_profile: Mapping[str, Any],
        reason: str,
    ) -> list[SemanticConditionAttribution]:
        slots = task_profile.get("condition_slots", [])
        results = []
        for slot in slots if isinstance(slots, list) else []:
            if isinstance(slot, Mapping) and isinstance(slot.get("slot_name"), str):
                inheritance = str(slot.get("inheritance_scope", "paper")).upper()
                scope = inheritance if inheritance in _SCOPES else "PAPER"
                results.append(SemanticConditionAttribution.abstain(
                    slot["slot_name"], reason=reason, details=(reason,), scope=scope,
                ))
        return results

    def assess_figure(
        self,
        task_profile: Mapping[str, Any],
        caption: str,
        ocr_text: str,
        image_bytes: bytes | None = None,
        image_mime_type: str = "image/png",
        image_path: str | Path | None = None,
    ) -> SemanticFigureAssessment:
        self.last_usage = {}
        try:
            prompt = build_figure_assessment_prompt(task_profile, caption, ocr_text)
            if image_path is not None:
                payload = self._run_prompt(prompt, image_path=image_path)
            elif image_bytes is not None:
                suffix = mimetypes.guess_extension(image_mime_type) or ".img"
                with tempfile.TemporaryDirectory(prefix="sfd-opencode-") as temp_dir:
                    temporary_image = Path(temp_dir) / ("figure" + suffix)
                    temporary_image.write_bytes(image_bytes)
                    payload = self._run_prompt(prompt, image_path=temporary_image)
            else:
                payload = self._run_prompt(prompt)
            return SemanticFigureAssessment.from_dict(payload)
        except Exception as exc:
            code = exc.code if isinstance(exc, _OpencodeCliFailure) else type(exc).__name__
            _LOGGER.warning(
                "OpenCode CLI figure request failed; returning ABSTAIN (%s)", code,
            )
            return SemanticFigureAssessment.abstain(
                "OPENCODE_CLI_FAILURE", "Semantic assessment unavailable",
            )

    def read_panel_semantics(
        self,
        panel_image_path: str | Path,
        series_visual_summary: Any,
    ) -> dict[str, Any] | None:
        """Read one Panel image once; failures preserve deterministic CV output."""
        self.last_usage = {}
        self.last_panel_error_type = None
        self.last_panel_error_status = None
        self.last_panel_error_detail = None
        try:
            prompt = build_panel_semantics_prompt(series_visual_summary)
            payload = self._run_prompt(prompt, image_path=panel_image_path)
            if self._last_run_timed_out:
                raise _OpencodeCliFailure("TIMEOUT_EXPIRED")
            try:
                return parse_panel_semantics_payload(payload)
            except (TypeError, ValueError) as exc:
                self.last_panel_error_status = "INVALID_RESPONSE"
                self.last_panel_error_type = type(exc).__name__
                raise
        except Exception as exc:
            code = exc.code if isinstance(exc, _OpencodeCliFailure) else type(exc).__name__
            if self.last_panel_error_status is None:
                self.last_panel_error_status = "FAILED"
                self.last_panel_error_type = (
                    "TimeoutError" if code == "TIMEOUT_EXPIRED" else type(exc).__name__
                )
            _LOGGER.warning(
                "OpenCode CLI Panel request failed; preserving deterministic output (%s)",
                code,
            )
            return None

    def attribute_conditions(
        self,
        task_profile: Mapping[str, Any],
        context_blocks: Any,
    ) -> list[SemanticConditionAttribution]:
        self.last_usage = {}
        try:
            cli_context = _compact_opencode_context(
                context_blocks, paper_limit=3000,
            )
            prompt = _build_opencode_condition_prompt(task_profile, cli_context)
            try:
                payload = self._run_prompt(prompt)
            except _OpencodeCliFailure as exc:
                if exc.code != "TIMEOUT_EXPIRED":
                    raise
                retry_context = _compact_opencode_context(
                    context_blocks,
                    paper_limit=1200,
                    allowed_scopes={"SERIES", "PANEL", "FIGURE", "PAPER"},
                )
                retry_prompt = _build_opencode_condition_prompt(
                    task_profile, retry_context,
                )
                # Exactly one timeout-only degradation retry; all other failures stay closed.
                payload = self._run_prompt(retry_prompt)

            forbidden = _contains_forbidden_output_key(payload)
            if forbidden:
                raise ValueError("numeric payload field is forbidden")
            if not isinstance(payload, Mapping) or not isinstance(
                payload.get("attributions"), list
            ):
                raise ValueError("provider response must contain an attributions array")
            parsed: list[SemanticConditionAttribution] = []
            for item in payload["attributions"]:
                try:
                    parsed.append(SemanticConditionAttribution.from_dict(item))
                except (TypeError, ValueError):
                    slot_name = item.get("slot_name", "") if isinstance(item, Mapping) else ""
                    parsed.append(SemanticConditionAttribution.abstain(
                        slot_name if isinstance(slot_name, str) else "",
                        details=("INVALID_PROVIDER_SCHEMA",),
                    ))
            # Always verify against the complete original evidence, never the CLI-truncated view.
            return verify_semantic_evidence(parsed, task_profile, context_blocks)
        except Exception as exc:
            code = exc.code if isinstance(exc, _OpencodeCliFailure) else type(exc).__name__
            _LOGGER.warning(
                "OpenCode CLI condition request failed; returning ABSTAIN (%s)", code,
            )
            return self._abstain_conditions(task_profile, "OPENCODE_CLI_FAILURE")


def get_default_semantic_provider() -> SemanticProvider:
    """Return the safe default; remote providers must always be opted into explicitly."""
    return NullSemanticProvider()
