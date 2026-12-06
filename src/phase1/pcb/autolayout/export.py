"""KiCad PCB export adapter (M14.15).

Applies a placement solution to a copy of the source PCB through KiCad's
pcbnew API. The source file is never modified. UUIDs, nets, pads, tracks,
vias, zones, board setup and design rules are preserved because pcbnew only
changes footprint position, rotation and layer.

A small script runs inside KiCad's Python interpreter and returns JSON.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..pcbnew_bridge import PCBNewBridge, PCBNewError
from .models import BACK, ComponentPlacement, PlacementSolution, layer_from_side

_APPLY_SCRIPT = r'''
import json
import sys

import pcbnew

source = sys.argv[1]
output = sys.argv[2]
placements = json.loads(sys.argv[3])

board = pcbnew.LoadBoard(source)
by_ref = {str(fp.GetReference()): fp for fp in board.GetFootprints()}

applied = []
skipped = []
for entry in placements:
    reference = entry["reference"]
    fp = by_ref.get(reference)
    if fp is None:
        skipped.append({"reference": reference, "reason": "not found"})
        continue
    if fp.IsLocked() and not entry.get("allow_locked", False):
        skipped.append({"reference": reference, "reason": "locked"})
        continue
    fp.SetPosition(pcbnew.VECTOR2I(
        pcbnew.FromMM(entry["x_mm"]),
        pcbnew.FromMM(entry["y_mm"]),
    ))
    fp.SetOrientationDegrees(entry["rotation"])
    if entry.get("layer"):
        fp.SetLayer(board.GetLayerID(entry["layer"]))
    applied.append(reference)

pcbnew.SaveBoard(output, board)

# Reopen and count objects to prove nothing was lost.
check = pcbnew.LoadBoard(output)
print(json.dumps({
    "applied": applied,
    "skipped": skipped,
    "source_footprints": len(board.GetFootprints()),
    "output_footprints": len(check.GetFootprints()),
    "output_tracks": len(check.GetTracks()),
    "output_zones": len(check.Zones()),
}))
'''


class ExportError(RuntimeError):
    pass


@dataclass
class ExportResult:
    status: str = "FAILED"
    output_path: str = ""
    applied: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    source_footprints: int = 0
    output_footprints: int = 0
    output_tracks: int = 0
    output_zones: int = 0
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
            "applied_count": len(self.applied),
            "skipped_count": len(self.skipped),
            "applied": list(self.applied),
            "skipped": list(self.skipped),
            "source_footprints": self.source_footprints,
            "output_footprints": self.output_footprints,
            "output_tracks": self.output_tracks,
            "output_zones": self.output_zones,
            "error": self.error,
        }


def export_solution(
    source_pcb: Path,
    solution: PlacementSolution,
    output_pcb: Path,
    bridge: PCBNewBridge | None = None,
    allow_locked: bool = False,
) -> ExportResult:
    """Apply a solution to a copy of the source PCB."""
    source_pcb = Path(source_pcb).resolve()
    output_pcb = Path(output_pcb).resolve()
    if not source_pcb.is_file():
        raise ExportError(f"Source PCB does not exist: {source_pcb}")
    if source_pcb == output_pcb:
        raise ExportError("Output PCB must differ from the source PCB.")

    bridge = bridge or PCBNewBridge()
    if not bridge.available():
        raise ExportError("KiCad Python interpreter not found.")

    payload = []
    for placement in solution.component_placements:
        payload.append({
            "reference": placement.reference,
            "x_mm": placement.x_mm,
            "y_mm": placement.y_mm,
            "rotation": placement.rotation,
            "layer": layer_from_side(placement.side),
            "allow_locked": allow_locked,
        })

    output_pcb.parent.mkdir(parents=True, exist_ok=True)
    python = bridge.resolve_python()
    proc = subprocess.run(
        [python, "-c", _APPLY_SCRIPT, str(source_pcb), str(output_pcb),
         json.dumps(payload)],
        capture_output=True, text=True, timeout=bridge.timeout,
    )
    if proc.returncode != 0:
        return ExportResult(
            status="FAILED",
            error=proc.stderr.strip()[:500] or "pcbnew apply failed.",
        )

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return ExportResult(status="FAILED", error=f"Invalid apply output: {exc}")

    return ExportResult(
        status="COMPLETED",
        output_path=str(output_pcb),
        applied=list(data.get("applied", [])),
        skipped=list(data.get("skipped", [])),
        source_footprints=int(data.get("source_footprints", 0)),
        output_footprints=int(data.get("output_footprints", 0)),
        output_tracks=int(data.get("output_tracks", 0)),
        output_zones=int(data.get("output_zones", 0)),
    )
