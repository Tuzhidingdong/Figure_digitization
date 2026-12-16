from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from typing import Any

import pytest

from scientific_figure_data import semantic_provider


PAPER_INITIAL_LIMIT = 3000
PAPER_RETRY_LIMIT = 1200


def _profile() -> dict[str, Any]:
    return {
        "profile_id": "generic-conditions",
        "version": "1",
        "description": "Generic reported experimental conditions",
        "condition_slots": [
            {
                "slot_name": "measurement_temperature",
                "description": "Reported measurement temperature",
                "value_type": "number",
                "allowed_units": ["°C"],
                "inheritance_scope": "PAPER",
                "extraction_regexes": [r"Temperature was\s+25"],
                "unit_patterns": [r"°C"],
                "explicit_absent_patterns": [r"not reported"],
            }
        ],
    }


def _contexts() -> list[dict[str, str]]:
    return [
        {"scope": "PAPER", "text": "Paper note " + ("irrelevant paper text " * 500)},
        {"scope": "FIGURE", "text": "Figure-level context remains complete."},
        {"scope": "PANEL", "text": "Panel-level context remains complete."},
        {"scope": "SERIES", "text": "Temperature was 25 °C."},
        {"scope": "UNRELATED", "text": "This unrelated context must be removed on retry."},
    ]


def _context_payload(prompt: str) -> Any:
    marker = "CONTEXT_BLOCKS:\n"
    start = prompt.index(marker) + len(marker)
    end = prompt.index("\n\nRequired compact JSON:", start)
    return json.loads(prompt[start:end])


def _scoped_texts(value: Any, inherited_scope: str | None = None) -> list[tuple[str | None, str]]:
    found: list[tuple[str | None, str]] = []
    if isinstance(value, Mapping):
        raw_scope = value.get("scope", value.get("level"))
        scope = str(raw_scope).upper() if raw_scope is not None else inherited_scope
        for key, child in value.items():
            if key in {"scope", "level"}:
                continue
            child_scope = str(key).upper() if str(key).upper() in {
                "PAPER", "FIGURE", "PANEL", "SERIES"
            } else scope
            if isinstance(child, str) and str(key).casefold() in {
                "text", "content", "body", "caption", "ocr_text"
            }:
                found.append((child_scope, child))
            else:
                found.extend(_scoped_texts(child, child_scope))
    elif isinstance(value, (list, tuple)):
        for child in value:
            found.extend(_scoped_texts(child, inherited_scope))
    elif isinstance(value, str):
        found.append((inherited_scope, value))
    return found


def _ndjson_success(attribution: dict[str, Any]) -> bytes:
    assistant = {
        "type": "text",
        "part": {"text": json.dumps({"attributions": [attribution]}, separators=(",", ":"))},
    }
    usage = {
        "type": "step_finish",
        "part": {
            "tokens": {"input": 41, "output": 13, "reasoning": 7},
            "cost": 0.004,
        },
    }
    return (
        json.dumps(assistant, separators=(",", ":"))
        + "\n"
        + json.dumps(usage, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _valid_attribution() -> dict[str, Any]:
    return {
        "slot_name": "measurement_temperature",
        "value": 25,
        "unit": "°C",
        "scope": "SERIES",
        "evidence_quote": "Temperature was 25 °C.",
        "status": "REPORTED",
        "confidence": 0.98,
    }


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> semantic_provider.OpencodeCliSemanticProvider:
    monkeypatch.setattr(semantic_provider.shutil, "which", lambda _name: "/usr/bin/opencode")
    return semantic_provider.OpencodeCliSemanticProvider(executable="opencode", timeout_s=0.01)


def test_condition_prompt_drops_regex_arrays_and_caps_paper_payload(
    provider: semantic_provider.OpencodeCliSemanticProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        captured.append(kwargs["input"].decode("utf-8"))
        return subprocess.CompletedProcess(
            command, 0, stdout=_ndjson_success(_valid_attribution()), stderr=b"",
        )

    monkeypatch.setattr(semantic_provider.subprocess, "run", fake_run)
    results = provider.attribute_conditions(_profile(), _contexts())

    assert len(results) == 1
    assert results[0].status == "REPORTED"
    assert len(captured) == 1
    prompt = captured[0]
    assert "extraction_regexes" not in prompt
    assert "unit_patterns" not in prompt
    assert r"Temperature was\s+25" not in prompt
    assert '"allowed_units":["°C"]' in prompt

    profile_start = prompt.index("TASK_PROFILE:\n") + len("TASK_PROFILE:\n")
    profile_end = prompt.index("\n\nCONTEXT_BLOCKS:", profile_start)
    serialized_profile = json.loads(prompt[profile_start:profile_end])
    slot = serialized_profile["condition_slots"][0]
    assert set(slot) == {
        "slot_name", "description", "allowed_units", "inheritance_scope",
    }

    paper_texts = [
        text for scope, text in _scoped_texts(_context_payload(prompt))
        if scope == "PAPER"
    ]
    assert paper_texts
    assert all(len(text) <= PAPER_INITIAL_LIMIT for text in paper_texts)
    assert "  " not in paper_texts[0]


def test_timeout_retries_once_with_degraded_context_and_accumulates_usage(
    provider: semantic_provider.OpencodeCliSemanticProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []
    partial_usage = json.dumps({
        "type": "step_finish",
        "part": {"tokens": {"input": 3, "output": 2}, "cost": 0.001},
    }).encode("utf-8")

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        captured.append(kwargs["input"].decode("utf-8"))
        if len(captured) == 1:
            raise subprocess.TimeoutExpired(
                command, timeout=kwargs["timeout"], output=partial_usage,
            )
        return subprocess.CompletedProcess(
            command, 0, stdout=_ndjson_success(_valid_attribution()), stderr=b"",
        )

    monkeypatch.setattr(semantic_provider.subprocess, "run", fake_run)
    results = provider.attribute_conditions(_profile(), _contexts())

    assert len(captured) == 2
    assert len(results) == 1
    assert results[0].status == "REPORTED"
    assert results[0].value == 25
    assert results[0].evidence_quote == "Temperature was 25 °C."
    first_texts = _scoped_texts(_context_payload(captured[0]))
    retry_texts = _scoped_texts(_context_payload(captured[1]))

    assert sum(len(text) for scope, text in retry_texts if scope == "PAPER") <= PAPER_RETRY_LIMIT
    assert {scope for scope, _ in retry_texts} == {
        "PAPER", "FIGURE", "PANEL", "SERIES",
    }
    assert "This unrelated context must be removed on retry." not in captured[1]
    assert len(captured[1]) < len(captured[0])
    assert {scope for scope, _ in first_texts} == {
        "PAPER", "FIGURE", "PANEL", "SERIES", "UNRELATED",
    }

    assert provider.usage_calls == 2
    assert "calls" not in provider.usage_totals
    assert provider.usage_totals["input"] == 44
    assert provider.usage_totals["output"] == 15
    assert provider.usage_totals["reasoning"] == 7
    assert provider.usage_totals["cost"] == pytest.approx(0.005)


def test_two_timeouts_fail_closed_without_a_third_attempt(
    provider: semantic_provider.OpencodeCliSemanticProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def always_timeout(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(kwargs["input"].decode("utf-8"))
        raise subprocess.TimeoutExpired(command, timeout=kwargs["timeout"])

    monkeypatch.setattr(semantic_provider.subprocess, "run", always_timeout)
    results = provider.attribute_conditions(_profile(), _contexts())

    assert len(calls) == 2
    assert provider.usage_calls == 2
    assert "calls" not in provider.usage_totals
    assert len(results) == 1
    assert results[0].status == "ABSTAIN"
    assert results[0].verification_reason == "OPENCODE_CLI_FAILURE"
