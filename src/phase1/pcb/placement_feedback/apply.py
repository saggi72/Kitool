"""Working-copy application for placement change sets (M25.7).

Applies a change set to a copy of the source PCB through the M14 export
adapter. The source PCB is never modified: the output path must differ
from the source path, and the adapter verifies the object counts after
the save.

The application is a separate step from the recommendation: the
controller produces the change set, and the caller decides whether to
apply it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..autolayout.export import ExportError, ExportResult, export_solution
from ..autolayout.models import (
    ComponentPlacement,
    PlacementSolution,
    SOLUTION_VALID,
)
from .models import PlacementChangeSet


@dataclass
class ApplyResult:
    """Outcome of applying a change set to a working copy."""

    status: str = "FAILED"
    output_path: str = ""
    applied: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    source_footprints: int = 0
    output_footprints: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return (
            self.status == "COMPLETED"
            and self.source_footprints == self.output_footprints
        )

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "ok": self.ok,
            "output_path": self.output_path,
            "applied": list(self.applied),
            "skipped": [dict(s) for s in self.skipped],
            "source_footprints": self.source_footprints,
            "output_footprints": self.output_footprints,
            "error": self.error,
        }


def changeset_to_solution(changeset: PlacementChangeSet) -> PlacementSolution:
    """Convert a change set into an M14 placement solution.

    Only the changed components enter the solution; the export adapter
    moves exactly those footprints and leaves everything else in place.
    """
    placements = [
        ComponentPlacement(
            reference=str(change["reference"]),
            x_mm=float(change["to_x_mm"]),
            y_mm=float(change["to_y_mm"]),
            rotation=float(change.get("to_rotation", 0.0)),
            placement_reason=f"M25 changeset {changeset.changeset_id}",
            provenance="m25",
        )
        for change in changeset.changes
        if change.get("reference")
    ]
    return PlacementSolution(
        solution_id=changeset.changeset_id,
        status=SOLUTION_VALID,
        component_placements=placements,
        provenance="m25",
    )


def apply_changeset(
    source_pcb: Path,
    changeset: PlacementChangeSet,
    output_pcb: Path,
    bridge=None,
) -> ApplyResult:
    """Apply a change set to a working copy of the source PCB.

    The source PCB is never modified. The output must differ from the
    source; the export adapter raises when it does not.
    """
    source_pcb = Path(source_pcb)
    output_pcb = Path(output_pcb)
    if source_pcb.resolve() == output_pcb.resolve():
        return ApplyResult(
            status="FAILED",
            error="Output PCB must differ from the source PCB.",
        )
    if not changeset.changes:
        return ApplyResult(
            status="FAILED",
            error="The change set has no changes.",
        )

    solution = changeset_to_solution(changeset)
    try:
        export: ExportResult = export_solution(
            source_pcb, solution, output_pcb, bridge=bridge
        )
    except ExportError as exc:
        return ApplyResult(status="FAILED", error=str(exc))

    return ApplyResult(
        status=export.status,
        output_path=export.output_path,
        applied=list(export.applied),
        skipped=list(export.skipped),
        source_footprints=export.source_footprints,
        output_footprints=export.output_footprints,
        error=export.error,
    )
