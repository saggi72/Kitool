from __future__ import annotations
import re
from pathlib import Path
import yaml
from .models import Finding

def load_rules(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("rules", [])

def classify_components(components, rules: list[dict]) -> None:
    ordered = sorted(rules, key=lambda r: int(r.get("priority", 0)), reverse=True)
    for comp in components:
        hint = comp.fields.get("block_hint", "").strip()
        if hint:
            comp.block = hint.upper()
            comp.block_confidence = 0.95
            comp.block_evidence = ["Pin Logic block_hint"]
            continue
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
            comp.block = matched["block"]
            comp.block_confidence = 0.75
            comp.block_evidence = [matched.get("id", ""), matched.get("explanation", "")]
        else:
            comp.block = "NEEDS_REVIEW"
            comp.block_confidence = 0.0
            comp.block_evidence = ["No configured classification rule matched"]

def build_findings(components, nets, pin_logic_mismatches) -> list[Finding]:
    findings = []
    seen = set()
    for c in components:
        if c.reference in seen:
            findings.append(Finding("INP-001", "ERROR", "Duplicate component reference.", c.reference))
        seen.add(c.reference)
        if not c.footprint:
            findings.append(Finding("INP-002", "WARNING", "No footprint assigned.", c.reference))
        if c.block == "NEEDS_REVIEW":
            findings.append(Finding("INP-004", "WARNING", "Functional block needs review.", c.reference))
        for p in c.pins:
            if not p.net:
                findings.append(Finding("INP-005", "INFO", "Unconnected pin.", f"{c.reference}.{p.number}"))
    for mismatch in pin_logic_mismatches:
        findings.append(Finding(
            "INP-003", "WARNING", "Pin Logic entry does not match exported netlist.",
            mismatch.get("reference", ""), mismatch
        ))
    return findings

def infer_circuit_summary(components, nets) -> dict:
    block_counts = {}
    for c in components:
        block_counts[c.block] = block_counts.get(c.block, 0) + 1
    multi_node_nets = sum(1 for n in nets if len(n.nodes) > 1)
    return {
        "component_count": len(components),
        "net_count": len(nets),
        "multi_node_net_count": multi_node_nets,
        "functional_block_component_counts": block_counts,
        "analysis_note": "Topology summary is structural; it does not prove circuit function or electrical correctness."
    }
