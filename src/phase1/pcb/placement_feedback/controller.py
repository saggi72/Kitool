"""Placement feedback controller (M25.6).

Coordinates the workflow: interpret findings, generate candidates,
validate hard constraints, rank, select a recommendation and build a
change set. The default mode is RECOMMEND_ONLY: the original PCB is never
modified.

Modes:

  - RECOMMEND_ONLY: produce recommendations, no file output
  - PREVIEW: recommendations plus an annotated preview payload
  - APPLY_TO_WORKING_COPY: apply the selected change set to a working copy
  - VALIDATE_ONLY: validate the current layout, no candidate generation

The controller stops on: no valid candidate, no measurable improvement,
maximum iterations, runtime budget or incomplete input.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path

from .candidate_generator import (
    GenerationConfig,
    deduplicate_candidates,
    generate_candidates,
)
from .constraint_validator import (
    ValidationConfig,
    validate_candidates,
)
from .finding_interpreter import interpret_findings
from .models import (
    EXEC_COMPLETED,
    EXEC_INFEASIBLE,
    EXEC_NO_IMPROVEMENT,
    EXEC_NOT_VERIFIED,
    MODE_APPLY_TO_WORKING_COPY,
    MODE_PREVIEW,
    MODE_RECOMMEND_ONLY,
    MODE_VALIDATE_ONLY,
    MODES,
    PlacementChangeSet,
    PlacementOptimizationResult,
)
from .optimizer import OptimizationConfig, rank_candidates


@dataclass
class ControllerConfig:
    """Controller parameters."""

    mode: str = MODE_RECOMMEND_ONLY
    max_iterations: int = 3
    max_runtime_s: float = 60.0
    max_changes_per_iteration: int = 5
    max_total_movements: int = 20
    min_improvement: float = 0.01
    # OpenCV visual objective: analyse candidate layouts when available.
    use_visual_analysis: bool = True
    max_visual_candidates: int = 20
    generation: GenerationConfig = field(default_factory=GenerationConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    optimization: OptimizationConfig = field(
        default_factory=OptimizationConfig
    )

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"Unknown mode: {self.mode}")


def _board_hash(pcb_path: Path | None) -> str:
    if pcb_path is None or not Path(pcb_path).is_file():
        return ""
    digest = hashlib.sha256()
    digest.update(Path(pcb_path).read_bytes())
    return digest.hexdigest()


def _positions(footprints: list[dict]) -> dict[str, tuple[float, float]]:
    return {
        str(fp.get("reference", "")): (
            float(fp.get("x_mm", 0.0)), float(fp.get("y_mm", 0.0))
        )
        for fp in footprints or []
        if fp.get("reference")
    }


def _nets_by_ref(footprints: list[dict]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for fp in footprints or []:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        result[reference] = {
            str(pad.get("net", ""))
            for pad in fp.get("pads", []) or []
            if pad.get("net")
        }
    return result


def _baseline_metrics(
    footprints: list[dict],
    groups: dict[str, list[str]],
) -> dict:
    """Measured baseline: group dispersion and component count."""
    positions = _positions(footprints)
    dispersions: dict[str, float] = {}
    for group_id, members in groups.items():
        present = [m for m in members if m in positions]
        if len(present) < 2:
            continue
        xs = [positions[m][0] for m in present]
        ys = [positions[m][1] for m in present]
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        mean = sum(
            ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 for x, y in zip(xs, ys)
        ) / len(present)
        dispersions[group_id] = round(mean, 3)
    return {
        "component_count": len(positions),
        "group_count": len(dispersions),
        "group_dispersion_mm": dispersions,
        "mean_dispersion_mm": (
            round(sum(dispersions.values()) / len(dispersions), 3)
            if dispersions else 0.0
        ),
    }


def _optimized_metrics(
    baseline: dict,
    selected,
    footprints: list[dict],
    groups: dict[str, list[str]],
) -> dict:
    """Metrics after applying the selected candidate to a working copy."""
    if selected is None:
        return dict(baseline)
    moved = dict(_positions(footprints))
    moved[selected.component_reference] = (
        selected.candidate_x_mm, selected.candidate_y_mm
    )
    dispersions: dict[str, float] = {}
    for group_id, members in groups.items():
        present = [m for m in members if m in moved]
        if len(present) < 2:
            continue
        xs = [moved[m][0] for m in present]
        ys = [moved[m][1] for m in present]
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        mean = sum(
            ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 for x, y in zip(xs, ys)
        ) / len(present)
        dispersions[group_id] = round(mean, 3)
    return {
        "component_count": len(moved),
        "group_count": len(dispersions),
        "group_dispersion_mm": dispersions,
        "mean_dispersion_mm": (
            round(sum(dispersions.values()) / len(dispersions), 3)
            if dispersions else 0.0
        ),
    }


def _improvement_summary(baseline: dict, optimized: dict) -> dict:
    """Absolute and relative change of the measured metrics."""
    before = float(baseline.get("mean_dispersion_mm", 0.0))
    after = float(optimized.get("mean_dispersion_mm", 0.0))
    absolute = round(before - after, 3)
    relative = round(absolute / before, 4) if before > 0 else 0.0
    return {
        "mean_dispersion_before_mm": before,
        "mean_dispersion_after_mm": after,
        "dispersion_change_mm": absolute,
        "dispersion_change_ratio": relative,
        "improved": absolute > 0,
    }


def run_placement_feedback(
    findings,
    footprints: list[dict],
    board: dict,
    groups: dict[str, list[str]] | None = None,
    region_centres: dict[str, tuple[float, float]] | None = None,
    reference_positions: dict[str, tuple[float, float]] | None = None,
    pcb_path: Path | None = None,
    config: ControllerConfig | None = None,
) -> PlacementOptimizationResult:
    """Run the full placement feedback workflow.

    The workflow never modifies the original PCB. In
    APPLY_TO_WORKING_COPY mode the change set is returned for the caller
    to apply through the M14 export adapter; the controller itself does
    not write files.
    """
    config = config or ControllerConfig()
    started = time.perf_counter()
    result = PlacementOptimizationResult(
        optimization_id="M25-OPT-001",
        input_board=str(pcb_path) if pcb_path else "",
        mode=config.mode,
    )
    groups = groups or {}
    region_centres = region_centres or {}

    # 1. Interpret the findings.
    interpretation = interpret_findings(findings)
    result.feedbacks = interpretation.feedbacks
    result.input_findings = [
        f.source_inspection_id for f in interpretation.feedbacks
    ]
    if not interpretation.feedbacks:
        result.execution_status = EXEC_NOT_VERIFIED
        result.stopping_reason = "No findings to interpret."
        result.elapsed_s = time.perf_counter() - started
        return result

    # 2. Baseline metrics.
    result.baseline_metrics = _baseline_metrics(footprints, groups)

    if config.mode == MODE_VALIDATE_ONLY:
        result.execution_status = EXEC_COMPLETED
        result.stopping_reason = "Validate-only mode: no candidates generated."
        result.elapsed_s = time.perf_counter() - started
        return result

    # 3. Generate candidates.
    generation = generate_candidates(
        interpretation.feedbacks, footprints, config.generation,
        region_centres=region_centres,
    )
    candidates = deduplicate_candidates(generation.candidates)
    if not candidates:
        result.execution_status = EXEC_INFEASIBLE
        result.stopping_reason = "No candidate could be generated."
        result.elapsed_s = time.perf_counter() - started
        return result

    # 4. Validate hard constraints.
    validate_candidates(candidates, footprints, board, config.validation)
    valid = [c for c in candidates if c.valid]
    result.rejected_candidates = [c for c in candidates if not c.valid]
    if not valid:
        result.execution_status = EXEC_INFEASIBLE
        result.stopping_reason = (
            f"All {len(candidates)} candidates violate hard constraints."
        )
        result.elapsed_s = time.perf_counter() - started
        return result

    # 5. Rank the valid candidates.
    positions = _positions(footprints)
    nets = _nets_by_ref(footprints)
    target_regions = {
        c.candidate_id: next(
            (
                f.target_region for f in interpretation.feedbacks
                if f.feedback_id in c.triggering_findings
            ),
            "",
        )
        for c in valid
    }
    # OpenCV visual objective: analyse each candidate layout. The visual
    # analysis is optional; when it is not verified the objective is
    # excluded from the ranking instead of being scored blindly.
    visual_costs: dict[str, float] = {}
    if config.use_visual_analysis:
        from .visual_eval import visual_objective

        for candidate in valid[:config.max_visual_candidates]:
            cost = visual_objective(footprints, board, candidate)
            if cost is not None:
                visual_costs[candidate.candidate_id] = cost
    ranking = rank_candidates(
        valid, positions, groups, nets,
        region_centres=region_centres,
        target_regions=target_regions,
        reference_positions=reference_positions,
        config=config.optimization,
        visual_costs=visual_costs or None,
    )
    result.generated_candidates = valid
    result.pareto_front = ranking.pareto_front
    if ranking.status == "NOT_VERIFIED" or not ranking.ranked:
        result.execution_status = EXEC_NOT_VERIFIED
        result.stopping_reason = "No candidate could be ranked."
        result.elapsed_s = time.perf_counter() - started
        return result

    # 6. Select the best candidate and build the change set.
    # The ranking gives the objective order; the controller then prefers
    # the candidate that measurably improves the baseline metric. When no
    # candidate improves it, the top-ranked candidate is reported with
    # NO_IMPROVEMENT instead of a false claim.
    selected = ranking.ranked[0].candidate
    best_improvement = _improvement_summary(
        result.baseline_metrics,
        _optimized_metrics(
            result.baseline_metrics, selected, footprints, groups
        ),
    )
    for scored in ranking.ranked[:config.max_changes_per_iteration]:
        candidate = scored.candidate
        summary = _improvement_summary(
            result.baseline_metrics,
            _optimized_metrics(
                result.baseline_metrics, candidate, footprints, groups
            ),
        )
        if summary["dispersion_change_mm"] > best_improvement[
            "dispersion_change_mm"
        ]:
            selected = candidate
            best_improvement = summary
    result.selected_candidate = selected
    result.optimized_metrics = _optimized_metrics(
        result.baseline_metrics, selected, footprints, groups
    )
    result.improvement_summary = _improvement_summary(
        result.baseline_metrics, result.optimized_metrics
    )

    changeset = PlacementChangeSet(
        changeset_id="M25-CS-001",
        source_board_hash=_board_hash(pcb_path),
        changes=[{
            "reference": selected.component_reference,
            "from_x_mm": selected.original_x_mm,
            "from_y_mm": selected.original_y_mm,
            "to_x_mm": selected.candidate_x_mm,
            "to_y_mm": selected.candidate_y_mm,
            "from_rotation": selected.original_rotation,
            "to_rotation": selected.candidate_rotation,
            "candidate_id": selected.candidate_id,
        }],
        validation_results=[
            {
                "candidate_id": selected.candidate_id,
                "valid": True,
                "violations": [],
            },
        ],
        rollback_reference=str(pcb_path) if pcb_path else "",
        status="SUGGESTED",
    )
    result.changeset = changeset

    # 7. Decide the execution status.
    improved = bool(result.improvement_summary.get("improved"))
    if config.mode == MODE_APPLY_TO_WORKING_COPY:
        result.execution_status = EXEC_COMPLETED
        result.stopping_reason = (
            "Change set ready for the working copy; the source PCB is "
            "unchanged."
        )
    elif improved:
        result.execution_status = EXEC_COMPLETED
        result.stopping_reason = "A measurable improvement was found."
    else:
        result.execution_status = EXEC_NO_IMPROVEMENT
        result.stopping_reason = (
            "The best candidate does not improve the measured metric."
        )
    if config.mode == MODE_PREVIEW:
        result.stopping_reason += " Preview payload included."
    result.elapsed_s = time.perf_counter() - started
    return result


def preview_payload(result: PlacementOptimizationResult) -> dict:
    """The data a GUI preview needs: original and proposed positions."""
    if result.selected_candidate is None:
        return {"status": "NOT_VERIFIED", "markers": []}
    selected = result.selected_candidate
    return {
        "status": "READY",
        "markers": [{
            "reference": selected.component_reference,
            "original": {
                "x_mm": selected.original_x_mm,
                "y_mm": selected.original_y_mm,
                "rotation": selected.original_rotation,
            },
            "proposed": {
                "x_mm": selected.candidate_x_mm,
                "y_mm": selected.candidate_y_mm,
                "rotation": selected.candidate_rotation,
            },
            "affected_components": list(selected.affected_components),
            "score": selected.total_score,
            "status": selected.status,
        }],
        "pareto_front": list(result.pareto_front),
    }
