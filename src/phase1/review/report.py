"""Design review report generation (M10.11).

Writes the fifteen review output files into <analysis>/review/ and an HTML
report with fifteen sections plus finding filters.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from ..report import write_json

REVIEW_FILES = [
    "design_review.json",
    "findings.json",
    "risk_assessment.json",
    "recommendations.json",
    "electrical_review.json",
    "power_review.json",
    "signal_review.json",
    "protection_review.json",
    "thermal_review.json",
    "dfm_review.json",
    "dft_review.json",
    "ai_review.json",
    "review_decisions.json",
    "review_manifest.json",
    "design_review_report.html",
]

# Module name -> category used to split findings per review file.
_MODULE_CATEGORY = {
    "electrical": "ELECTRICAL",
    "power": "POWER",
    "signal": "SIGNAL",
    "protection": "PROTECTION",
    "thermal": "THERMAL",
    "dfm": "DFM",
    "dft": "DFT",
}


def _category_findings(findings, category: str) -> list[dict]:
    return [f.to_dict() for f in findings if f.category == category]


def write_review_output(
    out_dir: Path,
    review_result,
    unified_model: dict,
    workflow=None,
    manifest_extra: dict | None = None,
) -> Path:
    """Write the M10 review output set into <out_dir>/review/."""
    target = Path(out_dir) / "review"
    target.mkdir(parents=True, exist_ok=True)

    findings = review_result.findings
    severity_counts: dict[str, int] = {}
    for finding in findings:
        severity_counts[finding.severity] = severity_counts.get(finding.severity, 0) + 1

    design_review = {
        "schema_version": 1,
        "project": unified_model.get("project", {}),
        "summary": unified_model.get("summary", {}),
        "finding_count": len(findings),
        "severity_counts": severity_counts,
        "overall_risk": review_result.risk_assessment.get("overall_risk", ""),
        "module_findings": review_result.module_findings,
        "recommendation_count": len(review_result.recommendations),
        "ai_review_status": (
            review_result.ai_review.status if review_result.ai_review else "DISABLED"
        ),
    }

    write_json(target / "design_review.json", design_review)
    write_json(target / "findings.json", {
        "schema_version": 1,
        "finding_count": len(findings),
        "severity_counts": severity_counts,
        "findings": [f.to_dict() for f in findings],
    })
    write_json(target / "risk_assessment.json", review_result.risk_assessment)
    write_json(target / "recommendations.json", {
        "schema_version": 1,
        "recommendation_count": len(review_result.recommendations),
        "recommendations": [r.to_dict() for r in review_result.recommendations],
    })

    for module, category in _MODULE_CATEGORY.items():
        module_findings = _category_findings(findings, category)
        write_json(target / f"{module}_review.json", {
            "schema_version": 1,
            "category": category,
            "finding_count": len(module_findings),
            "findings": module_findings,
        })

    write_json(target / "ai_review.json", (
        review_result.ai_review.to_dict() if review_result.ai_review
        else {"schema_version": 1, "status": "DISABLED"}
    ))
    write_json(target / "review_decisions.json", (
        workflow.to_dict() if workflow is not None
        else {"schema_version": 1, "decision_count": 0, "decisions": []}
    ))
    write_json(target / "review_manifest.json", {
        "schema_version": 1,
        "project": unified_model.get("project", {}),
        "review_files": REVIEW_FILES,
        "finding_count": len(findings),
        "overall_risk": review_result.risk_assessment.get("overall_risk", ""),
        **(manifest_extra or {}),
    })
    write_review_report(
        target / "design_review_report.html",
        design_review=design_review,
        findings=findings,
        risk_assessment=review_result.risk_assessment,
        recommendations=review_result.recommendations,
        ai_review=review_result.ai_review,
        workflow=workflow,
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
.sev-HIGH{color:#bc4c00;font-weight:bold}
.sev-MEDIUM{color:#9a6700}
.sev-LOW{color:#57606a}
.sev-INFO{color:#1a7f37}
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _findings_table(findings) -> str:
    if not findings:
        return "<p>No findings.</p>"
    rows = "".join(
        "<tr><td class='sev-{}'>{}</td><td>{}</td><td>{}</td><td>{}</td>"
        "<td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(f.severity), _esc(f.severity), _esc(f.finding_id),
            _esc(f.category), _esc(f.title),
            _esc(", ".join(f.related_components)),
            _esc(f.risk_level), _esc(f.review_status),
        )
        for f in findings
    )
    return (
        "<table><tr><th>Severity</th><th>Finding</th><th>Category</th>"
        "<th>Title</th><th>Components</th><th>Risk</th><th>Status</th></tr>"
        f"{rows}</table>"
    )


def _recommendations_table(recommendations) -> str:
    if not recommendations:
        return "<p>No recommendations.</p>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(r.recommendation_id), _esc(r.finding_id),
            _esc(r.recommendation_class), _esc(r.proposed_action),
        )
        for r in recommendations
    )
    return (
        "<table><tr><th>Recommendation</th><th>Finding</th><th>Class</th>"
        f"<th>Action</th></tr>{rows}</table>"
    )


def write_review_report(
    path: Path,
    design_review: dict,
    findings,
    risk_assessment: dict,
    recommendations,
    ai_review,
    workflow=None,
) -> None:
    by_category: dict[str, list] = {}
    for finding in findings:
        by_category.setdefault(finding.category, []).append(finding)

    critical_high = [
        f for f in findings if f.severity in {"CRITICAL", "HIGH"}
    ]
    needs_review = [
        f for f in findings if f.review_status in {"OPEN", "NEEDS_REVIEW"}
    ]

    ai_html = "<p>AI review disabled or not available.</p>"
    if ai_review is not None and ai_review.review_summary:
        ai_html = (
            f"<p>{_esc(ai_review.review_summary.get('text', ''))}</p>"
            f"<p>Status: <b>{_esc(ai_review.status)}</b></p>"
        )

    decisions_html = "<p>No review decisions recorded.</p>"
    if workflow is not None and workflow.history():
        rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _esc(d.finding_id), _esc(d.decision), _esc(d.previous_status),
                _esc(d.new_status), _esc(d.comment),
            )
            for d in workflow.history()
        )
        decisions_html = (
            "<table><tr><th>Finding</th><th>Decision</th><th>Previous</th>"
            f"<th>New</th><th>Comment</th></tr>{rows}</table>"
        )

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Design Review Report</title><style>{_STYLE}</style></head><body>
<h1>Design Review Report (M10)</h1>

<h2>1. Project overview</h2>
<pre>{_esc(json.dumps(design_review.get('project') or {}, indent=2))}</pre>

<h2>2. Overall review status</h2>
<div class="metric">Findings: <b>{design_review.get('finding_count', 0)}</b></div>
<div class="metric">Overall risk: <b>{_esc(design_review.get('overall_risk', ''))}</b></div>
<div class="metric">Recommendations: <b>{design_review.get('recommendation_count', 0)}</b></div>
<div class="metric">AI review: <b>{_esc(design_review.get('ai_review_status', ''))}</b></div>

<h2>3. Finding summary</h2>
<pre>{_esc(json.dumps(design_review.get('severity_counts', {}), indent=2))}</pre>
<pre>{_esc(json.dumps(design_review.get('module_findings', {}), indent=2))}</pre>

<h2>4. Critical and high findings</h2>
{_findings_table(critical_high)}

<h2>5. Electrical compatibility</h2>
{_findings_table(by_category.get('ELECTRICAL', []))}

<h2>6. Power design</h2>
{_findings_table(by_category.get('POWER', []))}

<h2>7. Signal and interface</h2>
{_findings_table(by_category.get('SIGNAL', []))}

<h2>8. Protection</h2>
{_findings_table(by_category.get('PROTECTION', []))}

<h2>9. Thermal</h2>
{_findings_table(by_category.get('THERMAL', []))}

<h2>10. DFM</h2>
{_findings_table(by_category.get('DFM', []))}

<h2>11. DFT</h2>
{_findings_table(by_category.get('DFT', []))}

<h2>12. AI recommendations</h2>
{ai_html}

<h2>13. Evidence and datasheet references</h2>
<pre>{_esc(json.dumps(risk_assessment.get('risk_counts', {}), indent=2))}</pre>

<h2>14. Items requiring human review</h2>
{_findings_table(needs_review)}
{decisions_html}

<h2>15. Analysis limitations</h2>
<p>Structural and rule-based review only. Not ERC/DRC, simulation, safety or
EMC certification. Checks without datasheet data return NOT_VERIFIED. AI review
is a semantic aid, never a verified engineering result.</p>

<h2>Recommendations</h2>
{_recommendations_table(recommendations)}
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
