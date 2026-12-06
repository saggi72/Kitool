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
from .board_growth import (
    BoardGrowthResult,
    BoardGrowthStep,
    board_as_dict,
    grown_board_rect,
)
from .connectors import connector_specs_from_components
from .constraints import evaluate_hard_constraints, evaluate_soft_constraints
from .export import ExportResult, export_solution
from .feedback import FeedbackResult, feedback_penalty, review_candidate
from .geometry import Rect, footprint_rect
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
    growth: BoardGrowthResult | None = None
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
            "growth": self.growth.to_dict() if self.growth else None,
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


def _fixed_footprint_rects(context, components) -> dict[str, Rect]:
    """Courtyards of PCB footprints that are not in the placement set.

    These parts keep their original position, so a placed part must not land on
    them. The data comes from the PCB file itself: the M12 project only holds
    the schematic components, and a board can carry footprints that are not in
    the schematic (for example the other channels of a multi-channel board).
    """
    from ..pcbnew_bridge import PCBNewBridge, PCBNewError

    pcb_path = context.options.pcb_path
    if pcb_path is None:
        return {}
    bridge = PCBNewBridge()
    if not bridge.available():
        return {}
    try:
        data = bridge.extract(pcb_path)
    except PCBNewError:
        return {}

    placed_refs = {c.reference for c in components}
    rects: dict[str, Rect] = {}
    for fp in data.get("footprints", []):
        reference = str(fp.get("reference", ""))
        if not reference or reference in placed_refs:
            continue
        # Use the local (unrotated) courtyard size: footprint_rect applies the
        # rotation itself.
        width = float(fp.get(
            "courtyard_local_w_mm", fp.get("courtyard_w_mm", 0.0)
        ))
        height = float(fp.get(
            "courtyard_local_h_mm", fp.get("courtyard_h_mm", 0.0)
        ))
        if width <= 0 or height <= 0:
            continue
        rects[reference] = footprint_rect(
            float(fp.get("x_mm", 0.0)),
            float(fp.get("y_mm", 0.0)),
            width,
            height,
            float(fp.get("rotation", 0.0)),
            offset_x_mm=float(fp.get("courtyard_local_dx_mm", 0.0)),
            offset_y_mm=float(fp.get("courtyard_local_dy_mm", 0.0)),
        )
    return rects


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
            courtyard_offset_x_mm=comp.footprint.courtyard_offset_x_mm,
            courtyard_offset_y_mm=comp.footprint.courtyard_offset_y_mm,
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

    # 4. Initial placement, optimization and layout check, growing the board
    # when the layout cannot be made valid on the given outline. Footprints
    # that are not being placed keep their position, so their courtyards are
    # keepouts from the first placement on.
    fixed_rects = _fixed_footprint_rects(context, components)
    specs = connector_specs_from_components(
        context.extras["layout_result"].pcb_project.components
    )
    board_rect = _board_rect(board)
    growth = BoardGrowthResult(
        original_width_mm=board_rect.width_mm,
        original_height_mm=board_rect.height_mm,
        final_width_mm=board_rect.width_mm,
        final_height_mm=board_rect.height_mm,
    )
    result.growth = growth

    max_steps = config.grow_max_steps if config.grow_board else 0
    attempt = None
    best_attempt = None
    for step in range(0, max_steps + 1):
        candidate_rect = grown_board_rect(
            board_rect, step, config.grow_step_mm
        )
        candidate_board = board_as_dict(candidate_rect)
        attempt = _attempt_layout(
            context, components, groups, candidate_board, specs,
            fixed_rects, config,
        )
        if attempt is None:
            growth.steps.append(BoardGrowthStep(
                step=step,
                width_mm=candidate_rect.width_mm,
                height_mm=candidate_rect.height_mm,
                hard_violations=-1,
                layout_status="INFEASIBLE",
                accepted=False,
            ))
            continue
        zones, initial, optimization, solution, layout_check = attempt
        valid = (
            layout_check.status != LAYOUT_FAIL
            and solution.status == SOLUTION_VALID
        )
        growth.steps.append(BoardGrowthStep(
            step=step,
            width_mm=candidate_rect.width_mm,
            height_mm=candidate_rect.height_mm,
            hard_violations=optimization.best_evaluation.hard_violations,
            layout_status=layout_check.status,
            accepted=valid,
        ))
        if best_attempt is None or (
            optimization.best_evaluation.hard_violations
            < best_attempt[2].best_evaluation.hard_violations
        ):
            best_attempt = attempt
        if valid:
            break

    if attempt is None:
        result.status = SOLUTION_INFEASIBLE
        result.reason = "No placement could be generated on any board size."
        return result

    zones, initial, optimization, solution, layout_check = attempt
    result.zones = zones
    result.initial = initial
    result.optimization = optimization
    result.solutions = [solution]
    result.layout_check = layout_check
    growth.final_width_mm = growth.steps[-1].width_mm
    growth.final_height_mm = growth.steps[-1].height_mm

    if layout_check.status == LAYOUT_FAIL or solution.status != SOLUTION_VALID:
        # Nothing passed: report the least-bad attempt and do not export.
        if best_attempt is not None and best_attempt is not attempt:
            zones, initial, optimization, solution, layout_check = best_attempt
            result.zones = zones
            result.initial = initial
            result.optimization = optimization
            result.solutions = [solution]
            result.layout_check = layout_check
        growth.status = "FAILED"
        growth.reason = (
            "Layout still has hard violations after "
            f"{len(growth.steps)} board sizes."
        )
        solution.status = SOLUTION_INVALID
        result.status = SOLUTION_INVALID
        result.reason = "Layout quality check failed; not exported."
        return result

    if len(growth.steps) > 1:
        growth.status = "GROWN"
        growth.reason = (
            f"Board grown from {growth.original_width_mm:.0f}x"
            f"{growth.original_height_mm:.0f} mm to "
            f"{growth.final_width_mm:.0f}x{growth.final_height_mm:.0f} mm."
        )
    else:
        growth.status = "NOT_NEEDED"

    # 5. Ranking.
    result.ranking = rank_candidates(result.solutions)

    # 6. Export the best solution to a PCB copy. When the board was grown, the
    # new outline is written to the copy; the source PCB is never modified.
    if export_path is not None and pcb_path is not None:
        outline = None
        if growth.grown:
            outline = {
                "x_mm": board_rect.x_mm,
                "y_mm": board_rect.y_mm,
                "width_mm": growth.final_width_mm,
                "height_mm": growth.final_height_mm,
            }
        export = export_solution(
            pcb_path, solution, export_path, board_outline=outline
        )
        result.export = export
        # 7. M13 feedback on the exported candidate.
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


def _attempt_layout(
    context,
    components,
    groups,
    board,
    specs,
    fixed_rects,
    config: OptimizationConfig,
):
    """Run zones, initial placement, optimization and the layout check.

    Returns (zones, initial, optimization, solution, layout_check) or None when
    the board cannot hold a placement at all.
    """
    zones = allocate_zones(board, groups)
    if zones.status == "INFEASIBLE":
        return None
    initial = generate_initial_placement(
        components, groups, zones, board, specs, seed=config.seed,
        keepouts=list(fixed_rects.values()),
    )
    if initial.status != "PLACED":
        return None
    board_rect = _board_rect(board)
    optimization = optimize_placement(
        initial.placements, components, groups, zones, board_rect, config,
        keepouts=list(fixed_rects.values()),
    )
    solution = _build_solution(
        optimization, components, groups, zones, context, config
    )
    layout_check = check_layout(
        solution.component_placements, components, board,
        fixed_rects=fixed_rects,
    )
    return zones, initial, optimization, solution, layout_check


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
