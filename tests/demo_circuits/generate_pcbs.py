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
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
FP_LIB = Path(r"C:\Program Files\KiCad\10.0\share\kicad\footprints")

DEMOS = ("power_module", "control_module", "signal_module")

# Footprint per reference, taken from the schematic's Footprint field.
# (read from the netlist at run time; this table is only a fallback)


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
    """Order components so parts sharing nets sit next to each other.

    Connectors go first so they land on the board edge, then a greedy walk:
    start from the component with the most connections, then repeatedly pick
    the unplaced component that shares the most nets with the already placed
    ones. This keeps related parts close, which gives the router short, open
    paths.
    """
    # Component -> set of nets it touches.
    comp_nets: dict[str, set[str]] = {ref: set() for ref in components}
    for net_name, members in nets.items():
        for ref, _pin in members:
            if ref in comp_nets:
                comp_nets[ref].add(net_name)

    if not comp_nets:
        return sorted(components)

    # Connectors first: their references start with J, P, CN or CON.
    connectors = sorted(
        ref for ref in comp_nets
        if ref.upper().startswith(("J", "P", "CN", "CON"))
    )
    remaining = set(comp_nets) - set(connectors)
    order = list(connectors)

    # Seed the greedy walk from the most connected non-connector part.
    if remaining:
        first = max(remaining, key=lambda r: (len(comp_nets[r]), r))
        order.append(first)
        remaining.remove(first)
        placed_nets: set[str] = set(comp_nets[first])
        for ref in connectors:
            placed_nets |= comp_nets[ref]

        while remaining:
            best = max(
                remaining,
                key=lambda r: (
                    len(comp_nets[r] & placed_nets), -len(comp_nets[r]), r
                ),
            )
            order.append(best)
            remaining.remove(best)
            placed_nets |= comp_nets[best]
    return order


def build_board(
    name: str,
    components: dict[str, dict],
    nets: dict[str, list[tuple[str, str]]],
    target: Path,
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
    # nothing overlaps. A 4 mm gap keeps routing channels open. Components
    # are ordered by shared nets so related parts sit close together.
    # Rows hold at most 4 parts so the board stays tall enough for routing.
    refs = order_components(components, nets)
    gap = 5.0
    max_row_width = 100.0
    max_per_row = 4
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


def main() -> int:
    work = HERE / "_pcb_work"
    work.mkdir(exist_ok=True)
    for name in DEMOS:
        schematic = HERE / f"{name}.kicad_sch"
        if not schematic.is_file():
            print(f"missing schematic: {schematic}")
            continue
        print(f"=== {name} ===")
        xml = export_netlist(schematic, work)
        components, nets = read_netlist(xml)
        target = HERE / f"{name}.kicad_pcb"
        build_board(name, components, nets, target)
        print(f"  wrote {target} ({len(components)} components, {len(nets)} nets)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
