"""PCB review report generation (M13 output).

Writes the fifteen review output files into <analysis>/pcb_review/ and an HTML
report with the review summary, findings by category and recommendations.
"""
from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path

from ... import __version__
from ...report import write_json

REVIEW_FILES = [
    "pcb_analysis.json",
    "connectivity_report.json",
    "placement_report.json",
    "functional_zone_report.json",
    "power_integrity_report.json",
    "thermal_report.json",
    "routing_quality_report.json",
    "dfm_report.json",
    "signal_integrity_report.json",
    "kicad_drc_report.json",
    "track_sizing_report.json",
    "engineering_findings.json",
    "recommendations.json",
    "pcb_review_summary.json",
    "pcb_review.html",
    "manifest.json",
]

# Category -> report file.
_CATEGORY_FILES = {
    "CONNECTIVITY": "connectivity_report.json",
    "PLACEMENT": "placement_report.json",
    "FUNCTIONAL_ZONE": "functional_zone_report.json",
    "POWER_INTEGRITY": "power_integrity_report.json",
    "THERMAL": "thermal_report.json",
    "ROUTING": "routing_quality_report.json",
    "DFM": "dfm_report.json",
    "SIGNAL_INTEGRITY": "signal_integrity_report.json",
    "KICAD_DRC": "kicad_drc_report.json",
    "TRACK_SIZING": "track_sizing_report.json",
}


def _fingerprint(path: Path | None) -> str:
    if path is None or not Path(path).is_file():
        return ""
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_recommendations(findings) -> list[dict]:
    """One recommendation per finding that has an action."""
    recommendations = []
    for finding in findings:
        if not finding.recommended_action:
            continue
        recommendations.append({
            "recommendation_id": f"REC-{finding.finding_id}",
            "finding_id": finding.finding_id,
            "action": finding.recommended_action,
            "rationale": finding.rationale,
            "severity": finding.severity,
            "human_approval_required": True,
        })
    return recommendations


def write_pcb_review_output(
    out_dir: Path,
    review_result,
    pcb_path: Path | None = None,
    schematic_path: Path | None = None,
) -> Path:
    """Write the M13 output set into <out_dir>/pcb_review/."""
    target = Path(out_dir) / "pcb_review"
    target.mkdir(parents=True, exist_ok=True)

    model = review_result.model
    findings = review_result.findings
    recommendations = build_recommendations(findings)

    write_json(target / "pcb_analysis.json", model.to_dict() if model else {})

    for category, filename in _CATEGORY_FILES.items():
        category_findings = [f for f in findings if f.category == category]
        write_json(target / filename, {
            "schema_version": 1,
            "category": category,
            "finding_count": len(category_findings),
            "findings": [f.to_dict() for f in category_findings],
        })

    write_json(target / "engineering_findings.json", {
        "schema_version": 1,
        "finding_count": len(findings),
        "severity_counts": review_result.severity_counts,
        "status_counts": review_result.status_counts,
        "findings": [f.to_dict() for f in findings],
    })
    write_json(target / "recommendations.json", {
        "schema_version": 1,
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    })
    write_json(target / "pcb_review_summary.json", review_result.to_dict())
    write_json(target / "kicad_drc_report.json", (
        review_result.drc_report.to_dict() if review_result.drc_report
        else {"schema_version": 1, "status": "NOT_RUN"}
    ))

    manifest = {
        "schema_version": 1,
        "engine_version": __version__,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "kicad_version": model.kicad_version if model else "",
        "pcb_fingerprint": _fingerprint(pcb_path),
        "schematic_fingerprint": _fingerprint(schematic_path),
        "rulebook_version": 1,
        "overall_status": review_result.overall_status,
        "finding_count": len(findings),
        "outputs": REVIEW_FILES,
        "provenance": "pcbnew + kicad-cli drc",
    }
    write_json(target / "manifest.json", manifest)
    write_pcb_review_html(
        target / "pcb_review.html",
        review_result=review_result,
        recommendations=recommendations,
        manifest=manifest,
    )
    return target


_STYLE = """
body{font-family:Arial,sans-serif;margin:32px;color:#20242a;max-width:1300px}
table{border-collapse:collapse;width:100%;margin-bottom:24px}
td,th{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}
th{background:#f2f4f7}
.metric{display:inline-block;padding:12px;margin:6px;background:#f2f4f7;border-radius:6px}
h2{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}
.sev-CRITICAL{color:#cf222e;font-weight:bold}
.sev-ERROR{color:#cf222e}
.sev-WARNING{color:#9a6700}
.sev-INFO{color:#1a7f37}
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _findings_table(findings) -> str:
    if not findings:
        return "<p>No findings.</p>"
    rows = "".join(
        "<tr><td class='sev-{}'>{}</td><td>{}</td><td>{}</td><td>{}</td>"
        "<td>{}</td><td>{}</td></tr>".format(
            _esc(f.severity), _esc(f.severity), _esc(f.finding_id),
            _esc(f.category), _esc(f.description),
            _esc(f.component or f.net or "-"), _esc(f.status),
        )
        for f in findings
    )
    return (
        "<table><tr><th>Severity</th><th>Finding</th><th>Category</th>"
        "<th>Description</th><th>Subject</th><th>Status</th></tr>"
        f"{rows}</table>"
    )


def write_pcb_review_html(
    path: Path,
    review_result,
    recommendations: list[dict],
    manifest: dict,
) -> None:
    findings = review_result.findings
    by_category: dict[str, list] = {}
    for finding in findings:
        by_category.setdefault(finding.category, []).append(finding)

    critical = [f for f in findings if f.severity == "CRITICAL"]
    errors = [f for f in findings if f.severity == "ERROR"]
    warnings = [f for f in findings if f.severity == "WARNING"]
    not_verified = [f for f in findings if f.status == "NOT_VERIFIED"]

    recommendation_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(r["recommendation_id"]), _esc(r["finding_id"]),
            _esc(r["action"]),
        )
        for r in recommendations
    )

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>PCB Design Review Report</title><style>{_STYLE}</style></head><body>
<h1>PCB Design Review Report (M13)</h1>

<h2>1. Project overview</h2>
<pre>{_esc(json.dumps({
    'pcb': manifest.get('pcb_fingerprint', '')[:16],
    'kicad_version': manifest.get('kicad_version', ''),
    'engine_version': manifest.get('engine_version', ''),
    'created_utc': manifest.get('created_utc', ''),
}, indent=2))}</pre>

<h2>2. Overall review status</h2>
<div class="metric">Status: <b>{_esc(review_result.overall_status)}</b></div>
<div class="metric">Findings: <b>{len(findings)}</b></div>
<div class="metric">Critical: <b>{len(critical)}</b></div>
<div class="metric">Error: <b>{len(errors)}</b></div>
<div class="metric">Warning: <b>{len(warnings)}</b></div>
<div class="metric">Not verified: <b>{len(not_verified)}</b></div>

<h2>3. Finding summary</h2>
<pre>{_esc(json.dumps(review_result.severity_counts, indent=2))}</pre>
<pre>{_esc(json.dumps(review_result.module_findings, indent=2))}</pre>

<h2>4. Critical and error findings</h2>
{_findings_table(critical + errors)}

<h2>5. Connectivity</h2>
{_findings_table(by_category.get('CONNECTIVITY', []))}

<h2>6. Placement</h2>
{_findings_table(by_category.get('PLACEMENT', []))}

<h2>7. Functional zones</h2>
{_findings_table(by_category.get('FUNCTIONAL_ZONE', []))}

<h2>8. Power integrity</h2>
{_findings_table(by_category.get('POWER_INTEGRITY', []))}

<h2>9. Thermal</h2>
{_findings_table(by_category.get('THERMAL', []))}

<h2>10. Routing quality</h2>
{_findings_table(by_category.get('ROUTING', []))}

<h2>11. DFM</h2>
{_findings_table(by_category.get('DFM', []))}

<h2>12. Signal integrity</h2>
{_findings_table(by_category.get('SIGNAL_INTEGRITY', []))}

<h2>13. KiCad DRC</h2>
{_findings_table(by_category.get('KICAD_DRC', []))}

<h2>14. Track sizing (IPC-2221B)</h2>
{_findings_table(by_category.get('TRACK_SIZING', []))}

<h2>15. Recommendations</h2>
<table><tr><th>Recommendation</th><th>Finding</th><th>Action</th></tr>
{recommendation_rows}</table>

<h2>16. Analysis limitations</h2>
<p>Geometric and rule-based review only. Not a substitute for ERC/DRC sign-off,
SI/EM simulation, thermal simulation or fabrication approval. Checks without
data return NOT_VERIFIED. The PCB file is never modified.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
