from __future__ import annotations
import base64
import io
import json
import logging
import subprocess
import urllib.error
from pathlib import Path
import pytest
from scientific_figure_data.semantic_provider import NullSemanticProvider, OpenAICompatibleSemanticProvider, OpencodeCliSemanticProvider, SemanticConditionAttribution, SemanticFigureAssessment, SemanticProviderConfig, build_condition_attribution_prompt, build_figure_assessment_prompt, verify_semantic_evidence

def _profile(quantity: str='stress', unit: str='MPa') -> dict:
    return {'profile_id': 'anonymous-measurement', 'version': '1', 'description': f'Find charts whose target quantity is {quantity}.', 'target_selection': {'caption_include_patterns': [quantity], 'expected_units': [unit], 'x_axis_patterns': ['strain'], 'y_axis_patterns': [quantity]}, 'chart_morphology': {'continuous_line': True, 'marker_line': True, 'scatter': True, 'dual_y_allowed': False}, 'condition_slots': [{'slot_name': 'test_temperature', 'value_type': 'number', 'unit_patterns': ['°C'], 'extraction_regexes': ['\\d+(?:\\.\\d+)?\\s*°C'], 'inheritance_scope': 'paper', 'required': False, 'explicit_absent_patterns': ['temperature\\s+(?:was\\s+)?not reported']}]}

def _figure_payload() -> dict:
    axis = {'quantity': 'strain', 'unit': '%', 'evidence_quote': 'Strain (%)', 'confidence': 0.98}
    return {'status': 'ASSESSED', 'matches_target': True, 'confidence': 0.95, 'reason_code': 'TARGET_AXIS_MATCH', 'reason': 'The axis labels satisfy the supplied profile.', 'x_axis': axis, 'y_axis': {'quantity': 'stress', 'unit': 'MPa', 'evidence_quote': 'Stress (MPa)', 'confidence': 0.99}, 'panels': [{'label': 'a', 'matches_target': True, 'reason_code': 'MATCH', 'reason': 'Both requested axes are present.', 'confidence': 0.96, 'x_axis': axis, 'y_axis': {'quantity': 'stress', 'unit': 'MPa', 'confidence': 0.99}}, {'label': 'b', 'matches_target': False, 'reason_code': 'WRONG_TARGET', 'reason': 'The panel uses another quantity.', 'confidence': 0.91, 'x_axis': {}, 'y_axis': {}}]}

def _response(content: str) -> io.BytesIO:
    return io.BytesIO(json.dumps({'choices': [{'message': {'content': content}}]}).encode())


def _panel_payload() -> dict:
    return {
        "legend_entries": [{
            "label": "Sample A",
            "color_description": "blue",
            "marker_or_style": "solid line",
            "entry_kind": "SERIES_IDENTITY",
            "matched_series_index": 0,
        }],
        "axes": {
            "x_title": "Time",
            "x_unit": "s",
            "left_y_title": "Capacity",
            "left_y_unit": "mAh g-1",
            "right_y_title": None,
            "right_y_unit": None,
        },
        "inline_conditions": [],
    }

def _provider(**kwargs) -> OpenAICompatibleSemanticProvider:
    return OpenAICompatibleSemanticProvider(base_url='http://localhost:11434/v1', model='local-test-model', timeout_s=0.01, max_retries=0, **kwargs)

def test_prompts_are_profile_driven_for_unrelated_anonymous_profiles():
    stress = _profile('stress', 'MPa')
    absorption = _profile('absorbance', 'a.u.')
    stress_prompt = build_figure_assessment_prompt(stress, 'Stress versus strain', 'Stress (MPa)')
    absorption_prompt = build_figure_assessment_prompt(absorption, 'Absorbance spectrum', 'Absorbance (a.u.); Wavelength (nm)')
    condition_prompt = build_condition_attribution_prompt(absorption, [{'scope': 'PAPER', 'text': 'The temperature was 25 °C.'}])
    assert '"profile_id": "anonymous-measurement"' in stress_prompt
    assert '"expected_units": [\n      "a.u."' in absorption_prompt
    assert 'absorbance' in absorption_prompt
    assert 'stress' not in absorption_prompt
    assert '"slot_name": "test_temperature"' in condition_prompt
    assert '25 °C' in condition_prompt

def test_null_provider_is_offline_and_abstains_for_all_slots():
    provider = NullSemanticProvider()
    profile = _profile()
    figure = provider.assess_figure(profile, 'caption', 'OCR text', image_bytes=b'unused')
    conditions = provider.attribute_conditions(profile, 'No context')
    assert figure.status == 'ABSTAIN'
    assert figure.matches_target is None
    assert len(conditions) == 1
    assert conditions[0].status == 'ABSTAIN'
    assert conditions[0].verification_reason == 'NULL_PROVIDER'

def test_openai_compatible_provider_parses_figure_json(monkeypatch):
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', lambda request, timeout: _response(json.dumps(_figure_payload())))
    result = _provider().assess_figure(_profile(), 'Stress versus strain', 'Stress (MPa)')
    assert result.status == 'ASSESSED'
    assert result.matches_target is True
    assert [panel.label for panel in result.panels] == ['a', 'b']
    assert result.panels[1].matches_target is False
    assert result.panels[1].reason_code == 'WRONG_TARGET'

def test_openai_compatible_provider_wraps_image_as_base64(monkeypatch):
    captured: dict = {}

    def fake_urlopen(request, timeout):
        captured['payload'] = json.loads(request.data.decode('utf-8'))
        captured['timeout'] = timeout
        return _response(json.dumps(_figure_payload()))
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', fake_urlopen)
    result = _provider().assess_figure(_profile(), 'Stress versus strain', 'Stress (MPa)', image_bytes=b'fake-image-bytes', image_mime_type='image/png')
    content = captured['payload']['messages'][0]['content']
    image_url = content[1]['image_url']['url']
    encoded = image_url.split(',', 1)[1]
    assert base64.b64decode(encoded) == b'fake-image-bytes'
    assert captured['payload']['response_format'] == {'type': 'json_object'}
    assert captured['timeout'] == pytest.approx(0.01)
    assert result.status == 'ASSESSED'

def test_provider_http_500_timeout_and_invalid_json_fail_closed(monkeypatch, caplog):
    provider = _provider()

    def http_500(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 500, 'server error', hdrs=None, fp=io.BytesIO(b'secret'))
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', http_500)
    with caplog.at_level(logging.WARNING):
        assert provider.assess_figure(_profile(), '', '').status == 'ABSTAIN'
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', lambda request, timeout: (_ for _ in ()).throw(TimeoutError('secret timeout')))
    assert provider.assess_figure(_profile(), '', '').status == 'ABSTAIN'
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', lambda request, timeout: _response('not valid JSON'))
    assert provider.assess_figure(_profile(), '', '').status == 'ABSTAIN'
    assert 'secret' not in caplog.text

def test_condition_attribution_requires_verbatim_quote_value_unit_and_slot_scope():
    profile = _profile()
    profile['condition_slots'][0]['inheritance_scope'] = 'panel'
    context = [{'scope': 'PANEL', 'text': 'The sample temperature was 25 °C during testing.'}]
    valid = SemanticConditionAttribution(slot_name='test_temperature', value=25, unit='°C', scope='PANEL', evidence_quote='The sample temperature was 25 °C during testing.', status='REPORTED', confidence=0.9)
    hallucinated_quote = SemanticConditionAttribution(slot_name='test_temperature', value=25, unit='°C', scope='PANEL', evidence_quote='The sample temperature was 35 °C during testing.', status='REPORTED', confidence=0.9)
    wrong_unit = SemanticConditionAttribution(slot_name='test_temperature', value=25, unit='K', scope='PANEL', evidence_quote='The sample temperature was 25 °C during testing.', status='REPORTED', confidence=0.9)
    wrong_scope = SemanticConditionAttribution(slot_name='test_temperature', value=25, unit='°C', scope='FIGURE', evidence_quote='The sample temperature was 25 °C during testing.', status='REPORTED', confidence=0.9)
    result = verify_semantic_evidence([valid, hallucinated_quote, wrong_unit, wrong_scope], profile, context)
    assert result[0].status == 'REPORTED'
    assert [item.status for item in result[1:]] == ['ABSTAIN', 'ABSTAIN', 'ABSTAIN']
    assert all((item.verification_reason == 'VERIFICATION_FAILED' for item in result[1:]))
    assert result[1].verification_details == ('EVIDENCE_QUOTE_NOT_FOUND',)

def test_explicit_absence_must_match_profile_absence_expression():
    profile = _profile()
    good = SemanticConditionAttribution(slot_name='test_temperature', value=None, unit=None, scope='PAPER', evidence_quote='The test temperature was not reported.', status='EXPLICIT_ABSENT', confidence=0.8)
    bad = SemanticConditionAttribution(slot_name='test_temperature', value=None, unit=None, scope='PAPER', evidence_quote='The test temperature was 25 °C.', status='EXPLICIT_ABSENT', confidence=0.8)
    result = verify_semantic_evidence([good, bad], profile, 'The test temperature was not reported. The test temperature was 25 °C.')
    assert result[0].status == 'EXPLICIT_ABSENT'
    assert result[1].status == 'ABSTAIN'

def test_forged_coordinates_are_rejected_in_all_schema_paths():
    with pytest.raises(ValueError, match='numeric payload field'):
        SemanticFigureAssessment.from_dict({**_figure_payload(), 'panels': [{'label': 'a', 'points': [[1, 2]]}]})
    with pytest.raises(ValueError, match='numeric payload field'):
        SemanticConditionAttribution.from_dict({'slot_name': 'test_temperature', 'value': 25, 'unit': '°C', 'scope': 'PAPER', 'evidence_quote': '25 °C', 'status': 'REPORTED', 'series_values': [1, 2]})
    result = verify_semantic_evidence([{'slot_name': 'test_temperature', 'value': 25, 'unit': '°C', 'scope': 'PAPER', 'evidence_quote': '25 °C', 'status': 'REPORTED', 'xy': [[0, 1]]}], _profile(), '25 °C')
    assert result[0].status == 'ABSTAIN'
    assert 'FORBIDDEN_NUMERIC_PAYLOAD' in result[0].verification_details[0]

def test_provider_condition_response_is_verified_before_return(monkeypatch):
    context = [{'scope': 'PAPER', 'text': 'The sample temperature was 25 °C.'}]
    payload = {'attributions': [{'slot_name': 'test_temperature', 'value': 25, 'unit': '°C', 'scope': 'PAPER', 'evidence_quote': 'The sample temperature was 25 °C.', 'status': 'REPORTED', 'confidence': 0.9}]}
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', lambda request, timeout: _response(json.dumps(payload)))
    result = _provider().attribute_conditions(_profile(), context)
    assert result[0].status == 'REPORTED'

def test_provider_secret_is_never_written_to_logs(monkeypatch, caplog):
    secret = 'test-key-do-not-log'
    provider = OpenAICompatibleSemanticProvider(base_url='http://localhost:11434/v1', api_key=secret, model='local-test-model', timeout_s=0.01, max_retries=0)

    def fail(request, timeout):
        assert request.get_header('Authorization') == f'Bearer {secret}'
        raise urllib.error.HTTPError(request.full_url, 401, secret, hdrs=None, fp=io.BytesIO(b'private'))
    monkeypatch.setattr('scientific_figure_data.semantic_provider.urllib.request.urlopen', fail)
    with caplog.at_level(logging.WARNING):
        result = provider.assess_figure(_profile(), '', '')
    assert result.status == 'ABSTAIN'
    assert secret not in caplog.text
    assert 'private' not in caplog.text

def test_environment_config_and_no_endpoint_are_safe(monkeypatch):
    monkeypatch.setenv('SFD_SEMANTIC_BASE_URL', 'http://127.0.0.1:9999/v1')
    monkeypatch.setenv('SFD_SEMANTIC_MODEL', 'env-model')
    monkeypatch.setenv('SFD_SEMANTIC_TIMEOUT_S', '2.5')
    monkeypatch.setenv('SFD_SEMANTIC_MAX_RETRIES', '2')
    config = SemanticProviderConfig.from_env()
    assert config.base_url == 'http://127.0.0.1:9999/v1'
    provider = OpenAICompatibleSemanticProvider()
    assert provider.model == 'env-model'
    assert provider.timeout_s == 2.5
    monkeypatch.delenv('SFD_SEMANTIC_BASE_URL')
    monkeypatch.delenv('OPENAI_BASE_URL', raising=False)
    no_endpoint = OpenAICompatibleSemanticProvider(model='env-model')
    assert no_endpoint.assess_figure(_profile(), '', '').status == 'ABSTAIN'



def test_openai_compatible_panel_reader_posts_local_image_without_api_key(
    monkeypatch, tmp_path: Path,
):
    monkeypatch.delenv("SFD_SEMANTIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"local-panel-png-bytes")
    captured = {}

    provider = OpenAICompatibleSemanticProvider(
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5vl:3b",
        timeout_s=0.5,
        max_retries=0,
    )

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _response(json.dumps(_panel_payload()))

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.urllib.request.urlopen",
        fake_urlopen,
    )
    result = provider.read_panel_semantics(
        image_path,
        [{"series_index": 0, "color_rgb": [20, 80, 220]}],
    )

    assert result is not None
    assert result["legend_entries"][0]["matched_series_index"] == 0
    assert provider.last_panel_error_status is None
    assert provider.last_panel_error_type is None
    assert captured["request"].get_header("Authorization") is None
    assert captured["payload"]["model"] == "qwen2.5vl:3b"
    content = captured["payload"]["messages"][0]["content"]
    image_url = content[1]["image_url"]["url"]
    assert image_url.startswith("data:image/png;base64,")
    assert base64.b64decode(image_url.split(",", 1)[1]) == b"local-panel-png-bytes"
    assert captured["timeout"] == pytest.approx(0.5)


def test_openai_compatible_panel_reader_accepts_markdown_json_fence(
    monkeypatch, tmp_path: Path,
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"png")
    content = chr(96) * 3 + "json\n" + json.dumps(_panel_payload()) + "\n" + chr(96) * 3
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.urllib.request.urlopen",
        lambda request, timeout: _response(content),
    )

    provider = _provider()
    result = provider.read_panel_semantics(image_path, [{"series_index": 0}])

    assert result is not None
    assert result["axes"]["left_y_unit"] == "mAh g-1"
    assert provider.last_panel_error_status is None


def test_openai_compatible_panel_reader_rejects_numeric_coordinate_keys(
    monkeypatch, tmp_path: Path,
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"png")
    payload = _panel_payload()
    payload["coordinates"] = [[0, 1], [1, 2]]
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.urllib.request.urlopen",
        lambda request, timeout: _response(json.dumps(payload)),
    )

    provider = _provider()
    assert provider.read_panel_semantics(image_path, [{"series_index": 0}]) is None
    assert provider.last_panel_error_status == "INVALID_RESPONSE"
    assert provider.last_panel_error_type == "ValueError"


def test_openai_compatible_panel_reader_times_out_fail_closed(
    monkeypatch, tmp_path: Path,
):
    image_path = tmp_path / "panel.png"
    image_path.write_bytes(b"png")

    def timeout(request, timeout):
        raise TimeoutError("offline mock timeout")

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.urllib.request.urlopen",
        timeout,
    )
    provider = _provider()

    assert provider.read_panel_semantics(image_path, [{"series_index": 0}]) is None
    assert provider.last_panel_error_status == "FAILED"
    assert provider.last_panel_error_type == "TimeoutError"


def _condition_payload() -> dict:
    return {
        "attributions": [{
            "slot_name": "test_temperature",
            "value": 25,
            "unit": "°C",
            "scope": "PAPER",
            "evidence_quote": "The sample temperature was 25 °C.",
            "status": "REPORTED",
            "confidence": 0.9,
        }]
    }


def _cli_result(stdout: str, returncode: int = 0):
    return subprocess.CompletedProcess(
        args=["opencode"], returncode=returncode,
        stdout=stdout.encode("utf-8"), stderr=b"",
    )


def test_opencode_cli_assessment_uses_file_argument_and_utf8_stdin(
    monkeypatch, tmp_path: Path,
):
    image = tmp_path / "figure.png"
    image.write_bytes(b"figure bytes")
    captured = {}

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured.update(kwargs)
        return _cli_result(json.dumps(_figure_payload()))

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run", fake_run,
    )
    provider = OpencodeCliSemanticProvider(model="local-cli-model", timeout_s=4.5)
    result = provider.assess_figure(
        _profile(), "Stress versus strain", "Stress (MPa)", image_path=image,
    )

    assert result.status == "ASSESSED"
    assert captured["command"][:4] == [
        "/usr/bin/opencode", "run", "--format", "json",
    ]
    assert "--model" in captured["command"]
    assert captured["command"][captured["command"].index("--model") + 1] == "local-cli-model"
    assert "--file" in captured["command"]
    assert captured["command"][captured["command"].index("--file") + 1] == str(image)
    assert "--auto" not in captured["command"]
    assert captured["input"].decode("utf-8") == build_figure_assessment_prompt(
        _profile(), "Stress versus strain", "Stress (MPa)",
    )
    assert captured["timeout"] == pytest.approx(4.5)
    assert captured["stdout"] == subprocess.PIPE
    assert captured["stderr"] == subprocess.PIPE


@pytest.mark.parametrize("output_kind", ["single-json", "ndjson", "markdown-json"])
def test_opencode_cli_condition_output_formats_are_verified(
    monkeypatch, output_kind,
):
    payload_text = json.dumps(_condition_payload(), ensure_ascii=False)
    if output_kind == "single-json":
        stdout = payload_text
    elif output_kind == "ndjson":
        split = len(payload_text) // 2
        stdout = "\n".join([
            json.dumps({"type": "text", "part": {"text": payload_text[:split]}}),
            json.dumps({"type": "text", "part": {"text": payload_text[split:]}}),
            json.dumps({"type": "step_finish", "part": {"reason": "stop"}}),
        ])
    else:
        stdout = json.dumps({
            "type": "text",
            "part": {"text": f"{chr(96) * 3}json\n{payload_text}\n{chr(96) * 3}"},
        })

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(stdout),
    )
    context = "The sample temperature was 25 °C."
    result = OpencodeCliSemanticProvider().attribute_conditions(
        _profile(), context,
    )
    assert result[0].status == "REPORTED"
    assert result[0].value == 25
    assert result[0].evidence_quote == context


def test_opencode_cli_rejects_fabricated_numeric_fields_and_evidence(monkeypatch):
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )
    figure_payload = {
        **_figure_payload(),
        "panels": [{
            "label": "a", "matches_target": True, "reason_code": "MATCH",
            "reason": "A matching panel.", "confidence": 0.9,
            "points": [[0, 1]],
        }],
    }
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(json.dumps(figure_payload)),
    )
    figure_result = OpencodeCliSemanticProvider().assess_figure(
        _profile(), "Stress", "Stress (MPa)",
    )
    assert figure_result.status == "ABSTAIN"

    output = json.dumps({
        "attributions": [{
            **_condition_payload()["attributions"][0],
            "xy": [[0, 1]],
        }]
    })
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(output),
    )
    result = OpencodeCliSemanticProvider().attribute_conditions(
        _profile(), "The sample temperature was 25 °C.",
    )
    assert result[0].status == "ABSTAIN"

    hallucinated = _condition_payload()
    hallucinated["attributions"][0]["evidence_quote"] = (
        "The sample temperature was 35 °C."
    )
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(json.dumps(hallucinated)),
    )
    result = OpencodeCliSemanticProvider().attribute_conditions(
        _profile(), "The sample temperature was 25 °C.",
    )
    assert result[0].status == "ABSTAIN"
    assert result[0].verification_reason == "VERIFICATION_FAILED"


@pytest.mark.parametrize("failure", ["missing", "timeout", "nonzero", "invalid-json"])
def test_opencode_cli_failures_are_safely_abstained(
    monkeypatch, caplog, failure,
):
    which = "scientific_figure_data.semantic_provider.shutil.which"
    run = "scientific_figure_data.semantic_provider.subprocess.run"
    if failure == "missing":
        monkeypatch.setattr(which, lambda name: None)
    else:
        monkeypatch.setattr(
            which, lambda name: "/usr/bin/opencode" if name == "opencode" else None,
        )
        if failure == "timeout":
            def timeout(*args, **kwargs):
                raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
            monkeypatch.setattr(run, timeout)
        elif failure == "nonzero":
            monkeypatch.setattr(
                run, lambda command, **kwargs: _cli_result("private token", 7),
            )
        else:
            monkeypatch.setattr(
                run, lambda command, **kwargs: _cli_result("not JSON"),
            )
    with caplog.at_level(logging.WARNING):
        result = OpencodeCliSemanticProvider(timeout_s=0.1).assess_figure(
            _profile(), "", "",
        )
    assert result.status == "ABSTAIN"
    assert result.matches_target is None
    assert "private token" not in caplog.text


def test_opencode_cli_windows_powershell_launcher_and_environment_override(
    monkeypatch,
):
    calls = []

    def fake_which(name):
        return {
            "opencode": r"C:\Tools\opencode.ps1",
            "powershell": r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
        }.get(name)

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which", fake_which,
    )
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: (
            calls.append(command) or _cli_result(json.dumps(_condition_payload()))
        ),
    )
    monkeypatch.setenv("SFD_SEMANTIC_MODEL", "environment-model")
    result = OpencodeCliSemanticProvider().attribute_conditions(
        _profile(), "The sample temperature was 25 °C.",
    )
    assert result[0].status == "REPORTED"
    assert calls[0][:5] == [
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
        "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
    ]
    assert calls[0][5] == r"C:\Tools\opencode.ps1"
    assert "--model" in calls[0]
    assert calls[0][calls[0].index("--model") + 1] == "environment-model"


def test_opencode_cli_preserves_protocol_image_bytes_via_temporary_file(
    monkeypatch,
):
    captured = {}

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )

    def fake_run(command, **kwargs):
        image_path = Path(command[command.index("--file") + 1])
        captured["exists_during_call"] = image_path.is_file()
        captured["image_bytes"] = image_path.read_bytes()
        captured["image_path"] = image_path
        return _cli_result(json.dumps(_figure_payload()))

    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run", fake_run,
    )
    result = OpencodeCliSemanticProvider().assess_figure(
        _profile(), "Stress", "Stress (MPa)",
        image_bytes=b"temporary image bytes", image_mime_type="image/png",
    )
    assert result.status == "ASSESSED"
    assert captured["exists_during_call"] is True
    assert captured["image_bytes"] == b"temporary image bytes"
    assert captured["image_path"].suffix == ".png"
    assert not captured["image_path"].exists()



def test_opencode_cli_extracts_and_aggregates_step_finish_usage(monkeypatch):
    payload_text = json.dumps(_condition_payload(), ensure_ascii=False)
    stdout = "\n".join([
        json.dumps({"type": "text", "part": {"text": payload_text}}),
        json.dumps({
            "type": "step-finish",
            "properties": {"usage": {
                "input": 120, "output": 24, "reasoning": 8,
                "cache_read": 40, "cost": 0.012,
                "api_key": "must-not-be-recorded",
            }},
        }),
        json.dumps({
            "type": "step_finish",
            "part": {"usage": {
                "input": 30, "output": 6, "reasoning": 2,
                "cache_read": 10, "cost": 0.003,
            }},
        }),
    ])
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(stdout),
    )
    provider = OpencodeCliSemanticProvider()
    result = provider.attribute_conditions(
        _profile(), "The sample temperature was 25 °C.",
    )
    assert result[0].status == "REPORTED"
    assert provider.last_usage == {
        "input": 150,
        "output": 30,
        "reasoning": 10,
        "cache_read": 50,
        "cost": pytest.approx(0.015),
    }
    assert provider.usage_totals == provider.last_usage
    assert provider.usage_calls == 1
    assert "api_key" not in json.dumps(provider.usage_totals)
    assert "must-not-be-recorded" not in json.dumps(provider.usage_totals)






def test_opencode_cli_extracts_nested_step_finish_tokens_and_sibling_cost(monkeypatch):
    payload_text = json.dumps(_condition_payload(), ensure_ascii=False)
    stdout = "\n".join([
        json.dumps({"type": "text", "part": {"text": payload_text}}),
        json.dumps({
            "type": "step_finish",
            "part": {
                "cost": 0.0,
                "tokens": {
                    "input": 5283,
                    "output": 20,
                    "reasoning": 38,
                    "cache": {"read": 768, "write": 0},
                },
            },
        }),
    ])
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.shutil.which",
        lambda name: "/usr/bin/opencode" if name == "opencode" else None,
    )
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.subprocess.run",
        lambda command, **kwargs: _cli_result(stdout),
    )
    provider = OpencodeCliSemanticProvider()
    result = provider.attribute_conditions(
        _profile(), "The sample temperature was 25 °C.",
    )
    assert result[0].status == "REPORTED"
    assert provider.last_usage == {
        "input": 5283,
        "output": 20,
        "reasoning": 38,
        "cache_read": 768,
        "cache_write": 0,
        "cost": 0.0,
    }
    assert provider.usage_calls == 1
def test_opencode_cli_usage_is_not_carried_across_failed_prompt_build(monkeypatch):
    provider = OpencodeCliSemanticProvider()
    provider.last_usage = {"input": 900, "output": 90}
    monkeypatch.setattr(
        "scientific_figure_data.semantic_provider.build_figure_assessment_prompt",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("invalid profile")),
    )
    result = provider.assess_figure({}, "Caption", "OCR text")
    assert result.status == "ABSTAIN"
    assert provider.last_usage == {}
