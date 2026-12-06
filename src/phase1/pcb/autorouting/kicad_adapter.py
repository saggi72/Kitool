"""KiCad routing adapter (M15.15).

Creates tracks and vias on a copy of the source PCB through KiCad's pcbnew API
in a subprocess. The source file is never modified. Only new tracks and vias
are added; existing objects are preserved.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..pcbnew_bridge import PCBNewBridge
from .models import RoutingResult

_APPLY_SCRIPT = r'''
import json
import sys

import pcbnew

source = sys.argv[1]
output = sys.argv[2]
payload = json.loads(sys.argv[3])

board = pcbnew.LoadBoard(source)
applied_segments = 0
applied_vias = 0
skipped = []

for segment in payload.get("segments", []):
    net = board.FindNet(segment["net"])
    if net is None:
        skipped.append({"net": segment["net"], "reason": "net not found"})
        continue
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(pcbnew.VECTOR2I(
        pcbnew.FromMM(segment["start_x_mm"]),
        pcbnew.FromMM(segment["start_y_mm"]),
    ))
    track.SetEnd(pcbnew.VECTOR2I(
        pcbnew.FromMM(segment["end_x_mm"]),
        pcbnew.FromMM(segment["end_y_mm"]),
    ))
    track.SetWidth(pcbnew.FromMM(segment["width_mm"]))
    track.SetLayer(board.GetLayerID(segment["layer"]))
    track.SetNet(net)
    board.Add(track)
    applied_segments += 1

for via in payload.get("vias", []):
    net = board.FindNet(via["net"])
    if net is None:
        skipped.append({"net": via["net"], "reason": "net not found"})
        continue
    item = pcbnew.PCB_VIA(board)
    item.SetPosition(pcbnew.VECTOR2I(
        pcbnew.FromMM(via["x_mm"]),
        pcbnew.FromMM(via["y_mm"]),
    ))
    item.SetWidth(pcbnew.FromMM(via["diameter_mm"]))
    item.SetDrill(pcbnew.FromMM(via["drill_mm"]))
    item.SetLayerPair(
        board.GetLayerID(via["from_layer"]),
        board.GetLayerID(via["to_layer"]),
    )
    item.SetNet(net)
    board.Add(item)
    applied_vias += 1

pcbnew.SaveBoard(output, board)

check = pcbnew.LoadBoard(output)
check.BuildConnectivity()
conn = check.GetConnectivity()
print(json.dumps({
    "applied_segments": applied_segments,
    "applied_vias": applied_vias,
    "skipped": skipped,
    "output_tracks": len(check.GetTracks()),
    "unconnected": int(conn.GetUnconnectedCount(False)),
}))
'''


class RoutingExportError(RuntimeError):
    pass


@dataclass
class RoutingExportResult:
    status: str = "FAILED"
    output_path: str = ""
    applied_segments: int = 0
    applied_vias: int = 0
    skipped: list[dict] = field(default_factory=list)
    output_tracks: int = 0
    unconnected: int = 0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "output_path": self.output_path,
            "applied_segments": self.applied_segments,
            "applied_vias": self.applied_vias,
            "skipped": list(self.skipped),
            "output_tracks": self.output_tracks,
            "unconnected": self.unconnected,
            "error": self.error,
        }


def apply_routing(
    source_pcb: Path,
    result: RoutingResult,
    output_pcb: Path,
    bridge: PCBNewBridge | None = None,
) -> RoutingExportResult:
    """Write routed tracks and vias to a copy of the source PCB."""
    source_pcb = Path(source_pcb).resolve()
    output_pcb = Path(output_pcb).resolve()
    if not source_pcb.is_file():
        raise RoutingExportError(f"Source PCB does not exist: {source_pcb}")
    if source_pcb == output_pcb:
        raise RoutingExportError("Output PCB must differ from the source PCB.")

    bridge = bridge or PCBNewBridge()
    if not bridge.available():
        raise RoutingExportError("KiCad Python interpreter not found.")

    segments = []
    vias = []
    for candidate in result.candidates:
        if candidate.status != "ROUTED":
            continue
        for segment in candidate.segments:
            segments.append(segment.to_dict())
        for via in candidate.vias:
            vias.append(via.to_dict())

    output_pcb.parent.mkdir(parents=True, exist_ok=True)
    python = bridge.resolve_python()
    proc = subprocess.run(
        [python, "-c", _APPLY_SCRIPT, str(source_pcb), str(output_pcb),
         json.dumps({"segments": segments, "vias": vias})],
        capture_output=True, text=True, timeout=bridge.timeout,
    )
    if proc.returncode != 0:
        return RoutingExportResult(
            status="FAILED",
            error=proc.stderr.strip()[:500] or "pcbnew apply failed.",
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return RoutingExportResult(status="FAILED", error=f"Invalid output: {exc}")

    return RoutingExportResult(
        status="COMPLETED",
        output_path=str(output_pcb),
        applied_segments=int(data.get("applied_segments", 0)),
        applied_vias=int(data.get("applied_vias", 0)),
        skipped=list(data.get("skipped", [])),
        output_tracks=int(data.get("output_tracks", 0)),
        unconnected=int(data.get("unconnected", 0)),
    )
