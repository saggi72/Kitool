"""Unified analysis pipeline (M08.2).

Stages:
  config -> export -> parse -> pin_logic -> classify -> topology -> blocks
  -> ai -> validation -> graph -> consistency -> unified_model -> report

Each stage is isolated: a failure in an optional stage marks the pipeline
COMPLETED_WITH_WARNINGS and the remaining independent stages still run.
"""
from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import __version__
from ..ai import load_ai_config, run_ai_analysis
from ..analysis import classify_components, infer_circuit_summary, load_rules
from ..blocks import build_hierarchy, classify_blocks, load_block_config
from ..circuit import analyze_topology
from ..graph import build_connectivity_graph
from ..graph_analyzer import analyze_graph
from ..kicad import parse_netlist_xml
from ..model import build_conflict_records, build_unified_model, check_consistency
from ..models import Finding
from ..parser_validator import validate_netlist
from ..pin_logic import apply_pin_logic, check_block_hint_conflicts, load_pin_logic
from ..reporting import build_manifest, write_html_report
from ..validation import load_rule_config, load_waivers, run_validation
from .stages import PipelineContext, PipelineRunner


@dataclass
class AnalysisOptions:
    """Options for one analysis run."""

    out_dir: Path
    pin_logic_path: Path | None = None
    kicad_cli: str | None = None
    config_dir: Path | None = None
    ai_config_path: Path | None = None
    disable_ai: bool = False
    waiver_path: Path | None = None
    project_name: str = ""
    write_outputs: bool = True
    export_func: Any = None


@dataclass
class AnalysisResult:
    """Result of one analysis run."""

    summary: dict = field(default_factory=dict)
    validation: dict = field(default_factory=dict)
    out_dir: str = ""
    pipeline: dict = field(default_factory=dict)
    consistency: dict = field(default_factory=dict)
    conflicts: list = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    from ..reporting import sha256_file

    return sha256_file(path)


def _severity_map(rule_config: dict[str, dict]) -> dict[str, str]:
    return {rule_id: rule["severity"] for rule_id, rule in rule_config.items()}


def _pin_logic_findings(pin_logic_result) -> list[Finding]:
    return [
        Finding(
            rule_id=issue.rule_id,
            severity=issue.severity,
            message=issue.message,
            subject=issue.subject,
            evidence=issue.evidence,
            status="WARNING" if issue.severity == "WARNING" else "INFO",
        )
        for issue in pin_logic_result.issues
    ]


def _pin_logic_findings_from_issues(issues) -> list[Finding]:
    return [
        Finding(
            rule_id=issue.rule_id,
            severity=issue.severity,
            message=issue.message,
            subject=issue.subject,
            evidence=issue.evidence,
            status="WARNING" if issue.severity == "WARNING" else "INFO",
        )
        for issue in issues
    ]


def _circuit_findings(topology) -> list[Finding]:
    findings = []
    for analysis in topology.component_analysis:
        if analysis.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="CIR-001",
                severity="WARNING",
                message="Component circuit role needs review.",
                subject=analysis.reference,
                evidence={"reference": analysis.reference, "roles": analysis.roles},
                status="NEEDS_REVIEW",
            ))
    for insight in topology.insights:
        if insight.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="CIR-002",
                severity="INFO",
                message="Circuit insight is not conclusive.",
                subject=insight.insight_id,
                evidence={"kind": insight.kind, "components": insight.components},
                status="NEEDS_REVIEW",
            ))
    return findings


def _ai_findings(ai_result) -> list[Finding]:
    findings = []
    if ai_result.status == "FAILED":
        findings.append(Finding(
            rule_id="AI-001",
            severity="INFO",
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
                severity="WARNING",
                message="AI suggestion rejected by netlist validation.",
                subject=suggestion.component,
                evidence={"reason": suggestion.rejection_reason},
                status="REJECTED",
            ))
        elif suggestion.status == "NEEDS_REVIEW":
            findings.append(Finding(
                rule_id="AI-003",
                severity="INFO",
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


def ai_analysis_output(ai_result) -> dict:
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


def _stage_config(ctx: PipelineContext):
    package_root = Path(__file__).resolve().parents[3]
    config_dir = ctx.options.config_dir or package_root / "config"
    ctx.config_dir = config_dir
    ctx.block_rules = load_rules(config_dir / "block_rules.yaml")
    ctx.block_config = load_block_config(config_dir / "block_hierarchy.yaml")
    ctx.rule_config = load_rule_config(config_dir / "validation_rules.yaml")
    ctx.ai_config = load_ai_config(ctx.options.ai_config_path or config_dir / "ai.yaml")
    if ctx.options.disable_ai:
        ctx.ai_config.enabled = False
    ctx.waivers = load_waivers(ctx.options.waiver_path)
    return config_dir


def _stage_export(ctx: PipelineContext):
    export = ctx.options.export_func or export_netlist
    xml_path, version = export(ctx.schematic, ctx.options.kicad_cli)
    ctx.kicad_version = version
    ctx.extras["xml_path"] = xml_path
    return xml_path


def export_netlist(schematic, cli=None, netlist_format="kicadxml"):
    """Indirection so tests and callers can patch the export function."""
    from ..kicad import export_netlist as _export

    return _export(schematic, cli, netlist_format)


def _stage_parse(ctx: PipelineContext):
    return parse_netlist_xml(ctx.extras["xml_path"])


def _stage_pin_logic(ctx: PipelineContext):
    ctx.pin_logic = load_pin_logic(ctx.options.pin_logic_path)
    return apply_pin_logic(ctx.data.components, ctx.pin_logic)


def _stage_classify(ctx: PipelineContext):
    classify_components(ctx.data.components, ctx.block_rules)
    return True


def _stage_topology(ctx: PipelineContext):
    return analyze_topology(ctx.data.components, ctx.data.nets)


def _stage_blocks(ctx: PipelineContext):
    ctx.block_assignments = classify_blocks(
        ctx.data.components, ctx.topology, ctx.block_config
    )
    return build_hierarchy(
        ctx.data.components, ctx.data.nets, ctx.block_assignments, ctx.block_config
    )


def _stage_ai(ctx: PipelineContext):
    return run_ai_analysis(
        ctx.ai_config, ctx.data.components, ctx.data.nets,
        ctx.topology, ctx.functional_blocks,
    )


def _stage_validation(ctx: PipelineContext):
    engine_findings = validate_netlist(ctx.data, _severity_map(ctx.rule_config))
    engine_findings.extend(_pin_logic_findings(ctx.pin_logic_result))
    engine_findings.extend(_pin_logic_findings_from_issues(
        check_block_hint_conflicts(ctx.data.components)
    ))
    engine_findings.extend(_circuit_findings(ctx.topology))
    engine_findings.extend(_ai_findings(ctx.ai_result))
    return run_validation(
        engine_findings, ctx.data.components, ctx.ai_result,
        ctx.rule_config, ctx.waivers,
    )


def _stage_graph(ctx: PipelineContext):
    ctx.graph = build_connectivity_graph(
        ctx.data.components, ctx.data.nets, ctx.topology
    )
    return analyze_graph(ctx.graph)


def _stage_consistency(ctx: PipelineContext):
    return check_consistency(ctx)


def _stage_unified(ctx: PipelineContext):
    return build_unified_model(ctx)


def run_pipeline(schematic: Path, options: AnalysisOptions) -> tuple[AnalysisResult, PipelineContext, PipelineRunner]:
    """Run the unified analysis pipeline with stage tracking."""
    schematic = Path(schematic).resolve()
    out_dir = Path(options.out_dir)
    if options.write_outputs:
        out_dir.mkdir(parents=True, exist_ok=True)

    ctx = PipelineContext(schematic=schematic, options=options)
    runner = PipelineRunner()

    runner.run("config", _stage_config, ctx, required=True)
    runner.run("export", _stage_export, ctx, required=True)
    try:
        runner.run("parse", _stage_parse, ctx, output_key="data", required=True)
    finally:
        xml_path = ctx.extras.get("xml_path")
        if xml_path is not None:
            shutil.rmtree(Path(xml_path).parent, ignore_errors=True)

    runner.run("pin_logic", _stage_pin_logic, ctx, output_key="pin_logic_result")
    runner.run("classify", _stage_classify, ctx)
    runner.run("topology", _stage_topology, ctx, output_key="topology")
    runner.run("blocks", _stage_blocks, ctx, output_key="functional_blocks")
    runner.run("ai", _stage_ai, ctx, output_key="ai_result")
    runner.run("validation", _stage_validation, ctx, output_key="validation")
    runner.run("graph", _stage_graph, ctx, output_key="graph_analysis")
    runner.run("consistency", _stage_consistency, ctx, output_key="consistency")
    runner.run("unified_model", _stage_unified, ctx, output_key="unified_model")

    ctx.summary = infer_circuit_summary(ctx.data.components, ctx.data.nets)
    ctx.summary["circuit_insight_count"] = (
        len(ctx.topology.insights) if ctx.topology is not None else 0
    )
    ctx.summary["circuit_relationship_count"] = (
        len(ctx.topology.relationships) if ctx.topology is not None else 0
    )
    ctx.summary["ai_status"] = ctx.ai_result.status if ctx.ai_result else "DISABLED"
    ctx.conflicts = build_conflict_records(ctx)

    result = AnalysisResult(
        summary=ctx.summary,
        validation=ctx.validation.to_dict() if ctx.validation else {},
        out_dir=str(out_dir),
        pipeline=runner.to_dict(),
        consistency=ctx.consistency or {},
        conflicts=ctx.conflicts,
    )
    return result, ctx, runner
