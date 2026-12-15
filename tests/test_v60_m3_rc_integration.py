from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scientific_figure_data import adapter, cli, pipeline, scheduler
from scientific_figure_data.models import SeriesPoint, SeriesRecord
from scientific_figure_data.pdf_layout_adapter import PdfFigureRecord
from scientific_figure_data.panel_segmentation import (
    _expand_auto_frame_bottom_y1,
)
from scientific_figure_data.semantic_provider import (
    OpenAICompatibleSemanticProvider,
    OpencodeCliSemanticProvider,
    SemanticConditionAttribution,
    SemanticFigureAssessment,
    verify_semantic_evidence,
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _artifact(path: Path, role: str, input_root: Path):
    return SimpleNamespace(
        path=path.resolve().relative_to(input_root.resolve()).as_posix(),
        role=role,
        sha256=_digest(path),
    )


def _snapshot(paper_name: str, artifacts: list, missing_roles: list[str] | None = None):
    return SimpleNamespace(
        paper_id=paper_name,
        source_dir=paper_name,
        artifacts=artifacts,
        missing_roles=list(missing_roles or []),
        warnings=[],
        resolved_main_pdf=None,
    )


def _record_inventory(output_dir: Path, *, include_main: bool = True) -> dict:
    figures = []
    media_assets = []
    definitions = []
    if include_main:
        definitions.append((
            "MAIN_FIG_P0001_001", "main_pdf", "MAIN",
            [10.0, 20.0, 110.0, 120.0], "main.png", "Figure 1. Main caption.",
        ))
    definitions.append((
        "SI_01_FIG_P0001_001", "si_pdf", "SI",
        [10.0, 20.0, 110.0, 120.0], "si.png", "Figure S1. SI caption.",
    ))
    for figure_id, source_role, doc_type, bbox, filename, caption in definitions:
        image = output_dir / "figures" / filename
        image.parent.mkdir(parents=True, exist_ok=True)
        image.write_bytes((figure_id + "-image").encode())
        relative = image.relative_to(output_dir).as_posix()
        figures.append({
            "figure_id": figure_id,
            "source_role": source_role,
            "doc_type": doc_type,
            "page": 1,
            "page_number": 1,
            "bbox": bbox,
            "bbox_pdf_pt": bbox,
            "image_path": relative,
            "caption": caption,
            "backend_name": "mock-yolo",
        })
        media_assets.append({
            "asset_id": "asset-" + figure_id,
            "asset_type": "figure",
            "doc_type": doc_type,
            "source_role": source_role,
            "relative_path": relative,
            "sha256": _digest(image),
            "page_number": 1,
            "bbox": bbox,
            "figure_id": figure_id,
            "extraction_method": "mock-yolo",
        })
    payload = {
        "schema_version": "1.0.0",
        "backend": "mock-yolo",
        "figure_count": len(figures),
        "figures": figures,
        "media_assets": media_assets,
        "source_documents": [],
    }
    (output_dir / "figure_inventory.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    return payload


def test_run_cli_defaults_preserve_legacy_offline_modes():
    args = cli.build_parser().parse_args([
        "run", "--input-root", "input", "--output-root", "output", "--all",
    ])
    assert args.layout_backend == "none"
    assert args.layout_dpi == 200
    assert args.semantic_provider == "none"
    assert args.semantic_model is None
    assert args.semantic_base_url is None
    assert args.semantic_timeout_s is None


def test_run_cli_explicit_options_are_parsed_and_forwarded(monkeypatch, tmp_path: Path):
    paper = tmp_path / "input" / "paper"
    paper.mkdir(parents=True)
    output = tmp_path / "output"
    captured = {}

    monkeypatch.setattr(cli, "discover_papers", lambda root: [paper])
    monkeypatch.setattr(
        cli, "snapshot_paper",
        lambda *args, **kwargs: SimpleNamespace(
            paper_id="paper", input_fingerprint="input-fingerprint",
            source_dir="paper", artifacts=[], missing_roles=[],
        ),
    )

    def fake_run_corpus(input_root, output_root, paper_paths, *args):
        list(paper_paths)
        captured.update(args[-1] if args and isinstance(args[-1], dict) else {})
        return {"failed": 0}

    monkeypatch.setattr(cli, "run_corpus", fake_run_corpus)
    args = cli.build_parser().parse_args([
        "run", "--input-root", str(tmp_path / "input"),
        "--output-root", str(output), "--all",
        "--layout-backend", "yolo", "--layout-dpi", "320",
    ])
    assert cli._run(args) == 0
    assert captured["layout_backend"] == "yolo"
    assert captured["layout_dpi"] == 320
    assert captured["semantic_provider"] == "none"

    overrides = cli.build_parser().parse_args([
        "run", "--input-root", "input", "--output-root", "output", "--all",
        "--semantic-provider", "openai-compatible",
        "--semantic-model", "local-vlm",
        "--semantic-base-url", "http://127.0.0.1:11434/v1",
        "--semantic-timeout-s", "9.5",
        "--profile", "example_azib_ce",
    ])
    assert overrides.semantic_model == "local-vlm"
    assert overrides.semantic_base_url == "http://127.0.0.1:11434/v1"
    assert overrides.semantic_timeout_s == 9.5


def test_layout_disabled_does_not_call_any_pdf_backend(monkeypatch, tmp_path: Path):
    def forbidden(*args, **kwargs):
        pytest.fail("layout backend was called while layout_backend=none")

    monkeypatch.setattr(adapter, "build_raw_pdf_inventory", forbidden)
    snapshot = _snapshot("paper", [], ["figure_inventory"])
    figures, inventory_path, owner, main_pdf, si_pdfs, backend = (
        pipeline._extract_optional_pdf_layout(
            tmp_path, tmp_path, snapshot, [], "none", 200,
        )
    )
    assert figures == []
    assert inventory_path is None
    assert owner is None
    assert main_pdf is None
    assert si_pdfs == []
    assert backend is None


def test_raw_main_and_si_pdfs_create_a_verified_inventory(monkeypatch, tmp_path: Path):
    paper = tmp_path / "paper"
    paper.mkdir()
    main_pdf = paper / "main.pdf"
    si_pdf = paper / "SI.pdf"
    main_pdf.write_bytes(b"%PDF-main")
    si_pdf.write_bytes(b"%PDF-si")
    snapshot = _snapshot(
        "paper",
        [
            _artifact(main_pdf, "main_pdf", tmp_path),
            # SI.pdf is intentionally mislabelled by the old manifest role detector.
            _artifact(si_pdf, "main_pdf", tmp_path),
        ],
        ["figure_inventory"],
    )
    seen = {}

    def fake_raw_inventory(main_pdf, si_pdfs, output_dir, backend, dpi):
        seen.update(
            main_pdf=Path(main_pdf), si_pdfs=list(si_pdfs),
            backend=backend, dpi=dpi,
        )
        return _record_inventory(Path(output_dir))

    monkeypatch.setattr(adapter, "build_raw_pdf_inventory", fake_raw_inventory)
    figures, inventory_path, owner, selected_main, selected_si, resolved_backend = (
        pipeline._extract_optional_pdf_layout(
            paper, tmp_path, snapshot, [], "yolo", 240,
        )
    )
    try:
        assert seen["main_pdf"] == main_pdf
        assert seen["si_pdfs"] == [si_pdf]
        assert seen["backend"] == "yolo"
        assert seen["dpi"] == 240
        assert selected_main == main_pdf
        assert selected_si == [si_pdf]
        assert resolved_backend == "mock-yolo"
        assert inventory_path is not None and inventory_path.is_file()
        assert {item["doc_type"] for item in figures} == {"MAIN", "SI"}
        si_figure = next(item for item in figures if item["doc_type"] == "SI")
        assert si_figure["image_asset_status"] == "PDF_LAYOUT_TEMP_ASSET"
        assert Path(si_figure["_layout_image_source"]).is_file()
        assert si_figure["si_pdf_path"] == "paper/SI.pdf"
        assert "figure_inventory" not in snapshot.missing_roles
    finally:
        owner.cleanup()


def test_layout_pdf_source_resolution_uses_document_level_si_reference(tmp_path: Path):
    paper = tmp_path / "paper"
    paper.mkdir()
    main_pdf = paper / "main.pdf"
    associated_pdf = paper / "attached-document.pdf"
    inventory = paper / "figure_inventory.json"
    main_pdf.write_bytes(b"%PDF-main")
    associated_pdf.write_bytes(b"%PDF-associated")
    inventory.write_text(json.dumps({
        "figures": [],
        "si_pdf_path": "attached-document.pdf",
    }), encoding="utf-8")
    snapshot = _snapshot(
        "paper",
        [
            _artifact(main_pdf, "main_pdf", tmp_path),
            _artifact(associated_pdf, "other", tmp_path),
            _artifact(inventory, "figure_inventory", tmp_path),
        ],
    )
    selected_main, selected_si = pipeline._resolve_layout_pdf_sources(
        paper, tmp_path, snapshot, [],
    )
    assert selected_main == main_pdf
    assert selected_si == [associated_pdf]


def test_preprocessed_si_missing_image_extracts_only_si_and_preserves_main(
    monkeypatch, tmp_path: Path,
):
    paper = tmp_path / "paper"
    paper.mkdir()
    main_pdf = paper / "main.pdf"
    si_pdf = paper / "SI.pdf"
    main_pdf.write_bytes(b"%PDF-main")
    si_pdf.write_bytes(b"%PDF-si")
    main_image = paper / "main-figure.png"
    main_image.write_bytes(b"existing-main-image")
    main_figure = {
        "figure_id": "upstream-main-figure",
        "doc_type": "MAIN",
        "page": 1,
        "bbox": [1.0, 1.0, 50.0, 50.0],
        "image_path": "main-figure.png",
        "image_asset_sha256": _digest(main_image),
        "caption": "Existing MAIN caption.",
    }
    si_figure = {
        "figure_id": "upstream-si-figure",
        "doc_type": "SI",
        "page": 1,
        "bbox": [10.0, 20.0, 110.0, 120.0],
        "caption": "Figure S1. SI caption.",
        "image_path": None,
    }
    snapshot = _snapshot(
        "paper",
        [
            _artifact(main_pdf, "main_pdf", tmp_path),
            _artifact(si_pdf, "si_pdf", tmp_path),
        ],
    )
    calls = []

    class FakeBackend:
        name = "mock-yolo"

        def extract_pdf(self, pdf_path, source_role, source_index, output_dir):
            calls.append((Path(pdf_path), source_role, source_index))
            assert source_role == "si_pdf"
            image = output_dir / "figures" / "si-extracted.png"
            image.parent.mkdir(parents=True, exist_ok=True)
            image.write_bytes(b"new-si-image")
            return [PdfFigureRecord(
                figure_id="SI_01_FIG_P0001_001",
                source_role="si_pdf",
                page_number=1,
                bbox_pdf_pt=(10.0, 20.0, 110.0, 120.0),
                image_path="figures/si-extracted.png",
                caption="Figure S1. SI caption.",
                caption_distance_pt=10.0,
                has_vector_drawings=False,
                backend_name=self.name,
                confidence=0.9,
            )]

    monkeypatch.setattr(pipeline, "_create_pdf_layout_backend", lambda *a: FakeBackend())
    before_main = dict(main_figure)
    figures, inventory_path, owner, selected_main, selected_si, backend = (
        pipeline._extract_optional_pdf_layout(
            paper, tmp_path, snapshot, [main_figure, si_figure], "yolo", 200,
        )
    )
    try:
        assert calls == [(si_pdf, "si_pdf", 1)]
        assert selected_main == main_pdf
        assert selected_si == [si_pdf]
        assert backend == "mock-yolo"
        assert len(figures) == 2
        assert figures[0] == before_main
        completed_si = figures[1]
        assert completed_si["figure_id"] == "upstream-si-figure"
        assert completed_si["image_asset_status"] == "PDF_LAYOUT_TEMP_ASSET"
        assert completed_si["image_asset_sha256"] == hashlib.sha256(b"new-si-image").hexdigest()
        assert completed_si["si_pdf_path"] == "paper/SI.pdf"
        assert Path(completed_si["_layout_image_source"]).is_file()
        assert inventory_path is not None and inventory_path.is_file()
    finally:
        owner.cleanup()



def test_auto_frame_bottom_bbox_includes_x_ticks_but_stops_before_lower_sibling():
    upper = {"panel_id": "upper"}
    lower = {"panel_id": "lower"}
    frame_geometry = [
        (upper, 40, 30, 240, 130),
        (lower, 45, 190, 235, 290),
    ]

    expanded_y1 = _expand_auto_frame_bottom_y1(
        150,
        (40, 30, 240, 130),
        [(140, 155)],
        frame_geometry,
        400,
    )

    assert expanded_y1 >= 155
    assert expanded_y1 <= 160  # midpoint of upper frame bottom and lower sibling top
    assert expanded_y1 < 190

    image_limited_y1 = _expand_auto_frame_bottom_y1(
        330,
        (0, 100, 200, 300),
        [(315, 345)],
        [],
        360,
    )
    assert image_limited_y1 == 353 or image_limited_y1 == 360
    assert image_limited_y1 <= 360


def test_layout_si_merge_uses_number_tokens_then_same_page_top_edge_pairing(
    tmp_path: Path,
):
    paper_dir = tmp_path / "paper"
    layout_temp_root = tmp_path / "layout-temp"
    paper_dir.mkdir()
    layout_temp_root.mkdir()

    existing = [
        {
            "figure_id": "SI_01_UPSTREAM",
            "doc_type": "SI",
            "page": 1,
            "bbox": [10.0, 10.0, 20.0, 20.0],
            "caption": "Figure S1. Complete upstream caption must remain intact.",
            "image_path": None,
        },
        {
            "figure_id": "B1-P11-alpha",
            "doc_type": "SI",
            "page": 2,
            "bbox": [10.0, 20.0, 20.0, 30.0],
            "caption": "Complete upstream caption alpha.",
            "image_path": None,
        },
        {
            "figure_id": "B1-P11-beta",
            "doc_type": "SI",
            "page": 2,
            "bbox": [10.0, 300.0, 20.0, 310.0],
            "caption": "Complete upstream caption beta.",
            "image_path": None,
        },
    ]
    candidates = [
        {
            "figure_id": "SI_01_LAYOUT",
            "doc_type": "SI",
            "page_number": 1,
            "bbox": [400.0, 400.0, 450.0, 450.0],
            "caption": None,
            "image_path": "layout/s1.png",
            "saved_crop": "layout/s1.png",
        },
        {
            "figure_id": "layout-generated-bottom",
            "doc_type": "SI",
            "page_number": 2,
            "bbox": [400.0, 400.0, 450.0, 450.0],
            "caption": None,
            "image_path": "layout/page2-bottom.png",
            "saved_crop": "layout/page2-bottom.png",
        },
        {
            "figure_id": "layout-generated-top",
            "doc_type": "SI",
            "page_number": 2,
            "bbox": [400.0, 30.0, 450.0, 80.0],
            "caption": None,
            "image_path": "layout/page2-top.png",
            "saved_crop": "layout/page2-top.png",
        },
    ]

    merged = pipeline._merge_layout_si_figures(
        paper_dir, existing, candidates, layout_temp_root,
    )

    assert len(merged) == 3
    by_id = {item["figure_id"]: item for item in merged}
    assert by_id["SI_01_UPSTREAM"]["image_path"] == "layout/s1.png"
    assert by_id["SI_01_UPSTREAM"]["caption"] == (
        "Figure S1. Complete upstream caption must remain intact."
    )
    assert by_id["SI_01_UPSTREAM"]["figure_id"] == "SI_01_UPSTREAM"
    assert by_id["B1-P11-alpha"]["image_path"] == "layout/page2-top.png"
    assert by_id["B1-P11-alpha"]["saved_crop"] == "layout/page2-top.png"
    assert by_id["B1-P11-alpha"]["caption"] == "Complete upstream caption alpha."
    assert by_id["B1-P11-beta"]["image_path"] == "layout/page2-bottom.png"
    assert by_id["B1-P11-beta"]["caption"] == "Complete upstream caption beta."


def test_scheduler_defers_for_hash_verified_external_main_pdf(tmp_path: Path):
    paper = tmp_path / "input" / "paper"
    paper.mkdir(parents=True)
    external_main = tmp_path / "external-main.pdf"
    external_main.write_bytes(b"%PDF-main")
    snapshot = _snapshot("paper", [])
    snapshot.resolved_main_pdf = external_main
    assert scheduler._layout_requires_deferred_profile_filter(
        tmp_path / "input", "paper", snapshot, {"layout_backend": "yolo"},
    )
    assert not scheduler._layout_requires_deferred_profile_filter(
        tmp_path / "input", "paper", snapshot, {"layout_backend": "none"},
    )


def test_scheduler_defers_for_generic_associated_si_pdf_and_zero_si_figures(
    tmp_path: Path,
):
    paper = tmp_path / "paper"
    paper.mkdir()
    main_pdf = paper / "main.pdf"
    associated_pdf = paper / "attachment.pdf"
    main_pdf.write_bytes(b"%PDF-main")
    associated_pdf.write_bytes(b"%PDF-associated-si")
    inventory = paper / "figure_inventory.json"
    inventory.write_text(json.dumps({
        "figures": [],
        "si_pdf_path": "attachment.pdf",
    }), encoding="utf-8")
    snapshot = _snapshot(
        "paper",
        [
            _artifact(main_pdf, "main_pdf", tmp_path),
            _artifact(associated_pdf, "other", tmp_path),
            _artifact(inventory, "figure_inventory", tmp_path),
        ],
    )
    assert scheduler._layout_requires_deferred_profile_filter(
        tmp_path, "paper", snapshot, {"layout_backend": "yolo"},
    )


def test_scheduler_defers_profile_filter_for_raw_pdf_and_missing_si_assets(tmp_path: Path):
    paper = tmp_path / "paper"
    paper.mkdir()
    main_pdf = paper / "main.pdf"
    si_pdf = paper / "SI.pdf"
    main_pdf.write_bytes(b"%PDF-main")
    si_pdf.write_bytes(b"%PDF-si")
    raw = _snapshot(
        "paper",
        [
            _artifact(main_pdf, "main_pdf", tmp_path),
            _artifact(si_pdf, "main_pdf", tmp_path),
        ],
    )
    assert scheduler._layout_requires_deferred_profile_filter(
        tmp_path, "paper", raw, {"layout_backend": "yolo"},
    )
    assert not scheduler._layout_requires_deferred_profile_filter(
        tmp_path, "paper", raw, {"layout_backend": "none"},
    )

    inventory = paper / "figure_inventory.json"
    inventory.write_text(json.dumps({
        "figures": [{"figure_id": "si-f1", "doc_type": "SI", "page": 1}],
    }), encoding="utf-8")
    preprocessed = _snapshot(
        "paper",
        raw.artifacts + [_artifact(inventory, "figure_inventory", tmp_path)],
    )
    assert scheduler._layout_requires_deferred_profile_filter(
        tmp_path, "paper", preprocessed, {"layout_backend": "yolo"},
    )


class _StaticConditionProvider:
    def __init__(self, attributions=None, error=None):
        self.attributions = list(attributions or [])
        self.error = error
        self.calls = []

    def assess_figure(self, *args, **kwargs):
        return SemanticFigureAssessment.abstain()

    def attribute_conditions(self, task_profile, context_blocks):
        self.calls.append((task_profile, context_blocks))
        if self.error:
            raise self.error
        return list(self.attributions)


def _series_record() -> SeriesRecord:
    return SeriesRecord(
        series_id="series-1", paper_id="paper-1", figure_id="figure-1",
        panel_id="panel-1", technique=None, domain=None, label="Series A",
        x_label=None, y_label=None, x_unit=None, y_unit=None,
    )


def _profile(*, regex=None):
    slot = {
        "slot_name": "preparation_temperature",
        "value_type": "number",
        "inheritance_scope": "paper",
        "unit_patterns": [r"°C"],
    }
    if regex:
        slot["regex"] = regex
    return {"profile_id": "anonymous-profile", "condition_slots": [slot]}


def _contexts(text="The sample was prepared at 25 °C."):
    return {
        "PAPER": text,
        "FIGURE": "Figure 1. A measured response.",
        "PANEL": "Panel (a).",
        "PANEL_OCR": "Axis label",
        "SERIES": "Series A",
    }


def test_verified_semantic_condition_supplements_only_not_reported_slots():
    attribution = SemanticConditionAttribution(
        slot_name="preparation_temperature",
        value=25,
        unit="°C",
        scope="PAPER",
        evidence_quote="prepared at 25 °C",
        status="REPORTED",
        confidence=0.96,
    )
    provider = _StaticConditionProvider([attribution])
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback(
        record, _profile(), _contexts(), provider,
    )
    binding = bindings["preparation_temperature"]
    assert binding["status"] == "REPORTED"
    assert binding["source"] == "semantic_provider_verified"
    assert binding["evidence_quote"] == "prepared at 25 °C"
    assert len(provider.calls) == 1
    assert len(record.conditions) == 1
    assert record.conditions[0]["source"] == "semantic_provider_verified"
    assert record.conditions[0]["evidence"]["quote"] == "prepared at 25 °C"
    assert record.points == []


def test_semantic_provider_can_resolve_conflicting_deterministic_evidence():
    profile = _profile(regex=r"temperature\s*:\s*(?P<value>\d+)\s*(?P<unit>°C)")
    contexts = _contexts("Temperature: 25 °C. A second report states temperature: 30 °C.")
    provider = _StaticConditionProvider([
        SemanticConditionAttribution(
            slot_name="preparation_temperature",
            value=30,
            unit="°C",
            scope="PAPER",
            evidence_quote="temperature: 30 °C",
            status="REPORTED",
            confidence=0.94,
        )
    ])
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback(
        record, profile, contexts, provider,
    )
    binding = bindings["preparation_temperature"]
    assert binding["status"] == "REPORTED"
    assert binding["deterministic_status"] == "CONFLICTING_EVIDENCE"
    assert record.conditions[0]["source"] == "semantic_provider_verified"


def test_unverifiable_semantic_quote_is_rejected_without_condition_mutation():
    provider = _StaticConditionProvider([
        SemanticConditionAttribution(
            slot_name="preparation_temperature",
            value=999,
            unit="°C",
            scope="PAPER",
            evidence_quote="prepared at 999 °C",
            status="REPORTED",
            confidence=1.0,
        )
    ])
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback(
        record, _profile(), _contexts(), provider,
    )
    assert bindings["preparation_temperature"]["status"] == "NOT_REPORTED"
    assert record.conditions == []
    assert record.metadata["semantic_condition_attributions"][0]["status"] == "ABSTAIN"
    assert record.metadata["semantic_condition_attributions"][0]["verification_reason"] == "VERIFICATION_FAILED"


def test_semantic_provider_is_not_called_when_deterministic_binding_is_reported():
    profile = _profile(
        regex=r"temperature\s*:\s*(?P<value>\d+)\s*(?P<unit>°C)",
    )
    provider = _StaticConditionProvider([
        SemanticConditionAttribution(
            slot_name="preparation_temperature", value=99, unit="°C",
            scope="PAPER", evidence_quote="temperature: 99 °C",
            status="REPORTED", confidence=1.0,
        )
    ])
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback(
        record, profile, _contexts("Temperature: 25 °C."), provider,
    )
    assert bindings["preparation_temperature"]["status"] == "REPORTED"
    assert bindings["preparation_temperature"]["value"] == 25
    assert provider.calls == []
    assert record.conditions == []


def test_semantic_provider_timeout_and_exception_fail_closed():
    provider = _StaticConditionProvider(error=TimeoutError("request timed out"))
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback(
        record, _profile(), _contexts(), provider,
    )
    assert bindings["preparation_temperature"]["status"] == "NOT_REPORTED"
    assert record.conditions == []
    assert record.metadata["semantic_condition_attributions"][0]["status"] == "ABSTAIN"
    assert record.metadata["semantic_condition_attributions"][0]["reason_code"] == "TimeoutError"


def test_semantic_figure_and_panel_assessment_is_metadata_only():
    assessment = SemanticFigureAssessment.from_dict({
        "status": "ASSESSED",
        "matches_target": True,
        "confidence": 0.93,
        "reason_code": "TARGET_MATCH",
        "reason": "The visible axes match the Task Profile.",
        "x_axis": {
            "quantity": "Independent quantity",
            "unit": "unit-x",
            "evidence_quote": "Independent quantity (unit-x)",
            "confidence": 0.9,
        },
        "y_axis": {
            "quantity": "Response quantity",
            "unit": "unit-y",
            "evidence_quote": "Response quantity (unit-y)",
            "confidence": 0.92,
        },
        "panels": [{
            "label": "a",
            "matches_target": False,
            "reason_code": "NON_TARGET",
            "reason": "The panel axes do not match.",
            "confidence": 0.88,
        }],
    })
    panel = pipeline._semantic_panel_for_label(assessment, "(a)", 1, 1)
    assert panel is not None
    assert panel.matches_target is False
    signal = pipeline._semantic_profile_signal(assessment)
    assert signal["positive_match"] is True
    assert "unit-x" in signal["normalized_text"]
    assert "points" not in assessment.to_dict()


def test_openai_compatible_provider_timeout_abstains_and_key_is_not_serialized(
    monkeypatch,
):
    secret = "test-only-semantic-secret"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    provider = OpenAICompatibleSemanticProvider(
        base_url="http://127.0.0.1:9/v1",
        model="fake-model",
        timeout_s=0.01,
        max_retries=0,
    )
    monkeypatch.setattr(
        provider, "_request_json",
        lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError("timeout")),
    )
    assessment = provider.assess_figure({}, "Caption", "")
    assert assessment.status == "ABSTAIN"
    assert provider.api_key == secret

    # A fake, already returned and verified attribution exercises the same
    # artifact-writing boundary without ever exposing the configured secret.
    provider.attribute_conditions = lambda profile, blocks: [
        SemanticConditionAttribution(
            slot_name="preparation_temperature", value=25, unit="°C",
            scope="PAPER", evidence_quote="prepared at 25 °C",
            status="REPORTED", confidence=0.9,
        )
    ]
    record = _series_record()
    pipeline._apply_semantic_condition_fallback(
        record, _profile(), _contexts(), provider,
    )
    output = json.dumps({
        "metadata": record.metadata,
        "conditions": record.conditions,
    }, ensure_ascii=False)
    assert secret not in output


def test_semantic_condition_abstention_does_not_change_points():
    record = _series_record()
    record.points = []
    provider = _StaticConditionProvider()
    pipeline._apply_semantic_condition_fallback(
        record, _profile(), _contexts(), provider,
    )
    assert record.points == []
    assert record.conditions == []


def test_opencode_cli_is_available_through_cli_and_pipeline_factory():
    args = cli.build_parser().parse_args([
        "run", "--input-root", "input", "--output-root", "output", "--all",
        "--semantic-provider", "opencode-cli",
        "--semantic-model", "local-opencode-model",
        "--semantic-timeout-s", "12.5",
        "--semantic-max-figure-calls-per-paper", "2",
        "--profile", "example_azib_ce",
    ])
    assert args.semantic_provider == "opencode-cli"
    assert args.semantic_model == "local-opencode-model"
    assert args.semantic_timeout_s == 12.5
    assert args.semantic_max_figure_calls_per_paper == 2

    provider = pipeline._create_semantic_provider(
        "opencode-cli",
        {"profile_id": "external-profile", "condition_slots": []},
        {"semantic_model": "local-opencode-model", "semantic_timeout_s": 12.5},
    )
    assert isinstance(provider, OpencodeCliSemanticProvider)
    assert provider.model == "local-opencode-model"
    assert provider.timeout_s == 12.5



@pytest.mark.parametrize("evidence_quote, expected_status", [
    ("prepared at 25 °C", "REPORTED"),
    ("prepared at 999 °C", "NOT_REPORTED"),
])
def test_opencode_cli_mode_runs_condition_fallback_only_after_verification(
    evidence_quote, expected_status,
):
    provider = _StaticConditionProvider([
        SemanticConditionAttribution(
            slot_name="preparation_temperature", value=25, unit="°C",
            scope="PAPER", evidence_quote=evidence_quote,
            status="REPORTED", confidence=0.96,
        )
    ])
    record = _series_record()
    bindings = pipeline._apply_semantic_condition_fallback_for_mode(
        "opencode-cli", record, _profile(), _contexts(), provider,
    )
    assert len(provider.calls) == 1
    assert bindings["preparation_temperature"]["status"] == expected_status
    if expected_status == "REPORTED":
        assert record.conditions[0]["source"] == "semantic_provider_verified"
    else:
        assert record.conditions == []
        assert record.metadata["semantic_condition_attributions"][0][
            "verification_reason"
        ] == "VERIFICATION_FAILED"


def _calibrated_physical_series(index: int) -> SeriesRecord:
    record = _series_record()
    record.series_id = f"series-{index}"
    record.label = f"Series {index}"
    record.points = [
        SeriesPoint(point_index=0, x=0.0, y=1.0),
        SeriesPoint(point_index=1, x=1.0, y=2.0),
    ]
    record.metadata.update({
        "x_calibration": {"status": "CALIBRATED_NUMERIC"},
        "y_calibration": {"status": "CALIBRATED_NUMERIC"},
        "condition_contexts": {
            **_contexts(),
            "SERIES": f"Series {index}",
        },
    })
    return record


def test_panel_semantic_condition_fallback_deduplicates_calibrated_series():
    attribution = SemanticConditionAttribution(
        slot_name="preparation_temperature",
        value=25,
        unit="°C",
        scope="PAPER",
        evidence_quote="prepared at 25 °C",
        status="REPORTED",
        confidence=0.96,
    )
    provider = _StaticConditionProvider([attribution])
    provider.attribute_conditions = Mock(wraps=provider.attribute_conditions)
    records = [_calibrated_physical_series(index) for index in range(3)]
    for record in records:
        pipeline._prepare_semantic_condition_bindings(
            record, _profile(), record.metadata["condition_contexts"],
        )

    pipeline._apply_panel_semantic_condition_fallback_for_mode(
        "opencode-cli", records, _profile(), provider,
    )

    assert provider.attribute_conditions.call_count == 1
    assert len(provider.calls) == 1
    for record in records:
        binding = record.metadata["condition_bindings"]["preparation_temperature"]
        assert binding["status"] == "REPORTED"
        assert binding["source"] == "semantic_provider_verified"
        assert record.conditions[0]["source"] == "semantic_provider_verified"
        assert record.metadata["semantic_condition_attributions"][0]["status"] == "REPORTED"


def test_panel_semantic_condition_fallback_skips_without_physical_curves():
    provider = _StaticConditionProvider([
        SemanticConditionAttribution(
            slot_name="preparation_temperature",
            value=25,
            unit="°C",
            scope="PAPER",
            evidence_quote="prepared at 25 °C",
            status="REPORTED",
            confidence=0.96,
        )
    ])
    provider.attribute_conditions = Mock(wraps=provider.attribute_conditions)
    records = [_series_record() for _ in range(3)]
    for index, record in enumerate(records):
        record.metadata["condition_contexts"] = {
            **_contexts(),
            "SERIES": f"Series {index}",
        }
        # Even nominally calibrated axes are insufficient without physical x/y points.
        record.metadata["x_calibration"] = {"status": "CALIBRATED_NUMERIC"}
        record.metadata["y_calibration"] = {"status": "CALIBRATED_NUMERIC"}
        pipeline._prepare_semantic_condition_bindings(
            record, _profile(), record.metadata["condition_contexts"],
        )

    pipeline._apply_panel_semantic_condition_fallback_for_mode(
        "opencode-cli", records, _profile(), provider,
    )

    assert provider.attribute_conditions.call_count == 0
    assert provider.calls == []
    for record in records:
        assert (
            record.metadata["condition_bindings"]["preparation_temperature"]["status"]
            == "NOT_REPORTED"
        )
        assert record.metadata["semantic_condition_attributions"] == []
        assert record.conditions == []





def test_panel_semantic_condition_fallback_excerpts_long_paper_text_verbatim():
    quote = "Preparation temperature was 25 °C."
    paper_text = (
        "Background narrative contains no matching profile terms. " * 350
        + "\n\n" + quote + "\n\n"
        + "Additional background narrative remains unchanged. " * 330
    )
    assert len(paper_text) >= 30000

    record = _calibrated_physical_series(91)
    record.metadata["condition_contexts"]["PAPER"] = paper_text
    attribution = SemanticConditionAttribution(
        slot_name="preparation_temperature",
        value=25,
        unit="°C",
        scope="PAPER",
        evidence_quote=quote,
        status="REPORTED",
        confidence=0.96,
    )
    provider = _StaticConditionProvider([attribution])
    provider.attribute_conditions = Mock(wraps=provider.attribute_conditions)

    pipeline._apply_panel_semantic_condition_fallback_for_mode(
        "opencode-cli", [record], _profile(), provider,
    )

    paper_block = next(
        block for block in provider.calls[0][1] if block["scope"] == "PAPER"
    )
    assert len(paper_block["text"]) <= 6000
    assert quote in paper_block["text"]
    assert record.metadata["condition_contexts"]["PAPER"] == paper_text
    excerpt_parts = paper_block["text"].split("\n...\n")
    assert all(part in paper_text for part in excerpt_parts)
    verified = verify_semantic_evidence(
        [attribution], _profile(), [paper_block],
    )
    assert verified[0].status == "REPORTED"
    assert record.conditions[0]["evidence"]["quote"] == quote


def test_semantic_figure_budget_prioritizes_text_evidence_and_caps_assessments(
    monkeypatch, tmp_path: Path,
):
    figures_raw = []
    for index in range(1, 6):
        image_path = tmp_path / f"figure-{index}.png"
        image_path.write_bytes(b"image")
        source = {"figure_id": f"figure-{index}", "image_path": image_path.name}
        if index in {2, 5}:
            source["caption"] = f"Figure {index} caption"
        if index == 3:
            source["ocr_text"] = "Axis text"
        figures_raw.append(source)

    monkeypatch.setattr(
        pipeline, "match_target_figure",
        lambda caption, axis_hints, profile: {"status": "UNMATCHED"},
    )
    monkeypatch.setattr(
        pipeline, "_source_figure_image_path",
        lambda paper_dir, source_figure, layout_temp_root: (
            Path(paper_dir) / source_figure["image_path"]
        ),
    )
    _, eligible, selected = pipeline._semantic_figure_budget_selection(
        figures_raw, _profile(), tmp_path, None, 2,
    )
    assert eligible == {1, 2, 3, 4, 5}
    assert selected == {2, 3}

    provider = Mock()
    provider.assess_figure.return_value = SemanticFigureAssessment.abstain()
    call_state = {"calls": 0}
    skipped = []
    for index in range(1, 6):
        if index not in selected:
            skipped.append(index)
            continue
        _, attempted = pipeline._assess_semantic_figure_with_budget(
            provider,
            _profile(),
            str(figures_raw[index - 1].get("caption") or ""),
            str(figures_raw[index - 1].get("ocr_text") or ""),
            semantic_mode="opencode-cli",
            image_path=tmp_path / figures_raw[index - 1]["image_path"],
            image_bytes=None,
            call_state=call_state,
            max_calls=2,
        )
        assert attempted
    assert provider.assess_figure.call_count == 2
    assert call_state["calls"] == 2
    assert skipped == [1, 4, 5]


def test_semantic_panel_metadata_is_additive_and_preserves_deterministic_signals():
    deterministic_ocr = {
        "status": "MATCHED", "positive_match": True,
        "normalized_text": "time (s) current density (mA cm-2)",
    }
    deterministic_binding = {
        "status": "REPORTED", "value": 25, "unit": "°C",
        "source": "deterministic_ocr",
    }
    contexts = {"PANEL_OCR": "raw OCR axis text"}
    metadata = {
        "profile_ocr_evidence": deterministic_ocr,
        "reported_condition_slot_count": 1,
        "condition_bindings": {"preparation_temperature": deterministic_binding},
        "condition_contexts": contexts,
    }
    assessment = SemanticFigureAssessment.from_dict({
        "status": "ASSESSED",
        "matches_target": True,
        "confidence": 0.9,
        "reason_code": "TARGET_MATCH",
        "reason": "The figure is a target.",
        "panels": [{
            "label": "a",
            "matches_target": False,
            "confidence": 0.9,
            "reason_code": "PANEL_AXIS_MISMATCH",
            "reason": "Alternate panel interpretation.",
        }],
    }).panels[0]
    pipeline._attach_semantic_panel_metadata(metadata, assessment)
    assert metadata["semantic_panel_assessment"]["matches_target"] is False
    assert metadata["profile_ocr_evidence"] is deterministic_ocr
    assert metadata["reported_condition_slot_count"] == 1
    assert metadata["condition_bindings"]["preparation_temperature"] == deterministic_binding
    assert metadata["condition_contexts"] is contexts
    assert metadata["condition_contexts"]["PANEL_OCR"] == "raw OCR axis text"


def test_semantic_figure_funnel_skips_deterministic_and_profile_excluded_images():
    profile = {
        "profile_id": "domain-neutral-test",
        "condition_slots": [],
        "target_selection": {
            "caption_include_patterns": [r"target response"],
            "caption_exclude_patterns": [r"non-target morphology"],
        },
    }
    deterministic_match = pipeline.match_target_figure(
        "Figure 1. Target response under applied conditions.", {}, profile,
    )
    explicitly_excluded = pipeline.match_target_figure(
        "Figure 2. Non-target morphology characterization.", {}, profile,
    )
    assert deterministic_match["status"] == "MATCHED"
    assert explicitly_excluded["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"

    class _AssessmentSpy:
        def __init__(self):
            self.calls = 0

        def assess_figure(self, *args, **kwargs):
            self.calls += 1
            return SemanticFigureAssessment.abstain()

    provider = _AssessmentSpy()
    for match, image_available in (
        (deterministic_match, True),
        (explicitly_excluded, True),
        ({"status": "SKIPPED_OUT_OF_PROFILE_SCOPE"}, False),
    ):
        if pipeline._should_assess_semantic_figure(
            profile, match, image_available=image_available,
        ):
            provider.assess_figure(profile, "caption", "OCR", image_path="figure.png")
    assert provider.calls == 0

    unresolved = {
        "status": "SKIPPED_OUT_OF_PROFILE_SCOPE",
        "reason": "NO_POSITIVE_PATTERN_MATCHED",
    }
    assert pipeline._should_assess_semantic_figure(
        profile, unresolved, image_available=True,
    )
    if pipeline._should_assess_semantic_figure(
        profile, unresolved, image_available=True,
    ):
        provider.assess_figure(profile, "candidate caption", "OCR", image_path="figure.png")
    assert provider.calls == 1


@pytest.mark.parametrize("deterministic_match_present", [False, True])
def test_layout_figure_is_rejected_when_semantic_figure_budget_is_exhausted(
    monkeypatch, tmp_path: Path, deterministic_match_present: bool,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    output_root = tmp_path / "output"
    layout_image = tmp_path / "layout-figure.png"
    layout_image.write_bytes(b"layout figure image")
    layout_temp_root = tmp_path / "layout-temp"
    layout_temp_root.mkdir()
    layout_temp_owner = SimpleNamespace(
        name=str(layout_temp_root), cleanup=lambda: None,
    )
    inventory_path = tmp_path / "figure_inventory.json"
    source_figure = {
        "figure_id": "figure-over-budget",
        "page": None,
        "image_path": "layout-figure.png",
        "caption": "A figure without a deterministic Profile match.",
    }
    deterministic_figure = {
        "figure_id": "figure-deterministic-match",
        "page": None,
        "image_path": "layout-figure.png",
        "caption": "A deterministic Profile match.",
    }
    layout_figures = (
        [deterministic_figure, source_figure]
        if deterministic_match_present else [source_figure]
    )
    snapshot = SimpleNamespace(
        paper_id="paper",
        source_dir="paper",
        artifacts=[],
        missing_roles=[],
        warnings=[],
        resolved_main_pdf=None,
        external_sources=[],
        input_fingerprint="input-fingerprint",
        to_dict=lambda: {"paper_id": "paper", "warnings": snapshot.warnings},
    )
    context = SimpleNamespace(
        fingerprint="context-fingerprint",
        search=lambda *args, **kwargs: [],
    )
    panel_extractions = []

    monkeypatch.setattr(
        pipeline, "processing_stage_state",
        lambda *args, **kwargs: {
            "overrides": {},
            "qc_thresholds": {"status": "TEST"},
            "stage_fingerprint": "stage-fingerprint",
            "algorithm_implementation_fingerprint": "implementation-fingerprint",
            "profile_config_fingerprint": "profile-fingerprint",
        },
    )
    monkeypatch.setattr(
        pipeline, "_inventory",
        lambda *args, **kwargs: ([source_figure], inventory_path),
    )
    monkeypatch.setattr(
        pipeline, "_extract_optional_pdf_layout",
        lambda *args, **kwargs: (
            layout_figures, None, layout_temp_owner, None, [], "mock-layout",
        ),
    )
    monkeypatch.setattr(
        pipeline, "_semantic_figure_budget_selection",
        lambda *args, **kwargs: (
            (
                {1: {"status": "MATCHED"}, 2: {"status": "UNMATCHED"}},
                {2},
                set(),
            )
            if deterministic_match_present else (
                {1: {"status": "UNMATCHED"}},
                {1},
                {1},
            )
        ),
    )
    monkeypatch.setattr(
        pipeline, "_source_figure_image_path",
        lambda *args, **kwargs: layout_image,
    )
    monkeypatch.setattr(
        pipeline, "_figure_panels",
        lambda source_figure: (
            []
            if source_figure.get("figure_id") == "figure-deterministic-match"
            else [{
                "panel_id": "panel-must-not-be-extracted",
                "plot_box": [0, 0, 10, 10],
            }]
        ),
    )
    semantic_provider = Mock()
    semantic_provider.assess_figure.return_value = SemanticFigureAssessment.abstain()
    monkeypatch.setattr(
        pipeline, "_create_semantic_provider",
        lambda *args, **kwargs: semantic_provider,
    )
    assessment_spy = (
        Mock(wraps=pipeline._assess_semantic_figure_with_budget)
        if deterministic_match_present else Mock(return_value=(None, False))
    )
    monkeypatch.setattr(
        pipeline, "_assess_semantic_figure_with_budget", assessment_spy,
    )

    def unexpected_panel_extraction(*args, **kwargs):
        panel_extractions.append((args, kwargs))
        return []

    monkeypatch.setattr(pipeline, "_extract_panel", unexpected_panel_extraction)
    monkeypatch.setattr(
        pipeline.PaperContextIndex, "build",
        lambda *args, **kwargs: context,
    )
    monkeypatch.setattr(
        pipeline, "build_semantic_pass1",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        pipeline, "build_semantic_package",
        lambda *args, **kwargs: {
            "cross_validation": {"status": "NOT_APPLICABLE"},
        },
    )
    monkeypatch.setattr(
        pipeline, "_check_memory_budget",
        lambda *args, **kwargs: {
            "rss_bytes": 0, "soft_limit_exceeded": False,
        },
    )
    monkeypatch.setattr(pipeline, "_directory_size", lambda *args, **kwargs: 0)
    monkeypatch.setattr(
        pipeline, "_paper_disk_usage",
        lambda *args, **kwargs: {
            "evidence_bytes": 0,
            "context_index_bytes": 0,
            "budgeted_storage_bytes": 0,
        },
    )
    monkeypatch.setattr(
        pipeline, "write_paper_artifacts",
        lambda *args, **kwargs: {
            "paper_root": output_root / "papers" / "paper",
        },
    )

    result = pipeline.process_paper(
        input_root,
        Path("paper"),
        output_root,
        options={
            "layout_backend": "yolo",
            "semantic_provider": "opencode-cli",
            "semantic_max_figure_calls_per_paper": 1,
            "task_profile": {
                "profile_id": "domain-neutral-test",
                "condition_slots": [],
            },
        },
        input_snapshot=snapshot,
    )

    figure = result["figures"][-1]
    if deterministic_match_present:
        assert figure["semantic_assessment"] == {
            "status": "SKIPPED",
            "reason_code": (
                "SEMANTIC_FIGURE_FALLBACK_SKIPPED_DETERMINISTIC_MATCH_PRESENT"
            ),
        }
        assert figure["semantic_decision"] == "SKIPPED_DETERMINISTIC_MATCH_PRESENT"
        assert assessment_spy.call_count == 0
        assert semantic_provider.assess_figure.call_count == 0
        assert not any(
            warning.startswith("SEMANTIC_FIGURE_BUDGET_EXHAUSTED:")
            for warning in result["snapshot"]["warnings"]
        )
    else:
        assert figure["semantic_assessment"] == {
            "status": "SKIPPED",
            "reason_code": "SEMANTIC_FIGURE_BUDGET_EXHAUSTED",
            "max_figure_calls_per_paper": 1,
        }
        assert figure["semantic_decision"] == "SKIPPED_SEMANTIC_FIGURE_BUDGET"
        assert assessment_spy.call_count == 1
        assert (
            "SEMANTIC_FIGURE_BUDGET_EXHAUSTED:figure-over-budget:1"
            in result["snapshot"]["warnings"]
        )
    assert figure["profile_layout_decision"] == "REJECTED_BY_TASK_PROFILE"
    assert (
        "PDF_LAYOUT_FIGURE_OUT_OF_PROFILE_SCOPE:figure-over-budget"
        in result["snapshot"]["warnings"]
    )
    assert result["panels"] == []
    assert result["panel_count"] == 0
    assert panel_extractions == []



@pytest.mark.parametrize(
    "fallback_policy,match_statuses,max_calls,expected_selected",
    [
        ("zero-match-only", ["UNMATCHED", "UNMATCHED", "UNMATCHED"], 2, {1, 2}),
        ("zero-match-only", ["MATCHED", "UNMATCHED", "UNMATCHED"], 1, set()),
        ("always", ["MATCHED", "UNMATCHED", "UNMATCHED"], 1, {2}),
    ],
)
def test_semantic_figure_fallback_policy_selection_and_call_budget(
    monkeypatch, tmp_path: Path, fallback_policy, match_statuses, max_calls,
    expected_selected,
):
    figures_raw = []
    for index, status in enumerate(match_statuses, 1):
        image_path = tmp_path / f"policy-figure-{index}.png"
        image_path.write_bytes(b"image")
        figures_raw.append({
            "figure_id": f"figure-{index}",
            "image_path": image_path.name,
            "caption": status,
        })

    monkeypatch.setattr(
        pipeline, "match_target_figure",
        lambda caption, axis_hints, profile: {"status": caption},
    )
    monkeypatch.setattr(
        pipeline, "_source_figure_image_path",
        lambda paper_dir, source_figure, layout_temp_root: (
            Path(paper_dir) / source_figure["image_path"]
        ),
    )
    _, eligible, selected = pipeline._semantic_figure_budget_selection(
        figures_raw, _profile(), tmp_path, None, max_calls,
        fallback_policy=fallback_policy,
    )
    assert selected == expected_selected
    assert len(selected) <= max_calls
    assert eligible == {
        index for index, status in enumerate(match_statuses, 1)
        if status == "UNMATCHED"
    }

    provider = Mock()
    provider.assess_figure.return_value = SemanticFigureAssessment.abstain()
    call_state = {"calls": 0}
    for index in sorted(selected):
        assessment, attempted = pipeline._assess_semantic_figure_with_budget(
            provider, _profile(), "caption", "OCR",
            semantic_mode="opencode-cli",
            image_path=tmp_path / figures_raw[index - 1]["image_path"],
            image_bytes=None,
            call_state=call_state,
            max_calls=max_calls,
        )
        assert attempted
        assert assessment is not None
    assert provider.assess_figure.call_count == len(expected_selected)
    assert call_state["calls"] == len(expected_selected)


def test_cli_semantic_figure_fallback_policy_defaults_and_can_be_overridden():
    parser = cli.build_parser()
    base_args = [
        "run", "--input-root", "input", "--output-root", "output", "--all",
    ]
    default_args = parser.parse_args(base_args)
    assert default_args.semantic_figure_fallback_policy == "zero-match-only"

    always_args = parser.parse_args([
        *base_args, "--semantic-figure-fallback-policy", "always",
    ])
    assert always_args.semantic_figure_fallback_policy == "always"


@pytest.mark.parametrize(
    "usage_totals,usage_calls,expected_totals",
    [
        ({"input_tokens": 125, "calls": 1}, 3, {"input_tokens": 125, "calls": 3}),
        ({}, 2, {"calls": 2}),
    ],
)
def test_semantic_usage_metadata_exposes_calls_at_both_levels(
    usage_totals, usage_calls, expected_totals,
):
    provider = SimpleNamespace(
        last_usage={"input_tokens": 10},
        usage_totals=usage_totals,
        usage_calls=usage_calls,
    )
    result = pipeline._semantic_usage_metadata(provider)
    assert result["calls"] == usage_calls
    assert result["totals"] == expected_totals
    assert result["totals"]["calls"] == usage_calls
