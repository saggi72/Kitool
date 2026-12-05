"""M09 output generation (M09.10).

Writes the circuit understanding output set into a dedicated understanding/
directory under the analysis directory, with schema versions and provenance.
"""
from __future__ import annotations

import html
import json
from dataclasses import asdict
from pathlib import Path

from ..report import write_json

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


def build_power_flow(knowledge_graph: dict, topology_matches) -> dict:
    """Power flow from POWERED_BY edges and power topologies."""
    from ..knowledge.graph import powered_components

    powered = powered_components(knowledge_graph)
    power_topologies = [
        m.to_dict() for m in topology_matches
        if m.domain == "POWER" and m.status != "NOT_MATCHED"
    ]
    if not powered and not power_topologies:
        return {
            "schema_version": 1,
            "status": "INSUFFICIENT_DATA",
            "reason": "No power nets with powered components and no power topology matched.",
            "powered_components": {},
            "power_topologies": [],
        }
    return {
        "schema_version": 1,
        "status": "SUGGESTED",
        "powered_components": powered,
        "power_topologies": power_topologies,
    }


def build_signal_flow(knowledge_graph: dict, topology_matches) -> dict:
    """Signal flow from knowledge relationships and signal topologies."""
    signal_kinds = {
        "COMMUNICATES_WITH", "DRIVES", "SIGNAL_CONDITIONED_BY",
        "CONTROLLED_BY", "FEEDBACK_TO",
    }
    edges = [
        e for e in knowledge_graph.get("knowledge_graph", {}).get("edges", [])
        if e.get("type") in signal_kinds
    ]
    signal_topologies = [
        m.to_dict() for m in topology_matches
        if m.domain in {"COMMUNICATION", "CONTROL", "ANALOG", "DRIVER"}
        and m.status != "NOT_MATCHED"
    ]
    if not edges and not signal_topologies:
        return {
            "schema_version": 1,
            "status": "INSUFFICIENT_DATA",
            "reason": "No signal relationships and no signal topology matched.",
            "signal_edges": [],
            "signal_topologies": [],
        }
    return {
        "schema_version": 1,
        "status": "SUGGESTED",
        "signal_edges": edges,
        "signal_topologies": signal_topologies,
    }


def build_engineering_review(rule_evaluations, topology_matches) -> dict:
    """Engineering review: rule results plus partial topology matches."""
    findings = [e.to_dict() for e in rule_evaluations if e.status != "PASS"]
    partial = [
        m.to_dict() for m in topology_matches if m.status == "PARTIAL_MATCH"
    ]
    statuses: dict[str, int] = {}
    for evaluation in rule_evaluations:
        statuses[evaluation.status] = statuses.get(evaluation.status, 0) + 1
    return {
        "schema_version": 1,
        "status": "NEEDS_REVIEW" if findings or partial else "PASS",
        "rule_status_counts": statuses,
        "rule_findings": findings,
        "partial_topologies": partial,
    }


def write_understanding_output(
    out_dir: Path,
    unified_model: dict,
    component_knowledge,
    topology_matches,
    principles,
    knowledge_graph: dict,
    rule_evaluations,
    evidence_store,
    datasheet_conflicts,
    datasheet_summary: dict,
    reasoning,
    functions,
    relationships,
) -> Path:
    """Write the M09 output set into <out_dir>/understanding/."""
    target = Path(out_dir) / "understanding"
    target.mkdir(parents=True, exist_ok=True)

    power_flow = build_power_flow(knowledge_graph, topology_matches)
    signal_flow = build_signal_flow(knowledge_graph, topology_matches)
    engineering_review = build_engineering_review(rule_evaluations, topology_matches)

    circuit_understanding = {
        "schema_version": 1,
        "project": unified_model.get("project", {}),
        "summary": unified_model.get("summary", {}),
        "functions": [f.to_dict() for f in functions],
        "relationships": [r.to_dict() for r in relationships],
        "topology_count": len(topology_matches),
        "confirmed_topologies": [
            m.topology_id for m in topology_matches if m.status == "CONFIRMED"
        ],
        "partial_topologies": [
            m.topology_id for m in topology_matches if m.status == "PARTIAL_MATCH"
        ],
        "ai_reasoning_status": reasoning.status,
    }

    write_json(target / "circuit_understanding.json", circuit_understanding)
    write_json(target / "component_knowledge.json", {
        "schema_version": 1,
        "components": [k.to_dict() for k in component_knowledge],
    })
    write_json(target / "topology_analysis.json", {
        "schema_version": 1,
        "match_count": len(topology_matches),
        "matches": [m.to_dict() for m in topology_matches],
    })
    write_json(target / "operating_principles.json", {
        "schema_version": 1,
        "principles": [p.to_dict() for p in principles],
    })
    write_json(target / "power_flow.json", power_flow)
    write_json(target / "signal_flow.json", signal_flow)
    write_json(target / "knowledge_graph.json", knowledge_graph)
    write_json(target / "engineering_review.json", engineering_review)
    write_json(target / "datasheet_references.json", {
        "schema_version": 1,
        "summary": datasheet_summary,
        "conflicts": [c.to_dict() for c in datasheet_conflicts],
    })
    write_json(target / "evidence_records.json", evidence_store.to_dict())
    write_json(target / "knowledge_conflicts.json", {
        "schema_version": 1,
        "conflict_count": len(datasheet_conflicts),
        "conflicts": [c.to_dict() for c in datasheet_conflicts],
    })
    write_understanding_report(
        target / "circuit_understanding_report.html",
        circuit_understanding=circuit_understanding,
        component_knowledge=component_knowledge,
        topology_matches=topology_matches,
        principles=principles,
        power_flow=power_flow,
        signal_flow=signal_flow,
        engineering_review=engineering_review,
        datasheet_summary=datasheet_summary,
        reasoning=reasoning,
    )
    return target


_STYLE = """
body{font-family:Arial,sans-serif;margin:32px;color:#20242a;max-width:1200px}
table{border-collapse:collapse;width:100%;margin-bottom:24px}
td,th{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}
th{background:#f2f4f7}
.metric{display:inline-block;padding:12px;margin:6px;background:#f2f4f7;border-radius:6px}
h2{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}
"""


def _esc(value) -> str:
    return html.escape(str(value))


def write_understanding_report(
    path: Path,
    circuit_understanding: dict,
    component_knowledge,
    topology_matches,
    principles,
    power_flow: dict,
    signal_flow: dict,
    engineering_review: dict,
    datasheet_summary: dict,
    reasoning,
) -> None:
    topology_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(m.name), _esc(m.domain), _esc(m.status),
            _esc(", ".join(m.components)), _esc(f"{m.confidence:.2f}"),
        )
        for m in topology_matches
    )
    principle_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(p.subject_name), _esc(p.purpose), _esc(p.processing[:200]),
            _esc(p.status),
        )
        for p in principles
    )
    rule_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(f.get("rule_id", "")), _esc(f.get("subject", "")),
            _esc(f.get("status", "")), _esc(f.get("message", "")),
        )
        for f in engineering_review.get("rule_findings", [])
    )
    component_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(k.reference), _esc(k.value), _esc(k.category or "-"),
            _esc(k.provenance),
        )
        for k in component_knowledge
    )
    reasoning_html = "<p>AI reasoning disabled or not available.</p>"
    if reasoning is not None and reasoning.circuit_summary is not None:
        reasoning_html = (
            f"<p><b>{_esc(reasoning.circuit_summary.kind)}</b>: "
            f"{_esc(reasoning.circuit_summary.text)}</p>"
        )
    missing_info = reasoning.missing_information if reasoning is not None else []
    review_actions = reasoning.recommended_review_actions if reasoning is not None else []

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Circuit Understanding Report</title><style>{_STYLE}</style></head><body>
<h1>Circuit Understanding Report (M09)</h1>

<h2>1. Circuit overview</h2>
<pre>{_esc(json.dumps(circuit_understanding.get('project') or {}, indent=2))}</pre>
<div class="metric">Components: <b>{(circuit_understanding.get('summary') or {}).get('component_count', 0)}</b></div>
<div class="metric">Functions: <b>{len(circuit_understanding.get('functions') or [])}</b></div>
<div class="metric">Topologies: <b>{circuit_understanding.get('topology_count', 0)}</b></div>

<h2>2. Functional blocks and functions</h2>
<pre>{_esc(json.dumps(circuit_understanding.get('functions', []), indent=2)[:4000])}</pre>

<h2>3. Topology analysis</h2>
<table><tr><th>Topology</th><th>Domain</th><th>Status</th><th>Components</th><th>Confidence</th></tr>
{topology_rows}</table>

<h2>4. Operating principles</h2>
<table><tr><th>Subject</th><th>Purpose</th><th>Processing</th><th>Status</th></tr>
{principle_rows}</table>

<h2>5. Power flow</h2>
<pre>{_esc(json.dumps(power_flow, indent=2)[:3000])}</pre>

<h2>6. Signal flow</h2>
<pre>{_esc(json.dumps(signal_flow, indent=2)[:3000])}</pre>

<h2>7. Component knowledge</h2>
<table><tr><th>Reference</th><th>Value</th><th>Category</th><th>Provenance</th></tr>
{component_rows}</table>

<h2>8. Datasheet coverage</h2>
<pre>{_esc(json.dumps(datasheet_summary, indent=2))}</pre>

<h2>9. Engineering review</h2>
<table><tr><th>Rule</th><th>Subject</th><th>Status</th><th>Message</th></tr>
{rule_rows}</table>

<h2>10. AI reasoning and open items</h2>
{reasoning_html}
<pre>{_esc(json.dumps({
    'missing_information': missing_info,
    'recommended_review_actions': review_actions,
}, indent=2))}</pre>

<p>Structural analysis only. Not ERC/DRC, simulation, safety or EMC certification.
Datasheet values are only reported when a source provides them.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
