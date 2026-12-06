"""Auto-layout engine orchestrator (M14).

Runs the full pipeline: roles, topology, groups, zones, connectors, initial
placement, optimization, routing and thermal estimation, M13 feedback and
ranking. Every stage is independent and reports its own status.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ... import __version__
from ..project import load_pcb_project
from .connectors import connector_specs_from_components
from .constraints import evaluate_hard_constraints, evaluate_soft_constraints
from .export import ExportResult, export_solution
from .feedback import FeedbackResult, feedback_penalty, review_candidate
from .geometry import Rect
from .groups import build_placement_groups, group_membership
from .initial import generate_initial_placement, placements_to_rects
from .layout_check import LAYOUT_FAIL, LayoutCheck, check_layout
from .models import (
    SOLUTION_INFEASIBLE,
    SOLUTION_INVALID,
    SOLUTION_VALID,
    CandidateScore,
    ComponentPlacement,
    OptimizationConfig,
    PlacementComponent,
    PlacementSolution,
)
from .optimizer import OptimizationResult, optimize_placement
from .power import estimate_thermal, evaluate_power_path
from .ranking import RankingResult, rank_candidates
from .roles import classify_all
from .routing import estimate_routing
from .topology import analyze_placement_topology
from .zones import allocate_zones


@dataclass
class AutoLayoutResult:
    status: str = "COMPLETED"
    components: list[PlacementComponent] = field(default_factory=list)
    roles: list = field(default_factory=list)
    topology: object = None
    groups: list = field(default_factory=list)
    zones: object = None
    initial: object = None
    optimization: OptimizationResult | None = None
    solutions: list[PlacementSolution] = field(default_factory=list)
    ranking: RankingResult | None = None
    layout_check: LayoutCheck | None = None
    feedback: FeedbackResult | None = None
    export: ExportResult | None = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "engine_version": __version__,
            "status": self.status,
            "reason": self.reason,
            "component_count": len(self.components),
            "group_count": len(self.groups),
            "zone_count": len(self.zones.zones) if self.zones else 0,
            "solution_count": len(self.solutions),
            "best_solution_id": (
                self.ranking.best_solution_id if self.ranking else ""
            ),
            "optimization": (
                self.optimization.to_dict() if self.optimization else None
            ),
            "ranking": self.ranking.to_dict() if self.ranking else None,
            "layout_check": (
                self.layout_check.to_dict() if self.layout_check else None
            ),
            "feedback": self.feedback.to_dict() if self.feedback else None,
            "export": self.export.to_dict() if self.export else None,
        }


def _board_rect(board) -> Rect:
    if isinstance(board, dict):
        return Rect(
            float(board.get("x_mm", 0.0)),
            float(board.get("y_mm", 0.0)),
            float(board.get("width_mm", 0.0)),
            float(board.get("height_mm", 0.0)),
        )
    return Rect(
        float(getattr(board, "origin_x_mm", 0.0)),
        float(getattr(board, "origin_y_mm", 0.0)),
        float(getattr(board, "width_mm", 0.0)),
        float(getattr(board, "height_mm", 0.0)),
    )


def build_placement_components(context, roles, membership) -> list[PlacementComponent]:
    """Build placement components from the M12 PCB project."""
    role_by_ref = {r.reference: r for r in roles}
    layout_result = context.extras.get("layout_result")
    if layout_result is None:
        return []

    components: list[PlacementComponent] = []
    for comp in layout_result.pcb_project.components:
        classification = role_by_ref.get(comp.reference)
        components.append(PlacementComponent(
            reference=comp.reference,
            value=comp.value,
            footprint_id=comp.footprint_id,
            library_id=comp.library_id,
            role=classification.role if classification else "UNKNOWN_ROLE",
            role_confidence=classification.confidence if classification else 0.0,
            role_evidence=list(classification.evidence) if classification else [],
            functional_group=membership.get(comp.reference, ""),
            functional_zone=comp.preferred_zone,
            priority=comp.placement_priority,
            priority_category=comp.priority_category,
            courtyard_w_mm=comp.footprint.courtyard_w_mm,
            courtyard_h_mm=comp.footprint.courtyard_h_mm,
            courtyard_x_mm=comp.footprint.courtyard_w_mm,
            courtyard_y_mm=comp.footprint.courtyard_h_mm,
            pad_count=len(comp.footprint.pads),
            pad_nets=sorted({p.net for p in comp.footprint.pads if p.net}),
            x_mm=comp.x_mm,
            y_mm=comp.y_mm,
            rotation=comp.rotation,
            side=comp.side,
            locked=comp.locked,
            fixed=comp.fixed,
            geometry_verified=comp.footprint.has_geometry,
            provenance="m14.16",
        ))
    return components


def run_auto_layout(
    context,
    pcb_path: Path | None = None,
    config: OptimizationConfig | None = None,
    kicad_cli: str | None = None,
    export_path: Path | None = None,
    run_feedback: bool = True,
) -> AutoLayoutResult:
    """Run the full auto-layout pipeline."""
    config = config or OptimizationConfig()
    result = AutoLayoutResult()

    # 1. Roles and topology.
    roles = classify_all(context)
    result.roles = roles
    membership = group_membership(roles)
    result.topology = analyze_placement_topology(context)

    # 2. Groups and zones.
    groups = build_placement_groups(context, roles)
    result.groups = groups

    board = context.extras.get("layout_result").board \
        if context.extras.get("layout_result") else None
    if board is None:
        result.status = "INFEASIBLE"
        result.reason = "No board geometry; run M12 layout preparation first."
        return result

    zones = allocate_zones(board, groups)
    result.zones = zones
    if zones.status == "INFEASIBLE":
        result.status = SOLUTION_INFEASIBLE
        result.reason = zones.reason
        return result

    # 3. Placement components.
    components = build_placement_components(context, roles, membership)
    result.components = components

    # 4. Initial placement.
    specs = connector_specs_from_components(
        context.extras["layout_result"].pcb_project.components
    )
    initial = generate_initial_placement(
        components, groups, zones, board, specs, seed=config.seed
    )
    result.initial = initial
    if initial.status != "PLACED":
        result.status = SOLUTION_INFEASIBLE
        result.reason = initial.reason
        return result

    # 5. Optimization.
    board_rect = _board_rect(board)
    optimization = optimize_placement(
        initial.placements, components, groups, zones, board_rect, config
    )
    result.optimization = optimization

    # 6. Build a solution from the best placement.
    solution = _build_solution(
        optimization, components, groups, zones, context, config
    )
    result.solutions = [solution]

    # 7. Ranking.
    result.ranking = rank_candidates(result.solutions)

    # 8. Layout quality check: a layout that fails must not be routed.
    layout_check = check_layout(
        solution.component_placements, components, board
    )
    result.layout_check = layout_check
    if layout_check.status == LAYOUT_FAIL:
        solution.status = SOLUTION_INVALID
        result.status = SOLUTION_INVALID
        result.reason = "Layout quality check failed; not exported."
        return result

    # 9. Export the best solution to a PCB copy.
    if export_path is not None and pcb_path is not None:
        export = export_solution(pcb_path, solution, export_path)
        result.export = export
        # 10. M13 feedback on the exported candidate.
        if run_feedback and export.ok:
            feedback = review_candidate(
                export_path,
                context=context,
                zones=zones.zones,
                groups=groups,
                board=board,
                kicad_cli=kicad_cli,
                run_drc=False,
            )
            result.feedback = feedback
            solution.m13_review_reference = {
                "status": feedback.status,
                "blocking_count": feedback.blocking_count,
                "warning_count": feedback.warning_count,
            }
            if not feedback.acceptable:
                solution.status = SOLUTION_INVALID

    if solution.status != SOLUTION_VALID:
        result.status = solution.status

    return result


def _build_solution(
    optimization: OptimizationResult,
    components: list[PlacementComponent],
    groups,
    zones,
    context,
    config: OptimizationConfig,
) -> PlacementSolution:
    """Assemble a PlacementSolution from an optimization result."""
    placements = optimization.best_placements
    rects = placements_to_rects(placements, components)
    by_ref = {c.reference: c for c in components}

    routing = estimate_routing(placements, components, context)
    thermal = estimate_thermal(placements, components)
    power_path = evaluate_power_path(placements, components, context)

    score = CandidateScore(
        hard_violations=optimization.best_evaluation.hard_violations,
        group_dispersion=optimization.best_evaluation.soft_penalty(
            "GROUP_DISPERSION"
        ),
        zone=optimization.best_evaluation.soft_penalty("ZONE_COMPLIANCE"),
        routing=routing.total_cost,
        thermal=len(thermal.close_pairs) * 5.0,
        weights=dict(config.weights),
    )
    score.compute_total()

    zone_assignments = {
        p.reference: p.zone_id for p in placements if p.zone_id
    }

    return PlacementSolution(
        solution_id=f"SOL-{config.seed}",
        engine_version=__version__,
        status=(
            SOLUTION_VALID if optimization.best_evaluation.valid
            else SOLUTION_INVALID
        ),
        component_placements=list(placements),
        zone_assignments=zone_assignments,
        score=score,
        hard_constraint_results=[
            r.to_dict() for r in optimization.best_evaluation.hard_results
        ],
        soft_constraint_results=[
            r.to_dict() for r in optimization.best_evaluation.soft_results
        ],
        routing_estimation=routing.to_dict(),
        thermal_estimation=thermal.to_dict(),
        optimization_metadata={
            "iterations": optimization.iterations_run,
            "accepted": optimization.accepted_moves,
            "rejected": optimization.rejected_moves,
            "stopping_reason": optimization.stopping_reason,
            "seed": optimization.seed,
            "power_path": power_path,
        },
        provenance="m14.16",
    )
