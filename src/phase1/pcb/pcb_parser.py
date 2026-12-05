"""Pure-Python .kicad_pcb parser (M12.1).

Fallback used when KiCad's Python is unavailable. Parses the S-expression board
file with sexpdata and extracts footprints, pads, nets and the board outline.
Courtyard bounding boxes are not computed here; callers mark them UNKNOWN.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

try:
    import sexpdata
except ImportError:  # pragma: no cover - dependency is declared
    sexpdata = None


class PCBParserError(RuntimeError):
    pass


def _sym(name: str):
    return sexpdata.Symbol(name)


def _children(node, name: str) -> list:
    return [
        child for child in node
        if isinstance(child, list) and child and child[0] == _sym(name)
    ]


def _child(node, name: str):
    found = _children(node, name)
    return found[0] if found else None


def _value(node, name: str, default=None):
    child = _child(node, name)
    if child is None or len(child) < 2:
        return default
    return child[1]


@dataclass
class ParsedPad:
    number: str
    net: str = ""
    x_mm: float = 0.0
    y_mm: float = 0.0
    w_mm: float = 0.0
    h_mm: float = 0.0
    shape: str = ""
    pad_type: str = ""


@dataclass
class ParsedFootprint:
    reference: str
    value: str = ""
    fpid: str = ""
    library: str = ""
    x_mm: float = 0.0
    y_mm: float = 0.0
    rotation: float = 0.0
    layer: str = ""
    locked: bool = False
    path: str = ""
    pads: list[ParsedPad] = field(default_factory=list)


@dataclass
class ParsedBoard:
    footprints: list[ParsedFootprint] = field(default_factory=list)
    edge_lines: list[dict] = field(default_factory=list)
    nets: dict[int, str] = field(default_factory=dict)
    thickness_mm: float = 0.0
    copper_layers: int = 0
    source: str = ""

    def board_bounds(self) -> dict:
        """Compute bounds from Edge.Cuts lines."""
        xs: list[float] = []
        ys: list[float] = []
        for line in self.edge_lines:
            for key in ("start", "end"):
                point = line.get(key)
                if point:
                    xs.append(point[0])
                    ys.append(point[1])
        if not xs:
            return {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 0.0, "height_mm": 0.0}
        return {
            "x_mm": min(xs),
            "y_mm": min(ys),
            "width_mm": max(xs) - min(xs),
            "height_mm": max(ys) - min(ys),
        }


def _parse_pad(node) -> ParsedPad:
    pad = ParsedPad(
        number=str(node[1]) if len(node) > 1 else "",
        pad_type=str(node[2]) if len(node) > 2 else "",
        shape=str(node[3]) if len(node) > 3 else "",
    )
    at = _child(node, "at")
    if at is not None and len(at) >= 3:
        pad.x_mm = float(at[1])
        pad.y_mm = float(at[2])
    size = _child(node, "size")
    if size is not None and len(size) >= 3:
        pad.w_mm = float(size[1])
        pad.h_mm = float(size[2])
    net = _child(node, "net")
    if net is not None and len(net) >= 3:
        pad.net = str(net[2])
    return pad


def _parse_footprint(node) -> ParsedFootprint:
    fpid = str(node[1]) if len(node) > 1 else ""
    library, _, name = fpid.partition(":")
    fp = ParsedFootprint(
        reference="",
        fpid=name or fpid,
        library=library,
    )
    at = _child(node, "at")
    if at is not None and len(at) >= 3:
        fp.x_mm = float(at[1])
        fp.y_mm = float(at[2])
        if len(at) >= 4:
            fp.rotation = float(at[3])
    layer = _child(node, "layer")
    if layer is not None and len(layer) >= 2:
        fp.layer = str(layer[1])
    path = _child(node, "path")
    if path is not None and len(path) >= 2:
        fp.path = str(path[1])
    locked = _child(node, "locked")
    fp.locked = locked is not None

    for prop in _children(node, "property"):
        if len(prop) >= 3 and prop[1] == "Reference":
            fp.reference = str(prop[2])
        elif len(prop) >= 3 and prop[1] == "Value":
            fp.value = str(prop[2])

    for pad_node in _children(node, "pad"):
        fp.pads.append(_parse_pad(pad_node))
    return fp


def parse_pcb(path: Path) -> ParsedBoard:
    """Parse a .kicad_pcb file with sexpdata."""
    if sexpdata is None:
        raise PCBParserError("sexpdata is not installed.")
    path = Path(path)
    if not path.is_file():
        raise PCBParserError(f"PCB file does not exist: {path}")
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        tree = sexpdata.loads(content)
    except Exception as exc:
        raise PCBParserError(f"Cannot parse PCB file: {exc}") from exc

    if not tree or tree[0] != _sym("kicad_pcb"):
        raise PCBParserError("File is not a KiCad PCB.")

    board = ParsedBoard(source=str(path.resolve()))

    general = _child(tree, "general")
    if general is not None:
        thickness = _child(general, "thickness")
        if thickness is not None and len(thickness) >= 2:
            board.thickness_mm = float(thickness[1])

    layers = _child(tree, "layers")
    if layers is not None:
        copper = 0
        for layer in layers[1:]:
            if isinstance(layer, list) and len(layer) >= 2:
                name = str(layer[1])
                if name.endswith(".Cu"):
                    copper += 1
        board.copper_layers = copper

    for node in tree:
        if not isinstance(node, list) or not node:
            continue
        head = node[0]
        if head == _sym("footprint"):
            board.footprints.append(_parse_footprint(node))
        elif head == _sym("net"):
            if len(node) >= 3:
                try:
                    board.nets[int(node[1])] = str(node[2])
                except (TypeError, ValueError):
                    pass
        elif head in (_sym("gr_line"), _sym("gr_arc"), _sym("gr_rect")):
            layer = _child(node, "layer")
            if layer is None or len(layer) < 2 or str(layer[1]) != "Edge.Cuts":
                continue
            entry = {"type": str(head)}
            start = _child(node, "start")
            if start is not None and len(start) >= 3:
                entry["start"] = (float(start[1]), float(start[2]))
            end = _child(node, "end")
            if end is not None and len(end) >= 3:
                entry["end"] = (float(end[1]), float(end[2]))
            board.edge_lines.append(entry)

    return board
