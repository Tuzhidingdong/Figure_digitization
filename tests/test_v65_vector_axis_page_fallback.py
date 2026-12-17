from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from scientific_figure_data import pipeline, scheduler, vector_axis_scan


def _profile(*, allow_override=True):
    return {
        "profile_id": "generic-page-profile",
        "target_selection": {
            "caption_include_patterns": [],
            "caption_exclude_patterns": [],
            "x_axis_patterns": [],
            "y_axis_patterns": [],
            "y_axis_title_patterns": [r"(?i)^Target Metric$"],
            "panel_exclude_y_axis_patterns": [],
            "require_caption_match": False,
            "allow_axis_title_override": allow_override,
        },
    }


def _page(*lines, bbox=(10, 20, 210, 320)):
    return {"region_bbox": bbox, "all_lines": list(lines)}


def _line(text, side="LEFT", *, rotated=True):
    return {"text": text, "side": side, "rotated": rotated}


def test_page_fallback_uses_only_rotated_short_lines_and_skips_existing_pages(
    tmp_path, monkeypatch,
):
    pdf_path = tmp_path / "main.pdf"
    pdf_path.write_bytes(b"placeholder")
    pages = {
        1: _page(
            _line("Target Metric", "LEFT"),
            _line("R" * 60, "RIGHT"),
            _line("Target Metric", "RIGHT", rotated=False),
            _line("L" * 61, "LEFT"),
            _line(" " * 61 + "Target Metric", "LEFT"),
            _line("", "LEFT"),
        ),
        2: _page(_line("Target Metric")),
        3: _page(_line("Target Metric"), bbox=None),
        4: _page(_line("Unrelated")),
        5: _page(_line("Target Metric", "CENTER")),
        6: _page(_line("Target Metric")),
        7: _page(_line("Target Metric", "RIGHT", rotated=False)),
    }
    calls = []

    def fake_scan(path):
        calls.append(Path(path).resolve())
        return pages

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", fake_scan)
    figures = [
        {"figure_id": "already-there", "doc_type": "MAIN", "page_number": 2},
        {"figure_id": "VEC_MAIN_P6_01"},
    ]

    scheduler._append_vector_axis_page_fallbacks(
        figures, _profile(), {"MAIN": pdf_path}, {},
    )

    assert len(calls) == 1
    assert calls == [pdf_path.resolve()]
    assert len(figures) == 3
    assert figures[-1] == {
        "figure_id": "VEC_MAIN_P1_01",
        "id": "VEC_MAIN_P1_01",
        "doc_type": "MAIN",
        "document_role": "main_pdf",
        "page": 1,
        "page_number": 1,
        "bbox": [10, 20, 210, 320],
        "caption": "",
        "source": "VECTOR_AXIS_PAGE_FALLBACK",
        "vector_axis_scan_used": True,
        "profile_match_reason": "VECTOR_AXIS_TITLE_MATCH",
        "target_y_axis_side": "LEFT",
        "axis_hints": {
            "vector_y_left": ["Target Metric"],
            "vector_y_right": ["R" * 60],
        },
    }


def test_page_fallback_is_disabled_unless_flag_is_exact_true(tmp_path, monkeypatch):
    pdf_path = tmp_path / "main.pdf"
    pdf_path.write_bytes(b"placeholder")
    calls = []

    def fake_scan(_path):
        calls.append(_path)
        return {1: _page(_line("Target Metric"))}

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", fake_scan)
    for flag in (False, None, "true", 1):
        figures = []
        scheduler._append_vector_axis_page_fallbacks(
            figures, _profile(allow_override=flag), {"MAIN": pdf_path}, {},
        )
        assert figures == []
    missing = []
    scheduler._append_vector_axis_page_fallbacks(
        missing, _profile(), {"MAIN": tmp_path / "missing.pdf"}, {},
    )
    assert missing == []
    assert calls == []


def test_page_fallback_supports_si_role_and_fails_closed_on_scan_errors(
    tmp_path, monkeypatch,
):
    si_path = tmp_path / "support.pdf"
    si_path.write_bytes(b"placeholder")
    monkeypatch.setattr(
        vector_axis_scan,
        "scan_pdf_vector_axes_by_page",
        lambda _path: {3: _page(_line("Target Metric", "RIGHT"))},
    )
    figures = []
    scheduler._append_vector_axis_page_fallbacks(
        figures, _profile(), {"SI": si_path}, {},
    )
    assert len(figures) == 1
    assert figures[0]["figure_id"] == "VEC_SI_P3_01"
    assert figures[0]["document_role"] == "si_pdf"
    assert figures[0]["doc_type"] == "SI"

    def broken_scan(_path):
        raise OSError("scan unavailable")

    monkeypatch.setattr(vector_axis_scan, "scan_pdf_vector_axes_by_page", broken_scan)
    failed = []
    scheduler._append_vector_axis_page_fallbacks(
        failed, _profile(), {"MAIN": si_path}, {},
    )
    assert failed == []


def test_pipeline_reuses_the_scheduler_page_scan_cache(tmp_path, monkeypatch):
    pdf_path = tmp_path / "main.pdf"
    pdf_path.write_bytes(b"placeholder")
    cache = {
        pdf_path.resolve(): {
            1: {
                "region_bbox": (0, 0, 100, 100),
                "all_lines": [
                    {
                        "text": "Target Metric",
                        "bbox": (2, 10, 18, 50),
                        "side": "LEFT",
                        "rotated": True,
                    },
                ],
            },
        },
    }

    def unexpected_scan(_path):
        raise AssertionError("the existing per-paper scan cache must be reused")

    monkeypatch.setattr(
        vector_axis_scan, "scan_pdf_vector_axes_by_page", unexpected_scan,
    )
    matches, _eligible, _selected = pipeline._semantic_figure_budget_selection(
        [{"figure_id": "fig-1", "page": 1, "bbox": [0, 0, 100, 100]}],
        _profile(),
        tmp_path,
        None,
        0,
        snapshot=SimpleNamespace(resolved_main_pdf=None, artifacts=[]),
        input_root=tmp_path,
        main_pdf_path=pdf_path,
        vector_scan_cache=cache,
    )

    assert matches[1]["status"] == "MATCHED"
    assert matches[1]["reason"] == "VECTOR_AXIS_TITLE_MATCH"
