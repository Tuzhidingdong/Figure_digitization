from __future__ import annotations

from scientific_figure_data.benchmark import split_gold_papers
from scientific_figure_data.chart_classifier import classify_chart_family
from scientific_figure_data.context_index import PaperContextIndex
from scientific_figure_data.semantic_extraction import parse_condition_value


def test_chart_classifier_uses_injected_taxonomy():
    taxonomy = {
        "chart_classifier": {
            "techniques": {
                "CUSTOM_CURVE": {
                    "aliases": ["custom curve"],
                    "canonical_label": "Custom Curve",
                    "family": "NON_MONOTONIC_CURVE",
                },
            },
        },
    }
    result = classify_chart_family(technique="custom curve", taxonomy=taxonomy)
    assert result["technique"] == "Custom Curve"
    assert result["chart_family"] == "NON_MONOTONIC_CURVE"


def test_quantity_units_are_injected_not_fixed_in_the_parser():
    taxonomy = {
        "semantic_extraction": {
            "units": {
                "canonical": {"furlong": "fu"},
                "patterns": ["furlong"],
            },
        },
    }
    result = parse_condition_value("2 furlong", taxonomy=taxonomy)
    assert result.parse_status == "PARSED"
    assert result.numeric_values == [2.0]
    assert result.unit_canonical == "fu"


def test_context_patterns_are_injected_and_invalidate_index(tmp_path):
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "main_analysis.md").write_text(
        "The measured scale was versus Ref-X.\n", encoding="utf-8",
    )
    taxonomy = {
        "context_index": {
            "patterns": {
                "custom_reference": {
                    "kind": "custom_scale",
                    "pattern": r"\bversus\s+Ref-X\b",
                },
            },
        },
    }
    index = PaperContextIndex.build(paper, tmp_path / "out", taxonomy=taxonomy)
    matches = index.search("custom_scale")
    assert len(matches) == 1
    assert matches[0]["value"] == "versus Ref-X"


def test_benchmark_discovers_domains_from_taxonomy():
    papers = [
        {"paper_id": f"category-{index}", "domain": "CustomCategory"}
        for index in range(3)
    ]
    result = split_gold_papers(
        papers,
        domains=None,
        taxonomy={"benchmark": {"domains": ["CustomCategory"]}},
    )
    assert result["status"] == "READY"
    assert len(result["development_paper_ids"]) == 2
    assert len(result["blind_held_out_paper_ids"]) == 1
