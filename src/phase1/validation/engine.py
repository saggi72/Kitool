"""Validation engine (M07).

Collects findings from every analysis stage, applies configured severities,
adds conflict-resolution findings and computes the overall analysis status.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .conflict_resolver import (
    conflicts_to_findings,
    resolve_ai_netlist_conflicts,
    resolve_block_conflicts,
)
from .findings import (
    FAIL,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    PASS,
    WAIVED,
    WARNING,
    ValidationFinding,
    from_engine_finding,
)

# Severity ranking used to compute the overall status.
_SEVERITY_RANK = {"ERROR": 3, "WARNING": 2, "INFO": 1}


@dataclass
class ValidationResult:
    status: str = PASS
    findings: list[ValidationFinding] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "counts": self.counts,
            "findings": [f.to_dict() for f in self.findings],
        }


def load_rule_config(path: Path | None) -> dict[str, dict]:
    """Load validation_rules.yaml into rule_id -> {severity, description, version, action}."""
    if path is None or not Path(path).is_file():
        return {}
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    rules: dict[str, dict] = {}
    for rule in data.get("rules", []):
        rule_id = str(rule.get("id", "")).strip()
        if not rule_id:
            continue
        rules[rule_id] = {
            "severity": str(rule.get("severity", "WARNING")).upper(),
            "description": str(rule.get("description", "")),
            "version": int(rule.get("version", 1)),
            "action": str(rule.get("suggested_action", "")),
        }
    return rules


def _apply_config_severity(
    finding: ValidationFinding, rules: dict[str, dict]
) -> ValidationFinding:
    configured = rules.get(finding.rule_id)
    if configured:
        if configured["severity"] in _SEVERITY_RANK:
            finding.severity = configured["severity"]
        finding.rule_version = configured.get("version", 1)
        if configured.get("action"):
            finding.suggested_action = configured["action"]
    return finding


def compute_status(findings: list[ValidationFinding]) -> str:
    """Overall status: FAIL > WARNING > NEEDS_REVIEW > PASS. WAIVED is ignored."""
    active = [f for f in findings if f.status != WAIVED]
    severities = {f.severity for f in active}
    if "ERROR" in severities:
        return FAIL
    if "WARNING" in severities:
        return WARNING
    if any(f.status == NEEDS_REVIEW for f in active):
        return NEEDS_REVIEW
    return PASS


def run_validation(
    engine_findings,
    components,
    ai_result=None,
    rules: dict[str, dict] | None = None,
    waivers=None,
) -> ValidationResult:
    """Run the full validation stage and return a normalized result."""
    rules = rules or {}
    findings: list[ValidationFinding] = []

    for finding in engine_findings:
        findings.append(_apply_config_severity(
            from_engine_finding(finding), rules
        ))

    ai_suggestions = (
        ai_result.validation.suggestions
        if ai_result is not None and ai_result.validation is not None
        else []
    )
    conflicts = resolve_block_conflicts(components, ai_suggestions)
    findings.extend(_apply_config_severity(f, rules) for f in conflicts_to_findings(conflicts))
    findings.extend(
        _apply_config_severity(f, rules)
        for f in resolve_ai_netlist_conflicts(ai_result)
    )

    waived_count = 0
    if waivers:
        from .waiver import apply_waivers

        waived_count = apply_waivers(findings, waivers)

    counts: dict[str, int] = {}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    status_counts: dict[str, int] = {}
    for finding in findings:
        status_counts[finding.status] = status_counts.get(finding.status, 0) + 1

    return ValidationResult(
        status=compute_status(findings),
        findings=findings,
        counts={
            **counts,
            **{f"status:{k}": v for k, v in status_counts.items()},
            "waived": waived_count,
        },
    )
