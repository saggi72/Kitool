"""Routing engine orchestrator (M15).

Builds nets from the PCB, analyzes connectivity, ranks nets, routes each net
with A* on a grid, generates track geometry, optionally applies the result to
a PCB copy and validates it with KiCad DRC.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from ..review.data_analyzer import PCBAnalysisModel
from .connectivity import ConnectivityReport, analyze_connectivity
from .constraints import build_constraints
from .drc import RoutingValidation, validate_routing
from .grid import build_grid
from .kicad_adapter import RoutingExportResult, apply_routing
from .models import (
    ROUTED,
    UNROUTED,
    RoutingCandidate,
    RoutingNet,
    RoutingObstacle,
    RoutingPad,
    RoutingResult,
)
from .pathfinding import find_path
from .priority import rank_nets
from .track_gen import generate_tracks


@dataclass
class RoutingRunResult:
    status: str = "COMPLETED"
    result: RoutingResult = field(default_factory=RoutingResult)
    connectivity: ConnectivityReport | None = None
    export: RoutingExportResult | None = None
    validation: RoutingValidation | None = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "reason": self.reason,
            "result": self.result.to_dict(),
            "connectivity": (
                self.connectivity.to_dict() if self.connectivity else None
            ),
            "export": self.export.to_dict() if self.export else None,
            "validation": (
                self.validation.to_dict() if self.validation else None
            ),
        }


def build_nets(model: PCBAnalysisModel) -> list[RoutingNet]:
    """Build routing nets from the PCB analysis model.

    KiCad unconnected-marker nets (unconnected-(...)) are not electrical nets
    and are excluded.
    """
    netclass_by_name = {nc.get("name", ""): nc for nc in model.net_classes}
    default_class = netclass_by_name.get("Default", {})

    pads_by_net: dict[str, list[RoutingPad]] = {}
    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if not net or net.startswith("unconnected-("):
                continue
            pads_by_net.setdefault(net, []).append(RoutingPad(
                reference=reference,
                number=str(pad.get("number", "")),
                net=net,
                x_mm=float(pad.get("x_mm", 0.0)),
                y_mm=float(pad.get("y_mm", 0.0)),
                width_mm=float(pad.get("w_mm", 0.0)),
                height_mm=float(pad.get("h_mm", 0.0)),
                layer=str(pad.get("layer", "")),
                shape=int(pad.get("shape", 0)),
            ))

    nets: list[RoutingNet] = []
    for net_name, pads in sorted(pads_by_net.items()):
        nets.append(RoutingNet(
            name=net_name,
            net_class="Default",
            track_width_mm=float(default_class.get("track_width_mm", 0.25)),
            clearance_mm=float(default_class.get("clearance_mm", 0.2)),
            via_diameter_mm=float(default_class.get("via_diameter_mm", 0.8)),
            via_drill_mm=float(default_class.get("via_drill_mm", 0.4)),
            pads=pads,
        ))
    return nets


def build_obstacles(model: PCBAnalysisModel) -> list[RoutingObstacle]:
    """Build routing obstacles from pads, tracks and vias."""
    obstacles: list[RoutingObstacle] = []
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            w = float(pad.get("w_mm", 0.0))
            h = float(pad.get("h_mm", 0.0))
            obstacles.append(RoutingObstacle(
                kind="PAD",
                x_mm=float(pad.get("x_mm", 0.0)) - w / 2.0,
                y_mm=float(pad.get("y_mm", 0.0)) - h / 2.0,
                width_mm=w,
                height_mm=h,
                layer=str(pad.get("layer", "")),
                net=str(pad.get("net", "")),
                reference=str(fp.get("reference", "")),
            ))
    for track in model.tracks:
        obstacles.append(RoutingObstacle(
            kind="TRACK",
            x_mm=min(track.start_x_mm, track.end_x_mm) - track.width_mm / 2.0,
            y_mm=min(track.start_y_mm, track.end_y_mm) - track.width_mm / 2.0,
            width_mm=abs(track.end_x_mm - track.start_x_mm) + track.width_mm,
            height_mm=abs(track.end_y_mm - track.start_y_mm) + track.width_mm,
            layer=track.layer,
            net=track.net,
        ))
    for via in model.vias:
        obstacles.append(RoutingObstacle(
            kind="VIA",
            x_mm=via.x_mm - via.diameter_mm / 2.0,
            y_mm=via.y_mm - via.diameter_mm / 2.0,
            width_mm=via.diameter_mm,
            height_mm=via.diameter_mm,
            net=via.net,
        ))
    return obstacles


def route_nets(
    model: PCBAnalysisModel,
    step_mm: float = 0.5,
    max_nets: int | None = None,
    time_limit_s: float = 120.0,
) -> RoutingRunResult:
    """Route the unconnected nets of a PCB."""
    started = time.monotonic()
    run = RoutingRunResult()

    nets = build_nets(model)
    obstacles = build_obstacles(model)
    connectivity = analyze_connectivity(
        nets,
        existing_tracks=model.tracks,
        existing_vias=model.vias,
        zone_nets={z.net for z in model.zones if z.filled},
    )
    run.connectivity = connectivity

    needs_routing = set(connectivity.needs_routing)
    if not needs_routing:
        run.result.status = "COMPLETED"
        run.result.routed_nets = [n.name for n in nets]
        return run

    board = model.board
    layers = ["F.Cu", "B.Cu"]
    grid = build_grid(board, layers, obstacles, step_mm=step_mm)

    ranked = rank_nets([n for n in nets if n.name in needs_routing])
    if max_nets is not None:
        ranked = ranked[:max_nets]

    result = RoutingResult()
    for net in ranked:
        if time.monotonic() - started > time_limit_s:
            result.status = "TIME_LIMIT"
            break
        pads = net.pads
        if len(pads) < 2:
            continue
        # Route the net as a chain through its pads.
        candidate = RoutingCandidate(net=net.name)
        current = pads[0]
        success = True
        for target in pads[1:]:
            path = find_path(
                grid,
                (current.x_mm, current.y_mm),
                (target.x_mm, target.y_mm),
            )
            if path.status != "FOUND":
                success = False
                candidate.reason = path.reason
                break
            geometry = generate_tracks(net, path.points)
            if geometry.status != "GENERATED":
                success = False
                candidate.reason = geometry.reason
                break
            candidate.segments.extend(geometry.segments)
            candidate.vias.extend(geometry.vias)
            candidate.path_points.extend(path.points)
            current = target

        if success:
            candidate.status = ROUTED
            result.routed_nets.append(net.name)
            result.total_length_mm += candidate.length_mm
            result.total_vias += len(candidate.vias)
        else:
            candidate.status = UNROUTED
            result.unrouted_nets.append(net.name)
        result.candidates.append(candidate)

    result.elapsed_s = time.monotonic() - started
    run.result = result
    return run


def run_routing(
    pcb_path: Path,
    output_pcb: Path | None = None,
    kicad_cli: str | None = None,
    step_mm: float = 0.5,
    max_nets: int | None = None,
    time_limit_s: float = 120.0,
    validate: bool = True,
) -> RoutingRunResult:
    """Full routing run: analyze, route, export and validate."""
    from ..review.data_analyzer import analyze_pcb

    model = analyze_pcb(pcb_path)
    run = route_nets(
        model, step_mm=step_mm, max_nets=max_nets, time_limit_s=time_limit_s
    )

    if output_pcb is not None and run.result.routed_nets:
        run.export = apply_routing(pcb_path, run.result, output_pcb)
        if validate and run.export.status == "COMPLETED":
            run.validation = validate_routing(
                output_pcb, kicad_cli, baseline_pcb=pcb_path
            )

    return run
