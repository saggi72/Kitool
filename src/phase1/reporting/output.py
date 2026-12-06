"""Structured output generation (M08.5).

Writes the analysis result into analysis_output/<project>/<analysis_id>/ with
the full M08 file set. power_tree.json and signal_paths.json are only produced
when the data supports them; otherwise they record INSUFFICIENT_DATA and why.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from ..orchestration.runner import AnalysisResult, ai_analysis_output
from ..report import write_json, write_yaml
from ..reporting import build_manifest, write_html_report


def _slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")
    return slug or "project"


def analysis_id(schematic: Path, config_hash: str) -> str:
    """Deterministic analysis ID from the schematic and configuration."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{config_hash[:8]}"


def build_power_tree(ctx) -> dict:
    """Power distribution tree from POWERED_BY edges and power nets."""
    graph = ctx.graph or {}
    power_edges = [e for e in graph.get("edges", []) if e.get("type") == "POWERED_BY"]
    if not power_edges:
        return {
            "schema_version": 1,
            "status": "INSUFFICIENT_DATA",
            "reason": "No POWERED_BY edges: no power_in pin on a recognised power net.",
            "nets": {},
        }
    nets: dict[str, list[dict]] = {}
    for edge in power_edges:
        ref = edge["source"].split(":", 1)[1]
        net = edge["target"].split(":", 2)[-1]
        nets.setdefault(net, []).append({"component": ref, "pin": edge.get("pin", "")})
    return {
        "schema_version": 1,
        "status": "SUGGESTED",
        "nets": {net: sorted(items, key=lambda i: i["component"])
                 for net, items in sorted(nets.items())},
    }


def build_signal_paths(ctx) -> dict:
    """Signal relationships as directed paths."""
    topology = ctx.topology
    if topology is None or not topology.relationships:
        return {
            "schema_version": 1,
            "status": "INSUFFICIENT_DATA",
            "reason": "No circuit relationships detected from the available data.",
            "paths": [],
        }
    signal_kinds = {"SIGNAL_TO", "DRIVES", "CLOCKS", "RESETS", "SENSES"}
    paths = [
        {
            "source": r.source,
            "target": r.target,
            "kind": r.kind,
            "via_net": r.via_net,
            "confidence": r.confidence,
        }
        for r in topology.relationships if r.kind in signal_kinds
    ]
    return {
        "schema_version": 1,
        "status": "SUGGESTED" if paths else "INSUFFICIENT_DATA",
        "paths": paths,
    }


def write_structured_output(
    ctx,
    result: AnalysisResult,
    runner,
    base_dir: Path,
) -> Path:
    """Write the full M08 output set and return the analysis directory."""
    project = _slug(ctx.options.project_name or ctx.schematic.stem)
    manifest_preview = build_manifest(
        engine_version=_engine_version(),
        schematic=ctx.schematic,
        config_dir=ctx.config_dir,
        kicad_version=ctx.kicad_version,
        analysis_status=ctx.validation.status if ctx.validation else "FAILED",
        ai_result=ctx.ai_result,
        pin_logic_path=ctx.options.pin_logic_path,
    )
    config_sha = manifest_preview["configuration"]["sha256"]
    out_dir = Path(base_dir) / project / analysis_id(ctx.schematic, config_sha)
    out_dir.mkdir(parents=True, exist_ok=True)

    ai_analysis = ai_analysis_output(ctx.ai_result)
    power_tree = build_power_tree(ctx)
    signal_paths = build_signal_paths(ctx)
    unified = ctx.unified_model or {}

    outputs = [
        "circuit_model.json", "components.json", "connectivity_graph.json",
        "functional_blocks.json", "power_tree.json", "signal_paths.json",
        "validation_report.json", "ai_analysis.json", "conflicts.json",
        "pipeline_log.json", "manifest.json", "analysis_report.html",
    ]
    manifest = build_manifest(
        engine_version=_engine_version(),
        schematic=ctx.schematic,
        config_dir=ctx.config_dir,
        kicad_version=ctx.kicad_version,
        analysis_status=ctx.validation.status if ctx.validation else "FAILED",
        ai_result=ctx.ai_result,
        pin_logic_path=ctx.options.pin_logic_path,
        outputs=outputs,
    )
    manifest["analysis_id"] = out_dir.name
    manifest["project"] = project
    manifest["pipeline_status"] = runner.status
    manifest["consistency_status"] = (ctx.consistency or {}).get("status", "")
    manifest["conflict_count"] = len(ctx.conflicts or [])

    write_json(out_dir / "circuit_model.json", unified)
    write_json(out_dir / "components.json", {
        "schema_version": 1,
        "components": unified.get("components", []),
    })
    write_json(out_dir / "connectivity_graph.json", ctx.graph or {})
    write_json(out_dir / "functional_blocks.json", ctx.functional_blocks or {})
    write_json(out_dir / "power_tree.json", power_tree)
    write_json(out_dir / "signal_paths.json", signal_paths)
    write_json(out_dir / "validation_report.json", result.validation)
    write_json(out_dir / "ai_analysis.json", ai_analysis)
    write_json(out_dir / "conflicts.json", {
        "schema_version": 1,
        "conflict_count": len(ctx.conflicts or []),
        "conflicts": ctx.conflicts or [],
    })
    write_json(out_dir / "pipeline_log.json", runner.to_dict())
    write_html_report(
        out_dir / "analysis_report.html",
        summary=ctx.summary,
        validation=result.validation,
        functional_blocks=ctx.functional_blocks,
        circuit_insights=unified.get("connectivity", {}).get("relationships", []),
        ai_analysis=ai_analysis,
        manifest=manifest,
        power_tree=power_tree,
        signal_paths=signal_paths,
        conflicts=ctx.conflicts,
        consistency=ctx.consistency,
        pipeline=runner.to_dict(),
    )
    write_json(out_dir / "manifest.json", manifest)

    # M09 understanding output in a dedicated subdirectory.
    if ctx.extras.get("topology_matches") is not None:
        from .understanding_report import write_understanding_output

        write_understanding_output(
            out_dir,
            unified_model=unified,
            component_knowledge=ctx.extras.get("component_knowledge", []),
            topology_matches=ctx.extras.get("topology_matches", []),
            principles=ctx.extras.get("principles", []),
            knowledge_graph=ctx.extras.get("knowledge_graph", {}),
            rule_evaluations=ctx.extras.get("rule_evaluations", []),
            evidence_store=ctx.extras["evidence_store"],
            datasheet_conflicts=ctx.extras.get("datasheet_conflicts", []),
            datasheet_summary=ctx.extras.get("datasheet_summary", {}),
            reasoning=ctx.extras.get("reasoning"),
            functions=ctx.extras.get("functions", []),
            relationships=ctx.extras.get("knowledge_relationships", []),
        )

    # M10 design review output in a dedicated subdirectory.
    if ctx.extras.get("review_result") is not None:
        from .review_report import write_review_output

        write_review_output(
            out_dir,
            review_result=ctx.extras["review_result"],
            unified_model=unified,
            workflow=ctx.extras.get("review_workflow"),
            manifest_extra={
                "analysis_id": out_dir.name,
                "pipeline_status": runner.status,
            },
        )

    # M12 PCB layout preparation output in a dedicated subdirectory.
    layout_result = ctx.extras.get("layout_result")
    if layout_result is not None:
        from ..pcb import write_layout_output

        write_layout_output(
            out_dir,
            layout_result.specification,
            layout_result.pcb_project,
            layout_result.zones,
            layout_result.groups,
            layout_result.board,
            layout_result.constraints,
            layout_result.routing,
            layout_result.priorities,
            layout_result.validation,
        )

    # M13 PCB design review output in a dedicated subdirectory.
    pcb_review_result = ctx.extras.get("pcb_review_result")
    if pcb_review_result is not None:
        from ..pcb.review import write_pcb_review_output

        write_pcb_review_output(
            out_dir,
            pcb_review_result,
            pcb_path=ctx.options.pcb_path,
            schematic_path=ctx.schematic,
        )

    # M14 auto-layout output in a dedicated subdirectory.
    autolayout_result = ctx.extras.get("autolayout_result")
    if autolayout_result is not None:
        from ..pcb.autolayout.report import write_autolayout_output

        write_autolayout_output(
            out_dir,
            autolayout_result,
            pcb_path=ctx.options.pcb_path,
            schematic_path=ctx.schematic,
        )

    # M15 auto-routing output in a dedicated subdirectory.
    autorouting_result = ctx.extras.get("autorouting_result")
    if autorouting_result is not None:
        from ..pcb.autorouting.report import write_routing_output

        write_routing_output(
            out_dir,
            autorouting_result,
            pcb_path=ctx.options.pcb_path,
            schematic_path=ctx.schematic,
        )
    return out_dir


def _engine_version() -> str:
    from .. import __version__

    return __version__
