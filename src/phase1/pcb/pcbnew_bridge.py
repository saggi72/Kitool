"""pcbnew subprocess bridge (M12.1, extended for M13).

KiCad's pcbnew Python module only runs inside KiCad's own Python 3.11
interpreter, so it cannot be imported into the main venv. This bridge runs a
small script through KiCad's Python and returns JSON.

The extraction covers footprints, pads, tracks, vias, copper zones, net
classes and design settings. When KiCad is not installed the bridge reports
unavailability and callers fall back to the pure-Python S-expression parser.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class PCBNewError(RuntimeError):
    pass


# Script run inside KiCad's Python. It prints one JSON object.
_EXTRACT_SCRIPT = r'''
import json
import math
import sys

import pcbnew


def mm(value):
    return float(pcbnew.ToMM(value))


def standard_layer(board, layer_id):
    """Canonical layer name (F.Cu, B.Cu, ...), not the user name.

    KiCad lets a user rename a copper layer (top_copper, top_layer, ...).
    GetLayerName returns that user name, so the router would not recognise the
    layer. GetStandardLayerName always returns the canonical name.
    """
    try:
        return str(board.GetStandardLayerName(layer_id))
    except Exception:
        return str(board.GetLayerName(layer_id))


def copper_layer_ids(board):
    """Enabled copper layer ids in board order."""
    ids = []
    for layer_id in range(pcbnew.PCB_LAYER_ID_COUNT):
        try:
            if board.IsLayerEnabled(layer_id) and pcbnew.IsCopperLayer(layer_id):
                ids.append(layer_id)
        except Exception:
            continue
    return ids


def pad_layers(board, pad):
    """Canonical copper layer names a pad sits on."""
    names = []
    try:
        layer_set = pad.GetLayerSet()
    except Exception:
        layer_set = None
    for layer_id in copper_layer_ids(board):
        try:
            if layer_set is not None and layer_set.Contains(layer_id):
                names.append(standard_layer(board, layer_id))
        except Exception:
            continue
    if not names:
        # Fall back to the single layer the pad reports.
        try:
            names.append(standard_layer(board, pad.GetLayer()))
        except Exception:
            pass
    return names


def extract(path):
    board = pcbnew.LoadBoard(path)
    settings = board.GetDesignSettings()
    bbox = board.GetBoardEdgesBoundingBox()
    copper_ids = copper_layer_ids(board)
    copper_names = [standard_layer(board, layer_id) for layer_id in copper_ids]

    result = {
        "kicad_version": pcbnew.GetBuildVersion(),
        "board": {
            "x_mm": mm(bbox.GetX()),
            "y_mm": mm(bbox.GetY()),
            "width_mm": mm(bbox.GetWidth()),
            "height_mm": mm(bbox.GetHeight()),
            "thickness_mm": mm(settings.GetBoardThickness()),
            "copper_layers": int(board.GetCopperLayerCount()),
            "copper_layer_names": copper_names,
            "track_count": len(board.GetTracks()),
            "zone_count": len(board.Zones()),
        },
        "footprints": [],
        "net_classes": [],
        "net_class_by_net": {},
        "tracks": [],
        "vias": [],
        "zones": [],
        "copper_drawings": [],
        "design_settings": {},
    }

    # Design settings
    for attr, key in (
        ("m_TrackMinWidth", "min_track_width_mm"),
        ("m_ViasMinSize", "min_via_size_mm"),
        ("m_ViasMinDrill", "min_via_drill_mm"),
        ("m_MinClearance", "min_clearance_mm"),
        ("m_CopperEdgeClearance", "copper_edge_clearance_mm"),
        ("m_SolderMaskExpansion", "solder_mask_expansion_mm"),
        ("m_HoleToHoleMin", "hole_to_hole_min_mm"),
        ("m_HoleClearance", "hole_clearance_mm"),
    ):
        if hasattr(settings, attr):
            result["design_settings"][key] = mm(getattr(settings, attr))

    # Net classes
    try:
        netclasses = board.GetAllNetClasses()
        for name, nc in netclasses.items():
            result["net_classes"].append({
                "name": str(name),
                "clearance_mm": mm(nc.GetClearance()),
                "track_width_mm": mm(nc.GetTrackWidth()),
                "via_diameter_mm": mm(nc.GetViaDiameter()),
                "via_drill_mm": mm(nc.GetViaDrill()),
            })
    except Exception:
        pass

    # Net to net class mapping. A net inherits its class width and clearance,
    # so a power net must not be routed with the default signal width.
    try:
        for net in board.GetNetInfo().NetsByNetcode().values():
            name = str(net.GetNetname())
            if not name:
                continue
            try:
                class_name = str(net.GetNetClassName())
            except Exception:
                class_name = "Default"
            result["net_class_by_net"][name] = class_name
    except Exception:
        pass

    # Tracks and vias
    for item in board.GetTracks():
        if isinstance(item, pcbnew.PCB_VIA):
            result["vias"].append({
                "x_mm": mm(item.GetPosition().x),
                "y_mm": mm(item.GetPosition().y),
                "diameter_mm": mm(item.GetFrontWidth()),
                "drill_mm": mm(item.GetDrillValue()),
                "net": str(item.GetNetname()),
                "uuid": str(item.m_Uuid.AsString()) if hasattr(item, "m_Uuid") else "",
            })
        else:
            result["tracks"].append({
                "start_x_mm": mm(item.GetStart().x),
                "start_y_mm": mm(item.GetStart().y),
                "end_x_mm": mm(item.GetEnd().x),
                "end_y_mm": mm(item.GetEnd().y),
                "width_mm": mm(item.GetWidth()),
                "layer": standard_layer(board, item.GetLayer()),
                "net": str(item.GetNetname()),
                "uuid": str(item.m_Uuid.AsString()) if hasattr(item, "m_Uuid") else "",
            })

    # Copper zones
    for zone in board.Zones():
        zone_data = {
            "net": str(zone.GetNetname()),
            "layer": standard_layer(board, zone.GetLayer()),
            "filled": bool(zone.IsFilled()),
            "priority": int(zone.GetAssignedPriority()) if hasattr(zone, "GetAssignedPriority") else 0,
            "outline_points": [],
            "bbox": {},
        }
        # Zone outline polygon: needed by the via stitching engine to place
        # vias inside the zone and to test point-in-polygon.
        try:
            outline = zone.Outline()
            for outline_index in range(outline.OutlineCount()):
                chain = outline.COutline(outline_index)
                points = []
                for vertex_index in range(chain.PointCount()):
                    vertex = chain.CPoint(vertex_index)
                    points.append([mm(vertex.x), mm(vertex.y)])
                if points:
                    zone_data["outline_points"].append(points)
            bbox = outline.BBox()
            zone_data["bbox"] = {
                "x_mm": mm(bbox.GetX()),
                "y_mm": mm(bbox.GetY()),
                "width_mm": mm(bbox.GetWidth()),
                "height_mm": mm(bbox.GetHeight()),
            }
        except Exception:
            pass
        result["zones"].append(zone_data)

    # Drawings on copper layers: text and graphics are real copper, so a
    # track must not run over them. Layer names are canonical, otherwise a
    # user-renamed copper layer would be skipped and the obstacle lost.
    def add_drawing(drawing, owner=""):
        try:
            layer_id = drawing.GetLayer()
        except Exception:
            return
        if layer_id not in copper_ids:
            return
        try:
            dbbox = drawing.GetBoundingBox()
        except Exception:
            return
        result["copper_drawings"].append({
            "kind": str(drawing.GetClass()),
            "layer": standard_layer(board, layer_id),
            "x_mm": mm(dbbox.GetX()),
            "y_mm": mm(dbbox.GetY()),
            "width_mm": mm(dbbox.GetWidth()),
            "height_mm": mm(dbbox.GetHeight()),
            "owner": owner,
        })

    for drawing in board.GetDrawings():
        add_drawing(drawing)

    # Footprints
    for fp in board.GetFootprints():
        courtyard = fp.GetCourtyard(pcbnew.F_CrtYd)
        cb = courtyard.BBox()
        fab = fp.GetCourtyard(pcbnew.F_Fab)
        fb = fab.BBox()
        rotation = float(fp.GetOrientationDegrees())
        # The courtyard bbox is in board coordinates, so it is already rotated.
        # The local (unrotated) size is needed to rebuild the rectangle at a
        # new rotation; swap the axes back for 90 and 270 degrees.
        cw = mm(cb.GetWidth())
        ch = mm(cb.GetHeight())
        if round(rotation) % 180 == 90:
            local_w, local_h = ch, cw
        else:
            local_w, local_h = cw, ch
        # The courtyard is not always centred on the footprint origin (a
        # potentiometer courtyard includes the shaft). Store the centre offset
        # so the rectangle can be rebuilt at any rotation.
        pos_x = mm(fp.GetPosition().x)
        pos_y = mm(fp.GetPosition().y)
        centre_dx = mm(cb.GetX()) + cw / 2.0 - pos_x
        centre_dy = mm(cb.GetY()) + ch / 2.0 - pos_y
        radians = math.radians(rotation)
        cos_a = math.cos(radians)
        sin_a = math.sin(radians)
        # Rotate the board-frame offset back into the local frame: inverse of
        # the rotation used by footprint_rect (rotate by -rotation).
        local_dx = centre_dx * cos_a - centre_dy * sin_a
        local_dy = centre_dx * sin_a + centre_dy * cos_a

        # Text and graphics inside the footprint can sit on a copper layer
        # too (for example a copper logo or a reference on copper).
        for item in fp.GraphicalItems():
            add_drawing(item, owner=str(fp.GetReference()))
        for text_item in (fp.Reference(), fp.Value()):
            try:
                add_drawing(text_item, owner=str(fp.GetReference()))
            except Exception:
                pass

        entry = {
            "reference": str(fp.GetReference()),
            "value": str(fp.GetValue()),
            "fpid": str(fp.GetFPID().GetLibItemName()),
            "library": str(fp.GetFPID().GetLibNickname()),
            "x_mm": mm(fp.GetPosition().x),
            "y_mm": mm(fp.GetPosition().y),
            "rotation": rotation,
            "layer": standard_layer(board, fp.GetLayer()),
            "locked": bool(fp.IsLocked()),
            "dnp": bool(fp.IsDNP()),
            "path": str(fp.GetPath().AsString()),
            "courtyard_w_mm": cw,
            "courtyard_h_mm": ch,
            "courtyard_local_w_mm": local_w,
            "courtyard_local_h_mm": local_h,
            "courtyard_local_dx_mm": local_dx,
            "courtyard_local_dy_mm": local_dy,
            "courtyard_x_mm": mm(cb.GetX()),
            "courtyard_y_mm": mm(cb.GetY()),
            "fab_w_mm": mm(fb.GetWidth()),
            "fab_h_mm": mm(fb.GetHeight()),
            "pads": [
                {
                    "number": str(p.GetNumber()),
                    "net": str(p.GetNetname()),
                    "x_mm": mm(p.GetPosition().x),
                    "y_mm": mm(p.GetPosition().y),
                    "w_mm": mm(p.GetSize().x),
                    "h_mm": mm(p.GetSize().y),
                    "bbox_x_mm": mm(p.GetBoundingBox().GetX()),
                    "bbox_y_mm": mm(p.GetBoundingBox().GetY()),
                    "bbox_w_mm": mm(p.GetBoundingBox().GetWidth()),
                    "bbox_h_mm": mm(p.GetBoundingBox().GetHeight()),
                    "shape": int(p.GetShape()),
                    "attribute": int(p.GetAttribute()),
                    "drill_mm": mm(p.GetDrillSize().x) if p.GetDrillSize().x else 0.0,
                    "layers": pad_layers(board, p),
                }
                for p in fp.Pads()
            ],
        }
        result["footprints"].append(entry)

    return result


if __name__ == "__main__":
    print(json.dumps(extract(sys.argv[1])))
'''


@dataclass
class PCBNewBridge:
    """Runs pcbnew extraction through KiCad's Python interpreter."""

    kicad_python: str = ""
    timeout: int = 180
    _resolved: str = field(default="", init=False)

    def resolve_python(self) -> str:
        """Find KiCad's Python interpreter."""
        if self._resolved:
            return self._resolved
        candidates = []
        if self.kicad_python:
            candidates.append(Path(self.kicad_python))
        for base in (
            Path(r"C:\Program Files\KiCad"),
            Path(r"C:\Program Files (x86)\KiCad"),
        ):
            if base.is_dir():
                for version_dir in sorted(base.iterdir(), reverse=True):
                    candidates.append(version_dir / "bin" / "python.exe")
        for candidate in candidates:
            if candidate.is_file():
                self._resolved = str(candidate)
                return self._resolved
        found = shutil.which("kicad-python")
        if found:
            self._resolved = found
            return self._resolved
        raise PCBNewError(
            "KiCad Python interpreter not found. Install KiCad or pass kicad_python."
        )

    def available(self) -> bool:
        try:
            self.resolve_python()
        except PCBNewError:
            return False
        return True

    def extract(self, pcb_path: Path) -> dict:
        """Extract board, footprint, track, via, zone and rule data."""
        pcb_path = Path(pcb_path).resolve()
        if not pcb_path.is_file():
            raise PCBNewError(f"PCB file does not exist: {pcb_path}")
        python = self.resolve_python()
        proc = subprocess.run(
            [python, "-c", _EXTRACT_SCRIPT, str(pcb_path)],
            capture_output=True, text=True, timeout=self.timeout,
        )
        if proc.returncode != 0:
            raise PCBNewError(
                f"pcbnew extraction failed: {proc.stderr.strip()[:500]}"
            )
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise PCBNewError(f"pcbnew returned invalid JSON: {exc}") from exc
