"""M09 end-to-end tests: five boards, understanding output, failure scenarios."""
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

UNDERSTANDING_FILES = [
    "circuit_understanding.json",
    "component_knowledge.json",
    "topology_analysis.json",
    "operating_principles.json",
    "power_flow.json",
    "signal_flow.json",
    "knowledge_graph.json",
    "engineering_review.json",
    "datasheet_references.json",
    "evidence_records.json",
    "knowledge_conflicts.json",
    "circuit_understanding_report.html",
]


def _fake_export(fixture_name):
    def fake(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m09_e2e_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
        return out, "10.0.4-test"
    return fake


def _run(tmp_path, monkeypatch, fixture_name, **overrides):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(runner_mod, "export_netlist", _fake_export(fixture_name))
    options = AnalysisOptions(out_dir=tmp_path / "out", **overrides)
    result, ctx, runner = run_pipeline(schematic, options)
    out_dir = write_structured_output(ctx, result, runner, tmp_path / "out")
    return out_dir, result, ctx, runner


@pytest.mark.parametrize("board", BOARDS)
def test_all_boards_produce_understanding_output(tmp_path, monkeypatch, board):
    out_dir, _, _, runner = _run(tmp_path, monkeypatch, board)
    understanding = out_dir / "understanding"
    assert understanding.is_dir()
    for name in UNDERSTANDING_FILES:
        assert (understanding / name).is_file(), f"{board}:{name}"
    assert runner.status == "COMPLETED"


@pytest.mark.parametrize("board", BOARDS)
def test_topology_analysis_has_matches(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads(
        (out_dir / "understanding" / "topology_analysis.json").read_text(encoding="utf-8")
    )
    assert data["schema_version"] == 1
    assert data["match_count"] > 0
    for match in data["matches"]:
        assert match["status"] in {"CONFIRMED", "PARTIAL_MATCH"}
        assert match["evidence"]


@pytest.mark.parametrize("board", BOARDS)
def test_operating_principles_have_ten_sections(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads(
        (out_dir / "understanding" / "operating_principles.json").read_text(encoding="utf-8")
    )
    assert data["principles"]
    required = {
        "purpose", "input", "processing", "output", "power", "control",
        "protection", "feedback", "dependencies", "limitations",
    }
    for principle in data["principles"]:
        assert required <= set(principle)


@pytest.mark.parametrize("board", BOARDS)
def test_evidence_records_are_traceable(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads(
        (out_dir / "understanding" / "evidence_records.json").read_text(encoding="utf-8")
    )
    assert data["record_count"] > 0
    for record in data["records"]:
        assert record["evidence_id"]
        assert record["source_module"]
        assert record["source_object_id"]
        assert record["provenance"] in {
            "DATASHEET_VERIFIED", "LIBRARY_DERIVED", "USER_DEFINED",
            "RULE_INFERRED", "AI_SUGGESTED", "UNKNOWN",
        }


@pytest.mark.parametrize("board", BOARDS)
def test_knowledge_graph_has_two_layers(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    graph = json.loads(
        (out_dir / "understanding" / "knowledge_graph.json").read_text(encoding="utf-8")
    )
    assert "electrical_graph" in graph
    assert "knowledge_graph" in graph
    electrical_types = {e["type"] for e in graph["electrical_graph"]["edges"]}
    assert electrical_types <= {"HAS_PIN", "CONNECTED_TO"}


@pytest.mark.parametrize("board", BOARDS)
def test_power_and_signal_flow_have_status(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    for name in ("power_flow.json", "signal_flow.json"):
        data = json.loads(
            (out_dir / "understanding" / name).read_text(encoding="utf-8")
        )
        assert data["status"] in {"SUGGESTED", "INSUFFICIENT_DATA"}
        if data["status"] == "INSUFFICIENT_DATA":
            assert data["reason"]


@pytest.mark.parametrize("board", BOARDS)
def test_understanding_report_is_generated(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    html = (out_dir / "understanding" / "circuit_understanding_report.html").read_text(
        encoding="utf-8"
    )
    for section in ("Circuit overview", "Topology analysis", "Operating principles",
                    "Power flow", "Signal flow", "Component knowledge",
                    "Datasheet coverage", "Engineering review", "AI reasoning"):
        assert section in html, f"{board}:{section}"


# --- failure scenarios ----------------------------------------------------

def test_missing_datasheet_keeps_unknown_provenance(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "stm32_can")
    data = json.loads(
        (out_dir / "understanding" / "component_knowledge.json").read_text(encoding="utf-8")
    )
    for component in data["components"]:
        assert component["provenance"] != "DATASHEET_VERIFIED"
        assert component["recommended_operating"] == []


def test_datasheet_database_enriches_components(tmp_path, monkeypatch):
    db = tmp_path / "db.yaml"
    db.write_text("""schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: Microchip
    category: CAN_TRANSCEIVER
    recommended_operating:
      - name: supply_voltage
        value: 5.0
        unit: V
""", encoding="utf-8")
    out_dir, _, _, _ = _run(
        tmp_path, monkeypatch, "stm32_can", component_db_path=db
    )
    data = json.loads(
        (out_dir / "understanding" / "component_knowledge.json").read_text(encoding="utf-8")
    )
    u2 = next(c for c in data["components"] if c["reference"] == "U2")
    assert u2["provenance"] == "DATASHEET_VERIFIED"
    assert u2["manufacturer"] == "Microchip"
    assert u2["recommended_operating"][0]["value"] == 5.0


def test_datasheet_version_conflict_is_recorded(tmp_path, monkeypatch):
    datasheet_db = tmp_path / "db.yaml"
    datasheet_db.write_text("""schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: Microchip
""", encoding="utf-8")
    user_db = tmp_path / "user.yaml"
    user_db.write_text("""schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: OtherVendor
""", encoding="utf-8")
    out_dir, _, _, _ = _run(
        tmp_path, monkeypatch, "stm32_can",
        component_db_path=datasheet_db, user_db_path=user_db,
    )
    conflicts = json.loads(
        (out_dir / "understanding" / "knowledge_conflicts.json").read_text(encoding="utf-8")
    )
    assert conflicts["conflict_count"] >= 1
    assert conflicts["conflicts"][0]["part_number"] == "MCP2551"


def test_incomplete_topology_returns_partial_match(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    data = json.loads(
        (out_dir / "understanding" / "topology_analysis.json").read_text(encoding="utf-8")
    )
    partial = [m for m in data["matches"] if m["status"] == "PARTIAL_MATCH"]
    assert partial
    for match in partial:
        assert match["missing"] or match["evidence"]


def test_ai_reasoning_disabled_keeps_understanding(tmp_path, monkeypatch):
    out_dir, _, ctx, runner = _run(tmp_path, monkeypatch, "stm32_can", disable_ai=True)
    assert runner.status == "COMPLETED"
    understanding = json.loads(
        (out_dir / "understanding" / "circuit_understanding.json").read_text(encoding="utf-8")
    )
    assert understanding["ai_reasoning_status"] == "DISABLED"
    assert understanding["topology_count"] > 0


def test_ai_reasoning_with_file_provider(tmp_path, monkeypatch):
    ai_file = tmp_path / "reasoning.json"
    ai_file.write_text(json.dumps({
        "circuit_summary": {
            "text": "MCU with CAN transceiver",
            "claims": [{"kind": "FACT", "text": "U1 is an MCU",
                        "evidence_ids": ["EV-LIBRARY-U1"], "supported": True}],
        },
        "block_explanations": [],
        "operating_principle": {"text": "CAN bridge", "evidence_ids": ["EV-LIBRARY-U2"]},
        "signal_flow": [],
        "power_flow": [],
        "component_roles": [],
        "potential_issues": [],
        "missing_information": [],
        "recommended_review_actions": [],
    }), encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n  enabled: true\n  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n",
        encoding="utf-8",
    )
    out_dir, _, ctx, _ = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    reasoning = ctx.extras["reasoning"]
    assert reasoning.status == "COMPLETED"
    assert reasoning.circuit_summary is not None


def test_ai_hallucination_is_rejected(tmp_path, monkeypatch):
    ai_file = tmp_path / "reasoning.json"
    ai_file.write_text(json.dumps({
        "circuit_summary": {
            "text": "Fake board",
            "claims": [{"kind": "FACT", "text": "U404 exists",
                        "evidence_ids": ["EV-LIBRARY-U1"], "supported": True}],
        },
        "signal_flow": [{"from": "U404", "to": "U1", "via_net": "CAN_TX",
                         "evidence_ids": ["EV-LIBRARY-U1"]}],
        "power_flow": [],
        "component_roles": [],
        "potential_issues": [],
        "missing_information": [],
        "recommended_review_actions": [],
    }), encoding="utf-8")
    ai_config = tmp_path / "ai.yaml"
    ai_config.write_text(
        "local_ai:\n  enabled: true\n  provider: file\n"
        f"  file_path: {ai_file.as_posix()}\n",
        encoding="utf-8",
    )
    out_dir, _, ctx, runner = _run(
        tmp_path, monkeypatch, "stm32_can", ai_config_path=ai_config
    )
    reasoning = ctx.extras["reasoning"]
    assert reasoning.status == "REJECTED"
    assert "U404" in reasoning.error
    # The pipeline still completes; the rule engine result is unaffected.
    assert runner.status == "COMPLETED"


def test_understanding_can_be_disabled(tmp_path, monkeypatch):
    out_dir, _, _, runner = _run(
        tmp_path, monkeypatch, "stm32_can", enable_understanding=False
    )
    assert not (out_dir / "understanding").exists()
    statuses = {s.name: s.status for s in runner.stages}
    assert statuses["knowledge"] == "SKIPPED"


def test_netlist_data_is_never_modified_by_understanding(tmp_path, monkeypatch):
    out_dir, _, ctx, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    for comp in model["components"]:
        for pin in comp["pins"]:
            if pin["status"] == "CONNECTED":
                assert pin["net"]
            if pin["status"] == "UNKNOWN":
                assert pin["net"] is None
