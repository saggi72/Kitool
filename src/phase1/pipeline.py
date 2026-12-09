"""Backward-compatible analysis entry point (M08 wrapper).

Delegates to the unified orchestration pipeline while keeping the original
`analyze()` signature and flat output layout for existing callers and tests.
"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from .kicad import export_netlist, parse_netlist_xml
from .orchestration import AnalysisOptions, ai_analysis_output, run_pipeline
from .report import write_json, write_yaml
from .reporting import build_manifest, write_html_report

# Re-exported for backward compatibility: tests and callers patch these names.
__all__ = ["analyze", "export_netlist", "parse_netlist_xml"]


def analyze(
    schematic: Path,
    out_dir: Path,
    pin_logic_path: Path | None = None,
    kicad_cli: str | None = None,
    config_dir: Path | None = None,
    ai_config_path: Path | None = None,
    disable_ai: bool = False,
    waiver_path: Path | None = None,
    override_path: Path | None = None,
) -> dict:
    """Analyze a KiCad schematic and write the flat output set.

    Returns summary, validation, pipeline status and output directory.
    """
    options = AnalysisOptions(
        out_dir=Path(out_dir),
        pin_logic_path=pin_logic_path,
        kicad_cli=kicad_cli,
        config_dir=config_dir,
        ai_config_path=ai_config_path,
        disable_ai=disable_ai,
        waiver_path=waiver_path,
        override_path=override_path,
        write_outputs=True,
        export_func=export_netlist,
    )
    result, ctx, runner = run_pipeline(schematic, options)
    out_dir = Path(result.out_dir)

    circuit_model = {
        "schema_version": 1,
        "engine_version": ctx.unified_model["project"]["engine_version"],
        "source": {
            "schematic": str(ctx.schematic),
            "sha256": ctx.unified_model["project"].get("schematic_sha256", ""),
        },
        "netlist_metadata": ctx.data.meta,
        "summary": ctx.summary,
        "components": [asdict(c) for c in ctx.data.components],
        "nets": [asdict(n) for n in ctx.data.nets],
        "libparts": {key: asdict(lp) for key, lp in ctx.data.libparts.items()},
        "pin_logic": {
            "provenance": ctx.pin_logic.provenance,
            "applied_components": ctx.pin_logic_result.applied_components,
            "applied_pins": ctx.pin_logic_result.applied_pins,
        },
        "circuit_insights": [asdict(i) for i in ctx.topology.insights],
        "circuit_relationships": [asdict(r) for r in ctx.topology.relationships],
    }
    component_analysis = {
        "schema_version": 1,
        "components": [asdict(a) for a in ctx.topology.component_analysis],
    }
    ai_analysis = ai_analysis_output(ctx.ai_result)

    outputs = [
        "circuit_model.json", "component_analysis.json", "ai_analysis.json",
        "connectivity_graph.json", "graph_analysis.json",
        "functional_blocks.yaml", "validation_report.json",
        "analysis_report.html", "manifest.json", "pipeline_log.json",
        "conflicts.json", "consistency_report.json",
    ]
    manifest = build_manifest(
        engine_version=ctx.unified_model["project"]["engine_version"],
        schematic=ctx.schematic,
        config_dir=ctx.config_dir,
        kicad_version=ctx.kicad_version,
        analysis_status=ctx.validation.status if ctx.validation else "FAILED",
        ai_result=ctx.ai_result,
        pin_logic_path=pin_logic_path,
        outputs=outputs,
    )
    manifest["pipeline_status"] = runner.status
    manifest["consistency_status"] = (ctx.consistency or {}).get("status", "")
    manifest["conflict_count"] = len(ctx.conflicts or [])

    write_json(out_dir / "circuit_model.json", circuit_model)
    write_json(out_dir / "component_analysis.json", component_analysis)
    write_json(out_dir / "ai_analysis.json", ai_analysis)
    write_json(out_dir / "connectivity_graph.json", ctx.graph or {})
    write_json(out_dir / "graph_analysis.json", ctx.graph_analysis or {})
    write_yaml(out_dir / "functional_blocks.yaml", ctx.functional_blocks or {})
    write_json(out_dir / "validation_report.json", result.validation)
    write_json(out_dir / "pipeline_log.json", runner.to_dict())
    write_json(out_dir / "conflicts.json", {
        "schema_version": 1,
        "conflict_count": len(ctx.conflicts or []),
        "conflicts": ctx.conflicts or [],
    })
    write_json(out_dir / "consistency_report.json", ctx.consistency or {})
    write_html_report(
        out_dir / "analysis_report.html",
        summary=ctx.summary,
        validation=result.validation,
        functional_blocks=ctx.functional_blocks,
        circuit_insights=circuit_model["circuit_insights"],
        ai_analysis=ai_analysis,
        manifest=manifest,
        power_tree=None,
        signal_paths=None,
        conflicts=ctx.conflicts,
        consistency=ctx.consistency,
        pipeline=runner.to_dict(),
    )
    write_json(out_dir / "manifest.json", manifest)
    return {
        "summary": ctx.summary,
        "validation": result.validation,
        "out_dir": str(out_dir),
        "pipeline": runner.to_dict(),
        "consistency": ctx.consistency or {},
        "conflicts": ctx.conflicts or [],
    }
