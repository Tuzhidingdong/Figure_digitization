from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPOSITORY_TAXONOMY_PATH = (
    Path(__file__).resolve().parents[2]
    / "configs"
    / "profiles"
    / "legacy_domain_taxonomies.yaml"
)
_PACKAGE_TAXONOMY_PATH = (
    Path(__file__).resolve().parent
    / "configs"
    / "profiles"
    / "legacy_domain_taxonomies.yaml"
)
_DEFAULT_TAXONOMY_PATH = (
    _REPOSITORY_TAXONOMY_PATH
    if _REPOSITORY_TAXONOMY_PATH.is_file()
    else _PACKAGE_TAXONOMY_PATH
)


def load_domain_taxonomy(source: Any = None) -> dict[str, Any]:
    """Load external vocabulary and classification rules without embedding them in the core."""
    if isinstance(source, Mapping):
        return dict(source)
    path = Path(source).expanduser().resolve() if source is not None else _DEFAULT_TAXONOMY_PATH
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("PyYAML is required to load the external taxonomy.") from exc
    if not path.is_file():
        raise FileNotFoundError(f"External taxonomy file not found: {path}")
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ValueError(f"Unable to load external taxonomy {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"External taxonomy must be a mapping: {path}")
    return value


def context_pattern_kind(name: str, taxonomy: Any = None) -> str:
    """Resolve a context-index category from the configured pattern registry."""
    rules = load_domain_taxonomy(taxonomy).get("context_index", {}).get("patterns", {})
    rule = rules.get(str(name))
    if not isinstance(rule, dict) or not str(rule.get("kind") or "").strip():
        raise KeyError(f"Unknown context pattern category: {name}")
    return str(rule["kind"])
