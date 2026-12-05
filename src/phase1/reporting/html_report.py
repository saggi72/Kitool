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


def write_html_report(
    path: Path,
    summary: dict,
    validation: dict,
    functional_blocks: dict | None = None,
    circuit_insights: list[dict] | None = None,
    ai_analysis: dict | None = None,
    manifest: dict | None = None,
) -> None:
    blocks = (functional_blocks or {}).get("blocks", [])
    ai_analysis = ai_analysis or {"status": "DISABLED", "suggestions": []}
    manifest = manifest or {}

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Phase 1 Analysis Report</title><style>{_STYLE}</style></head><body>
<h1>Phase 1 — Circuit Intelligence Report</h1>
<div class="metric">Components: <b>{summary.get('component_count', 0)}</b></div>
<div class="metric">Nets: <b>{summary.get('net_count', 0)}</b></div>
<div class="metric">Multi-node nets: <b>{summary.get('multi_node_net_count', 0)}</b></div>
<div class="metric">Circuit insights: <b>{summary.get('circuit_insight_count', 0)}</b></div>
<div class="metric">Validation: <b class="{_status_class(validation.get('status', ''))}">{_esc(validation.get('status', ''))}</b></div>
<div class="metric">AI: <b>{_esc(summary.get('ai_status', 'DISABLED'))}</b></div>

<h2>Pin status counts</h2>
<pre>{_esc(json.dumps(summary.get('pin_status_counts', {}), indent=2))}</pre>

<h2>Functional blocks</h2>
{_blocks_table(blocks)}

<h2>Circuit insights</h2>
{_insights_table(circuit_insights or [])}

<h2>Local AI analysis</h2>
{_ai_table(ai_analysis)}

<h2>Validation findings</h2>
{_findings_table(validation.get('findings', []))}

<h2>Run metadata</h2>
<pre>{_esc(json.dumps({
    'engine_version': manifest.get('engine_version', ''),
    'kicad_version': manifest.get('kicad_version', ''),
    'created_utc': manifest.get('created_utc', ''),
    'configuration_sha256': (manifest.get('configuration') or {}).get('sha256', ''),
    'input_sha256': (manifest.get('input') or {}).get('sha256', ''),
}, indent=2))}</pre>

<p>Structural analysis only. This report is not an ERC/DRC, simulation,
safety or EMC certification.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
