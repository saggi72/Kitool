from __future__ import annotations
import hashlib
import json
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from . import __version__
from .kicad import export_netlist, parse_netlist_xml
from .pin_logic import load_pin_logic, apply_pin_logic
from .analysis import load_rules, classify_components, build_findings, infer_circuit_summary
from .graph import build_connectivity_graph
from .report import write_json, write_yaml, write_html

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def analyze(schematic: Path, out_dir: Path, pin_logic_path: Path | None = None,
            kicad_cli: str | None = None, config_dir: Path | None = None) -> dict:
    schematic = schematic.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    package_root = Path(__file__).resolve().parents[2]
    config_dir = config_dir or package_root / "config"
    block_rules = load_rules(config_dir / "block_rules.yaml")

    xml_path, kicad_version = export_netlist(schematic, kicad_cli)
    try:
        components, nets, netlist_meta = parse_netlist_xml(xml_path)
        pin_logic = load_pin_logic(pin_logic_path)
        mismatches = apply_pin_logic(components, pin_logic)
        classify_components(components, block_rules)
        findings = build_findings(components, nets, mismatches)
        summary = infer_circuit_summary(components, nets)

        circuit_model = {
            "schema_version": 1,
            "engine_version": __version__,
            "source": {"schematic": str(schematic), "sha256": sha256(schematic)},
            "netlist_metadata": netlist_meta,
            "summary": summary,
            "components": [asdict(c) for c in components],
            "nets": [asdict(n) for n in nets],
        }
        graph = build_connectivity_graph(components, nets)
        blocks = {}
        for c in components:
            blocks.setdefault(c.block, []).append(c.reference)
        functional_blocks = {
            "schema_version": 1,
            "blocks": [
                {"name": name, "components": refs,
                 "status": "NEEDS_REVIEW" if name == "NEEDS_REVIEW" else "SUGGESTED"}
                for name, refs in sorted(blocks.items())
            ],
        }
        validation = {
            "schema_version": 1,
            "status": "ERROR" if any(f.severity == "ERROR" for f in findings)
                     else "WARNING" if any(f.severity == "WARNING" for f in findings)
                     else "PASS",
            "findings": [asdict(f) for f in findings],
        }

        write_json(out_dir / "circuit_model.json", circuit_model)
        write_json(out_dir / "connectivity_graph.json", graph)
        write_yaml(out_dir / "functional_blocks.yaml", functional_blocks)
        write_json(out_dir / "validation_report.json", validation)
        write_html(out_dir / "analysis_report.html", summary, findings)
        manifest = {
            "schema_version": 1,
            "engine_version": __version__,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "input": {"schematic": str(schematic), "sha256": sha256(schematic)},
            "pin_logic": ({
                "path": str(pin_logic_path.resolve()),
                "sha256": sha256(pin_logic_path.resolve())
            } if pin_logic_path else None),
            "kicad_version": kicad_version,
            "outputs": [
                "circuit_model.json", "connectivity_graph.json",
                "functional_blocks.yaml", "validation_report.json",
                "analysis_report.html"
            ],
        }
        write_json(out_dir / "manifest.json", manifest)
        return {"summary": summary, "validation": validation, "out_dir": str(out_dir)}
    finally:
        shutil.rmtree(xml_path.parent, ignore_errors=True)
