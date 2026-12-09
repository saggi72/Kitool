"""M08 end-to-end tests: five boards x required failure scenarios."""
import json
import shutil
import tempfile
from pathlib import Path

import pytest

import phase1.orchestration.runner as runner_mod
from phase1.orchestration import AnalysisOptions, run_pipeline
from phase1.reporting.output import write_structured_output

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

BOARDS = ["dcdc_converter", "stm32_can", "analog_sensor",
          "mosfet_driver", "mixed_signal"]

OUTPUT_FILES = [
    "circuit_model.json", "components.json", "connectivity_graph.json",
    "functional_blocks.json", "power_tree.json", "signal_paths.json",
    "validation_report.json", "ai_analysis.json", "conflicts.json",
    "pipeline_log.json", "manifest.json", "analysis_report.html",
]


def _fake_export(fixture_name):
    def fake(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m08_e2e_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
        return out, "10.0.4-test"
    return fake


def _run(tmp_path, monkeypatch, fixture_name, **option_overrides):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(runner_mod, "export_netlist", _fake_export(fixture_name))
    options = AnalysisOptions(out_dir=tmp_path / "out", **option_overrides)
    result, ctx, runner = run_pipeline(schematic, options)
    out_dir = write_structured_output(ctx, result, runner, tmp_path / "out")
    return out_dir, result, ctx, runner


@pytest.mark.parametrize("board", BOARDS)
def test_all_boards_produce_full_output_set(tmp_path, monkeypatch, board):
    out_dir, result, ctx, runner = _run(tmp_path, monkeypatch, board)
    for name in OUTPUT_FILES:
        assert (out_dir / name).is_file(), f"{board}:{name}"
    assert runner.status == "COMPLETED"
    assert result.consistency["status"] == "PASS"


@pytest.mark.parametrize("board", BOARDS)
def test_unified_model_has_all_sections(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    for key in ("project", "components", "connectivity", "functional_blocks",
                "validation"):
        assert key in model, f"{board}:{key}"
    assert model["project"]["engine_version"]
    assert model["project"]["schematic_sha256"]
    for comp in model["components"]:
        assert "functional_roles" in comp
        assert "functional_blocks" in comp


@pytest.mark.parametrize("board", BOARDS)
def test_pipeline_log_records_every_stage(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    log = json.loads((out_dir / "pipeline_log.json").read_text(encoding="utf-8"))
    names = [s["name"] for s in log["stages"]]
    assert names[:12] == [
        "config", "export", "parse", "pin_logic", "classify", "topology",
        "blocks", "ai", "validation", "graph", "consistency", "unified_model",
    ]
    # M09 understanding stages follow the M08 stages.
    assert names[12:17] == [
        "knowledge", "knowledge_rules", "topology_understanding",
        "knowledge_graph", "ai_reasoning",
    ]
    # M10 design review follows the understanding stages.
    assert names[17:18] == ["design_review"]
    # M12 layout preparation, M22.2 net class and M13 PCB review follow.
    assert names[18:21] == ["layout_preparation", "net_class", "pcb_review"]
    assert all(s["status"] in {"COMPLETED", "SKIPPED"} for s in log["stages"])


@pytest.mark.parametrize("board", BOARDS)
def test_manifest_has_provenance(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["analysis_id"]
    assert manifest["project"]
    assert manifest["pipeline_status"] == "COMPLETED"
    assert manifest["consistency_status"] == "PASS"
    assert len(manifest["input"]["sha256"]) == 64
    assert len(manifest["configuration"]["sha256"]) == 64
    assert set(OUTPUT_FILES) <= set(manifest["outputs"])


# --- required failure scenarios ------------------------------------------

def test_missing_pin_logic_is_fine(tmp_path, monkeypatch):
    out_dir, result, _, _ = _run(tmp_path, monkeypatch, "stm32_can")
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    assert model["components"]
    assert result.validation["status"] != "FAIL"


def test_component_without_footprint_is_reported(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "edge_cases")
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "INP-002" for f in report["findings"])


def test_unconnected_pins_are_reported(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "kicad10_format")
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "INP-005" for f in report["findings"])


def test_missing_library_definition_is_reported(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "edge_cases")
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "INP-006" for f in report["findings"])


def test_parser_failure_aborts_pipeline(tmp_path, monkeypatch):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")

    def broken(schematic, cli=None, netlist_format="kicadxml"):
        raise RuntimeError("kicad-cli failed")

    monkeypatch.setattr(runner_mod, "export_netlist", broken)
    options = AnalysisOptions(out_dir=tmp_path / "out")
    with pytest.raises(RuntimeError, match="kicad-cli failed"):
        run_pipeline(schematic, options)


def test_ai_not_responding_is_contained(tmp_path, monkeypatch):
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n"
        "  enabled: true\n"
        "  provider: file\n"
        f"  file_path: {(tmp_path / 'missing.json').as_posix()}\n"
        "  max_retries: 0\n",
        encoding="utf-8",
    )
    out_dir, result, _, runner = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    assert ai["status"] == "FAILED"
    assert runner.status == "COMPLETED"
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert any(f["rule_id"] == "AI-001" for f in report["findings"])


def test_ai_invalid_json_is_contained(tmp_path, monkeypatch):
    ai_file = tmp_path / "ai.json"
    ai_file.write_text("this is not json", encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n  enabled: true\n  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n  max_retries: 0\n",
        encoding="utf-8",
    )
    out_dir, _, _, runner = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    assert ai["status"] == "FAILED"
    assert runner.status == "COMPLETED"


def test_ai_fake_component_is_rejected(tmp_path, monkeypatch):
    ai_file = tmp_path / "ai.json"
    ai_file.write_text(json.dumps({"components": [{
        "component": "U404",
        "suggested_role": "FAKE",
        "suggested_block": "POWER",
        "confidence": 0.99,
        "evidence": [],
        "uncertainties": [],
        "requires_review": False,
    }]}), encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n  enabled: true\n  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n",
        encoding="utf-8",
    )
    out_dir, _, _, _ = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    ai = json.loads((out_dir / "ai_analysis.json").read_text(encoding="utf-8"))
    assert ai["suggestions"][0]["status"] == "REJECTED"
    conflicts = json.loads((out_dir / "conflicts.json").read_text(encoding="utf-8"))
    assert any(c["kind"] == "AI_NETLIST" for c in conflicts["conflicts"])


def test_ai_rule_disagreement_is_conflict(tmp_path, monkeypatch):
    ai_file = tmp_path / "ai.json"
    ai_file.write_text(json.dumps({"components": [{
        "component": "U2",
        "suggested_role": "POWER_REGULATOR",
        "suggested_block": "POWER",
        "confidence": 0.95,
        "evidence": ["looks like a regulator"],
        "uncertainties": [],
        "requires_review": False,
    }]}), encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n  enabled: true\n  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n",
        encoding="utf-8",
    )
    out_dir, _, _, _ = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    conflicts = json.loads((out_dir / "conflicts.json").read_text(encoding="utf-8"))
    assert any(c["kind"] == "BLOCK_ASSIGNMENT" and c["subject"] == "U2"
               for c in conflicts["conflicts"])


def test_waiver_marks_finding(tmp_path, monkeypatch):
    waivers = tmp_path / "waivers.yaml"
    waivers.write_text(
        "schema_version: 1\n"
        "waivers:\n"
        "  - rule_id: INP-002\n"
        "    reason: accepted\n"
        "    approved_by: lead\n",
        encoding="utf-8",
    )
    out_dir, result, _, _ = _run(
        tmp_path, monkeypatch, "edge_cases", waiver_path=waivers
    )
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert report["counts"].get("waived", 0) >= 1
    waived = [f for f in report["findings"] if f["status"] == "WAIVED"]
    assert waived and waived[0]["evidence"]["waiver"]["reason"] == "accepted"


def test_optional_stage_failure_keeps_pipeline_alive(tmp_path, monkeypatch):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(runner_mod, "export_netlist", _fake_export("stm32_can"))

    def broken_topology(ctx):
        raise RuntimeError("topology exploded")

    monkeypatch.setattr(runner_mod, "_stage_topology", broken_topology)
    options = AnalysisOptions(out_dir=tmp_path / "out")
    result, ctx, runner = run_pipeline(schematic, options)
    assert runner.status == "COMPLETED_WITH_WARNINGS"
    assert "topology" in runner.failed_stages
    # Independent stages still completed.
    statuses = {s.name: s.status for s in runner.stages}
    assert statuses["graph"] == "COMPLETED"
    assert statuses["consistency"] == "COMPLETED"


def test_netlist_data_is_never_modified(tmp_path, monkeypatch):
    out_dir, _, ctx, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    for comp in model["components"]:
        for pin in comp["pins"]:
            if pin["status"] == "CONNECTED":
                assert pin["net"]
            if pin["status"] == "UNKNOWN":
                assert pin["net"] is None


def test_reproducibility_of_deterministic_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "export_netlist", _fake_export("mixed_signal"))
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")

    def run_once(tag):
        options = AnalysisOptions(out_dir=tmp_path / tag)
        result, ctx, runner = run_pipeline(schematic, options)
        return write_structured_output(ctx, result, runner, tmp_path / tag)

    first = run_once("a")
    second = run_once("b")
    for name in ("components.json", "connectivity_graph.json",
                 "functional_blocks.json", "validation_report.json"):
        a = json.loads((first / name).read_text(encoding="utf-8"))
        b = json.loads((second / name).read_text(encoding="utf-8"))
        assert a == b, name
