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
from typing import Any

from .. import default_config_dir
from ..ai import load_ai_config, run_ai_analysis
from ..analysis import classify_components, infer_circuit_summary, load_rules
from ..blocks import build_hierarchy, classify_blocks, load_block_config
from ..circuit import analyze_topology
from ..circuit.helpers import CircuitContext
from ..graph import build_connectivity_graph
from ..graph_analyzer import analyze_graph
from ..kicad import parse_netlist_xml
from ..knowledge import (
    EvidenceStore,
    build_component_knowledge,
    build_functions,
    build_knowledge_graph,
    build_relationships,
    datasheet_provenance,
    enrich_components,
    evaluate_rules,
    load_component_database,
    load_knowledge_rules,
)
from ..model import build_conflict_records, build_unified_model, check_consistency
from ..models import Finding
from ..parser_validator import validate_netlist
from ..pin_logic import apply_pin_logic, check_block_hint_conflicts, load_pin_logic
from ..pcb import run_layout_preparation
from ..pcb.autolayout import run_auto_layout
from ..pcb.autorouting import run_routing
from ..pcb.review import run_pcb_review
from ..review import run_design_review
from ..understanding import (
    analyze_topologies,
    build_function_principles,
    build_operating_principles,
    build_reasoning_payload,
    run_ai_reasoning,
)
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
    component_db_path: Path | None = None
    user_db_path: Path | None = None
    knowledge_rules_path: Path | None = None
    enable_understanding: bool = True
    enable_review: bool = True
    enable_layout: bool = True
    enable_pcb_review: bool = True
    enable_autolayout: bool = False
    autolayout_iterations: int = 2000
    autolayout_seed: int = 42
    enable_autorouting: bool = False
    routing_step_mm: float = 1.0
    routing_max_nets: int | None = None
    routing_time_limit_s: float = 120.0
    pcb_path: Path | None = None
    pcb_net_currents: dict[str, float] | None = None
    pcb_copper_oz: str | None = None
    override_path: Path | None = None
    net_class_config: Path | None = None
    enable_net_class: bool = True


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
    understanding: dict = field(default_factory=dict)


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
    config_dir = ctx.options.config_dir or default_config_dir()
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
    from ..blocks.override import apply_overrides, load_overrides

    ctx.block_assignments = classify_blocks(
        ctx.data.components, ctx.topology, ctx.block_config
    )
    # M22.1: user overrides are applied after the automatic classification,
    # so a user lock is never replaced by the rule engine.
    overrides = load_overrides(ctx.options.override_path)
    if overrides.overrides:
        known_blocks = set(ctx.block_config.blocks)
        ctx.block_assignments, conflicts = apply_overrides(
            ctx.block_assignments, overrides, known_blocks
        )
        ctx.extras["override_conflicts"] = conflicts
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


def _stage_knowledge(ctx: PipelineContext):
    """Build component knowledge, functions, relationships and evidence."""
    store = EvidenceStore()
    ctx.extras["evidence_store"] = store
    knowledge = build_component_knowledge(ctx.data.components, store)
    database = load_component_database(ctx.options.component_db_path)
    user_database = load_component_database(ctx.options.user_db_path)
    conflicts = enrich_components(knowledge, database, user_database)
    ctx.extras["datasheet_conflicts"] = conflicts
    ctx.extras["datasheet_summary"] = datasheet_provenance(knowledge)
    ctx.extras["component_knowledge"] = knowledge
    ctx.extras["functions"] = build_functions(
        ctx.topology, ctx.functional_blocks, store
    )
    ctx.extras["knowledge_relationships"] = build_relationships(
        ctx.topology, CircuitContext(ctx.data.components, ctx.data.nets), store
    )
    return knowledge


def _stage_knowledge_rules(ctx: PipelineContext):
    """Evaluate engineering knowledge rules."""
    rules_path = ctx.options.knowledge_rules_path
    if rules_path is None:
        rules_path = ctx.config_dir / "knowledge_rules.yaml"
    rules = load_knowledge_rules(rules_path)
    ctx.extras["knowledge_rules"] = rules
    evaluations = evaluate_rules(
        rules,
        CircuitContext(ctx.data.components, ctx.data.nets),
        ctx.extras.get("component_knowledge", []),
        ctx.extras["evidence_store"],
    )
    ctx.extras["rule_evaluations"] = evaluations
    return evaluations


def _stage_topology_understanding(ctx: PipelineContext):
    """Match supported topologies and build operating principles."""
    circuit_ctx = CircuitContext(ctx.data.components, ctx.data.nets)
    matches = analyze_topologies(circuit_ctx)
    ctx.extras["topology_matches"] = matches
    principles = build_operating_principles(
        matches, circuit_ctx,
        ctx.extras.get("component_knowledge", []),
        ctx.extras.get("rule_evaluations", []),
        ctx.extras["evidence_store"],
    )
    principles.extend(build_function_principles(
        ctx.extras.get("functions", []), circuit_ctx,
        ctx.extras.get("component_knowledge", []),
        ctx.extras["evidence_store"],
    ))
    ctx.extras["principles"] = principles
    return matches


def _stage_knowledge_graph(ctx: PipelineContext):
    """Build the two-layer circuit knowledge graph."""
    graph = build_knowledge_graph(
        ctx.graph or {},
        ctx.extras.get("component_knowledge", []),
        ctx.extras.get("functions", []),
        ctx.extras.get("knowledge_relationships", []),
        ctx.extras.get("rule_evaluations", []),
        ctx.extras["evidence_store"],
    )
    graph["topology_matches"] = [
        m.to_dict() for m in ctx.extras.get("topology_matches", [])
    ]
    ctx.extras["knowledge_graph"] = graph
    return graph


def _stage_ai_reasoning(ctx: PipelineContext):
    """Run local AI circuit reasoning with evidence validation."""
    store = ctx.extras["evidence_store"]
    payload = build_reasoning_payload(
        ctx.unified_model or {},
        ctx.functional_blocks or {},
        ctx.extras.get("knowledge_graph", {}),
        ctx.extras.get("component_knowledge", []),
        ctx.extras.get("rule_evaluations", []),
        store,
    )
    reasoning = run_ai_reasoning(
        ctx.ai_config,
        payload,
        component_refs={c.reference for c in ctx.data.components},
        net_names={n.name for n in ctx.data.nets},
        evidence_ids={r.evidence_id for r in store.all()},
    )
    ctx.extras["reasoning"] = reasoning
    return reasoning


def _stage_design_review(ctx: PipelineContext):
    """Run the design review modules and collect findings."""
    review_result = run_design_review(
        ctx.data.components,
        ctx.data.nets,
        ctx.extras.get("component_knowledge", []),
        ctx.extras["evidence_store"],
        unified_model=ctx.unified_model or {},
        ai_config=ctx.ai_config,
    )
    ctx.extras["review_result"] = review_result
    return review_result


def _stage_layout_preparation(ctx: PipelineContext):
    """Run PCB layout preparation."""
    layout_result = run_layout_preparation(
        ctx,
        pcb_path=ctx.options.pcb_path,
        ai_config=ctx.ai_config,
    )
    ctx.extras["layout_result"] = layout_result
    return layout_result


def _stage_net_class(ctx: PipelineContext):
    """Generate current-aware net classes (M22.2).

    Runs before the PCB review so the review can compare the generated
    design widths with the routed widths. The engine never guesses a
    current: without current data the classes are NOT_VERIFIED.
    """
    from ..pcb.net_class import (
        generate_net_classes,
        load_net_class_config,
        summarize,
    )

    config_path = ctx.options.net_class_config
    if config_path is None:
        config_path = ctx.config_dir / "net_class_rules.yaml"
    config = load_net_class_config(config_path)

    # Pin names per net: strong classification evidence.
    net_pin_names: dict[str, list[str]] = {}
    for comp in ctx.data.components:
        for pin in comp.pins:
            if pin.net:
                net_pin_names.setdefault(pin.net, []).append(
                    pin.name or pin.pin_function or ""
                )

    specs = generate_net_classes(
        [net.name for net in ctx.data.nets],
        net_currents=ctx.options.pcb_net_currents,
        net_pin_names=net_pin_names,
        config=config,
        copper_oz=ctx.options.pcb_copper_oz,
    )
    ctx.extras["net_classes"] = specs
    return summarize(specs)


def _stage_pcb_review(ctx: PipelineContext):
    """Run the PCB design rule and layout review."""
    layout_result = ctx.extras.get("layout_result")
    pcb_path = ctx.options.pcb_path
    if pcb_path is None:
        return None
    review_result = run_pcb_review(
        pcb_path,
        context=ctx,
        zones=layout_result.zones if layout_result else None,
        groups=layout_result.groups if layout_result else None,
        board=layout_result.board if layout_result else None,
        kicad_cli=ctx.options.kicad_cli,
        net_currents=ctx.options.pcb_net_currents,
        copper_oz=ctx.options.pcb_copper_oz,
        ai_config=ctx.ai_config,
    )
    ctx.extras["pcb_review_result"] = review_result
    return review_result


def _stage_autolayout(ctx: PipelineContext):
    """Run the PCB intelligent auto-layout engine."""
    from ..pcb.autolayout import OptimizationConfig

    pcb_path = ctx.options.pcb_path
    if pcb_path is None:
        return None
    config = OptimizationConfig(
        iterations=ctx.options.autolayout_iterations,
        seed=ctx.options.autolayout_seed,
    )
    export_path = Path(ctx.options.out_dir) / "optimized_board.kicad_pcb"
    layout = run_auto_layout(
        ctx,
        pcb_path=pcb_path,
        config=config,
        kicad_cli=ctx.options.kicad_cli,
        export_path=export_path,
        run_feedback=False,
    )
    ctx.extras["autolayout_result"] = layout
    return layout


def _stage_autorouting(ctx: PipelineContext):
    """Run the PCB intelligent auto-routing engine."""
    pcb_path = ctx.options.pcb_path
    if pcb_path is None:
        return None
    export_path = Path(ctx.options.out_dir) / "routed_board.kicad_pcb"
    routing = run_routing(
        pcb_path,
        output_pcb=export_path,
        kicad_cli=ctx.options.kicad_cli,
        step_mm=ctx.options.routing_step_mm,
        max_nets=ctx.options.routing_max_nets,
        time_limit_s=ctx.options.routing_time_limit_s,
        validate=True,
    )
    ctx.extras["autorouting_result"] = routing
    return routing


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

    if options.enable_understanding:
        runner.run("knowledge", _stage_knowledge, ctx)
        runner.run("knowledge_rules", _stage_knowledge_rules, ctx)
        runner.run("topology_understanding", _stage_topology_understanding, ctx)
        runner.run("knowledge_graph", _stage_knowledge_graph, ctx)
        runner.run("ai_reasoning", _stage_ai_reasoning, ctx)
    else:
        for name in ("knowledge", "knowledge_rules", "topology_understanding",
                     "knowledge_graph", "ai_reasoning"):
            runner.skip(name, "understanding disabled")

    if options.enable_review and options.enable_understanding:
        runner.run("design_review", _stage_design_review, ctx)
    else:
        runner.skip("design_review", "review disabled")

    if options.enable_layout and options.enable_understanding:
        runner.run("layout_preparation", _stage_layout_preparation, ctx)
    else:
        runner.skip("layout_preparation", "layout disabled")

    # M22.2: current-aware net classes, before the PCB review.
    if options.enable_net_class and options.enable_understanding:
        runner.run("net_class", _stage_net_class, ctx)
    else:
        runner.skip("net_class", "net class generation disabled")

    if (options.enable_pcb_review and options.enable_layout
            and options.pcb_path is not None):
        runner.run("pcb_review", _stage_pcb_review, ctx)
    else:
        runner.skip("pcb_review", "no PCB file or review disabled")

    if (options.enable_autolayout and options.enable_layout
            and options.pcb_path is not None):
        runner.run("autolayout", _stage_autolayout, ctx)
    else:
        runner.skip("autolayout", "auto-layout disabled or no PCB file")

    if (options.enable_autorouting and options.enable_layout
            and options.pcb_path is not None):
        runner.run("autorouting", _stage_autorouting, ctx)
    else:
        runner.skip("autorouting", "auto-routing disabled or no PCB file")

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
