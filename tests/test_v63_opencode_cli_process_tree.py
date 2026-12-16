from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from scientific_figure_data import semantic_provider


_CONTEXT = [{"scope": "PAPER", "text": "The setting was 25 units."}]


def _profile() -> dict[str, Any]:
    return {
        "profile_id": "generic-profile",
        "version": "1",
        "description": "Generic reported experimental conditions",
        "condition_slots": [
            {
                "slot_name": "reported_setting",
                "description": "A reported numeric setting",
                "value_type": "number",
                "allowed_units": ["units"],
                "inheritance_scope": "PAPER",
            }
        ],
    }


def _attribution() -> dict[str, Any]:
    return {
        "slot_name": "reported_setting",
        "value": 25,
        "unit": "units",
        "scope": "PAPER",
        "evidence_quote": "The setting was 25 units.",
        "status": "REPORTED",
        "confidence": 0.98,
    }


def _command_for_script(script: str) -> list[str]:
    return [sys.executable, "-c", script]


def _pid_is_running(pid: int) -> bool:
    if os.name == "nt":
        try:
            result = subprocess.run(
                [
                    "tasklist", "/FI", f"PID eq {pid}",
                    "/FO", "CSV", "/NH",
                ],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return True
        return str(pid) in result.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.exists():
        try:
            return stat_path.read_text(encoding="utf-8").split()[2] != "Z"
        except (OSError, IndexError):
            return False
    return True


def test_timeout_salvages_complete_ndjson_payload_without_retry(monkeypatch):
    payload = {
        "attributions": [_attribution()],
        "usage": {
            "input": 41,
            "output": 13,
            "reasoning": 7,
            "cache_read": 5,
            "cost": 0.004,
        },
    }
    output = json.dumps(payload, ensure_ascii=False) + "\n"
    script = (
        "import sys, time\n"
        f"sys.stdout.write({output!r})\n"
        "sys.stdout.flush()\n"
        "time.sleep(30)\n"
    )
    provider = semantic_provider.OpencodeCliSemanticProvider(timeout_s=0.75)
    monkeypatch.setattr(
        provider, "_resolve_command", lambda: _command_for_script(script),
    )

    result = provider.attribute_conditions(_profile(), _CONTEXT)

    assert len(result) == 1
    assert result[0].status == "REPORTED"
    assert result[0].value == 25
    assert result[0].evidence_quote == "The setting was 25 units."
    assert provider.usage_calls == 1
    assert provider.last_usage == {
        "input": 41,
        "output": 13,
        "reasoning": 7,
        "cache_read": 5,
        "cost": 0.004,
    }
    assert provider.usage_totals == provider.last_usage
    assert "calls" not in provider.usage_totals


def test_step_finish_streaming_stops_hung_process_tree_under_three_seconds(
    monkeypatch,
    tmp_path: Path,
):
    pid_file = tmp_path / "grandchild.pid"
    text_event = {
        "type": "text",
        "part": {"text": json.dumps({"attributions": [_attribution()]})},
    }
    finish_event = {
        "type": "step_finish",
        "part": {
            "tokens": {"input": 29, "output": 11, "reasoning": 3},
            "cost": 0.002,
        },
    }
    output = "\n".join(
        json.dumps(event, ensure_ascii=False)
        for event in (text_event, finish_event)
    ) + "\n"
    script = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "child = subprocess.Popen("
        "[sys.executable, '-c', 'import time; time.sleep(30)'], "
        "stdout=sys.stdout, stderr=sys.stderr)\n"
        f"Path({str(pid_file)!r}).write_text(str(child.pid), encoding='utf-8')\n"
        f"sys.stdout.write({output!r})\n"
        "sys.stdout.flush()\n"
        "time.sleep(30)\n"
    )
    provider = semantic_provider.OpencodeCliSemanticProvider(timeout_s=5)
    monkeypatch.setattr(
        provider, "_resolve_command", lambda: _command_for_script(script),
    )

    started = time.monotonic()
    result = provider.attribute_conditions(_profile(), _CONTEXT)
    elapsed = time.monotonic() - started

    assert elapsed < 3
    assert len(result) == 1
    assert result[0].status == "REPORTED"
    assert provider.usage_calls == 1
    assert provider.last_usage == {
        "input": 29,
        "output": 11,
        "reasoning": 3,
        "cost": 0.002,
    }
    assert pid_file.is_file()
    grandchild_pid = int(pid_file.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 1
    while _pid_is_running(grandchild_pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _pid_is_running(grandchild_pid)


def test_timeout_with_partial_stdout_records_usage_and_retries_once(monkeypatch):
    partial_event = {
        "type": "step_finish",
        "part": {
            "tokens": {"input": 3, "output": 2},
            "cost": 0.001,
        },
    }
    output = json.dumps(partial_event) + "\n"
    script = (
        "import sys, time\n"
        f"sys.stdout.write({output!r})\n"
        "sys.stdout.flush()\n"
        "time.sleep(30)\n"
    )
    provider = semantic_provider.OpencodeCliSemanticProvider(timeout_s=0.75)
    monkeypatch.setattr(
        provider, "_resolve_command", lambda: _command_for_script(script),
    )

    result = provider.attribute_conditions(_profile(), _CONTEXT)

    assert len(result) == 1
    assert result[0].status == "ABSTAIN"
    assert result[0].verification_reason == "OPENCODE_CLI_FAILURE"
    assert provider.usage_calls == 2
    assert provider.last_usage == {
        "input": 3,
        "output": 2,
        "cost": 0.001,
    }
    assert provider.usage_totals["input"] == 6
    assert provider.usage_totals["output"] == 4
    assert provider.usage_totals["cost"] == 0.002
    assert "calls" not in provider.usage_totals
