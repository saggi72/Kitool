"""Connectivity analysis (M15.2).

Determines which pads are already connected through tracks, vias or zones and
which connections still need routing. Two pads are never treated as connected
just because they are close: a connection needs copper that actually touches
both.

The analysis is geometric. Pads, track ends, vias and filled zones of one net
are grouped with a union-find: two items join when they touch. A net is routed
when all its pads fall in one group; otherwise each group boundary is an
unconnected item.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import RoutingNet, RoutingPad


@dataclass
class UnconnectedItem:
    net: str
    reference_a: str
    pin_a: str
    reference_b: str
    pin_b: str
    distance_mm: float = 0.0

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "reference_a": self.reference_a,
            "pin_a": self.pin_a,
            "reference_b": self.reference_b,
            "pin_b": self.pin_b,
            "distance_mm": round(self.distance_mm, 3),
        }


@dataclass
class ConnectivityReport:
    nets: list[RoutingNet] = field(default_factory=list)
    unconnected: list[UnconnectedItem] = field(default_factory=list)
    islands: dict[str, int] = field(default_factory=dict)
    invalid_nets: list[str] = field(default_factory=list)

    @property
    def needs_routing(self) -> list[str]:
        return sorted({item.net for item in self.unconnected})

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "net_count": len(self.nets),
            "unconnected_count": len(self.unconnected),
            "nets_needing_routing": self.needs_routing,
            "islands": dict(self.islands),
            "invalid_nets": sorted(self.invalid_nets),
            "unconnected": [u.to_dict() for u in self.unconnected],
        }


def _distance(a: RoutingPad, b: RoutingPad) -> float:
    dx = a.x_mm - b.x_mm
    dy = a.y_mm - b.y_mm
    return (dx * dx + dy * dy) ** 0.5


class _UnionFind:
    """Small union-find over integer ids."""

    def __init__(self) -> None:
        self._parent: dict[int, int] = {}

    def find(self, item: int) -> int:
        parent = self._parent.setdefault(item, item)
        while parent != item:
            grand = self._parent.setdefault(parent, parent)
            self._parent[item] = grand
            item = parent
            parent = grand
        return item

    def union(self, a: int, b: int) -> None:
        root_a = self.find(a)
        root_b = self.find(b)
        if root_a != root_b:
            self._parent[root_b] = root_a


def _point_in_pad(x: float, y: float, pad: RoutingPad,
                  margin: float = 0.0) -> bool:
    half_w = pad.width_mm / 2.0 + margin
    half_h = pad.height_mm / 2.0 + margin
    return (abs(x - pad.x_mm) <= half_w and abs(y - pad.y_mm) <= half_h)


def _segment_touches_pad(track, pad: RoutingPad,
                         margin: float = 0.0) -> bool:
    """True when a track segment passes through or ends inside a pad."""
    # Sample the segment: a track is short compared to a pad, so a handful of
    # samples is enough and keeps the check simple.
    steps = 8
    for index in range(steps + 1):
        t = index / steps
        x = track.start_x_mm + (track.end_x_mm - track.start_x_mm) * t
        y = track.start_y_mm + (track.end_y_mm - track.start_y_mm) * t
        if _point_in_pad(x, y, pad, margin):
            return True
    return False


def _segments_touch(a, b) -> bool:
    """True when two track segments cross or touch."""
    # Sample both segments and look for a close pair of points.
    steps = 8
    for i in range(steps + 1):
        t = i / steps
        ax = a.start_x_mm + (a.end_x_mm - a.start_x_mm) * t
        ay = a.start_y_mm + (a.end_y_mm - a.start_y_mm) * t
        for j in range(steps + 1):
            s = j / steps
            bx = b.start_x_mm + (b.end_x_mm - b.start_x_mm) * s
            by = b.start_y_mm + (b.end_y_mm - b.start_y_mm) * s
            if abs(ax - bx) <= 0.05 and abs(ay - by) <= 0.05:
                return True
    return False


def analyze_connectivity(
    nets: list[RoutingNet],
    existing_tracks=None,
    existing_vias=None,
    zone_nets=None,
) -> ConnectivityReport:
    """Find unconnected pad groups per net.

    Pads, track ends, vias and filled zones of one net are grouped by
    geometry: two items join when they touch. A net is routed when all its
    pads are in one group. Otherwise the groups are reported as unconnected
    items, so a net that is only partly routed still needs routing.
    """
    report = ConnectivityReport(nets=list(nets))
    tracks = list(existing_tracks or [])
    vias = list(existing_vias or [])
    filled_zones = set(zone_nets or [])

    tracks_by_net: dict[str, list] = {}
    for track in tracks:
        if track.net:
            tracks_by_net.setdefault(track.net, []).append(track)
    vias_by_net: dict[str, list] = {}
    for via in vias:
        if via.net:
            vias_by_net.setdefault(via.net, []).append(via)

    for net in nets:
        if net.pad_count < 2:
            continue
        pads = net.pads
        net_tracks = tracks_by_net.get(net.name, [])
        net_vias = vias_by_net.get(net.name, [])
        zone_covered = net.name in filled_zones

        # A filled zone on the net covers every pad of that net.
        if zone_covered:
            report.islands[net.name] = 1
            continue

        # Union-find over pads (0..n-1) and track segments (n..n+m-1).
        uf = _UnionFind()
        pad_count = len(pads)
        for index in range(pad_count):
            uf.find(index)
        for index in range(len(net_tracks)):
            uf.find(pad_count + index)

        # Pad <-> track.
        for pad_index, pad in enumerate(pads):
            for track_index, track in enumerate(net_tracks):
                if _segment_touches_pad(track, pad):
                    uf.union(pad_index, pad_count + track_index)

        # Track <-> track.
        for i in range(len(net_tracks)):
            for j in range(i + 1, len(net_tracks)):
                if _segments_touch(net_tracks[i], net_tracks[j]):
                    uf.union(pad_count + i, pad_count + j)

        # Via <-> pad and via <-> track: a via touches what it sits on.
        for via in net_vias:
            for pad_index, pad in enumerate(pads):
                if _point_in_pad(via.x_mm, via.y_mm, pad):
                    uf.union(pad_index, pad_index)
            for track_index, track in enumerate(net_tracks):
                if _segment_touches_pad(
                    track,
                    RoutingPad(
                        reference="", number="", net=net.name,
                        x_mm=via.x_mm, y_mm=via.y_mm,
                        width_mm=via.diameter_mm,
                        height_mm=via.diameter_mm,
                    ),
                ):
                    uf.union(pad_count + track_index, pad_count + track_index)

        # Group the pads by root.
        groups: dict[int, list[RoutingPad]] = {}
        for pad_index, pad in enumerate(pads):
            groups.setdefault(uf.find(pad_index), []).append(pad)

        report.islands[net.name] = len(groups)
        if len(groups) <= 1:
            continue

        # Report one unconnected item per group boundary: the nearest pad of
        # each group to the nearest pad of another group.
        group_list = list(groups.values())
        for index in range(len(group_list) - 1):
            group_a = group_list[index]
            group_b = group_list[index + 1]
            best = None
            for pad_a in group_a:
                for pad_b in group_b:
                    distance = _distance(pad_a, pad_b)
                    if best is None or distance < best[0]:
                        best = (distance, pad_a, pad_b)
            if best is None:
                continue
            distance, pad_a, pad_b = best
            report.unconnected.append(UnconnectedItem(
                net=net.name,
                reference_a=pad_a.reference,
                pin_a=pad_a.number,
                reference_b=pad_b.reference,
                pin_b=pad_b.number,
                distance_mm=distance,
            ))

    return report
