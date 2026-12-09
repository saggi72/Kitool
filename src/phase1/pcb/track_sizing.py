"""Track sizing and routing rules (M18).

Real-world track sizing from the IPC standards, plus the routing rules a
board must satisfy. Every function is pure, so the whole module is tested
without KiCad.

Track width from current (IPC-2221B, section 6.2):

    I = k * dT^0.44 * A^0.725

  I    current in A
  dT   allowed temperature rise in C (10 C is the usual design target)
  A    copper cross-section in mil^2 (width * copper thickness)
  k    0.048 for an external layer, 0.024 for an inner layer

Solving for the width:

    A = (I / (k * dT^0.44))^(1 / 0.725)
    width_mil = A / thickness_mil

IPC-2152 (2009) supersedes IPC-2221 for thermal design and gives lower
currents for the same width; the chart-based correction is applied as a
safety factor of 0.8 on the IPC-2221 result when ``standard="ipc2152"``.

Via current: a via barrel carries current through its copper wall. The wall
area is pi * drill * plating thickness, and the same IPC-2221 formula applies.

Voltage spacing (IPC-2221B, table 6-1): the minimum conductor spacing for a
given voltage and coating state. The table is reproduced for the common
ranges; the function interpolates between the listed voltages.

Routing rules checked by ``check_routing_rules``:

  RT-001  track narrower than the current needs
  RT-002  track narrower than the net class minimum
  RT-003  clearance below the voltage spacing requirement
  RT-004  via drill smaller than the manufacturer minimum
  RT-005  track length mismatch on a matched-length net
  RT-006  track width below the board minimum
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# Copper thickness for common weights, in mm.
COPPER_THICKNESS_MM = {
    "0.5oz": 0.0175,
    "1oz": 0.035,
    "2oz": 0.070,
    "3oz": 0.105,
}

# IPC-2221 constants: external and inner layer.
IPC_K_EXTERNAL = 0.048
IPC_K_INNER = 0.024

# IPC-2152 correction: the newer standard allows less current for the same
# width, so the IPC-2221 result is scaled down.
IPC2152_SAFETY = 0.8

# Standard plating thickness in a via barrel, in mm (1 mil).
VIA_PLATING_MM = 0.0254

# IPC-2221B table 6-1: minimum spacing in mm for (voltage, coating).
# Rows: voltage in V; columns: B1 (internal), B2 (external uncoated),
# B3 (external coated), B4 (external, >3050 m altitude).
_SPACING_TABLE = [
    # (V, B1, B2, B3, B4)
    (0, 0.05, 0.10, 0.05, 0.13),
    (15, 0.05, 0.10, 0.05, 0.13),
    (30, 0.05, 0.10, 0.05, 0.13),
    (50, 0.10, 0.60, 0.13, 0.60),
    (100, 0.10, 0.60, 0.13, 0.60),
    (150, 0.20, 0.60, 0.40, 0.60),
    (170, 0.20, 1.25, 0.40, 1.25),
    (250, 0.20, 1.25, 0.40, 1.25),
    (300, 0.20, 1.25, 0.40, 1.25),
    (500, 0.25, 2.50, 0.50, 2.50),
]

_SPACING_COLUMNS = ("B1", "B2", "B3", "B4")


@dataclass
class TrackSizing:
    """Result of one track sizing calculation."""

    current_a: float
    rise_c: float
    width_mm: float
    copper_oz: str
    layer: str
    standard: str
    area_mil2: float
    capacity_a: float
    status: str = "CALCULATED"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "current_a": round(self.current_a, 4),
            "rise_c": round(self.rise_c, 2),
            "width_mm": round(self.width_mm, 4),
            "copper_oz": self.copper_oz,
            "layer": self.layer,
            "standard": self.standard,
            "area_mil2": round(self.area_mil2, 2),
            "capacity_a": round(self.capacity_a, 4),
            "status": self.status,
            "notes": list(self.notes),
        }


def copper_thickness_mm(copper_oz: str) -> float:
    """Copper thickness in mm for a weight such as '1oz'."""
    if copper_oz not in COPPER_THICKNESS_MM:
        raise ValueError(
            f"Unknown copper weight '{copper_oz}'. "
            f"Supported: {', '.join(sorted(COPPER_THICKNESS_MM))}."
        )
    return COPPER_THICKNESS_MM[copper_oz]


def track_capacity_a(
    width_mm: float,
    rise_c: float = 10.0,
    copper_oz: str = "1oz",
    layer: str = "external",
) -> float:
    """Current a track of this width can carry (IPC-2221B).

    I = k * dT^0.44 * A^0.725, A in mil^2.
    """
    if width_mm <= 0:
        return 0.0
    thickness_mm = copper_thickness_mm(copper_oz)
    area_mil2 = (width_mm / 0.0254) * (thickness_mm / 0.0254)
    k = IPC_K_EXTERNAL if layer == "external" else IPC_K_INNER
    return k * (rise_c ** 0.44) * (area_mil2 ** 0.725)


def width_for_current(
    current_a: float,
    rise_c: float = 10.0,
    copper_oz: str = "1oz",
    layer: str = "external",
    standard: str = "ipc2221",
) -> TrackSizing:
    """Minimum track width for a current (IPC-2221B, optionally IPC-2152).

    Solves I = k * dT^0.44 * A^0.725 for the width. IPC-2152 applies a
    safety factor because it allows less current for the same width.
    """
    if current_a <= 0:
        raise ValueError("current_a must be positive.")
    if rise_c <= 0:
        raise ValueError("rise_c must be positive.")
    if standard not in ("ipc2221", "ipc2152"):
        raise ValueError("standard must be 'ipc2221' or 'ipc2152'.")

    thickness_mm = copper_thickness_mm(copper_oz)
    k = IPC_K_EXTERNAL if layer == "external" else IPC_K_INNER
    area_mil2 = (current_a / (k * (rise_c ** 0.44))) ** (1.0 / 0.725)
    width_mm = (area_mil2 * 0.0254) / (thickness_mm / 0.0254)

    notes: list[str] = []
    if standard == "ipc2152":
        width_mm /= IPC2152_SAFETY
        notes.append(
            f"IPC-2152 safety factor {IPC2152_SAFETY} applied: "
            "the newer standard allows less current for the same width."
        )
    capacity = track_capacity_a(width_mm, rise_c, copper_oz, layer)
    return TrackSizing(
        current_a=current_a,
        rise_c=rise_c,
        width_mm=width_mm,
        copper_oz=copper_oz,
        layer=layer,
        standard=standard,
        area_mil2=area_mil2,
        capacity_a=capacity,
        notes=notes,
    )


def via_capacity_a(
    drill_mm: float,
    rise_c: float = 10.0,
    plating_mm: float = VIA_PLATING_MM,
) -> float:
    """Current a via barrel can carry (IPC-2221B applied to the barrel wall).

    The wall cross-section is pi * drill * plating, in mil^2.
    """
    if drill_mm <= 0 or plating_mm <= 0:
        return 0.0
    wall_mil2 = (
        math.pi * (drill_mm / 0.0254) * (plating_mm / 0.0254)
    )
    return IPC_K_EXTERNAL * (rise_c ** 0.44) * (wall_mil2 ** 0.725)


def via_drill_for_current(
    current_a: float,
    rise_c: float = 10.0,
    plating_mm: float = VIA_PLATING_MM,
) -> float:
    """Minimum via drill for a current, in mm."""
    if current_a <= 0:
        raise ValueError("current_a must be positive.")
    wall_mil2 = (
        current_a / (IPC_K_EXTERNAL * (rise_c ** 0.44))
    ) ** (1.0 / 0.725)
    drill_mil = wall_mil2 / (math.pi * (plating_mm / 0.0254))
    return drill_mil * 0.0254


def voltage_spacing_mm(
    voltage_v: float,
    coating: str = "B2",
) -> float:
    """Minimum conductor spacing for a voltage (IPC-2221B table 6-1).

    coating: B1 internal, B2 external uncoated, B3 external coated,
    B4 external above 3050 m. Values between table rows are interpolated.
    """
    if coating not in _SPACING_COLUMNS:
        raise ValueError(
            f"Unknown coating '{coating}'. Supported: {', '.join(_SPACING_COLUMNS)}."
        )
    if voltage_v < 0:
        raise ValueError("voltage_v must not be negative.")
    column = _SPACING_COLUMNS.index(coating) + 1

    previous = _SPACING_TABLE[0]
    for row in _SPACING_TABLE:
        if voltage_v <= row[0]:
            if row[0] == previous[0]:
                return row[column]
            # Linear interpolation between the two table rows.
            span = row[0] - previous[0]
            ratio = (voltage_v - previous[0]) / span
            return previous[column] + ratio * (row[column] - previous[column])
        previous = row
    # Above the last row: use the last value.
    return _SPACING_TABLE[-1][column]


# --- routing rules --------------------------------------------------------

@dataclass
class RoutingRuleResult:
    rule_id: str
    status: str  # PASS, FAIL, NOT_VERIFIED
    subject: str
    message: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "status": self.status,
            "subject": self.subject,
            "message": self.message,
            "evidence": dict(self.evidence),
        }


@dataclass
class TrackInfo:
    """One track as the rule checker sees it."""

    net: str
    width_mm: float
    length_mm: float = 0.0
    layer: str = "F.Cu"


@dataclass
class ViaInfo:
    net: str
    drill_mm: float
    diameter_mm: float = 0.0


def check_routing_rules(
    tracks: list[TrackInfo],
    vias: list[ViaInfo] | None = None,
    net_currents: dict[str, float] | None = None,
    net_min_widths: dict[str, float] | None = None,
    net_voltages: dict[str, float] | None = None,
    net_clearances: dict[str, float] | None = None,
    matched_length_nets: dict[str, float] | None = None,
    board_min_width_mm: float | None = None,
    min_via_drill_mm: float | None = None,
    rise_c: float = 10.0,
    copper_oz: str = "1oz",
    standard: str = "ipc2221",
) -> list[RoutingRuleResult]:
    """Check the routing rules against a set of tracks and vias.

    Every rule returns PASS, FAIL or NOT_VERIFIED. A rule is NOT_VERIFIED
    when the data it needs is missing, never silently PASS.
    """
    results: list[RoutingRuleResult] = []
    vias = vias or []
    net_currents = net_currents or {}
    net_min_widths = net_min_widths or {}
    net_voltages = net_voltages or {}
    net_clearances = net_clearances or {}
    matched_length_nets = matched_length_nets or {}

    # RT-001: track narrower than the current needs.
    if not net_currents:
        results.append(RoutingRuleResult(
            "RT-001", "NOT_VERIFIED", "current",
            "No net current data: track current capacity not verified.",
        ))
    else:
        for net, current in sorted(net_currents.items()):
            widths = [t.width_mm for t in tracks if t.net == net]
            if not widths:
                continue
            narrowest = min(widths)
            required = width_for_current(
                current, rise_c, copper_oz, "external", standard
            ).width_mm
            if narrowest < required:
                results.append(RoutingRuleResult(
                    "RT-001", "FAIL", net,
                    f"Net {net} carries {current:.2f} A but its narrowest "
                    f"track is {narrowest:.3f} mm; "
                    f"{required:.3f} mm is required.",
                    {"current_a": current, "width_mm": narrowest,
                     "required_mm": round(required, 4)},
                ))
            else:
                results.append(RoutingRuleResult(
                    "RT-001", "PASS", net,
                    f"Net {net} track width {narrowest:.3f} mm covers "
                    f"{current:.2f} A.",
                    {"current_a": current, "width_mm": narrowest,
                     "required_mm": round(required, 4)},
                ))

    # RT-002: track narrower than the net class minimum.
    if not net_min_widths:
        results.append(RoutingRuleResult(
            "RT-002", "NOT_VERIFIED", "net class",
            "No net class minimum widths: class width not verified.",
        ))
    else:
        for net, minimum in sorted(net_min_widths.items()):
            widths = [t.width_mm for t in tracks if t.net == net]
            if not widths:
                continue
            narrowest = min(widths)
            status = "PASS" if narrowest >= minimum else "FAIL"
            results.append(RoutingRuleResult(
                "RT-002", status, net,
                f"Net {net} narrowest track {narrowest:.3f} mm, "
                f"class minimum {minimum:.3f} mm.",
                {"width_mm": narrowest, "minimum_mm": minimum},
            ))

    # RT-003: clearance below the voltage spacing requirement.
    if not net_voltages:
        results.append(RoutingRuleResult(
            "RT-003", "NOT_VERIFIED", "voltage",
            "No net voltage data: voltage spacing not verified.",
        ))
    else:
        for net, voltage in sorted(net_voltages.items()):
            required = voltage_spacing_mm(voltage)
            actual = net_clearances.get(net)
            if actual is None:
                results.append(RoutingRuleResult(
                    "RT-003", "NOT_VERIFIED", net,
                    f"Net {net} at {voltage:.0f} V needs {required:.2f} mm "
                    "spacing but no clearance was measured.",
                    {"voltage_v": voltage, "required_mm": required},
                ))
                continue
            status = "PASS" if actual >= required else "FAIL"
            results.append(RoutingRuleResult(
                "RT-003", status, net,
                f"Net {net} at {voltage:.0f} V: clearance {actual:.2f} mm, "
                f"required {required:.2f} mm.",
                {"voltage_v": voltage, "clearance_mm": actual,
                 "required_mm": required},
            ))

    # RT-004: via drill smaller than the manufacturer minimum.
    if not vias:
        results.append(RoutingRuleResult(
            "RT-004", "NOT_VERIFIED", "via",
            "No vias on the board.",
        ))
    elif min_via_drill_mm is None:
        results.append(RoutingRuleResult(
            "RT-004", "NOT_VERIFIED", "via",
            "No manufacturer minimum via drill: via drill not verified.",
        ))
    else:
        for via in vias:
            status = "PASS" if via.drill_mm >= min_via_drill_mm else "FAIL"
            results.append(RoutingRuleResult(
                "RT-004", status, via.net,
                f"Via on {via.net}: drill {via.drill_mm:.3f} mm, "
                f"minimum {min_via_drill_mm:.3f} mm.",
                {"drill_mm": via.drill_mm, "minimum_mm": min_via_drill_mm},
            ))

    # RT-005: track length mismatch on a matched-length net.
    if not matched_length_nets:
        results.append(RoutingRuleResult(
            "RT-005", "NOT_VERIFIED", "length",
            "No matched-length nets: length matching not verified.",
        ))
    else:
        for net, tolerance in sorted(matched_length_nets.items()):
            lengths = [t.length_mm for t in tracks if t.net == net]
            if not lengths:
                continue
            total = sum(lengths)
            # Compare against the group mean when the group is known.
            group = [
                sum(t.length_mm for t in tracks if t.net == other)
                for other in matched_length_nets
                if any(t.net == other for t in tracks)
            ]
            mean = sum(group) / len(group) if group else total
            delta = abs(total - mean)
            status = "PASS" if delta <= tolerance else "FAIL"
            results.append(RoutingRuleResult(
                "RT-005", status, net,
                f"Net {net} length {total:.2f} mm, group mean {mean:.2f} mm, "
                f"tolerance {tolerance:.2f} mm.",
                {"length_mm": round(total, 3), "mean_mm": round(mean, 3),
                 "tolerance_mm": tolerance},
            ))

    # RT-006: track width below the board minimum.
    if board_min_width_mm is None:
        results.append(RoutingRuleResult(
            "RT-006", "NOT_VERIFIED", "board",
            "No board minimum track width: board rule not verified.",
        ))
    else:
        for track in tracks:
            if track.width_mm < board_min_width_mm:
                results.append(RoutingRuleResult(
                    "RT-006", "FAIL", track.net,
                    f"Track on {track.net} is {track.width_mm:.3f} mm, "
                    f"board minimum {board_min_width_mm:.3f} mm.",
                    {"width_mm": track.width_mm,
                     "minimum_mm": board_min_width_mm},
                ))
        if all(t.width_mm >= board_min_width_mm for t in tracks):
            results.append(RoutingRuleResult(
                "RT-006", "PASS", "board",
                f"All tracks meet the board minimum "
                f"{board_min_width_mm:.3f} mm.",
            ))

    return results


def summarize(results: list[RoutingRuleResult]) -> dict:
    """Count the rule results by status."""
    counts = {"PASS": 0, "FAIL": 0, "NOT_VERIFIED": 0}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    return {
        "total": len(results),
        "pass": counts["PASS"],
        "fail": counts["FAIL"],
        "not_verified": counts["NOT_VERIFIED"],
        "status": (
            "FAIL" if counts["FAIL"]
            else "NOT_VERIFIED" if counts["NOT_VERIFIED"]
            else "PASS"
        ),
    }
