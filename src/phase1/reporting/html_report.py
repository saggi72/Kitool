"""HTML report generation (M07).

Human-readable summary of the analysis: metrics, functional blocks, circuit
insights, AI suggestions and validation findings. The report states clearly
that it is structural analysis, not ERC/DRC, simulation or certification.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

_STYLE = """
body{font-family:Arial,sans-serif;margin:32px;color:#20242a;max-width:1200px}
table{border-collapse:collapse;width:100%;margin-bottom:24px}
td,th{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}
th{background:#f2f4f7}
.metric{display:inline-block;padding:12px;margin:6px;background:#f2f4f7;border-radius:6px}
.status-PASS{color:#1a7f37}.status-WARNING{color:#9a6700}.status-FAIL{color:#cf222e}
.status-NEEDS_REVIEW{color:#8250df}.status-REJECTED{color:#cf222e}
.status-ACCEPTED{color:#1a7f37}.status-NOT_VERIFIED{color:#57606a}
h2{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _status_class(status: str) -> str:
    return f"status-{_esc(status)}"


def _findings_table(findings: list[dict]) -> str:
    if not findings:
        return "<p>No findings.</p>"
    rows = "".join(
        "<tr><td class='{}'>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _status_class(f.get("status", "")),
            _esc(f.get("severity", "")),
            _esc(f.get("rule_id", "")),
            _esc(f.get("subject", "")),
            _esc(f.get("message", "")),
            _esc(f.get("status", "")),
        )
        for f in findings
    )
    return (
        "<table><tr><th>Severity</th><th>Rule</th><th>Subject</th>"
        f"<th>Message</th><th>Status</th></tr>{rows}</table>"
    )


def _blocks_table(blocks: list[dict]) -> str:
    if not blocks:
        return "<p>No functional blocks.</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(b.get("block_id", "")),
            _esc(", ".join(b.get("components", []))),
            _esc(", ".join(b.get("input_nets", []))),
            _esc(", ".join(b.get("output_nets", []))),
            _esc(", ".join(b.get("dependencies", []))),
            _esc(b.get("review_status", "")),
        )
        for b in blocks
    )
    return (
        "<table><tr><th>Block</th><th>Components</th><th>Input nets</th>"
        f"<th>Output nets</th><th>Dependencies</th><th>Review</th></tr>{rows}</table>"
    )


def _insights_table(insights: list[dict]) -> str:
    if not insights:
        return "<p>No circuit insights.</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(i.get("insight_id", "")),
            _esc(i.get("kind", "")),
            _esc(", ".join(i.get("components", []))),
            _esc(f"{i.get('confidence', 0):.2f}"),
            _esc(i.get("status", "")),
        )
        for i in insights
    )
    return (
        "<table><tr><th>Insight</th><th>Kind</th><th>Components</th>"
        f"<th>Confidence</th><th>Status</th></tr>{rows}</table>"
    )


def _ai_table(ai_analysis: dict) -> str:
    suggestions = ai_analysis.get("suggestions", [])
    if not suggestions:
        return (
            f"<p>AI status: <b>{_esc(ai_analysis.get('status', 'DISABLED'))}</b>. "
            "No AI suggestions.</p>"
        )
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(s.get("component", "")),
            _esc(s.get("suggested_role", "")),
            _esc(s.get("suggested_block", "")),
            _esc(f"{s.get('confidence', 0):.2f}"),
            _esc(s.get("status", "")),
        )
        for s in suggestions
    )
    return (
        f"<p>AI status: <b>{_esc(ai_analysis.get('status', ''))}</b> "
        f"({_esc(ai_analysis.get('provider', ''))} / {_esc(ai_analysis.get('model', ''))})</p>"
        "<table><tr><th>Component</th><th>Suggested role</th><th>Suggested block</th>"
        f"<th>Confidence</th><th>Status</th></tr>{rows}</table>"
    )


def _power_tree_section(power_tree: dict | None) -> str:
    if not power_tree:
        return "<p>Not generated.</p>"
    if power_tree.get("status") == "INSUFFICIENT_DATA":
        return f"<p>INSUFFICIENT_DATA: {_esc(power_tree.get('reason', ''))}</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td></tr>".format(
            _esc(net),
            _esc(", ".join(f"{i['component']}.{i['pin']}" for i in items)),
        )
        for net, items in power_tree.get("nets", {}).items()
    )
    return (
        "<table><tr><th>Power net</th><th>Powered pins</th></tr>"
        f"{rows}</table>"
    )


def _signal_paths_section(signal_paths: dict | None) -> str:
    if not signal_paths:
        return "<p>Not generated.</p>"
    if signal_paths.get("status") == "INSUFFICIENT_DATA":
        return f"<p>INSUFFICIENT_DATA: {_esc(signal_paths.get('reason', ''))}</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(p.get("source", "")),
            _esc(p.get("kind", "")),
            _esc(p.get("target", "")),
            _esc(p.get("via_net", "")),
        )
        for p in signal_paths.get("paths", [])
    )
    return (
        "<table><tr><th>Source</th><th>Kind</th><th>Target</th><th>Via net</th></tr>"
        f"{rows}</table>"
    )


def _conflicts_section(conflicts: list[dict] | None) -> str:
    if not conflicts:
        return "<p>No conflicts recorded.</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(c.get("conflict_id", "")),
            _esc(c.get("kind", "")),
            _esc(c.get("subject", "")),
            _esc(c.get("winner", "")),
            _esc(c.get("status", "")),
        )
        for c in conflicts
    )
    return (
        "<table><tr><th>Conflict</th><th>Kind</th><th>Subject</th>"
        f"<th>Winner</th><th>Status</th></tr>{rows}</table>"
    )


def _pipeline_section(pipeline: dict | None) -> str:
    if not pipeline:
        return "<p>No pipeline log.</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(s.get("name", "")),
            _esc(s.get("status", "")),
            _esc(f"{s.get('duration_ms', 0):.1f} ms"),
            _esc(s.get("error", "")),
        )
        for s in pipeline.get("stages", [])
    )
    return (
        f"<p>Pipeline status: <b>{_esc(pipeline.get('status', ''))}</b></p>"
        "<table><tr><th>Stage</th><th>Status</th><th>Duration</th><th>Error</th></tr>"
        f"{rows}</table>"
    )


def _consistency_section(consistency: dict | None) -> str:
    if not consistency:
        return "<p>No consistency check.</p>"
    issues = consistency.get("issues", [])
    if not issues:
        return f"<p>Consistency: <b>{_esc(consistency.get('status', ''))}</b></p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(i.get("rule_id", "")),
            _esc(i.get("subject", "")),
            _esc(i.get("message", "")),
        )
        for i in issues
    )
    return (
        f"<p>Consistency: <b>{_esc(consistency.get('status', ''))}</b></p>"
        "<table><tr><th>Rule</th><th>Subject</th><th>Message</th></tr>"
        f"{rows}</table>"
    )


def write_html_report(
    path: Path,
    summary: dict,
    validation: dict,
    functional_blocks: dict | None = None,
    circuit_insights: list[dict] | None = None,
    ai_analysis: dict | None = None,
    manifest: dict | None = None,
    power_tree: dict | None = None,
    signal_paths: dict | None = None,
    conflicts: list[dict] | None = None,
    consistency: dict | None = None,
    pipeline: dict | None = None,
) -> None:
    blocks = (functional_blocks or {}).get("blocks", [])
    ai_analysis = ai_analysis or {"status": "DISABLED", "suggestions": []}
    manifest = manifest or {}

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Phase 1 Analysis Report</title><style>{_STYLE}</style></head><body>
<h1>Phase 1 — Circuit Intelligence Report</h1>

<h2>1. Project overview</h2>
<pre>{_esc(json.dumps({
    'project': manifest.get('project', ''),
    'analysis_id': manifest.get('analysis_id', ''),
    'engine_version': manifest.get('engine_version', ''),
    'kicad_version': manifest.get('kicad_version', ''),
    'created_utc': manifest.get('created_utc', ''),
    'input_sha256': (manifest.get('input') or {}).get('sha256', ''),
    'configuration_sha256': (manifest.get('configuration') or {}).get('sha256', ''),
}, indent=2))}</pre>

<h2>2. Circuit summary</h2>
<div class="metric">Components: <b>{summary.get('component_count', 0)}</b></div>
<div class="metric">Nets: <b>{summary.get('net_count', 0)}</b></div>
<div class="metric">Multi-node nets: <b>{summary.get('multi_node_net_count', 0)}</b></div>
<div class="metric">Circuit insights: <b>{summary.get('circuit_insight_count', 0)}</b></div>
<div class="metric">Validation: <b class="{_status_class(validation.get('status', ''))}">{_esc(validation.get('status', ''))}</b></div>
<div class="metric">AI: <b>{_esc(summary.get('ai_status', 'DISABLED'))}</b></div>
<pre>{_esc(json.dumps(summary.get('pin_status_counts', {}), indent=2))}</pre>

<h2>3. Component inventory</h2>
<pre>{_esc(json.dumps(summary.get('functional_block_component_counts', {}), indent=2))}</pre>

<h2>4. Functional block overview</h2>
{_blocks_table(blocks)}

<h2>5. Power architecture</h2>
{_power_tree_section(power_tree)}

<h2>6. Signal connectivity</h2>
{_signal_paths_section(signal_paths)}
{_insights_table(circuit_insights or [])}

<h2>7. Validation results</h2>
{_findings_table(validation.get('findings', []))}

<h2>8. AI suggestions</h2>
{_ai_table(ai_analysis)}

<h2>9. Conflicts and review items</h2>
{_conflicts_section(conflicts)}
{_consistency_section(consistency)}

<h2>10. Analysis limitations</h2>
<p>Structural analysis only. This report is not an ERC/DRC, simulation,
safety or EMC certification. Pin connection status is limited by the data
exported by KiCad; unknown states are reported as UNKNOWN, never guessed.</p>

<h2>Pipeline log</h2>
{_pipeline_section(pipeline)}
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
