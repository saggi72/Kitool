"""PCB component and footprint models (M12.2).

Every attribute carries a value, unit, source and verification status. Missing
footprint data is marked NEEDS_REVIEW; nothing is inferred from a part name.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Verification statuses.
VERIFIED = "VERIFIED"
LIBRARY_DERIVED = "LIBRARY_DERIVED"
RULE_INFERRED = "RULE_INFERRED"
UNKNOWN = "UNKNOWN"
NEEDS_REVIEW = "NEEDS_REVIEW"

# Sides.
FRONT = "FRONT"
BACK = "BACK"

# Placement roles.
PRIMARY_ZONE = "PRIMARY_ZONE"
SECONDARY_ZONE = "SECONDARY_ZONE"
CROSS_ZONE_COMPONENT = "CROSS_ZONE_COMPONENT"
SHARED_COMPONENT = "SHARED_COMPONENT"
ZONE_NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class Attribute:
    """One PCB attribute with provenance."""

    value: object = None
    unit: str = ""
    source: str = ""
    confidence: float = 0.0
    status: str = UNKNOWN

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "unit": self.unit,
            "source": self.source,
            "confidence": round(self.confidence, 3),
            "status": self.status,
        }


@dataclass
class PadModel:
    number: str
    net: str = ""
    x_mm: float = 0.0
    y_mm: float = 0.0
    w_mm: float = 0.0
    h_mm: float = 0.0
    pad_type: str = ""
    shape: str = ""

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "net": self.net,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "w_mm": round(self.w_mm, 4),
            "h_mm": round(self.h_mm, 4),
            "pad_type": self.pad_type,
            "shape": self.shape,
        }


@dataclass
class FootprintModel:
    fpid: str = ""
    library: str = ""
    width_mm: float | None = None
    height_mm: float | None = None
    courtyard_w_mm: float | None = None
    courtyard_h_mm: float | None = None
    courtyard_offset_x_mm: float = 0.0
    courtyard_offset_y_mm: float = 0.0
    fab_w_mm: float | None = None
    fab_h_mm: float | None = None
    pads: list[PadModel] = field(default_factory=list)
    status: str = UNKNOWN
    source: str = ""

    @property
    def has_geometry(self) -> bool:
        return self.courtyard_w_mm is not None and self.courtyard_h_mm is not None

    def to_dict(self) -> dict:
        return {
            "fpid": self.fpid,
            "library": self.library,
            "width_mm": self.width_mm,
            "height_mm": self.height_mm,
            "courtyard_w_mm": self.courtyard_w_mm,
            "courtyard_h_mm": self.courtyard_h_mm,
            "courtyard_offset_x_mm": self.courtyard_offset_x_mm,
            "courtyard_offset_y_mm": self.courtyard_offset_y_mm,
            "fab_w_mm": self.fab_w_mm,
            "fab_h_mm": self.fab_h_mm,
            "pads": [p.to_dict() for p in self.pads],
            "status": self.status,
            "source": self.source,
        }


@dataclass
class PCBComponent:
    reference: str
    value: str = ""
    footprint_id: str = ""
    library_id: str = ""
    datasheet: str = ""
    category: str = ""
    functional_roles: list[str] = field(default_factory=list)
    functional_blocks: list[str] = field(default_factory=list)

    # Physical
    footprint: FootprintModel = field(default_factory=FootprintModel)
    x_mm: float | None = None
    y_mm: float | None = None
    rotation: float = 0.0
    side: str = FRONT
    locked: bool = False
    placed: bool = False
    schematic_uuid: str = ""

    # Electrical
    connected_nets: list[str] = field(default_factory=list)
    power_pins: list[str] = field(default_factory=list)
    ground_pins: list[str] = field(default_factory=list)
    signal_pins: list[str] = field(default_factory=list)
    high_current_pins: list[str] = field(default_factory=list)
    differential_pairs: list[str] = field(default_factory=list)
    sensitive_analog_pins: list[str] = field(default_factory=list)
    switching_pins: list[str] = field(default_factory=list)

    # Placement
    placement_priority: int = 0
    priority_category: str = ""
    preferred_zone: str = ""
    allowed_zones: list[str] = field(default_factory=list)
    zone_role: str = ZONE_NEEDS_REVIEW
    preferred_orientation: float | None = None
    allowed_orientations: list[float] = field(default_factory=list)
    fixed: bool = False
    keepout: bool = False
    thermal_consideration: str = ""

    status: str = NEEDS_REVIEW
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "value": self.value,
            "footprint_id": self.footprint_id,
            "library_id": self.library_id,
            "datasheet": self.datasheet,
            "category": self.category,
            "functional_roles": list(self.functional_roles),
            "functional_blocks": list(self.functional_blocks),
            "footprint": self.footprint.to_dict(),
            "x_mm": self.x_mm,
            "y_mm": self.y_mm,
            "rotation": self.rotation,
            "side": self.side,
            "locked": self.locked,
            "placed": self.placed,
            "schematic_uuid": self.schematic_uuid,
            "connected_nets": list(self.connected_nets),
            "power_pins": list(self.power_pins),
            "ground_pins": list(self.ground_pins),
            "signal_pins": list(self.signal_pins),
            "high_current_pins": list(self.high_current_pins),
            "differential_pairs": list(self.differential_pairs),
            "sensitive_analog_pins": list(self.sensitive_analog_pins),
            "switching_pins": list(self.switching_pins),
            "placement_priority": self.placement_priority,
            "priority_category": self.priority_category,
            "preferred_zone": self.preferred_zone,
            "allowed_zones": list(self.allowed_zones),
            "zone_role": self.zone_role,
            "preferred_orientation": self.preferred_orientation,
            "allowed_orientations": list(self.allowed_orientations),
            "fixed": self.fixed,
            "keepout": self.keepout,
            "thermal_consideration": self.thermal_consideration,
            "status": self.status,
            "evidence": list(self.evidence),
        }


def build_footprint_model(footprint_data: dict | None, source: str = "pcbnew") -> FootprintModel:
    """Build a footprint model from pcbnew extraction data."""
    if not footprint_data:
        return FootprintModel(status=UNKNOWN, source="none")
    pads = [
        PadModel(
            number=str(pad.get("number", "")),
            net=str(pad.get("net", "")),
            x_mm=float(pad.get("x_mm", 0.0)),
            y_mm=float(pad.get("y_mm", 0.0)),
            w_mm=float(pad.get("w_mm", 0.0)),
            h_mm=float(pad.get("h_mm", 0.0)),
            pad_type=str(pad.get("attribute", "")),
            shape=str(pad.get("shape", "")),
        )
        for pad in footprint_data.get("pads", [])
    ]
    # Use the local (unrotated) courtyard size: the placement code applies the
    # rotation itself, so a rotated bbox would be rotated twice.
    courtyard_w = footprint_data.get(
        "courtyard_local_w_mm", footprint_data.get("courtyard_w_mm")
    )
    courtyard_h = footprint_data.get(
        "courtyard_local_h_mm", footprint_data.get("courtyard_h_mm")
    )
    status = VERIFIED if courtyard_w is not None and courtyard_h is not None else NEEDS_REVIEW
    return FootprintModel(
        fpid=str(footprint_data.get("fpid", "")),
        library=str(footprint_data.get("library", "")),
        width_mm=courtyard_w,
        height_mm=courtyard_h,
        courtyard_w_mm=courtyard_w,
        courtyard_h_mm=courtyard_h,
        courtyard_offset_x_mm=float(
            footprint_data.get("courtyard_local_dx_mm", 0.0)
        ),
        courtyard_offset_y_mm=float(
            footprint_data.get("courtyard_local_dy_mm", 0.0)
        ),
        fab_w_mm=footprint_data.get("fab_w_mm"),
        fab_h_mm=footprint_data.get("fab_h_mm"),
        pads=pads,
        status=status,
        source=source,
    )
