from __future__ import annotations
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from .models import Component, Pin, Net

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

def export_netlist(schematic: Path, cli: str | None = None) -> tuple[Path, str]:
    schematic = schematic.resolve()
    if not schematic.is_file():
        raise KiCadError(f"Schematic file does not exist: {schematic}")
    exe = find_kicad_cli(cli)
    temp_dir = Path(tempfile.mkdtemp(prefix="phase1_"))
    output = temp_dir / "netlist.xml"
    cmd = [exe, "sch", "export", "netlist", str(schematic), "-o", str(output)]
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

def parse_netlist_xml(path: Path) -> tuple[list[Component], list[Net], dict]:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise KiCadError(f"Cannot parse KiCad netlist XML: {exc}") from exc

    components: dict[str, Component] = {}
    comp_root = root.find("./components")
    if comp_root is not None:
        for node in comp_root.findall("comp"):
            ref = node.get("ref", "").strip()
            if not ref:
                continue
            libsource = node.find("libsource")
            lib_id = ""
            if libsource is not None:
                lib = libsource.get("lib", "")
                part = libsource.get("part", "")
                lib_id = f"{lib}:{part}" if lib else part
            fields = {}
            fields_root = node.find("fields")
            if fields_root is not None:
                for f in fields_root.findall("field"):
                    fields[f.get("name", "")] = (f.text or "").strip()
            datasheet = (node.findtext("datasheet") or "").strip()
            components[ref] = Component(
                reference=ref,
                value=(node.findtext("value") or "").strip(),
                footprint=(node.findtext("footprint") or "").strip(),
                library_id=lib_id,
                datasheet=datasheet,
                fields=fields,
            )

    nets: list[Net] = []
    nets_root = root.find("./nets")
    if nets_root is not None:
        for n in nets_root.findall("net"):
            net = Net(code=n.get("code", ""), name=n.get("name", ""))
            for nd in n.findall("node"):
                ref, pin_num = nd.get("ref", ""), nd.get("pin", "")
                net.nodes.append({
                    "reference": ref,
                    "pin": pin_num,
                    "pinfunction": nd.get("pinfunction", ""),
                    "pintype": nd.get("pintype", ""),
                })
                if ref in components:
                    components[ref].pins.append(Pin(
                        number=pin_num,
                        name=nd.get("pinfunction", ""),
                        electrical_type=nd.get("pintype", ""),
                        net=net.name,
                        pin_function=nd.get("pinfunction", ""),
                        pin_type=nd.get("pintype", ""),
                    ))
            nets.append(net)

    meta = {
        "source": root.findtext("./design/source") or "",
        "date": root.findtext("./design/date") or "",
        "tool": root.findtext("./design/tool") or "",
    }
    return list(components.values()), nets, meta
