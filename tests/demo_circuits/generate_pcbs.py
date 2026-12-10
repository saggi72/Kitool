"""Generate demo PCBs from the demo schematics (M17 extension).

Runs inside KiCad's own Python interpreter (it needs the pcbnew module).
For each demo schematic it:

  1. exports the netlist with kicad-cli,
  2. creates a board with pcbnew,
  3. places every footprint from the KiCad footprint library on a grid,
  4. assigns each pad the net the netlist gives it,
  5. draws the board outline and saves the .kicad_pcb.

Usage (from the project root):
    "C:/Program Files/KiCad/10.0/bin/python.exe" \
        tests/demo_circuits/generate_pcbs.py
"""
from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import placement_rules  # noqa: E402

KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
FP_LIB = Path(r"C:\Program Files\KiCad\10.0\share\kicad\footprints")

DEMOS = ("power_module", "control_module", "signal_module", "sensor_module")

# Placement variants tried when searching for the best layout:
# (gap mm, parts per row). Small gaps keep connected parts close, matching
# the reference boards; larger gaps leave room for wide power tracks.
VARIANTS = (
    (2.0, 4),
    (2.5, 4),
    (3.0, 4),
    (3.0, 3),
    (4.0, 4),
    (4.0, 3),
    (5.0, 4),
    (5.0, 3),
    (6.0, 3),
    (6.0, 2),
    (8.0, 3),
    (10.0, 3),
    (12.0, 2),
)

# Net classes by design current. The power module uses 2 oz copper (common
# for power boards), so 3 A needs 0.68 mm at 10 C rise (IPC-2221B) instead
# of 1.37 mm on 1 oz. 0.8 mm gives margin and still routes on a small board.
NET_CLASSES = {
    "Power": {
        "track_width_mm": 0.8,
        "clearance_mm": 0.3,
        "via_diameter_mm": 0.8,
        "via_drill_mm": 0.4,
    },
    "Signal": {
        "track_width_mm": 0.25,
        "clearance_mm": 0.2,
        "via_diameter_mm": 0.6,
        "via_drill_mm": 0.3,
    },
}

# Nets that carry more than 0.5 A go to the Power class.
POWER_NET_HINTS = ("GND", "VIN", "SW", "+5V", "VCC", "VDD")


def net_class_for(net_name: str) -> str:
    """Pick the net class for a net from its name."""
    upper = net_name.upper()
    return "Power" if any(hint in upper for hint in POWER_NET_HINTS) else "Signal"


def export_netlist(schematic: Path, target: Path) -> Path:
    xml = target / (schematic.stem + ".xml")
    proc = subprocess.run(
        [str(KICAD_CLI), "sch", "export", "netlist",
         "--format", "kicadxml", "-o", str(xml), str(schematic)],
        capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"netlist export failed: {proc.stderr}")
    return xml


def read_netlist(xml: Path) -> tuple[dict[str, dict], dict[str, list[tuple[str, str]]]]:
    """Return components (ref -> {value, footprint}) and nets (name -> [(ref, pin)])."""
    root = ET.parse(xml).getroot()
    components: dict[str, dict] = {}
    for comp in root.findall("./components/comp"):
        ref = comp.get("ref", "")
        if not ref or ref.startswith("#"):
            continue
        footprint = ""
        for field in comp.findall("./fields/field"):
            if field.get("name") == "Footprint":
                footprint = (field.text or "").strip()
        components[ref] = {
            "value": (comp.findtext("value") or "").strip(),
            "footprint": footprint,
        }
    nets: dict[str, list[tuple[str, str]]] = {}
    for net in root.findall("./nets/net"):
        name = net.get("name", "")
        members = []
        for node in net.findall("node"):
            ref = node.get("ref", "")
            if ref.startswith("#"):
                continue
            members.append((ref, node.get("pin", "")))
        if members:
            nets[name] = members
    return components, nets


def load_footprint(lib_id: str) -> pcbnew.FOOTPRINT:
    """Load a footprint from the KiCad library by 'Lib:Name' id."""
    lib, _, name = lib_id.partition(":")
    path = FP_LIB / f"{lib}.pretty" / f"{name}.kicad_mod"
    if not path.is_file():
        raise FileNotFoundError(f"footprint not found: {path}")
    fp = pcbnew.FootprintLoad(str(path.parent), name)
    if fp is None:
        raise RuntimeError(f"cannot load footprint: {lib_id}")
    return fp


def order_components(
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
) -> list[str]:
    """Placement order from the shared rule set (see placement_rules.py)."""
    return placement_rules.order_components(components, nets)


def write_project_file(name: str, target: Path) -> Path:
    """Write the .kicad_pro file with the net classes.

    KiCad 10 stores net classes in the project file, not in the board, so the
    router reads the class width and clearance from here.
    """
    import json

    classes = []
    for class_name, spec in NET_CLASSES.items():
        classes.append({
            "bus_width": 12,
            "clearance": spec["clearance_mm"],
            "diff_pair_gap": 0.25,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2,
            "line_style": 0,
            "microvia_diameter": 0.508,
            "microvia_drill": 0.127,
            "name": class_name,
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647,
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": spec["track_width_mm"],
            "via_diameter": spec["via_diameter_mm"],
            "via_drill": spec["via_drill_mm"],
            "wire_width": 6,
        })
    # Default class: the signal class values.
    classes.insert(0, {
        "bus_width": 12,
        "clearance": NET_CLASSES["Signal"]["clearance_mm"],
        "diff_pair_gap": 0.25,
        "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2,
        "line_style": 0,
        "microvia_diameter": 0.508,
        "microvia_drill": 0.127,
        "name": "Default",
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "priority": 2147483647,
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": NET_CLASSES["Signal"]["track_width_mm"],
        "via_diameter": NET_CLASSES["Signal"]["via_diameter_mm"],
        "via_drill": NET_CLASSES["Signal"]["via_drill_mm"],
        "wire_width": 6,
    })

    project = {
        "board": {
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.2,
                },
                "rules": {
                    "min_clearance": 0.2,
                    "min_track_width": 0.15,
                    "min_via_diameter": 0.5,
                    "min_via_annular_width": 0.1,
                    "min_via_drill": 0.3,
                },
            },
        },
        "meta": {"filename": f"{name}.kicad_pro", "version": 1},
        "net_settings": {
            "classes": classes,
            "meta": {"version": 4},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [
                {"netclass": "Power", "pattern": "GND"},
                {"netclass": "Power", "pattern": "/VIN*"},
                {"netclass": "Power", "pattern": "/SW"},
                {"netclass": "Power", "pattern": "/+5V"},
                {"netclass": "Power", "pattern": "+5V"},
            ],
        },
        "pcbnew": {
            "last_paths": {
                "gencad": "",
                "idf": "",
                "netlist": "",
                "specctra_dsn": "",
                "step": "",
                "vrml": "",
            },
            "page_layout_descr_file": "",
        },
        "schematic": {
            "legacy_lib_dir": "",
            "legacy_lib_list": [],
        },
        "sheets": [],
        "text_variables": {},
    }
    pro_path = target.with_suffix(".kicad_pro")
    pro_path.write_text(
        json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return pro_path


def build_board(
    name: str,
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
    target: Path,
    gap: float = 5.0,
    max_per_row: int = 4,
) -> Path:
    board = pcbnew.BOARD()

    # Net name -> NETINFO_ITEM.
    net_items: dict[str, pcbnew.NETINFO_ITEM] = {}
    for net_name in nets:
        item = pcbnew.NETINFO_ITEM(board, net_name)
        board.Add(item)
        net_items[net_name] = item

    # Pin -> net name lookup.
    pin_net: dict[tuple[str, str], str] = {}
    for net_name, members in nets.items():
        for ref, pin in members:
            pin_net[(ref, pin)] = net_name

    # Placement: pack footprints in rows using their real courtyard size so
    # nothing overlaps. The gap and the row length are parameters so the
    # caller can try several layouts and keep the one that routes best.
    refs = order_components(components, nets)
    max_row_width = 100.0
    origin_x, origin_y = 30.0, 30.0
    cursor_x, cursor_y = origin_x, origin_y
    row_height = 0.0
    row_count = 0
    placed: list[str] = []
    for ref in refs:
        info = components[ref]
        lib_id = info["footprint"]
        if not lib_id:
            print(f"  skip {ref}: no footprint")
            continue
        fp = load_footprint(lib_id)
        fp.SetReference(ref)
        fp.SetValue(info["value"])

        # Footprint size from its bounding box (courtyard included).
        bbox = fp.GetBoundingBox(False, False)
        width = pcbnew.ToMM(bbox.GetWidth())
        height = pcbnew.ToMM(bbox.GetHeight())

        if ((cursor_x + width > origin_x + max_row_width
             or row_count >= max_per_row) and cursor_x > origin_x):
            cursor_x = origin_x
            cursor_y += row_height + gap
            row_height = 0.0
            row_count = 0

        # Position the footprint centre at the cursor cell centre.
        fp.SetPosition(pcbnew.VECTOR2I(
            pcbnew.FromMM(cursor_x + width / 2.0),
            pcbnew.FromMM(cursor_y + height / 2.0),
        ))
        board.Add(fp)
        placed.append(ref)

        cursor_x += width + gap
        row_height = max(row_height, height)
        row_count += 1

        # Assign nets to pads.
        for pad in fp.Pads():
            number = pad.GetNumber()
            net_name = pin_net.get((ref, number))
            if net_name and net_name in net_items:
                pad.SetNet(net_items[net_name])

    # Board outline around the placement.
    width = max_row_width + 2 * gap
    height = cursor_y + row_height - origin_y + 2 * gap
    x0 = origin_x - gap
    y0 = origin_y - gap
    corners = [
        (x0, y0), (x0 + width, y0),
        (x0 + width, y0 + height), (x0, y0 + height),
    ]
    for i in range(4):
        segment = pcbnew.PCB_SHAPE(board)
        segment.SetShape(pcbnew.SHAPE_T_SEGMENT)
        start = corners[i]
        end = corners[(i + 1) % 4]
        segment.SetStart(pcbnew.VECTOR2I(
            pcbnew.FromMM(start[0]), pcbnew.FromMM(start[1])))
        segment.SetEnd(pcbnew.VECTOR2I(
            pcbnew.FromMM(end[0]), pcbnew.FromMM(end[1])))
        segment.SetLayer(pcbnew.Edge_Cuts)
        segment.SetWidth(pcbnew.FromMM(0.1))
        board.Add(segment)

    target.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(target), board)
    return target


def build_variants(
    name: str,
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
    target: Path,
) -> list[Path]:
    """Write every placement variant next to the target and return the paths.

    Each variant gets its own .kicad_pro so the router sees the same net
    classes it will see on the final board.
    """
    paths = []
    for gap, per_row in VARIANTS:
        candidate = target.with_name(f"{target.stem}_v{gap}_{per_row}.kicad_pcb")
        build_board(name, components, nets, candidate, gap, per_row)
        write_project_file(candidate.stem, candidate)
        paths.append(candidate)
    return paths


def main() -> int:
    work = HERE / "_pcb_work"
    work.mkdir(exist_ok=True)
    variants = "--variants" in sys.argv
    for name in DEMOS:
        schematic = HERE / f"{name}.kicad_sch"
        if not schematic.is_file():
            print(f"missing schematic: {schematic}")
            continue
        print(f"=== {name} ===")
        xml = export_netlist(schematic, work)
        components, nets = read_netlist(xml)
        target = HERE / f"{name}.kicad_pcb"
        if variants:
            paths = build_variants(name, components, nets, target)
            for path in paths:
                print(f"  wrote {path.name}")
        else:
            build_board(name, components, nets, target)
            pro_path = write_project_file(name, target)
            print(f"  wrote {target} "
                  f"({len(components)} components, {len(nets)} nets)")
            print(f"  wrote {pro_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
