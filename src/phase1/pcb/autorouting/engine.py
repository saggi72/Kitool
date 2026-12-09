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
        seen_pins: set[str] = set()
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if not net or net.startswith("unconnected-("):
                continue
            number = str(pad.get("number", ""))
            # Pads with the same number in one footprint are the same
            # electrical pin (for example a TO-263 tab and its pad 3), so
            # they are already connected and must not be routed as a pair.
            if number and number in seen_pins:
                continue
            if number:
                seen_pins.add(number)
            layers = [str(name) for name in pad.get("layers", []) if name]
            layer = str(pad.get("layer", "") or "")
            if not layers and layer:
                layers = [layer]
            pads_by_net.setdefault(net, []).append(RoutingPad(
                reference=reference,
                number=number,
                net=net,
                x_mm=float(pad.get("x_mm", 0.0)),
                y_mm=float(pad.get("y_mm", 0.0)),
                width_mm=float(pad.get("w_mm", 0.0)),
                height_mm=float(pad.get("h_mm", 0.0)),
                layer=layer or (layers[0] if layers else ""),
                shape=int(pad.get("shape", 0)),
                layers=layers,
                drill_mm=float(pad.get("drill_mm", 0.0) or 0.0),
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
    """Build routing obstacles from pads, tracks, vias and the board edge.

    Every obstacle carries the clearance of its own net class and, for pads and
    vias, the drill diameter. KiCad uses the larger of the two clearances and
    checks hole-to-hole distance, so the router needs both values.
    """
    netclass_by_name = {nc.get("name", ""): nc for nc in model.net_classes}
    default_class = netclass_by_name.get("Default", {})
    min_clearance = float(
        model.design_settings.min_clearance_mm
        or default_class.get("clearance_mm", 0.2)
    )

    def class_clearance(net: str) -> float:
        class_name = model.net_class_by_net.get(net, "Default")
        net_class = netclass_by_name.get(class_name, default_class)
        return float(net_class.get("clearance_mm", min_clearance))

    obstacles: list[RoutingObstacle] = []
    for fp in model.footprints:
        for pad in fp.get("pads", []):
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
            net = str(pad.get("net", ""))
            drill = float(pad.get("drill_mm", 0.0) or 0.0)
            layers = [str(name) for name in pad.get("layers", []) if name]
            layer = str(pad.get("layer", "") or "")
            if not layers and layer:
                layers = [layer]
            # A through-hole pad blocks every copper layer; an SMD pad only
            # the layers it sits on. One obstacle per layer keeps the layer
            # check exact.
            target_layers = layers if layers else [""]
            for layer_name in target_layers:
                obstacles.append(RoutingObstacle(
                    kind="PAD",
                    x_mm=x,
                    y_mm=y,
                    width_mm=w,
                    height_mm=h,
                    layer=layer_name,
                    net=net,
                    reference=str(fp.get("reference", "")),
                    clearance_mm=class_clearance(net),
                    drill_mm=drill,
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
            clearance_mm=class_clearance(track.net),
        ))
    for via in model.vias:
        obstacles.append(RoutingObstacle(
            kind="VIA",
            x_mm=via.x_mm - via.diameter_mm / 2.0,
            y_mm=via.y_mm - via.diameter_mm / 2.0,
            width_mm=via.diameter_mm,
            height_mm=via.diameter_mm,
            net=via.net,
            clearance_mm=class_clearance(via.net),
            drill_mm=via.drill_mm,
        ))
    # Text and graphics on copper layers are real copper: a track must not run
    # over them. They have no net, so the board minimum clearance applies.
    for drawing in model.copper_drawings:
        obstacles.append(RoutingObstacle(
            kind="COPPER_DRAWING",
            x_mm=float(drawing.get("x_mm", 0.0)),
            y_mm=float(drawing.get("y_mm", 0.0)),
            width_mm=float(drawing.get("width_mm", 0.0)),
            height_mm=float(drawing.get("height_mm", 0.0)),
            layer=str(drawing.get("layer", "")),
            clearance_mm=min_clearance,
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
            drill_mm=via.drill_mm,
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
    # Use the board's own copper layers, not a hardcoded pair: a board can
    # have more than two layers, and the layer names must be canonical.
    layers = list(model.board.get("copper_layer_names") or []) or ["F.Cu", "B.Cu"]
    edge_clearance = float(
        model.design_settings.copper_edge_clearance_mm or 0.0
    )
    hole_to_hole_min = float(
        model.design_settings.hole_to_hole_min_mm or 0.25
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

    def _route_one(net: RoutingNet) -> RoutingCandidate:
        """Route one net as a spanning tree through its pads."""
        pads = net.pads
        candidate = RoutingCandidate(net=net.name)
        if len(pads) < 2:
            candidate.status = UNROUTED
            candidate.reason = "Net has fewer than two pads."
            return candidate
        grid = build_grid(
            board, layers, obstacles, step_mm=step_mm,
            clearance_mm=net.clearance_mm, net=net.name,
            track_width_mm=net.track_width_mm,
            edge_clearance_mm=edge_clearance,
        )

        # Spatial index for the hole check: a via only needs the holes near it.
        # Scanning all obstacles for every via candidate is O(obstacles) per
        # expansion and makes a large board crawl.
        hole_cell_mm = 2.0
        hole_index: dict[tuple[int, int], list[RoutingObstacle]] = {}
        for obstacle in obstacles:
            if obstacle.drill_mm <= 0:
                continue
            cx = obstacle.x_mm + obstacle.width_mm / 2.0
            cy = obstacle.y_mm + obstacle.height_mm / 2.0
            key = (int(cx // hole_cell_mm), int(cy // hole_cell_mm))
            hole_index.setdefault(key, []).append(obstacle)

        def _nearby_holes(x_mm: float, y_mm: float):
            """Holes in the cells around a point."""
            base_col = int(x_mm // hole_cell_mm)
            base_row = int(y_mm // hole_cell_mm)
            for dcol in (-1, 0, 1):
                for drow in (-1, 0, 1):
                    for obstacle in hole_index.get(
                        (base_col + dcol, base_row + drow), ()
                    ):
                        yield obstacle

        def _via_allowed(x_mm: float, y_mm: float) -> bool:
            """A via must keep hole-to-hole distance from every other hole.

            A via drills a hole. Placing it on a pad, even one of the same net,
            puts two holes in the same place, and placing it close to another
            hole violates the board hole-to-hole rule. The check covers pads of
            every net, existing vias and vias placed earlier in this run.
            """
            via_radius = net.via_drill_mm / 2.0
            for obstacle in _nearby_holes(x_mm, y_mm):
                other_radius = obstacle.drill_mm / 2.0
                required = via_radius + other_radius + hole_to_hole_min
                if obstacle.contains_point(x_mm, y_mm):
                    return False
                # Distance from the via centre to the obstacle centre.
                cx = obstacle.x_mm + obstacle.width_mm / 2.0
                cy = obstacle.y_mm + obstacle.height_mm / 2.0
                dx = x_mm - cx
                dy = y_mm - cy
                if (dx * dx + dy * dy) ** 0.5 < required:
                    return False
            for via in candidate.vias:
                required = via_radius + via.drill_mm / 2.0 + hole_to_hole_min
                dx = x_mm - via.x_mm
                dy = y_mm - via.y_mm
                if (dx * dx + dy * dy) ** 0.5 < required:
                    return False
            return True

        # Connect the pads as a spanning tree: start from one pad and always
        # connect the nearest unconnected pad to the connected set. A chain
        # through the pads in list order can fail on a long jump even when
        # every pad has a short neighbour.
        #
        # A pair that cannot be routed is skipped and the next nearest pair is
        # tried, so one blocked pad does not throw away the whole net. For the
        # nearest target, the three nearest sources are tried before the target
        # is dropped; trying every pair would run A* O(n^2) times per net and
        # burn the time budget.
        connected = [pads[0]]
        remaining = list(pads[1:])
        skipped: list[str] = []
        deadline = started + time_limit_s
        while remaining:
            # Nearest target first, then the nearest sources for it.
            target = min(
                remaining,
                key=lambda t: min(
                    (s.x_mm - t.x_mm) ** 2 + (s.y_mm - t.y_mm) ** 2
                    for s in connected
                ),
            )
            sources = sorted(
                connected,
                key=lambda s: (s.x_mm - target.x_mm) ** 2
                + (s.y_mm - target.y_mm) ** 2,
            )[:3]

            routed_pair = None
            for current in sources:
                if time.monotonic() > deadline:
                    break
                path = find_path(
                    grid,
                    (current.x_mm, current.y_mm),
                    (target.x_mm, target.y_mm),
                    start_layers=current.copper_layers,
                    goal_layers=target.copper_layers,
                    via_allowed=_via_allowed,
                    deadline=deadline,
                )
                if path.status == "FOUND":
                    routed_pair = (current, target, path)
                    break

            if routed_pair is None:
                # No source worked: drop the target and continue.
                skipped.append(
                    f"{sources[0].reference}.{sources[0].number}->"
                    f"{target.reference}.{target.number}"
                )
                remaining.remove(target)
                continue

            current, target, path = routed_pair
            geometry = generate_tracks(
                net, path.points,
                start_pad=(current.x_mm, current.y_mm),
                end_pad=(target.x_mm, target.y_mm),
            )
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
        if time.monotonic() > deadline and remaining:
            candidate.status = UNROUTED
            candidate.reason = "Time limit reached inside the net."
        elif skipped:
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
        candidate = _route_one(net)
        if candidate.status == ROUTED:
            _accept(candidate)
        else:
            failed.append(net)
            # Do not add the copper of a failed net to the obstacles: the
            # export only writes ROUTED candidates, so that copper would not
            # exist on the board while still blocking later nets.
        result.candidates.append(candidate)

    # Second pass: retry the failed nets. The grid is rebuilt from the copper
    # that is actually routed. The clearance is never relaxed: it is a hard
    # rule, not a cost, so a retry only changes the order and the copper that
    # is already there.
    for net in failed:
        if time.monotonic() - started > time_limit_s:
            result.status = "TIME_LIMIT"
            break
        original = next(
            c for c in result.candidates if c.net == net.name
        )
        candidate = _route_one(net)
        if candidate.status == ROUTED:
            candidate.reason = "Routed on retry."
            _accept(candidate)
            result.unrouted_nets = [
                name for name in result.unrouted_nets if name != net.name
            ]
            original.status = ROUTED
            original.reason = candidate.reason
            original.segments = candidate.segments
            original.vias = candidate.vias
            original.path_points = candidate.path_points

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
                output_pcb, kicad_cli, baseline_pcb=pcb_path,
                unrouted_nets=run.result.unrouted_nets,
            )

    return run
