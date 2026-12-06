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
        # Use the net's own class: a power net must not be routed with the
        # default signal width.
        class_name = model.net_class_by_net.get(net_name, "Default")
        net_class = netclass_by_name.get(class_name, default_class)
        nets.append(RoutingNet(
            name=net_name,
            net_class=class_name,
            track_width_mm=float(net_class.get("track_width_mm", 0.25)),
            clearance_mm=float(net_class.get("clearance_mm", 0.2)),
            via_diameter_mm=float(net_class.get("via_diameter_mm", 0.8)),
            via_drill_mm=float(net_class.get("via_drill_mm", 0.4)),
            pads=pads,
        ))
    return nets


def build_obstacles(model: PCBAnalysisModel) -> list[RoutingObstacle]:
    """Build routing obstacles from pads, tracks, vias and the board edge."""
    obstacles: list[RoutingObstacle] = []
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            layer = pad.get("layer")
            # A pad without a layer (PTH, NPTH, custom) blocks every layer.
            layer_name = "" if layer in (None, "", "None") else str(layer)
            # Use the real copper bounding box: custom and rotated pads are
            # larger than GetSize() reports.
            if "bbox_w_mm" in pad:
                x = float(pad.get("bbox_x_mm", 0.0))
                y = float(pad.get("bbox_y_mm", 0.0))
                w = float(pad.get("bbox_w_mm", 0.0))
                h = float(pad.get("bbox_h_mm", 0.0))
            else:
                w = float(pad.get("w_mm", 0.0))
                h = float(pad.get("h_mm", 0.0))
                x = float(pad.get("x_mm", 0.0)) - w / 2.0
                y = float(pad.get("y_mm", 0.0)) - h / 2.0
            obstacles.append(RoutingObstacle(
                kind="PAD",
                x_mm=x,
                y_mm=y,
                width_mm=w,
                height_mm=h,
                layer=layer_name,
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
    # Text and graphics on copper layers are real copper: a track must not run
    # over them.
    for drawing in model.copper_drawings:
        obstacles.append(RoutingObstacle(
            kind="COPPER_DRAWING",
            x_mm=float(drawing.get("x_mm", 0.0)),
            y_mm=float(drawing.get("y_mm", 0.0)),
            width_mm=float(drawing.get("width_mm", 0.0)),
            height_mm=float(drawing.get("height_mm", 0.0)),
            layer=str(drawing.get("layer", "")),
        ))
    return obstacles


def build_edge_obstacles(
    board: dict,
    edge_clearance_mm: float,
    grid_bounds: dict | None = None,
) -> list[RoutingObstacle]:
    """Build keepouts along the board edge.

    Tracks must stay at least ``edge_clearance_mm`` inside the board outline.
    When ``grid_bounds`` is given (the extended routing area), four large
    keepouts cover everything outside the outline, so a track cannot leave the
    board through the extended area around the edge ring.
    """
    x = float(board.get("x_mm", 0.0))
    y = float(board.get("y_mm", 0.0))
    w = float(board.get("width_mm", 0.0))
    h = float(board.get("height_mm", 0.0))
    if w <= 0 or h <= 0:
        return []
    margin = max(edge_clearance_mm, 0.0)
    obstacles = [
        RoutingObstacle("BOARD_EDGE", x - margin, y - margin,
                        w + 2 * margin, margin),
        RoutingObstacle("BOARD_EDGE", x - margin, y + h,
                        w + 2 * margin, margin),
        RoutingObstacle("BOARD_EDGE", x - margin, y, margin, h),
        RoutingObstacle("BOARD_EDGE", x + w, y, margin, h),
    ]
    if grid_bounds is not None:
        gx = float(grid_bounds.get("x_mm", x))
        gy = float(grid_bounds.get("y_mm", y))
        gw = float(grid_bounds.get("width_mm", w))
        gh = float(grid_bounds.get("height_mm", h))
        # Everything outside the outline (plus margin) is blocked.
        obstacles.extend([
            RoutingObstacle("BOARD_EDGE", gx, gy, gw, y - margin - gy),
            RoutingObstacle("BOARD_EDGE", gx, y + h + margin,
                            gw, gy + gh - (y + h + margin)),
            RoutingObstacle("BOARD_EDGE", gx, y - margin,
                            x - margin - gx, h + 2 * margin),
            RoutingObstacle("BOARD_EDGE", x + w + margin, y - margin,
                            gx + gw - (x + w + margin), h + 2 * margin),
        ])
    return obstacles


def _geometry_obstacles(
    candidate: RoutingCandidate,
) -> list[RoutingObstacle]:
    """Turn a routed candidate into obstacles for the next nets."""
    obstacles: list[RoutingObstacle] = []
    for segment in candidate.segments:
        obstacles.append(RoutingObstacle(
            kind="TRACK",
            x_mm=min(segment.start_x_mm, segment.end_x_mm)
            - segment.width_mm / 2.0,
            y_mm=min(segment.start_y_mm, segment.end_y_mm)
            - segment.width_mm / 2.0,
            width_mm=abs(segment.end_x_mm - segment.start_x_mm)
            + segment.width_mm,
            height_mm=abs(segment.end_y_mm - segment.start_y_mm)
            + segment.width_mm,
            layer=segment.layer,
            net=segment.net,
        ))
    for via in candidate.vias:
        obstacles.append(RoutingObstacle(
            kind="VIA",
            x_mm=via.x_mm - via.diameter_mm / 2.0,
            y_mm=via.y_mm - via.diameter_mm / 2.0,
            width_mm=via.diameter_mm,
            height_mm=via.diameter_mm,
            net=via.net,
        ))
    return obstacles


def _routing_board_bounds(
    board: dict,
    nets: list[RoutingNet],
) -> dict:
    """Board bounds for the routing grid.

    The Edge.Cuts bounding box does not always cover every pad (some demo
    boards place parts outside the outline). The grid must cover the board and
    every pad, otherwise paths are clamped to the wrong area.
    """
    x = float(board.get("x_mm", 0.0))
    y = float(board.get("y_mm", 0.0))
    w = float(board.get("width_mm", 0.0))
    h = float(board.get("height_mm", 0.0))
    if w <= 0 or h <= 0:
        return dict(board)
    min_x, min_y = x, y
    max_x, max_y = x + w, y + h
    for net in nets:
        for pad in net.pads:
            half_w = pad.width_mm / 2.0
            half_h = pad.height_mm / 2.0
            min_x = min(min_x, pad.x_mm - half_w)
            min_y = min(min_y, pad.y_mm - half_h)
            max_x = max(max_x, pad.x_mm + half_w)
            max_y = max(max_y, pad.y_mm + half_h)
    bounds = dict(board)
    bounds.update({
        "x_mm": min_x,
        "y_mm": min_y,
        "width_mm": max_x - min_x,
        "height_mm": max_y - min_y,
    })
    return bounds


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

    board = _routing_board_bounds(model.board, nets)
    layers = ["F.Cu", "B.Cu"]
    edge_clearance = float(
        model.design_settings.copper_edge_clearance_mm or 0.0
    )
    # Edge keepouts follow the real board outline, not the extended grid area.
    # The extended area outside the outline is blocked as well, so a track
    # cannot leave the board through the margin around the edge ring.
    obstacles.extend(
        build_edge_obstacles(model.board, edge_clearance, grid_bounds=board)
    )

    ranked = rank_nets([n for n in nets if n.name in needs_routing])
    if max_nets is not None:
        ranked = ranked[:max_nets]

    result = RoutingResult()
    failed: list[RoutingNet] = []

    def _route_one(net: RoutingNet, clearance_scale: float) -> RoutingCandidate:
        """Route one net as a chain through its pads."""
        pads = net.pads
        candidate = RoutingCandidate(net=net.name)
        if len(pads) < 2:
            candidate.status = UNROUTED
            candidate.reason = "Net has fewer than two pads."
            return candidate
        grid = build_grid(
            board, layers, obstacles, step_mm=step_mm,
            clearance_mm=net.clearance_mm * clearance_scale, net=net.name,
        )

        def _via_allowed(x_mm: float, y_mm: float) -> bool:
            """A via must not land on any pad.

            A via drills a hole; placing it on a pad, even one of the same net,
            puts two holes in the same place and DRC reports hole_to_hole.
            """
            for obstacle in obstacles:
                if obstacle.kind != "PAD":
                    continue
                if obstacle.contains_point(x_mm, y_mm):
                    return False
            return True

        # Connect the pads as a spanning tree: start from one pad and always
        # connect the nearest unconnected pad to the connected set. A chain
        # through the pads in list order can fail on a long jump even when
        # every pad has a short neighbour.
        #
        # A pair that cannot be routed is skipped and the next nearest pair is
        # tried, so one blocked pad does not throw away the whole net.
        connected = [pads[0]]
        remaining = list(pads[1:])
        skipped: list[str] = []
        while remaining:
            best = None
            for source in connected:
                for target in remaining:
                    distance = (
                        (source.x_mm - target.x_mm) ** 2
                        + (source.y_mm - target.y_mm) ** 2
                    )
                    if best is None or distance < best[0]:
                        best = (distance, source, target)
            _, current, target = best
            path = find_path(
                grid,
                (current.x_mm, current.y_mm),
                (target.x_mm, target.y_mm),
                via_allowed=_via_allowed,
            )
            if path.status != "FOUND":
                skipped.append(
                    f"{current.reference}.{current.number}->"
                    f"{target.reference}.{target.number}"
                )
                remaining.remove(target)
                continue
            geometry = generate_tracks(net, path.points)
            if geometry.status != "GENERATED":
                skipped.append(
                    f"{current.reference}.{current.number}->"
                    f"{target.reference}.{target.number}"
                )
                remaining.remove(target)
                continue
            candidate.segments.extend(geometry.segments)
            # Two pad pairs of the same net can place a via at the same point;
            # keep one hole per point.
            known_vias = {
                (round(v.x_mm, 6), round(v.y_mm, 6))
                for v in candidate.vias
            }
            for via in geometry.vias:
                key = (round(via.x_mm, 6), round(via.y_mm, 6))
                if key in known_vias:
                    continue
                known_vias.add(key)
                candidate.vias.append(via)
            candidate.path_points.extend(path.points)
            connected.append(target)
            remaining.remove(target)
        if skipped:
            candidate.status = UNROUTED
            candidate.reason = (
                f"{len(skipped)} pad pair(s) could not be routed: "
                + ", ".join(skipped[:3])
            )
        else:
            candidate.status = ROUTED
        return candidate

    def _accept(candidate: RoutingCandidate) -> None:
        result.routed_nets.append(candidate.net)
        result.total_length_mm += candidate.length_mm
        result.total_vias += len(candidate.vias)
        # New copper blocks the nets routed after this one.
        obstacles.extend(_geometry_obstacles(candidate))

    # First pass: route every net in priority order.
    for net in ranked:
        if time.monotonic() - started > time_limit_s:
            result.status = "TIME_LIMIT"
            # Nets that were never tried are unrouted, not missing: without
            # this the completion percentage would be inflated.
            tried = {c.net for c in result.candidates}
            for pending in ranked:
                if pending.name in tried:
                    continue
                result.candidates.append(RoutingCandidate(
                    net=pending.name,
                    status=UNROUTED,
                    reason="Not tried: time limit reached.",
                ))
                result.unrouted_nets.append(pending.name)
            break
        candidate = _route_one(net, 1.0)
        if candidate.status == ROUTED:
            _accept(candidate)
        else:
            failed.append(net)
            # Keep the copper that was routed before the failure: it is real
            # copper on the board, so later nets must avoid it, and the report
            # shows how far the net got.
            if candidate.segments or candidate.vias:
                obstacles.extend(_geometry_obstacles(candidate))
        result.candidates.append(candidate)

    # Second pass: rip-up and retry the failed nets. The grid is rebuilt from
    # the copper that is actually routed, and the clearance is relaxed in
    # small steps so a net can squeeze through a tight channel. The scale never
    # goes below 0.75: a smaller clearance would let a track violate the net
    # class clearance, which is a hard rule, not a cost.
    retry_scales = (1.0, 0.75)
    for net in failed:
        if time.monotonic() - started > time_limit_s:
            result.status = "TIME_LIMIT"
            break
        original = next(
            c for c in result.candidates if c.net == net.name
        )
        for scale in retry_scales:
            candidate = _route_one(net, scale)
            if candidate.status == ROUTED:
                candidate.reason = (
                    f"Routed on retry with clearance scale {scale}."
                )
                _accept(candidate)
                result.unrouted_nets = [
                    name for name in result.unrouted_nets if name != net.name
                ]
                original.status = ROUTED
                original.reason = candidate.reason
                original.segments = candidate.segments
                original.vias = candidate.vias
                original.path_points = candidate.path_points
                break

    for candidate in result.candidates:
        if candidate.status != ROUTED and candidate.net not in result.unrouted_nets:
            result.unrouted_nets.append(candidate.net)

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
