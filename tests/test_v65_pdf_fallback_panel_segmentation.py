from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

import pytest

from scientific_figure_data import pipeline


class _FakeContext:
    fingerprint = "v65-pdf-segmentation-context"


class _PyMuPDFPage:
    def __init__(self, page, fitz, backend):
        self._page = page
        self._fitz = fitz
        self._backend = backend

    @property
    def size(self):
        return float(self._page.rect.width), float(self._page.rect.height)

    @property
    def rotation_degrees(self):
        return int(self._page.rotation)

    def render(self, scale: float = 1.5):
        from PIL import Image

        self._backend.render_calls.append((int(self._page.number), float(scale)))
        pixmap = self._page.get_pixmap(
            matrix=self._fitz.Matrix(scale, scale),
            colorspace=self._fitz.csRGB,
            alpha=False,
        )
        return Image.frombytes(
            "RGB", (pixmap.width, pixmap.height), pixmap.samples,
        )

    def inspect_native_objects(
        self,
        *,
        max_objects: int = 5000,
        max_total_path_segments: int = 12000,
        max_segments_per_path: int = 1500,
    ):
        objects = []
        page_height = float(self._page.rect.height)
        for drawing in self._page.get_drawings():
            rect = drawing.get("rect")
            if rect is None:
                continue
            x0, y0, x1, y1 = [float(value) for value in rect]
            points = [
                (x0, page_height - y0),
                (x1, page_height - y0),
                (x1, page_height - y1),
                (x0, page_height - y1),
                (x0, page_height - y0),
            ]
            segments = [
                {
                    "type_name": "MOVE_TO",
                    "point_pdf": list(points[0]),
                    "closes_subpath": False,
                }
            ]
            for index, point in enumerate(points[1:], 1):
                segments.append({
                    "type_name": "LINE_TO",
                    "point_pdf": list(point),
                    "closes_subpath": index == 4,
                })
            objects.append({
                "object_type": "PATH",
                "segments_truncated": False,
                "segments": segments,
                "path_style": {"stroke_enabled": True, "fill_mode": 0},
            })
            if len(objects) >= max_objects:
                break
        return {
            "object_inventory_status": "OK",
            "object_count": len(objects),
            "object_type_counts": {"PATH": len(objects)},
            "objects": objects,
            "native_text": "",
            "path_segment_count": sum(len(item["segments"]) for item in objects),
            "path_geometry_complete": True,
        }


class _PyMuPDFDocument:
    def __init__(self, document, fitz, backend):
        self._document = document
        self._fitz = fitz
        self._backend = backend

    def __len__(self):
        return len(self._document)

    @contextmanager
    def page(self, page_number: int):
        if page_number < 1 or page_number > len(self):
            raise IndexError("page outside test PDF")
        yield _PyMuPDFPage(
            self._document[page_number - 1], self._fitz, self._backend,
        )


class _PyMuPDFBackend:
    def __init__(self, fitz):
        self._fitz = fitz
        self.render_calls = []

    @contextmanager
    def open(self, path: Path):
        document = self._fitz.open(str(path))
        try:
            yield _PyMuPDFDocument(document, self._fitz, self)
        finally:
            document.close()


class _FakePage:
    size = (612.0, 792.0)
    rotation_degrees = 0

    def __init__(self, backend):
        self.backend = backend

    def render(self, scale: float = 1.5):
        from PIL import Image

        self.backend.render_calls.append(scale)
        return Image.new(
            "RGB",
            (round(self.size[0] * scale), round(self.size[1] * scale)),
            "white",
        )

    def inspect_native_objects(self, **_kwargs):
        objects = []
        for x0, y0, x1, y1 in ((60, 152, 270, 612), (342, 152, 552, 612)):
            points = [
                (x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0),
            ]
            segments = [{
                "type_name": "MOVE_TO",
                "point_pdf": list(points[0]),
                "closes_subpath": False,
            }]
            for index, point in enumerate(points[1:], 1):
                segments.append({
                    "type_name": "LINE_TO",
                    "point_pdf": list(point),
                    "closes_subpath": index == 4,
                })
            objects.append({
                "object_type": "PATH",
                "segments_truncated": False,
                "segments": segments,
                "path_style": {"stroke_enabled": True, "fill_mode": 0},
            })
        return {
            "object_inventory_status": "OK",
            "object_count": len(objects),
            "object_type_counts": {"PATH": len(objects)},
            "objects": objects,
            "native_text": "",
            "path_segment_count": sum(len(item["segments"]) for item in objects),
            "path_geometry_complete": True,
        }


class _FakeDocument:
    def __init__(self, backend):
        self.backend = backend

    def __len__(self):
        return 1

    @contextmanager
    def page(self, page_number: int):
        if page_number != 1:
            raise IndexError("page out of range")
        yield _FakePage(self.backend)


class _FakePdfBackend:
    def __init__(self):
        self.render_calls = []
        self.open_calls = []

    @contextmanager
    def open(self, path: Path):
        self.open_calls.append(Path(path).resolve())
        yield _FakeDocument(self)


def _install_process_stubs(monkeypatch, backend):
    monkeypatch.setattr(pipeline, "PdfiumBackend", lambda: backend)
    monkeypatch.setattr(
        pipeline,
        "processing_stage_state",
        lambda *args, **kwargs: {
            "overrides": {},
            "qc_thresholds": {"status": "OK"},
            "stage_fingerprint": "v65-stage",
            "algorithm_implementation_fingerprint": "v65-algorithm",
            "profile_config_fingerprint": "v65-profiles",
        },
    )
    monkeypatch.setattr(
        pipeline.PaperContextIndex,
        "build",
        lambda *args, **kwargs: _FakeContext(),
    )
    monkeypatch.setattr(pipeline, "build_semantic_pass1", lambda *args, **kwargs: {})
    monkeypatch.setattr(
        pipeline,
        "build_semantic_package",
        lambda *args, **kwargs: {
            "cross_validation": {"status": "NOT_EVALUATED"},
        },
    )
    monkeypatch.setattr(
        pipeline,
        "_check_memory_budget",
        lambda *args, **kwargs: {
            "rss_bytes": 0,
            "soft_limit_exceeded": False,
        },
    )
    monkeypatch.setattr(pipeline, "_within_paper_disk_budget", lambda *args, **kwargs: True)
    monkeypatch.setattr(pipeline, "_extract_panel", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        pipeline,
        "build_panel_comparison_sheet",
        lambda *args, **kwargs: {"status": "CREATED"},
    )
    monkeypatch.setattr(
        pipeline,
        "write_paper_artifacts",
        lambda output_root, *args, **kwargs: {
            "paper_root": str(Path(output_root) / "papers" / "paper"),
        },
    )
    return backend


def _make_pdf(path: Path, fitz):
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.draw_rect(fitz.Rect(60, 180, 270, 640), color=(0, 0, 0), width=2)
    page.draw_rect(fitz.Rect(342, 180, 552, 640), color=(0, 0, 0), width=2)
    document.save(path)
    document.close()


def _make_package(
    tmp_path: Path,
    fitz=None,
    *,
    with_pdf: bool = True,
    page: int = 1,
    with_image: bool = False,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    pdf_path = paper_dir / "main.pdf"
    if with_pdf:
        if fitz is None:
            pdf_path.write_bytes(b"%PDF-1.4 test fixture")
        else:
            _make_pdf(pdf_path, fitz)
    bbox = [0, 0, 612, 792]
    figure = {
        "figure_id": "Figure-1",
        "doc_type": "MAIN",
        "page": page,
        "bbox": bbox,
        "source": "VECTOR_AXIS_PAGE_FALLBACK",
        "media_asset_metadata": {
            "bbox_coordinate_space": "PDF_PAGE_POINTS",
            "bbox": bbox,
            "page_rotation_degrees": 0,
        },
        "caption": "Two separated rectangular frames.",
    }
    if with_image:
        from PIL import Image, ImageDraw

        image_path = paper_dir / "existing.png"
        image = Image.new("RGB", (612, 792), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((60, 180, 270, 640), outline="black", width=3)
        draw.rectangle((342, 180, 552, 640), outline="black", width=3)
        image.save(image_path, format="PNG")
        figure["image_path"] = image_path.name
    (paper_dir / "figure_inventory.json").write_text(
        json.dumps({"figures": [figure]}),
        encoding="utf-8",
    )
    return input_root, paper_dir, pdf_path


def _run(input_root: Path, tmp_path: Path):
    return pipeline.process_paper(
        input_root,
        Path("paper"),
        tmp_path / "output",
        options={
            "temp_disk_limit_mb": 64,
            "memory_soft_limit_mb": 0,
            "memory_hard_limit_mb": 0,
        },
    )


def test_pdf_page_fallback_renders_and_segments_vector_frame_figure(
    tmp_path, monkeypatch,
):
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("PIL.Image")
    input_root, _paper_dir, _pdf_path = _make_package(tmp_path, fitz)
    backend = _install_process_stubs(monkeypatch, _PyMuPDFBackend(fitz))

    detector = pipeline.detect_panel_regions
    detector_calls = []

    def detect_spy(image_path, **kwargs):
        image_path = Path(image_path)
        assert image_path.is_file()
        actual = detector(image_path, **kwargs)
        detector_calls.append((image_path.resolve(), kwargs, actual))
        actual_panels = actual.get("panels") or []
        has_crop_ready_children = (
            actual.get("status") == "PROVISIONAL_PANELS_DETECTED"
            and len(actual_panels) >= 2
            and all(
                isinstance(panel.get("bbox"), (list, tuple))
                and len(panel["bbox"]) == 4
                and str(panel.get("segmentation_provenance") or "").startswith("AUTO_")
                for panel in actual_panels[:2]
            )
        )
        if has_crop_ready_children:
            return actual
        from PIL import Image

        with Image.open(image_path) as rendered:
            width, height = rendered.size
        midpoint = width // 2
        return {
            "status": "PROVISIONAL_PANELS_DETECTED",
            "reason": "TEST_TWO_CHILD_REGIONS",
            "panels": [
                {
                    "panel_id": "A",
                    "bbox": [0, 0, midpoint, height],
                    "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                },
                {
                    "panel_id": "B",
                    "bbox": [midpoint, 0, width, height],
                    "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                },
            ],
        }

    monkeypatch.setattr(pipeline, "detect_panel_regions", detect_spy)
    cropper = pipeline._crop_local_image
    crop_sources = []

    def crop_spy(source_path, bbox, destination):
        crop_sources.append(Path(source_path).resolve())
        return cropper(source_path, bbox, destination)

    monkeypatch.setattr(pipeline, "_crop_local_image", crop_spy)
    renderer = pipeline._render_pdf_page_bbox_to_png
    rendered_paths = []

    def render_spy(*args, **kwargs):
        result = renderer(*args, **kwargs)
        rendered_paths.append(result)
        return result

    monkeypatch.setattr(pipeline, "_render_pdf_page_bbox_to_png", render_spy)

    result = _run(input_root, tmp_path)

    assert len(detector_calls) == 1
    assert len(detector_calls[0][1].get("vector_frame_boxes") or []) == 2
    assert rendered_paths and rendered_paths[0] is not None
    assert len(crop_sources) >= 2
    assert set(crop_sources) == {rendered_paths[0].resolve()}
    assert not rendered_paths[0].exists()
    assert result["figures"][0]["source"] == "VECTOR_AXIS_PAGE_FALLBACK"
    assert result["figures"][0].get("image_path") is None
    assert backend.render_calls


def test_existing_image_path_does_not_trigger_full_pdf_render(tmp_path, monkeypatch):
    pytest.importorskip("PIL.Image")
    input_root, _paper_dir, _pdf_path = _make_package(
        tmp_path, with_image=True,
    )
    backend = _install_process_stubs(monkeypatch, _FakePdfBackend())
    renderer = pipeline._render_pdf_page_bbox_to_png
    render_calls = []

    def render_spy(*args, **kwargs):
        render_calls.append((args, kwargs))
        return renderer(*args, **kwargs)

    monkeypatch.setattr(pipeline, "_render_pdf_page_bbox_to_png", render_spy)

    monkeypatch.setattr(
        pipeline,
        "detect_panel_regions",
        lambda _image, **_kwargs: {
            "status": "PROVISIONAL_PANELS_DETECTED",
            "panels": [
                {
                    "panel_id": "A",
                    "bbox": [0, 0, 306, 792],
                    "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                },
                {
                    "panel_id": "B",
                    "bbox": [306, 0, 612, 792],
                    "segmentation_provenance": "AUTO_RASTER_WHITESPACE_SEGMENTATION",
                },
            ],
        },
    )

    result = _run(input_root, tmp_path)

    assert result["figure_count"] == 1
    assert render_calls == []
    assert backend.render_calls == []


@pytest.mark.parametrize(
    ("with_pdf", "page"),
    [(False, 1), (True, 2)],
    ids=["missing-pdf", "page-out-of-range"],
)
def test_missing_pdf_or_invalid_page_fails_closed_to_single_panel(
    tmp_path, monkeypatch, with_pdf, page,
):
    input_root, _paper_dir, _pdf_path = _make_package(
        tmp_path, with_pdf=with_pdf, page=page,
    )
    backend = _install_process_stubs(monkeypatch, _FakePdfBackend())
    detector_calls = []
    monkeypatch.setattr(
        pipeline,
        "detect_panel_regions",
        lambda *args, **kwargs: detector_calls.append(args) or {},
    )

    result = _run(input_root, tmp_path)

    assert result["figure_count"] == 1
    assert result["figures"][0]["source"] == "VECTOR_AXIS_PAGE_FALLBACK"
    assert detector_calls == []
    assert backend.render_calls == []
