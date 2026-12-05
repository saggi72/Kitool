from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .ai import load_ai_config, run_ai_analysis
from .analysis import (
    classify_components,
    infer_circuit_summary,
    load_rules,
    load_validation_severities,
)
from .blocks import build_hierarchy, classify_blocks, load_block_config
from .circuit import analyze_topology
from .graph import build_connectivity_graph
from .graph_analyzer import analyze_graph
from .kicad import export_netlist, parse_netlist_xml
from .models import Finding
from .parser_validator import validate_netlist
from .pin_logic import apply_pin_logic, check_block_hint_conflicts, load_pin_logic
from .report import write_html, write_json, write_yaml


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze(
    schematic: Path,
    out_dir: Path,
    pin_logic_path: Path | None = None,
    kicad_cli: str | None = None,
    config_dir: Path | None = None,
    ai_config_path: Path | None = None,
    disable_ai: bool = False,
) -> dict:
    schematic = schematic.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    package_root = Path(__file__).resolve().parents[2]
    config_dir = config_dir or package_root / "config"
    block_rules = load_rules(config_dir / "block_rules.yaml")
    block_config = load_block_config(config_dir / "block_hierarchy.yaml")
    severities = load_validation_severities(config_dir / "validation_rules.yaml")
    ai_config = load_ai_config(ai_config_path or config_dir / "ai.yaml")
    if disable_ai:
        ai_config.enabled = False

    xml_path, kicad_version = export_netlist(schematic, kicad_cli)
    try:
        data = parse_netlist_xml(xml_path)
        components, nets = data.components, data.nets
        pin_logic = load_pin_logic(pin_logic_path)
        pin_logic_result = apply_pin_logic(components, pin_logic)
        classify_components(components, block_rules)
        topology = analyze_topology(components, nets)
        block_assignments = classify_blocks(components, topology, block_config)
        functional_blocks = build_hierarchy(
            components, nets, block_assignments, block_config
        )
        ai_result = run_ai_analysis(
            ai_config, components, nets, topology, functional_blocks
        )
        findings = validate_netlist(data, severities)
        findings.extend(_pin_logic_findings(pin_logic_result, severities))
        findings.extend(_pin_logic_findings_from_issues(
            check_block_hint_conflicts(components), severities
        ))
        findings.extend(_circuit_findings(topology, severities))
        findings.extend(_ai_findings(ai_result, severities))
        summary = infer_circuit_summary(components, nets)
        summary["circuit_insight_count"] = len(topology.insights)
        summary["circuit_relationship_count"] = len(topology.relationships)
        summary["ai_status"] = ai_result.status

        circuit_model = {
            "schema_version": 1,
            "engine_version": __version__,
            "source": {"schematic": str(schematic), "sha256": sha256(schematic)},
            "netlist_metadata": data.meta,
            "summary": summary,
            "components": [asdict(c) for c in components],
            "nets": [asdict(n) for n in nets],
            "libparts": {key: asdict(lp) for key, lp in data.libparts.items()},
            "pin_logic": {
                "provenance": pin_logic.provenance,
                "applied_components": pin_logic_result.applied_components,
                "applied_pins": pin_logic_result.applied_pins,
            },
            "circuit_insights": [asdict(i) for i in topology.insights],
            "circuit_relationships": [asdict(r) for r in topology.relationships],
        }
        component_analysis = {
            "schema_version": 1,
            "components": [asdict(a) for a in topology.component_analysis],
        }
        ai_analysis = _ai_analysis_output(ai_result)
        graph = build_connectivity_graph(components, nets, topology)
        graph_analysis = analyze_graph(graph)
        validation = {
            "schema_version": 1,
            "status": "ERROR" if any(f.severity == "ERROR" for f in findings)
                     else "WARNING" if any(f.severity == "WARNING" for f in findings)
                     else "PASS",
            "findings": [asdict(f) for f in findings],
        }

        write_json(out_dir / "circuit_model.json", circuit_model)
        write_json(out_dir / "component_analysis.json", component_analysis)
        write_json(out_dir / "ai_analysis.json", ai_analysis)
        write_json(out_dir / "connectivity_graph.json", graph)
        write_json(out_dir / "graph_analysis.json", graph_analysis)
        write_yaml(out_dir / "functional_blocks.yaml", functional_blocks)
        write_json(out_dir / "validation_report.json", validation)
        write_html(out_dir / "analysis_report.html", summary, findings)
        manifest = {
            "schema_version": 1,
            "engine_version": __version__,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "input": {"schematic": str(schematic), "sha256": sha256(schematic)},
            "pin_logic": pin_logic.provenance if pin_logic_path else None,
            "kicad_version": kicad_version,
            "ai": {
                "enabled": ai_result.enabled,
                "provider": ai_result.provider,
                "model": ai_result.model,
                "status": ai_result.status,
            },
            "outputs": [
                "circuit_model.json", "component_analysis.json",
                "ai_analysis.json", "connectivity_graph.json",
                "graph_analysis.json", "functional_blocks.yaml",
                "validation_report.json", "analysis_report.html"
            ],
        }
        write_json(out_dir / "manifest.json", manifest)
        return {"summary": summary, "validation": validation, "out_dir": str(out_dir)}
    finally:
        shutil.rmtree(xml_path.parent, ignore_errors=True)


def _pin_logic_findings(pin_logic_result, severities: dict[str, str]) -> list[Finding]:
    findings = []
    for issue in pin_logic_result.issues:
        findings.append(Finding(
            rule_id=issue.rule_id,
            severity=severities.get(issue.rule_id, issue.severity),
            message=issue.message,
            subject=issue.subject,
            evidence=issue.evidence,
            status="NOT_VERIFIED",
        ))
    return findings


def _pin_logic_findings_from_issues(issues, severities: dict[str, str]) -> list[Finding]:
    findings = []
    for issue in issues:
        findings.append(Finding(
            rule_id=issue.rule_id,
            severity=severities.get(issue.rule_id, issue.severity),
            message=issue.message,
            subject=issue.subject,
            evidence=issue.evidence,
            status="NOT_VERIFIED",
        ))
    return findings


def _circuit_findings(topology, severities: dict[str, str]) -> list[Finding]:
    findings = []
    for analysis in topology.component_analysis:
        if analysis.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="CIR-001",
                severity=severities.get("CIR-001", "WARNING"),
                message="Component circuit role needs review.",
                subject=analysis.reference,
                evidence={"reference": analysis.reference, "roles": analysis.roles},
                status="NEEDS_REVIEW",
            ))
    for insight in topology.insights:
        if insight.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="CIR-002",
                severity=severities.get("CIR-002", "INFO"),
                message="Circuit insight is not conclusive.",
                subject=insight.insight_id,
                evidence={"kind": insight.kind, "components": insight.components},
                status="NEEDS_REVIEW",
            ))
    return findings


def _ai_analysis_output(ai_result) -> dict:
    output = {
        "schema_version": 1,
        "enabled": ai_result.enabled,
        "provider": ai_result.provider,
        "model": ai_result.model,
        "status": ai_result.status,
        "error": ai_result.error,
        "attempts": ai_result.attempts,
        "elapsed_seconds": ai_result.elapsed_seconds,
        "notes": ai_result.notes,
        "suggestions": [],
        "block_notes": [],
        "questions_for_designer": [],
    }
    if ai_result.validation is not None:
        output["suggestions"] = [
            asdict(s) for s in ai_result.validation.suggestions
        ]
        output["block_notes"] = ai_result.validation.block_notes
        output["questions_for_designer"] = ai_result.validation.questions_for_designer
    return output


def _ai_findings(ai_result, severities: dict[str, str]) -> list[Finding]:
    findings = []
    if ai_result.status == "FAILED":
        findings.append(Finding(
            rule_id="AI-001",
            severity=severities.get("AI-001", "INFO"),
            message="Local AI analysis failed; rule engine results are unaffected.",
            subject="local_ai",
            evidence={"provider": ai_result.provider, "error": ai_result.error},
            status="NOT_VERIFIED",
        ))
        return findings
    if ai_result.validation is None:
        return findings
    for suggestion in ai_result.validation.suggestions:
        if suggestion.status == "REJECTED":
            findings.append(Finding(
                rule_id="AI-002",
                severity=severities.get("AI-002", "WARNING"),
                message="AI suggestion rejected by netlist validation.",
                subject=suggestion.component,
                evidence={"reason": suggestion.rejection_reason},
                status="REJECTED",
            ))
        elif suggestion.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="AI-003",
                severity=severities.get("AI-003", "INFO"),
                message="AI suggestion requires human review.",
                subject=suggestion.component,
                evidence={
                    "suggested_block": suggestion.suggested_block,
                    "confidence": suggestion.confidence,
                    "conflicts": suggestion.conflicts,
                },
                status="NEEDS_REVIEW",
            ))
    return findings
