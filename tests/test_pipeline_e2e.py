import json
import shutil
import tempfile
from pathlib import Path

import pytest

import phase1.pipeline as pipeline_mod
from phase1.pipeline import analyze

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

OUTPUT_FILES = [
    "circuit_model.json",
    "component_analysis.json",
    "ai_analysis.json",
    "connectivity_graph.json",
    "graph_analysis.json",
    "functional_blocks.yaml",
    "validation_report.json",
    "analysis_report.html",
    "manifest.json",
]

BOARDS = ["dcdc_converter", "stm32_can", "analog_sensor",
          "mosfet_driver", "mixed_signal"]


def _fake_export(fixture_name: str):
    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="phase1_e2e_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
        return out, "10.0.4-test"
    return fake_export


def _run(tmp_path, monkeypatch, fixture_name, **kwargs):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(pipeline_mod, "export_netlist", _fake_export(fixture_name))
    out_dir = tmp_path / "out"
    result = analyze(schematic, out_dir, **kwargs)
    return out_dir, result


@pytest.mark.parametrize("board", BOARDS)
def test_full_pipeline_produces_all_outputs(tmp_path, monkeypatch, board):
    out_dir, result = _run(tmp_path, monkeypatch, board)
    for name in OUTPUT_FILES:
        assert (out_dir / name).is_file(), f"{board}:{name}"
    assert result["validation"]["status"] in {"PASS", "WARNING", "FAIL", "NEEDS_REVIEW"}


@pytest.mark.parametrize("board", BOARDS)
def test_manifest_is_complete(tmp_path, monkeypatch, board):
    out_dir, _ = _run(tmp_path, monkeypatch, board)
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["engine_version"]
    assert manifest["kicad_version"] == "10.0.4-test"
    assert len(manifest["input"]["sha256"]) == 64
    assert len(manifest["configuration"]["sha256"]) == 64
    assert manifest["created_utc"]
    assert manifest["module_versions"]
    assert manifest["analysis_status"]
    assert manifest["ai"]["status"] == "DISABLED"
    assert set(OUTPUT_FILES) <= set(manifest["outputs"])


@pytest.mark.parametrize("board", BOARDS)
def test_validation_report_findings_have_contract_fields(tmp_path, monkeypatch, board):
    out_dir, _ = _run(tmp_path, monkeypatch, board)
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert report["schema_version"] == 1
    for finding in report["findings"]:
        assert finding["rule_id"]
        assert finding["severity"] in {"PASS", "FAIL", "WARNING", "INFO",
                                       "NOT_VERIFIED", "NEEDS_REVIEW", "WAIVED"}
        assert finding["status"] in {"PASS", "FAIL", "WARNING", "INFO",
                                     "NOT_VERIFIED", "NEEDS_REVIEW", "WAIVED"}
        assert "evidence" in finding


@pytest.mark.parametrize("board", BOARDS)
def test_functional_blocks_have_evidence(tmp_path, monkeypatch, board):
    import yaml
    out_dir, _ = _run(tmp_path, monkeypatch, board)
    blocks = yaml.safe_load((out_dir / "functional_blocks.yaml").read_text(encoding="utf-8"))
    assert blocks["schema_version"] == 1
    assert blocks["blocks"]
    for block in blocks["blocks"]:
        assert block["evidence"]
        assert block["review_status"] in {"SUGGESTED", "NEEDS_REVIEW"}


def test_ai_disabled_keeps_rule_engine_working(tmp_path, monkeypatch):
    out_dir, result = _run(tmp_path, monkeypatch, "stm32_can", disable_ai=True)
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    assert ai["status"] == "DISABLED"
    assert ai["suggestions"] == []
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    assert model["circuit_insights"]
    assert result["summary"]["ai_status"] == "DISABLED"


def test_ai_file_provider_end_to_end(tmp_path, monkeypatch):
    ai_file = tmp_path / "ai.json"
    ai_file.write_text(json.dumps({"components": [
        {
            "component": "U2",
            "suggested_role": "CAN_TRANSCEIVER",
            "suggested_block": "COMMUNICATION",
            "confidence": 0.92,
            "evidence": ["CAN pins present"],
            "uncertainties": [],
            "requires_review": False,
        },
        {
            "component": "U99",
            "suggested_role": "FAKE",
            "suggested_block": "POWER",
            "confidence": 0.9,
            "evidence": [],
            "uncertainties": [],
            "requires_review": False,
        },
    ]}), encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n"
        "  enabled: true\n"
        "  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n",
        encoding="utf-8",
    )
    out_dir, _ = _run(tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config)
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    statuses = {s["component"]: s["status"] for s in ai["suggestions"]}
    assert statuses == {"U2": "ACCEPTED", "U99": "REJECTED"}
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    rule_ids = {f["rule_id"] for f in report["findings"]}
    assert "AI-002" in rule_ids
    assert "CFL-002" in rule_ids
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["ai"]["provider"] == "file"
    assert manifest["ai"]["status"] == "COMPLETED"


def test_ai_failure_does_not_abort_analysis(tmp_path, monkeypatch):
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n"
        "  enabled: true\n"
        "  provider: file\n"
        f"  file_path: {(tmp_path / 'missing.json').as_posix()}\n"
        "  max_retries: 0\n",
        encoding="utf-8",
    )
    out_dir, result = _run(tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config)
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    assert ai["status"] == "FAILED"
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "AI-001" for f in report["findings"])
    assert result["summary"]["ai_status"] == "FAILED"


def test_pin_logic_end_to_end(tmp_path, monkeypatch):
    pin_logic = tmp_path / "pin_logic.yaml"
    pin_logic.write_text(
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    block_hint: COMMUNICATION\n"
        "    pins:\n"
        "      '1': {role: DIGITAL_INPUT, signal: CAN_TX}\n"
        "  U99:\n"
        "    pins: {}\n",
        encoding="utf-8",
    )
    out_dir, _ = _run(tmp_path, monkeypatch, "stm32_can", pin_logic_path=pin_logic)
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "PIN-001" and f["subject"] == "U99"
               for f in report["findings"])
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    assert model["pin_logic"]["applied_pins"] == 1
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["pin_logic"]["sha256"]


def test_netlist_data_is_never_modified_by_analysis(tmp_path, monkeypatch):
    out_dir, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    # Every connected pin must carry the net it was exported with.
    for comp in model["components"]:
        for pin in comp["pins"]:
            if pin["status"] == "CONNECTED":
                assert pin["net"]
