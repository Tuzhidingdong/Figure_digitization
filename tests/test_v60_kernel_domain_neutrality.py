from __future__ import annotations

import ast
import re
from pathlib import Path

KERNEL_ROOT = Path(__file__).resolve().parents[1] / "src" / "scientific_figure_data"
FORBIDDEN_TERMS = (
    "ZnSO4",
    "AZIB",
    "Coulombic",
    "PFAS",
    "AOP",
    "Ag/AgCl",
    "SCE",
    "RHE",
    "XRD",
    "FTIR",
    "Raman",
    "XPS",
    "GITT",
    "GCD",
    "current_density",
    "areal_capacity",
    "electrolyte_concentration",
    "overpotential",
    "battery",
    "electrolyte",
    "reference_electrode",
    "pH",
)


def _docstring_ids(tree: ast.AST) -> set[int]:
    ignored: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", ())
            if body and isinstance(body[0], ast.Expr):
                value = body[0].value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    ignored.add(id(value))
    return ignored


def _code_literals_and_identifiers(source: str, path: Path) -> list[str]:
    tree = ast.parse(source, filename=str(path))
    ignored_docstrings = _docstring_ids(tree)
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in ignored_docstrings:
                values.append(node.value)
        elif isinstance(node, ast.Name):
            values.append(node.id)
        elif isinstance(node, ast.Attribute):
            values.append(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            values.append(node.name)
    return values


def _matches_for_source(source: str, path: Path) -> list[str]:
    values = _code_literals_and_identifiers(source, path)
    matches = []
    for value in values:
        for term in FORBIDDEN_TERMS:
            pattern = rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])"
            if re.search(pattern, value, re.IGNORECASE):
                matches.append(term)
    return sorted(set(matches), key=str.casefold)


def test_kernel_python_has_no_embedded_domain_taxonomy():
    offenders = []
    for path in sorted(KERNEL_ROOT.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        matches = _matches_for_source(source, path)
        if matches:
            offenders.append(f"{path.relative_to(KERNEL_ROOT)}: {', '.join(matches)}")
    assert not offenders, (
        "Domain vocabulary must live in external taxonomy/profile YAML, not kernel Python:\n"
        + "\n".join(offenders)
    )


def test_scanner_ignores_comments_and_docstrings_but_checks_string_constants():
    source = '''\
"""This documentation may discuss XRD without making it a kernel rule."""
# GITT is a comment, not executable taxonomy.
LABEL = "generic chart"
RULE = "AZIB"
'''
    path = Path("synthetic.py")
    assert _matches_for_source(source, path) == ["AZIB"]
