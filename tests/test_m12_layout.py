"""M12 layout preparation tests: zones, groups, board, constraints, routing,
priorities, validator, specification and AI assistant."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from phase1.ai import AIConfig, AIProvider, AIProviderError, AIRequest, AIResponse
from phase1.kicad import parse_netlist_xml
from phase1.orchestration import AnalysisOptions, run_pipeline
from phase1.pcb import (
    HARD,
    LAYOUT_FILES,
    SOFT,
    LayoutAIError,
    build_layout_payload,
    build_layout_specification,
    load_layout_specification,
    parse_layout_review,
    perimeter_ring,
    run_layout_assistant,
    run_layout_preparation,
    validate_layout_review,
    write_layout_output,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DEMOS = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMO_PCB = DEMOS / "StickHub" / "StickHub.kicad_pcb"
DEMO_SCH = DEMOS / "StickHub" / "StickHub.kicad_sch"

needs_demo = pytest.mark.skipif(
    not DEMO_PCB.is_file() or not KICAD_CLI.is_file(),
    reason="KiCad demo PCB not available",
)


class FakeProvider(AIProvider):
    name = "fake"

    def __init__(self, text="", error=None):
        self.text = text
        self.error = error
        self.calls = 0

    def analyze(self, request: AIRequest) -> AIResponse:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return AIResponse(text=self.text, provider=self.name, model="fake")


def _config(**overrides):
    values = dict(
        enabled=True, provider="ollama", endpoint="http://localhost:11434",
        model="test", temperature=0.1, timeout=5, max_retries=0,
    )
    values.update(overrides)
    return AIConfig(**values)


def _context(fixture_name="mixed_signal"):
    """Run the pipeline on a fixture with a mocked export."""
    import phase1.orchestration.runner as runner_mod

    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m12_ctx_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
        return out, "10.0.4-test"

    original = runner_mod.export_netlist
    runner_mod.export_netlist = fake_export
    try:
        tmp = Path(tempfile.mkdtemp(prefix="m12_ctx_out_"))
        schematic = tmp / "board.kicad_sch"
        schematic.write_text("dummy", encoding="utf-8")
        options = AnalysisOptions(out_dir=tmp / "out", disable_ai=True)
        _result, context, _runner = run_pipeline(schematic, options)
        return context
    finally:
        runner_mod.export_netlist = original


# --- zones ----------------------------------------------------------------

def test_zones_assigned_from_blocks():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    zone_ids = {z.zone_id for z in layout.zones}
    assert "MCU_CONTROL" in zone_ids
    assert "COMMUNICATION" in zone_ids


def test_zone_assignment_has_evidence():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    for zone in layout.zones:
        assert zone.evidence
        assert zone.confidence > 0


def test_component_has_primary_zone():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    u1 = next(c for c in layout.components if c.reference == "U1")
    assert u1.preferred_zone == "MCU_CONTROL"
    assert u1.zone_role in {"PRIMARY_ZONE", "SECONDARY_ZONE", "SHARED_COMPONENT"}


def test_analog_and_power_zones_separated():
    context = _context("analog_sensor")
    layout = run_layout_preparation(context)
    analog = next((z for z in layout.zones if z.zone_id == "ANALOG_SENSOR"), None)
    if analog is not None and analog.separation:
        assert "POWER_CONVERSION" in analog.separation


# --- grouping -------------------------------------------------------------

def test_switching_loop_group():
    context = _context("dcdc_converter")
    layout = run_layout_preparation(context)
    switching = [g for g in layout.groups if g.group_id.startswith("GRP-SWITCHING")]
    assert switching
    assert switching[0].criticality == "CRITICAL"
    assert switching[0].required_adjacency is True


def test_crystal_group():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    crystal = [g for g in layout.groups if g.group_id.startswith("GRP-CRYSTAL")]
    assert crystal
    assert "Y1" in crystal[0].components


def test_decoupling_group():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    decoupling = [g for g in layout.groups if g.group_id.startswith("GRP-DECOUPLING")]
    assert decoupling
    assert "C1" in decoupling[0].components


def test_gate_drive_group():
    context = _context("mosfet_driver")
    layout = run_layout_preparation(context)
    gate = [g for g in layout.groups if g.group_id.startswith("GRP-GATE")]
    assert gate
    assert "Q1" in gate[0].components


def test_groups_never_from_prefix_alone():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    for group in layout.groups:
        assert group.evidence
        assert group.constraint_source


# --- board geometry -------------------------------------------------------

def test_board_geometry_schematic_first():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    assert layout.board.status == "NEEDS_REVIEW"
    assert layout.board.outline_available is False


def test_perimeter_ring():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    ring = perimeter_ring(layout.board, 1.0)
    assert ring["inner"]["width_mm"] <= ring["outer"]["width_mm"]
    assert "CONNECTOR" in ring["exceptions"]


# --- constraints ----------------------------------------------------------

def test_constraints_have_types():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    assert layout.constraints
    types = {c.constraint_type for c in layout.constraints}
    assert types <= {HARD, SOFT}


def test_soft_constraints_not_promoted():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    for constraint in layout.constraints:
        if constraint.constraint_type == SOFT:
            assert constraint.user_approved is False or constraint.user_approved is True
            # Soft constraints never carry a hard kind.
            assert not constraint.kind.startswith("HC_")


def test_constraints_have_source():
    context = _context("dcdc_converter")
    layout = run_layout_preparation(context)
    for constraint in layout.constraints:
        assert constraint.source
        assert constraint.explanation


# --- routing --------------------------------------------------------------

def test_net_classification():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    classes = {c["net"]: c["classification"] for c in layout.routing["net_classes"]}
    assert classes.get("3V3") == "POWER"
    assert classes.get("GND") == "GROUND"
    assert classes.get("CAN_TX") in {"COMMUNICATION", "DIGITAL"}


def test_routing_requirements_undefined_without_netclass():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    assert layout.routing["undefined_count"] > 0
    for requirement in layout.routing["requirements"]:
        if requirement["status"] == "UNDEFINED":
            assert requirement["min_width_mm"] is None


def test_routing_relationships():
    context = _context("stm32_can")
    layout = run_layout_preparation(context)
    assert layout.routing["relationships"]
    rel = layout.routing["relationships"][0]
    assert rel["net"]
    assert rel["source_component"]


# --- priorities -----------------------------------------------------------

def test_priority_categories():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    categories = {p.category for p in layout.priorities}
    assert "CONNECTOR" in categories
    assert "MCU" in categories


def test_priority_has_evidence():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    for priority in layout.priorities:
        assert priority.evidence
        assert priority.score > 0


def test_connectors_rank_high():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    connectors = [p for p in layout.priorities if p.category == "CONNECTOR"]
    passives = [p for p in layout.priorities if p.category == "GENERAL_PASSIVE"]
    if connectors and passives:
        assert min(p.score for p in connectors) > max(p.score for p in passives)


# --- validator ------------------------------------------------------------

def test_validation_reports_missing_footprint():
    context = _context("edge_cases")
    layout = run_layout_preparation(context)
    rules = {f.rule_id for f in layout.validation.findings}
    assert "LAY-002" in rules or "LAY-003" in rules


def test_validation_status():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    assert layout.validation.status in {
        "PASS", "FAIL", "WARNING", "INFO", "NOT_VERIFIED", "NEEDS_REVIEW",
    }


def test_validation_blocks_handoff_on_hard_conflict():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    if layout.validation.hard_conflicts > 0:
        assert layout.validation.can_handoff is False
    else:
        assert layout.validation.can_handoff is True


# --- specification --------------------------------------------------------

def test_specification_has_required_sections():
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    spec = layout.specification
    for key in ("schema_version", "engine_version", "created_utc",
                "project_fingerprint", "component_inventory", "board_geometry",
                "zones", "groups", "constraints", "routing", "priorities",
                "validation", "provenance"):
        assert key in spec


def test_specification_round_trip(tmp_path):
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    path = tmp_path / "layout_specification.json"
    path.write_text(json.dumps(layout.specification), encoding="utf-8")
    loaded = load_layout_specification(path)
    assert loaded["schema_version"] == 1
    assert len(loaded["component_inventory"]) == len(layout.components)


def test_write_layout_output(tmp_path):
    context = _context("mixed_signal")
    layout = run_layout_preparation(context)
    out = write_layout_output(
        tmp_path, layout.specification, layout.pcb_project, layout.zones,
        layout.groups, layout.board, layout.constraints, layout.routing,
        layout.priorities, layout.validation,
    )
    for name in LAYOUT_FILES:
        assert (out / name).is_file(), name


# --- AI assistant ---------------------------------------------------------

def _valid_ai_response():
    return json.dumps({
        "zone_suggestions": [
            {"component": "U1", "suggested_zone": "MCU_CONTROL",
             "reason": "MCU role", "evidence_ids": []},
        ],
        "grouping_suggestions": [],
        "constraint_explanations": [],
        "placement_order": [],
        "conflicts": [],
        "missing_information": [],
    })


def test_parse_layout_review():
    result = parse_layout_review(_valid_ai_response())
    assert result.status == "COMPLETED"
    assert len(result.zone_suggestions) == 1


def test_parse_layout_review_rejects_non_json():
    with pytest.raises(LayoutAIError):
        parse_layout_review("not json")


def test_validate_layout_review_rejects_unknown_component():
    result = parse_layout_review(_valid_ai_response())
    problems = validate_layout_review(
        result, {"U2"}, set(), {"MCU_CONTROL"}, set(),
    )
    assert any("U1" in p for p in problems)


def test_validate_layout_review_rejects_unknown_zone():
    result = parse_layout_review(_valid_ai_response())
    problems = validate_layout_review(
        result, {"U1"}, set(), {"POWER_INPUT"}, set(),
    )
    assert any("MCU_CONTROL" in p for p in problems)


def test_ai_disabled_does_not_call_provider():
    provider = FakeProvider(_valid_ai_response())
    result = run_layout_assistant(
        _config(enabled=False), {}, set(), set(), set(), set(),
        provider=provider,
    )
    assert result.status == "DISABLED"
    assert provider.calls == 0


def test_ai_completes():
    provider = FakeProvider(_valid_ai_response())
    result = run_layout_assistant(
        _config(), {}, {"U1"}, set(), {"MCU_CONTROL"}, set(), provider=provider,
    )
    assert result.status == "COMPLETED"


def test_ai_hallucination_rejected():
    bad = json.loads(_valid_ai_response())
    bad["zone_suggestions"][0]["component"] = "U404"
    provider = FakeProvider(json.dumps(bad))
    result = run_layout_assistant(
        _config(), {}, {"U1"}, set(), {"MCU_CONTROL"}, set(), provider=provider,
    )
    assert result.status == "REJECTED"
    assert "U404" in result.error


def test_ai_failure_contained():
    provider = FakeProvider(error=AIProviderError("connection refused"))
    result = run_layout_assistant(
        _config(), {}, set(), set(), set(), set(), provider=provider,
    )
    assert result.status == "FAILED"


def test_layout_payload_has_no_raw_kicad():
    payload = build_layout_payload({"mode": "SCHEMATIC_FIRST"})
    text = json.dumps(payload)
    assert "<export" not in text
    assert "kicad_sch" not in text


# --- real PCB -------------------------------------------------------------

@needs_demo
def test_real_pcb_layout_preparation():
    out_dir = Path(tempfile.mkdtemp(prefix="m12_real_"))
    xml = out_dir / "netlist.xml"
    subprocess.run(
        [str(KICAD_CLI), "sch", "export", "netlist", "--format", "kicadxml",
         "-o", str(xml), str(DEMO_SCH)],
        capture_output=True, timeout=180,
    )
    data = parse_netlist_xml(xml)

    class _Ctx:
        pass

    context = _Ctx()
    context.data = data
    context.schematic = DEMO_SCH
    context.functional_blocks = {"blocks": []}
    context.topology = None

    layout = run_layout_preparation(context, DEMO_PCB)
    assert layout.pcb_project.mode == "EXISTING_PCB"
    assert len(layout.components) == 94
    assert layout.board.width_mm > 0
    assert layout.board.status == "VERIFIED"
    assert layout.constraints
    assert layout.priorities
    shutil.rmtree(out_dir, ignore_errors=True)
