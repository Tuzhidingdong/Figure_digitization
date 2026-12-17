from __future__ import annotations

import math
from pathlib import Path
from typing import Any


def _empty_result(region_bbox: tuple[float, float, float, float] | None = None) -> dict[str, Any]:
    return {
        "y_left": [],
        "y_right": [],
        "y_center": [],
        "all_lines": [],
        "rotated_count": 0,
        "region_bbox": region_bbox,
    }


def _bbox_tuple(value: Any) -> tuple[float, float, float, float] | None:
    try:
        coordinates = tuple(float(item) for item in value)
    except (TypeError, ValueError):
        return None
    if len(coordinates) != 4 or not all(math.isfinite(item) for item in coordinates):
        return None
    x0, y0, x1, y1 = coordinates
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _expand_bbox(
    bbox: tuple[float, float, float, float],
    margin_pt: float,
) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = bbox
    margin = max(0.0, margin_pt)
    return x0 - margin, y0 - margin, x1 + margin, y1 + margin


def _union_bbox(
    boxes: list[tuple[float, float, float, float]],
) -> tuple[float, float, float, float] | None:
    if not boxes:
        return None
    return (
        min(item[0] for item in boxes),
        min(item[1] for item in boxes),
        max(item[2] for item in boxes),
        max(item[3] for item in boxes),
    )



def _is_page_background(
    bbox: tuple[float, float, float, float],
    page_bbox: tuple[float, float, float, float],
) -> bool:
    """Recognize a background that essentially spans the whole page."""
    page_width = page_bbox[2] - page_bbox[0]
    page_height = page_bbox[3] - page_bbox[1]
    if page_width <= 0 or page_height <= 0:
        return False
    edge_x = page_width * 0.03
    edge_y = page_height * 0.03
    return (
        bbox[0] <= page_bbox[0] + edge_x
        and bbox[1] <= page_bbox[1] + edge_y
        and bbox[2] >= page_bbox[2] - edge_x
        and bbox[3] >= page_bbox[3] - edge_y
    )

def _inferred_figure_bbox(page: Any) -> tuple[float, float, float, float] | None:
    page_rect = _bbox_tuple(page.rect)
    if page_rect is None:
        return None
    page_area = (page_rect[2] - page_rect[0]) * (page_rect[3] - page_rect[1])
    if page_area <= 0:
        return None

    candidates: list[tuple[float, float, float, float]] = []
    try:
        for image_info in page.get_image_info(xrefs=True):
            bbox = _bbox_tuple(image_info.get("bbox"))
            if bbox is not None:
                width = bbox[2] - bbox[0]
                height = bbox[3] - bbox[1]
                area = width * height
                if (
                    width >= 2.0 and height >= 2.0
                    and not _is_page_background(bbox, page_rect)
                ):
                    candidates.append(bbox)
    except Exception:
        try:
            for image in page.get_images(full=True):
                image_xref = image[0]
                for image_rect in page.get_image_rects(image_xref):
                    bbox = _bbox_tuple(image_rect)
                    if bbox is not None:
                        width = bbox[2] - bbox[0]
                        height = bbox[3] - bbox[1]
                        area = width * height
                        if (
                            width >= 2.0 and height >= 2.0
                            and not _is_page_background(bbox, page_rect)
                        ):
                            candidates.append(bbox)
        except Exception:
            pass

    try:
        drawings = page.get_drawings()
    except Exception:
        drawings = []
    for drawing in drawings:
        bbox = _bbox_tuple(drawing.get("rect"))
        if bbox is None:
            continue
        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]
        area = width * height
        if width < 2.0 or height < 2.0:
            continue
        if _is_page_background(bbox, page_rect):
            continue
        candidates.append(bbox)

    return _union_bbox(candidates)


def _scan_page(page: Any, figure_bbox: Any, margin_pt: float) -> dict[str, Any]:
    supplied_bbox = _bbox_tuple(figure_bbox) if figure_bbox is not None else None
    if figure_bbox is not None and supplied_bbox is None:
        return _empty_result()

    base_region = supplied_bbox or _inferred_figure_bbox(page)
    if base_region is None:
        return _empty_result()

    region = _expand_bbox(base_region, margin_pt)
    x0, y0, x1, y1 = region
    width = x1 - x0
    if width <= 0 or y1 <= y0:
        return _empty_result()

    result = _empty_result(region)
    try:
        text_data = page.get_text("dict")
    except Exception:
        return result

    for block in text_data.get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(
                str(span.get("text", "")) for span in spans
                if span.get("text") is not None
            ).strip()
            if not text:
                continue
            bbox = _bbox_tuple(line.get("bbox"))
            if bbox is None:
                continue
            center_x = (bbox[0] + bbox[2]) / 2.0
            center_y = (bbox[1] + bbox[3]) / 2.0
            if not (x0 <= center_x <= x1 and y0 <= center_y <= y1):
                continue

            direction = line.get("dir", (1.0, 0.0))
            try:
                rotated = abs(float(direction[1])) > 0.5
            except (TypeError, ValueError, IndexError):
                rotated = False

            if center_x <= x0 + 0.45 * width:
                side = "LEFT"
                result["y_left"].append(text)
            elif center_x >= x0 + 0.55 * width:
                side = "RIGHT"
                result["y_right"].append(text)
            else:
                side = "CENTER"
                result["y_center"].append(text)

            result["all_lines"].append({
                "text": text,
                "bbox": bbox,
                "side": side,
                "rotated": rotated,
            })
            if rotated:
                result["rotated_count"] += 1

    return result


def scan_pdf_page_vector_axes(
    pdf_path: Path,
    page_number: int,
    figure_bbox: tuple[float, float, float, float] | None = None,
    margin_pt: float = 24.0,
) -> dict[str, Any]:
    """Collect text lines associated with one PDF page's figure region.

    The page number is one-indexed. PyMuPDF is imported lazily; absent or
    unreadable PDFs return an empty, stable result without raising.
    """
    try:
        import fitz
    except Exception:
        return _empty_result()
    try:
        if isinstance(page_number, bool) or int(page_number) != page_number or page_number < 1:
            return _empty_result()
        margin = float(margin_pt)
        if not math.isfinite(margin):
            return _empty_result()
        with fitz.open(str(Path(pdf_path))) as document:
            if page_number > document.page_count:
                return _empty_result()
            page = document.load_page(page_number - 1)
            return _scan_page(page, figure_bbox, margin)
    except Exception:
        return _empty_result()


def scan_pdf_vector_axes_by_page(
    pdf_path: Path,
    margin_pt: float = 24.0,
) -> dict[int, dict[str, Any]]:
    """Scan every PDF page after opening the document only once."""
    try:
        import fitz
    except Exception:
        return {}
    try:
        margin = float(margin_pt)
        if not math.isfinite(margin):
            return {}
        results: dict[int, dict[str, Any]] = {}
        with fitz.open(str(Path(pdf_path))) as document:
            for index in range(document.page_count):
                try:
                    results[index + 1] = _scan_page(
                        document.load_page(index), None, margin
                    )
                except Exception:
                    results[index + 1] = _empty_result()
        return results
    except Exception:
        return {}
