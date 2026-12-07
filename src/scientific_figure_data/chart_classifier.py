from __future__ import annotations

import re
import unicodedata

from scientific_figure_data.context_index import extract_figure_caption_evidence


TECHNIQUE_RULES = (
    ("CV", ("cyclic voltammetry", "cyclic voltammogram")),
    ("EIS", ("electrochemical impedance", "nyquist", "z''", "z′′", "z'' vs", "imaginary impedance")),
    ("XRD", ("2theta", "2 theta", "2θ", "diffraction angle", "x-ray diffraction")),
    ("Raman", ("raman shift", "raman spectra", "raman modes")),
    ("FTIR", ("ftir", "infrared spectra")),
    ("XPS", ("binding energy", "xps", "photoelectron")),
    ("GCD", ("charge-discharge", "charge/discharge", "galvanostatic", "discharge time")),
    ("GITT", ("gitt", "intermittent titration")),
)

SPECTRAL_TECHNIQUES = {"XRD", "RAMAN", "FTIR", "XPS"}
NON_MONOTONIC_TECHNIQUES = {"CV", "EIS"}
CANONICAL_TECHNIQUES = {"RAMAN": "Raman", "XRD": "XRD", "FTIR": "FTIR", "XPS": "XPS",
                        "CV": "CV", "EIS": "EIS", "GCD": "GCD", "GITT": "GITT"}


def _normalize(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = text.replace("−", "-").replace("–", "-").replace("′", "'")
    text = re.sub(r"\s+", " ", text)
    return text


def classify_chart_family(
    technique: str | None = None,
    x_label: str | None = None,
    y_label: str | None = None,
    caption: str | None = None,
    native_text: str | None = None,
) -> dict:
    """Deterministic conservative chart-family preclassification; no LLM or inference by values."""
    explicit = (technique or "").strip()
    x_text = _normalize(x_label)
    y_text = _normalize(y_label)
    context = " ".join(_normalize(value) for value in (caption, x_label, y_label) if value)
    if explicit:
        normalized_technique = explicit.upper()
        canonical_technique = CANONICAL_TECHNIQUES.get(normalized_technique, explicit)
        if normalized_technique in NON_MONOTONIC_TECHNIQUES:
            return {
                "technique": canonical_technique,
                "chart_family": "NON_MONOTONIC_CURVE",
                "status": "CLASSIFIED_FROM_UPSTREAM_METADATA",
                "confidence": 1.0,
                "evidence": [{"source": "upstream_technique", "value": explicit}],
            }
        if normalized_technique in SPECTRAL_TECHNIQUES:
            return {
                "technique": canonical_technique,
                "chart_family": "SPECTRUM",
                "y_signal_mode": "SERIES_RELATIVE_SIGNAL",
                "status": "CLASSIFIED_FROM_UPSTREAM_METADATA",
                "confidence": 1.0,
                "evidence": [{"source": "upstream_technique", "value": explicit}],
            }
        if normalized_technique in {"GCD", "GITT"}:
            return {
                "technique": canonical_technique,
                "chart_family": "TIME_SERIES",
                "status": "CLASSIFIED_FROM_UPSTREAM_METADATA",
                "confidence": 1.0,
                "evidence": [{"source": "upstream_technique", "value": explicit}],
            }

    if any(token in x_text for token in ("potential", "voltage")) and any(token in y_text for token in ("current", "current density")):
        return {"technique": "CV", "chart_family": "NON_MONOTONIC_CURVE", "status": "PROVISIONAL_AXIS_SEMANTIC_CLASSIFICATION", "confidence": 0.80, "evidence": [{"source": "paired_axis_labels", "x_label": x_label, "y_label": y_label}]}

    matches = []
    for candidate, terms in TECHNIQUE_RULES:
        hit_terms = [term for term in terms if _normalize(term) in context]
        if hit_terms:
            matches.append((candidate, hit_terms))
    unique = {candidate for candidate, _ in matches}
    if len(unique) == 1:
        candidate = next(iter(unique))
        evidence = [{"source": "caption_or_axis_text", "term": term}
                    for tech, terms in matches if tech == candidate for term in terms]
        if candidate in NON_MONOTONIC_TECHNIQUES:
            family = "NON_MONOTONIC_CURVE"
        elif candidate.upper() in SPECTRAL_TECHNIQUES:
            family = "SPECTRUM"
        else:
            family = "TIME_SERIES"
        return {
            "technique": candidate,
            "chart_family": family,
            "y_signal_mode": "SERIES_RELATIVE_SIGNAL" if candidate.upper() in SPECTRAL_TECHNIQUES else None,
            "status": "PROVISIONAL_TEXT_CLASSIFICATION",
            "confidence": 0.85,
            "evidence": evidence,
        }

    if any(token in x_text for token in ("time", "min", "hour", " h", " s")) and any(
        token in y_text for token in ("concentration", "c/c0", "c0", "removal", "fluoride", "f-")
    ):
        return {
            "technique": None,
            "chart_family": "TIME_SERIES",
            "status": "PROVISIONAL_AXIS_SEMANTIC_CLASSIFICATION",
            "confidence": 0.72,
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
