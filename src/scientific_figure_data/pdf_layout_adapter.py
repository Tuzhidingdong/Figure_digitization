from __future__ import annotations

import hashlib
import importlib
import json
import math
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Literal, Protocol, runtime_checkable

SourceRole = Literal["main_pdf", "si_pdf"]
_CAPTION_PREFIX_RE = re.compile(
    r"^(?:(?:(?:supplementary|supporting|extended\s+data)\s+)?"
    r"(?:fig(?:ure)?|scheme|chart)\.?\s*[A-Z]?\d+(?:[.-]\d+)*(?:[A-Z])?"
    r"|S\d+(?:\.\d+)*)(?=\s|[.:)]|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class PdfFigureRecord:
    """Backend-independent figure evidence expressed in PDF-point coordinates."""

    figure_id: str
    source_role: SourceRole
    page_number: int
    bbox_pdf_pt: tuple[float, float, float, float]
    image_path: str
    caption: str | None
    caption_distance_pt: float | None
    has_vector_drawings: bool
    backend_name: str
    confidence: float | None

    def __post_init__(self) -> None:
        if self.source_role not in {"main_pdf", "si_pdf"}:
            raise ValueError("source_role must be 'main_pdf' or 'si_pdf'")
        if self.page_number < 1:
            raise ValueError("page_number must be a 1-based positive integer")
        if len(self.bbox_pdf_pt) != 4:
            raise ValueError("bbox_pdf_pt must contain x0, y0, x1, y1")
        x0, y0, x1, y1 = self.bbox_pdf_pt
        if not all(math.isfinite(value) for value in (x0, y0, x1, y1)):
            raise ValueError("bbox_pdf_pt coordinates must be finite")
        if x1 <= x0 or y1 <= y0:
            raise ValueError("bbox_pdf_pt must have positive width and height")


@runtime_checkable
class PdfLayoutBackend(Protocol):
    """Protocol implemented by PDF layout engines."""

    name: str

    def extract_pdf(
        self,
        pdf_path: Path,
        source_role: SourceRole,
        source_index: int,
        output_dir: Path,
    ) -> list[PdfFigureRecord]:
        """Extract figure records and write their image files below output_dir."""


def _rect_values(rect: Any) -> tuple[float, float, float, float]:
    if hasattr(rect, "x0"):
        return (
            float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1),
        )
    values = tuple(float(value) for value in rect)
    if len(values) != 4:
        raise ValueError("A rectangle must contain four coordinates")
    return values  # type: ignore[return-value]


def _rectangles_intersect(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return (
        first[0] < second[2]
        and first[2] > second[0]
        and first[1] < second[3]
        and first[3] > second[1]
    )


def _has_vector_drawings(page: Any, figure_bbox: Any) -> bool:
    """Return whether any native PDF drawing intersects the supplied figure box."""
    target = _rect_values(figure_bbox)
    for drawing in page.get_drawings() or []:
        drawing_rect = drawing.get("rect") if isinstance(drawing, dict) else None
        if drawing_rect is not None and _rectangles_intersect(
            target, _rect_values(drawing_rect)
        ):
            return True
    return False


def _caption_text_blocks(page: Any) -> list[dict[str, Any]]:
    """Return text blocks with recognized, generic figure-caption prefixes."""
    payload = page.get_text("dict") or {}
    candidates: list[dict[str, Any]] = []
    for block in payload.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        lines = block.get("lines", [])
        text = " ".join(
            "".join(str(span.get("text", "")) for span in line.get("spans", []))
            for line in lines
        ).strip()
        if not text or not _CAPTION_PREFIX_RE.match(text):
            continue
        bbox = block.get("bbox")
        if bbox is None:
            continue
        candidates.append({"text": text, "bbox": _rect_values(bbox)})
    return candidates


def _caption_distance(
    figure_bbox: tuple[float, float, float, float],
    caption_bbox: tuple[float, float, float, float],
) -> float | None:
    """Return the edge distance for a nearby caption above or below a figure."""
    fx0, fy0, fx1, fy1 = figure_bbox
    cx0, cy0, cx1, cy1 = caption_bbox
    horizontal_gap = max(fx0 - cx1, cx0 - fx1, 0.0)

    if cy1 <= fy0:
        vertical_gap = fy0 - cy1
    elif cy0 >= fy1:
        vertical_gap = cy0 - fy1
    else:
        # Layout detectors can make adjacent caption boxes overlap a figure edge
        # by a few points. Only tolerate this when the caption is horizontally
        # aligned and remains confined to a small top/bottom edge region.
        if horizontal_gap > 0.0:
            return None

        figure_height = fy1 - fy0
        caption_height = cy1 - cy0
        overlap = min(fy1, cy1) - max(fy0, cy0)
        overlap_limit = min(36.0, 0.25 * figure_height)
        center_y = (cy0 + cy1) / 2.0
        middle_y = (fy0 + fy1) / 2.0
        in_top_edge_band = center_y <= fy0 + 0.20 * figure_height
        in_bottom_edge_band = center_y >= fy1 - 0.20 * figure_height
        does_not_cover_middle = not (cy0 <= middle_y <= cy1)

        lightly_overlapping_edge = (
            overlap <= overlap_limit
            and caption_height <= overlap_limit
            and (in_top_edge_band or in_bottom_edge_band)
            and does_not_cover_middle
        )
        entirely_in_edge_band = (
            (
                fy0 <= cy0
                and cy1 <= fy0 + 0.20 * figure_height
            )
            or (
                fy1 - 0.20 * figure_height <= cy0
                and cy1 <= fy1
            )
        ) and does_not_cover_middle

        if not (lightly_overlapping_edge or entirely_in_edge_band):
            return None
        vertical_gap = 0.0

    return math.hypot(vertical_gap, horizontal_gap)


def _pair_captions_to_figures(
    figure_bboxes: list[tuple[float, float, float, float]],
    caption_candidates: list[dict[str, Any]],
    max_distance_pt: float = 72.0,
) -> list[tuple[str | None, float | None]]:
    """Greedily assign each nearby caption to at most one figure, nearest first."""
    matches: list[tuple[str | None, float | None]] = [
        (None, None) for _ in figure_bboxes
    ]
    pairs: list[tuple[float, int, int, str]] = []
    for figure_index, figure_bbox in enumerate(figure_bboxes):
        for caption_index, candidate in enumerate(caption_candidates):
            distance = _caption_distance(
                figure_bbox, _rect_values(candidate["bbox"])
            )
            if distance is None or distance > max_distance_pt:
                continue
            text = str(candidate.get("text") or "").strip()
            if text:
                pairs.append((distance, figure_index, caption_index, text))
    used_figures: set[int] = set()
    used_captions: set[int] = set()
    for distance, figure_index, caption_index, text in sorted(pairs):
        if figure_index in used_figures or caption_index in used_captions:
            continue
        matches[figure_index] = (text, distance)
        used_figures.add(figure_index)
        used_captions.add(caption_index)
    return matches


def _tensor_values(value: Any) -> list[Any]:
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "tolist"):
        value = value.tolist()
    return list(value) if value is not None else []


def _class_name(names: Any, class_id: Any) -> str:
    if isinstance(names, dict):
        return str(names.get(int(class_id), names.get(str(int(class_id)), "")))
    if isinstance(names, (list, tuple)):
        index = int(class_id)
        return str(names[index]) if 0 <= index < len(names) else ""
    return ""


def _figure_detections(result: Any, model: Any) -> list[tuple[list[float], float | None]]:
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return []
    xyxy = _tensor_values(getattr(boxes, "xyxy", []))
    classes = _tensor_values(getattr(boxes, "cls", []))
    confidences = _tensor_values(getattr(boxes, "conf", []))
    names = getattr(result, "names", None) or getattr(model, "names", None)
    detections: list[tuple[list[float], float | None]] = []
    for index, coordinates in enumerate(xyxy):
        class_id = classes[index] if index < len(classes) else -1
        label = _class_name(names, class_id).casefold().replace("_", " ")
        if label not in {"figure", "picture", "image"}:
            continue
        if len(coordinates) != 4:
            continue
        bbox = [float(value) for value in coordinates]
        confidence = (
            float(confidences[index]) if index < len(confidences) else None
        )
        detections.append((bbox, confidence))
    return detections


def _figure_prefix(source_role: SourceRole, source_index: int) -> str:
    if source_role == "main_pdf":
        return "MAIN"
    return f"SI_{source_index:02d}"


def _image_relative_path(
    source_role: SourceRole,
    source_index: int,
    page_number: int,
    figure_index: int,
) -> Path:
    folder = "main_pdf" if source_role == "main_pdf" else f"si_pdf_{source_index:02d}"
    prefix = _figure_prefix(source_role, source_index)
    filename = f"{prefix}_FIG_P{page_number:04d}_{figure_index:03d}.png"
    return Path("figures") / folder / filename


class DocLayoutYoloPyMuPdfBackend:
    """DocLayout-YOLO layout detection with PyMuPDF rendering and caption pairing."""

    name = "doclayout-yolo+pymupdf"

    def __init__(
        self,
        dpi: int = 220,
        caption_distance_pt: float = 72.0,
        confidence_threshold: float = 0.20,
        model_name: str = "juliozhao/DocLayout-YOLO-DocStructBench",
        model_path: str | Path | None = None,
        device: str = "cpu",
        model: Any | None = None,
    ) -> None:
        if dpi < 200:
            raise ValueError("dpi must be at least 200")
        if caption_distance_pt < 0:
            raise ValueError("caption_distance_pt must be non-negative")
        self.dpi = int(dpi)
        self.caption_distance_pt = float(caption_distance_pt)
        self.confidence_threshold = float(confidence_threshold)
        self.model_name = model_name
        self.model_path = Path(model_path) if model_path is not None else None
        self.device = device
        self.model = model

    @staticmethod
    def _load_dependencies() -> tuple[Any, Any]:
        try:
            fitz = importlib.import_module("fitz")
        except ImportError as exc:
            raise RuntimeError(
                "PyMuPDF is required by the DocLayout-YOLO backend. "
                'Install it with pip install -e ".[layout-yolo]".'
            ) from exc
        try:
            doclayout = importlib.import_module("doclayout_yolo")
        except ImportError as exc:
            raise RuntimeError(
                "DocLayout-YOLO is not installed. "
                'Install it with pip install -e ".[layout-yolo]".'
            ) from exc
        return fitz, doclayout

    def _get_model(self, doclayout: Any) -> Any:
        if self.model is not None:
            return self.model
        yolo_class = getattr(doclayout, "YOLOv10", None)
        if yolo_class is None:
            raise RuntimeError(
                "The installed doclayout_yolo package does not expose YOLOv10; "
                "upgrade the optional layout-yolo dependency."
            )
        if self.model_path is not None:
            self.model = yolo_class(str(self.model_path))
        else:
            try:
                huggingface_hub = importlib.import_module("huggingface_hub")
                hf_hub_download = getattr(huggingface_hub, "hf_hub_download")
            except (ImportError, AttributeError) as exc:
                raise RuntimeError(
                    "huggingface-hub is required to load the default DocLayout-YOLO weights. "
                    'Install it with pip install -e ".[layout-yolo]".'
                ) from exc
            try:
                local_model_path = hf_hub_download(
                    repo_id=self.model_name,
                    filename="doclayout_yolo_docstructbench_imgsz1024.pt",
                )
            except Exception as exc:
                raise RuntimeError(
                    "Could not download the official DocLayout-YOLO DocStructBench weights."
                ) from exc
            self.model = yolo_class(str(local_model_path))
        return self.model

    def extract_pdf(
        self,
        pdf_path: Path,
        source_role: SourceRole,
        source_index: int,
        output_dir: Path,
    ) -> list[PdfFigureRecord]:
        fitz, doclayout = self._load_dependencies()
        model = self._get_model(doclayout)
        output_dir.mkdir(parents=True, exist_ok=True)
        document = fitz.open(str(pdf_path))
        records: list[PdfFigureRecord] = []
        scale = self.dpi / 72.0
        matrix = fitz.Matrix(scale, scale)
        try:
            for page_index, page in enumerate(document, start=1):
                with tempfile.NamedTemporaryFile(
                    suffix=".png", prefix="pdf-layout-", dir=output_dir, delete=False
                ) as temporary:
                    rendered_path = Path(temporary.name)
                try:
                    page.get_pixmap(matrix=matrix, alpha=False).save(str(rendered_path))
                    predictions = model.predict(
                        str(rendered_path),
                        imgsz=1024,
                        conf=self.confidence_threshold,
                        device=self.device,
                    )
                finally:
                    rendered_path.unlink(missing_ok=True)
                if not predictions:
                    continue
                detections = _figure_detections(predictions[0], model)
                page_rect = _rect_values(page.rect)
                page_width = page_rect[2] - page_rect[0]
                page_height = page_rect[3] - page_rect[1]
                normalized_boxes: list[tuple[list[float], float | None]] = []
                for pixel_bbox, confidence in detections:
                    bbox = [
                        max(0.0, min(page_width, pixel_bbox[0] / scale)),
                        max(0.0, min(page_height, pixel_bbox[1] / scale)),
                        max(0.0, min(page_width, pixel_bbox[2] / scale)),
                        max(0.0, min(page_height, pixel_bbox[3] / scale)),
                    ]
                    if bbox[2] > bbox[0] and bbox[3] > bbox[1]:
                        normalized_boxes.append((bbox, confidence))
                normalized_boxes.sort(key=lambda item: (item[0][1], item[0][0]))
                bboxes = [tuple(item[0]) for item in normalized_boxes]
                captions = _pair_captions_to_figures(
                    bboxes,
                    _caption_text_blocks(page),
                    max_distance_pt=self.caption_distance_pt,
                )
                for figure_index, ((bbox, confidence), caption_match) in enumerate(
                    zip(normalized_boxes, captions), start=1
                ):
                    relative_image = _image_relative_path(
                        source_role, source_index, page_index, figure_index
                    )
                    image_file = output_dir / relative_image
                    image_file.parent.mkdir(parents=True, exist_ok=True)
                    page.get_pixmap(
                        matrix=matrix,
                        clip=fitz.Rect(*bbox),
                        alpha=False,
                    ).save(str(image_file))
                    caption, caption_distance = caption_match
                    records.append(PdfFigureRecord(
                        figure_id=(
                            f"{_figure_prefix(source_role, source_index)}_"
                            f"FIG_P{page_index:04d}_{figure_index:03d}"
                        ),
                        source_role=source_role,
                        page_number=page_index,
                        bbox_pdf_pt=tuple(float(value) for value in bbox),
                        image_path=relative_image.as_posix(),
                        caption=caption,
                        caption_distance_pt=caption_distance,
                        has_vector_drawings=_has_vector_drawings(page, bbox),
                        backend_name=self.name,
                        confidence=confidence,
                    ))
        finally:
            close = getattr(document, "close", None)
            if callable(close):
                close()
        return records


class DoclingBackend:
    """MIT-licensed Docling fallback emitting the same figure inventory records."""

    name = "docling"

    def __init__(self, dpi: int = 220, converter: Any | None = None) -> None:
        if dpi < 200:
            raise ValueError("dpi must be at least 200")
        self.dpi = int(dpi)
        self.converter = converter

    @staticmethod
    def _load_dependencies() -> tuple[Any, Any, Any, Any]:
        try:
            converter_module = importlib.import_module("docling.document_converter")
            base_models = importlib.import_module("docling.datamodel.base_models")
            pipeline_options = importlib.import_module(
                "docling.datamodel.pipeline_options"
            )
        except ImportError as exc:
            raise RuntimeError(
                "Docling is not installed. "
                'Install it with pip install -e ".[layout-docling]".'
            ) from exc
        return (
            converter_module.DocumentConverter,
            converter_module.PdfFormatOption,
            base_models.InputFormat,
            pipeline_options.PdfPipelineOptions,
        )

    @staticmethod
    def _page_height(document: Any, page_number: int) -> float | None:
        pages = getattr(document, "pages", {})
        page = (
            pages.get(str(page_number)) or pages.get(page_number)
            if isinstance(pages, dict) else None
        )
        size = getattr(page, "size", None)
        height = getattr(size, "height", None)
        return float(height) if height is not None else None

    def extract_pdf(
        self,
        pdf_path: Path,
        source_role: SourceRole,
        source_index: int,
        output_dir: Path,
    ) -> list[PdfFigureRecord]:
        (
            converter_class, pdf_format_option, input_format, pipeline_options_class,
        ) = self._load_dependencies()
        if self.converter is None:
            options = pipeline_options_class()
            options.images_scale = self.dpi / 72.0
            options.generate_page_images = True
            options.generate_picture_images = True
            self.converter = converter_class(format_options={
                input_format.PDF: pdf_format_option(pipeline_options=options),
            })
        result = self.converter.convert(str(pdf_path))
        document = result.document
        pictures = getattr(document, "pictures", []) or []
        records: list[PdfFigureRecord] = []
        output_dir.mkdir(parents=True, exist_ok=True)
        for figure_index, picture in enumerate(pictures, start=1):
            provenance = getattr(picture, "prov", None) or []
            if not provenance:
                continue
            prov = provenance[0]
            page_number = int(getattr(prov, "page_no", 1) or 1)
            box = getattr(prov, "bbox", None)
            if box is None:
                continue
            x0 = float(getattr(box, "l"))
            y0 = float(getattr(box, "t"))
            x1 = float(getattr(box, "r"))
            y1 = float(getattr(box, "b"))
            origin = str(getattr(box, "coord_origin", "")).upper()
            if "BOTTOMLEFT" in origin:
                height = self._page_height(document, page_number)
                if height is not None:
                    y0, y1 = height - y1, height - y0
            bbox = (x0, y0, x1, y1)
            if x1 <= x0 or y1 <= y0:
                continue
            image = picture.get_image(document)
            if image is None:
                continue
            relative_image = _image_relative_path(
                source_role, source_index, page_number, figure_index
            )
            image_file = output_dir / relative_image
            image_file.parent.mkdir(parents=True, exist_ok=True)
            image.save(image_file, format="PNG")
            caption_method = getattr(picture, "caption_text", None)
            caption = caption_method(document) if callable(caption_method) else None
            records.append(PdfFigureRecord(
                figure_id=(
                    f"{_figure_prefix(source_role, source_index)}_"
                    f"FIG_P{page_number:04d}_{figure_index:03d}"
                ),
                source_role=source_role,
                page_number=page_number,
                bbox_pdf_pt=bbox,
                image_path=relative_image.as_posix(),
                caption=str(caption).strip() if caption else None,
                caption_distance_pt=None,
                has_vector_drawings=False,
                backend_name=self.name,
                confidence=None,
            ))
        return records


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _record_to_inventory_item(record: PdfFigureRecord) -> dict[str, Any]:
    item = asdict(record)
    bbox = [float(value) for value in record.bbox_pdf_pt]
    item.update({
        "doc_type": "MAIN" if record.source_role == "main_pdf" else "SI",
        "page": record.page_number,
        "bbox": bbox,
        "bounding_box": bbox,
        "coordinate_space": "PDF_POINTS_TOP_LEFT",
        "bbox_coordinate_space": "PDF_POINTS_TOP_LEFT",
        "extraction_method": record.backend_name,
    })
    item["bbox_pdf_pt"] = bbox
    return item


def extract_figures_from_pdfs(
    main_pdf: str | Path,
    si_pdfs: Iterable[str | Path] | None,
    output_dir: str | Path,
    backend: str | PdfLayoutBackend = "auto",
    *,
    dpi: int = 220,
    caption_distance_pt: float = 72.0,
    confidence_threshold: float = 0.20,
    model_name: str = "juliozhao/DocLayout-YOLO-DocStructBench",
    model_path: str | Path | None = None,
    device: str = "cpu",
) -> dict[str, Any]:
    """Extract MAIN and SI figures and write a downstream-compatible inventory.

    The returned mapping is also written to output_dir/figure_inventory.json.
    Image paths are relative to output_dir, so output_dir can be the paper package
    directory consumed by the existing adapter and pipeline.
    """
    main_path = Path(main_pdf).expanduser().resolve()
    if not main_path.is_file():
        raise FileNotFoundError(f"Main PDF does not exist: {main_path}")
    si_paths = [Path(value).expanduser().resolve() for value in (si_pdfs or [])]
    missing_si = [str(path) for path in si_paths if not path.is_file()]
    if missing_si:
        raise FileNotFoundError("SI PDF file(s) not found: " + ", ".join(missing_si))
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)

    selected: PdfLayoutBackend
    if not isinstance(backend, str):
        selected = backend
    elif backend.casefold() in {"auto", "yolo", "doclayout-yolo", "doclayout_yolo"}:
        yolo = DocLayoutYoloPyMuPdfBackend(
            dpi=dpi,
            caption_distance_pt=caption_distance_pt,
            confidence_threshold=confidence_threshold,
            model_name=model_name,
            model_path=model_path,
            device=device,
        )
        if backend.casefold() == "auto":
            try:
                yolo._load_dependencies()
                selected = yolo
            except RuntimeError as yolo_error:
                docling = DoclingBackend(dpi=dpi)
                try:
                    docling._load_dependencies()
                    selected = docling
                except RuntimeError as docling_error:
                    raise RuntimeError(
                        "No optional PDF layout backend is installed. Install one of "
                        'pip install -e ".[layout-yolo]" or '
                        'pip install -e ".[layout-docling]". '
                        f"YOLO backend: {yolo_error} Docling backend: {docling_error}"
                    ) from docling_error
        else:
            selected = yolo
    elif backend.casefold() == "docling":
        selected = DoclingBackend(dpi=dpi)
    else:
        raise ValueError(
            "backend must be 'auto', 'doclayout-yolo', 'docling', or a PdfLayoutBackend"
        )

    sources: list[tuple[Path, SourceRole, int]] = [(main_path, "main_pdf", 0)]
    sources.extend((path, "si_pdf", index) for index, path in enumerate(si_paths, 1))
    records: list[PdfFigureRecord] = []
    for source_path, source_role, source_index in sources:
        records.extend(selected.extract_pdf(
            source_path, source_role, source_index, destination
        ))

    figures = [_record_to_inventory_item(record) for record in records]
    media_assets: list[dict[str, Any]] = []
    for index, (record, figure) in enumerate(zip(records, figures), start=1):
        image_file = (destination / record.image_path).resolve()
        try:
            image_file.relative_to(destination)
        except ValueError as exc:
            raise ValueError("Backend image_path must stay inside output_dir") from exc
        if not image_file.is_file():
            raise FileNotFoundError(
                f"Backend reported an image that was not written: {image_file}"
            )
        source_match = re.match(r"SI_(\d+)_", record.figure_id)
        source_file = (
            main_path.name if record.source_role == "main_pdf"
            else si_paths[int(source_match.group(1)) - 1].name
            if source_match and 0 < int(source_match.group(1)) <= len(si_paths)
            else None
        )
        media_assets.append({
            "asset_id": f"PDF_LAYOUT_ASSET_{index:05d}",
            "asset_type": "figure",
            "doc_type": figure["doc_type"],
            "source_file": source_file,
            "source_role": record.source_role,
            "relative_path": record.image_path,
            "sha256": _sha256_file(image_file),
            "extraction_method": record.backend_name,
            "page_number": record.page_number,
            "bbox": list(record.bbox_pdf_pt),
            "bbox_coordinate_space": "PDF_POINTS_TOP_LEFT",
            "coordinate_space": "PDF_POINTS_TOP_LEFT",
            "figure_id": record.figure_id,
            "caption": record.caption,
            "mime_type": "image/png",
            "has_vector_drawings": record.has_vector_drawings,
        })

    payload = {
        "schema_version": "1.0.0",
        "backend": getattr(selected, "name", type(selected).__name__),
        "figure_count": len(figures),
        "figures": figures,
        "media_assets": media_assets,
        "source_documents": [
            {
                "source_role": role,
                "path": path.name,
                "sha256": _sha256_file(path),
            }
            for path, role, _ in sources
        ],
    }
    inventory_path = destination / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    payload["inventory_path"] = str(inventory_path)
    return payload
