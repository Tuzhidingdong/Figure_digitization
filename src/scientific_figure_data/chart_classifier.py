from __future__ import annotations

import re
import unicodedata

from .context_index import extract_figure_caption_evidence
from .taxonomy import load_domain_taxonomy


def _normalize(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = text.replace("−", "-").replace("–", "-").replace("′", "'")
    return re.sub(r"\s+", " ", text)


def _rule_matches(patterns, text: str) -> bool:
    return any(re.search(str(pattern), text, re.IGNORECASE) for pattern in patterns or ())


def _configured_technique(specs: dict, value: str):
    normalized = _normalize(value)
    for key, spec in specs.items():
        aliases = [key, *spec.get("aliases", ())]
        if any(normalized == _normalize(alias) for alias in aliases):
            return key, spec
    return None, None


def classify_chart_family(
    technique: str | None = None,
    x_label: str | None = None,
    y_label: str | None = None,
    caption: str | None = None,
    native_text: str | None = None,
    taxonomy=None,
) -> dict:
    """Classify chart morphology and apply only taxonomy-supplied technical labels."""
    config = load_domain_taxonomy(taxonomy).get("chart_classifier", {})
    specs = config.get("techniques", {})
    x_text = _normalize(x_label)
    y_text = _normalize(y_label)
    context = " ".join(_normalize(value) for value in (caption, x_label, y_label) if value)

    def result_for(key, spec, status, evidence):
        result = {
            "technique": spec.get("canonical_label", key),
            "chart_family": spec.get("family", "UNCLASSIFIED"),
            "status": status,
            "confidence": float(spec.get("confidence", 1.0 if status == "CLASSIFIED_FROM_UPSTREAM_METADATA" else 0.85)),
            "evidence": evidence,
        }
        if spec.get("y_signal_mode"):
            result["y_signal_mode"] = spec["y_signal_mode"]
        return result

    explicit = str(technique or "").strip()
    if explicit:
        key, spec = _configured_technique(specs, explicit)
        if spec is None:
            return {
                "technique": explicit,
                "chart_family": "UNCLASSIFIED",
                "status": "UPSTREAM_TECHNIQUE_REQUIRES_TAXONOMY",
                "confidence": None,
                "evidence": [{"source": "upstream_technique", "value": explicit}],
            }
        return result_for(
            key, spec, "CLASSIFIED_FROM_UPSTREAM_METADATA",
            [{"source": "upstream_technique", "value": explicit}],
        )

    for rule in config.get("axis_pair_rules", ()):
        if _rule_matches(rule.get("x_patterns"), x_text) and _rule_matches(rule.get("y_patterns"), y_text):
            key, spec = _configured_technique(specs, str(rule.get("technique") or ""))
            label = spec.get("canonical_label", key) if spec else rule.get("technique")
            return {
                "technique": label,
                "chart_family": rule.get("family", "UNCLASSIFIED"),
                "status": rule.get("status", "PROVISIONAL_AXIS_CLASSIFICATION"),
                "confidence": float(rule.get("confidence", 0.8)),
                "evidence": [{"source": "paired_axis_labels", "x_label": x_label, "y_label": y_label}],
            }

    matches = []
    for key, spec in specs.items():
        terms = spec.get("text_terms", ())
        hits = [term for term in terms if _normalize(term) in context]
        if hits:
            matches.append((key, spec, hits))
    if len({item[0] for item in matches}) == 1:
        key, spec, hits = matches[0]
        return result_for(
            key, spec, "PROVISIONAL_TEXT_CLASSIFICATION",
            [{"source": "caption_or_axis_text", "term": term} for term in hits],
        )

    for rule in config.get("axis_family_rules", ()):
        if _rule_matches(rule.get("x_patterns"), x_text) and _rule_matches(rule.get("y_patterns"), y_text):
            return {
                "technique": None,
                "chart_family": rule.get("family", "UNCLASSIFIED"),
                "status": rule.get("status", "PROVISIONAL_AXIS_CLASSIFICATION"),
                "confidence": float(rule.get("confidence", 0.7)),
                "evidence": [{"source": "axis_semantics", "x_label": x_label, "y_label": y_label}],
            }

    return {
        "technique": None,
        "chart_family": "UNCLASSIFIED",
        "status": "NEEDS_REVIEW",
        "confidence": None,
        "evidence": [],
    }


def classify_figure_region(
    ocr_rows: list[dict] | None,
    image_size: tuple[int, int] | list[int],
    *,
    caption: str | None = None,
    has_plot_frame: bool = False,
    has_vector_frame: bool = False,
) -> dict:
    """Identify paragraph-like OCR regions before expensive panel segmentation.

    The gate is intentionally conjunctive: several broad OCR text lines must
    cover most of the image height and width, while figure/caption and drawing
    evidence are absent. Sparse chart labels and legends are not enough.
    """
    try:
        width, height = int(image_size[0]), int(image_size[1])
    except (TypeError, ValueError, IndexError):
        width, height = 0, 0
    if width <= 0 or height <= 0:
        return {
            "status": "INSUFFICIENT_GEOMETRY",
            "body_text_candidate": False,
            "reason": "IMAGE_SIZE_UNAVAILABLE",
            "text_line_count": 0,
            "panel_labels": [],
        }

    parsed_rows = []
    for row in ocr_rows if isinstance(ocr_rows, list) else []:
        if not isinstance(row, dict):
            continue
        text = " ".join(str(row.get("text") or "").split())
        polygon = row.get("polygon")
        if not text or not isinstance(polygon, list) or len(polygon) < 4:
            continue
        try:
            points = [
                (float(point[0]), float(point[1]))
                for point in polygon
                if isinstance(point, (list, tuple)) and len(point) >= 2
            ]
        except (TypeError, ValueError, OverflowError, IndexError):
            continue
        if len(points) < 4:
            continue
        x0 = max(0.0, min(point[0] for point in points))
        y0 = max(0.0, min(point[1] for point in points))
        x1 = min(float(width), max(point[0] for point in points))
        y1 = min(float(height), max(point[1] for point in points))
        if x1 <= x0 or y1 <= y0:
            continue
        parsed_rows.append({
            "text": text,
            "bbox": (x0, y0, x1, y1),
            "width_fraction": (x1 - x0) / float(width),
        })

    combined_text = " ".join(
        [str(caption or "")] + [item["text"] for item in parsed_rows]
    )
    caption_evidence = extract_figure_caption_evidence(combined_text)
    panel_labels = set(caption_evidence["panel_labels"])
    for item in parsed_rows:
        token = item["text"].strip().strip(".:")
        if (
            re.fullmatch(r"\(?([A-H])\)?", token, re.IGNORECASE)
            and item["bbox"][1] <= height * 0.30
        ):
            panel_labels.add(re.sub(r"[^A-H]", "", token.upper()))

    text_line_count = len(parsed_rows)
    wide_lines = [
        item for item in parsed_rows
        if item["width_fraction"] >= 0.42 and len(item["text"]) >= 24
    ]
    line_coverage = len(wide_lines) / float(max(1, text_line_count))
    mean_width_fraction = (
        sum(item["width_fraction"] for item in parsed_rows)
        / float(max(1, text_line_count))
    )
    if parsed_rows:
        vertical_span_fraction = (
            max(item["bbox"][3] for item in parsed_rows)
            - min(item["bbox"][1] for item in parsed_rows)
        ) / float(height)
    else:
        vertical_span_fraction = 0.0

    body_text_candidate = (
        text_line_count >= 5
        and len(wide_lines) >= 4
        and line_coverage >= 0.65
        and mean_width_fraction >= 0.48
        and vertical_span_fraction >= 0.42
    )
    caption_anchor_re = re.compile(
        r"^\s*(?:fig(?:ure)?s?\.?)\s*(?:no\.?\s*)?\d{1,4}\b",
        re.IGNORECASE,
    )
    has_figure_anchor = bool(
        caption_anchor_re.match(str(caption or ""))
        or any(caption_anchor_re.match(item["text"]) for item in parsed_rows)
    )
    supported_by_graphics = bool(has_plot_frame or has_vector_frame)
    should_reject = (
        body_text_candidate
        and not has_figure_anchor
        and not supported_by_graphics
    )
    if should_reject:
        status = "REJECTED_BODY_TEXT_REGION"
        reason = "HIGH_TEXT_LINE_COVERAGE_WITHOUT_FIGURE_OR_DRAWING_ANCHOR"
    elif body_text_candidate:
        status = "FIGURE_TEXT_REGION_RETAINED"
        reason = (
            "FIGURE_CAPTION_ANCHOR_PRESENT" if has_figure_anchor
            else "PLOT_OR_VECTOR_FRAME_PRESENT"
        )
    else:
        status = "NOT_BODY_TEXT_LIKE"
        reason = "TEXT_DENSITY_BELOW_CONSERVATIVE_REJECTION_THRESHOLD"

    return {
        "status": status,
        "reason": reason,
        "body_text_candidate": body_text_candidate,
        "should_reject": should_reject,
        "text_line_count": text_line_count,
        "wide_text_line_count": len(wide_lines),
        "wide_line_coverage": round(line_coverage, 4),
        "mean_line_width_fraction": round(mean_width_fraction, 4),
        "vertical_span_fraction": round(vertical_span_fraction, 4),
        "has_figure_anchor": has_figure_anchor,
        "figure_numbers": caption_evidence["figure_numbers"],
        "panel_labels": sorted(panel_labels),
        "has_plot_frame": bool(has_plot_frame),
        "has_vector_frame": bool(has_vector_frame),
    }
