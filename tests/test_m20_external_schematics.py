"""M20: run the pipeline on real schematics downloaded from GitHub.

The test downloads a few small open-source KiCad schematics, exports the
netlist, runs ERC and BOM, and runs the full analysis pipeline. It proves the
engine works on designs it did not generate.

The downloads are cached under the system temp directory, so the test runs
offline after the first success. When the network is unavailable the test is
skipped, never failed.

Run:
    python -m pytest tests/test_m20_external_schematics.py -q
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file(),
    reason="kicad-cli not available",
)

CACHE = Path(os.environ.get("TEMP", "/tmp")) / "phase1_external_schematics"

# Small open-source KiCad schematics with a permissive licence.
SOURCES = {
    "attiny85": (
        "https://raw.githubusercontent.com/sujitkumar05-pcb/"
        "USB-Powered-ATtiny85-Development-Board/main/"
        "USB%20Powered%20ATtiny85%20Development%20Board.kicad_sch"
    ),
    "xor_gate": (
        "https://raw.githubusercontent.com/VolcanoKing370/xor-gate-toy/"
        "main/xor_gate_toy.kicad_sch"
    ),
    "sensor": (
        "https://raw.githubusercontent.com/DAWN-cxx/"
        "smart-temp-humidity-sensor-pro-pcb/main/"
        "TempHumiditySensor_Pro.kicad_sch"
    ),
    "power_adapter": (
        "https://raw.githubusercontent.com/ajz811/BC250-Power-Adapter/"
        "main/BC-250-Power-Adapter/BC-250-Power-Adapter.kicad_sch"
    ),
    "micpre": (
        "https://raw.githubusercontent.com/ojg/thatmicpre/"
        "master/desktop/thatmicpre_v1.kicad_sch"
    ),
    "ethersweep": (
        "https://raw.githubusercontent.com/Neumi/ethersweep/"
        "master/electronic_design/production/ethersweep405/"
        "ethersweep.kicad_sch"
    ),
}


def _download(name: str, url: str) -> Path | None:
    """Download one schematic into the cache. Returns None when offline."""
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / f"{name}.kicad_sch"
    if target.is_file() and target.stat().st_size > 1000:
        return target
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if len(data) < 1000:
        return None
    target.write_bytes(data)
    return target


@pytest.fixture(scope="module")
def external_schematics() -> dict[str, Path]:
    found = {}
    for name, url in SOURCES.items():
        path = _download(name, url)
        if path is not None:
            found[name] = path
    if not found:
        pytest.skip("no network and no cached schematics")
    return found


def _export_netlist(schematic: Path, target: Path) -> Path:
    xml = target / (schematic.stem + ".xml")
    proc = subprocess.run(
        [str(KICAD_CLI), "sch", "export", "netlist",
         "--format", "kicadxml", "-o", str(xml), str(schematic)],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return xml


@needs_kicad
def test_external_schematics_parse(external_schematics):
    """Every downloaded schematic exports a netlist the parser accepts."""
    from phase1.kicad import parse_netlist_xml

    for name, schematic in external_schematics.items():
        xml = _export_netlist(schematic, CACHE)
        data = parse_netlist_xml(xml)
        assert data.components, name
        assert data.nets, name


@needs_kicad
def test_external_schematics_erc(external_schematics):
    """ERC runs on every downloaded schematic."""
    from phase1.kicad_flow import run_kicad_erc

    for name, schematic in external_schematics.items():
        report = run_kicad_erc(schematic, str(KICAD_CLI))
        assert report.kicad_version, name
        assert isinstance(report.violations, list), name


@needs_kicad
def test_external_schematics_bom(external_schematics):
    """BOM export works on every downloaded schematic."""
    from phase1.kicad_flow import run_kicad_bom

    for name, schematic in external_schematics.items():
        report = run_kicad_bom(schematic, str(KICAD_CLI))
        assert report.rows, name
        assert report.total_components > 0, name


@needs_kicad
def test_external_schematic_full_flow(external_schematics, tmp_path):
    """The full flow completes on a downloaded schematic."""
    from phase1.kicad_flow.flow import run_flow

    name = "attiny85"
    if name not in external_schematics:
        pytest.skip(f"{name} not downloaded")
    out = tmp_path / "flow"
    result = run_flow(
        external_schematics[name],
        out,
        kicad_cli=str(KICAD_CLI),
        run_analysis=True,
    )
    assert result.status == "COMPLETED"
    assert result.erc is not None
    assert result.bom is not None
    analysis_dir = Path(result.analysis_dir)
    assert analysis_dir.is_dir()
    for filename in ("circuit_model.json", "components.json",
                     "validation_report.json", "manifest.json"):
        assert (analysis_dir / filename).is_file(), filename

    # The analysis found real structure in the design.
    model = json.loads(
        (analysis_dir / "circuit_model.json").read_text(encoding="utf-8")
    )
    assert len(model.get("components", [])) >= 10
    blocks = json.loads(
        (analysis_dir / "functional_blocks.json").read_text(encoding="utf-8")
    )
    block_ids = {b.get("block_id") for b in blocks.get("blocks", [])}
    assert "MCU" in block_ids or "POWER_DISTRIBUTION" in block_ids


@needs_kicad
def test_external_schematic_topologies(external_schematics, tmp_path):
    """The understanding stage recognises topologies in a real design."""
    from phase1.kicad_flow.flow import run_flow

    name = "attiny85"
    if name not in external_schematics:
        pytest.skip(f"{name} not downloaded")
    out = tmp_path / "flow"
    result = run_flow(
        external_schematics[name],
        out,
        kicad_cli=str(KICAD_CLI),
        run_analysis=True,
    )
    analysis_dir = Path(result.analysis_dir)
    topology = analysis_dir / "understanding" / "topology_analysis.json"
    assert topology.is_file()
    data = json.loads(topology.read_text(encoding="utf-8"))
    matches = data.get("matches", [])
    assert matches
    confirmed = [m for m in matches if m.get("status") == "CONFIRMED"]
    assert confirmed


@needs_kicad
def test_sensor_schematic_understanding(external_schematics, tmp_path):
    """The sensor board is recognised as a sensor design with I2C and an MCU."""
    from phase1.kicad_flow.flow import run_flow

    name = "sensor"
    if name not in external_schematics:
        pytest.skip(f"{name} not downloaded")
    out = tmp_path / "flow"
    result = run_flow(
        external_schematics[name],
        out,
        kicad_cli=str(KICAD_CLI),
        run_analysis=True,
    )
    assert result.status == "COMPLETED"
    analysis_dir = Path(result.analysis_dir)

    blocks = json.loads(
        (analysis_dir / "functional_blocks.json").read_text(encoding="utf-8")
    )
    block_ids = {b.get("block_id") for b in blocks.get("blocks", [])}
    assert "SENSOR" in block_ids
    assert "MCU" in block_ids

    topology = json.loads(
        (analysis_dir / "understanding" / "topology_analysis.json")
        .read_text(encoding="utf-8")
    )
    topology_ids = {m.get("topology_id") for m in topology.get("matches", [])}
    assert "I2C" in topology_ids
    assert "LDO" in topology_ids


@needs_kicad
def test_all_external_schematics_complete(external_schematics, tmp_path):
    """Every downloaded schematic runs the full flow without failing."""
    from phase1.kicad_flow.flow import run_flow

    for name, schematic in external_schematics.items():
        out = tmp_path / name
        result = run_flow(
            schematic,
            out,
            kicad_cli=str(KICAD_CLI),
            run_analysis=True,
        )
        assert result.status == "COMPLETED", name
        assert result.erc is not None, name
        assert result.bom is not None, name
        assert Path(result.analysis_dir).is_dir(), name


@needs_kicad
def test_micpre_analog_understanding(external_schematics, tmp_path):
    """The mic pre-amp is recognised as a signal-conditioning design."""
    from phase1.kicad_flow.flow import run_flow

    name = "micpre"
    if name not in external_schematics:
        pytest.skip(f"{name} not downloaded")
    out = tmp_path / "flow"
    result = run_flow(
        external_schematics[name],
        out,
        kicad_cli=str(KICAD_CLI),
        run_analysis=True,
    )
    assert result.status == "COMPLETED"
    analysis_dir = Path(result.analysis_dir)
    blocks = json.loads(
        (analysis_dir / "functional_blocks.json").read_text(encoding="utf-8")
    )
    block_ids = {b.get("block_id") for b in blocks.get("blocks", [])}
    assert "SIGNAL_CONDITIONING" in block_ids

    topology = json.loads(
        (analysis_dir / "understanding" / "topology_analysis.json")
        .read_text(encoding="utf-8")
    )
    topology_ids = {m.get("topology_id") for m in topology.get("matches", [])}
    assert "RC_FILTER" in topology_ids


@needs_kicad
def test_ethersweep_motor_controller_understanding(external_schematics, tmp_path):
    """The motor controller is recognised as an MCU design with buses."""
    from phase1.kicad_flow.flow import run_flow

    name = "ethersweep"
    if name not in external_schematics:
        pytest.skip(f"{name} not downloaded")
    out = tmp_path / "flow"
    result = run_flow(
        external_schematics[name],
        out,
        kicad_cli=str(KICAD_CLI),
        run_analysis=True,
    )
    assert result.status == "COMPLETED"
    analysis_dir = Path(result.analysis_dir)
    blocks = json.loads(
        (analysis_dir / "functional_blocks.json").read_text(encoding="utf-8")
    )
    block_ids = {b.get("block_id") for b in blocks.get("blocks", [])}
    assert "MCU" in block_ids
    assert "ACTUATOR_DRIVER" in block_ids

    topology = json.loads(
        (analysis_dir / "understanding" / "topology_analysis.json")
        .read_text(encoding="utf-8")
    )
    topology_ids = {m.get("topology_id") for m in topology.get("matches", [])}
    # A motor controller uses SPI, I2C and UART buses.
    assert "SPI" in topology_ids
    assert "I2C" in topology_ids
    assert "UART_INTERFACE" in topology_ids
