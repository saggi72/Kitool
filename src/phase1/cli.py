"""Command-line interface (M08.6).

Commands: analyze, validate, export, inspect, config, doctor.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__, default_config_dir
from .ai import AIConfigError
from .blocks import BlockConfigError
from .kicad import KiCadError, find_kicad_cli
from .pin_logic import PinLogicError
from .validation import WaiverError


def _package_config_dir() -> Path:
    return default_config_dir()


def _print(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_analyze(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    _print({
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "pipeline_status": runner.status,
        "validation_status": result.validation.get("status", ""),
        "consistency_status": result.consistency.get("status", ""),
        "conflict_count": len(result.conflicts),
        "summary": result.summary,
    })
    if runner.status == "FAILED":
        return 2
    if result.validation.get("status") == "FAIL":
        return 2
    return 0


def _cmd_understand(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    understanding_dir = out_dir / "understanding"
    _print({
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "understanding_dir": str(understanding_dir),
        "pipeline_status": runner.status,
        "topology_matches": len(ctx.extras.get("topology_matches", [])),
        "confirmed_topologies": [
            m.topology_id for m in ctx.extras.get("topology_matches", [])
            if m.status == "CONFIRMED"
        ],
        "partial_topologies": [
            m.topology_id for m in ctx.extras.get("topology_matches", [])
            if m.status == "PARTIAL_MATCH"
        ],
        "operating_principles": len(ctx.extras.get("principles", [])),
        "rule_evaluations": len(ctx.extras.get("rule_evaluations", [])),
        "evidence_records": len(ctx.extras["evidence_store"].all()),
        "ai_reasoning_status": (
            ctx.extras["reasoning"].status if ctx.extras.get("reasoning") else "DISABLED"
        ),
    })
    if runner.status == "FAILED":
        return 2
    return 0


def _cmd_review(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
        enable_review=True,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    review_result = ctx.extras.get("review_result")
    review_dir = out_dir / "review"
    payload = {
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "review_dir": str(review_dir),
        "pipeline_status": runner.status,
        "finding_count": len(review_result.findings) if review_result else 0,
        "severity_counts": _severity_counts(review_result) if review_result else {},
        "overall_risk": (
            review_result.risk_assessment.get("overall_risk", "")
            if review_result else ""
        ),
        "recommendation_count": (
            len(review_result.recommendations) if review_result else 0
        ),
        "module_findings": (
            review_result.module_findings if review_result else {}
        ),
        "ai_review_status": (
            review_result.ai_review.status
            if review_result and review_result.ai_review else "DISABLED"
        ),
    }
    _print(payload)
    if runner.status == "FAILED":
        return 2
    return 0


def _severity_counts(review_result) -> dict:
    counts: dict[str, int] = {}
    for finding in review_result.findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def _cmd_gui(args) -> int:
    from .gui.app import run

    return run([])


def _cmd_layout(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
        enable_review=True,
        enable_layout=True,
        pcb_path=args.pcb,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    layout = ctx.extras.get("layout_result")
    payload = {
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "layout_dir": str(out_dir / "pcb_layout"),
        "pipeline_status": runner.status,
        "mode": layout.pcb_project.mode if layout else "",
        "source": layout.pcb_project.source if layout else "",
        "component_count": len(layout.components) if layout else 0,
        "zone_count": len(layout.zones) if layout else 0,
        "group_count": len(layout.groups) if layout else 0,
        "constraint_count": len(layout.constraints) if layout else 0,
        "validation_status": layout.validation.status if layout else "",
        "can_handoff": layout.validation.can_handoff if layout else False,
        "ai_status": (
            layout.ai_result.status if layout and layout.ai_result else "DISABLED"
        ),
    }
    _print(payload)
    if runner.status == "FAILED":
        return 2
    return 0


def _cmd_pcb_review(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    if args.pcb is None:
        print("ERROR: --pcb is required for pcb-review", file=sys.stderr)
        return 1
    net_currents = None
    if args.net_currents is not None:
        import json

        try:
            net_currents = {
                str(net): float(current)
                for net, current in json.loads(
                    args.net_currents.read_text(encoding="utf-8")
                ).items()
            }
        except (OSError, ValueError, AttributeError) as exc:
            print(f"ERROR: cannot read --net-currents: {exc}", file=sys.stderr)
            return 1
    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
        enable_review=True,
        enable_layout=True,
        enable_pcb_review=True,
        pcb_path=args.pcb,
        pcb_net_currents=net_currents,
        pcb_copper_oz=args.copper_oz,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    review = ctx.extras.get("pcb_review_result")
    payload = {
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "pcb_review_dir": str(out_dir / "pcb_review"),
        "pipeline_status": runner.status,
        "overall_status": review.overall_status if review else "",
        "finding_count": len(review.findings) if review else 0,
        "severity_counts": review.severity_counts if review else {},
        "status_counts": review.status_counts if review else {},
        "module_findings": review.module_findings if review else {},
        "drc_violations": (
            len(review.drc_report.violations)
            if review and review.drc_report else 0
        ),
        "ai_status": (
            review.ai_result.status if review and review.ai_result else "DISABLED"
        ),
    }
    _print(payload)
    if runner.status == "FAILED":
        return 2
    return 0


def _cmd_autolayout(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    if args.pcb is None:
        print("ERROR: --pcb is required for autolayout", file=sys.stderr)
        return 1
    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
        enable_review=True,
        enable_layout=True,
        enable_pcb_review=True,
        enable_autolayout=True,
        autolayout_iterations=args.iterations,
        autolayout_seed=args.seed,
        pcb_path=args.pcb,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    layout = ctx.extras.get("autolayout_result")
    payload = {
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "autolayout_dir": str(out_dir / "autolayout"),
        "pipeline_status": runner.status,
        "status": layout.status if layout else "",
        "component_count": len(layout.components) if layout else 0,
        "group_count": len(layout.groups) if layout else 0,
        "zone_count": (
            len(layout.zones.zones) if layout and layout.zones else 0
        ),
        "best_solution_id": (
            layout.ranking.best_solution_id
            if layout and layout.ranking else ""
        ),
        "hard_violations": (
            layout.optimization.best_score.hard_violations
            if layout and layout.optimization else 0
        ),
        "export_ok": (
            layout.export.ok if layout and layout.export else False
        ),
    }
    _print(payload)
    if runner.status == "FAILED":
        return 2
    return 0


def _cmd_route(args) -> int:
    from .orchestration import AnalysisOptions, run_pipeline
    from .reporting.output import write_structured_output

    if args.pcb is None:
        print("ERROR: --pcb is required for route", file=sys.stderr)
        return 1
    options = AnalysisOptions(
        out_dir=args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
        project_name=args.project_name or "",
        component_db_path=args.component_db,
        user_db_path=args.user_db,
        knowledge_rules_path=args.knowledge_rules,
        enable_understanding=True,
        enable_review=True,
        enable_layout=True,
        enable_pcb_review=True,
        enable_autorouting=True,
        routing_step_mm=args.step,
        routing_max_nets=args.max_nets,
        routing_time_limit_s=args.time_limit,
        pcb_path=args.pcb,
    )
    result, ctx, runner = run_pipeline(args.schematic, options)
    out_dir = write_structured_output(ctx, result, runner, args.output)
    routing = ctx.extras.get("autorouting_result")
    payload = {
        "analysis_id": out_dir.name,
        "output_dir": str(out_dir),
        "autorouting_dir": str(out_dir / "autorouting"),
        "pipeline_status": runner.status,
        "status": routing.status if routing else "",
        "routed_count": len(routing.result.routed_nets) if routing else 0,
        "unrouted_count": len(routing.result.unrouted_nets) if routing else 0,
        "completion_pct": (
            round(routing.result.completion_pct, 2) if routing else 0.0
        ),
        "total_length_mm": (
            round(routing.result.total_length_mm, 1) if routing else 0.0
        ),
        "total_vias": routing.result.total_vias if routing else 0,
        "drc_status": (
            routing.validation.status
            if routing and routing.validation else "NOT_RUN"
        ),
        "drc_new_violations": (
            routing.validation.new_violation_count
            if routing and routing.validation else 0
        ),
        "drc_baseline_violations": (
            routing.validation.baseline_violation_count
            if routing and routing.validation else 0
        ),
    }
    _print(payload)
    if runner.status == "FAILED":
        return 2
    return 0


def _cmd_erc(args) -> int:
    from .kicad_flow import run_kicad_erc

    report = run_kicad_erc(args.schematic, args.kicad_cli)
    target = args.output / "erc_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    import json

    target.write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _print({
        "output": str(target),
        "kicad_version": report.kicad_version,
        "error_count": report.error_count,
        "warning_count": report.warning_count,
        "exclusion_count": report.exclusion_count,
        "violation_count": len(report.violations),
    })
    return 0 if report.error_count == 0 else 2


def _cmd_bom(args) -> int:
    from .kicad_flow import run_kicad_bom

    report = run_kicad_bom(
        args.schematic,
        args.kicad_cli,
        fields=args.fields,
        group_by=args.group_by,
        exclude_dnp=args.exclude_dnp,
    )
    target = args.output / "bom.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report.csv_text, encoding="utf-8")
    _print({
        "output": str(target),
        "row_count": len(report.rows),
        "total_components": report.total_components,
        "total_quantity": report.total_quantity,
        "dnp_count": report.dnp_count,
    })
    return 0


def _cmd_flow(args) -> int:
    from .kicad_flow import run_flow

    result = run_flow(
        args.schematic,
        args.output,
        pcb_path=args.pcb,
        kicad_cli=args.kicad_cli,
        run_erc=not args.no_erc,
        run_bom=not args.no_bom,
        run_analysis=not args.no_analysis,
        run_autolayout=args.autolayout,
        run_routing=args.route,
        autolayout_iterations=args.iterations,
        autolayout_seed=args.seed,
        routing_step_mm=args.step,
        routing_max_nets=args.max_nets,
        routing_time_limit_s=args.time_limit,
        open_when_done=args.open,
        project_name=args.project_name or "",
    )
    _print({
        "status": result.status,
        "reason": result.reason,
        "steps": [s.to_dict() for s in result.steps],
        "analysis_dir": result.analysis_dir,
        "layout_pcb": result.layout_pcb,
        "routed_pcb": result.routed_pcb,
        "erc_errors": result.erc.error_count if result.erc else None,
        "bom_rows": len(result.bom.rows) if result.bom else None,
    })
    if result.status == "FAILED":
        return 2
    return 0


def _cmd_override(args) -> int:
    """Manage user overrides for functional block assignment (M22.1)."""
    from .blocks.override import (
        EXCLUDED_BLOCK,
        OP_ASSIGN,
        OP_EXCLUDE,
        OP_LOCK,
        OverrideError,
        build_override,
        load_overrides,
        save_overrides,
    )

    path = args.override_file
    overrides = load_overrides(path)

    if args.list:
        _print(overrides.to_dict())
        return 0

    if args.reset:
        removed = overrides.remove(args.reset)
        if not removed:
            print(f"ERROR: no override for {args.reset}", file=sys.stderr)
            return 1
        save_overrides(overrides, path)
        _print({"removed": args.reset, "path": str(path)})
        return 0

    if not args.reference:
        print("ERROR: a component reference is required", file=sys.stderr)
        return 1

    try:
        if args.exclude:
            override = build_override(
                args.reference, EXCLUDED_BLOCK, OP_EXCLUDE, args.note or ""
            )
        elif args.unlock:
            existing = overrides.get(args.reference)
            if existing is None:
                print(f"ERROR: no override for {args.reference}", file=sys.stderr)
                return 1
            existing.locked = False
            existing.source = "user_override"
            save_overrides(overrides, path)
            _print({"unlocked": args.reference, "path": str(path)})
            return 0
        elif args.lock:
            if not args.block:
                print("ERROR: --lock needs --block", file=sys.stderr)
                return 1
            override = build_override(
                args.reference, args.block, OP_LOCK, args.note or ""
            )
        elif args.block:
            override = build_override(
                args.reference, args.block, OP_ASSIGN, args.note or ""
            )
        else:
            print(
                "ERROR: pass --block, --lock, --unlock, --exclude or --reset",
                file=sys.stderr,
            )
            return 1
    except OverrideError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    overrides.add(override)
    save_overrides(overrides, path)
    _print({
        "reference": override.reference,
        "assigned_block": override.assigned_block,
        "locked": override.locked,
        "excluded": override.excluded,
        "path": str(path),
    })
    return 0


def _cmd_netclass(args) -> int:
    """Generate current-aware net classes (M22.2)."""
    from .kicad import export_netlist, parse_netlist_xml
    from .pcb.net_class import (
        generate_net_classes,
        load_net_class_config,
        summarize,
    )

    config_path = args.net_class_config
    if config_path is None:
        config_path = _package_config_dir() / "net_class_rules.yaml"
    config = load_net_class_config(config_path)

    net_currents = None
    if args.net_currents is not None:
        import json

        try:
            net_currents = {
                str(net): float(current)
                for net, current in json.loads(
                    args.net_currents.read_text(encoding="utf-8")
                ).items()
            }
        except (OSError, ValueError, AttributeError) as exc:
            print(f"ERROR: cannot read --net-currents: {exc}", file=sys.stderr)
            return 1

    # Parse the schematic to get the nets and pin names.
    xml_path, _version = export_netlist(args.schematic, args.kicad_cli)
    try:
        data = parse_netlist_xml(xml_path)
    finally:
        shutil.rmtree(xml_path.parent, ignore_errors=True)

    net_pin_names: dict[str, list[str]] = {}
    for comp in data.components:
        for pin in comp.pins:
            if pin.net:
                net_pin_names.setdefault(pin.net, []).append(
                    pin.name or pin.pin_function or ""
                )

    specs = generate_net_classes(
        [net.name for net in data.nets],
        net_currents=net_currents,
        net_pin_names=net_pin_names,
        config=config,
        copper_oz=args.copper_oz,
    )
    summary = summarize(specs)

    if args.output is not None:
        import json

        target = args.output / "net_classes.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        summary["output"] = str(target)

    _print(summary)
    return 0


def _cmd_stitch(args) -> int:
    """Generate a via stitching plan for the ground net (M23.1)."""
    from .pcb.autorouting.via_stitching import (
        StitchConfig,
        generate_via_stitching,
        summarize,
    )
    from .pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(args.pcb)
    config = StitchConfig(
        spacing_mm=args.spacing,
        inset_mm=args.inset,
        via_diameter_mm=args.via_diameter,
        via_drill_mm=args.via_drill,
        clearance_mm=args.clearance,
        edge_clearance_mm=args.edge_clearance,
        strategy=args.strategy,
    )
    plan = generate_via_stitching(
        model.zones,
        args.net,
        board=model.board,
        config=config,
    )
    summary = summarize([plan])

    if args.output is not None:
        import json

        target = args.output / "via_stitching.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        summary["output"] = str(target)

    _print(summary)
    return 0 if plan.status != "INFEASIBLE" else 2


def _cmd_diffpair(args) -> int:
    """Detect differential pairs in the schematic (M23.2)."""
    from .kicad import export_netlist, parse_netlist_xml
    from .pcb.autorouting.diff_pair import detect_pairs, summarize

    xml_path, _version = export_netlist(args.schematic, args.kicad_cli)
    try:
        data = parse_netlist_xml(xml_path)
    finally:
        shutil.rmtree(xml_path.parent, ignore_errors=True)

    pairs = detect_pairs([net.name for net in data.nets])
    summary = summarize([])
    summary["pair_count"] = len(pairs)
    summary["pairs"] = [p.to_dict() for p in pairs]

    if args.output is not None:
        import json

        target = args.output / "diff_pairs.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        summary["output"] = str(target)

    _print(summary)
    return 0


def _cmd_validate(args) -> int:
    from .pipeline import analyze
    result = analyze(
        args.schematic,
        args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
    )
    _print({
        "status": result["validation"].get("status", ""),
        "counts": result["validation"].get("counts", {}),
        "consistency": result.get("consistency", {}).get("status", ""),
        "conflict_count": len(result.get("conflicts", [])),
    })
    return 0 if result["validation"].get("status") != "FAIL" else 2


def _cmd_export(args) -> int:
    from .pipeline import analyze

    result = analyze(
        args.schematic,
        args.output,
        pin_logic_path=args.pin_logic,
        kicad_cli=args.kicad_cli,
        config_dir=args.config_dir,
        ai_config_path=args.ai_config,
        disable_ai=args.no_ai,
        waiver_path=args.waivers,
        override_path=args.override_file,
    )
    out_dir = Path(result["out_dir"])
    available = sorted(p.name for p in out_dir.iterdir() if p.is_file())
    if args.format == "list":
        _print({"output_dir": str(out_dir), "files": available})
        return 0
    target = out_dir / args.format
    if not target.is_file():
        print(f"ERROR: {args.format} not found. Available: {', '.join(available)}",
              file=sys.stderr)
        return 1
    print(target.read_text(encoding="utf-8"))
    return 0


def _cmd_inspect(args) -> int:
    from .orchestration.runner import export_netlist, parse_netlist_xml

    xml_path, version = export_netlist(args.schematic, args.kicad_cli)
    try:
        data = parse_netlist_xml(xml_path)
    finally:
        shutil.rmtree(xml_path.parent, ignore_errors=True)
    pin_counts: dict[str, int] = {}
    for comp in data.components:
        for pin in comp.pins:
            pin_counts[pin.status] = pin_counts.get(pin.status, 0) + 1
    _print({
        "schematic": str(Path(args.schematic).resolve()),
        "kicad_version": version,
        "netlist_metadata": data.meta,
        "component_count": len(data.components),
        "net_count": len(data.nets),
        "unconnected_marker_nets": len(data.unconnected_nets),
        "libpart_count": len(data.libparts),
        "pin_status_counts": pin_counts,
        "components": [
            {"reference": c.reference, "value": c.value,
             "library_id": c.library_id, "pins": len(c.pins)}
            for c in data.components
        ],
    })
    return 0


def _cmd_config(args) -> int:
    from .analysis import load_rules
    from .blocks import load_block_config
    from .validation import load_rule_config

    config_dir = args.config_dir or _package_config_dir()
    report: dict = {"config_dir": str(config_dir), "files": {}, "errors": []}
    checks = [
        ("block_rules.yaml", lambda p: {"rules": len(load_rules(p))}),
        ("block_hierarchy.yaml", lambda p: {"blocks": len(load_block_config(p).blocks)}),
        ("validation_rules.yaml", lambda p: {"rules": len(load_rule_config(p))}),
        ("ai.yaml", lambda p: {"present": p.is_file()}),
    ]
    for name, check in checks:
        path = config_dir / name
        try:
            report["files"][name] = check(path)
        except Exception as exc:
            report["errors"].append(f"{name}: {exc}")
    _print(report)
    return 0 if not report["errors"] else 1


def _cmd_doctor(args) -> int:
    checks: dict[str, dict] = {}

    checks["python"] = {
        "status": "OK" if sys.version_info >= (3, 10) else "FAIL",
        "version": sys.version.split()[0],
    }
    try:
        import yaml

        checks["pyyaml"] = {"status": "OK", "version": yaml.__version__}
    except ImportError as exc:
        checks["pyyaml"] = {"status": "FAIL", "error": str(exc)}

    try:
        cli = find_kicad_cli(args.kicad_cli)
        checks["kicad_cli"] = {"status": "OK", "path": cli}
    except KiCadError as exc:
        checks["kicad_cli"] = {"status": "FAIL", "error": str(exc)}

    config_dir = args.config_dir or _package_config_dir()
    checks["config_dir"] = {
        "status": "OK" if config_dir.is_dir() else "FAIL",
        "path": str(config_dir),
        "yaml_files": sorted(p.name for p in config_dir.glob("*.yaml"))
        if config_dir.is_dir() else [],
    }

    from .ai import load_ai_config

    try:
        ai_config = load_ai_config(config_dir / "ai.yaml")
        checks["local_ai"] = {
            "status": "OK",
            "enabled": ai_config.enabled,
            "provider": ai_config.provider,
            "model": ai_config.model,
        }
    except AIConfigError as exc:
        checks["local_ai"] = {"status": "FAIL", "error": str(exc)}

    checks["engine"] = {"status": "OK", "version": __version__}
    overall = "OK" if all(c["status"] == "OK" for c in checks.values()) else "FAIL"
    _print({"overall": overall, "checks": checks})
    return 0 if overall == "OK" else 1


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("schematic", type=Path)
    p.add_argument("--output", "--out", dest="output", type=Path,
                   default=Path("analysis_output"))
    p.add_argument("--pin-logic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--config-dir", type=Path)
    p.add_argument("--ai-config", type=Path)
    p.add_argument("--no-ai", action="store_true")
    p.add_argument("--waivers", type=Path)
    p.add_argument("--override-file", type=Path,
                   help="User block overrides (M22.1)")


def _add_understanding(p: argparse.ArgumentParser) -> None:
    p.add_argument("--component-db", type=Path,
                   help="Datasheet component database (YAML or JSON)")
    p.add_argument("--user-db", type=Path,
                   help="User-defined component database (YAML or JSON)")
    p.add_argument("--knowledge-rules", type=Path,
                   help="Knowledge rules file (default: <config-dir>/knowledge_rules.yaml)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="phase1", description="KiCad Phase 1 Circuit Intelligence Engine"
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="Analyze a KiCad project end to end")
    _add_common(p)
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_analyze)

    p = sub.add_parser("understand",
                       help="Circuit understanding and engineering knowledge base")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_understand)

    p = sub.add_parser("review",
                       help="AI circuit design review assistant")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_review)

    p = sub.add_parser("layout",
                       help="PCB layout preparation engine")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--pcb", type=Path, help="Existing .kicad_pcb file")
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_layout)

    p = sub.add_parser("pcb-review",
                       help="PCB design rule and layout review engine")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--pcb", type=Path, required=True,
                   help="Existing .kicad_pcb file")
    p.add_argument("--copper-oz", choices=["0.5oz", "1oz", "2oz", "3oz"],
                   help="Copper weight for track sizing (default: read from "
                        "the board stackup)")
    p.add_argument("--net-currents", type=Path,
                   help="JSON file mapping net name to current in A")
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_pcb_review)

    p = sub.add_parser("autolayout",
                       help="PCB intelligent auto-layout engine")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--pcb", type=Path, required=True,
                   help="Existing .kicad_pcb file")
    p.add_argument("--iterations", type=int, default=2000,
                   help="Optimization iterations (default 2000)")
    p.add_argument("--seed", type=int, default=42,
                   help="Random seed (default 42)")
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_autolayout)

    p = sub.add_parser("route",
                       help="PCB intelligent auto-routing engine")
    _add_common(p)
    _add_understanding(p)
    p.add_argument("--pcb", type=Path, required=True,
                   help="Existing .kicad_pcb file")
    p.add_argument("--step", type=float, default=1.0,
                   help="Routing grid step in mm (default 1.0)")
    p.add_argument("--max-nets", type=int, default=None,
                   help="Maximum nets to route (default all)")
    p.add_argument("--time-limit", type=float, default=120.0,
                   help="Routing time limit in seconds (default 120)")
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_route)

    p = sub.add_parser(
        "netclass",
        help="Generate current-aware net classes (M22.2)",
    )
    p.add_argument("schematic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--output", "--out", dest="output", type=Path,
                   help="Write net_classes.json into this directory")
    p.add_argument("--net-currents", type=Path,
                   help="JSON file mapping net name to current in A")
    p.add_argument("--copper-oz", choices=["0.5oz", "1oz", "2oz", "3oz"],
                   help="Copper weight (default: from the rules file)")
    p.add_argument("--net-class-config", type=Path,
                   help="Net class rules file "
                        "(default: <config-dir>/net_class_rules.yaml)")
    p.set_defaults(func=_cmd_netclass)

    p = sub.add_parser(
        "stitch",
        help="Generate a via stitching plan for the ground net (M23.1)",
    )
    p.add_argument("schematic", type=Path)
    p.add_argument("--pcb", type=Path, required=True,
                   help="Existing .kicad_pcb file")
    p.add_argument("--net", default="GND", help="Net to stitch (default GND)")
    p.add_argument("--spacing", type=float, default=5.0,
                   help="Via spacing in mm (default 5.0)")
    p.add_argument("--inset", type=float, default=0.5,
                   help="Inset from the zone edge in mm (default 0.5)")
    p.add_argument("--via-diameter", type=float, default=0.8,
                   help="Via diameter in mm (default 0.8)")
    p.add_argument("--via-drill", type=float, default=0.4,
                   help="Via drill in mm (default 0.4)")
    p.add_argument("--clearance", type=float, default=0.3,
                   help="Via clearance in mm (default 0.3)")
    p.add_argument("--edge-clearance", type=float, default=0.5,
                   help="Board edge clearance in mm (default 0.5)")
    p.add_argument("--strategy", choices=["perimeter", "grid"],
                   default="grid", help="Stitching strategy (default grid)")
    p.add_argument("--output", "--out", dest="output", type=Path,
                   help="Write via_stitching.json into this directory")
    p.set_defaults(func=_cmd_stitch)

    p = sub.add_parser(
        "diffpair",
        help="Detect differential pairs in the schematic (M23.2)",
    )
    p.add_argument("schematic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--output", "--out", dest="output", type=Path,
                   help="Write diff_pairs.json into this directory")
    p.set_defaults(func=_cmd_diffpair)

    p = sub.add_parser("validate", help="Run validation only")
    _add_common(p)
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser(
        "override",
        help="Manage user overrides for functional block assignment (M22.1)",
    )
    p.add_argument("reference", nargs="?", help="Component reference, e.g. U1")
    p.add_argument("--override-file", type=Path,
                   default=Path("block_overrides.yaml"),
                   help="Override file (default: block_overrides.yaml)")
    p.add_argument("--block", help="Assign the component to this block")
    p.add_argument("--lock", action="store_true",
                   help="Lock the assignment against automatic changes")
    p.add_argument("--unlock", action="store_true",
                   help="Remove the lock from an existing override")
    p.add_argument("--exclude", action="store_true",
                   help="Exclude the component from every block")
    p.add_argument("--reset", metavar="REF",
                   help="Remove the override for this component")
    p.add_argument("--note", help="User note kept with the override")
    p.add_argument("--list", action="store_true",
                   help="List every override in the file")
    p.set_defaults(func=_cmd_override)

    p = sub.add_parser("erc", help="Run KiCad ERC on the schematic")
    p.add_argument("schematic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--output", "--out", dest="output", type=Path,
                   default=Path("analysis_output"))
    p.set_defaults(func=_cmd_erc)

    p = sub.add_parser("bom", help="Export the schematic BOM")
    p.add_argument("schematic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--output", "--out", dest="output", type=Path,
                   default=Path("analysis_output"))
    p.add_argument("--fields", help="Ordered BOM fields (KiCad syntax)")
    p.add_argument("--group-by", help="Fields to group references by")
    p.add_argument("--exclude-dnp", action="store_true",
                   help="Exclude Do-Not-Populate symbols")
    p.set_defaults(func=_cmd_bom)

    p = sub.add_parser(
        "flow",
        help="Full flow: ERC, BOM, analysis, auto-layout, auto-routing",
    )
    _add_common(p)
    p.add_argument("--pcb", type=Path, help="Existing .kicad_pcb file")
    p.add_argument("--no-erc", action="store_true", help="Skip KiCad ERC")
    p.add_argument("--no-bom", action="store_true", help="Skip BOM export")
    p.add_argument("--no-analysis", action="store_true",
                   help="Skip the Phase 1 analysis pipeline")
    p.add_argument("--autolayout", action="store_true",
                   help="Run auto-layout before routing")
    p.add_argument("--route", action="store_true",
                   help="Run auto-routing after layout")
    p.add_argument("--iterations", type=int, default=2000,
                   help="Auto-layout iterations (default 2000)")
    p.add_argument("--seed", type=int, default=42,
                   help="Auto-layout random seed (default 42)")
    p.add_argument("--step", type=float, default=1.0,
                   help="Routing grid step in mm (default 1.0)")
    p.add_argument("--max-nets", type=int, default=None,
                   help="Maximum nets to route (default all)")
    p.add_argument("--time-limit", type=float, default=120.0,
                   help="Routing time limit in seconds (default 120)")
    p.add_argument("--open", action="store_true",
                   help="Open the result in KiCad when done")
    p.add_argument("--project-name", help="Override the project name in outputs")
    p.set_defaults(func=_cmd_flow)

    p = sub.add_parser("export", help="Export one analysis output file")
    _add_common(p)
    p.add_argument("--format", default="list",
                   help="Output file name, or 'list' to list available files")
    p.set_defaults(func=_cmd_export)

    p = sub.add_parser("inspect", help="Inspect a schematic without full analysis")
    p.add_argument("schematic", type=Path)
    p.add_argument("--kicad-cli")
    p.set_defaults(func=_cmd_inspect)

    p = sub.add_parser("config", help="Check configuration files")
    p.add_argument("--config-dir", type=Path)
    p.set_defaults(func=_cmd_config)

    p = sub.add_parser("doctor", help="Check environment and dependencies")
    p.add_argument("--kicad-cli")
    p.add_argument("--config-dir", type=Path)
    p.set_defaults(func=_cmd_doctor)

    p = sub.add_parser("gui", help="Open the desktop engineering workspace")
    p.set_defaults(func=_cmd_gui)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (KiCadError, PinLogicError, BlockConfigError, AIConfigError,
            WaiverError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
