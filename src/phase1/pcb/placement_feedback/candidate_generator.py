"""Placement candidate generation (M25.3).

Generates placement candidates from actionable feedback. Generation is
separate from evaluation: this module only proposes positions, the
constraint validator decides whether a candidate is valid.

Candidate kinds:

  - LOCAL_TRANSLATION: move one component inside a local search region
  - GROUP_TRANSLATION: move a group, preserving relative positions
  - GROUP_REPOSITION: move a group to an alternative anchor
  - ROTATION: rotate a footprint when the component allows it
  - REGION_ASSIGNMENT: move a component towards its functional region

The search is bounded: a configurable radius, step and candidate limit.
Locked and fixed components never move.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    KIND_GROUP_TRANSLATION,
    KIND_LOCAL_TRANSLATION,
    KIND_REGION_ASSIGNMENT,
    KIND_ROTATION,
    PlacementCandidate,
)


@dataclass
class GenerationConfig:
    """Candidate generation limits."""

    max_candidates_per_component: int = 8
    max_candidates_per_group: int = 6
    max_search_radius_mm: float = 10.0
    step_mm: float = 2.0
    max_rotation_alternatives: int = 3
    rotation_step_deg: float = 90.0
    max_total_candidates: int = 200


@dataclass
class GenerationResult:
    """Result of one candidate generation run."""

    candidates: list[PlacementCandidate] = field(default_factory=list)
    skipped_components: list[dict] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "candidate_count": len(self.candidates),
            "skipped_count": len(self.skipped_components),
            "skipped": [dict(s) for s in self.skipped_components],
            "candidates": [c.to_dict() for c in self.candidates],
        }


def _movable(fp: dict) -> bool:
    return not (fp.get("locked") or fp.get("dnp"))


def _component_centre(fp: dict) -> tuple[float, float]:
    return (float(fp.get("x_mm", 0.0)), float(fp.get("y_mm", 0.0)))


def _offsets(radius_mm: float, step_mm: float,
             limit: int) -> list[tuple[float, float]]:
    """Deterministic ring offsets, nearest first."""
    offsets: list[tuple[float, float]] = []
    rings = int(radius_mm / step_mm) if step_mm > 0 else 0
    for ring in range(1, rings + 1):
        distance = ring * step_mm
        for dx, dy in ((distance, 0.0), (-distance, 0.0),
                       (0.0, distance), (0.0, -distance),
                       (distance, distance), (-distance, distance),
                       (distance, -distance), (-distance, -distance)):
            offsets.append((dx, dy))
            if len(offsets) >= limit:
                return offsets
    return offsets


def generate_local_candidates(
    feedback,
    footprints: list[dict],
    config: GenerationConfig | None = None,
    start_index: int = 0,
) -> list[PlacementCandidate]:
    """Move each affected component inside its local search region."""
    config = config or GenerationConfig()
    by_ref = {str(fp.get("reference", "")): fp for fp in footprints}
    candidates: list[PlacementCandidate] = []
    index = start_index

    for reference in feedback.affected_components:
        fp = by_ref.get(reference)
        if fp is None or not _movable(fp):
            continue
        x0, y0 = _component_centre(fp)
        rotation = float(fp.get("rotation", 0.0) or 0.0)
        offsets = _offsets(
            config.max_search_radius_mm, config.step_mm,
            config.max_candidates_per_component,
        )
        for dx, dy in offsets:
            index += 1
            candidates.append(PlacementCandidate(
                candidate_id=f"CAND-{index:04d}",
                component_reference=reference,
                kind=KIND_LOCAL_TRANSLATION,
                original_x_mm=x0,
                original_y_mm=y0,
                candidate_x_mm=x0 + dx,
                candidate_y_mm=y0 + dy,
                original_rotation=rotation,
                candidate_rotation=rotation,
                affected_components=[reference],
                triggering_findings=[feedback.feedback_id],
                confidence=feedback.confidence,
            ))
            if len(candidates) >= config.max_total_candidates:
                return candidates
    return candidates


def generate_group_candidates(
    feedback,
    footprints: list[dict],
    members: list[str],
    config: GenerationConfig | None = None,
    start_index: int = 0,
) -> list[PlacementCandidate]:
    """Translate a group as a rigid body.

    The candidate records the anchor component; the other members move by
    the same delta. A group with a locked member is skipped: the locked
    position must be preserved.
    """
    config = config or GenerationConfig()
    by_ref = {str(fp.get("reference", "")): fp for fp in footprints}
    present = [ref for ref in members if ref in by_ref]
    if not present:
        return []
    if any(not _movable(by_ref[ref]) for ref in present):
        return []

    anchor = present[0]
    x0, y0 = _component_centre(by_ref[anchor])
    rotation = float(by_ref[anchor].get("rotation", 0.0) or 0.0)
    offsets = _offsets(
        config.max_search_radius_mm, config.step_mm,
        config.max_candidates_per_group,
    )
    candidates: list[PlacementCandidate] = []
    index = start_index
    for dx, dy in offsets:
        index += 1
        candidates.append(PlacementCandidate(
            candidate_id=f"CAND-{index:04d}",
            component_reference=anchor,
            kind=KIND_GROUP_TRANSLATION,
            original_x_mm=x0,
            original_y_mm=y0,
            candidate_x_mm=x0 + dx,
            candidate_y_mm=y0 + dy,
            original_rotation=rotation,
            candidate_rotation=rotation,
            affected_components=list(present),
            triggering_findings=[feedback.feedback_id],
            confidence=feedback.confidence,
        ))
        if len(candidates) >= config.max_total_candidates:
            break
    return candidates


def generate_rotation_candidates(
    feedback,
    footprints: list[dict],
    config: GenerationConfig | None = None,
    start_index: int = 0,
) -> list[PlacementCandidate]:
    """Rotate each affected component by the configured step."""
    config = config or GenerationConfig()
    by_ref = {str(fp.get("reference", "")): fp for fp in footprints}
    candidates: list[PlacementCandidate] = []
    index = start_index

    for reference in feedback.affected_components:
        fp = by_ref.get(reference)
        if fp is None or not _movable(fp):
            continue
        x0, y0 = _component_centre(fp)
        rotation = float(fp.get("rotation", 0.0) or 0.0)
        for step in range(1, config.max_rotation_alternatives + 1):
            index += 1
            candidates.append(PlacementCandidate(
                candidate_id=f"CAND-{index:04d}",
                component_reference=reference,
                kind=KIND_ROTATION,
                original_x_mm=x0,
                original_y_mm=y0,
                candidate_x_mm=x0,
                candidate_y_mm=y0,
                original_rotation=rotation,
                candidate_rotation=(rotation + step * config.rotation_step_deg)
                % 360.0,
                affected_components=[reference],
                triggering_findings=[feedback.feedback_id],
                confidence=feedback.confidence,
            ))
            if len(candidates) >= config.max_total_candidates:
                return candidates
    return candidates


def generate_region_candidates(
    feedback,
    footprints: list[dict],
    region_centre: tuple[float, float],
    config: GenerationConfig | None = None,
    start_index: int = 0,
) -> list[PlacementCandidate]:
    """Move a component towards its functional region centre.

    The candidates step along the line from the component to the region
    centre; the last candidate sits at the centre.
    """
    config = config or GenerationConfig()
    by_ref = {str(fp.get("reference", "")): fp for fp in footprints}
    candidates: list[PlacementCandidate] = []
    index = start_index
    cx, cy = region_centre

    for reference in feedback.affected_components:
        fp = by_ref.get(reference)
        if fp is None or not _movable(fp):
            continue
        x0, y0 = _component_centre(fp)
        rotation = float(fp.get("rotation", 0.0) or 0.0)
        dx = cx - x0
        dy = cy - y0
        distance = (dx * dx + dy * dy) ** 0.5
        if distance <= 1e-9:
            continue
        steps = min(
            config.max_candidates_per_component,
            max(1, int(distance / config.step_mm)),
        )
        for step in range(1, steps + 1):
            fraction = step / steps
            index += 1
            candidates.append(PlacementCandidate(
                candidate_id=f"CAND-{index:04d}",
                component_reference=reference,
                kind=KIND_REGION_ASSIGNMENT,
                original_x_mm=x0,
                original_y_mm=y0,
                candidate_x_mm=x0 + dx * fraction,
                candidate_y_mm=y0 + dy * fraction,
                original_rotation=rotation,
                candidate_rotation=rotation,
                affected_components=[reference],
                triggering_findings=[feedback.feedback_id],
                confidence=feedback.confidence,
            ))
            if len(candidates) >= config.max_total_candidates:
                return candidates
    return candidates


def generate_candidates(
    feedbacks,
    footprints: list[dict],
    config: GenerationConfig | None = None,
    region_centres: dict[str, tuple[float, float]] | None = None,
) -> GenerationResult:
    """Generate candidates for every actionable feedback.

    The generator picks the candidate kind from the feedback category:
    a region finding uses REGION_ASSIGNMENT, a grouping finding uses
    GROUP_TRANSLATION, anything else uses LOCAL_TRANSLATION plus ROTATION.
    """
    config = config or GenerationConfig()
    result = GenerationResult()
    region_centres = region_centres or {}
    index = 0

    for feedback in feedbacks or []:
        if not getattr(feedback, "actionable", False):
            continue
        category = str(getattr(feedback, "failure_category", ""))
        components = list(getattr(feedback, "affected_components", []) or [])
        if not components:
            result.skipped_components.append({
                "feedback_id": feedback.feedback_id,
                "reason": "no affected components",
            })
            continue

        new: list[PlacementCandidate] = []
        if category in ("functional_region", "FUNCTIONAL_ZONE"):
            centre = region_centres.get(feedback.target_region)
            if centre is not None:
                new = generate_region_candidates(
                    feedback, footprints, centre, config, index
                )
            else:
                new = generate_local_candidates(
                    feedback, footprints, config, index
                )
        elif category in ("component_presence", "CONNECTIVITY"):
            new = generate_group_candidates(
                feedback, footprints, components, config, index
            )
        else:
            new = generate_local_candidates(
                feedback, footprints, config, index
            )
            new += generate_rotation_candidates(
                feedback, footprints, config, index + len(new)
            )

        if not new:
            result.skipped_components.append({
                "feedback_id": feedback.feedback_id,
                "reason": "no movable component",
            })
        index += len(new)
        result.candidates.extend(new)
        if len(result.candidates) >= config.max_total_candidates:
            result.candidates = result.candidates[:config.max_total_candidates]
            break

    if not result.candidates:
        result.status = "NOT_VERIFIED"
    return result


def deduplicate_candidates(
    candidates: list[PlacementCandidate],
    tolerance_mm: float = 0.01,
) -> list[PlacementCandidate]:
    """Drop candidates that land on the same position and rotation."""
    seen: set[tuple] = set()
    unique: list[PlacementCandidate] = []
    for candidate in candidates:
        key = (
            candidate.component_reference,
            round(candidate.candidate_x_mm / tolerance_mm),
            round(candidate.candidate_y_mm / tolerance_mm),
            round(candidate.candidate_rotation % 360.0, 1),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique
