"""Placement feedback reporting (M25.7).

Writes the optimization result as JSON, Markdown and HTML. The report
keeps every rejected candidate with its rejection reason and never hides
a NOT_VERIFIED or NO_IMPROVEMENT status.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

# The report files written into <out_dir>/placement_feedback/.
FEEDBACK_FILES = [
    "placement_feedback.json",
    "placement_feedback.md",
    "placement_feedback_report.html",
]

_STYLE = """
body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #222; }
h1 { border-bottom: 2px solid #444; padding-bottom: 6px; }
h2 { margin-top: 28px; border-bottom: 1px solid #bbb; }
table { border-collapse: collapse; margin: 8px 0; }
th, td { border: 1px solid #999; padding: 4px 8px; text-align: left; }
th { background: #eee; }
.metric { margin: 4px 0; }
.COMPLETED { color: #1a7f37; font-weight: bold; }
.NO_IMPROVEMENT { color: #9a6700; font-weight: bold; }
.INFEASIBLE { color: #cf222e; font-weight: bold; }
.NOT_VERIFIED { color: #57606a; font-weight: bold; }
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _candidate_rows(candidates) -> str:
    rows = []
    for candidate in candidates:
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td>"
            "<td>({}, {})</td><td>({}, {})</td>"
            "<td>{}</td><td>{}</td></tr>".format(
                _esc(candidate.candidate_id),
                _esc(candidate.component_reference),
                _esc(candidate.kind),
                round(candidate.original_x_mm, 2),
                round(candidate.original_y_mm, 2),
                round(candidate.candidate_x_mm, 2),
                round(candidate.candidate_y_mm, 2),
                round(candidate.total_score, 3),
                _esc(candidate.status),
            )
        )
    return "".join(rows)


def _candidates_table(candidates) -> str:
    if not candidates:
        return "<p>No candidates.</p>"
    return (
        "<table><tr><th>ID</th><th>Component</th><th>Kind</th>"
        "<th>Original</th><th>Proposed</th><th>Score</th><th>Status</th></tr>"
        f"{_candidate_rows(candidates)}</table>"
    )


def write_feedback_json(path: Path, result, extra: dict | None = None) -> None:
    """Write the optimization result as JSON."""
    data = result.to_dict()
    if extra:
        data.update(extra)
    Path(path).write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def write_feedback_markdown(path: Path, result,
                            extra: dict | None = None) -> None:
    """Write the optimization result as Markdown."""
    lines = [
        "# Placement Feedback Report (M25)",
        "",
        f"**Execution status:** {result.execution_status}",
        f"**Mode:** {result.mode}",
        f"**Stopping reason:** {result.stopping_reason}",
        "",
        "## Summary",
        "",
        f"- Feedbacks: {len(result.feedbacks)}",
        f"- Generated candidates: {len(result.generated_candidates)}",
        f"- Rejected candidates: {len(result.rejected_candidates)}",
        f"- Pareto front: {', '.join(result.pareto_front) or '-'}",
        f"- Selected: "
        f"{result.selected_candidate.candidate_id if result.selected_candidate else '-'}",
        "",
    ]
    if extra:
        for key, value in extra.items():
            lines.append(f"- {key}: {value}")
        lines.append("")

    lines.extend([
        "## Baseline vs optimized",
        "",
        f"- Mean dispersion before: "
        f"{result.baseline_metrics.get('mean_dispersion_mm', 0.0)} mm",
        f"- Mean dispersion after: "
        f"{result.optimized_metrics.get('mean_dispersion_mm', 0.0)} mm",
        f"- Improved: {result.improvement_summary.get('improved', False)}",
        "",
        "## Selected candidate",
        "",
    ])
    if result.selected_candidate is not None:
        selected = result.selected_candidate
        lines.extend([
            f"- Component: {selected.component_reference}",
            f"- From: ({selected.original_x_mm:.2f}, "
            f"{selected.original_y_mm:.2f}) mm",
            f"- To: ({selected.candidate_x_mm:.2f}, "
            f"{selected.candidate_y_mm:.2f}) mm",
            f"- Score: {selected.total_score:.3f}",
            f"- Objectives: {selected.objective_scores}",
        ])
    else:
        lines.append("- No candidate selected.")
    lines.extend([
        "",
        "## Rejected candidates",
        "",
    ])
    if result.rejected_candidates:
        for candidate in result.rejected_candidates:
            lines.append(
                f"- {candidate.candidate_id} "
                f"({candidate.component_reference}): "
                f"{candidate.rejection_reason}"
            )
    else:
        lines.append("- None.")
    lines.extend([
        "",
        "## Limitations",
        "",
        "Rule-based placement feedback only. The original PCB is never "
        "modified. Routing impact is estimated, not verified. A candidate "
        "that does not measurably improve the baseline is reported as "
        "NO_IMPROVEMENT, never as an improvement.",
        "",
    ])
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def write_feedback_html(path: Path, result, extra: dict | None = None) -> None:
    """Write the optimization result as a standalone HTML report."""
    extra_html = ""
    if extra:
        rows = "".join(
            f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>"
            for k, v in extra.items()
        )
        extra_html = f"<table><tr><th>Item</th><th>Value</th></tr>{rows}</table>"

    selected_html = "<p>No candidate selected.</p>"
    if result.selected_candidate is not None:
        selected = result.selected_candidate
        selected_html = (
            f"<p>Component <b>{_esc(selected.component_reference)}</b>: "
            f"({selected.original_x_mm:.2f}, {selected.original_y_mm:.2f}) "
            f"&rarr; ({selected.candidate_x_mm:.2f}, "
            f"{selected.candidate_y_mm:.2f}) mm, "
            f"score {selected.total_score:.3f}</p>"
        )

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Placement Feedback Report</title><style>{_STYLE}</style></head><body>
<h1>Placement Feedback Report (M25)</h1>

<h2>1. Execution status</h2>
<div class="metric">Status: <b class="{_esc(result.execution_status)}">{_esc(result.execution_status)}</b></div>
<div class="metric">Mode: <b>{_esc(result.mode)}</b></div>
<div class="metric">Stopping reason: {_esc(result.stopping_reason)}</div>
<div class="metric">Feedbacks: <b>{len(result.feedbacks)}</b></div>
<div class="metric">Generated: <b>{len(result.generated_candidates)}</b></div>
<div class="metric">Rejected: <b>{len(result.rejected_candidates)}</b></div>

<h2>2. Input</h2>
{extra_html or "<p>No input metadata.</p>"}

<h2>3. Baseline vs optimized</h2>
<div class="metric">Mean dispersion before: <b>{result.baseline_metrics.get('mean_dispersion_mm', 0.0)} mm</b></div>
<div class="metric">Mean dispersion after: <b>{result.optimized_metrics.get('mean_dispersion_mm', 0.0)} mm</b></div>
<div class="metric">Improved: <b>{result.improvement_summary.get('improved', False)}</b></div>

<h2>4. Selected candidate</h2>
{selected_html}

<h2>5. Generated candidates</h2>
{_candidates_table(result.generated_candidates)}

<h2>6. Rejected candidates</h2>
{_candidates_table(result.rejected_candidates)}

<h2>7. Limitations</h2>
<p>Rule-based placement feedback only. The original PCB is never modified.
Routing impact is estimated, not verified. A candidate that does not
measurably improve the baseline is reported as NO_IMPROVEMENT.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")


def write_feedback_output(
    out_dir: Path,
    result,
    extra: dict | None = None,
) -> Path:
    """Write the full M25 output set into <out_dir>/placement_feedback/."""
    target = Path(out_dir) / "placement_feedback"
    target.mkdir(parents=True, exist_ok=True)
    write_feedback_json(target / "placement_feedback.json", result, extra)
    write_feedback_markdown(target / "placement_feedback.md", result, extra)
    write_feedback_html(
        target / "placement_feedback_report.html", result, extra
    )
    return target
