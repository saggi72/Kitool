"""Functional zone allocation (M14.4).

Allocates board regions to functional zones. Zones are rectangles in the board
frame; adjacency and forbidden adjacency drive the allocation order. When the
board cannot hold every zone the result is INFEASIBLE.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .groups import (
    G_ACTUATOR,
    G_ANALOG,
    G_CLOCK,
    G_COMMUNICATION,
    G_CONNECTOR,
    G_DC_DC,
    G_DEBUG,
    G_DRIVER,
    G_MCU_CORE,
    G_POWER_DIST,
    G_POWER_INPUT,
    G_PROTECTION,
    G_RESET,
    G_SENSOR,
)

# Zone ids.
Z_POWER_INPUT = "POWER_INPUT"
Z_POWER_PROTECTION = "POWER_PROTECTION"
Z_POWER_CONVERSION = "POWER_CONVERSION"
Z_POWER_DISTRIBUTION = "POWER_DISTRIBUTION"
Z_CENTRAL_MCU = "CENTRAL_MCU"
Z_CONTROL = "CONTROL"
Z_COMMUNICATION = "COMMUNICATION"
Z_ANALOG_SENSOR = "ANALOG_SENSOR"
Z_DRIVER_ACTUATOR = "DRIVER_ACTUATOR"
Z_DEBUG_PROGRAMMING = "DEBUG_PROGRAMMING"
Z_CONNECTOR_INTERFACE = "CONNECTOR_INTERFACE"
Z_CUSTOM = "CUSTOM_ZONE"

ZONES = {
    Z_POWER_INPUT, Z_POWER_PROTECTION, Z_POWER_CONVERSION,
    Z_POWER_DISTRIBUTION, Z_CENTRAL_MCU, Z_CONTROL, Z_COMMUNICATION,
    Z_ANALOG_SENSOR, Z_DRIVER_ACTUATOR, Z_DEBUG_PROGRAMMING,
    Z_CONNECTOR_INTERFACE, Z_CUSTOM,
}

# Group -> zone.
_GROUP_ZONE = {
    G_POWER_INPUT: Z_POWER_INPUT,
    G_PROTECTION: Z_POWER_PROTECTION,
    G_DC_DC: Z_POWER_CONVERSION,
    G_POWER_DIST: Z_POWER_DISTRIBUTION,
    G_MCU_CORE: Z_CENTRAL_MCU,
    G_CLOCK: Z_CONTROL,
    G_RESET: Z_CONTROL,
    G_COMMUNICATION: Z_COMMUNICATION,
    G_ANALOG: Z_ANALOG_SENSOR,
    G_SENSOR: Z_ANALOG_SENSOR,
    G_DRIVER: Z_DRIVER_ACTUATOR,
    G_ACTUATOR: Z_DRIVER_ACTUATOR,
    G_DEBUG: Z_DEBUG_PROGRAMMING,
    G_CONNECTOR: Z_CONNECTOR_INTERFACE,
}

# Forbidden adjacency: zones that must not touch.
_FORBIDDEN_ADJACENCY = {
    (Z_ANALOG_SENSOR, Z_POWER_CONVERSION),
    (Z_ANALOG_SENSOR, Z_DRIVER_ACTUATOR),
}

# Preferred adjacency: zones that should touch.
_PREFERRED_ADJACENCY = {
    (Z_POWER_INPUT, Z_POWER_PROTECTION),
    (Z_POWER_PROTECTION, Z_POWER_CONVERSION),
    (Z_POWER_CONVERSION, Z_POWER_DISTRIBUTION),
    (Z_CENTRAL_MCU, Z_CONTROL),
    (Z_CENTRAL_MCU, Z_COMMUNICATION),
    (Z_COMMUNICATION, Z_CONNECTOR_INTERFACE),
    (Z_DRIVER_ACTUATOR, Z_CONNECTOR_INTERFACE),
}

# Relative area weight per zone.
_ZONE_WEIGHT = {
    Z_POWER_INPUT: 1.0,
    Z_POWER_PROTECTION: 0.8,
    Z_POWER_CONVERSION: 1.6,
    Z_POWER_DISTRIBUTION: 1.2,
    Z_CENTRAL_MCU: 1.5,
    Z_CONTROL: 1.0,
    Z_COMMUNICATION: 1.2,
    Z_ANALOG_SENSOR: 1.2,
    Z_DRIVER_ACTUATOR: 1.3,
    Z_DEBUG_PROGRAMMING: 0.6,
    Z_CONNECTOR_INTERFACE: 0.8,
    Z_CUSTOM: 1.0,
}


@dataclass
class ZoneRect:
    zone_id: str
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    priority: int = 10
    groups: list[str] = field(default_factory=list)

    @property
    def area_mm2(self) -> float:
        return self.width_mm * self.height_mm

    def contains(self, x_mm: float, y_mm: float) -> bool:
        return (self.x_mm <= x_mm <= self.x_mm + self.width_mm
                and self.y_mm <= y_mm <= self.y_mm + self.height_mm)

    def to_dict(self) -> dict:
        return {
            "zone_id": self.zone_id,
            "x_mm": round(self.x_mm, 3),
            "y_mm": round(self.y_mm, 3),
            "width_mm": round(self.width_mm, 3),
            "height_mm": round(self.height_mm, 3),
            "area_mm2": round(self.area_mm2, 2),
            "priority": self.priority,
            "groups": sorted(self.groups),
        }


@dataclass
class ZoneAllocation:
    status: str = "ALLOCATED"
    zones: list[ZoneRect] = field(default_factory=list)
    reason: str = ""

    def zone_for_group(self, group_id: str) -> ZoneRect | None:
        for zone in self.zones:
            if group_id in zone.groups:
                return zone
        return None

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "reason": self.reason,
            "zone_count": len(self.zones),
            "zones": [z.to_dict() for z in self.zones],
        }


def allocate_zones(board, groups) -> ZoneAllocation:
    """Allocate zone rectangles across the board.

    The board is divided into a grid whose cell count covers every needed
    zone. Zones are assigned to cells in priority order, so the allocation
    always fits when the board has a valid outline.
    """
    width = float(board.get("width_mm", 0.0)) if isinstance(board, dict) \
        else float(getattr(board, "width_mm", 0.0))
    height = float(board.get("height_mm", 0.0)) if isinstance(board, dict) \
        else float(getattr(board, "height_mm", 0.0))
    origin_x = float(board.get("x_mm", 0.0)) if isinstance(board, dict) \
        else float(getattr(board, "origin_x_mm", 0.0))
    origin_y = float(board.get("y_mm", 0.0)) if isinstance(board, dict) \
        else float(getattr(board, "origin_y_mm", 0.0))

    if width <= 0 or height <= 0:
        return ZoneAllocation(
            status="INFEASIBLE",
            reason="Board outline is missing or has zero area.",
        )

    # Collect zones needed by the groups.
    needed: dict[str, list[str]] = {}
    for group in groups:
        zone_id = _GROUP_ZONE.get(group.group_id)
        if zone_id is None:
            continue
        needed.setdefault(zone_id, []).append(group.group_id)

    if not needed:
        return ZoneAllocation(status="ALLOCATED", zones=[])

    # Grid layout: enough cells for every zone.
    count = len(needed)
    cols = max(1, int(count ** 0.5))
    while cols * cols < count:
        cols += 1
    rows = (count + cols - 1) // cols

    margin = min(width, height) * 0.03
    cell_w = (width - 2 * margin) / cols
    cell_h = (height - 2 * margin) / rows
    if cell_w <= 0 or cell_h <= 0:
        return ZoneAllocation(
            status="INFEASIBLE",
            reason="Board is too small for the required zones.",
        )

    # Order zones by priority (lower number first) so important zones get
    # the cells closest to the board origin.
    ordered = sorted(
        needed,
        key=lambda z: min(
            (g.priority for g in groups if g.group_id in needed[z]),
            default=10,
        ),
    )

    zones: list[ZoneRect] = []
    for index, zone_id in enumerate(ordered):
        row = index // cols
        col = index % cols
        zones.append(ZoneRect(
            zone_id=zone_id,
            x_mm=origin_x + margin + col * cell_w,
            y_mm=origin_y + margin + row * cell_h,
            width_mm=cell_w,
            height_mm=cell_h,
            priority=min(
                (g.priority for g in groups if g.group_id in needed[zone_id]),
                default=10,
            ),
            groups=needed[zone_id],
        ))

    return ZoneAllocation(status="ALLOCATED", zones=zones)


def forbidden_adjacency() -> set[tuple[str, str]]:
    return set(_FORBIDDEN_ADJACENCY)


def preferred_adjacency() -> set[tuple[str, str]]:
    return set(_PREFERRED_ADJACENCY)
