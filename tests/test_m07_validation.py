import json
from pathlib import Path

import pytest

from phase1.ai import AIEngineResult, AIValidationResult, ValidatedSuggestion
from phase1.kicad import parse_netlist_xml
from phase1.models import Finding
from phase1.reporting import build_manifest, config_hash, sha256_file
from phase1.validation import (
    FAIL,
    NEEDS_REVIEW,
    PASS,
    WARNING,
    ValidationFinding,
    compute_status,
    load_rule_config,
    resolve_ai_netlist_conflicts,
    resolve_block_conflicts,
    run_validation,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
CONFIG = ROOT / "src" / "phase1" / "config"


def _data(name="stm32_can"):
    return parse_netlist_xml(FIXTURES / f"{name}.xml")


def _finding(rule_id="INP-002", severity="WARNING", status="WARNING", subject="U1"):
    return Finding(rule_id=rule_id, severity=severity, message="test",
                   subject=subject, evidence={}, status=status)


# --- findings -------------------------------------------------------------

def test_finding_rejects_unknown_severity():
    with pytest.raises(ValueError, match="severity"):
        ValidationFinding(rule_id="X", severity="CATASTROPHE", message="m")


def test_finding_rejects_unknown_status():
    with pytest.raises(ValueError, match="status"):
        ValidationFinding(rule_id="X", severity="WARNING", message="m", status="MAYBE")


def test_finding_serializes():
    finding = ValidationFinding(
        rule_id="INP-002", severity="WARNING", message="m", subject="U1",
        evidence={"a": 1}, status=WARNING, source="engine",
    )
    data = finding.to_dict()
    assert data["rule_id"] == "INP-002"
    assert data["status"] == WARNING


# --- rule config ----------------------------------------------------------

def test_load_rule_config():
    rules = load_rule_config(CONFIG / "validation_rules.yaml")
    assert rules["INP-001"]["severity"] == "ERROR"
    assert rules["AI-002"]["severity"] == "WARNING"
    assert rules["CFL-001"]["severity"] == "WARNING"


def test_load_rule_config_missing_file_returns_empty(tmp_path):
    assert load_rule_config(tmp_path / "missing.yaml") == {}


# --- status computation ---------------------------------------------------

def test_compute_status_priority():
    assert compute_status([]) == PASS
    assert compute_status([
        ValidationFinding("A", "INFO", "m", status="INFO")
    ]) == PASS
    assert compute_status([
        ValidationFinding("A", "WARNING", "m", status=WARNING)
    ]) == WARNING
    assert compute_status([
        ValidationFinding("A", "ERROR", "m", status=FAIL),
        ValidationFinding("B", "WARNING", "m", status=WARNING),
    ]) == FAIL
    assert compute_status([
        ValidationFinding("A", "INFO", "m", status=NEEDS_REVIEW)
    ]) == NEEDS_REVIEW


# --- conflict resolution --------------------------------------------------

def test_block_conflict_between_rule_and_ai():
    data = _data()
    for comp in data.components:
        if comp.reference == "U2":
            comp.fields["rule_block"] = "COMMUNICATION"
    ai = ValidatedSuggestion(
        component="U2", suggested_role="X", suggested_block="POWER",
        confidence=0.9, status="ACCEPTED",
    )
    conflicts = resolve_block_conflicts(data.components, [ai])
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert conflict.subject == "U2"
    assert conflict.winner == "rule_engine"
    assert conflict.status == NEEDS_REVIEW


def test_pin_logic_outranks_rule_and_ai():
    data = _data()
    for comp in data.components:
        if comp.reference == "U2":
            comp.fields["block_hint"] = "CAN"
            comp.fields["rule_block"] = "COMMUNICATION"
    ai = ValidatedSuggestion(
        component="U2", suggested_role="X", suggested_block="POWER",
        confidence=0.9, status="ACCEPTED",
    )
    conflicts = resolve_block_conflicts(data.components, [ai])
    assert conflicts[0].winner == "pin_logic"


def test_no_conflict_when_sources_agree():
    data = _data()
    for comp in data.components:
        if comp.reference == "U2":
            comp.fields["rule_block"] = "COMMUNICATION"
    ai = ValidatedSuggestion(
        component="U2", suggested_role="X", suggested_block="COMMUNICATION",
        confidence=0.9, status="ACCEPTED",
    )
    assert resolve_block_conflicts(data.components, [ai]) == []


def test_rejected_ai_suggestion_is_not_a_block_conflict():
    data = _data()
    for comp in data.components:
        if comp.reference == "U2":
            comp.fields["rule_block"] = "COMMUNICATION"
    ai = ValidatedSuggestion(
        component="U2", suggested_role="X", suggested_block="POWER",
        confidence=0.9, status="REJECTED",
    )
    assert resolve_block_conflicts(data.components, [ai]) == []


def test_ai_netlist_conflict_findings():
    ai_result = AIEngineResult(
        enabled=True, provider="fake", model="m", status="COMPLETED",
        validation=AIValidationResult(suggestions=[
            ValidatedSuggestion(
                component="U99", suggested_role="X", suggested_block="POWER",
                confidence=0.9, status="REJECTED",
                rejection_reason="Component U99 does not exist in the netlist.",
            )
        ]),
    )
    findings = resolve_ai_netlist_conflicts(ai_result)
    assert len(findings) == 1
    assert findings[0].rule_id == "CFL-002"
    assert findings[0].evidence["winner"] == "kicad_netlist"


# --- validation engine ----------------------------------------------------

def test_run_validation_applies_config_severity():
    rules = {"INP-002": {"severity": "ERROR", "description": ""}}
    result = run_validation([_finding()], [], rules=rules)
    assert result.findings[0].severity == "ERROR"
    assert result.status == FAIL


def test_run_validation_counts():
    result = run_validation(
        [_finding(), _finding(rule_id="INP-005", severity="INFO", status="INFO")],
        [],
    )
    assert result.counts["WARNING"] == 1
    assert result.counts["INFO"] == 1
    assert result.status == WARNING


def test_run_validation_includes_conflicts():
    data = _data()
    for comp in data.components:
        if comp.reference == "U2":
            comp.fields["rule_block"] = "COMMUNICATION"
    ai_result = AIEngineResult(
        enabled=True, provider="fake", model="m", status="COMPLETED",
        validation=AIValidationResult(suggestions=[
            ValidatedSuggestion(
                component="U2", suggested_role="X", suggested_block="POWER",
                confidence=0.9, status="ACCEPTED",
            )
        ]),
    )
    result = run_validation([], data.components, ai_result)
    assert any(f.rule_id == "CFL-001" for f in result.findings)


# --- manifest -------------------------------------------------------------

def test_manifest_has_required_fields(tmp_path):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    manifest = build_manifest(
        engine_version="0.1.0",
        schematic=schematic,
        config_dir=CONFIG,
        kicad_version="10.0.4",
        analysis_status="WARNING",
        outputs=["a.json"],
    )
    for key in ("engine_version", "module_versions", "created_utc", "input",
                "configuration", "kicad_version", "ai", "analysis_status",
                "outputs"):
        assert key in manifest
    assert manifest["input"]["sha256"] == sha256_file(schematic)
    assert len(manifest["configuration"]["sha256"]) == 64
    assert manifest["analysis_status"] == "WARNING"
    assert manifest["ai"]["status"] == "DISABLED"


def test_config_hash_is_stable_and_sensitive(tmp_path):
    config_a = tmp_path / "a"
    config_a.mkdir()
    (config_a / "x.yaml").write_text("a: 1\n", encoding="utf-8")
    first = config_hash(config_a)
    assert first == config_hash(config_a)
    (config_a / "x.yaml").write_text("a: 2\n", encoding="utf-8")
    assert config_hash(config_a) != first


def test_manifest_records_ai_metadata(tmp_path):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    ai_result = AIEngineResult(
        enabled=True, provider="ollama", model="qwen2.5:7b", status="COMPLETED",
    )
    manifest = build_manifest(
        engine_version="0.1.0", schematic=schematic, config_dir=CONFIG,
        kicad_version="10.0.4", analysis_status="PASS", ai_result=ai_result,
    )
    assert manifest["ai"] == {
        "enabled": True, "provider": "ollama",
        "model": "qwen2.5:7b", "status": "COMPLETED",
    }
