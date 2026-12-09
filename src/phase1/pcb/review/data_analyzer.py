"""PCB data analyzer (M13.1).

Normalizes the pcbnew extraction into a review model: board, footprints,
tracks, vias, zones, net classes and design settings. Every value keeps its
source so findings can cite provenance.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..pcbnew_bridge import PCBNewBridge, PCBNewError


@dataclass
class PCBTrack:
    start_x_mm: float
    start_y_mm: float
    end_x_mm: float
    end_y_mm: float
    width_mm: float
    layer: str = ""
    net: str = ""
    uuid: str = ""

    @property
    def length_mm(self) -> float:
        dx = self.end_x_mm - self.start_x_mm
        dy = self.end_y_mm - self.start_y_mm
        return (dx * dx + dy * dy) ** 0.5

    def to_dict(self) -> dict:
        return {
            "start_x_mm": round(self.start_x_mm, 4),
            "start_y_mm": round(self.start_y_mm, 4),
            "end_x_mm": round(self.end_x_mm, 4),
            "end_y_mm": round(self.end_y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "length_mm": round(self.length_mm, 4),
            "layer": self.layer,
            "net": self.net,
            "uuid": self.uuid,
        }


@dataclass
class PCBVia:
    x_mm: float
    y_mm: float
    diameter_mm: float
    drill_mm: float
    net: str = ""
    uuid: str = ""

    @property
    def annular_ring_mm(self) -> float:
        return (self.diameter_mm - self.drill_mm) / 2.0

    def to_dict(self) -> dict:
        return {
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "diameter_mm": round(self.diameter_mm, 4),
            "drill_mm": round(self.drill_mm, 4),
            "annular_ring_mm": round(self.annular_ring_mm, 4),
            "net": self.net,
            "uuid": self.uuid,
        }


@dataclass
class PCBZone:
    net: str
    layer: str
    filled: bool = False
    priority: int = 0
    outline_points: list[list[list[float]]] = field(default_factory=list)
    bbox: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "layer": self.layer,
            "filled": self.filled,
            "priority": self.priority,
            "outline_count": len(self.outline_points),
            "outline_points": self.outline_points,
            "bbox": dict(self.bbox),
        }


@dataclass
class DesignSettings:
    min_track_width_mm: float | None = None
    min_via_size_mm: float | None = None
    min_via_drill_mm: float | None = None
    min_clearance_mm: float | None = None
    copper_edge_clearance_mm: float | None = None
    solder_mask_expansion_mm: float | None = None
    hole_to_hole_min_mm: float | None = None
    hole_clearance_mm: float | None = None

    def to_dict(self) -> dict:
        return {
            "min_track_width_mm": self.min_track_width_mm,
            "min_via_size_mm": self.min_via_size_mm,
            "min_via_drill_mm": self.min_via_drill_mm,
            "min_clearance_mm": self.min_clearance_mm,
            "copper_edge_clearance_mm": self.copper_edge_clearance_mm,
            "solder_mask_expansion_mm": self.solder_mask_expansion_mm,
            "hole_to_hole_min_mm": self.hole_to_hole_min_mm,
            "hole_clearance_mm": self.hole_clearance_mm,
        }


@dataclass
class PCBAnalysisModel:
    pcb_path: str = ""
    kicad_version: str = ""
    source: str = ""
    board: dict = field(default_factory=dict)
    footprints: list[dict] = field(default_factory=list)
    tracks: list[PCBTrack] = field(default_factory=list)
    vias: list[PCBVia] = field(default_factory=list)
    zones: list[PCBZone] = field(default_factory=list)
    net_classes: list[dict] = field(default_factory=list)
    net_class_by_net: dict[str, str] = field(default_factory=dict)
    copper_drawings: list[dict] = field(default_factory=list)
    design_settings: DesignSettings = field(default_factory=DesignSettings)
    copper_thickness_mm: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def track_count(self) -> int:
        return len(self.tracks)

    @property
    def via_count(self) -> int:
        return len(self.vias)

    @property
    def zone_count(self) -> int:
        return len(self.zones)

    def net_lengths(self) -> dict[str, float]:
        """Total track length per net."""
        lengths: dict[str, float] = {}
        for track in self.tracks:
            if track.net:
                lengths[track.net] = lengths.get(track.net, 0.0) + track.length_mm
        return lengths

    def net_via_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for via in self.vias:
            if via.net:
                counts[via.net] = counts.get(via.net, 0) + 1
        return counts

    def net_layers(self) -> dict[str, set[str]]:
        layers: dict[str, set[str]] = {}
        for track in self.tracks:
            if track.net:
                layers.setdefault(track.net, set()).add(track.layer)
        return layers

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "pcb_path": self.pcb_path,
            "kicad_version": self.kicad_version,
            "source": self.source,
            "board": dict(self.board),
            "footprint_count": len(self.footprints),
            "track_count": self.track_count,
            "via_count": self.via_count,
            "zone_count": self.zone_count,
            "net_class_count": len(self.net_classes),
            "copper_thickness_mm": self.copper_thickness_mm,
            "footprints": self.footprints,
            "tracks": [t.to_dict() for t in self.tracks],
            "vias": [v.to_dict() for v in self.vias],
            "zones": [z.to_dict() for z in self.zones],
            "net_classes": list(self.net_classes),
            "design_settings": self.design_settings.to_dict(),
            "warnings": list(self.warnings),
        }


def read_copper_thickness_mm(pcb_path: Path) -> float | None:
    """Copper thickness of the outer layers, read from the board stackup.

    pcbnew does not expose the stackup through its Python binding, so the
    value is read from the board file. Returns None when the file has no
    stackup or no copper layer thickness: the caller must then report
    NOT_VERIFIED instead of assuming a copper weight.
    """
    try:
        text = Path(pcb_path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    # Find the stackup block.
    start = text.find("(stackup")
    if start < 0:
        return None
    block = _sexp_block(text, start)
    if block is None:
        return None
    # The first copper layer carries the outer-layer thickness.
    for layer_name in ('"F.Cu"', '"B.Cu"'):
        layer_start = block.find(f"(layer {layer_name}")
        if layer_start < 0:
            continue
        layer_block = _sexp_block(block, layer_start)
        if layer_block is None:
            continue
        thickness_start = layer_block.find("(thickness ")
        if thickness_start < 0:
            continue
        value_start = thickness_start + len("(thickness ")
        value_end = layer_block.find(")", value_start)
        try:
            return float(layer_block[value_start:value_end].strip())
        except ValueError:
            continue
    return None


def _sexp_block(text: str, start: int) -> str | None:
    """Return the balanced S-expression starting at ``start``."""
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return None


def analyze_pcb(
    pcb_path: Path,
    bridge: PCBNewBridge | None = None,
) -> PCBAnalysisModel:
    """Extract and normalize PCB data for review."""
    pcb_path = Path(pcb_path).resolve()
    # Check the file before the interpreter: a missing file is a missing file
    # whether or not KiCad is installed, and the error must say so.
    if not pcb_path.is_file():
        raise PCBNewError(f"PCB file does not exist: {pcb_path}")
    bridge = bridge or PCBNewBridge()
    if not bridge.available():
        raise PCBNewError(
            "KiCad Python interpreter not found; PCB review requires pcbnew."
        )
    data = bridge.extract(pcb_path)

    model = PCBAnalysisModel(
        pcb_path=str(pcb_path),
        kicad_version=data.get("kicad_version", ""),
        source="pcbnew",
        board=data.get("board", {}),
        footprints=data.get("footprints", []),
        net_classes=data.get("net_classes", []),
        net_class_by_net=data.get("net_class_by_net", {}),
        copper_drawings=data.get("copper_drawings", []),
    )

    settings = data.get("design_settings", {})
    model.design_settings = DesignSettings(
        min_track_width_mm=settings.get("min_track_width_mm"),
        min_via_size_mm=settings.get("min_via_size_mm"),
        min_via_drill_mm=settings.get("min_via_drill_mm"),
        min_clearance_mm=settings.get("min_clearance_mm"),
        copper_edge_clearance_mm=settings.get("copper_edge_clearance_mm"),
        solder_mask_expansion_mm=settings.get("solder_mask_expansion_mm"),
        hole_to_hole_min_mm=settings.get("hole_to_hole_min_mm"),
        hole_clearance_mm=settings.get("hole_clearance_mm"),
    )

    for track in data.get("tracks", []):
        model.tracks.append(PCBTrack(
            start_x_mm=float(track.get("start_x_mm", 0.0)),
            start_y_mm=float(track.get("start_y_mm", 0.0)),
            end_x_mm=float(track.get("end_x_mm", 0.0)),
            end_y_mm=float(track.get("end_y_mm", 0.0)),
            width_mm=float(track.get("width_mm", 0.0)),
            layer=str(track.get("layer", "")),
            net=str(track.get("net", "")),
            uuid=str(track.get("uuid", "")),
        ))

    for via in data.get("vias", []):
        model.vias.append(PCBVia(
            x_mm=float(via.get("x_mm", 0.0)),
            y_mm=float(via.get("y_mm", 0.0)),
            diameter_mm=float(via.get("diameter_mm", 0.0)),
            drill_mm=float(via.get("drill_mm", 0.0)),
            net=str(via.get("net", "")),
            uuid=str(via.get("uuid", "")),
        ))

    for zone in data.get("zones", []):
        model.zones.append(PCBZone(
            net=str(zone.get("net", "")),
            layer=str(zone.get("layer", "")),
            filled=bool(zone.get("filled", False)),
            priority=int(zone.get("priority", 0)),
            outline_points=list(zone.get("outline_points", []) or []),
            bbox=dict(zone.get("bbox", {}) or {}),
        ))

    # Copper thickness from the board stackup. pcbnew does not expose the
    # stackup through its Python binding, so the value is read from the
    # board file itself. Missing stackup leaves the value None: the track
    # sizing rules then report NOT_VERIFIED instead of assuming a weight.
    model.copper_thickness_mm = read_copper_thickness_mm(pcb_path)

    return model
