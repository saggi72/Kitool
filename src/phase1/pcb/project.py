"""PCB project integration (M12.1).

Combines schematic data (M01-M11) with PCB data (pcbnew or S-expression) into a
PCB component inventory. Supports schematic-first and existing-PCB modes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .component_model import (
    BACK,
    FRONT,
    NEEDS_REVIEW,
    PCBComponent,
    VERIFIED,
    build_footprint_model,
)
from .pcb_parser import PCBParserError, parse_pcb
from .pcbnew_bridge import PCBNewBridge, PCBNewError


@dataclass
class PCBProject:
    """PCB data for one project."""

    mode: str = "SCHEMATIC_FIRST"  # or EXISTING_PCB
    pcb_path: str = ""
    kicad_version: str = ""
    board: dict = field(default_factory=dict)
    components: list[PCBComponent] = field(default_factory=list)
    net_classes: list[dict] = field(default_factory=list)
    unplaced: list[str] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)
    source: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "mode": self.mode,
            "pcb_path": self.pcb_path,
            "kicad_version": self.kicad_version,
            "board": dict(self.board),
            "component_count": len(self.components),
            "components": [c.to_dict() for c in self.components],
            "net_classes": list(self.net_classes),
            "unplaced": list(self.unplaced),
            "locked": list(self.locked),
            "source": self.source,
            "warnings": list(self.warnings),
        }


def _uuid_from_path(path: str) -> str:
    """PCB footprint path ends with the schematic symbol UUID."""
    if not path:
        return ""
    return path.strip("/").split("/")[-1]


def _side_from_layer(layer: str) -> str:
    return BACK if layer.startswith("B.") else FRONT


def load_pcb_project(
    schematic_components,
    pcb_path: Path | None = None,
    bridge: PCBNewBridge | None = None,
    prefer_pcbnew: bool = True,
) -> PCBProject:
    """Build a PCB project from schematic components and an optional PCB file.

    schematic_components is the M01 component list. When pcb_path is None the
    project is schematic-first: components have no placement data.
    """
    project = PCBProject()

    if pcb_path is None:
        project.mode = "SCHEMATIC_FIRST"
        project.source = "schematic"
        for comp in schematic_components:
            project.components.append(_component_from_schematic(comp))
        project.unplaced = [c.reference for c in project.components]
        return project

    project.mode = "EXISTING_PCB"
    project.pcb_path = str(Path(pcb_path).resolve())

    pcb_data = None
    if prefer_pcbnew:
        bridge = bridge or PCBNewBridge()
        if bridge.available():
            try:
                pcb_data = bridge.extract(pcb_path)
                project.source = "pcbnew"
            except PCBNewError as exc:
                project.warnings.append(f"pcbnew failed, using S-expression: {exc}")
        else:
            project.warnings.append("KiCad Python not found, using S-expression parser.")

    if pcb_data is None:
        try:
            parsed = parse_pcb(pcb_path)
        except PCBParserError as exc:
            project.warnings.append(f"S-expression parse failed: {exc}")
            parsed = None
        if parsed is not None:
            pcb_data = _from_sexp(parsed)
            project.source = "sexpdata"

    if pcb_data is None:
        # Fall back to schematic-first with a warning.
        project.mode = "SCHEMATIC_FIRST"
        for comp in schematic_components:
            project.components.append(_component_from_schematic(comp))
        project.unplaced = [c.reference for c in project.components]
        return project

    project.kicad_version = pcb_data.get("kicad_version", "")
    project.board = pcb_data.get("board", {})
    project.net_classes = pcb_data.get("net_classes", [])

    # Index PCB footprints by reference and by schematic UUID.
    by_ref = {fp["reference"]: fp for fp in pcb_data.get("footprints", [])}
    by_uuid = {
        _uuid_from_path(fp.get("path", "")): fp
        for fp in pcb_data.get("footprints", [])
    }

    for comp in schematic_components:
        pcb_comp = _component_from_schematic(comp)
        fp = by_ref.get(comp.reference)
        if fp is None and comp.uuid:
            fp = by_uuid.get(comp.uuid)
        if fp is None:
            project.unplaced.append(comp.reference)
            project.components.append(pcb_comp)
            continue

        pcb_comp.placed = True
        pcb_comp.x_mm = fp.get("x_mm")
        pcb_comp.y_mm = fp.get("y_mm")
        pcb_comp.rotation = float(fp.get("rotation", 0.0))
        pcb_comp.side = _side_from_layer(str(fp.get("layer", "F.Cu")))
        pcb_comp.locked = bool(fp.get("locked", False))
        pcb_comp.fixed = pcb_comp.locked
        pcb_comp.schematic_uuid = _uuid_from_path(fp.get("path", ""))
        pcb_comp.footprint = build_footprint_model(fp, source=project.source)
        if pcb_comp.footprint.status == VERIFIED:
            pcb_comp.status = VERIFIED
        if pcb_comp.locked:
            project.locked.append(comp.reference)
        project.components.append(pcb_comp)

    return project


def _component_from_schematic(comp) -> PCBComponent:
    """Create a PCB component from an M01 schematic component."""
    pcb_comp = PCBComponent(
        reference=comp.reference,
        value=comp.value,
        footprint_id=comp.footprint,
        library_id=comp.library_id,
        datasheet=comp.datasheet,
        schematic_uuid=comp.uuid,
        status=NEEDS_REVIEW,
    )
    for pin in comp.pins:
        if pin.net and pin.net not in pcb_comp.connected_nets:
            pcb_comp.connected_nets.append(pin.net)
        pin_type = pin.electrical_type.strip().lower()
        if pin_type == "power_in":
            pcb_comp.power_pins.append(pin.number)
        elif pin_type in {"output", "input", "bidirectional", "tri_state"}:
            pcb_comp.signal_pins.append(pin.number)
    return pcb_comp


def _from_sexp(parsed) -> dict:
    """Convert a ParsedBoard into the pcbnew-like dict shape."""
    footprints = []
    for fp in parsed.footprints:
        footprints.append({
            "reference": fp.reference,
            "value": fp.value,
            "fpid": fp.fpid,
            "library": fp.library,
            "x_mm": fp.x_mm,
            "y_mm": fp.y_mm,
            "rotation": fp.rotation,
            "layer": fp.layer,
            "locked": fp.locked,
            "path": fp.path,
            "courtyard_w_mm": None,
            "courtyard_h_mm": None,
            "pads": [
                {
                    "number": pad.number,
                    "net": pad.net,
                    "x_mm": pad.x_mm,
                    "y_mm": pad.y_mm,
                    "w_mm": pad.w_mm,
                    "h_mm": pad.h_mm,
                    "shape": pad.shape,
                    "attribute": pad.pad_type,
                }
                for pad in fp.pads
            ],
        })
    bounds = parsed.board_bounds()
    return {
        "kicad_version": "",
        "board": {
            **bounds,
            "thickness_mm": parsed.thickness_mm,
            "copper_layers": parsed.copper_layers,
        },
        "footprints": footprints,
        "net_classes": [],
    }
