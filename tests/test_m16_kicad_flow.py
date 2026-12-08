"""M16 tests: ERC, BOM export and the end-to-end flow."""
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from phase1.kicad_flow import (
    BOMReport,
    BOMRow,
    ERCReport,
    ERCViolation,
    erc_to_findings,
    parse_bom_csv,
    run_kicad_bom,
    run_kicad_erc,
)
from phase1.kicad_flow.bom import BOMError, _split_references
from phase1.kicad_flow.erc import ERCError, find_kicad_cli
from phase1.kicad_flow.flow import FlowResult, FlowStep, run_flow

ROOT = Path(__file__).resolve().parents[1]
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
TEMPLATE_SCH = Path(
    r"C:\Program Files\KiCad\10.0\share\kicad\template\Arduino_Nano\Arduino_Nano.kicad_sch"
)

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file() or not TEMPLATE_SCH.is_file(),
    reason="KiCad CLI or template schematic not available",
)


# --- BOM parsing ----------------------------------------------------------

def test_split_references_plain():
    assert _split_references("R1,R2,R5") == ["R1", "R2", "R5"]


def test_split_references_range():
    assert _split_references("R1-R4") == ["R1", "R2", "R3", "R4"]


def test_split_references_mixed():
    assert _split_references("C1,C3-C5") == ["C1", "C3", "C4", "C5"]


def test_parse_bom_csv():
    text = (
        '"Refs","Value","Footprint","Qty","DNP"\n'
        '"R1,R2","10k","Resistor_SMD:R_0603","2",""\n'
        '"C1","100nF","Capacitor_SMD:C_0603","1","DNP"\n'
    )
    report = parse_bom_csv(text, source="test.kicad_sch")
    assert len(report.rows) == 2
    assert report.rows[0].references == ["R1", "R2"]
    assert report.rows[0].quantity == 2
    assert report.rows[0].value == "10k"
    assert report.rows[1].dnp is True
    assert report.total_components == 3
    assert report.total_quantity == 3
    assert report.dnp_count == 1


def test_parse_bom_csv_empty():
    report = parse_bom_csv("")
    assert report.rows == []
    assert report.total_components == 0


def test_bom_row_to_dict():
    row = BOMRow(references=["R1"], value="10k", quantity=1)
    data = row.to_dict()
    assert data["references"] == ["R1"]
    assert data["quantity"] == 1


def test_bom_report_to_dict():
    report = BOMReport(rows=[BOMRow(references=["R1"], quantity=1)])
    data = report.to_dict()
    assert data["schema_version"] == 1
    assert data["row_count"] == 1


def test_run_bom_missing_file(tmp_path):
    with pytest.raises(BOMError, match="does not exist"):
        run_kicad_bom(tmp_path / "missing.kicad_sch")


# --- ERC parsing ----------------------------------------------------------

def _erc_data() -> dict:
    return {
        "kicad_version": "10.0.7",
        "source": "board.kicad_sch",
        "date": "2026-01-01T00:00:00",
        "ignored_checks": [{"description": "x", "key": "y"}],
        "sheets": [
            {
                "path": "/",
                "violations": [
                    {
                        "type": "power_pin_not_driven",
                        "severity": "error",
                        "description": "Input Power pin not driven",
                        "items": [
                            {
                                "description": "Symbol #PWR01 Pin 1",
                                "pos": {"x": 10.0, "y": 20.0},
                                "uuid": "abc",
                            }
                        ],
                    },
                    {
                        "type": "isolated_pin_label",
                        "severity": "warning",
                        "description": "Label connected to only one pin",
                        "items": [],
                    },
                ],
            }
        ],
    }


def test_erc_report_to_dict():
    report = ERCReport(kicad_version="10.0.7")
    data = report.to_dict()
    assert data["schema_version"] == 1
    assert data["violation_count"] == 0


def test_erc_violation_to_dict():
    violation = ERCViolation(type="t", severity="error", description="d")
    data = violation.to_dict()
    assert data["type"] == "t"
    assert data["items"] == []


def test_erc_to_findings_maps_severity():
    report = ERCReport(violations=[
        ERCViolation(type="power_pin_not_driven", severity="error",
                     description="d1"),
        ERCViolation(type="isolated_pin_label", severity="warning",
                     description="d2"),
        ERCViolation(type="excluded", severity="exclusion", description="d3"),
    ])
    findings = erc_to_findings(report)
    assert len(findings) == 3
    assert findings[0].rule_id == "ERC-power_pin_not_driven"
    assert findings[0].severity == "ERROR"
    assert findings[0].status == "FAIL"
    assert findings[1].severity == "WARNING"
    assert findings[2].severity == "INFO"


def test_run_erc_missing_file(tmp_path):
    with pytest.raises(ERCError, match="does not exist"):
        run_kicad_erc(tmp_path / "missing.kicad_sch")


def test_find_kicad_cli_explicit_missing():
    with pytest.raises(ERCError, match="Cannot find kicad-cli"):
        find_kicad_cli("definitely-not-a-real-binary-xyz")


# --- flow -----------------------------------------------------------------

def test_flow_result_to_dict():
    result = FlowResult(steps=[FlowStep(name="erc", status="COMPLETED")])
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["steps"][0]["name"] == "erc"


def test_flow_step_lookup():
    result = FlowResult(steps=[FlowStep(name="bom")])
    assert result.step("bom") is not None
    assert result.step("missing") is None


def test_flow_skips_pcb_steps_without_board(tmp_path, monkeypatch):
    """Without a PCB file the PCB steps are SKIPPED, not failed."""
    import phase1.kicad_flow.flow as flow_mod

    def fake_erc(schematic, kicad_cli=None):
        return ERCReport(kicad_version="test")

    def fake_bom(schematic, kicad_cli=None, **kwargs):
        return BOMReport()

    monkeypatch.setattr(flow_mod, "run_kicad_erc", fake_erc)
    monkeypatch.setattr(flow_mod, "run_kicad_bom", fake_bom)

    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    result = run_flow(
        schematic, tmp_path / "out",
        run_analysis=False, run_autolayout=True, run_routing=True,
    )
    assert result.status == "COMPLETED"
    assert result.step("autolayout").status == "SKIPPED"
    assert result.step("routing").status == "SKIPPED"


def test_flow_erc_failure_is_contained(tmp_path, monkeypatch):
    """An ERC failure marks the step FAILED but the flow continues."""
    import phase1.kicad_flow.flow as flow_mod

    def failing_erc(schematic, kicad_cli=None):
        raise ERCError("boom")

    def fake_bom(schematic, kicad_cli=None, **kwargs):
        return BOMReport()

    monkeypatch.setattr(flow_mod, "run_kicad_erc", failing_erc)
    monkeypatch.setattr(flow_mod, "run_kicad_bom", fake_bom)

    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    result = run_flow(schematic, tmp_path / "out", run_analysis=False)
    assert result.step("erc").status == "FAILED"
    assert "boom" in result.step("erc").error
    assert result.step("bom").status == "COMPLETED"
    assert result.status == "COMPLETED"


def test_flow_writes_erc_and_bom_files(tmp_path, monkeypatch):
    import phase1.kicad_flow.flow as flow_mod

    monkeypatch.setattr(
        flow_mod, "run_kicad_erc",
        lambda schematic, kicad_cli=None: ERCReport(kicad_version="test"),
    )
    monkeypatch.setattr(
        flow_mod, "run_kicad_bom",
        lambda schematic, kicad_cli=None, **kwargs: BOMReport(
            csv_text='"Refs","Value"\n"R1","10k"\n'
        ),
    )

    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    out = tmp_path / "out"
    result = run_flow(schematic, out, run_analysis=False)
    assert (out / "erc_report.json").is_file()
    assert (out / "bom.csv").is_file()
    assert result.status == "COMPLETED"


# --- real KiCad integration ----------------------------------------------

@needs_kicad
def test_run_kicad_erc_real():
    report = run_kicad_erc(TEMPLATE_SCH, str(KICAD_CLI))
    assert report.kicad_version
    assert isinstance(report.violations, list)
    assert report.error_count + report.warning_count == len(report.violations)


@needs_kicad
def test_run_kicad_bom_real():
    report = run_kicad_bom(TEMPLATE_SCH, str(KICAD_CLI))
    assert report.rows
    assert report.total_components > 0
    for row in report.rows:
        assert row.references
        assert row.quantity >= 1


@needs_kicad
def test_flow_real_erc_and_bom(tmp_path):
    result = run_flow(
        TEMPLATE_SCH, tmp_path / "out",
        kicad_cli=str(KICAD_CLI),
        run_analysis=False,
    )
    assert result.status == "COMPLETED"
    assert result.erc is not None
    assert result.bom is not None
    assert (tmp_path / "out" / "erc_report.json").is_file()
    assert (tmp_path / "out" / "bom.csv").is_file()
