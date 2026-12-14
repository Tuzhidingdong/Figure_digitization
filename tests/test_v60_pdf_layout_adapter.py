from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scientific_figure_data.adapter import build_raw_pdf_inventory, snapshot_paper
from scientific_figure_data.pdf_layout_adapter import (
    DocLayoutYoloPyMuPdfBackend,
    PdfFigureRecord,
    _has_vector_drawings,
    _pair_captions_to_figures,
    extract_figures_from_pdfs,
)


def _write_pdf(path: Path, label: str) -> Path:
    """Write a minimal, valid one-page PDF without external PDF dependencies."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = f"BT /F1 12 Tf 72 720 Td ({label}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content + b"\nendstream"
        ),
    ]
    payload = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(payload))
        payload.extend(f"{number} 0 obj\n".encode("ascii"))
        payload.extend(obj)
        payload.extend(b"\nendobj\n")
    xref_offset = len(payload)
    payload.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    payload.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        payload.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    payload.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(payload)
    return path


class _StubBackend:
    name = "stub-layout"

    def extract_pdf(
        self,
        pdf_path: Path,
        source_role: str,
        source_index: int,
        output_dir: Path,
    ) -> list[PdfFigureRecord]:
        page_number = 1
        figure_id = (
            "MAIN_FIG_P0001_001" if source_role == "main_pdf"
            else f"SI_{source_index:02d}_FIG_P0001_001"
        )
        relative_image = (
            Path("figures") / ("main_pdf" if source_role == "main_pdf"
                               else f"si_pdf_{source_index:02d}") / f"{figure_id}.png"
        )
        image_path = output_dir / relative_image
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(b"synthetic-png")
        return [PdfFigureRecord(
            figure_id=figure_id,
            source_role=source_role,
            page_number=page_number,
            bbox_pdf_pt=(20.0, 30.0, 200.0, 160.0),
            image_path=relative_image.as_posix(),
            caption=f"Figure 1. {pdf_path.stem}",
            caption_distance_pt=12.0,
            has_vector_drawings=source_role == "main_pdf",
            backend_name=self.name,
            confidence=0.91,
        )]


def test_main_and_si_pdfs_merge_into_downstream_compatible_inventory(tmp_path: Path):
    paper_dir = tmp_path / "input" / "paper"
    main_pdf = _write_pdf(paper_dir / "main.pdf", "main")
    si_pdf = _write_pdf(paper_dir / "supporting_information.pdf", "si")

    inventory = extract_figures_from_pdfs(
        main_pdf, [si_pdf], paper_dir, backend=_StubBackend()
    )

    assert inventory["figure_count"] == 2
    assert [item["source_role"] for item in inventory["figures"]] == [
        "main_pdf", "si_pdf",
    ]
    assert [item["doc_type"] for item in inventory["figures"]] == ["MAIN", "SI"]
    assert all(item["page_number"] == 1 for item in inventory["figures"])
    assert all(len(item["bbox_pdf_pt"]) == 4 for item in inventory["figures"])
    assert all((paper_dir / item["image_path"]).is_file()
               for item in inventory["figures"])
    assert inventory["media_assets"][0]["asset_type"] == "figure"
    assert inventory["media_assets"][1]["doc_type"] == "SI"
    assert (paper_dir / "figure_inventory.json").is_file()

    # The normal pipeline inventory loader verifies these image paths against
    # the package snapshot, matching the legacy preprocessed figure contract.
    snapshot = snapshot_paper(paper_dir, tmp_path / "input")
    from scientific_figure_data.pipeline import _inventory

    figures, inventory_path = _inventory(paper_dir, snapshot)
    assert inventory_path == paper_dir / "figure_inventory.json"
    assert len(figures) == 2
    assert {item["image_asset_status"] for item in figures} == {
        "LOCAL_PATH_HASH_VERIFIED",
    }
    assert {item["doc_type"] for item in figures} == {"MAIN", "SI"}


def test_adapter_exposes_opt_in_raw_pdf_entry_point_without_changing_defaults(
    tmp_path: Path,
):
    main_pdf = _write_pdf(tmp_path / "main.pdf", "main")
    output_dir = tmp_path / "package"

    result = build_raw_pdf_inventory(
        main_pdf, [], output_dir, backend=_StubBackend()
    )

    assert result["figure_count"] == 1
    assert result["figures"][0]["source_role"] == "main_pdf"
    assert (output_dir / "figure_inventory.json").is_file()


def test_caption_nearest_neighbor_accepts_at_most_35_points():
    figure = (10.0, 20.0, 110.0, 120.0)
    close_caption = {"text": "Fig. 1. Close caption", "bbox": (10, 155, 110, 170)}
    distant_caption = {"text": "Figure 2. Distant caption", "bbox": (10, 156, 110, 171)}

    matches = _pair_captions_to_figures(
        [figure, figure],
        [close_caption, distant_caption],
        max_distance_pt=35.0,
    )

    assert matches[0] == ("Fig. 1. Close caption", 35.0)
    assert matches[1] == (None, None)


@pytest.mark.parametrize(
    "caption",
    [
        "Fig. 1. A caption",
        "Figure 2. A caption",
        "Scheme 3. A caption",
        "Chart 4. A caption",
        "S1. Supporting caption",
    ],
)
def test_caption_prefix_recognition(caption: str):
    from scientific_figure_data.pdf_layout_adapter import _CAPTION_PREFIX_RE

    assert _CAPTION_PREFIX_RE.match(caption)


def test_caption_pairing_supports_caption_above_figure():
    matches = _pair_captions_to_figures(
        [(10.0, 80.0, 100.0, 180.0)],
        [{"text": "Chart 1. Above", "bbox": (10.0, 55.0, 100.0, 70.0)}],
        max_distance_pt=35.0,
    )

    assert matches == [("Chart 1. Above", 10.0)]


def test_vector_drawing_detection_uses_figure_region_intersection():
    page = SimpleNamespace(get_drawings=lambda: [
        {"rect": (20.0, 20.0, 40.0, 40.0)},
        {"rect": (300.0, 300.0, 320.0, 320.0)},
    ])

    assert _has_vector_drawings(page, (10.0, 10.0, 80.0, 80.0))
    assert not _has_vector_drawings(page, (100.0, 100.0, 180.0, 180.0))


class _FakeRect:
    def __init__(self, *values):
        self.x0, self.y0, self.x1, self.y1 = values


class _FakePixmap:
    def save(self, path: str) -> None:
        Path(path).write_bytes(b"fake-rendered-png")


class _FakePage:
    rect = _FakeRect(0.0, 0.0, 612.0, 792.0)

    def get_pixmap(self, **kwargs):
        return _FakePixmap()

    def get_text(self, mode: str):
        assert mode == "dict"
        return {"blocks": [{
            "type": 0,
            "bbox": (30.0, 168.0, 225.0, 188.0),
            "lines": [{"spans": [{"text": "Figure 1. Nearby caption"}]}],
        }]}

    def get_drawings(self):
        return [{"rect": _FakeRect(40.0, 40.0, 90.0, 90.0)}]


class _FakeDocument:
    def __iter__(self):
        return iter([_FakePage()])

    def close(self):
        return None


class _FakeTensor(list):
    def cpu(self):
        return self


class _FakeModel:
    names = {0: "figure"}

    def predict(self, image_path: str, **kwargs):
        assert Path(image_path).is_file()
        assert kwargs["device"] == "cpu"
        boxes = SimpleNamespace(
            xyxy=_FakeTensor([[100.0, 100.0, 700.0, 500.0]]),
            cls=_FakeTensor([0]),
            conf=_FakeTensor([0.93]),
        )
        return [SimpleNamespace(boxes=boxes, names=self.names)]


def test_yolo_backend_renders_crops_pairs_caption_and_marks_vector_drawings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    fake_fitz = SimpleNamespace(
        open=lambda _path: _FakeDocument(),
        Matrix=lambda x, y: (x, y),
        Rect=lambda *values: _FakeRect(*values),
    )
    fake_doclayout = SimpleNamespace(YOLOv10=object)
    monkeypatch.setitem(sys.modules, "fitz", fake_fitz)
    monkeypatch.setitem(sys.modules, "doclayout_yolo", fake_doclayout)
    pdf_path = _write_pdf(tmp_path / "main.pdf", "fake backend")
    output_dir = tmp_path / "out"

    records = DocLayoutYoloPyMuPdfBackend(
        dpi=220, model=_FakeModel()
    ).extract_pdf(pdf_path, "main_pdf", 0, output_dir)

    assert len(records) == 1
    assert records[0].caption == "Figure 1. Nearby caption"
    assert records[0].caption_distance_pt is not None
    assert records[0].caption_distance_pt <= 35.0
    assert records[0].has_vector_drawings is True
    assert records[0].confidence == pytest.approx(0.93)
    assert (output_dir / records[0].image_path).is_file()


def test_missing_yolo_dependencies_raise_actionable_error(
    monkeypatch: pytest.MonkeyPatch,
):
    from scientific_figure_data import pdf_layout_adapter

    original_import = pdf_layout_adapter.importlib.import_module

    def fake_import(name: str):
        if name == "fitz":
            return object()
        if name == "doclayout_yolo":
            raise ModuleNotFoundError("not installed")
        return original_import(name)

    monkeypatch.setattr(pdf_layout_adapter.importlib, "import_module", fake_import)

    with pytest.raises(RuntimeError, match=r"\[layout-yolo\]"):
        DocLayoutYoloPyMuPdfBackend._load_dependencies()



def test_default_yolo_weights_use_hub_cache_pt_with_local_yolo_constructor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    from scientific_figure_data import pdf_layout_adapter

    cached_model = tmp_path / "doclayout_yolo_docstructbench_imgsz1024.pt"
    cached_model.write_bytes(b"official-model-weights")
    calls = {}

    def fake_hf_hub_download(*, repo_id: str, filename: str) -> str:
        calls["repo_id"] = repo_id
        calls["filename"] = filename
        return str(cached_model)

    class FakeYOLOv10:
        def __init__(self, model_path: str):
            calls["model_path"] = model_path

    monkeypatch.setattr(
        pdf_layout_adapter.importlib,
        "import_module",
        lambda name: (
            SimpleNamespace(hf_hub_download=fake_hf_hub_download)
            if name == "huggingface_hub"
            else __import__(name)
        ),
    )
    backend = DocLayoutYoloPyMuPdfBackend()
    model = backend._get_model(SimpleNamespace(YOLOv10=FakeYOLOv10))

    assert isinstance(model, FakeYOLOv10)
    assert calls == {
        "repo_id": "juliozhao/DocLayout-YOLO-DocStructBench",
        "filename": "doclayout_yolo_docstructbench_imgsz1024.pt",
        "model_path": str(cached_model),
    }


def test_explicit_yolo_model_path_still_bypasses_hub_download(
    tmp_path: Path,
):
    model_path = tmp_path / "caller-provided.pt"
    model_path.write_bytes(b"caller-model")

    class FakeYOLOv10:
        def __init__(self, path: str):
            self.path = path

    model = DocLayoutYoloPyMuPdfBackend(
        model_path=model_path
    )._get_model(SimpleNamespace(YOLOv10=FakeYOLOv10))

    assert model.path == str(model_path)


def test_inventory_media_asset_hash_matches_saved_image(tmp_path: Path):
    main_pdf = _write_pdf(tmp_path / "main.pdf", "hash")
    inventory = extract_figures_from_pdfs(
        main_pdf, [], tmp_path / "out", backend=_StubBackend()
    )
    image_path = tmp_path / "out" / inventory["media_assets"][0]["relative_path"]
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()

    assert inventory["media_assets"][0]["sha256"] == digest
    assert inventory["figures"][0]["image_path"] == inventory["media_assets"][0][
        "relative_path"
    ]
    assert json.loads(
        (tmp_path / "out" / "figure_inventory.json").read_text(encoding="utf-8")
    )["figures"][0]["figure_id"] == inventory["figures"][0]["figure_id"]


def test_invalid_dpi_is_rejected_before_backend_use():
    with pytest.raises(ValueError, match="at least 200"):
        DocLayoutYoloPyMuPdfBackend(dpi=199)
