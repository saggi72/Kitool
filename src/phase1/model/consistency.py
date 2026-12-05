"""Cross-module data consistency and conflict records (M08.4).

Checks that every conclusion can be traced back to parser data and that no
module silently promotes UNKNOWN data to a definite state. Conflicts are
recorded, never auto-resolved by overwriting source data.
"""
from __future__ import annotations

from ..validation.conflict_resolver import resolve_block_conflicts


def _issue(rule_id: str, message: str, subject: str, evidence: dict | None = None) -> dict:
    return {
        "rule_id": rule_id,
        "message": message,
        "subject": subject,
        "evidence": evidence or {},
    }


def check_consistency(ctx) -> dict:
    """Validate cross-module references and pin status propagation."""
    issues: list[dict] = []
    data = ctx.data
    refs = {c.reference for c in data.components}
    pin_ids = {
        f"pin:{c.reference}:{p.number}" for c in data.components for p in c.pins
    }
    net_names = {n.name for n in data.nets}

    # CONS-001: functional block components exist in the parser output.
    for block in (ctx.functional_blocks or {}).get("blocks", []):
        for ref in block.get("components", []):
            if ref not in refs:
                issues.append(_issue(
                    "CONS-001",
                    "Functional block references an unknown component.",
                    ref,
                    {"block": block.get("block_id", "")},
                ))

    # CONS-002: graph pin nodes exist in the component model.
    for node in (ctx.graph or {}).get("nodes", []):
        if node.get("type") == "pin" and node.get("id") not in pin_ids:
            issues.append(_issue(
                "CONS-002",
                "Graph pin node does not exist in the component model.",
                node.get("id", ""),
            ))

    # CONS-003: graph net nodes exist in the netlist.
    for node in (ctx.graph or {}).get("nodes", []):
        if node.get("type") == "net" and node.get("name") not in net_names:
            issues.append(_issue(
                "CONS-003",
                "Graph net node does not exist in the netlist.",
                node.get("name", ""),
            ))

    # CONS-004: non-rejected AI suggestions reference existing components.
    if ctx.ai_result is not None and ctx.ai_result.validation is not None:
        for suggestion in ctx.ai_result.validation.suggestions:
            if suggestion.status != "REJECTED" and suggestion.component not in refs:
                issues.append(_issue(
                    "CONS-004",
                    "AI suggestion references an unknown component.",
                    suggestion.component,
                ))

    # CONS-005: every finding rule ID is defined in the rule configuration.
    if ctx.validation is not None:
        known_rules = set(ctx.rule_config)
        for finding in ctx.validation.findings:
            if finding.rule_id not in known_rules:
                issues.append(_issue(
                    "CONS-005",
                    "Finding rule ID is not defined in validation_rules.yaml.",
                    finding.rule_id,
                ))

    # CONS-006: graph pin status matches the component model (no silent promotion).
    model_status = {
        (c.reference, p.number): p.status
        for c in data.components for p in c.pins
    }
    for node in (ctx.graph or {}).get("nodes", []):
        if node.get("type") != "pin":
            continue
        key = (node.get("reference"), node.get("number"))
        expected = model_status.get(key)
        if expected is not None and node.get("status") != expected:
            issues.append(_issue(
                "CONS-006",
                "Graph pin status differs from the component model.",
                node.get("id", ""),
                {"model": expected, "graph": node.get("status")},
            ))

    return {
        "schema_version": 1,
        "status": "PASS" if not issues else "FAIL",
        "issue_count": len(issues),
        "issues": issues,
    }


def build_conflict_records(ctx) -> list[dict]:
    """Collect block-assignment and AI/netlist conflicts as review records."""
    records: list[dict] = []
    ai_suggestions = (
        ctx.ai_result.validation.suggestions
        if ctx.ai_result is not None and ctx.ai_result.validation is not None
        else []
    )

    for conflict in resolve_block_conflicts(ctx.data.components, ai_suggestions):
        records.append({
            "conflict_id": f"CFL-001-{conflict.subject}",
            "kind": conflict.kind,
            "subject": conflict.subject,
            "sources": dict(conflict.values),
            "winner": conflict.winner,
            "resolution": conflict.resolution,
            "status": conflict.status,
        })

    for suggestion in ai_suggestions:
        if suggestion.status != "REJECTED":
            continue
        records.append({
            "conflict_id": f"CFL-002-{suggestion.component}",
            "kind": "AI_NETLIST",
            "subject": suggestion.component,
            "sources": {"local_ai": suggestion.suggested_block},
            "winner": "kicad_netlist",
            "resolution": suggestion.rejection_reason,
            "status": "NOT_VERIFIED",
        })

    return records
