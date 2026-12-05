"""Layout specification export (M12.10).

Writes the unified layout specification and its component files into
<analysis>/pcb_layout/. The specification is the data contract for a future
auto-placement engine and does not depend on the GUI.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .. import __version__
from ..report import write_json

LAYOUT_FILES = [
    "pcb_component_model.json",
    "footprint_inventory.json",
    "functional_zones.json",
    "component_groups.json",
    "board_geometry.json",
    "placement_constraints.json",
    "routing_constraints.json",
    "placement_priorities.json",
    "electrical_net_classes.json",
    "layout_validation.json",
    "layout_specification.json",
    "manifest.json",
]


def _fingerprint(path: Path | None) -> str:
    if path is None or not Path(path).is_file():
        return ""
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_layout_specification(
    pcb_project,
    zones,
    groups,
    board,
    constraints,
    routing,
    priorities,
    validation,
    schematic_path: Path | None = None,
    pcb_path: Path | None = None,
) -> dict:
    """Build the unified layout specification."""
    return {
        "schema_version": 1,
        "engine_version": __version__,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "kicad_version": pcb_project.kicad_version,
        "project_fingerprint": {
            "schematic_sha256": _fingerprint(schematic_path),
            "pcb_sha256": _fingerprint(pcb_path),
        },
        "mode": pcb_project.mode,
        "component_inventory": [c.to_dict() for c in pcb_project.components],
        "board_geometry": board.to_dict(),
        "zones": [z.to_dict() for z in zones],
        "groups": [g.to_dict() for g in groups],
        "constraints": [c.to_dict() for c in constraints],
        "routing": routing,
        "priorities": [p.to_dict() for p in priorities],
        "validation": validation.to_dict(),
        "provenance": {
            "source": pcb_project.source,
            "warnings": list(pcb_project.warnings),
        },
    }


def write_layout_output(
    out_dir: Path,
    specification: dict,
    pcb_project,
    zones,
    groups,
    board,
    constraints,
    routing,
    priorities,
    validation,
) -> Path:
    """Write the M12 layout output set into <out_dir>/pcb_layout/."""
    target = Path(out_dir) / "pcb_layout"
    target.mkdir(parents=True, exist_ok=True)

    write_json(target / "pcb_component_model.json", {
        "schema_version": 1,
        "component_count": len(pcb_project.components),
        "components": [c.to_dict() for c in pcb_project.components],
    })
    write_json(target / "footprint_inventory.json", {
        "schema_version": 1,
        "footprints": [
            {
                "reference": c.reference,
                "footprint_id": c.footprint_id,
                "footprint": c.footprint.to_dict(),
            }
            for c in pcb_project.components
        ],
    })
    write_json(target / "functional_zones.json", {
        "schema_version": 1,
        "zone_count": len(zones),
        "zones": [z.to_dict() for z in zones],
    })
    write_json(target / "component_groups.json", {
        "schema_version": 1,
        "group_count": len(groups),
        "groups": [g.to_dict() for g in groups],
    })
    write_json(target / "board_geometry.json", board.to_dict())
    write_json(target / "placement_constraints.json", {
        "schema_version": 1,
        "constraint_count": len(constraints),
        "hard_count": sum(1 for c in constraints if c.constraint_type == "HARD"),
        "soft_count": sum(1 for c in constraints if c.constraint_type == "SOFT"),
        "constraints": [c.to_dict() for c in constraints],
    })
    write_json(target / "routing_constraints.json", routing)
    write_json(target / "placement_priorities.json", {
        "schema_version": 1,
        "priorities": [p.to_dict() for p in priorities],
    })
    write_json(target / "electrical_net_classes.json", {
        "schema_version": 1,
        "net_classes": routing.get("net_classes", []),
    })
    write_json(target / "layout_validation.json", validation.to_dict())
    write_json(target / "layout_specification.json", specification)
    write_json(target / "manifest.json", {
        "schema_version": 1,
        "engine_version": __version__,
        "created_utc": specification["created_utc"],
        "mode": pcb_project.mode,
        "kicad_version": pcb_project.kicad_version,
        "component_count": len(pcb_project.components),
        "zone_count": len(zones),
        "group_count": len(groups),
        "constraint_count": len(constraints),
        "validation_status": validation.status,
        "can_handoff": validation.can_handoff,
        "outputs": LAYOUT_FILES,
        "provenance": specification["provenance"],
    })
    return target


def load_layout_specification(path: Path) -> dict:
    """Load a layout specification for round-trip use."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError("Layout specification must declare schema_version: 1.")
    return data
