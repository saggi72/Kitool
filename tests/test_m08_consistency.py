"""M08 consistency, unified model, waiver and conflict tests."""
import json
from pathlib import Path

import pytest

from phase1.kicad import parse_netlist_xml
from phase1.model import build_conflict_records, check_consistency
from phase1.validation import (
    WAIVED,
    ValidationFinding,
    WaiverError,
    apply_waivers,
    load_waivers,
    run_validation,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


class _Ctx:
    """Minimal pipeline context for consistency tests."""

    def __init__(self, fixture="stm32_can"):
        self.data = parse_netlist_xml(FIXTURES / f"{fixture}.xml")
        self.functional_blocks = {"blocks": []}
        self.graph = {"nodes": [], "edges": []}
        self.ai_result = None
        self.validation = None
        self.rule_config = {}


def test_consistency_passes_on_clean_data():
    result = check_consistency(_Ctx())
    assert result["status"] == "PASS"
    assert result["issue_count"] == 0


def test_consistency_detects_unknown_block_component():
    ctx = _Ctx()
    ctx.functional_blocks = {"blocks": [
        {"block_id": "MCU", "components": ["U1", "U404"]}
    ]}
    result = check_consistency(ctx)
    assert result["status"] == "FAIL"
    assert any(i["rule_id"] == "CONS-001" and i["subject"] == "U404"
               for i in result["issues"])


def test_consistency_detects_unknown_graph_pin():
    ctx = _Ctx()
    ctx.graph = {"nodes": [{"id": "pin:U1:999", "type": "pin",
                            "reference": "U1", "number": "999"}], "edges": []}
    result = check_consistency(ctx)
    assert any(i["rule_id"] == "CONS-002" for i in result["issues"])


def test_consistency_detects_unknown_graph_net():
    ctx = _Ctx()
    ctx.graph = {"nodes": [{"id": "net:99:NOPE", "type": "net", "name": "NOPE"}],
                 "edges": []}
    result = check_consistency(ctx)
    assert any(i["rule_id"] == "CONS-003" for i in result["issues"])


def test_consistency_detects_pin_status_promotion():
    ctx = _Ctx()
    ctx.graph = {"nodes": [{
        "id": "pin:U2:5", "type": "pin", "reference": "U2", "number": "5",
        "status": "CONNECTED",  # model says UNCONNECTED
    }], "edges": []}
    result = check_consistency(ctx)
    assert any(i["rule_id"] == "CONS-006" for i in result["issues"])


def test_consistency_detects_undefined_rule_id():
    ctx = _Ctx()
    ctx.validation = type("V", (), {"findings": [
        ValidationFinding("NOPE-999", "WARNING", "m", subject="U1")
    ]})()
    ctx.rule_config = {"INP-001": {}}
    result = check_consistency(ctx)
    assert any(i["rule_id"] == "CONS-005" for i in result["issues"])


def test_conflict_records_from_block_disagreement():
    ctx = _Ctx()
    for comp in ctx.data.components:
        if comp.reference == "U2":
            comp.fields["rule_block"] = "COMMUNICATION"
    suggestion = type("S", (), {
        "component": "U2", "suggested_block": "POWER",
        "status": "ACCEPTED", "rejection_reason": "",
    })()
    ctx.ai_result = type("A", (), {
        "validation": type("V", (), {"suggestions": [suggestion]})()
    })()
    records = build_conflict_records(ctx)
    assert any(r["kind"] == "BLOCK_ASSIGNMENT" and r["subject"] == "U2"
               for r in records)
    assert records[0]["winner"] == "rule_engine"


# --- waivers --------------------------------------------------------------

def _waiver_file(tmp_path, text):
    path = tmp_path / "waivers.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_waivers(tmp_path):
    path = _waiver_file(tmp_path, (
        "schema_version: 1\n"
        "waivers:\n"
        "  - rule_id: INP-002\n"
        "    subject: TP1\n"
        "    reason: test point\n"
        "    approved_by: lead\n"
        "    date: '2026-12-05'\n"
    ))
    waivers = load_waivers(path)
    assert len(waivers) == 1
    assert waivers[0].rule_id == "INP-002"
    assert waivers[0].subject == "TP1"


def test_load_waivers_rejects_bad_schema(tmp_path):
    path = _waiver_file(tmp_path, "schema_version: 2\nwaivers: []\n")
    with pytest.raises(WaiverError, match="schema_version"):
        load_waivers(path)


def test_load_waivers_rejects_missing_rule_id(tmp_path):
    path = _waiver_file(tmp_path, "schema_version: 1\nwaivers:\n  - subject: X\n")
    with pytest.raises(WaiverError, match="rule_id"):
        load_waivers(path)


def test_apply_waivers_marks_findings(tmp_path):
    findings = [
        ValidationFinding("INP-002", "WARNING", "m", subject="TP1"),
        ValidationFinding("INP-002", "WARNING", "m", subject="TP2"),
    ]
    from phase1.validation.waiver import Waiver

    applied = apply_waivers(findings, [Waiver("INP-002", "TP1", "ok", "lead", "")])
    assert applied == 1
    assert findings[0].status == WAIVED
    assert findings[0].evidence["waiver"]["reason"] == "ok"
    assert findings[1].status != WAIVED


def test_waived_findings_do_not_affect_status():
    findings = [ValidationFinding("INP-002", "WARNING", "m", subject="TP1")]
    from phase1.validation.waiver import Waiver

    result = run_validation(
        [], [], rules={}, waivers=[Waiver("INP-002", "TP1", "ok", "lead", "")]
    )
    # No engine findings here; verify compute_status ignores WAIVED directly.
    from phase1.validation import compute_status

    apply_waivers(findings, [Waiver("INP-002", "TP1", "ok", "lead", "")])
    assert compute_status(findings) == "PASS"
    assert result.counts.get("waived", 0) == 0


def test_waiver_count_in_validation_result():
    from phase1.models import Finding
    from phase1.validation.waiver import Waiver

    engine_findings = [
        Finding("INP-002", "WARNING", "no footprint", subject="TP1"),
    ]
    result = run_validation(
        engine_findings, [], rules={},
        waivers=[Waiver("INP-002", "TP1", "ok", "lead", "")],
    )
    assert result.counts["waived"] == 1
    assert result.findings[0].status == WAIVED
    assert result.status == "PASS"
