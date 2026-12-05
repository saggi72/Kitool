"""pcbnew subprocess bridge (M12.1).

KiCad's pcbnew Python module only runs inside KiCad's own Python 3.11
interpreter, so it cannot be imported into the main venv. This bridge runs a
small script through KiCad's Python and returns JSON.

When KiCad is not installed the bridge reports unavailability and callers fall
back to the pure-Python S-expression parser.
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
import sys

import pcbnew


def mm(value):
    return float(pcbnew.ToMM(value))


def extract(path):
    board = pcbnew.LoadBoard(path)
    settings = board.GetDesignSettings()
    bbox = board.GetBoardEdgesBoundingBox()

    result = {
        "kicad_version": pcbnew.GetBuildVersion(),
        "board": {
            "x_mm": mm(bbox.GetX()),
            "y_mm": mm(bbox.GetY()),
            "width_mm": mm(bbox.GetWidth()),
            "height_mm": mm(bbox.GetHeight()),
            "thickness_mm": mm(settings.GetBoardThickness()),
            "copper_layers": int(board.GetCopperLayerCount()),
            "track_count": len(board.GetTracks()),
            "zone_count": len(board.Zones()),
        },
        "footprints": [],
        "net_classes": [],
    }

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

    for fp in board.GetFootprints():
        courtyard = fp.GetCourtyard(pcbnew.F_CrtYd)
        cb = courtyard.BBox()
        fab = fp.GetCourtyard(pcbnew.F_Fab)
        fb = fab.BBox()
        entry = {
            "reference": str(fp.GetReference()),
            "value": str(fp.GetValue()),
            "fpid": str(fp.GetFPID().GetLibItemName()),
            "library": str(fp.GetFPID().GetLibNickname()),
            "x_mm": mm(fp.GetPosition().x),
            "y_mm": mm(fp.GetPosition().y),
            "rotation": float(fp.GetOrientationDegrees()),
            "layer": str(fp.GetLayerName()),
            "locked": bool(fp.IsLocked()),
            "dnp": bool(fp.IsDNP()),
            "path": str(fp.GetPath().AsString()),
            "courtyard_w_mm": mm(cb.GetWidth()),
            "courtyard_h_mm": mm(cb.GetHeight()),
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
                    "shape": int(p.GetShape()),
                    "attribute": int(p.GetAttribute()),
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
        # Common install locations.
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
        """Extract board and footprint data from a .kicad_pcb file."""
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
