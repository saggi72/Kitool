"""M10 end-to-end tests: five boards, review output, failure scenarios."""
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

REVIEW_FILES = [
    "design_review.json",
    "findings.json",
    "risk_assessment.json",
    "recommendations.json",
    "electrical_review.json",
    "power_review.json",
    "signal_review.json",
    "protection_review.json",
    "thermal_review.json",
    "dfm_review.json",
    "dft_review.json",
    "ai_review.json",
    "review_decisions.json",
    "review_manifest.json",
    "design_review_report.html",
]


def _fake_export(fixture_name):
    def fake(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m10_e2e_"))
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
def test_all_boards_produce_review_output(tmp_path, monkeypatch, board):
    out_dir, _, _, runner = _run(tmp_path, monkeypatch, board)
    review = out_dir / "review"
    assert review.is_dir()
    for name in REVIEW_FILES:
        assert (review / name).is_file(), f"{board}:{name}"
    assert runner.status == "COMPLETED"


@pytest.mark.parametrize("board", BOARDS)
def test_findings_have_required_fields(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads((out_dir / "review" / "findings.json").read_text(encoding="utf-8"))
    assert data["finding_count"] > 0
    required = {
        "finding_id", "rule_id", "category", "title", "description",
        "severity", "risk_level", "related_components", "related_pins",
        "related_nets", "evidence_ids", "datasheet_references", "calculation",
        "assumptions", "confidence", "review_status", "suggested_action",
    }
    for finding in data["findings"]:
        assert required <= set(finding), f"{board}:{finding['finding_id']}"


@pytest.mark.parametrize("board", BOARDS)
def test_risk_assessment_is_transparent(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads(
        (out_dir / "review" / "risk_assessment.json").read_text(encoding="utf-8")
    )
    assert data["overall_risk"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
    for assessment in data["assessments"]:
        assert assessment["rationale"]
        assert assessment["risk_level"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}


@pytest.mark.parametrize("board", BOARDS)
def test_recommendations_require_human_approval(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    data = json.loads(
        (out_dir / "review" / "recommendations.json").read_text(encoding="utf-8")
    )
    for recommendation in data["recommendations"]:
        assert recommendation["human_approval_required"] is True
        assert recommendation["recommendation_class"] in {
            "REQUIRED_REVIEW", "RECOMMENDED", "OPTIONAL", "INFORMATIONAL",
        }


@pytest.mark.parametrize("board", BOARDS)
def test_review_report_has_all_sections(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    html = (out_dir / "review" / "design_review_report.html").read_text(encoding="utf-8")
    for section in ("Project overview", "Overall review status", "Finding summary",
                    "Critical and high findings", "Electrical compatibility",
                    "Power design", "Signal and interface", "Protection",
                    "Thermal", "DFM", "DFT", "AI recommendations",
                    "Evidence and datasheet references",
                    "Items requiring human review", "Analysis limitations"):
        assert section in html, f"{board}:{section}"


@pytest.mark.parametrize("board", BOARDS)
def test_module_review_files_match_categories(tmp_path, monkeypatch, board):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, board)
    for module, category in (
        ("electrical", "ELECTRICAL"), ("power", "POWER"), ("signal", "SIGNAL"),
        ("protection", "PROTECTION"), ("thermal", "THERMAL"),
        ("dfm", "DFM"), ("dft", "DFT"),
    ):
        data = json.loads(
            (out_dir / "review" / f"{module}_review.json").read_text(encoding="utf-8")
        )
        assert data["category"] == category
        for finding in data["findings"]:
            assert finding["category"] == category


# --- failure scenarios ----------------------------------------------------

def test_missing_datasheet_returns_not_verified(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "dcdc_converter")
    data = json.loads((out_dir / "review" / "findings.json").read_text(encoding="utf-8"))
    # Without datasheet data rating checks must be NEEDS_REVIEW, never PASS.
    rating_findings = [
        f for f in data["findings"]
        if f["rule_id"] in {"ELC-006", "ELC-008", "ELC-009", "ELC-010"}
    ]
    assert rating_findings
    for finding in rating_findings:
        assert finding["review_status"] == "NEEDS_REVIEW"


def test_voltage_mismatch_detected_with_datasheet(tmp_path, monkeypatch):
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
  - part_number: STM32F103C8T6
    manufacturer: STMicroelectronics
    category: MCU
    recommended_operating:
      - name: vih
        value: 2.0
        unit: V
""", encoding="utf-8")
    out_dir, _, _, _ = _run(
        tmp_path, monkeypatch, "stm32_can", component_db_path=db
    )
    data = json.loads((out_dir / "review" / "findings.json").read_text(encoding="utf-8"))
    # The MCU drives the transceiver at 3V3; with VIH 2.0 V the check can run.
    assert data["finding_count"] > 0


def test_missing_footprint_is_high_severity(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "edge_cases")
    data = json.loads((out_dir / "review" / "findings.json").read_text(encoding="utf-8"))
    footprint = [f for f in data["findings"] if f["rule_id"] == "DFM-003"]
    assert footprint
    assert footprint[0]["severity"] == "HIGH"


def test_missing_protection_detected(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    data = json.loads((out_dir / "review" / "findings.json").read_text(encoding="utf-8"))
    protection = [f for f in data["findings"] if f["category"] == "PROTECTION"]
    assert protection


def test_ai_review_disabled_keeps_rule_review(tmp_path, monkeypatch):
    out_dir, _, ctx, runner = _run(tmp_path, monkeypatch, "stm32_can", disable_ai=True)
    assert runner.status == "COMPLETED"
    ai = json.loads((out_dir / "review" / "ai_review.json").read_text(encoding="utf-8"))
    assert ai["status"] == "DISABLED"
    findings = json.loads(
        (out_dir / "review" / "findings.json").read_text(encoding="utf-8")
    )
    assert findings["finding_count"] > 0


def test_ai_review_with_file_provider(tmp_path, monkeypatch):
    ai_file = tmp_path / "review.json"
    ai_file.write_text(json.dumps({
        "review_summary": {"text": "Review complete", "evidence_ids": []},
        "finding_explanations": [],
        "additional_checks": [],
        "items_for_engineer": [],
        "missing_information": [],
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
    ai = json.loads((out_dir / "review" / "ai_review.json").read_text(encoding="utf-8"))
    assert ai["status"] == "COMPLETED"


def test_ai_hallucination_is_rejected(tmp_path, monkeypatch):
    ai_file = tmp_path / "review.json"
    ai_file.write_text(json.dumps({
        "review_summary": {"text": "Fake", "evidence_ids": ["EV-FAKE"]},
        "finding_explanations": [],
        "additional_checks": [],
        "items_for_engineer": [],
        "missing_information": [],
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
    ai = json.loads((out_dir / "review" / "ai_review.json").read_text(encoding="utf-8"))
    assert ai["status"] == "REJECTED"
    assert runner.status == "COMPLETED"


def test_review_can_be_disabled(tmp_path, monkeypatch):
    out_dir, _, _, runner = _run(
        tmp_path, monkeypatch, "stm32_can", enable_review=False
    )
    assert not (out_dir / "review").exists()
    statuses = {s.name: s.status for s in runner.stages}
    assert statuses["design_review"] == "SKIPPED"


def test_netlist_data_is_never_modified_by_review(tmp_path, monkeypatch):
    out_dir, _, ctx, _ = _run(tmp_path, monkeypatch, "mixed_signal")
    model = json.loads((out_dir / "circuit_model.json").read_text(encoding="utf-8"))
    for comp in model["components"]:
        for pin in comp["pins"]:
            if pin["status"] == "CONNECTED":
                assert pin["net"]
            if pin["status"] == "UNKNOWN":
                assert pin["net"] is None


def test_review_decisions_file_is_empty_by_default(tmp_path, monkeypatch):
    out_dir, _, _, _ = _run(tmp_path, monkeypatch, "stm32_can")
    data = json.loads(
        (out_dir / "review" / "review_decisions.json").read_text(encoding="utf-8")
    )
    assert data["decision_count"] == 0
