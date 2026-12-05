from __future__ import annotations

import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .enums import PinDefinitionStatus, PinStatus, PinStatusBasis
from .models import Component, LibPart, LibPin, Net, NetlistData, Pin

# KiCad netlist XML pin electrical types that carry no electrical meaning.
_PASSIVE_TYPES = {"", "passive", "unspecified", "free", "no_connect"}


class KiCadError(RuntimeError):
    pass


def find_kicad_cli(explicit: str | None = None) -> str:
    if explicit:
        p = Path(explicit)
        if p.exists():
            return str(p)
        found = shutil.which(explicit)
        if found:
            return found
        raise KiCadError(f"Cannot find kicad-cli: {explicit}")
    found = shutil.which("kicad-cli")
    if not found:
        raise KiCadError("kicad-cli not found. Install KiCad or pass --kicad-cli.")
    return found


def export_netlist(
    schematic: Path, cli: str | None = None, netlist_format: str = "kicadxml"
) -> tuple[Path, str]:
    """Export a schematic netlist through kicad-cli.

    Returns the exported XML path and the kicad-cli version string.
    The caller owns the temporary directory and must remove it.
    """
    schematic = schematic.resolve()
    if not schematic.is_file():
        raise KiCadError(f"Schematic file does not exist: {schematic}")
    exe = find_kicad_cli(cli)
    temp_dir = Path(tempfile.mkdtemp(prefix="phase1_"))
    output = temp_dir / "netlist.xml"
    cmd = [
        exe, "sch", "export", "netlist",
        "--format", netlist_format,
        "-o", str(output),
        str(schematic),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0 or not output.exists():
        raise KiCadError(
            "KiCad netlist export failed.\n"
            f"Command: {' '.join(cmd)}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    version = "unknown"
    try:
        v = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=15)
        version = (v.stdout or v.stderr).strip() or "unknown"
    except Exception:
        pass
    return output, version


def _text(node: ET.Element | None) -> str:
    return (node.text or "").strip() if node is not None else ""


def _parse_libparts(root: ET.Element) -> dict[str, LibPart]:
    libparts: dict[str, LibPart] = {}
    container = root.find("./libparts")
    if container is None:
        return libparts
    for node in container.findall("libpart"):
        lib = node.get("lib", "")
        part = node.get("part", "")
        key = f"{lib}:{part}" if lib else part
        libpart = LibPart(
            library=lib,
            part=part,
            description=_text(node.find("description")),
            docs=_text(node.find("docs")),
        )
        pins_root = node.find("pins")
        if pins_root is not None:
            for pin_node in pins_root.findall("pin"):
                libpart.pins.append(LibPin(
                    number=pin_node.get("num", ""),
                    name=pin_node.get("name", ""),
                    electrical_type=pin_node.get("type", ""),
                    unit=pin_node.get("unit", ""),
                ))
        libparts[key] = libpart
    return libparts


def _parse_components(root: ET.Element) -> tuple[dict[str, Component], list[str]]:
    components: dict[str, Component] = {}
    duplicates: list[str] = []
    container = root.find("./components")
    if container is None:
        return components, duplicates
    for node in container.findall("comp"):
        ref = node.get("ref", "").strip()
        if not ref:
            continue
        libsource = node.find("libsource")
        lib_id = ""
        if libsource is not None:
            lib = libsource.get("lib", "")
            part = libsource.get("part", "")
            lib_id = f"{lib}:{part}" if lib else part
        fields: dict[str, str] = {}
        fields_root = node.find("fields")
        if fields_root is not None:
            for f in fields_root.findall("field"):
                fields[f.get("name", "")] = (f.text or "").strip()
        properties: dict[str, str] = {}
        for prop in node.findall("property"):
            properties[prop.get("name", "")] = prop.get("value", "")
        sheetpath = node.find("sheetpath")
        comp = Component(
            reference=ref,
            value=_text(node.find("value")),
            footprint=_text(node.find("footprint")),
            library_id=lib_id,
            datasheet=_text(node.find("datasheet")),
            fields=fields,
            properties=properties,
            description=fields.get("Description", ""),
            unit=_text(node.find("unit")),
            uuid=_text(node.find("tstamps")),
            sheet_path=sheetpath.get("names", "") if sheetpath is not None else "",
            sheet_path_tstamps=sheetpath.get("tstamps", "") if sheetpath is not None else "",
        )
        if ref in components:
            duplicates.append(ref)
            continue
        components[ref] = comp
    return components, duplicates


def _parse_nets(root: ET.Element) -> list[Net]:
    nets: list[Net] = []
    container = root.find("./nets")
    if container is None:
        return nets
    for n in container.findall("net"):
        net = Net(code=n.get("code", ""), name=n.get("name", ""))
        for nd in n.findall("node"):
            net.nodes.append({
                "reference": nd.get("ref", ""),
                "pin": nd.get("pin", ""),
                "pinfunction": nd.get("pinfunction", ""),
                "pintype": nd.get("pintype", ""),
            })
        nets.append(net)
    return nets


def _resolve_libpart(
    component: Component, libparts: dict[str, LibPart], part_index: dict[str, list[str]]
) -> LibPart | None:
    if component.library_id in libparts:
        return libparts[component.library_id]
    # Fallback: unique part-name match when the library nickname differs.
    part = component.library_id.split(":", 1)[-1]
    keys = part_index.get(part, [])
    if len(keys) == 1:
        return libparts[keys[0]]
    return None


def _multi_unit_library_ids(components: dict[str, Component]) -> set[str]:
    """Library IDs used by more than one unit value in this design.

    The netlist XML does not carry per-pin unit membership, so a library part
    instantiated in several units makes absent pins ambiguous, not unconnected.
    """
    units_by_lib: dict[str, set[str]] = {}
    for comp in components.values():
        if comp.library_id:
            units_by_lib.setdefault(comp.library_id, set()).add(comp.unit)
    return {
        lib_id for lib_id, units in units_by_lib.items()
        if len({u for u in units if u}) > 1
    }


def _resolve_pins(
    components: dict[str, Component],
    nets: list[Net],
    libparts: dict[str, LibPart],
) -> list[dict[str, str]]:
    """Attach library pins and net membership to every component pin.

    Returns orphan net nodes: netlist nodes whose component is not exported.
    """
    part_index: dict[str, list[str]] = {}
    for key, libpart in libparts.items():
        part_index.setdefault(libpart.part, []).append(key)

    multi_unit_libs = _multi_unit_library_ids(components)

    # Net membership: (reference, pin number) -> net name.
    membership: dict[tuple[str, str], str] = {}
    orphan_nodes: list[dict[str, str]] = []
    for net in nets:
        for node in net.nodes:
            ref, pin_num = node["reference"], node["pin"]
            if ref not in components:
                orphan_nodes.append({
                    "reference": ref, "pin": pin_num, "net": net.name,
                })
                continue
            membership[(ref, pin_num)] = net.name

    for comp in components.values():
        libpart = _resolve_libpart(comp, libparts, part_index)
        comp.libpart_found = libpart is not None
        if libpart is not None and not comp.description:
            comp.description = libpart.description
        pins: dict[str, Pin] = {}

        if libpart is not None:
            for lib_pin in libpart.pins:
                net_name = membership.get((comp.reference, lib_pin.number))
                pin = Pin(
                    number=lib_pin.number,
                    name=lib_pin.name,
                    electrical_type=lib_pin.electrical_type,
                    pin_function=lib_pin.name,
                    pin_type=lib_pin.electrical_type,
                    net=net_name,
                    library_defined=True,
                    unit=lib_pin.unit,
                )
                if net_name is not None:
                    pin.status = PinStatus.CONNECTED.value
                    pin.status_basis = PinStatusBasis.NET_MEMBERSHIP.value
                elif comp.library_id in multi_unit_libs or comp.unit not in ("", "1"):
                    pin.status = PinStatus.UNKNOWN.value
                    pin.status_basis = PinStatusBasis.MULTI_UNIT_AMBIGUOUS.value
                else:
                    pin.status = PinStatus.UNCONNECTED.value
                    pin.status_basis = PinStatusBasis.LIBPART_PIN_ABSENT_FROM_NETS.value
                pins[lib_pin.number] = pin
            comp.pin_definition_status = (
                PinDefinitionStatus.COMPLETE.value if libpart.pins
                else PinDefinitionStatus.PARTIAL.value
            )
        else:
            comp.pin_definition_status = PinDefinitionStatus.MISSING.value

        # Net nodes may reference pins absent from the library definition.
        for (ref, pin_num), net_name in membership.items():
            if ref != comp.reference or pin_num in pins:
                continue
            node_info = next(
                (nd for net in nets if net.name == net_name for nd in net.nodes
                 if nd["reference"] == ref and nd["pin"] == pin_num),
                {},
            )
            pins[pin_num] = Pin(
                number=pin_num,
                name=node_info.get("pinfunction", ""),
                electrical_type=node_info.get("pintype", ""),
                pin_function=node_info.get("pinfunction", ""),
                pin_type=node_info.get("pintype", ""),
                net=net_name,
                status=PinStatus.CONNECTED.value,
                status_basis=PinStatusBasis.NET_MEMBERSHIP.value,
                library_defined=False,
            )

        comp.pins = sorted(pins.values(), key=lambda p: _pin_sort_key(p.number))

    return orphan_nodes


def _pin_sort_key(number: str) -> tuple[int, str]:
    try:
        return (0, f"{int(number):08d}")
    except ValueError:
        return (1, number)


def parse_netlist_xml(path: Path) -> NetlistData:
    """Parse a KiCad XML netlist export into a NetlistData model."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise KiCadError(f"Cannot parse KiCad netlist XML: {exc}") from exc

    libparts = _parse_libparts(root)
    components, duplicates = _parse_components(root)
    nets = _parse_nets(root)
    orphan_nodes = _resolve_pins(components, nets, libparts)

    meta = {
        "source": _text(root.find("./design/source")),
        "date": _text(root.find("./design/date")),
        "tool": _text(root.find("./design/tool")),
        "version": root.get("version", ""),
    }
    return NetlistData(
        components=list(components.values()),
        nets=nets,
        libparts=libparts,
        meta=meta,
        duplicate_references=duplicates,
        orphan_net_nodes=orphan_nodes,
    )
