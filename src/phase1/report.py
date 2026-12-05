from pathlib import Path
import html
import json
import yaml
from dataclasses import asdict


def write_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def write_yaml(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def write_html(path: Path, summary: dict, findings: list):
    rows = []
    for f in findings:
        d = asdict(f)
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                html.escape(d["severity"]), html.escape(d["rule_id"]),
                html.escape(d["subject"]), html.escape(d["message"]),
                html.escape(d.get("status", "")),
            )
        )
    body = f"""
    <!doctype html><html lang="en"><head><meta charset="utf-8">
    <title>Phase 1 Analysis Report</title>
    <style>
    body{{font-family:Arial,sans-serif;margin:32px;color:#20242a}}
    table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:8px;text-align:left}}
    th{{background:#f2f4f7}} .metric{{display:inline-block;padding:12px;margin:6px;background:#f2f4f7;border-radius:6px}}
    </style></head><body>
    <h1>Phase 1 — Circuit Intelligence Report</h1>
    <div class="metric">Components: <b>{summary['component_count']}</b></div>
    <div class="metric">Nets: <b>{summary['net_count']}</b></div>
    <div class="metric">Multi-node nets: <b>{summary['multi_node_net_count']}</b></div>
    <h2>Pin status counts</h2><pre>{html.escape(json.dumps(summary.get('pin_status_counts', {}), indent=2))}</pre>
    <h2>Functional block counts</h2><pre>{html.escape(json.dumps(summary['functional_block_component_counts'], indent=2))}</pre>
    <h2>Findings</h2><table><tr><th>Severity</th><th>Rule</th><th>Subject</th><th>Message</th><th>Status</th></tr>
    {''.join(rows)}</table>
    <p>Structural analysis only. This report is not an ERC/DRC, simulation, safety or EMC certification.</p>
    </body></html>
    """
    path.write_text(body, encoding="utf-8")
