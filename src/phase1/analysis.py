from __future__ import annotations

import re
from pathlib import Path

import yaml


def load_rules(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("rules", [])


def load_validation_severities(path: Path | None) -> dict[str, str]:
    """Load rule_id -> severity from validation_rules.yaml."""
    if path is None or not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    severities: dict[str, str] = {}
    for rule in data.get("rules", []):
        rule_id = str(rule.get("id", "")).strip()
        severity = str(rule.get("severity", "")).strip().upper()
        if rule_id and severity:
            severities[rule_id] = severity
    return severities


def classify_components(components, rules: list[dict]) -> None:
    ordered = sorted(rules, key=lambda r: int(r.get("priority", 0)), reverse=True)
    for comp in components:
        matched = None
        for rule in ordered:
            ref_prefixes = rule.get("any_ref_prefix", [])
            value_patterns = rule.get("any_value_regex", [])
            ref_ok = any(comp.reference.upper().startswith(str(x).upper()) for x in ref_prefixes) if ref_prefixes else True
            text = " ".join([comp.value, comp.library_id, comp.fields.get("Description", "")])
            value_ok = any(re.search(pattern, text) for pattern in value_patterns) if value_patterns else True
            if ref_ok and value_ok and (ref_prefixes or value_patterns):
                matched = rule
                break
        if matched:
            comp.fields["rule_block"] = matched["block"]
            comp.fields["rule_id"] = matched.get("id", "")
        else:
            comp.fields.pop("rule_block", None)
            comp.fields.pop("rule_id", None)

        hint = comp.fields.get("block_hint", "").strip()
        if hint:
            comp.block = hint.upper()
            comp.block_confidence = 0.95
            comp.block_evidence = ["Pin Logic block_hint"]
            if matched and matched["block"].upper() != hint.upper():
                comp.block_evidence.append(
                    f"CONFLICT: rule {matched.get('id', '')} suggests {matched['block']}"
                )
            continue
        if matched:
            comp.block = matched["block"]
            comp.block_confidence = 0.75
            comp.block_evidence = [matched.get("id", ""), matched.get("explanation", "")]
        else:
            comp.block = "NEEDS_REVIEW"
            comp.block_confidence = 0.0
            comp.block_evidence = ["No configured classification rule matched"]


def infer_circuit_summary(components, nets) -> dict:
    block_counts = {}
    for c in components:
        block_counts[c.block] = block_counts.get(c.block, 0) + 1
    multi_node_nets = sum(1 for n in nets if len(n.nodes) > 1)
    pin_status_counts: dict[str, int] = {}
    for c in components:
        for p in c.pins:
            pin_status_counts[p.status] = pin_status_counts.get(p.status, 0) + 1
    return {
        "component_count": len(components),
        "net_count": len(nets),
        "multi_node_net_count": multi_node_nets,
        "pin_status_counts": pin_status_counts,
        "functional_block_component_counts": block_counts,
        "analysis_note": "Topology summary is structural; it does not prove circuit function or electrical correctness."
    }
