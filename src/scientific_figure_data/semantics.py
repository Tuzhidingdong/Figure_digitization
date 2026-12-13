from __future__ import annotations

import math

from .taxonomy import load_domain_taxonomy

UNIT_FACTORS = {
    ("s", "min"): 1 / 60, ("min", "s"): 60,
    ("min", "h"): 1 / 60, ("h", "min"): 60,
    ("s", "h"): 1 / 3600, ("h", "s"): 3600,
    ("mg/L", "g/L"): 1 / 1000, ("g/L", "mg/L"): 1000,
    ("uM", "mM"): 1 / 1000, ("mM", "uM"): 1000,
}


def convert_dimensionally(value: float, source_unit: str, target_unit: str) -> float:
    original = float(value)
    if not math.isfinite(original):
        raise ValueError("Dimensional conversion requires a finite numeric value")
    if source_unit == target_unit:
        return original
    try:
        factor = UNIT_FACTORS[(source_unit, target_unit)]
    except KeyError as exc:
        raise ValueError(f"No approved deterministic conversion: {source_unit} -> {target_unit}") from exc
    converted = original * factor
    if not math.isfinite(converted):
        raise ValueError("Dimensional conversion produced a non-finite value")
    return converted


def _semantics_config(taxonomy=None) -> dict:
    return load_domain_taxonomy(taxonomy).get("semantics", {})


def resolve_reference_scale(
    value: float, target_scale: str, details: dict, taxonomy=None,
) -> dict:
    """Apply only an explicitly documented conversion; never infer offsets from labels."""
    conversion = _semantics_config(taxonomy).get("reference_conversion", {})
    required = tuple(conversion.get("required_fields", ()))
    if not required:
        raise ValueError("External taxonomy must define conversion required_fields")
    missing = [key for key in required if details.get(key) in (None, "")]
    if missing:
        return {
            "value": None,
            "status": conversion.get("missing_status", "CONVERSION_UNRESOLVED"),
            "missing_conditions": missing,
            "original_value": float(value),
        }
    factor = float(details["scale_factor"])
    offset = float(details["offset_v"])
    original = float(value)
    if not math.isfinite(original) or not math.isfinite(factor) or not math.isfinite(offset):
        raise ValueError("Conversion value, scale_factor and offset_v must be finite")
    if factor == 0:
        raise ValueError("Conversion scale_factor cannot be zero")
    converted = original * factor + offset
    if not math.isfinite(converted):
        raise ValueError("Conversion produced a non-finite value")
    condition_fields = tuple(conversion.get("condition_fields", ()))
    return {
        "value": converted,
        "status": conversion.get("converted_status", "CONVERTED_WITH_EXPLICIT_EVIDENCE"),
        "target_scale": target_scale,
        "formula_id": details["formula_id"],
        "formula_evidence_id": details["formula_evidence_id"],
        "conversion": {"scale_factor": factor, "offset_v": offset},
        "conditions": {key: details[key] for key in condition_fields},
    }


def records_comparable(
    a: dict, b: dict, rule: str = "capacity_basis", taxonomy=None,
) -> tuple[bool, list[str]]:
    """Compare configured record fields only when every basis is explicit and equal."""
    rules = _semantics_config(taxonomy).get("record_comparability", {}).get("rules", {})
    config = rules.get(rule)
    if not isinstance(config, dict):
        raise KeyError(f"Unknown record-comparability rule: {rule}")
    fields = tuple(config.get("required_fields", ()))
    if not fields:
        raise ValueError(f"External record-comparability rule has no required fields: {rule}")
    unresolved_suffix = str(config.get("unresolved_suffix", ":UNRESOLVED"))
    mismatches = []
    for key in fields:
        value_a = a.get(key)
        value_b = b.get(key)
        if value_a in (None, "") or value_b in (None, ""):
            mismatches.append(f"{key}{unresolved_suffix}")
        elif str(value_a).strip().casefold() != str(value_b).strip().casefold():
            mismatches.append(key)
    return not mismatches, mismatches


def metric_comparability_warning(
    metric_a: str | None, metric_b: str | None, policy: str, taxonomy=None,
) -> str | None:
    """Apply a configured metric-equivalence policy without embedding metric vocabularies."""
    policies = _semantics_config(taxonomy).get("metric_comparability", {}).get("policies", {})
    config = policies.get(policy)
    if not isinstance(config, dict):
        raise KeyError(f"Unknown metric-comparability policy: {policy}")
    if not metric_a or not metric_b:
        return config.get("unresolved_code")
    left = metric_a.strip().casefold()
    right = metric_b.strip().casefold()
    distinct = {str(value).casefold() for value in config.get("distinct_metrics", ())}
    if left in distinct and right in distinct and left != right:
        return config.get("distinct_code")
    if left != right:
        return config.get("mismatch_code")
    return None


def semantic_warnings(
    domain: str | None, metadata: dict, technique: str | None = None, taxonomy=None,
) -> list[str]:
    """Validate explicit measurement semantics through externally configured policies."""
    config = _semantics_config(taxonomy)
    policies = config.get("domain_policies", {})
    policy = policies.get(str(domain or "").strip().casefold())
    if not isinstance(policy, dict):
        return []
    semantics = metadata.get("measurement_semantics")
    if not isinstance(semantics, dict):
        semantics = {}
    metric = (
        semantics.get("metric") or semantics.get("measurement_metric")
        or metadata.get("metric") or metadata.get("measurement_metric")
    )
    comparison_target = (
        semantics.get("comparison_target_metric")
        or metadata.get("comparison_target_metric")
    )
    warnings: list[str] = []
    if policy.get("metric_unresolved_code") and not metric:
        warnings.append(str(policy["metric_unresolved_code"]))
    elif metric and comparison_target and policy.get("metric_policy"):
        warning = metric_comparability_warning(
            str(metric), str(comparison_target), str(policy["metric_policy"]), taxonomy,
        )
        if warning:
            warnings.append(warning)

    basis = policy.get("capacity_validation")
    if isinstance(basis, dict):
        metric_text = str(metric or "").strip().casefold()
        technique_text = str(technique or "").strip().upper()
        metric_tokens = tuple(str(item).casefold() for item in basis.get("metric_tokens", ()))
        technique_tokens = {str(item).upper() for item in basis.get("technique_tokens", ())}
        capacity_metric = any(token in metric_text for token in metric_tokens)
        capacity_technique = technique_text in technique_tokens
        if not metric_text and capacity_technique:
            warnings.append(str(basis.get(
                "metric_unresolved_code",
                policy.get("metric_unresolved_code", "MEASUREMENT_METRIC_UNRESOLVED"),
            )))
        elif capacity_metric:
            for key in basis.get("required_fields", ()):
                value = semantics.get(key, metadata.get(key))
                if value in (None, ""):
                    warnings.append(f"{basis.get('missing_field_code', 'BASIS_UNRESOLVED')}:{key}")
        comparison_basis = semantics.get("comparison_basis")
        if isinstance(comparison_basis, dict):
            comparable, mismatches = records_comparable(
                semantics, comparison_basis, str(basis.get("record_rule", "capacity_basis")), taxonomy,
            )
            if not comparable:
                unresolved_suffix = str(
                    config.get("record_comparability", {})
                    .get("rules", {})
                    .get(str(basis.get("record_rule", "capacity_basis")), {})
                    .get("unresolved_suffix", ":UNRESOLVED")
                )
                category = (
                    basis.get("comparison_unresolved_code", "COMPARABILITY_UNRESOLVED")
                    if any(item.endswith(unresolved_suffix) for item in mismatches)
                    else basis.get("comparison_mismatch_code", "COMPARABILITY_MISMATCH")
                )
                warnings.append(str(category) + ":" + ",".join(mismatches))
    return warnings


def preserve_censored_value(raw_value: str) -> dict:
    """Preserve censored scalar values without converting them to numeric zero."""
    import re

    if not isinstance(raw_value, str):
        return {"raw": raw_value, "numeric_value": None, "status": "UNPARSED_RAW_VALUE"}

    normalized = raw_value.replace("≤", "<=").replace("≥", ">=")
    comparator = r"(?P<comparator><=|>=|<|>)"
    number = r"(?P<limit_value>[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
    limit = re.fullmatch(
        rf"\s*{comparator}\s*(?P<limit_type>LOD|LOQ)"
        rf"(?:\s*(?:=|:)\s*{number}\s*(?P<unit>.*))?\s*",
        normalized, re.I,
    )
    if limit:
        value = limit.group("limit_value")
        return {
            "raw": raw_value,
            "comparator": limit.group("comparator"),
            "limit_type": limit.group("limit_type").upper(),
            "limit_value": float(value) if value is not None else None,
            "unit": (limit.group("unit") or "").strip() or None,
            "numeric_value": None,
            "status": "CENSORED_VALUE",
        }

    numeric_limit = re.fullmatch(
        rf"\s*{comparator}\s*{number}\s*(?P<unit>.*)\s*",
        normalized,
    )
    if numeric_limit:
        return {
            "raw": raw_value,
            "comparator": numeric_limit.group("comparator"),
            "limit_value": float(numeric_limit.group("limit_value")),
            "unit": (numeric_limit.group("unit") or "").strip() or None,
            "numeric_value": None,
            "status": "CENSORED_VALUE",
        }

    return {"raw": raw_value, "numeric_value": None, "status": "UNPARSED_RAW_VALUE"}


def standardize_measurement_value(
    value: float, original_unit: str | None, target_unit: str | None,
) -> dict:
    """Return original and optional standardized values without guessing conversions."""
    original_value = float(value)
    result = {
        "original_value": original_value,
        "original_unit": original_unit,
        "standardized_value": None,
        "standardized_unit": target_unit,
        "standardization_status": "NOT_REQUESTED" if not target_unit else "UNRESOLVED",
        "method_id": None,
        "evidence_id": None,
    }
    if not target_unit:
        return result
    if not math.isfinite(original_value):
        result["standardization_status"] = "UNRESOLVED_NON_FINITE_VALUE"
        return result
    if not original_unit:
        result["standardization_status"] = "UNRESOLVED_MISSING_ORIGINAL_UNIT"
        return result
    try:
        standardized = convert_dimensionally(original_value, original_unit, target_unit)
    except ValueError:
        result["standardization_status"] = "UNRESOLVED_UNSUPPORTED_CONVERSION"
        return result
    result.update({
        "standardized_value": standardized,
        "standardization_status": "DETERMINISTIC_DIMENSIONAL_CONVERSION",
        "method_id": "DIMENSIONAL_FACTOR_TABLE_V1",
        "evidence_id": f"unit-factor:{original_unit}->{target_unit}",
    })
    return result
